"""Resolve a proposed dev-team roster without editing files or starting agents."""

import argparse
import json
from pathlib import Path
import re


CORE = {"lead": "lead", "planner": "planner"}
SPECIALTIES = {"developer", "designer", "tester", "reviewer", "security-reviewer", "integrator"}
SMALL = {"developer": "developer"}
MEDIUM = {"developer-a": "developer", "developer-b": "developer", "tester": "tester"}
LARGE = {**MEDIUM, "designer": "designer", "reviewer": "reviewer"}
PRESETS = {
    "small": SMALL,
    "maintenance": SMALL,
    "medium": MEDIUM,
    "large": LARGE,
    "full": {**LARGE, "security-reviewer": "security-reviewer", "integrator": "integrator"},
}


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key {key!r}")
        result[key] = value
    return result


def validate_name(name):
    if not re.fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", name):
        raise ValueError(f"invalid name {name!r} (use lowercase words separated by hyphens)")


def validate_roles(roles):
    if not isinstance(roles, dict):
        raise ValueError("expected a JSON object mapping specialist names to roles")
    for name, role in roles.items():
        validate_name(name)
        if name in CORE:
            raise ValueError(f"{name} is included automatically")
        if not isinstance(role, str) or role not in SPECIALTIES:
            raise ValueError(f"{name} needs a role from {', '.join(sorted(SPECIALTIES))}")
        if name in SPECIALTIES and name != role:
            raise ValueError(f"reserved name {name!r} must match its role")
    if "developer" not in roles.values():
        raise ValueError("a team needs at least one developer")
    if list(roles.values()).count("integrator") > 1:
        raise ValueError("choose a single integration owner")


def load_team(name, project, home):
    # Each project definition replaces the personal definition in full.
    for source, root in (("project", project), ("personal", home)):
        path = root / ".dev-team" / "teams"
        if source == "project" and (path.is_symlink() or path.parent.is_symlink()):
            raise ValueError(f"project teams path uses a symlink: {path}")
        try:
            data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
            if not isinstance(data, dict):
                raise ValueError("expected a JSON object keyed by team name")
            if name in data:
                validate_roles(data[name])
                return source, data[name]
        except FileNotFoundError:
            continue
        except (OSError, ValueError) as error:
            raise ValueError(f"{path} (team {name!r}): {error}") from error
    raise ValueError(f"unknown team {name!r} in project or personal settings")


def resolve(name, *, preset=False, project, home, add=(), remove=()):
    validate_name(name)
    if preset:
        source, original = "preset", PRESETS[name]
    else:
        source, original = load_team(name, project, home)

    roles = original.copy()
    for key in remove:
        if key not in roles:
            raise ValueError(f"cannot remove missing or required member {key!r}")
        del roles[key]
    additions = {}
    for assignment in add:
        key, separator, role = assignment.partition("=")
        if not separator:
            raise ValueError("use --add NAME=ROLE")
        if key in roles or key in CORE:
            raise ValueError(f"member {key!r} already exists")
        additions[key] = role
        roles[key] = role
    validate_roles(roles)
    if preset:
        required = set(original.values()) - {"designer"}
        missing = required - set(roles.values())
        if missing:
            raise ValueError(f"{name} requires {', '.join(sorted(missing))}")

    return {
        "name": name,
        "source": source,
        "preset": name if preset else None,
        "roles": {**CORE, **roles},
        "count": len(CORE) + len(roles),
        "worker_count": len(CORE) + len(roles) - 1,  # Exclude the lead.
        "overrides": {"add": additions, "remove": list(remove)},
    }


class StoreOnce(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest) is not None:
            parser.error(f"{option_string} may only be specified once")
        setattr(namespace, self.dest, values)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("name", nargs="?", help="explicitly selected custom team")
    choice.add_argument("--preset", choices=PRESETS, action=StoreOnce)
    parser.add_argument("--project", type=Path, action=StoreOnce, help="project root")
    parser.add_argument("--add", action="append", default=[], metavar="NAME=ROLE")
    parser.add_argument("--remove", action="append", default=[], metavar="NAME")
    args = parser.parse_args()
    project = (args.project or Path.cwd()).expanduser().resolve()
    if not project.is_dir():
        parser.error(f"project directory does not exist: {project}")
    try:
        team = resolve(
            args.preset or args.name,
            preset=bool(args.preset),
            project=project,
            home=Path.home(),
            add=args.add,
            remove=args.remove,
        )
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(team, indent=2))


if __name__ == "__main__":
    main()
