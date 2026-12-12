"""Tiny notes CLI. Notes live in notes.json next to the current directory."""
import json
import sys
from pathlib import Path

STORE = Path("notes.json")
USAGE = "usage: notes.py add TEXT | list | search TERM | delete ID"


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


def search(term):
    needle = term.casefold()
    for n in load():
        if needle in n["text"].casefold():
            print(f"{n['id']}: {n['text']}")


def delete(raw_id):
    if not (raw_id.isascii() and raw_id.isdigit()):
        print(f"error: invalid note id '{raw_id}'", file=sys.stderr)
        return 1
    try:
        note_id = int(raw_id)
    except ValueError:  # too many digits for int(); no note can have this id
        print(f"error: no note with id {raw_id}", file=sys.stderr)
        return 1
    notes = load()
    remaining = [n for n in notes if n["id"] != note_id]
    if len(remaining) == len(notes):
        print(f"error: no note with id {note_id}", file=sys.stderr)
        return 1
    save(remaining)
    print(f"Deleted note {note_id}")
    return 0


def main(argv):
    if len(argv) >= 2 and argv[0] == "add":
        add(" ".join(argv[1:]))
    elif argv == ["list"]:
        list_notes()
    elif len(argv) >= 2 and argv[0] == "search":
        search(" ".join(argv[1:]))
    elif len(argv) == 2 and argv[0] == "delete":
        return delete(argv[1])
    else:
        print(USAGE, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
