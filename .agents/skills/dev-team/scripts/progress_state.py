"""Read and validate an opted-in project's progress snapshot."""

from contextlib import ExitStack
from datetime import datetime
from decimal import Decimal, InvalidOperation
from graphlib import CycleError, TopologicalSorter
import json
import os
from pathlib import Path
import re
import stat
import unicodedata


STATUSES = ("pending", "in_progress", "blocked", "done")
MAX_ESTIMATE_DECIMAL_PLACES = 324
ESTIMATE_DECIMAL_EXPONENT_LIMIT = 309
TIMESTAMP = re.compile(
    r"([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2})(?::([0-9]{2})(?:\.[0-9]+)?)?"
    r"(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
)


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _invalid_constant(value):
    raise ValueError(f"invalid JSON number {value}. Use a finite number.")


def _text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a nonblank string")
    if any(unicodedata.category(char) in ("Cc", "Cs", "Zl", "Zp") for char in value):
        raise ValueError(f"{field} contains a control character, surrogate or line separator. Use one line of text.")
    return value


def _timestamp(value, field):
    match = TIMESTAMP.fullmatch(_text(value, field))
    if match:
        date_and_minute, second = match.groups()
        # Parse the calendar fields without depending on the Python version's
        # support for Z or different lengths of fractional seconds.
        try:
            datetime.fromisoformat(f"{date_and_minute}:{second or '00'}")
        except ValueError:
            pass
        else:
            return
    raise ValueError(f"{field} must be an ISO timestamp with a UTC offset, such as 2026-12-13T10:15:00Z")


def _task(task, field):
    if not isinstance(task, dict):
        raise ValueError(f"{field} must be an object")
    for key in ("id", "title", "owner"):
        _text(task.get(key), f"{field}.{key}")

    status = _text(task.get("status"), f"{field}.status")
    if status not in STATUSES:
        raise ValueError(f"{field}.status must be one of {', '.join(STATUSES)}")

    dependencies = task.get("depends_on")
    if not isinstance(dependencies, list):
        raise ValueError(f"{field}.depends_on must be an array of task IDs (use [] when there are none)")
    for index, dependency in enumerate(dependencies):
        _text(dependency, f"{field}.depends_on[{index}]")

    if status == "blocked" and "blocker" not in task:
        raise ValueError(f"{field}.blocker is required when status is blocked")
    if status != "blocked" and "blocker" in task:
        raise ValueError(f"{field}.blocker is only allowed when status is blocked")
    if status == "done" and "evidence" not in task:
        raise ValueError(f"{field}.evidence is required when status is done")
    for key in ("blocker", "evidence", "next_action"):
        if key in task:
            _text(task[key], f"{field}.{key}")
    if "updated_at" in task:
        _timestamp(task["updated_at"], f"{field}.updated_at")

    if "remaining_hours" in task:
        if status == "done":
            raise ValueError(f"{field}.remaining_hours is only allowed on unfinished tasks")
        hours = task["remaining_hours"]
        if (type(hours) not in (int, Decimal)
                or (isinstance(hours, Decimal) and not hours.is_finite()) or hours < 0):
            raise ValueError(f"{field}.remaining_hours must be a finite nonnegative number")
        if isinstance(hours, Decimal):
            if hours.is_zero():
                task["remaining_hours"] = Decimal(0)
            elif (hours.adjusted() >= ESTIMATE_DECIMAL_EXPONENT_LIMIT
                  or hours.as_tuple().exponent < -MAX_ESTIMATE_DECIMAL_PLACES):
                raise ValueError(
                    f"{field}.remaining_hours must use at most {MAX_ESTIMATE_DECIMAL_PLACES} decimal places "
                    f"and be smaller than 1e{ESTIMATE_DECIMAL_EXPONENT_LIMIT} in decimal or exponent notation"
                )


def _validate_snapshot(snapshot):
    if not isinstance(snapshot, dict):
        raise ValueError("expected a JSON object for the progress snapshot")
    version = snapshot.get("version")
    if type(version) is not int or version != 1:
        raise ValueError("unsupported or missing snapshot version. This command supports version 1.")
    _text(snapshot.get("project"), "project")
    _timestamp(snapshot.get("updated_at"), "updated_at")
    _text(snapshot.get("next_action"), "next_action")
    tasks = snapshot.get("tasks")
    if not isinstance(tasks, list):
        raise ValueError("tasks must be an array (use [] when no tasks are recorded)")

    dependencies = {}
    for index, task in enumerate(tasks):
        _task(task, f"tasks[{index}]")
        task_id = task["id"]
        if task_id in dependencies:
            raise ValueError(f"tasks[{index}].id duplicates task ID {task_id!r}")
        dependencies[task_id] = task["depends_on"]

    for task_id, requirements in dependencies.items():
        for dependency in requirements:
            if dependency not in dependencies:
                raise ValueError(f"task {task_id!r} depends on unknown task ID {dependency!r}")

    try:
        TopologicalSorter(dependencies).prepare()
    except CycleError as error:
        cycle = " -> ".join(repr(task_id) for task_id in error.args[1])
        raise ValueError(f"cyclic task dependencies: {cycle}") from error


def _check_entry(path, is_expected_type, description):
    entry = path.lstat()
    attributes = getattr(entry, "st_file_attributes", 0)
    if stat.S_ISLNK(entry.st_mode) or attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError(f"{path.name} uses a symlink or reparse point. Use a local {description}.")
    if not is_expected_type(entry.st_mode):
        raise ValueError(f"{path.name} must be a {description}")
    return entry


def _read_snapshot(path):
    _check_entry(path.parent, stat.S_ISDIR, "directory")
    original = _check_entry(path, stat.S_ISREG, "regular file")
    with ExitStack() as stack:
        if os.open in os.supports_dir_fd and hasattr(os, "O_NOFOLLOW"):
            # Pin the state directory and refuse symlinks when opening both entries.
            directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            stack.callback(os.close, directory)
            descriptor = os.open(
                path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory,
            )
            source = stack.enter_context(os.fdopen(descriptor, encoding="utf-8"))
        else:
            source = stack.enter_context(path.open(encoding="utf-8"))
            if not os.path.samestat(original, os.fstat(source.fileno())):
                raise ValueError("snapshot changed while opening. Try again.")

        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
            raise ValueError("progress.json must be a regular file")
        return source.read()


def load_snapshot(project: Path) -> dict:
    """Return validated snapshot data, or raise ValueError with the path and problem."""
    path = project / ".dev-team" / "progress.json"
    try:
        snapshot = json.loads(
            _read_snapshot(path), object_pairs_hook=_unique_keys,
            parse_float=Decimal, parse_constant=_invalid_constant,
        )
        _validate_snapshot(snapshot)
    except FileNotFoundError as error:
        raise ValueError(
            f"{path}: no progress snapshot found. Opt in to the dashboard and record task state first."
        ) from error
    except (OSError, ValueError) as error:
        raise ValueError(f"{path}: {error}") from error
    except InvalidOperation as error:
        raise ValueError(f"{path}: a JSON number has an unsupported exponent. Use a smaller exponent.") from error
    except RecursionError as error:
        raise ValueError(f"{path}: JSON is nested too deeply. Use the documented snapshot format.") from error
    return snapshot
