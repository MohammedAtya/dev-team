"""Validate saved project knowledge and list the entries relevant to a task."""

import argparse
from datetime import date
import json
import os
from pathlib import Path
import re
import stat
import unicodedata


MAX_BYTES = 32 * 1024
MAX_ENTRIES = 50
MAX_ID = 64
MAX_VALUE = 500
MAX_DISPLAY = 160
KINDS = ("decision", "convention", "lesson")
REQUIRED = ("Kind", "Fact", "Why", "Source", "Confirmed")
ENTRY_ID = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")
FIELD = re.compile(rf"- ({'|'.join(REQUIRED)}|Paths):(?: (.*))?")
# Unusual characters that render as nothing, joiners that do not sit singly between visible ones,
# and repeated emoji selectors.
INVISIBLE = re.compile(
    "[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u2065\u2800\u3164\ufe00-\ufe0e\uffa0\ufff0-\ufff8"
    "\U000e0000-\U000e0fff]"
    r"|(?<![^\s\u200c\u200d\ufe0f])(?<![^\s\u200c\u200d\ufe0f]\ufe0f)[\u200c\u200d]"
    r"|[\u200c\u200d](?![^\s\u200c\u200d\ufe0f])|\ufe0f{2}"
)
# A backstop for well-known formats. Errors never repeat the matched text.
CREDENTIAL = re.compile(
    # A header with key material after it, or at the end of a pasted line. Prose can name the header.
    r"-----BEGIN [A-Z0-9 ]{0,40}PRIVATE KEY(?: BLOCK)?-----(?=\s*$|(?:\s|\\n)*[A-Za-z0-9+/=]{16})"
    r"|(?<![A-Za-z0-9])(?:"
    r"(?:AKIA|ASIA)[A-Z0-9]{16}(?![A-Za-z0-9])"
    r"|gh[opusr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9]{20,}"
    r"|sk-(?:(?:or-v1-)?[0-9a-f]{32}|(?=[\w-]{0,99}[0-9])(?=[\w-]{0,99}[A-Z])[\w-]{20,200})"
    # These alphabets also fit lowercase identifiers, so ask for a capital letter.
    r"|(?:gl(?:pat|rt)-|dckr_pat_|hvs\.|pypi-|GOCSPX-|ya29\.)(?=[\w-]{0,99}[A-Z])[\w-]{20,200}"
    r"|xox[a-z]-[0-9][\w-]{19,200}|xapp-[0-9]-[\w-]{20,200}|hooks\.slack\.com/services/T\w+/B\w+/\w{16,}"
    r"|[rs]k_(?:live|test)_[A-Za-z0-9]{16,}|whsec_[A-Za-z0-9+/=]{24,}|AIza[\w-]{35}"
    r"|npm_[A-Za-z0-9]{36}|lin_api_[A-Za-z0-9]{30,}|hf_[A-Za-z0-9]{30,}"
    r"|dop_v1_[0-9a-f]{32,}|shp(?:at|ca|pa|ss)_[0-9a-fA-F]{32}"
    r"|SG\.[\w-]{22}\.[\w-]{43}|eyJ[\w-]{8,2000}\.eyJ[\w-]{8,})"
    # A URL password, unless it is a variable, a stock word or the user name, or the host is local.
    r"|://([^\s/:@]*):(?![$<{\[*]|%[(s]|(?:\1|"
    r"(?i:pass(?:wd|word)?|pwd|secret|token|changeme|guest|postgres|redacted|x{4,}))@)"
    r"(?P<password>[^\s/]+)@(?!127\.|0\.0\.0\.0)(?=[\w-]+\.\w|\[(?!::1\]))"
    r"|(?i:bearer\s+|(?:password|passwd|secret|token|(?:api|access|account)[_-]?key)[\"'`]?\s*[:=]\s*[\"'`]?)"
    r"(?:[0-9a-f]{32}|(?=\S{0,99}[0-9])(?=\S{0,99}[a-z])(?=\S{0,99}[A-Z])(?P<assigned>[A-Za-z0-9+/=_-]{16,200}))"
)
PLACEHOLDER = re.compile(r"(?i)x{6}|(?<![a-z0-9])your|example|placeholder")


def has_credential(line):
    # An invisible character inside a token must not hide it.
    line = re.sub("[\u200c\u200d\ufe0f]", "", line)
    match = CREDENTIAL.search(line)
    while match:
        value = match["assigned"]
        secret = value or match["password"] or match[0][:32]
        # Identifiers and file paths are mostly words. Random values are not.
        if (not PLACEHOLDER.search(secret)
                and (not value or sum(map(len, re.findall("[a-z]{3,}", value))) < 0.4 * len(value))):
            return True
        # A harmless match can still contain a token, so move on by one character only.
        match = CREDENTIAL.search(line, match.start() + 1)
    return False


def split_path(value):
    """Return the segments of a project-relative POSIX path, without a trailing slash."""
    segments = value[:-1].split("/") if value.endswith("/") else value.split("/")
    if (re.match(r"[A-Za-z]:", value) or re.search(r"[\\*?\[\]{}]", value)
            or any(not segment.strip() or segment in (".", "..") for segment in segments)):
        raise ValueError("paths must be relative to the project, use / and contain no '.', '..' or glob")
    return segments


def find_hidden(text):
    """Return the index of the first refused character, or None."""
    match = INVISIBLE.search(text)
    hidden = [match.start()] if match else []
    hidden += (index for index, char in enumerate(text)
               if char not in "\u200c\u200d" and unicodedata.category(char) in ("Cc", "Cf", "Cs", "Zl", "Zp"))
    return min(hidden, default=None)


def display(path):
    """Shorten a path and escape it for a terminal."""
    text = "".join(char if char.isprintable() else ascii(char)[1:-1] for char in str(path))
    return text if len(text) <= MAX_DISPLAY else "..." + text[-MAX_DISPLAY:]


def parse_value(name, value):
    if not value:
        raise ValueError(f"{name} needs a value")
    if len(value) > MAX_VALUE:
        raise ValueError(f"{name} is longer than {MAX_VALUE} characters")
    if name == "Kind" and value not in KINDS:
        raise ValueError(f"Kind must be one of {', '.join(KINDS)}")
    if name == "Confirmed":
        try:
            if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
                raise ValueError
            date.fromisoformat(value)
        except ValueError:
            raise ValueError("Confirmed must be a real date written as YYYY-MM-DD") from None
    if name == "Paths":
        return ["/".join(split_path(path.strip())) for path in value.split(",")]
    return value


def parse(data):
    """Return every entry from the file's bytes, or raise ValueError without quoting them."""
    if len(data) > MAX_BYTES:
        raise ValueError(f"file is larger than {MAX_BYTES} bytes")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        number = error.object.count(b"\n", 0, error.start) + 1
        raise ValueError(f"line {number}: not valid UTF-8") from None
    lines = text.replace("\r\n", "\n").split("\n")

    for number, line in enumerate(lines, 1):
        hidden = find_hidden(line)
        if hidden is not None:
            raise ValueError(f"line {number}: column {hidden + 1} has U+{ord(line[hidden]):04X}, "
                             "a control, invisible or misplaced joining character")
        if has_credential(line):
            raise ValueError(f"line {number}: looks like a credential. Remove it, or reword the line "
                             "if it is not a real credential. Rotate a real one.")
        if "<!--" in line:
            raise ValueError(f"line {number}: HTML comments are not allowed")

    content = [(number, line) for number, line in enumerate(lines, 1) if line.strip()]
    if not content or content[0][1] != "# Project knowledge":
        raise ValueError(f"line {content[0][0] if content else 1}: expected '# Project knowledge'")

    entries = {}
    starts = {}
    fields = None
    for number, line in content[1:]:
        try:
            if line.startswith("## "):
                entry_id = line[3:]
                if len(entry_id) > MAX_ID or not ENTRY_ID.fullmatch(entry_id):
                    raise ValueError(f"entry IDs use lowercase words and hyphens, up to {MAX_ID} characters")
                if entry_id in entries:
                    raise ValueError(f"duplicate entry ID, first used on line {starts[entry_id]}")
                if len(entries) == MAX_ENTRIES:
                    raise ValueError(f"more than {MAX_ENTRIES} entries")
                fields = entries[entry_id] = {}
                starts[entry_id] = number
                continue
            match = FIELD.fullmatch(line)
            if not match or fields is None:
                raise ValueError("expected '## entry-id' or a documented '- Field: value' under an entry")
            name = match[1]
            if name in fields:
                raise ValueError(f"{name} appears twice in this entry")
            fields[name] = parse_value(name, (match[2] or "").strip())
        except ValueError as error:
            raise ValueError(f"line {number}: {error}") from None

    for entry_id, fields in entries.items():
        missing = [name for name in REQUIRED if name not in fields]
        if missing:
            raise ValueError(f"line {starts[entry_id]}: entry needs {', '.join(missing)}")
    return [
        {"id": entry_id, **{name.lower(): fields[name] for name in REQUIRED}, "paths": fields.get("Paths", [])}
        for entry_id, fields in entries.items()
    ]


def check_type(path, is_expected_type, description):
    entry = path.lstat()
    if stat.S_ISLNK(entry.st_mode) or getattr(entry, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError(f"{display(path)} is a symlink or reparse point")
    if not is_expected_type(entry.st_mode):
        raise ValueError(f"{display(path)} must be a {description}")
    return entry


def read_bytes(path):
    """Read one regular file up to the size limit without following a symlink."""
    original = check_type(path, stat.S_ISREG, "regular file")
    flags = os.O_RDONLY
    for name in ("O_NOFOLLOW", "O_NONBLOCK", "O_BINARY"):
        flags |= getattr(os, name, 0)
    with os.fdopen(os.open(path, flags), "rb") as source:
        if not os.path.samestat(original, os.fstat(source.fileno())):
            raise ValueError(f"{display(path)} changed while opening. Try again.")
        return source.read(MAX_BYTES + 1)


def is_missing(project, path):
    """Report a path that does not exist or resolves outside the project."""
    target = Path(os.path.realpath(project / path))
    return project not in (target, *target.parents) or not os.path.exists(target)


def overlaps(first, second):
    shared = min(len(first), len(second))
    return first[:shared] == second[:shared]


def load(project, candidate=None, kinds=(), paths=()):
    """Return the validated file's selected entries and remaining capacity."""
    if any(find_hidden(path) is not None for path in paths):
        raise ValueError("--path contains a control, invisible or misplaced joining character")
    wanted = [split_path(path) for path in paths]
    project = Path(os.path.realpath(project))
    if not project.is_dir():
        raise ValueError(f"{display(project)} is not a project directory")

    path = candidate or project / ".dev-team" / "knowledge.md"
    data = None
    try:
        # A candidate replaces the saved file, so its destination must be safe as well.
        check_type(project / ".dev-team", stat.S_ISDIR, "directory")
    except FileNotFoundError:
        pass
    try:
        data = read_bytes(path)
    except FileNotFoundError:
        if candidate:
            raise ValueError(f"{display(path)} does not exist") from None
    try:
        entries = parse(data) if data is not None else []
    except ValueError as error:
        raise ValueError(f"{display(path)}: {error}") from None

    selected = [
        {**entry, "missing_paths": [item for item in entry["paths"] if is_missing(project, item)]}
        for entry in entries
        if (not kinds or entry["kind"] in kinds)
        and (not wanted or not entry["paths"]
             or any(overlaps(item.split("/"), path) for item in entry["paths"] for path in wanted))
    ]
    return {
        "status": "absent" if data is None else "ok",
        "total": len(entries),
        "capacity": {"entries": MAX_ENTRIES - len(entries), "bytes": MAX_BYTES - len(data or b"")},
        "entries": selected,
    }


class Parser(argparse.ArgumentParser):
    def error(self, _message):
        self.fail("invalid arguments. Use --help for command syntax.")

    def fail(self, message):
        self.exit(2, f"{self.prog}: {message}\n")


class StoreOnce(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest) is not None:
            parser.fail(f"{option_string} may only be specified once")
        setattr(namespace, self.dest, values)


def main():
    parser = Parser(prog="knowledge.py", description=__doc__, allow_abbrev=False)
    parser.add_argument("--project", type=Path, action=StoreOnce, metavar="DIR",
                        help="project root (default: working directory)")
    parser.add_argument("--file", type=Path, action=StoreOnce, metavar="CANDIDATE",
                        help="validate a proposed replacement instead of the saved file")
    parser.add_argument("--kind", choices=KINDS, action="append", default=[], help="repeat to include more kinds")
    parser.add_argument("--path", action="append", default=[],
                        help="project-relative path related to the task, repeatable")
    args = parser.parse_args()
    try:
        result = load(args.project or Path.cwd(), args.file, args.kind, args.path)
    except OSError as error:
        parser.fail(f"{display(error.filename or 'file')}: {error.strerror or 'cannot be read'}")
    except ValueError as error:
        parser.fail(error)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
