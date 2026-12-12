"""Tiny notes CLI. Notes live in notes.json next to the current directory."""
import json
import sys
from pathlib import Path

STORE = Path("notes.json")


def load():
    if not STORE.exists():
        return []
    return json.loads(STORE.read_text(encoding="utf-8"))


def save(notes):
    STORE.write_text(json.dumps(notes, indent=2), encoding="utf-8")


def add(text):
    notes = load()
    next_id = max((n["id"] for n in notes), default=0) + 1
    notes.append({"id": next_id, "text": text})
    save(notes)
    print(f"Added note {next_id}")


def list_notes():
    for n in load():
        print(f"{n['id']}: {n['text']}")


def main(argv):
    if len(argv) >= 2 and argv[0] == "add":
        add(" ".join(argv[1:]))
    elif argv == ["list"]:
        list_notes()
    else:
        print("usage: notes.py add TEXT | list", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
