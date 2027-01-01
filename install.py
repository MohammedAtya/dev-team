"""Install the bundled dev-team skills from a checkout or the release archive."""

import argparse
import hashlib
from contextlib import ExitStack
from pathlib import Path
import shutil
import sys
import zipfile


SKILLS = (
    "dev-team", "small-dev-team", "medium-dev-team", "large-dev-team",
    "full-dev-team", "maintenance-team",
)
HOSTS = {"codex": ".agents", "claude": ".claude"}
MARKER = ".dev-team.sha256"


def bundle():
    root = Path(__file__).resolve().parent
    paths = [f"{name}/SKILL.md" for name in SKILLS]
    paths.extend([
        "dev-team/references/model-policy.md",
        "dev-team/references/teams.md",
        "dev-team/references/limits.md",
        "dev-team/references/progress.md",
        "dev-team/references/knowledge.md",
        "dev-team/references/github-intake.md",
        "dev-team/references/github-handoff.md",
        "dev-team/scripts/teams.py",
        "dev-team/scripts/limits.py",
        "dev-team/scripts/progress.py",
        "dev-team/scripts/progress_state.py",
        "dev-team/scripts/knowledge.py",
        "dev-team/scripts/github_intake.py",
        "dev-team/scripts/github_handoff.py",
        "dev-team/LICENSE",
    ])
    files = {}
    with ExitStack() as stack:
        if root.is_file():  # __file__ is archive.pyz/__main__.py inside a zipapp.
            archive = stack.enter_context(zipfile.ZipFile(root))
            root = zipfile.Path(archive)
        for path in paths:
            source = "LICENSE" if path == "dev-team/LICENSE" else ".agents/skills/" + path
            files[path] = (root / source).read_bytes()
    return files


def digest(folder):
    result = hashlib.sha256()
    for path in sorted(folder.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"Refusing to replace a symlink at {path}")
        if path == folder / MARKER:
            continue
        name = path.relative_to(folder).as_posix().encode()
        result.update(name + b"\0")
        if path.is_file():
            result.update(hashlib.sha256(path.read_bytes()).digest())
        elif not path.is_dir():
            raise ValueError(f"Unexpected file type at {path}")
    return result.hexdigest()


def check_existing(folder, operation):
    if folder.is_symlink():
        raise ValueError(f"Refusing to replace a symlink at {folder}")
    if not folder.exists():
        if operation == "update":
            raise ValueError(f"Missing installation at {folder}. Run install first.")
        return
    marker = folder / MARKER
    if not marker.is_file() or marker.is_symlink():
        raise ValueError(f"Existing unmanaged skill at {folder}. Move it aside first.")
    if marker.read_text(encoding="ascii").strip() != digest(folder):
        raise ValueError(f"Local changes in {folder}. Save or move them before continuing.")


def manage(destinations, operation):
    files = {} if operation == "uninstall" else bundle()
    staging = []
    changes = []
    try:
        for destination in destinations:
            if operation == "uninstall" and not destination.exists():
                continue
            destination.mkdir(parents=True, exist_ok=True)
            stage = destination / ".dev-team-install"
            if stage.exists():
                raise ValueError(f"Installation active or interrupted. Inspect {stage} first.")
            stage.mkdir()
            staging.append(stage)
            for name in SKILLS:
                target = destination / name
                check_existing(target, operation)
            for path, data in files.items():
                output = stage / "new" / path
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_bytes(data)
            for name in SKILLS:
                target = destination / name
                new = stage / "new" / name
                if operation != "uninstall":
                    checksum = digest(new)
                    (new / MARKER).write_text(checksum + "\n", encoding="ascii")
                    if target.exists():
                        if checksum == digest(target):
                            continue
                        if operation == "install":
                            raise ValueError(f"Another version is installed at {target}. Use --update.")
                elif not target.exists():
                    continue
                changes.append((target, new, stage / name))

        # Prepare both hosts before moving any live skills. Keep old copies until commit.
        moved = []
        try:
            for target, new, backup in changes:
                if target.exists():
                    target.rename(backup)
                    moved.append((backup, target))
                if operation != "uninstall":
                    new.rename(target)
                    moved.append((target, new))
        except BaseException:
            for current, original in reversed(moved):
                current.rename(original)
            raise
    finally:
        for stage in staging:
            # If recovery itself failed, keep every remaining backup accessible.
            if sys.exc_info()[0] and any((stage / name).exists() for name in SKILLS):
                print(f"Recovery copies retained in {stage}", file=sys.stderr)
            else:
                shutil.rmtree(stage)
    print(f"{operation.capitalize()} complete. {len(changes)} skill folders changed.")
    for destination in destinations:
        print(destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", choices=[*HOSTS, "both"])
    parser.add_argument("--project", type=Path, metavar="DIR", help="install in an existing project")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--update", dest="operation", action="store_const", const="update",
                         help="replace managed skills with this bundle")
    actions.add_argument("--uninstall", dest="operation", action="store_const", const="uninstall",
                         help="remove unmodified managed skills")
    args = parser.parse_args()
    base = args.project.expanduser().resolve() if args.project else Path.home()
    if not base.is_dir():
        parser.error(f"Project directory does not exist: {base}")
    selected = HOSTS if args.host == "both" else [args.host]
    destinations = [base / HOSTS[host] / "skills" for host in selected]
    try:
        for destination in destinations:
            if args.project and (destination.parent.is_symlink() or destination.is_symlink()):
                raise ValueError(f"Project skill path uses a symlink: {destination}")
        manage(destinations, args.operation or "install")
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
        parser.exit(1, f"dev-team: {error}\n")


if __name__ == "__main__":
    main()
