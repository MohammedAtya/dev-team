"""Build a self-contained Python installer with only the six skills and MIT license."""

from pathlib import Path
import sys
from zipfile import ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]


def build(output):
    sources = {"__main__.py": ROOT / "install.py", "LICENSE": ROOT / "LICENSE"}
    for source in sorted((ROOT / ".agents/skills").rglob("*.md")):
        sources[source.relative_to(ROOT).as_posix()] = source
    with ZipFile(output, "w") as archive:
        for name, source in sources.items():
            # Fixed timestamps allow a checkout of the tag to reproduce the archive.
            archive.writestr(ZipInfo(name), source.read_bytes())


if __name__ == "__main__":
    build(Path(sys.argv[1]))
