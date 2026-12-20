#!/usr/bin/env python3
"""Pace records and projects: create, read back and search.

Formats: record-1 (files in Record/) and project-1 (the "Pace project.md" file
in a project folder). Standard library only; Python 3.9 or later.

Plain help, including how to do all of this by hand:
Product/Help/records.md, Product/Help/record-format.md, Product/Help/projects.md,
Product/Help/confirmations.md.

Every command prints one JSON object. "status" is the honest outcome and
"message" says it in plain words. Exit code 0 means the command did what it
was asked and the result is confirmed; 2 means the command line could not be
read, and nothing was done; 1 means anything else.
"""

from __future__ import annotations

import argparse
import datetime as dt
import errno
import hashlib
import json
import os
import re
import secrets
import stat
import string
import sys
import time
import unicodedata
from pathlib import Path

try:
    from zoneinfo import ZoneInfo
except ImportError:  # Python 3.8 cannot read time zones
    ZoneInfo = None

RECORD_FORMAT = "record-1"
PROJECT_FORMAT = "project-1"
RECORD_DIR = "Record"
PROJECTS_DIR = "1 Projects"
# Release 3.11.0 numbered the folders people open, so they sort above Pace's other folders. Records saved before then name them as they were.
RENAMED_FOLDERS = {"Projects": PROJECTS_DIR, "Views": "2 Views", "My add-ins": "3 My add-ins"}
WORKING_DIR = "Documents"  # where a project kept its files before 3.22.0; a project not moved over yet still does
ARCHIVE_DIR = "Archive"  # what a version replaced, and closed projects; any folder named Archive, numbered or not, is one
# From 3.22.0 a project's folder in 1 Projects/ holds only the owner's files. Pace's own pages about a project, its
# Pace project.md first, are kept in a folder with the same name and place in Project info/, which the tools read to
# find projects. A project not moved over yet keeps its Pace project.md in its own folder and is read as before.
INFO_DIR = "Project info"
FINAL_DIR = "Final"          # what went out: a dated copy of the latest version of each thing, made when first needed
SOURCES_DIR = "Sources"      # what other people sent, kept as received
CONTRACTS_DIR = "Contracts"  # inside a project's folder in Project info/, the working pages of its contracts
VISION_FILE = "Vision.md"
MOVES_FILE = "Moves.csv"     # in Project info/: every move the tools make, so a path a record wrote is followed
MOVES_BACKUP_DIR = "Moves backup"  # in Project info/: each text file whose links shorten updated, as it was, for undo
MOVES_HEADER = ("step", "unit", "action", "old_path", "new_path", "size", "sha256", "done_at", "flag")
# From 3.16.0 the folders in 1 Projects/ are numbered, so each keeps its place as more are added: a project folder
# starts with its two-digit number, a full stop and a space, such as 02. Budget 2027, from 01 at the top and from 02
# inside a project, where 01 was its Documents/ and stays kept for it. Pages and chat show a project's name without its number. The
# full stop keeps a name that starts with digits, such as 24 Hour Fitness or 2026 Tax return, from reading as a number.
NUMBERED_FOLDER = re.compile(r"([0-9]{2})\. (.+)", re.S)
DOCUMENTS_NUMBER = 1
HIGHEST_NUMBER = 99
PROJECT_FILE = "Pace project.md"

ID = r"[a-z0-9]+(?:-[a-z0-9]+)*"
PROJECT_ID = re.compile(rf"^{ID}$")
REQUEST = re.compile(rf"^(\d{{8}}T\d{{6}}Z)--({ID})--([a-z0-9]{{6}})$")
REQUEST_START = re.compile(rf"^(\d{{8}}T\d{{6}}Z)--({ID})--([a-z0-9]{{6}})")
KEY_LINE = re.compile(r"^([a-z][a-z0-9-]*):(.*)$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_ZONE_LINE = re.compile(r"^\s*(?:[-*]\s+)?time zone:(.*)$", re.I)
TIME_ZONE_PART = "time-zone"  # the id of Pace.md's part Time zone, from its heading, where its Time zone line goes
ZONE_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_+-]*(?:/[A-Za-z0-9_+-]+)*$")  # written as a time zone's name is: Pacific/Auckland
OWNER_LINE = re.compile(r"^owner\s*:\s*(.*)$", re.I)  # one line of the part The owner's name, once tidied
OWNER_PART = "the-owner-s-name"  # that part's id, from its heading, whichever apostrophe it is written with
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December")
MAX_ID = 40
MAX_RECORD_BYTES = 64 * 1024
DUPLICATE_WINDOW = dt.timedelta(days=7)
NO_PROJECT = "none"

KINDS = (
    "note",         # something worth keeping that fits no other kind
    "decision",     # an owner decision
    "action",       # a dated action or follow-up
    "person-note",  # a note about a named person
    "figure",       # a reported figure with its definition and source
    "result",       # a work result
    "change",       # a project change
    "withdrawal",   # an earlier record no longer stands
)
SPECIAL_KINDS = ("confirmation", "approval-reference")
LATER_KINDS = ("approval",)  # Old undeclared kind; never means confirmation.
ORIGINS = ("owner", "person", "source", "agent")
CAPTURED = ("as-we-go", "at-end")
ACTION_STATES = ("open", "done", "cancelled")
PROJECT_FIELDS = ("owner", "target", "status")  # set by a change record; the latest one that sets each stands
# How an action is ranked: whether it is important, the objective it sits under, whether the owner flagged it urgent,
# and its place in its project's ranked list. Each is optional and belongs only on an action.
PRIORITY_FIELDS = ("important", "objective", "urgent", "rank")
OBJECTIVE_MAX = 120  # characters in an objective: a short name, not a description
REPEATABLE = ("subject", "source")
RECORD_ORDER = (
    "format", "request", "created", "project", "kind", "subject", "from",
    "who", "words", "source", "by", "captured", "corrects", "separate-from", "start", "due", "owed-by",
    "for", "state", "important", "objective", "urgent", "rank",
    "owner", "target", "status", "value", "unit", "period", "definition",
    "act", "act-file", "act-sha256", "confirmation-request",
    "approval-system", "approval-approver", "approval-decision", "approval-time", "approval-reference",
)
PROJECT_ORDER = ("format", "id", "parent", "created", "by")
IGNORED_NAMES = {".gitkeep", "desktop.ini", ".ds_store", "thumbs.db"}
TEMP_PREFIX = ".pace-tmp-"
# Archiving moves finished work, unchanged and under the same name, into the folder for the year and month in its
# request id, such as Record/2026/07/. Nothing else ever moves a record, and every new record is saved directly in Record/.
YEAR_FOLDER = re.compile(r"^\d{4}$")
MONTH_FOLDER = re.compile(r"^(?:0[1-9]|1[0-2])$")
UTC = dt.timezone.utc
ALPHABET = string.ascii_lowercase + string.digits

CLOUD_NOTE = "Checked on this computer's copy; arrival in any cloud copy is a separate check."
TEMP_NOTE = "It is harmless and Pace does not use it; someone with delete rights can delete it."


class PartialPlacement(OSError):
    """The destination was created but writing its content failed."""


class NoPaceFolder(Exception):
    """No Pace folder was given or found."""


class CommandLineError(Exception):
    """A command line that could not be read; the message says why."""


class Parser(argparse.ArgumentParser):
    """An argument parser that reports a command line it cannot read as one JSON result, as Pace's tools report every
    other outcome, rather than as usage text; each tool's main() reads its command line with read_command_line."""

    def error(self, message):
        raise CommandLineError(f"{self.prog}: {message}")


def read_command_line(parser: argparse.ArgumentParser, argv) -> tuple:
    """(args, None), or (None, a not-run result) when the command line could not be read, before anything was read or
    changed. A tool prints that result and returns 2."""
    try:
        return parser.parse_args(argv), None
    except CommandLineError as error:
        return None, {"status": "not-run", "message": f"Not run: the command line could not be read ({error}). Nothing "
                      "was read or changed; run it with --help to see its options."}


# ---------------------------------------------------------------- basics

def now_utc() -> dt.datetime:
    return dt.datetime.now(UTC).replace(microsecond=0)


def parse_time(text: str):
    value = (text or "").strip()
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def parse_date(text: str):
    """A real calendar day written like 2026-11-05, or None."""
    if not DATE.match(text or ""):
        return None
    try:
        return dt.date.fromisoformat(text)
    except ValueError:
        return None


def request_time(request: str) -> dt.datetime:
    match = REQUEST.match(request) or REQUEST_START.match(request)
    return dt.datetime.strptime(match.group(1), "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)


def is_request(text) -> bool:
    """A request id whose time is a real date and time, such as 20261022T221500Z, never 20260931T221500Z."""
    if not REQUEST.match(text or ""):
        return False
    try:
        request_time(text)
    except ValueError:
        return False
    return True


def local_text(moment: dt.datetime) -> str:
    return moment.astimezone().replace(microsecond=0).isoformat()


def valid_project_id(value: str) -> bool:
    return bool(PROJECT_ID.match(value or "")) and len(value) <= MAX_ID and value != NO_PROJECT


def make_request(project: str, at: dt.datetime | None = None) -> str:
    moment = (at or now_utc()).astimezone(UTC)
    tail = "".join(secrets.choice(ALPHABET) for _ in range(6))
    return f"{moment:%Y%m%dT%H%M%SZ}--{project}--{tail}"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def tidy_value(value: str) -> str:
    """One canonical form for a header value: trimmed lines, no blank lines."""
    lines = [line.strip() for line in str(value).replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    return "\n".join(line for line in lines if line)


def tidy_body(body: str) -> str:
    lines = [line.rstrip() for line in str(body).replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    return "\n".join(lines).strip("\n")


# ---------------------------------------------------------------- the file shape

def render(fields: dict, body: str, order) -> bytes:
    lines = ["---"]
    keys = [key for key in order if key in fields] + sorted(key for key in fields if key not in order)
    for key in keys:
        for value in fields[key]:
            parts = value.split("\n")
            lines.append(f"{key}: {parts[0]}")
            lines.extend("  " + part for part in parts[1:])
    lines.append("---")
    text = "\n".join(lines) + "\n"
    if body:
        text += "\n" + body + "\n"
    return text.encode("utf-8")


def parse(data: bytes):
    """Return (fields, body, problems). fields maps key -> list of values."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None, "", ["not readable as UTF-8 text"]
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if not lines or lines[0].strip() != "---":
        return None, "", ["does not start with a '---' header line"]
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        return None, "", ["header has no closing '---' line"]
    fields: dict = {}
    problems = []
    last = None
    for line in lines[1:end]:
        if not line.strip():
            continue
        if line[:1] in (" ", "\t"):
            if last is None:
                problems.append("continuation line before any field")
            else:
                fields[last][-1] += "\n" + line
            continue
        match = KEY_LINE.match(line)
        if not match:
            problems.append(f"unrecognised header line: {line[:60]!r}")
            last = None
            continue
        last = match.group(1)
        fields.setdefault(last, []).append(match.group(2))
    fields = {key: [tidy_value(v) for v in values] for key, values in fields.items()}
    body = tidy_body("\n".join(lines[end + 1:]))
    return fields, body, problems


def one(fields: dict, key: str) -> str:
    values = fields.get(key) or []
    return values[0] if values else ""


def header_problems(fields: dict) -> list:
    """Values that would break the header: a continuation line of just '---' ends it early."""
    return [f"{key} has a line that is just '---', which would end the header early; "
            "write that line another way or put it in the text below the header"
            for key in sorted(fields)
            if any(part.strip() == "---" for value in fields[key] for part in value.split("\n")[1:])]


def read_back_problems(data: bytes, fields: dict, body: str) -> list:
    """Why these bytes would not read back as exactly these fields and text. Empty means they do."""
    parsed, parsed_body, problems = parse(data)
    if parsed is None:
        return problems
    differ = sorted(key for key in set(parsed) | set(fields) if parsed.get(key) != fields.get(key))
    if differ:
        problems.append(f"{', '.join(differ)} would read back differently")
    if parsed_body != body:
        problems.append("the text would read back differently")
    return problems


# ---------------------------------------------------------------- record rules

def record_problems(fields: dict, body: str, stem: str | None = None) -> list:
    """Everything wrong with a record-1 record. Empty means it follows record-1."""
    out = []
    fmt = one(fields, "format")
    if fmt != RECORD_FORMAT:
        out.append(f"format is {fmt!r}, not {RECORD_FORMAT!r}")
        return out
    out.extend(header_problems(fields))
    for key, values in fields.items():
        if key not in REPEATABLE and len(values) > 1:
            out.append(f"{key} appears more than once")
    request = one(fields, "request")
    match = REQUEST.match(request)
    if not match:
        out.append("request is missing or not in the form <time>--<project>--<6 letters or digits>")
    elif not is_request(request):
        out.append("the time in request is not a real date and time")
    elif stem is not None and request != stem:
        out.append(f"request {request!r} does not match the file name {stem!r}")
    created = one(fields, "created")
    if not created:
        out.append("created is missing")
    elif parse_time(created) is None:
        out.append("created is not a date and time with a UTC offset")
    project = one(fields, "project")
    if project != NO_PROJECT and not valid_project_id(project):
        out.append("project is missing or not a project id (or 'none')")
    elif match and match.group(2) != project:
        out.append(f"project {project!r} does not match the request's project {match.group(2)!r}")
    subjects = [s for s in fields.get("subject", []) if s]
    if not subjects:
        out.append("at least one subject is needed")
    kind = one(fields, "kind")
    if kind in LATER_KINDS:
        out.append(f"kind {kind!r} is not part of record-1; it is defined by later help")
    elif kind not in KINDS + SPECIAL_KINDS:
        out.append(f"kind {kind!r} is not one of: {', '.join(KINDS)}")
    origin = one(fields, "from")
    if origin not in ORIGINS:
        out.append(f"from must be one of: {', '.join(ORIGINS)}")
    if origin in ("owner", "person") and not one(fields, "words"):
        out.append(f"from {origin} needs their words")
    if origin == "person" and not one(fields, "who"):
        out.append("from person needs who said it")
    if origin == "source" and not fields.get("source"):
        out.append("from source needs at least one source")
    if not one(fields, "by"):
        out.append("by (the agent or person who wrote the record) is missing")
    captured = one(fields, "captured")
    if captured and captured not in CAPTURED:
        out.append(f"captured must be one of: {', '.join(CAPTURED)}")
    corrects = one(fields, "corrects")
    if corrects:
        corrected = REQUEST.match(corrects)
        if not corrected or not is_request(corrects):
            out.append("corrects is not a request id")
        elif corrects == request:
            out.append("a record cannot correct itself")
        elif match and corrected.group(2) != match.group(2):
            out.append("a correction must stay in the same project as the record it corrects")
    if kind == "withdrawal" and not corrects:
        out.append("a withdrawal needs corrects (the record it withdraws)")
    for key in ("start", "due"):
        day = one(fields, key)
        if day and parse_date(day) is None:
            out.append(f"{key} must be a real date like 2026-11-05, not {day!r}")
    state = one(fields, "state")
    if state and kind != "action":
        out.append("state belongs only on an action")
    elif state and state not in ACTION_STATES:
        out.append(f"state must be one of: {', '.join(ACTION_STATES)}")
    if kind in SPECIAL_KINDS:
        for key in ("act", "act-file", "act-sha256"):
            if not one(fields, key):
                out.append(f"{kind} needs {key}")
        if not re.fullmatch(r"[0-9a-f]{64}", one(fields, "act-sha256")):
            out.append("act-sha256 must be a SHA-256 fingerprint")
        if not fields.get("source"):
            out.append(f"{kind} needs a source reference")
        if kind == "confirmation" and (origin != "owner" or not one(fields, "words")):
            out.append("confirmation needs the owner's own current words")
        if kind == "approval-reference":
            for key in ("confirmation-request", "approval-system", "approval-approver",
                        "approval-decision", "approval-time", "approval-reference"):
                if not one(fields, key):
                    out.append(f"approval-reference needs {key}")
            if one(fields, "approval-system") not in ("teams", "power-automate"):
                out.append("approval-system must be teams or power-automate")
            if one(fields, "approval-decision") not in ("accepted", "declined"):
                out.append("approval-decision must be accepted or declined")
            if not REQUEST.match(one(fields, "confirmation-request")):
                out.append("confirmation-request must be a request id")
            if parse_time(one(fields, "approval-time")) is None:
                out.append("approval-time needs a date and time with a UTC offset")
    if kind == "figure":
        for key in ("value", "period", "definition"):
            if not one(fields, key):
                out.append(f"a figure needs {key}")
        if not fields.get("source") and origin not in ("owner", "person"):
            out.append("a figure needs a source, or the words of whoever reported it")
    if not body:
        out.append("the record has no text below the header")
    return out


def project_field_problems(fields: dict) -> list:
    """What is wrong with owner, target or status on a record about to be saved.

    On a change record they set its project's owner, target and status, so a new record carries them only
    there, for a real project, with a real target date. Records already saved are not judged by this: a
    record-1 reader keeps any extra header line, and only a change record's lines are given this meaning."""
    out = []
    kind, project = one(fields, "kind"), one(fields, "project")
    present = [key for key in PROJECT_FIELDS if one(fields, key)]
    if present and kind != "change":
        out.extend(f"{key} sets a project's {key}, so it belongs only on a change record" for key in present)
    elif present and project == NO_PROJECT:
        out.append("owner, target and status are set for a project, so the record needs one")
    target = one(fields, "target")
    if target and target != NO_PROJECT and parse_date(target) is None:
        out.append(f"target must be a real date like 2026-11-05, or none, not {target!r}")
    return out


def priority_value(key: str, value: str) -> tuple:
    """One of an action's priority fields in the form it is saved in, and what is wrong with it, as (value, problem).

    important is yes or no; urgent is only ever yes, and left out when it is not; rank is a whole number from 1; an
    objective is a short name on one line. Letter case and leading zeros are tidied: "Yes" is saved as yes, "02" as 2."""
    text = tidy_value(value)
    if key in ("important", "urgent"):
        word = text.lower()
        allowed = ("yes", "no") if key == "important" else ("yes",)
        if word in allowed:
            return word, None
        if key == "urgent":
            return text, f"urgent is only ever yes, and left out when the action is not urgent, not {text!r}"
        return text, f"important must be yes or no, not {text!r}"
    if key == "rank":
        if re.fullmatch(r"[0-9]+", text) and int(text) >= 1:
            return str(int(text)), None
        return text, f"rank must be a whole number from 1, its place in its project's ranked list, not {text!r}"
    if "\n" in text:
        return text, "objective must be a short name on one line"
    if len(text) > OBJECTIVE_MAX:
        return text, f"objective must be a short name of at most {OBJECTIVE_MAX} characters, not {len(text)}"
    return text, None


def priority_field_problems(fields: dict) -> list:
    """What is wrong with important, objective, urgent or rank on a record about to be saved.

    They rank an action, so they belong only on one. As with a project's fields, records already saved are not judged by
    this: a record-1 reader keeps any extra header line."""
    present = [key for key in PRIORITY_FIELDS if one(fields, key)]
    if present and one(fields, "kind") != "action":
        return [f"{key} belongs only on an action" for key in present]
    return [problem for key in present for problem in [priority_value(key, one(fields, key))[1]] if problem]
def start_problems(fields: dict) -> list:
    """What is wrong with start on a record about to be saved: it belongs only on an action, and never after its due day.

    Like project_field_problems, this judges only a record being saved, never one already saved."""
    start, due = one(fields, "start"), one(fields, "due")
    if not start:
        return []
    if one(fields, "kind") != "action":
        return ["start is the day work on an action needs to begin, so it belongs only on an action"]
    begins, ends = parse_date(start), parse_date(due)
    if begins and ends and begins > ends:
        return [f"start ({start}) is after due ({due}); give a start on or before the due day, or none"]
    return []


def is_newer_format(fields) -> bool:
    fmt = one(fields or {}, "format")
    match = re.match(r"^record-(\d+)$", fmt)
    return bool(match) and int(match.group(1)) > 1


def content_key(fields: dict, body: str, keep_identity: bool):
    """What a record says. Identity keys are compared separately or not at all."""
    skip = {"created"} if keep_identity else {"created", "request", "by", "captured", "separate-from"}
    items = tuple(sorted((key, tuple(values)) for key, values in fields.items() if key not in skip))
    return items, body


# ---------------------------------------------------------------- placing and reading

def read_back(path: Path) -> bytes:
    return path.read_bytes()


# Temporary files this command could not delete; main() names them in the result.
KEPT_TEMP_FILES: list = []


def holds_temp_file(folder: Path) -> bool:
    """True when folder holds a temporary file that a save did not remove."""
    try:
        with os.scandir(folder) as entries:
            return any(entry.name.startswith(TEMP_PREFIX) for entry in entries)
    except OSError:
        return False


def place_new(path: Path, data: bytes, direct: bool = False) -> str:
    """Create path holding data, only if nothing is there. Returns 'placed' or 'exists'.

    Uses a temporary file linked into place, so a reader never sees half a file.
    If linking is not supported, falls back to an exclusive create.

    A folder may let files be created but not deleted, and then every temporary
    file stays. So when the folder already holds one (or direct is asked for),
    the file is created directly with no temporary file; the caller's read-back
    still checks it. A temporary file that cannot be deleted goes in KEPT_TEMP_FILES.
    """
    if direct or holds_temp_file(path.parent):
        return _place_exclusive(path, data)
    tmp = path.with_name(f"{TEMP_PREFIX}{path.stem}-{os.getpid()}-{secrets.token_hex(4)}")
    try:
        with open(tmp, "xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(tmp, path)
            return "placed"
        except FileExistsError:
            return "exists"
        except (NotImplementedError, OSError):
            if path.exists():
                return "exists"
    finally:
        try:
            tmp.unlink()
        except FileNotFoundError:
            pass
        except OSError:
            if tmp.exists():
                KEPT_TEMP_FILES.append(tmp)
    return _place_exclusive(path, data)


def _place_exclusive(path: Path, data: bytes) -> str:
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o644)
    except FileExistsError:
        return "exists"
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    except OSError as error:
        raise PartialPlacement(str(error)) from error
    return "placed"


def pace_folder(given: str | None) -> Path:
    if given:
        return Path(given).expanduser().resolve()
    env = os.environ.get("PACE_FOLDER")
    if env:
        return Path(env).expanduser().resolve()
    here = Path(__file__).resolve().parents[2]
    if (here / "Pace.md").is_file() and (here / RECORD_DIR).is_dir():
        return here
    raise NoPaceFolder("Say which Pace folder to use with --pace <folder> (or set PACE_FOLDER).")


def given_file(pace: Path, given) -> Path:
    """A file named on the command line. A relative path starts from the Pace folder, as the help shows."""
    path = Path(given).expanduser()
    return (path if path.is_absolute() else pace / path).resolve()


def owner_time_zone(pace: Path) -> tuple:
    """The time zone a "Time zone:" line in Pace.md names, as (name, zone), or (None, None) when none is named.

    Raises ValueError, in plain words, when a zone is named but cannot be used here; it is never guessed.
    """
    try:
        text = (pace / "Pace.md").read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return None, None
    except (OSError, UnicodeDecodeError) as error:
        raise ValueError(f"Pace.md could not be read to find it ({error})") from None
    names = time_zone_names(text)
    if not names:
        return None, None
    if len(names) > 1:
        raise ValueError(f"Pace.md names more than one ({', '.join(names)}); keep one Time zone line")
    name = names[0]
    if ZoneInfo is None:
        raise ValueError(f"Pace.md names {name}, but Python {sys.version_info[0]}.{sys.version_info[1]} cannot read time zones; "
                         "Python 3.9 or later is needed")
    try:
        return name, ZoneInfo(name)
    except (KeyError, ValueError, OSError):
        raise ValueError(f"Pace.md names {name!r}, which this computer does not know as a time zone; use a name such as "
                         "Pacific/Auckland, and on Windows install Python's tzdata package") from None


def time_zone_names(text: str) -> list:
    """The time zones the Time zone lines of Pace.md name, without repeats.

    The lines in its part called Time zone, where Pace.md says to add one, are read as they are. A line anywhere else
    that starts "Time zone:", such as a standing instruction about the time to use in emails, is read only when that part
    names none and it is written as a time zone's name is, as a line added before that part was there would be."""
    inside, part, elsewhere = False, set(), set()
    for line in text.splitlines():
        if line.startswith("## "):
            inside = re.sub(r"[^a-z0-9]+", "-", line[3:].lower()).strip("-") == TIME_ZONE_PART
            continue
        match = TIME_ZONE_LINE.match(line)
        if match:
            (part if inside else elsewhere).add(match.group(1).strip().strip("`").strip())
    return sorted(part) if part else sorted(name for name in elsewhere if ZONE_NAME.match(name))


def owner_line_name(line: str) -> str:
    """The name an Owner line gives, or "" when the line is not one. A bullet, backticks or bold around it are allowed,
    as are quotes around the name and a space before the colon: "- **Owner:** Rangi", "`Owner : Rangi`"."""
    text = line.strip()
    if text[:2] in ("- ", "* "):
        text = text[2:].strip()
    if len(text) > 1 and text[0] == text[-1] == "`":
        text = text[1:-1].strip()
    match = OWNER_LINE.match(text.replace("**", "").replace("__", ""))
    if not match:
        return ""
    name = match.group(1).strip().strip("`").strip().strip("\"'\u201c\u201d\u2018\u2019").strip()
    return " ".join(name.split())


def owner_names(pace: Path) -> list:
    """The owner's names from the Owner lines in the part of Pace.md called The owner's name, as records write them.

    One name per line, in the order written, without repeats. Lines anywhere else are never read as names, so a
    standing instruction that starts "Owner:" is not taken for one. Empty when there are none, or when Pace.md is
    missing or cannot be read; a tool that relies on the names then says so.
    """
    try:
        text = (pace / "Pace.md").read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return []
    names: list = []
    inside = False
    for line in text.splitlines():
        if line.startswith("## "):
            inside = re.sub(r"[^a-z0-9]+", "-", line[3:].lower()).strip("-") == OWNER_PART
            continue
        name = owner_line_name(line) if inside else ""
        if name and name.casefold() not in {known.casefold() for known in names}:
            names.append(name)
    return names


def day_words(day: dt.date) -> str:
    """A day in plain words, such as 6 November 2026, whatever this computer's language."""
    return f"{day.day} {MONTHS[day.month - 1]} {day.year}"


def rel(pace: Path, path: Path) -> str:
    try:
        return path.relative_to(pace).as_posix()
    except ValueError:
        return str(path)


# ---------------------------------------------------------------- listing Record/

# The updater looks for this definition to tell that a release reads archived records: keep its name.
def archive_folder(request: str) -> str:
    """The folder inside Record/ that archiving moves a record to: the year and month in its request id, such as 2026/07."""
    stamp = (REQUEST.match(request) or REQUEST_START.match(request)).group(1)
    return f"{stamp[:4]}/{stamp[4:6]}"


def base_name(name: str) -> str:
    """A record's own file name, without the year and month folders an archived record sits in."""
    return name.rsplit("/", 1)[-1]


def record_name(record_dir: Path, request: str) -> str:
    """Where a record is, as a name inside Record/: directly in it, or in its month folder once archived. A record in
    neither place gets the name directly in Record/, which is where a new record is saved."""
    flat = f"{request}.md"
    try:
        if (record_dir / flat).exists():
            return flat
    except OSError:
        return flat  # opening it then says why it cannot be opened
    archived = f"{archive_folder(request)}/{flat}"
    try:
        return archived if (record_dir / archived).exists() else flat
    except OSError:
        return archived


def _listing(folder: Path) -> list:
    with os.scandir(folder) as entries:
        return sorted(entries, key=lambda entry: entry.name)


def _record_file(name: str, place: str, records: dict, copies: list, issues: list) -> None:
    """Sort one file found in Record/ (place "") or in one of its month folders (place "2026/07/")."""
    where = f"Record/{place}{name}"
    if name.startswith(TEMP_PREFIX):
        issues.append({"type": "unfinished-save", "file": place + name,
                       "message": (f"{where} is not a record: it is a temporary file from a save that is in progress, "
                                   f"was interrupted, or was not allowed to delete it. {TEMP_NOTE}")})
        return
    stem, ext = os.path.splitext(name)
    if ext != ".md":
        issues.append({"type": "unrecognised-file", "file": place + name,
                       "message": f"{where} is not a record file and was not read."})
        return
    start = REQUEST.match(stem) or REQUEST_START.match(stem)
    if start and not is_request(start.group(0)):
        issues.append({"type": "misnamed-record", "file": place + name, "request": start.group(0),
                       "message": f"{where} has a request id whose time is not a real date and time, so it was not read."})
        return
    if start and place and f"{archive_folder(stem)}/" != place:
        issues.append({"type": "misplaced-record", "file": place + name, "request": start.group(0),
                       "message": (f"{where} is not in the folder for the year and month in its request id, "
                                   f"Record/{archive_folder(stem)}/, so it was not read.")})
        return
    if REQUEST.match(stem):
        if stem in records:  # also directly in Record/: one record in two places
            copies.append((stem, place + name))
        else:
            records[stem] = place + name
    elif start:
        copies.append((start.group(0), place + name))
    else:
        issues.append({"type": "unrecognised-file", "file": place + name,
                       "message": f"{where} does not have a record name and was not read."})


def scan_record_names(record_dir: Path):
    """List Record/ and the year and month folders archiving makes in it, by name only (no file is opened).

    Returns (records, copies, issues): records maps request -> its name inside Record/, which is "<request>.md"
    or, once archived, "2026/07/<request>.md"; copies is a list of (request, name) for second copies, including a
    record found both directly in Record/ and in its month folder.
    """
    records, copies, issues = {}, [], []
    years = []
    for entry in _listing(record_dir):
        name = entry.name
        if name.lower() in IGNORED_NAMES:
            continue
        if entry.is_dir():
            if YEAR_FOLDER.match(name):
                years.append(name)
            else:
                issues.append({"type": "unexpected-folder", "file": name,
                               "message": (f"Record/{name} is a folder that is not a year folder from archiving; records "
                                           "are files directly in Record/ or in its year and month folders, and this "
                                           "folder was not read.")})
            continue
        _record_file(name, "", records, copies, issues)
    def listed(place: str) -> list:
        """A year or month folder's entries; one that cannot be listed is named, never taken as empty."""
        try:
            return _listing(record_dir / place)
        except OSError as error:
            issues.append({"type": "unreadable", "file": f"{place}/",
                           "message": (f"Record/{place}/ could not be listed ({error}), so the archived records in it "
                                       "were not read.")})
            return []

    for year in years:
        for entry in listed(year):
            name = entry.name
            if name.lower() in IGNORED_NAMES:
                continue
            if not entry.is_dir():
                _record_file(name, f"{year}/", records, copies, issues)
            elif not MONTH_FOLDER.match(name):
                issues.append({"type": "unexpected-folder", "file": f"{year}/{name}",
                               "message": (f"Record/{year}/{name} is a folder that is not a month folder from archiving, "
                                           "such as 07, so it was not read.")})
            else:
                for inner in listed(f"{year}/{name}"):
                    if inner.name.lower() in IGNORED_NAMES:
                        continue
                    if inner.is_dir():
                        issues.append({"type": "unexpected-folder", "file": f"{year}/{name}/{inner.name}",
                                       "message": (f"Record/{year}/{name}/{inner.name} is a folder inside a month folder, "
                                                   "where archiving puts only records, so it was not read.")})
                    else:
                        _record_file(inner.name, f"{year}/{name}/", records, copies, issues)
    return records, copies, issues


def copy_issue(request: str, name: str) -> dict:
    if base_name(name) == f"{request}.md":
        message = (f"Record/{name} and Record/{request}.md are one record in two places, for example from an archive "
                   "that did not finish. Neither copy is assumed right; compare them and ask the owner.")
    else:
        message = (f"Record/{name} looks like a second copy of record {request} (for example a sync "
                   "conflict copy). Neither copy is assumed right; compare them and ask the owner.")
    return {"type": "conflict-copy", "file": name, "request": request, "message": message}


# Scan issues that leave part of Record/ unread: a folder that could not be listed, a folder archiving did not make, a
# record out of its month folder, and a record whose request id's time is not a real one. What was not read could be any
# record, so an answer that depends on it is not settled.
NOT_READ = ("unreadable", "unexpected-folder", "misplaced-record", "misnamed-record")


def unread_parts(issues: list, project: str | None = None) -> list:
    """The issues that leave something unread that could be a record of this project (of any project with None). A record
    out of its month folder, or misnamed, belongs to the project in its name; a folder could hold any project's."""
    return [issue for issue in issues if issue.get("type") in NOT_READ and (
        project is None or not issue.get("request") or REQUEST_START.match(issue["request"]).group(2) == project)]


def load(record_dir: Path, name: str):
    """Open one record file, by its name inside Record/. Returns a dict describing what was found."""
    path = record_dir / name
    stem = os.path.splitext(base_name(name))[0]
    try:
        data = read_back(path)
    except FileNotFoundError:
        return {"state": "missing", "file": name}
    except OSError as error:
        return {"state": "unreadable", "file": name, "problems": [str(error)]}
    fields, body, problems = parse(data)
    if fields is None:
        return {"state": "damaged", "file": name, "problems": problems, "sha256": sha256(data)}
    if is_newer_format(fields):
        return {"state": "newer-format", "file": name, "fields": fields, "body": body, "sha256": sha256(data),
                "problems": [f"written in {one(fields, 'format')}, which this tool does not read"]}
    problems = problems + record_problems(fields, body, stem)
    state = "readable" if not problems else ("damaged" if one(fields, "format") != RECORD_FORMAT else "invalid")
    return {"state": state, "file": name, "fields": fields, "body": body, "problems": problems,
            "sha256": sha256(data), "data": data}


def problem_issue(item: dict) -> dict:
    state = item["state"]
    words = {
        "damaged": "could not be read as a record",
        "invalid": "does not follow record-1",
        "unreadable": "could not be opened",
        "newer-format": "uses a newer record format",
    }[state]
    return {"type": state, "file": item["file"],
            "message": f"Record/{item['file']} {words}: {'; '.join(item.get('problems') or [])}"}


def summary(item: dict, full: bool) -> dict:
    fields = item.get("fields") or {}
    body = item.get("body") or ""
    out = {
        "request": os.path.splitext(base_name(item["file"]))[0],
        "file": f"{RECORD_DIR}/{item['file']}",
        "created": one(fields, "created"),
        "project": one(fields, "project"),
        "kind": one(fields, "kind"),
        "subjects": fields.get("subject", []),
        "from": one(fields, "from"),
    }
    for key in ("who", "words", "corrects", "start", "due", "owed-by", "for", "state", *PRIORITY_FIELDS, "owner", "target", "status", "value", "unit", "period", "act", "act-file", "act-sha256", "confirmation-request", "approval-system", "approval-approver", "approval-decision", "approval-time", "approval-reference"):
        if one(fields, key):
            out[key] = one(fields, key)
    if fields.get("source"):
        out["sources"] = fields["source"]
    first = body.split("\n", 1)[0]
    out["summary"] = first if len(first) <= 160 else first[:157] + "..."
    if item.get("problems"):
        out["problems"] = item["problems"]
    if full:
        out["fields"] = fields
        out["body"] = body
        out["sha256"] = item.get("sha256")
    return out


# ---------------------------------------------------------------- projects

MAX_FOLDERS_INSIDE_UNNAMED = 500  # folders looked at inside one folder with no id before the rest are named as not checked
MAX_UNNAMED_FOLDERS = 5000        # folders with no id looked into in all, so every command stays quick
MAX_PROJECT_DEPTH = 40            # folder levels below 1 Projects/ ever looked at
MAX_INFO_FOLDERS = 5000           # folders looked at in Project info/, which holds only Pace's pages


def is_archive_dir(name: str) -> bool:
    """True for an archive: a folder named Archive, with a number or without, such as 99. Archive. It holds what a
    version replaced and closed projects, so it is never a project of its own, and only one is kept in each folder."""
    return name_key(plain_name(name)) == name_key(ARCHIVE_DIR)


def scan_projects(pace: Path):
    """Read every project: those whose Pace project.md is in Project info/, and those not moved over yet, whose
    Pace project.md is in their own folder in 1 Projects/.

    In Project info/, a folder holding Pace project.md is a project, and one inside it is a project inside that one. Its
    folder in 1 Projects/ is the one with the same name in the same place: inside its parent project's folder, or in
    1 Projects/ for a project with no parent. Where no folder there has that name, the folder with the same number and
    another name is used, as when the owner renamed it by hand; then the folder with the same name and another number
    or none, as when they renumbered it. Only that place is looked in, and only one such folder is used: with two, or
    none, the project is listed with no folder found, never guessed. A folder in Project info/ with no Pace project.md,
    such as an archive, holds projects only further in.

    In 1 Projects/, a folder holding Pace project.md is a project not moved over yet, read as before: its own projects
    are folders beside its Documents/, and a folder with no id beside them is listed for the owner to ask about. In a
    project laid out with Project info/, and at the top of 1 Projects/ once Project info/ exists, only numbered folders
    are looked at: one with nothing matching it in Project info/ is not a project yet, and a folder with no number is
    simply the owner's, never walked. An archive, a folder named Archive with or without a number, is never a project:
    only the folders directly in it are looked at, for closed projects, whose parent is the project the archive is in.

    A folder that cannot be read is named, never taken as empty. Folders whose names start with a dot are left out.
    Each project's name is its folder's name without its number. Each project gives its folder in 1 Projects/ (where it
    should be, when it was not found), info, the folder holding its Pace project.md, layout ("info" or "inside"),
    folder_found and found: how its folder was found ("same", "number", "name", "inside" or "none").
    """
    base = pace / PROJECTS_DIR
    info_base = pace / INFO_DIR
    projects, issues, unlabelled = [], [], []
    if not base.is_dir():
        return projects, [{"type": "missing-folder",
                           "message": f"{PROJECTS_DIR}/ was not found in this Pace folder.{old_folder_names(pace)}"}], unlabelled
    if old_folder_steps(pace):
        # Projects kept under an old name are not read, so their ids could be reused: say so every time.
        issues.append({"type": "old-folder-names", "message": "Not every folder was read." + old_folder_names(pace)})

    told_unread: set = set()

    def not_read(folder: Path, error, what="listed") -> None:
        where = rel(pace, folder)
        if (where, what) in told_unread:  # such as 1 Projects/, listed for Project info/ and again for itself
            return
        told_unread.add((where, what))
        issues.append({"type": "unreadable", "folder": where,
                       "message": f"{where}/ could not be {what} ({error}), so a project inside it may be missing."})

    def folder_key(path: Path, st):
        """Where a folder really is, the same however it is reached, through a link or a junction."""
        if st.st_ino:
            return (st.st_dev, st.st_ino)
        try:  # a drive that gives no file numbers
            return str(path.resolve())
        except OSError:
            return str(path.absolute())

    def subfolders(folder: Path):
        """(folder, key) for each folder inside, without the project's Documents/, numbered or not;
        None when the folder cannot be listed. A link that leads nowhere is left out; a folder that cannot
        be checked comes with no key."""
        try:
            with os.scandir(folder) as entries:
                names = sorted(entry.name for entry in entries)
        except OSError as error:
            not_read(folder, error)
            return None
        found = []
        for name in names:
            if folder != base and is_working_dir(name):
                continue
            path = folder / name
            try:
                st = os.stat(path)  # follows links and junctions, so a loop shows as a folder already above
            except FileNotFoundError:
                continue
            except OSError as error:
                not_read(path, error, "checked")
                found.append((path, None))
                continue
            if stat.S_ISDIR(st.st_mode):
                found.append((path, folder_key(path, st)))
        return found

    def holds_project_file(folder: Path):
        """True or False; None when the folder cannot be checked."""
        try:
            return (folder / PROJECT_FILE).exists()
        except OSError as error:
            not_read(folder, error, "checked")
            return None

    def identity(folder: Path, quiet: bool = False):
        """What a folder's Pace project.md says, as {"id", "parent", "created", "purpose"}; None, with the problem
        named unless quiet, when it cannot be read or is not a project-1 file with a valid id."""
        path = folder / PROJECT_FILE
        where = rel(pace, folder)
        try:
            fields, body, problems = parse(read_back(path))
        except OSError as error:
            if not quiet:
                issues.append({"type": "unreadable", "folder": where, "message": f"{where}/{PROJECT_FILE} could not be opened: {error}"})
            return None
        if fields is None or one(fields, "format") != PROJECT_FORMAT:
            if not quiet:
                issues.append({"type": "damaged", "folder": where,
                               "message": f"{where}/{PROJECT_FILE} is not a {PROJECT_FORMAT} file: {'; '.join(problems) or 'wrong format'}"})
            return None
        pid = one(fields, "id")
        if not valid_project_id(pid):
            if not quiet:
                issues.append({"type": "damaged", "folder": where, "message": f"{where}/{PROJECT_FILE} has no valid id."})
            return None
        return {"id": pid, "parent": one(fields, "parent") or "", "created": one(fields, "created"), "purpose": body}

    def check_parent(entry: dict, expected, around: str) -> None:
        """expected is NO_PROJECT for a project at the top (an archive's included), the parent's id for a project
        inside one, and None for a project inside a folder with no id, around."""
        pid, parent = entry["id"], entry["parent"]
        if expected == NO_PROJECT:
            if parent != NO_PROJECT:
                issues.append({"type": "parent-mismatch", "id": pid, "folder": entry["folder"],
                               "message": f"Project {pid} sits at the top of {PROJECTS_DIR}/ but names parent {parent!r}."})
        elif expected is None:
            issues.append({"type": "parent-mismatch", "id": pid, "folder": entry["folder"],
                           "message": f"Project {pid} sits inside {around}, which has no Pace project id."})
        elif parent != expected:
            issues.append({"type": "parent-mismatch", "id": pid, "folder": entry["folder"],
                           "message": f"Project {pid} sits inside {expected} but names parent {parent!r}."})

    def read_one(folder: Path, parent_id, around: str):
        """A project not moved over yet: its Pace project.md is in its own folder."""
        found = identity(folder)
        if found is None:
            return None
        where = rel(pace, folder)
        entry = {"id": found["id"], "name": plain_name(folder.name), "number": folder_number(folder.name)[0],
                 "parent": found["parent"], "folder": where, "info": where, "layout": "inside", "found": "inside",
                 "folder_found": True, "created": found["created"], "purpose": found["purpose"]}
        check_parent(entry, parent_id, around)
        projects.append(entry)
        return entry

    # ---- Project info/: a small tree of Pace's own pages, read whole
    claimed: dict = {}  # the place of each folder in 1 Projects/ found for a project in Project info/: that project
    counted = {"folders": 0, "told": False}

    def info_node(folder: Path, depth: int, above: frozenset) -> dict:
        node = {"path": folder, "name": folder.name, "identity": None, "damaged": False, "children": [], "files": [],
                "projects": False}
        if depth > MAX_PROJECT_DEPTH:
            issues.append({"type": "too-deep", "folder": rel(pace, folder),
                           "message": f"The folders inside {rel(pace, folder)}/ are more than {MAX_PROJECT_DEPTH} levels below "
                                      f"{INFO_DIR}/, so they were not checked."})
            return node
        try:
            with os.scandir(folder) as entries:
                names = sorted(entry.name for entry in entries)
        except OSError as error:
            not_read(folder, error)
            node["projects"] = True  # never taken as empty
            return node
        for name in names:
            path = folder / name
            try:
                st = os.stat(path)
            except FileNotFoundError:
                continue
            except OSError as error:
                not_read(path, error, "checked")
                continue
            if not stat.S_ISDIR(st.st_mode):
                if name != PROJECT_FILE or not depth:
                    node["files"].append(name)
                continue
            if name.startswith(".") or not depth and name == MOVES_BACKUP_DIR:
                continue
            key = folder_key(path, st)
            if key in above:
                issues.append({"type": "folder-loop", "folder": rel(pace, path),
                               "message": f"{rel(pace, path)} leads back to a folder above it, so it was not read again."})
                continue
            counted["folders"] += 1
            if counted["folders"] > MAX_INFO_FOLDERS:
                if not counted["told"]:
                    counted["told"] = True
                    issues.append({"type": "too-many-folders", "folder": rel(pace, folder),
                                   "message": f"{INFO_DIR}/ holds more than {MAX_INFO_FOLDERS} folders, so not all of them "
                                              "were checked for projects."})
                continue
            node["children"].append(info_node(path, depth + 1, above | {key}))
        if depth and PROJECT_FILE in names:
            node["identity"] = identity(folder)
            node["damaged"] = node["identity"] is None
        node["projects"] = (node["projects"] or bool(node["identity"]) or node["damaged"]
                            or any(child["projects"] for child in node["children"]))
        return node

    def owner_folders(level: Path):
        """The names of the folders in a folder of 1 Projects/, leaving out those whose names start with a dot; None
        when it cannot be listed."""
        try:
            with os.scandir(level) as entries:
                return sorted(entry.name for entry in entries if not entry.name.startswith(".") and entry.is_dir())
        except OSError as error:
            not_read(level, error)
            return None

    def has_own_file(folder: Path) -> bool:
        try:
            return (folder / PROJECT_FILE).exists()
        except OSError:
            return False

    def match(kids: list, level: Path, names) -> dict:
        """For each node, (the name of its folder in level, how it was found), or (None, why not)."""
        picks: dict = {}
        if names is None:
            return {id(kid): (None, "unreadable") for kid in kids}
        for kid in kids:
            same = [name for name in names if name == kid["name"]] or [
                name for name in names if name_key(name) == name_key(kid["name"])]
            if same:
                picks[id(kid)] = (same[0], "same")
        taken = {name for name, _ in picks.values()}
        for kid in kids:
            if id(kid) in picks:
                continue
            if not (kid["identity"] or kid["damaged"]):
                # A folder with no id holding projects further in: an archive, or the folder of a project not moved
                # over yet. Only the same name, or for an archive the one archive beside it, is that folder.
                spare = [name for name in names if is_archive_dir(name) and name not in taken]
                picks[id(kid)] = (spare[0], "same") if is_archive_dir(kid["name"]) and len(spare) == 1 else (None, "none")
                continue
            number, plain = folder_number(kid["name"])
            pool = [name for name in names if name not in taken and not is_archive_dir(name) and not is_working_dir(name)
                    and not has_own_file(level / name)]
            by_number = [name for name in pool if number is not None and folder_number(name)[0] == number]
            by_name = [name for name in pool if name_key(plain_name(name)) == name_key(plain)
                       and folder_number(name)[0] != number]
            ways = by_number or by_name
            how = "number" if by_number else "name"
            kid["candidates"] = ways
            picks[id(kid)] = (ways[0], how) if len(ways) == 1 else (None, "two" if ways else "none")
        # A folder two projects could each be is given to neither.
        chosen: dict = {}
        for name, how in picks.values():
            if name and how in ("number", "name"):
                chosen[name] = chosen.get(name, 0) + 1
        for key, (name, how) in list(picks.items()):
            if name and how in ("number", "name") and chosen[name] > 1:
                picks[key] = (None, "two")
        return picks

    def place(node: dict, level, expected_level: Path, parent_id, around: str, unlisted: bool = False) -> None:
        """Find the folder in 1 Projects/ of each project in this node, and of those further in. level is the folder
        node's own folder was found to be, or None; expected_level is where it should be; unlisted, that a folder above
        could not be listed, which was said once, so nothing further in is said to be missing."""
        kids = [kid for kid in node["children"] if kid["projects"]]
        if not kids:
            return
        picks = match(kids, level, owner_folders(level)) if level is not None else {}
        for kid in kids:
            name, how = picks.get(id(kid), (None, "unreadable" if unlisted else "parent-missing"))
            folder = level / name if (level is not None and name) else None
            expected = expected_level / kid["name"]
            if kid["identity"]:
                found = kid["identity"]
                shown = folder.name if folder is not None else kid["name"]
                entry = {"id": found["id"], "name": plain_name(shown), "number": folder_number(shown)[0],
                         "parent": found["parent"], "folder": rel(pace, folder if folder is not None else expected),
                         "info": rel(pace, kid["path"]), "layout": "info", "found": how if folder is not None else "none",
                         "folder_found": folder is not None, "created": found["created"], "purpose": found["purpose"]}
                check_parent(entry, parent_id, around)
                projects.append(entry)
                if folder is not None:
                    claimed[rel(pace, folder)] = entry
                    if how in ("number", "name"):
                        issues.append({"type": "name-differs", "id": entry["id"], "folder": entry["folder"],
                                       "info": entry["info"], "message": f"Project {entry['id']}'s folder is "
                                       f"{entry['folder']}/, found by its {'number' if how == 'number' else 'name'}: its "
                                       f"pages are in {entry['info']}/, under another name."})
                elif how == "unreadable":
                    pass  # the folder it is in could not be listed, which is said once; nothing is said to be missing
                else:
                    candidates = kid.get("candidates") or []
                    why = {"two": f"{len(candidates)} folders there could be it: "
                                  f"{', '.join(rel(pace, level / name) + '/' for name in candidates)}" if candidates and level
                                  else "two projects could each be the same folder there",
                           "parent-missing": "the folder of the project it is in was not found either"}.get(
                               how, "no folder there has its name or its number")
                    issues.append({"type": "no-folder", "id": entry["id"], "folder": entry["folder"], "info": entry["info"],
                                   "message": f"Project {entry['id']} has no folder in {PROJECTS_DIR}/: nothing is at "
                                              f"{entry['folder']}/, and {why}. Its pages are in {entry['info']}/; nothing "
                                              "was guessed."})
                place(kid, folder, folder if folder is not None else expected, entry["id"], kid["name"], how == "unreadable")
            elif kid["damaged"]:
                if folder is not None:
                    claimed[rel(pace, folder)] = None  # named once, as damaged; its folder is not a project to ask about
                place(kid, folder, folder if folder is not None else expected, None, kid["name"], how == "unreadable")
            else:
                if is_archive_dir(kid["name"]):
                    inner = parent_id
                else:  # the folder of a project not moved over yet, with a project inside it laid out the new way
                    held = identity(folder, quiet=True) if folder is not None and has_own_file(folder) else None
                    inner = held["id"] if held else None
                place(kid, folder, folder if folder is not None else expected, inner, kid["name"], how == "unreadable")

    info_root = None
    if info_base.is_dir():
        try:
            root_key = folder_key(info_base, os.stat(info_base))
        except OSError:
            root_key = str(info_base.absolute())
        info_root = info_node(info_base, 0, frozenset({root_key}))
        place(info_root, base, base, NO_PROJECT, INFO_DIR)
        strays = []

        def stray(node: dict, inside_project: bool) -> None:
            if node["identity"] or node["damaged"]:
                for kid in node["children"]:
                    stray(kid, True)
                return
            if inside_project and not node["projects"]:
                return  # a project's own folder of pages, such as its Contracts/
            if node["path"] != info_base and not node["projects"]:
                strays.append(rel(pace, node["path"]) + "/")
                return
            for name in node["files"]:
                if name.lower() in IGNORED_NAMES or (node["path"] == info_base and name == MOVES_FILE) or name.startswith(TEMP_PREFIX):
                    continue
                strays.append(rel(pace, node["path"] / name))
            for kid in node["children"]:
                stray(kid, inside_project)

        stray(info_root, False)
        if strays:
            issues.append({"type": "info-without-project", "files": strays,
                           "message": f"{len(strays)} {'page or folder' if len(strays) == 1 else 'pages or folders'} in "
                                      f"{INFO_DIR}/ {'is' if len(strays) == 1 else 'are'} not in any project's folder there: "
                                      f"{', '.join(strays[:8])}{' and more' if len(strays) > 8 else ''}."})

    # ---- 1 Projects/: projects not moved over yet, the folders found for those in Project info/, and the rest
    overall = {"looked": 0, "told": False}

    def too_many(where: str, limit: int, scope: str) -> dict:
        return {"type": "too-many-folders", "folder": where,
                "message": f"{where}/ {scope} more than {limit} folders with no Pace project.md, so not all of them were "
                           "checked for projects."}

    def archive(folder: Path, depth: int, parent_id, above: frozenset, budget: dict | None = None) -> str:
        """The closed projects in an archive: directly in it, or in a folder directly in it, such as a year's folder.
        Nothing further in is looked at, and nothing in an archive is listed. No more than MAX_FOLDERS_INSIDE_UNNAMED
        folders are looked at in one archive, its year folders included; past that, the archive is named."""
        top = budget is None
        if top:
            budget = {"looked": 0, "told": False, "where": rel(pace, folder)}
        children = subfolders(folder)
        if children is None:
            return "unknown"
        found, unknown = False, False
        for child, key in children:
            if key is None:
                unknown = True
                continue
            if key in above:
                continue
            budget["looked"] += 1
            if budget["looked"] > MAX_FOLDERS_INSIDE_UNNAMED:
                if not budget["told"]:
                    budget["told"] = True
                    issues.append(too_many(budget["where"], MAX_FOLDERS_INSIDE_UNNAMED, "is an archive and holds"))
                unknown = True
                break
            where = rel(pace, child)
            if where in claimed:
                if claimed[where] is not None:
                    walk(child, depth + 1, claimed[where]["id"], above | {key}, True, None, "info")
                found = True
                continue
            held = holds_project_file(child)
            if held is None:
                unknown = True
            elif held:
                entry = read_one(child, parent_id, folder.name)
                walk(child, depth + 1, entry["id"] if entry else None, above | {key}, True, None, "inside")
                found = True
            elif top:  # such as 99. Archive/2025/: the closed projects one folder down
                outcome = archive(child, depth + 1, parent_id, above | {key}, budget)
                found = found or outcome == "project"
                unknown = unknown or outcome == "unknown"
        return "project" if found else ("unknown" if unknown else "none")

    def walk(folder: Path, depth: int, parent_id, above: frozenset, named: bool, budget, mode: str) -> str:
        """Read the projects inside folder. Returns "project" when a project is inside, "unknown" when something
        could not be checked and no project was found, and "none" otherwise.

        named is True for 1 Projects/ and for a project: the folders with no id inside them that hold no project
        are listed for the owner, as are those inside a folder with no id that holds a project. budget counts
        the folders looked at inside one outermost folder with no id. mode is "info" for a project laid out with
        Project info/, and for 1 Projects/ once Project info/ holds a project: there a folder with no id that holds
        no project is listed only when it is numbered, as not a project yet, and Final/ and Sources/ are not looked
        into. At the top of 1 Projects/, folders with no id are still looked into, so a project made before 3.22.0
        behind one is found; in a project's folder, a folder with no number is the owner's, with all in it, as its
        Documents/ was before 3.22.0, and is looked into only where Project info/ has a folder of the same place."""
        if depth > MAX_PROJECT_DEPTH:
            issues.append({"type": "too-deep", "folder": rel(pace, folder),
                           "message": f"The folders inside {rel(pace, folder)}/ are more than {MAX_PROJECT_DEPTH} levels below "
                                      f"{PROJECTS_DIR}/, so they were not checked."})
            return "unknown"
        children = subfolders(folder)
        if children is None:
            return "unknown"
        found, unknown, quiet = False, False, []
        for child, key in children:
            if key is None:  # it could not be checked
                unknown = True
                continue
            if key in above:  # reached again through a folder link or junction
                issues.append({"type": "folder-loop", "folder": rel(pace, child),
                               "message": f"{rel(pace, child)} leads back to a folder above it, so it was not read again."})
                continue
            where = rel(pace, child)
            if where in claimed:  # a project whose Pace project.md is in Project info/
                entry = claimed[where]
                if entry is not None:
                    if holds_project_file(child):  # and its own Pace project.md too, as a move left half done
                        own = read_one(child, parent_id if depth > 1 else NO_PROJECT, folder.name)
                        if own and own["id"] != entry["id"]:
                            issues.append({"type": "duplicate-folder", "id": entry["id"], "folder": where,
                                           "message": f"{where}/ is the folder of two projects: {entry['id']}, whose pages "
                                                      f"are in {entry['info']}/, and {own['id']}, whose {PROJECT_FILE} is in "
                                                      "it. Ask the owner which it is."})
                    walk(child, depth + 1, entry["id"], above | {key}, True, None, "info")
                found = True
                continue
            if budget is not None:
                budget["looked"] += 1
                if budget["looked"] > MAX_FOLDERS_INSIDE_UNNAMED:
                    if not budget["told"]:
                        budget["told"] = True
                        issues.append(too_many(budget["where"], MAX_FOLDERS_INSIDE_UNNAMED, "has no Pace project.md and holds"))
                    unknown = True
                    break
            held = holds_project_file(child)
            if held is None:
                unknown = True
                continue
            if held:
                entry = read_one(child, parent_id if depth > 1 else NO_PROJECT, folder.name)
                walk(child, depth + 1, entry["id"] if entry else None, above | {key}, True, None, "inside")
                found = True
                continue
            if child.name.startswith("."):  # a system folder such as .git, unless it holds a project
                continue
            if is_archive_dir(child.name) and budget is None:
                outcome = archive(child, depth + 1, parent_id if depth > 1 else NO_PROJECT, above | {key})
                found = found or outcome == "project"
                unknown = unknown or outcome == "unknown"
                continue
            if mode == "info" and name_key(child.name) in (name_key(FINAL_DIR), name_key(SOURCES_DIR)):
                continue  # the owner's files, never a project's
            if (mode == "info" and depth > 1 and folder_number(child.name)[0] is None
                    and not (pace / INFO_DIR / child.relative_to(base)).is_dir()):
                continue  # the owner's own folder in a project's folder, and all in it, as its Documents/ was before
            overall["looked"] += 1
            if overall["looked"] > MAX_UNNAMED_FOLDERS:
                if not overall["told"]:
                    overall["told"] = True
                    issues.append(too_many(where, MAX_UNNAMED_FOLDERS, "and the folders after it come after"))
                unknown = True
                continue
            inner = budget if budget is not None else {"looked": 0, "told": False, "where": where}
            outcome = walk(child, depth + 1, None, above | {key}, False, inner, "inside")
            if outcome == "project":
                found = True
            elif outcome == "unknown":
                unknown = True
            elif mode != "info" or folder_number(child.name)[0] is not None:
                quiet.append(where)  # in the layout with Project info/, only a numbered one: not a project yet
        if named or found:
            unlabelled.extend(quiet)
        return "project" if found else ("unknown" if unknown else "none")

    try:
        base_key = folder_key(base, os.stat(base))
    except OSError:
        base_key = str(base.absolute())
    # Once Project info/ holds a project, the folders at the top of 1 Projects/ are read as the new layout's: of the
    # folders that hold no project, only numbered ones are listed. Until then, as before 3.22.0.
    walk(base, 1, None, frozenset({base_key}), True, None, "info" if info_root is not None and info_root["projects"] else "inside")
    projects.sort(key=lambda entry: (Path(entry["folder"]).parts, entry["layout"] != "info"))
    seen: dict = {}
    for entry in projects:
        seen.setdefault(entry["id"], []).append(entry["info"])
    for pid, places in seen.items():
        if len(places) > 1:
            issues.append({"type": "duplicate-id", "id": pid, "folders": places,
                           "message": f"Project id {pid} is used by {len(places)} folders: {', '.join(places)}. Ask the owner which one it is."})
    return projects, issues, unlabelled


def project_ids(pace: Path) -> set:
    return {entry["id"] for entry in scan_projects(pace)[0]}


# Issues of a scan that leave a project unread: one in such a folder is not among the projects found.
PROJECTS_NOT_READ = ("unreadable", "too-many-folders", "too-deep", "damaged")


def holds_project(folder: Path) -> bool:
    """True only when the folder is seen to hold a Pace project.md."""
    try:
        return (folder / PROJECT_FILE).exists()
    except OSError:
        return False


def unknown_project_issues(pace: Path, records: list) -> list:
    """Name every project id used by these records that has no project folder."""
    known = project_ids(pace)
    missing: dict = {}
    for record in records:
        project = record.get("project")
        if project and project != NO_PROJECT and project not in known:
            missing.setdefault(project, []).append(record["request"])
    return [{"type": "unknown-project", "project": project, "requests": sorted(requests),
             "message": f"Project {project} is used by {len(requests)} record(s) here but has no folder with that id under {PROJECTS_DIR}/ or {INFO_DIR}/.{old_folder_names(pace)}"}
            for project, requests in sorted(missing.items())]


# ---------------------------------------------------------------- record commands

def result(status: str, message: str, ok: bool, **extra) -> tuple:
    out = {"status": status, "message": message}
    out.update(extra)
    return out, (0 if ok else 1)


def input_text(pace: Path, given: str, what: str) -> str:
    """The text of a file named on the command line, or of the input with "-", as UTF-8, with or without the mark some
    Windows programs put at its start, as PowerShell does when it pipes text or saves a file. The bytes themselves are
    read, so this computer's own code page, such as Windows' cp1252, can never turn a letter like ē into others. A
    relative path starts from the Pace folder, as for every file the tools are given."""
    if given == "-":
        stream = getattr(sys.stdin, "buffer", None)
        data = stream.read() if stream is not None else sys.stdin.read().encode("utf-8")
    else:
        path = given_file(pace, given)
        try:
            data = path.read_bytes()
        except FileNotFoundError:
            relative = "" if Path(given).expanduser().is_absolute() else " (a relative path starts from the Pace folder)"
            raise ValueError(f"{what} was not found at {path}{relative}") from None
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError(f"{what} is not UTF-8 text; save it as UTF-8 and give it again") from None


def fields_from_args(args) -> tuple:
    spec = {}
    if args.spec:
        raw = input_text(args.pace_path, args.spec, "the spec")
        spec = json.loads(raw)
        if not isinstance(spec, dict):
            raise ValueError("the spec must be a JSON object")
    flag_map = {
        "request": args.request, "created": args.created, "project": args.project, "kind": args.kind,
        "subject": args.subject, "from": args.origin, "who": args.who, "words": args.words,
        "source": args.source, "by": args.by, "captured": args.captured, "corrects": args.corrects,
        "start": args.start, "due": args.due, "owed-by": args.owed_by, "for": args.owed_to, "state": args.state,
        "important": args.important, "objective": args.objective, "urgent": args.urgent, "rank": args.rank,
        "owner": args.owner, "target": args.target, "status": args.status,
        "value": args.value, "unit": args.unit, "period": args.period, "definition": args.definition,
    }
    merged = {key: value for key, value in spec.items() if key not in ("body", "fields", "body_file")}
    for key, value in flag_map.items():
        if value not in (None, []):
            merged[key] = value
    extra = dict(spec.get("fields") or {})
    for item in args.field or []:
        if "=" not in item:
            raise ValueError(f"--field needs key=value, got {item!r}")
        key, value = item.split("=", 1)
        extra[key.strip()] = value
    sources = list(merged.get("source") or [])
    if isinstance(merged.get("source"), str):
        sources = [merged["source"]]
    for item in args.source_file or []:
        sources.append(source_line(args.pace_path, Path(item)))
    if sources:
        merged["source"] = sources
    body = spec.get("body", "")
    if args.body is not None:
        body = args.body
    if args.body_file:
        body = input_text(args.pace_path, args.body_file, "the body file")
    fields: dict = {}
    for key, value in list(merged.items()) + list(extra.items()):
        if not re.match(r"^[a-z][a-z0-9-]*$", str(key)):
            raise ValueError(f"field name {key!r} must be lowercase letters, digits and hyphens")
        values = value if isinstance(value, list) else [value]
        values = [tidy_value(v) for v in values if v is not None]
        values = [v for v in values if v]
        if values:
            fields[key] = values
    for key in PRIORITY_FIELDS:  # none leaves one out; otherwise it is saved in its tidy form, or refused on saving
        if len(fields.get(key) or []) == 1:
            if fields[key][0].lower() == NO_PROJECT:
                del fields[key]
            else:
                fields[key] = [priority_value(key, fields[key][0])[0]]
    return fields, tidy_body(body)


def source_line(pace: Path, path: Path) -> str:
    """A source reference for a file: its place (inside the Pace folder if it is there) and fingerprint."""
    path = given_file(pace, path)
    data = path.read_bytes()
    where = rel(pace, path)
    return f"{where} sha256:{sha256(data)}"


def same_record(existing: bytes, fields: dict, body: str):
    """Compare an existing file with what we meant to save. Returns differing field names, or None if the same."""
    old_fields, old_body, problems = parse(existing)
    if old_fields is None:
        return ["(the existing file is not readable as a record)"]
    differ = []
    keys = (set(old_fields) | set(fields)) - {"created"}
    for key in sorted(keys):
        if old_fields.get(key) != fields.get(key):
            differ.append(key)
    old_time, new_time = parse_time(one(old_fields, "created")), parse_time(one(fields, "created"))
    if old_time is None or new_time is None or old_time != new_time:
        differ.append("created")
    if old_body != body:
        differ.append("text")
    return differ or None


def find_duplicates(record_dir: Path, fields: dict, body: str, request: str) -> list:
    """Records in the same project, made close to this request, saying the same thing."""
    project = one(fields, "project")
    when = request_time(request)
    target = content_key(fields, body, keep_identity=False)
    names, _, _ = scan_record_names(record_dir)
    found = []
    for stem, name in names.items():
        match = REQUEST.match(stem)
        if stem == request or match.group(2) != project:
            continue
        if abs(request_time(stem) - when) > DUPLICATE_WINDOW:
            continue
        item = load(record_dir, name)
        if item.get("fields") and content_key(item["fields"], item["body"], keep_identity=False) == target:
            found.append(stem)
    return sorted(found)


def corrections_of(record_dir: Path, project: str, all_projects=False):
    """Scan every record in the project, or in Record/ with all_projects, whenever it was made: a computer with a wrong
    clock can give a correction a request id earlier than the record it corrects, and any file that cannot be read
    could be one. Returns (map corrects->list, opened, issues)."""
    names, copies, issues = scan_record_names(record_dir)
    by_predecessor: dict = {}
    opened = 0
    for stem, name in sorted(names.items()):
        match = REQUEST.match(stem)
        if not all_projects and match.group(2) != project:
            continue
        item = load(record_dir, name)
        opened += 1
        if item["state"] not in ("readable", "invalid"):
            if item["state"] != "missing":
                issues.append(problem_issue(item))
            continue
        corrects = one(item["fields"], "corrects")
        if corrects:
            by_predecessor.setdefault(corrects, []).append(stem)
    for request_id, name in copies:
        if all_projects or REQUEST_START.match(base_name(name)).group(2) == project:
            issues.append(copy_issue(request_id, name))
    return by_predecessor, opened, issues


def cmd_new_request(args) -> tuple:
    project = args.project
    if project != NO_PROJECT and not valid_project_id(project):
        return result("not-made", f"{project!r} is not a project id. Use lowercase letters, digits and single hyphens, or 'none'.", False)
    at = None
    if args.at:
        at = parse_time(args.at)
        if at is None:
            return result("not-made", "--at needs a date and time with a UTC offset.", False)
    request = make_request(project, at)
    return result("made", f"Use request {request} for this record, and the same request again if the save has to be retried.",
                  True, request=request, file=f"{RECORD_DIR}/{request}.md")


def cmd_create(args) -> tuple:
    pace = pace_folder(args.pace)
    args.pace_path = pace
    try:
        fields, body = fields_from_args(args)
    except (ValueError, OSError, json.JSONDecodeError) as error:
        return result("not-saved", f"Not saved: {error}", False)
    if one(fields, "kind") in SPECIAL_KINDS:
        return result("not-saved", "Use confirm or approval-reference for this kind; ordinary create cannot confirm an act.", False)
    return save_record(pace, args, fields, body)


def save_record(pace: Path, args, fields: dict, body: str) -> tuple:
    record_dir = pace / RECORD_DIR
    fields["format"] = [RECORD_FORMAT]
    request = one(fields, "request")
    if not is_request(request):
        return result("not-saved", "Not saved: a request id is needed first (use new-request), so a retry can be recognised.", False)
    if "created" not in fields:
        fields["created"] = [local_text(request_time(request))]
    if args.not_a_duplicate and "separate-from" not in fields and record_dir.is_dir():
        # Keep the owner's answer, so later searches stop asking about the same records.
        separate = find_duplicates(record_dir, fields, body, request)
        if separate:
            fields["separate-from"] = [" ".join(separate)]
    problems = (record_problems(fields, body, request) + project_field_problems(fields) + start_problems(fields)
                + priority_field_problems(fields))
    if problems:
        return result("not-saved", "Not saved: " + "; ".join(problems) + ".", False, request=request, problems=problems)
    data = render(fields, body, RECORD_ORDER)
    unreadable = read_back_problems(data, fields, body)
    if unreadable:
        return result("not-saved", "Not saved: it would not read back as written (" + "; ".join(unreadable) + "). Nothing was written.",
                      False, request=request, problems=unreadable)
    if len(data) > MAX_RECORD_BYTES:
        return result("not-saved", "Not saved: the record is too long. Keep long material in a project's Documents folder and refer to it.", False, request=request)
    if not record_dir.is_dir():
        return result("not-saved", f"Not saved: {RECORD_DIR}/ was not found in {pace}. Check the Pace folder and that it is available here.", False, request=request)
    project = one(fields, "project")
    if project != NO_PROJECT and not args.allow_unknown_project and project not in project_ids(pace):
        return result("not-saved", f"Not saved: project {project} is not defined under {PROJECTS_DIR}/. Create the project first, use 'none', or check the id.{old_folder_names(pace)}", False, request=request)

    path = record_dir / f"{request}.md"
    file_rel = f"{RECORD_DIR}/{request}.md"

    def existing_outcome(retries: int = 3, name: str = f"{request}.md") -> tuple:
        # A retry can find the record in its month folder, when it was saved and has since been archived.
        path, file_rel = record_dir / name, f"{RECORD_DIR}/{name}"
        differ = None
        for attempt in range(retries):
            try:
                existing = read_back(path)
            except OSError as error:
                return result("placed-not-confirmed",
                              f"Not confirmed: {file_rel} exists but could not be read back ({error}). Nothing was overwritten.",
                              False, request=request, file=file_rel)
            differ = same_record(existing, fields, body)
            if differ is None:
                return result("already-saved",
                              f"Already saved: {file_rel} holds this record from an earlier attempt and was read back. Nothing new was written. {CLOUD_NOTE}",
                              True, request=request, file=file_rel, sha256=sha256(existing))
            if attempt + 1 < retries:
                time.sleep(0.1 * (attempt + 1))
        return result("conflict",
                      (f"Conflict: {file_rel} already holds different content for this request ({', '.join(differ)}). "
                       "Nothing was overwritten or renamed. If this is a different record, save it under a new request; "
                       "if it fixes the saved one, save a new record that corrects it."),
                      False, request=request, file=file_rel, differs=differ)

    where = record_name(record_dir, request)
    try:
        present = (record_dir / where).exists()
    except OSError as error:
        return result("not-saved", f"Not saved: {RECORD_DIR}/{where} could not be checked ({error}). Nothing was written.",
                      False, request=request)
    if present:
        return existing_outcome(name=where)

    corrects = one(fields, "corrects")
    if corrects:
        before = load(record_dir, record_name(record_dir, corrects))
        if before["state"] == "missing":
            return result("not-saved", f"Not saved: the record it corrects ({corrects}) was not found in {RECORD_DIR}/ here.", False, request=request)
        if before["state"] not in ("readable", "invalid"):
            return result("not-saved",
                          f"Not saved: the record it corrects ({corrects}) cannot be relied on ({'; '.join(before.get('problems') or [])}).",
                          False, request=request)
        if one(before["fields"], "project") != project:
            return result("not-saved", f"Not saved: {corrects} belongs to project {one(before['fields'], 'project')}; a correction stays in the same project.", False, request=request)
        # Every record in the project, so a correction whose request id is earlier than this one, as a computer with
        # a wrong clock can make, is still found.
        later, _, _ = corrections_of(record_dir, project)
        if later.get(corrects):
            newer = sorted(later[corrects])
            if len(newer) > 1:
                advice = (f"{', '.join(newer)} are competing accounts; ask the owner which stands. "
                          "To settle competing accounts, correct the one that stands and withdraw the other.")
            else:
                advice = f"Correct the latest version instead; history --request {corrects} shows it."
            return result("not-saved", f"Not saved: {corrects} was already corrected by {', '.join(newer)}. {advice}",
                          False, request=request, corrected_by=newer)

    if not args.not_a_duplicate:
        duplicates = find_duplicates(record_dir, fields, body, request)
        if duplicates:
            return result("possible-duplicate",
                          (f"Not saved: {', '.join(duplicates)} already says the same thing for this project. "
                           "Ask whether this is a separate record; if it is, save again with --not-a-duplicate."),
                          False, request=request, duplicates=duplicates)

    try:
        outcome = place_new(path, data)
    except PartialPlacement as error:
        return result("placed-not-confirmed",
                      f"Not confirmed: {file_rel} was created but writing it failed ({error}). It may be incomplete; nothing was overwritten.",
                      False, request=request, file=file_rel)
    except OSError as error:
        return result("not-saved", f"Not saved: could not write in {RECORD_DIR}/ ({error}).", False, request=request)
    if outcome == "exists":
        return existing_outcome()

    try:
        back = read_back(path)
    except OSError as error:
        return result("placed-not-confirmed",
                      f"Placed {file_rel} but could not read it back ({error}), so it is not confirmed saved.",
                      False, request=request, file=file_rel)
    if back != data or read_back_problems(back, fields, body):
        return result("placed-not-confirmed",
                      f"Placed {file_rel} but what reads back is not what was written, so it is not confirmed saved.",
                      False, request=request, file=file_rel)
    extra = {}
    message = f"Saved and read back: {file_rel}. {CLOUD_NOTE}"
    if not args.not_a_duplicate:
        late = find_duplicates(record_dir, fields, body, request)
        if late:
            extra["duplicates"] = late
            message += f" Another save of the same content appeared at the same time: {', '.join(late)}. Ask the owner which to keep."
    return result("saved", message, True, request=request, file=file_rel, sha256=sha256(data), **extra)


def cmd_read(args) -> tuple:
    pace = pace_folder(args.pace)
    record_dir = pace / RECORD_DIR
    request = args.request
    if not is_request(request):
        return result("not-read", "That is not a request id.", False)
    if not record_dir.is_dir():
        return result("not-read", f"{RECORD_DIR}/ was not found in {pace}. Check the Pace folder and that it is available here.", False)
    item = load(record_dir, record_name(record_dir, request))
    copies = []
    if record_dir.is_dir():
        _, all_copies, _ = scan_record_names(record_dir)
        copies = [copy_issue(r, n) for r, n in all_copies if r == request]
    if item["state"] == "missing":
        return result("not-found",
                      (f"No file for {request} in {RECORD_DIR}/ as it can be seen here now. That does not show it was never saved: "
                       "it may not have arrived on this computer yet, or it may have been moved or removed."),
                      False, request=request, issues=copies)
    if item["state"] != "readable":
        return result(item["state"], problem_issue(item)["message"], False, request=request, issues=copies)
    record = summary(item, full=True)
    status, message = "found", f"Found and read back: {record['file']}."
    if copies:
        status, message = "conflict", f"Found {record['file']}, but another copy of it is also there. Compare them before relying on either."
    return result(status, message, status == "found", record=record, issues=copies)


def name_filter(stem: str, args) -> bool:
    match = REQUEST.match(stem)
    if args.project and match.group(2) != args.project:
        return False
    when = request_time(stem).date()
    if args.since and when < args.since_date - dt.timedelta(days=1):
        return False
    if args.until and when > args.until_date + dt.timedelta(days=1):
        return False
    return True


def content_filter(item: dict, args) -> bool:
    fields, body = item["fields"], item["body"]
    if args.kind and one(fields, "kind") not in args.kind:
        return False
    if args.origin and one(fields, "from") != args.origin:
        return False
    if args.subject:
        wanted = args.subject.lower()
        if not any(wanted in subject.lower() for subject in fields.get("subject", [])):
            return False
    created = parse_time(one(fields, "created"))
    # The day the record was made: in the owner's time zone when Pace.md names one, else as the record wrote it.
    day = None if created is None else (created.astimezone(args.zone) if args.zone else created).date()
    if args.since and (day is None or day < args.since_date):
        return False
    if args.until and (day is None or day > args.until_date):
        return False
    if args.text:
        haystack = "\n".join([body] + [v for values in fields.values() for v in values]).lower()
        if args.text.lower() not in haystack:
            return False
    return True


def cmd_find(args) -> tuple:
    pace = pace_folder(args.pace)
    record_dir = pace / RECORD_DIR
    if not record_dir.is_dir():
        return result("not-read", f"{RECORD_DIR}/ was not found in {pace}.", False)
    for key in ("since", "until"):
        value = getattr(args, key)
        day = parse_date(value) if value else None
        if value and day is None:
            return result("not-read", f"--{key} needs a real date like 2026-10-01, not {value!r}.", False)
        setattr(args, f"{key}_date", day)
    args.zone, zone_name = None, None
    if args.since or args.until:
        try:
            zone_name, args.zone = owner_time_zone(pace)
        except ValueError as error:
            return result("not-read", f"Could not use your time zone: {error}. No dates were compared, and no time zone was guessed.", False)
    if args.cursor and not is_request(args.cursor):
        return result("not-read", "That cursor is not one this tool gave out.", False)
    names, copies, issues = scan_record_names(record_dir)
    candidates = sorted((stem for stem in names if name_filter(stem, args)), reverse=True)
    if args.cursor:
        candidates = [stem for stem in candidates if stem < args.cursor]
    found, opened, stopped_at = [], 0, None
    content_issues = []
    keys: dict = {}
    separate: dict = {}
    indexes: dict = {}  # each project of a record found, read whole once, to follow its items to where they stand now
    story_copies: set = set()  # second copies of a record in the story of one found, wherever they fall

    def standing(stem: str) -> dict:
        """Where a record stands in its item's story, from every record in its project: what corrects it, whether it is
        a current account, and if not, which are; an item whose corrections loop cannot be settled here."""
        project = REQUEST.match(stem).group(2)
        if project not in indexes:
            indexes[project] = project_index(record_dir, project, names, copies, issues)
        story = story_in(indexes[project], stem)
        story_copies.update(copy for copy in copies if f"{RECORD_DIR}/{copy[1]}" in story["unreliable"])
        out = {}
        if indexes[project]["later"].get(stem):
            out["corrected_by"] = sorted(indexes[project]["later"][stem])
        if story["loop"]:
            return dict(out, current=None, unsettled=True)
        out["current"] = stem in story["current"]
        if story["current"] != [stem]:
            out["current_accounts"] = story["current"]  # two or more: recorded two ways; none: withdrawn
        if not story["current"]:
            out["withdrawn"] = True
        return out

    for index, stem in enumerate(candidates):
        if len(found) >= args.limit or opened >= args.max_open:
            stopped_at = candidates[index - 1] if index else None
            break
        item = load(record_dir, names[stem])
        opened += 1
        if item["state"] in ("damaged", "unreadable", "newer-format"):
            content_issues.append(problem_issue(item))
            continue
        if item["state"] == "missing":
            content_issues.append({"type": "vanished", "file": names[stem],
                                   "message": f"{RECORD_DIR}/{names[stem]} was listed but had gone when opened."})
            continue
        if item["state"] == "invalid":
            content_issues.append(problem_issue(item))
        key = content_key(item["fields"], item["body"], keep_identity=False)
        keys.setdefault(key, []).append(stem)
        separate[stem] = set(" ".join(item["fields"].get("separate-from", [])).split())
        if content_filter(item, args):
            where = standing(stem)
            if args.current and where["current"] is False:
                continue  # corrected or withdrawn: its current account is listed in its place, wherever it falls
            found.append(dict(summary(item, args.full), **where))
    # A record of a project read for where its items stand, which could not be read, could be a correction of one found.
    named = {issue.get("file") for issue in content_issues}
    for project, read in sorted(indexes.items()):
        for name in read["unreadable"]:
            if name not in named:
                content_issues.append({"type": "unsettled", "file": name, "project": project,
                                       "message": (f"{RECORD_DIR}/{name} could not be read, so it could be a correction of a "
                                                   f"record of project {project} found here; where those records stand "
                                                   "is not settled until it is put right.")})
    for stems in keys.values():
        stems = sorted(stems)
        # A pair the owner said is separate (separate-from in either record) is not flagged again.
        close = sorted({s for i, a in enumerate(stems) for b in stems[i + 1:]
                        if request_time(b) - request_time(a) <= DUPLICATE_WINDOW
                        and b not in separate[a] and a not in separate[b] for s in (a, b)})
        if close:
            content_issues.append({"type": "possible-duplicate", "requests": close,
                                   "message": f"These records say the same thing within a week: {', '.join(close)}. Ask the owner which to keep."})
    for request_id, name in copies:
        if name_filter(request_id, args) or (request_id, name) in story_copies:
            content_issues.append(copy_issue(request_id, name))
    next_cursor = stopped_at
    problems = [i for i in content_issues
                if i["type"] in ("damaged", "unreadable", "vanished", "newer-format", "conflict-copy", "unsettled")]
    problems += unread_parts(issues, args.project)  # anything in Record/ that was not read may hide a match
    scope = describe_scope(args)
    if next_cursor:
        coverage = (f"Partial: checked {opened} of {len(candidates)} record files {scope}, newest first. "
                    f"More may match; continue with --cursor {next_cursor}.")
    elif problems:
        coverage = (f"Checked every record file {scope} that is visible here ({opened} opened), "
                    f"but {len(problems)} could not be relied on (see issues), so this is not a complete answer.")
    else:
        coverage = (f"Checked every record file {scope} that is visible here ({opened} opened). "
                    "Files not yet on this computer, or removed, are not included.")
    if args.since or args.until:
        coverage += (f" Dates are compared in {zone_name} time, from Pace.md." if zone_name else
                     " Dates are each record's own written date, because Pace.md names no time zone.")
    if found:
        coverage += (" Each record says whether it is its item's current account, from every record in its project"
                     + ("; only current accounts are listed." if args.current else "."))
    status = "partial" if next_cursor else ("found" if found else "none-found")
    message = f"{len(found)} record(s) on this page. {coverage}"
    return result(status, message, True, records=found, next_cursor=next_cursor, time_zone=zone_name,
                  coverage={"files_in_record": len(names), "candidates": len(candidates), "opened": opened,
                            "complete": not next_cursor and not problems, "statement": coverage},
                  issues=issues + content_issues + unknown_project_issues(pace, found))


def describe_scope(args) -> str:
    parts = []
    if args.project:
        parts.append(f"for project {args.project}")
    if args.since:
        parts.append(f"from {args.since}")
    if args.until:
        parts.append(f"to {args.until}")
    return " ".join(parts) if parts else "in Record/"


def cmd_history(args) -> tuple:
    pace = pace_folder(args.pace)
    record_dir = pace / RECORD_DIR
    request = args.request
    if not is_request(request):
        return result("not-read", "That is not a request id.", False)
    start = load(record_dir, record_name(record_dir, request))
    if start["state"] == "missing":
        return result("not-found", f"No file for {request} in {RECORD_DIR}/ as it can be seen here now. It may not have arrived on this computer, or it may have been moved or removed.", False, request=request)
    if start["state"] not in ("readable", "invalid"):
        return result(start["state"], problem_issue(start)["message"], False, request=request)
    project = one(start["fields"], "project")
    issues, missing = [], []
    records = {request: start}
    # Earlier versions: follow corrects back by direct lookups.
    root, cursor, seen = request, start, {request}
    while one(cursor["fields"], "corrects"):
        before = one(cursor["fields"], "corrects")
        if before in seen:
            issues.append({"type": "loop", "message": f"The corrections loop back to {before}."})
            break
        seen.add(before)
        if not is_request(before):
            missing.append(before)
            issues.append({"type": "missing", "request": before,
                           "message": f"{root} corrects {before!r}, which is not a request id, so the record it means "
                                      "cannot be found."})
            break
        item = load(record_dir, record_name(record_dir, before))
        if item["state"] == "missing":
            missing.append(before)
            issues.append({"type": "missing", "request": before,
                           "message": f"{root} corrects {before}, but no file for {before} is in {RECORD_DIR}/ here."})
            break
        if item["state"] not in ("readable", "invalid"):
            issues.append(problem_issue(item))
            break
        records[before] = item
        root, cursor = before, item
    # Later versions: every record in the project, so one whose request id is earlier than the record it corrects, as a
    # computer with a wrong clock can make, still counts, and any file there that cannot be read leaves this incomplete.
    later, opened, scan_issues = corrections_of(record_dir, project, all_projects=args.all_projects)
    issues.extend(scan_issues)
    queue = [root]
    tree: dict = {}
    while queue:
        node = queue.pop(0)
        children = sorted(later.get(node, []))
        tree[node] = children
        for child in children:
            if child not in records:
                item = load(record_dir, record_name(record_dir, child))
                if item["state"] in ("readable", "invalid"):
                    records[child] = item
            if child not in tree:
                queue.append(child)
    def stands(node, path=()) -> bool:
        """True while an account at or after node still stands (or could not be read)."""
        children = [child for child in tree.get(node, []) if child not in path]
        if not children:
            return node not in records or one(records[node]["fields"], "kind") != "withdrawal"
        return any(stands(child, path + (node,)) for child in children)

    # Competing corrections are settled once every branch but one ends in a withdrawal.
    for node, children in tree.items():
        standing = [child for child in children if stands(child)]
        if len(standing) > 1:
            issues.append({"type": "competing-corrections", "request": node, "requests": standing,
                           "message": (f"{node} has {len(standing)} competing corrections ({', '.join(standing)}). "
                                       "Neither is assumed to be the current account; ask the owner which stands, then "
                                       "correct the one that stands and withdraw the other.")})
    leaves = [node for node, children in tree.items() if not children]
    current = [node for node in leaves if node in records and one(records[node]["fields"], "kind") != "withdrawal"]
    withdrawn = [node for node in leaves if node in records and one(records[node]["fields"], "kind") == "withdrawal"]
    versions = [summary(records[node], args.full) for node in sorted(records)]
    issues.extend(unknown_project_issues(pace, versions[:1]))
    scope = "every project" if args.all_projects else f"project {project}"
    coverage = (f"Looked for corrections in every record file in {scope}, whenever it was made ({opened} opened), as "
                "visible here. A correction not yet on this computer would not be seen.")
    # A file that could not be relied on might itself be a correction, so nothing is settled.
    unreliable = [i for i in issues if i["type"] in ("damaged", "unreadable", "newer-format", "conflict-copy", "loop")]
    unreliable += [i for i in unread_parts(issues, None if args.all_projects else project) if i not in unreliable]
    if missing or unreliable:
        coverage += " Some material is missing or unreliable (see issues), so this history is incomplete."
    if len(current) > 1:
        status, message = "conflict", f"Competing current accounts: {', '.join(current)}. Show both; neither is assumed right."
    elif current:
        status, message = "found", f"Current account: {current[0]}."
    elif withdrawn:
        status, message = "withdrawn", f"Withdrawn by {', '.join(withdrawn)}; nothing replaces it."
    else:
        status, message = "found", "No current account could be identified."
    if (missing or unreliable) and status in ("found", "withdrawn"):
        status = "incomplete"
    if missing:
        message += f" Missing earlier record(s): {', '.join(missing)}."
    if unreliable:
        message += " Some files could not be relied on (see issues); any of them might be a later correction, so this is not settled."
    return result(status, message + " " + coverage, status in ("found", "withdrawn"),
                  request=request, current=current, withdrawn_by=withdrawn, versions=versions,
                  corrections=tree, missing=missing, coverage=coverage, issues=issues)


ACTION_CHANGE_FIELDS = (("state", "state"), ("start", "start"), ("due", "due"), ("owed-by", "owed_by"), ("for", "owed_to"),
                        ("important", "important"), ("objective", "objective"), ("urgent", "urgent"), ("rank", "rank"))
# Who said it and when come from the update itself; every other line of the current account is carried over.
FROM_THE_UPDATE = ("format", "request", "created", "from", "who", "words", "by", "captured", "corrects")


def project_index(record_dir: Path, project: str, names: dict, copies: list, issues: list) -> dict:
    """Every record of one project, read once, so the story of any item in it can be followed (see story_in).

    names, copies and issues are a listing of Record/ by scan_record_names. Holds the fields of each record that could be
    read, which records name each one in corrects ("later"), the records in the project that could not be read
    ("unreadable", by their names inside Record/), and every file that could belong to any of its items but cannot be
    relied on ("unreliable"): those records, and anything in Record/ that was not read and could be one of its records."""
    fields_of, unreadable, unreliable = {}, [], []
    for issue in unread_parts(issues, project):  # a folder or file that was not read could hold part of the story
        unreliable.append(f"{RECORD_DIR}/{issue['file']}" + ("/" if issue["type"] == "unexpected-folder" else ""))
    for stem, name in sorted(names.items()):
        if REQUEST.match(stem).group(2) != project:
            continue
        item = load(record_dir, name)
        if item["state"] in ("readable", "invalid"):
            fields_of[stem] = item["fields"]
        elif item["state"] != "missing":
            unreadable.append(name)
            unreliable.append(f"{RECORD_DIR}/{name}")
    later: dict = {}
    for stem, fields in fields_of.items():
        if one(fields, "corrects"):
            later.setdefault(one(fields, "corrects"), []).append(stem)
    return {"fields": fields_of, "later": later, "unreadable": unreadable, "unreliable": unreliable, "copies": copies,
            "roots": {}, "items": None}


def story_in(index: dict, request: str) -> dict:
    """The story of the item a record belongs to, from its project's index (project_index).

    Returns its records ("members"), the accounts that stand now ("current"), whether its corrections loop, and the
    files that could belong to it but cannot be relied on: a second copy of one of its records, or a record in the
    project that cannot be read. A missing earlier record hides no later account, so it stops nothing here."""
    fields_of, roots = index["fields"], index["roots"]

    def root_of(stem: str) -> tuple:
        if stem not in roots:
            path, node = [stem], stem
            while True:
                earlier = one(fields_of.get(node, {}), "corrects")
                if not earlier:
                    roots[stem] = (node, False)
                elif earlier in path:
                    roots[stem] = (min(path[path.index(earlier):]), True)
                elif earlier not in fields_of:
                    roots[stem] = (earlier, False)
                else:
                    path.append(earlier)
                    node = earlier
                    continue
                break
        return roots[stem]

    if index["items"] is None:  # each item's records, by the record its story starts from, worked out once
        index["items"] = {}
        for stem in fields_of:
            index["items"].setdefault(root_of(stem)[0], set()).add(stem)
    root, _ = root_of(request)
    members = set(index["items"].get(root, ()))
    looped = any(root_of(stem)[1] for stem in members)
    later: dict = {}
    for stem in members:
        earlier = one(fields_of[stem], "corrects")
        if earlier:
            later.setdefault(earlier, []).append(stem)
    current = sorted(stem for stem in members if not later.get(stem) and one(fields_of[stem], "kind") != "withdrawal")
    unreliable = index["unreliable"] + [f"{RECORD_DIR}/{name}" for copied, name in index["copies"]
                                        if copied in members or copied == root]
    return {"members": members, "current": current, "loop": looped, "unreliable": sorted(unreliable)}


def item_story(record_dir: Path, request: str, project: str) -> dict:
    """The story of the item a record belongs to, read from every record in its project, as story_in describes."""
    names, copies, issues = scan_record_names(record_dir)
    return story_in(project_index(record_dir, project, names, copies, issues), request)


def action_changes(fields: dict, args) -> tuple:
    """The new value of each action field this update gives, and the change in plain words, as (values, sentences).

    "none" clears every one but state. A field the update does not give keeps its current value."""
    values, sentences = {}, []
    for key, attr in ACTION_CHANGE_FIELDS:
        now = one(fields, key) or ("open" if key == "state" else "")
        given = getattr(args, attr)
        new = now if given is None else ("" if given.strip().lower() == NO_PROJECT and key != "state" else tidy_value(given))
        if new and given is not None and key in PRIORITY_FIELDS:
            new = priority_value(key, new)[0]
        values[key] = new
        if new == now:
            continue
        if key == "state":
            sentences.append({"done": "Done.", "cancelled": "Cancelled.", "open": "Open again."}.get(new, f"State: {new}."))
        elif key == "due":
            was = f" (was {day_words(parse_date(now))})" if parse_date(now) else ""
            sentences.append(f"Due {day_words(parse_date(new))}{was}." if new else f"No due date now{was}.")
        elif key == "important":
            was = f" (was {'important' if now == 'yes' else 'not important'})" if now else ""
            sentences.append({"yes": "Important", "no": "Not important"}.get(new, "Not marked important or not now") + f"{was}.")
        elif key == "urgent":
            sentences.append("Flagged urgent." if new else "No longer flagged urgent.")
        elif key in ("objective", "rank"):
            was = f" (was {now})" if now else ""
            label = "Objective:" if key == "objective" else "Rank"
            sentences.append(f"{label} {new}{was}." if new else f"No {key} now{was}.")
        elif key == "start":
            was = f" (was {day_words(parse_date(now))})" if parse_date(now) else ""
            sentences.append(f"Starts {day_words(parse_date(new))}{was}." if new else f"No start date now{was}.")
        else:
            label = "owed by" if key == "owed-by" else "for"
            was = f" (was {now})" if now else ""
            sentences.append(f"Now {label} {new}{was}." if new else f"No longer {label} {now}.")
    return values, sentences


def cmd_update_action(args) -> tuple:
    """Save a correction of an action's current account that changes its state, start day, due day, who owes it, who it
    is for, how it is ranked (important, objective, urgent, rank) or its text: a note of the owner's own, such as the
    next step, or the whole text given again.

    Everything else is carried over from the current account: its project, subjects, sources, every other header line
    and its text, with the change added in plain words. Who said it and when come from this update, and a project's
    owner, target and status, which mean nothing on an action, are left out. It is an ordinary correction, saved and
    read back by save_record."""
    pace = pace_folder(args.pace)
    args.pace_path = pace
    record_dir = pace / RECORD_DIR
    earlier = args.corrects or ""
    if not is_request(earlier):
        return result("not-saved", "Not saved: --corrects needs the request id of the action's current account.", False)
    if not is_request(args.request):
        return result("not-saved", "Not saved: a request id is needed first (use new-request with the action's project), "
                      "so a retry can be recognised.", False)
    if not record_dir.is_dir():
        return result("not-saved", f"Not saved: {RECORD_DIR}/ was not found in {pace}. Check the Pace folder and that it is available here.", False)
    before = load(record_dir, record_name(record_dir, earlier))
    if before["state"] == "missing":
        return result("not-saved", f"Not saved: {earlier} was not found in {RECORD_DIR}/ here.", False, request=args.request)
    if before["state"] != "readable":
        return result("not-saved", f"Not saved: {earlier} cannot be relied on ({'; '.join(before.get('problems') or [])}). "
                      "Fix it with create, as records help describes.", False, request=args.request)
    old = before["fields"]
    if one(old, "kind") != "action":
        return result("not-saved", f"Not saved: {earlier} is a {one(old, 'kind')}, not an action. Correct it with create.",
                      False, request=args.request)
    project = one(old, "project")
    if REQUEST.match(args.request).group(2) != project:
        return result("not-saved", f"Not saved: the request {args.request} is for project {REQUEST.match(args.request).group(2)}, "
                      f"but the action is in {project}. Make the request with new-request --project {project}.",
                      False, request=args.request)
    for key, given in (("start", args.start), ("due", args.due)):
        if given is not None and given.strip().lower() != NO_PROJECT and parse_date(given.strip()) is None:
            return result("not-saved", f"Not saved: {key} must be a real date like 2026-11-05, or none, not {given!r}.",
                          False, request=args.request)
    for key in PRIORITY_FIELDS:
        given = getattr(args, key)
        problem = priority_value(key, given)[1] if given is not None and given.strip().lower() != NO_PROJECT else None
        if problem:
            return result("not-saved", f"Not saved: {problem}, or none to clear it.", False, request=args.request)
    values, sentences = action_changes(old, args)
    # A note of the owner's own, such as the next step, or new text in place of the old, is a change on its own too.
    if args.body is not None:
        body = tidy_body(args.body)
        new_text = body != before["body"]
    else:
        note = tidy_body(args.note or "")
        body = tidy_body("\n\n".join(part for part in (before["body"], " ".join(sentences), note) if part.strip()))
        new_text = bool(note)
    if not sentences and not new_text:
        return result("not-saved", "Not saved: nothing would change. Give a new --state, --start, --due, --owed-by, "
                      "--for, --important, --objective, --urgent or --rank, or new text with --note or --body.", False,
                      request=args.request)
    changes = sentences or (["Text replaced."] if args.body is not None else ["Note added."])
    changed = {key for key, _ in ACTION_CHANGE_FIELDS}
    fields = {key: list(values) for key, values in old.items()
              if key not in FROM_THE_UPDATE and key not in changed and key not in PROJECT_FIELDS}
    fields.update({"request": [args.request], "from": [args.origin], "by": [args.by], "corrects": [earlier]})
    for key, value in (("who", args.who), ("words", args.words), ("captured", args.captured)):
        if value and tidy_value(value):
            fields[key] = [tidy_value(value)]
    sources = list(old.get("source") or [])
    try:
        given = [tidy_value(item) for item in args.source or [] if tidy_value(item)]
        given += [source_line(pace, Path(item)) for item in args.source_file or []]
    except OSError as error:
        return result("not-saved", f"Not saved: a source file could not be read ({error}).", False, request=args.request)
    sources += [item for item in given if item not in sources]
    if sources:
        fields["source"] = sources
    for key, _ in ACTION_CHANGE_FIELDS:
        if values[key]:
            fields[key] = [values[key]]
    try:
        saved_before = (record_dir / record_name(record_dir, args.request)).exists()
    except OSError as error:
        return result("not-saved", f"Not saved: {RECORD_DIR}/ could not be checked for {args.request} ({error}).", False,
                      request=args.request)
    if not saved_before:
        # Only the current account can be corrected, and never while it is recorded two ways.
        story = item_story(record_dir, earlier, project)
        current = story["current"]
        if story["loop"]:
            return result("not-saved", f"Not saved: the corrections of {earlier} correct each other, so none of them is the "
                          "current account. Ask the owner which account stands and save it as a new record; the record "
                          "tool cannot correct records that correct each other.", False, request=args.request)
        if story["unreliable"]:
            return result("not-saved", f"Not saved: {', '.join(story['unreliable'])} could be part of this item's story but "
                          "cannot be relied on, so its current account is not settled. Compare them with the owner first.",
                          False, request=args.request, unreliable=story["unreliable"])
        if len(current) > 1:
            others = [stem for stem in current if stem != earlier]
            return result("not-saved", f"Not saved: this item is recorded two ways ({', '.join(current)}). Ask the owner which "
                          f"stands. Save a withdrawal of the other (create --kind withdrawal --corrects {others[0]}), then "
                          "update the one that stands.", False, request=args.request, current=current)
        if not current:
            return result("not-saved", f"Not saved: {earlier} was withdrawn, so there is nothing to update.", False,
                          request=args.request)
        if current != [earlier]:
            return result("not-saved", f"Not saved: {earlier} is not the current account; {current[0]} is. Update that one.",
                          False, request=args.request, current=current)
    # The project id comes from the action itself, so a project whose folder is missing here does not stop it.
    args.allow_unknown_project = True
    out, code = save_record(pace, args, fields, body)
    out["corrects"] = earlier
    out["changes"] = changes
    if out["status"] in ("saved", "already-saved"):
        out["message"] += f" It corrects {earlier}: {' '.join(changes)}"
    return out, code


def cmd_listing(args) -> tuple:
    pace = pace_folder(args.pace)
    record_dir = pace / RECORD_DIR
    if not record_dir.is_dir():
        return result("not-read", f"{RECORD_DIR}/ was not found in {pace}.", False)
    names, copies, issues = scan_record_names(record_dir)
    files = {}
    for stem, name in sorted(names.items()):
        entry = {"size": (record_dir / name).stat().st_size}
        # A kept listing always has fingerprints, so a later compare can see an edit.
        if args.digests or args.compare or args.save:
            try:
                entry["sha256"] = sha256(read_back(record_dir / name))
            except OSError:
                entry["sha256"] = None
        files[name] = entry
    listing = {"format": "record-listing-1", "made": local_text(now_utc()), "files": files}
    if args.compare:
        try:
            earlier = json.loads(input_text(pace, args.compare, "the earlier listing"))
        except json.JSONDecodeError:
            earlier = None
        except (ValueError, OSError) as error:
            return result("not-read", f"Not compared: {error}.", False)
        if not isinstance(earlier, dict) or not isinstance(earlier.get("files", {}), dict):
            return result("not-read", "Not compared: the earlier file is not a listing this tool saved.", False)
        # Files are matched by their own name, so a record archived since the earlier listing is still the same file.
        before = {base_name(name): name for name in earlier.get("files") or {}}
        old = {base_name(name): entry for name, entry in (earlier.get("files") or {}).items()}
        now = {base_name(name): name for name in files}
        files_by = {base_name(name): entry for name, entry in files.items()}
        gone = sorted(set(old) - set(files_by))
        new = sorted(set(files_by) - set(old))
        changed = sorted(n for n in set(old) & set(files_by)
                         if old[n].get("sha256") and old[n].get("sha256") != files_by[n].get("sha256"))
        unchecked = sorted(n for n in set(old) & set(files_by) if not old[n].get("sha256"))
        archived = sorted(n for n in set(old) & set(files_by) if before[n] != now[n])
        parts = []
        if gone:
            parts.append(f"{len(gone)} file(s) in the earlier listing are not here now (removed, moved or not on this computer)")
        if changed:
            parts.append(f"{len(changed)} file(s) changed since the earlier listing, although records are never edited")
        status = "differs" if gone or changed else ("unchecked" if unchecked else "matches")
        made = earlier.get("made", "undated")
        if parts:
            message = "; ".join(parts) + "."
        elif unchecked:
            message = f"Every file in the earlier listing ({made}) is still here."
        else:
            message = f"Every file in the earlier listing ({made}) is still here unchanged."
        if unchecked:
            message += (f" {len(unchecked)} file(s) had no fingerprint in the earlier listing, so only their presence was checked, "
                        "not whether they changed. Save a new listing to check for changes from now on.")
        if new:
            message += f" {len(new)} file(s) are new since then."
        if archived:
            message += f" {len(archived)} file(s) are now in their year and month folders, moved there by archiving."
        return result(status, message, status == "matches", missing=gone, changed=changed, new=new,
                      unchecked=unchecked, archived=archived, issues=issues + [copy_issue(r, n) for r, n in copies])
    if args.save:
        target = given_file(pace, args.save)
        if record_dir.resolve() in target.parents:
            return result("not-saved", "A listing is not a record; save it outside Record/.", False)
        data = (json.dumps(listing, indent=1, sort_keys=True) + "\n").encode("utf-8")
        try:
            outcome = place_new(target, data)
        except OSError as error:
            return result("not-saved", f"Listing not saved: {error}", False)
        if outcome == "exists":
            return result("not-saved", f"Listing not saved: {target} already exists and was not overwritten.", False)
        if read_back(target) != data:
            return result("placed-not-confirmed", f"Listing placed at {target} but did not read back the same.", False)
        message = f"Listing of {len(files)} record file(s), with their fingerprints, saved and read back at {target}. Keep it somewhere separate to compare later."
        unopened = sorted(name for name, entry in files.items() if entry.get("sha256") is None)
        if unopened:
            message += f" {len(unopened)} file(s) could not be opened, so they have no fingerprint and a later compare checks only that they are there."
        return result("saved", message, True, file=str(target), count=len(files), unopened=unopened)
    return result("listed", f"{len(files)} record file(s) visible here now.", True, listing=listing,
                  issues=issues + [copy_issue(r, n) for r, n in copies])


# ---------------------------------------------------------------- exact-act confirmations

def act_bytes(path: Path) -> bytes:
    data = path.read_bytes()
    if not data:
        raise ValueError("the exact act file is empty")
    return data


def act_location(pace: Path, path: str) -> str:
    return rel(pace, given_file(pace, path))


def recorded_path(pace: Path, recorded: str, fingerprint: str = "") -> Path:
    """A path a record wrote, from the Pace folder, followed to where its file is now, as followed_path describes, so
    older records never need changing. Where it leads nowhere, the path as written."""
    return followed_path(pace, recorded, fingerprint)[0]


# Rows of a move list that took a file or folder to a new place, which a path a record wrote is followed through. A
# "zip" row says a file was packed into a zip file, which no path leads into.
MOVE_ACTIONS = ("move", "move-folder", "rename")
_MOVE_CACHE: dict = {}
MAX_FINGERPRINT_FILES = 100_000  # files looked at for one with a recorded fingerprint, so a search stays quick


def moves_files(pace: Path) -> list:
    """Every move list the tools read: Project info/Moves.csv, where the tools list what they move, and Moves.csv in an
    archive at the top of 1 Projects/ or in a folder there, such as a client's 99. Archive/, where earlier tidying
    listed its moves."""
    found = []
    info = pace / INFO_DIR / MOVES_FILE
    if info.is_file():
        found.append(info)
    base = pace / PROJECTS_DIR
    try:
        with os.scandir(base) as entries:
            top = sorted(entry.name for entry in entries if entry.is_dir())
    except OSError:
        return found
    for folder in [base] + [base / name for name in top]:
        try:
            with os.scandir(folder) as entries:
                names = sorted(entry.name for entry in entries if entry.is_dir() and is_archive_dir(entry.name))
        except OSError:
            continue
        found += [folder / name / MOVES_FILE for name in names if (folder / name / MOVES_FILE).is_file()]
    return found


def move_path(pace: Path, written: str) -> str:
    """A path a move list wrote, from the Pace folder with forward slashes; "" for one outside the Pace folder."""
    text = (written or "").strip().replace("\\", "/")
    if not text:
        return ""
    if re.match(r"^[A-Za-z]:/", text) or text.startswith("/"):
        root = str(pace).replace("\\", "/").rstrip("/") + "/"
        if text.lower().startswith(root.lower()):
            text = text[len(root):]
        else:
            return ""
    while text.startswith("./"):
        text = text[2:]
    return text.strip("/")


def move_rows(pace: Path) -> list:
    """(old, new, action) for each row of every move list, in the order they were written, the paths from the Pace
    folder with forward slashes. A list that cannot be read is left out."""
    import csv  # only the commands that follow a path read a move list
    rows = []
    for path in moves_files(pace):
        try:
            st = path.stat()
        except OSError:
            continue
        key = (str(path), st.st_mtime_ns, st.st_size)
        cached = _MOVE_CACHE.get(key)
        if cached is None:
            cached = []
            try:
                with open(path, encoding="utf-8-sig", errors="replace", newline="") as handle:
                    for row in csv.DictReader(handle):
                        old, new = move_path(pace, row.get("old_path") or ""), move_path(pace, row.get("new_path") or "")
                        action = (row.get("action") or "").strip().lower()
                        if old and new and old != new:
                            cached.append((old, new, action))
            except (OSError, csv.Error, UnicodeError):
                cached = []
            _MOVE_CACHE[key] = cached
        rows += cached
    return rows


def path_key(text: str) -> str:
    return "/".join(name_key(part) for part in text.split("/") if part)


MAX_MOVE_STEPS = 400  # places looked at while following one path through the move lists


def follow_moves(pace: Path, written: str):
    """The place now of a path moved since it was written, by the move lists, each move followed in turn; None when no
    row moved it, or it leads nowhere. A folder's row moves everything in it. Where rows disagree, as after a move was
    undone and made again, the row naming the longest part of the path is tried first, and a later row before an
    earlier one; a way that leads nowhere is left for the next. A place a move leads to that is gone is also looked for
    through folders renamed or numbered since, as numbered_path describes."""
    index: dict = {}
    for old, new, action in move_rows(pace):
        if action in MOVE_ACTIONS:
            index.setdefault(path_key(old), []).insert(0, new)  # a later row before an earlier one
    if not index:
        return None
    start = written.strip("/")
    seen, looked = {path_key(start)}, [0]

    def onward(current: str, depth: int):
        parts = current.split("/")
        for cut in range(len(parts), 0, -1):  # the longest part of the path a row names first
            for new in index.get(path_key("/".join(parts[:cut])), ()):
                hit = "/".join([new] + parts[cut:])
                key = path_key(hit)
                if key in seen:
                    continue
                seen.add(key)
                looked[0] += 1
                if looked[0] > MAX_MOVE_STEPS:
                    return None
                if os.path.lexists(pace / hit):
                    return hit
                if hit.split("/", 1)[0] == PROJECTS_DIR:
                    numbered = numbered_path(pace, Path(hit))
                    if numbered is not None:
                        return numbered.as_posix()
                if depth < 20:
                    found = onward(hit, depth + 1)
                    if found:
                        return found
        return None

    return onward(start, 0)


def is_project_folder(pace: Path, folder: Path) -> bool:
    """Whether a folder in 1 Projects/ is a project's: it holds a Pace project.md, or Project info/ has one for it."""
    if (folder / PROJECT_FILE).is_file():
        return True
    try:
        inside = folder.relative_to(pace / PROJECTS_DIR)
    except ValueError:
        return False
    return bool(inside.parts) and (pace / INFO_DIR / inside / PROJECT_FILE).is_file()


def fingerprint_in_project(pace: Path, path: Path, fingerprint: str):
    """The one file with this name and fingerprint in the folder of the project a path in 1 Projects/ names, outside
    the folders of the projects inside it. None when the path no longer leads to a project's folder, when a numbered
    folder on the path below that project is gone, since it may have been another project, or when there is not
    exactly one. A record is never followed into another project's copy."""
    fingerprint = fingerprint.strip().lower().removeprefix("sha256:")
    if not re.fullmatch(r"[0-9a-f]{64}", fingerprint):
        return None
    parts = path.parts
    project, gone = None, False
    for cut in range(2, len(parts)):  # each folder on the path below 1 Projects/
        name = parts[cut - 1]
        if not gone:
            prefix = Path(*parts[:cut])
            now = prefix if (pace / prefix).is_dir() else numbered_path(pace, prefix)
            if now is not None and (pace / now).is_dir():
                if is_project_folder(pace, pace / now):
                    project = now
                continue
            gone = True
        if folder_number(name)[0] is not None and not is_working_dir(name):
            return None  # a numbered folder on the path is gone: it may have been another project
    if project is None:
        return None
    matches, looked = [], 0
    for current, dirs, files in os.walk(pace / project):
        here = Path(current)
        dirs[:] = [folder for folder in dirs if not folder.startswith(".") and not is_project_folder(pace, here / folder)]
        for file in files:
            if name_key(file) != name_key(path.name):
                continue
            try:
                if sha256((here / file).read_bytes()) == fingerprint:
                    matches.append(here / file)
            except OSError:
                continue
        looked += len(files) + 1
        if looked > MAX_FINGERPRINT_FILES or len(matches) > 1:
            break
    return matches[0] if len(matches) == 1 else None


def followed_path(pace: Path, recorded: str, fingerprint: str = "") -> tuple:
    """(path, how) for a path a record wrote, from the Pace folder: where its file is now, and how it was found. Records
    are never rewritten, so a path leads to its file however the folders have changed since:

    - "as written": the file is there;
    - "renamed": Projects/ became 1 Projects/ in 3.11.0, and from 3.16.0 a project folder or its Documents/ may have
      gained a number, as numbered_path describes;
    - "move list": a move list says where it went, as move_rows describes;
    - "documents": from 3.22.0 a project keeps its files in its own folder, so Documents/ or 01. Documents/ inside a
      project is dropped from the path;
    - "final to archive": a copy in Final/ that a later version replaced is in the archive beside Final/;
    - "fingerprint": the one file with the same name and the fingerprint the record holds in the folder of the
      project the path names, as fingerprint_in_project describes, never in another project's;
    - "nowhere": none of these found it, and the path is as written.
    An absolute path is used as written."""
    path = Path(recorded)
    if path.is_absolute():
        return path.resolve(), "as written"
    if path.parts and path.parts[0] in RENAMED_FOLDERS and not (pace / path).exists():
        path = Path(RENAMED_FOLDERS[path.parts[0]], *path.parts[1:])
    if (pace / path).exists():
        return (pace / path).resolve(), "as written" if Path(recorded) == path else "renamed"
    in_projects = path.parts[:1] == (PROJECTS_DIR,)

    def by_name(candidate: Path):
        if (pace / candidate).exists():
            return candidate
        if candidate.parts[:1] == (PROJECTS_DIR,):
            return numbered_path(pace, candidate)
        return None

    if in_projects:
        numbered = numbered_path(pace, path)
        if numbered is not None:
            return (pace / numbered).resolve(), "renamed"
    moved = follow_moves(pace, path.as_posix())
    if moved:
        return (pace / moved).resolve(), "move list"
    tried = [path]
    if in_projects:
        for index, part in enumerate(path.parts):
            if index >= 2 and is_working_dir(part):
                lifted = Path(*path.parts[:index], *path.parts[index + 1:])
                tried.append(lifted)
                found = by_name(lifted)
                if found is not None:
                    return (pace / found).resolve(), "documents"
                moved = follow_moves(pace, lifted.as_posix())
                if moved:
                    return (pace / moved).resolve(), "move list"
        for candidate in list(tried):
            parts = candidate.parts
            for index in range(1, len(parts) - 1):
                if name_key(parts[index]) != name_key(FINAL_DIR):
                    continue
                around = by_name(Path(*parts[:index])) if index > 1 else Path(PROJECTS_DIR)
                if around is None:
                    continue
                try:
                    with os.scandir(pace / around) as entries:
                        archives = sorted(entry.name for entry in entries if entry.is_dir() and is_archive_dir(entry.name))
                except OSError:
                    archives = []
                for archive in archives:
                    if (pace / around / archive / Path(*parts[index + 1:])).exists():
                        return (pace / around / archive / Path(*parts[index + 1:])).resolve(), "final to archive"
    if fingerprint and path.name and in_projects:
        found = fingerprint_in_project(pace, path, fingerprint)
        if found is not None:
            return found.resolve(), "fingerprint"
    return (pace / path).resolve(), "nowhere"


def folder_number(name: str) -> tuple:
    """(number, name) for a numbered folder, such as (2, "Budget 2027") for 02. Budget 2027; (None, name) otherwise,
    as for 24 Hour Fitness or 2026 Tax return, whose digits are part of the name."""
    match = NUMBERED_FOLDER.fullmatch(name)
    return (int(match.group(1)), match.group(2)) if match else (None, name)


def name_key(name: str) -> str:
    """A folder name for telling whether two folders are the one the owner means: in any letter case, letter by letter
    as Windows compares names (so Strasse and Straße stay two), and with an accented letter written in either Unicode
    form, since a file browser shows both the same."""
    return "".join(char.upper() if len(char.upper()) == 1 else char for char in unicodedata.normalize("NFC", name))


def plain_name(name: str) -> str:
    """A folder's name without its number, as pages and chat show it: Budget 2027 for 02. Budget 2027."""
    return folder_number(name)[1]


def numbered_name(number: int, name: str) -> str:
    return f"{number:02d}. {name}"


def is_working_dir(name: str) -> bool:
    """True for a project's Documents/: Documents or 01. Documents, in any case. Any other number before Documents, such
    as 07. Documents or 2024 Documents, makes an ordinary folder."""
    return name_key(name) in (name_key(WORKING_DIR), name_key(numbered_name(DOCUMENTS_NUMBER, WORKING_DIR)))


def documents_like(name: str) -> bool:
    """True for a name a project cannot have, since its folder would read as a project's Documents/."""
    return name_key(plain_name(name)) == name_key(WORKING_DIR) or name_key(name) == name_key(WORKING_DIR)


def working_dir(project: Path) -> Path:
    """Where a project's own files are. From 3.22.0 that is the project's own folder; a project not moved over yet keeps
    them in its 01. Documents/, or Documents/ if it is not numbered yet."""
    try:
        with os.scandir(project) as entries:
            names = sorted(entry.name for entry in entries if is_working_dir(entry.name) and entry.is_dir())
    except OSError:
        names = []
    chosen = [name for name in names if folder_number(name)[0] is not None] or names
    return project / chosen[0] if chosen else project


def info_mirror(pace: Path, folder: Path) -> Path:
    """The folder in Project info/ with the same name and place as a folder in 1 Projects/."""
    return pace / INFO_DIR / folder.relative_to(pace / PROJECTS_DIR)


def info_level(pace: Path, entry: dict) -> Path:
    """Where the folders in Project info/ of the projects inside this one go: in its own folder there, or, for a project
    not moved over yet, the folder there with the same name and place as its folder in 1 Projects/."""
    return pace / entry["info"] if entry.get("layout") == "info" else info_mirror(pace, pace / entry["folder"])


def free_numbers(level: Path, in_project: bool, here=None, projects_here=None, also_used=()):
    """The numbers new project folders here can take, in order: those after the highest number a project folder here
    has (and after 01, which a project keeps for the Documents/ it had before 3.22.0), then, once those run out, the ones
    below it, never one a folder here already starts with, nor one in also_used, such as one a folder in the matching
    place in Project info/ starts with, up to 99. So a folder of the owner's own, such as 99. Archive, keeps its number
    and holds no one back. projects_here names the project folders here, as the scan found them; without it, a folder
    holding Pace project.md is one. Raises OSError when the folder cannot be listed."""
    if here is None:
        with os.scandir(level) as entries:
            here = [(entry.name, entry.is_dir()) for entry in entries]
    used, projects = set(also_used), [DOCUMENTS_NUMBER] if in_project else []
    known = {name_key(name) for name in projects_here or ()}
    for name, is_dir in here:
        number = folder_number(name)[0]
        if number is None or not is_dir:
            continue
        used.add(number)
        if name_key(name) in known:
            projects.append(number)
            continue
        try:
            if (level / name / PROJECT_FILE).exists():
                projects.append(number)
        except OSError:
            pass
    highest, lowest = max(projects, default=0), DOCUMENTS_NUMBER + 1 if in_project else 1
    return ([number for number in range(highest + 1, HIGHEST_NUMBER + 1) if number not in used] +
            [number for number in range(lowest, highest) if number not in used])


def next_number(level: Path, in_project: bool, projects_here=None, also_used=()):
    """The number a new project folder here gets, or None when none is left. Raises OSError when it cannot be listed."""
    numbers = free_numbers(level, in_project, projects_here=projects_here, also_used=also_used)
    return numbers[0] if numbers else None


def numbers_in(folder: Path) -> set:
    """The numbers the folders in a folder start with; none when it is not there or cannot be listed."""
    try:
        with os.scandir(folder) as entries:
            return {folder_number(entry.name)[0] for entry in entries if entry.is_dir()} - {None}
    except OSError:
        return set()


def projects_at(pace: Path, projects: list, level: Path) -> set:
    """The names of the project folders directly in a folder of 1 Projects/, as the scan found them."""
    where = rel(pace, level)
    return {Path(entry["folder"]).name for entry in projects if Path(entry["folder"]).parent.as_posix() == where}


def redirected(pace: Path, folder: Path) -> bool:
    """True when a folder is reached through a link or junction below 1 Projects/ (or Project info/, for a folder there),
    or is not inside either at all: renaming it there would rename something else, or something outside Pace. 1 Projects/
    itself may be a link."""
    base = pace / (INFO_DIR if folder.parts[len(pace.parts):len(pace.parts) + 1] == (INFO_DIR,) else PROJECTS_DIR)
    try:
        real = os.path.normcase(os.path.realpath(folder))
        expected = os.path.normcase(os.path.join(os.path.realpath(base), *folder.relative_to(base).parts))
    except (OSError, ValueError):
        return True
    return real != expected


def outside_numbering(pace: Path, entry: dict, every: set) -> bool:
    """True for a project the folders tool leaves as it is by design, so it never waits for a number: one inside a
    folder that is not a project, such as a repository checkout or a copy of a Pace folder, and one reached through a
    link or junction. every is the set of project folders found."""
    around = [parent.as_posix() for parent in Path(entry["folder"]).parents if parent.parts[1:]]
    return any(parent not in every for parent in around) or redirected(pace, pace / entry["folder"])


def numbered_path(pace: Path, path: Path):
    """The path a record wrote, followed through folders numbered since it was written, such as 1 Projects/Kowhai Books/
    Documents/a.txt to 1 Projects/01. Kowhai Books/01. Documents/a.txt; None when it leads nowhere, or where two
    folders could be meant.

    A name is matched in any letter case and either Unicode form, as the record tool matches names. A folder no longer
    there under the name as written is looked for beside it as that name after a number, and only as the same kind of
    folder: a project's Documents/ only as its 01. Documents/, directly in the project's folder, and any other folder
    as one that is not a project's Documents folder, a project folder (one holding Pace project.md) before a folder of
    the owner's own. A folder still there under the name as written is used first. When the rest of the path is not
    inside it, a numbered one is tried in its place only for a project's Documents/, or as a project folder where the
    folder there is empty, as when OneDrive makes one again under an old name: never in place of a project folder, or
    of a folder of the owner's own that holds anything.

    A project's folder renamed by hand is followed as the record tool finds it, while its folder in Project info/
    still has the name as written: beside where it was, the one folder with its number, or else the one with its name
    under another number, that is no other project's folder.

    Names are all a path holds, so this cannot tell apart two folders that have had the same name: a path written
    before numbering can lead to another project of the same name made since its own was renamed, moved or deleted.
    Any other number changed or taken off by hand is not followed, and a confirmation of a file in such a folder reads
    as not checked.
    """
    parts = path.parts

    def is_project(folder: Path) -> bool:
        """A project folder: one holding Pace project.md, or one with the same name and place in Project info/ holding it."""
        try:
            return (folder / PROJECT_FILE).is_file() or (info_mirror(pace, folder) / PROJECT_FILE).is_file()
        except (OSError, ValueError):
            return False

    def ways(here: Path, part: str) -> list:
        try:
            with os.scandir(here) as entries:
                names = {entry.name: entry.is_dir() for entry in entries}
        except OSError:
            return [part] if (here / part).exists() else []
        if not (here / part).exists():  # the same name in another case or Unicode form, as some systems keep it
            same = [name for name in names if name_key(name) == name_key(part)]
            part = same[0] if len(same) == 1 else part
        written = here / part
        found = [part] if written.exists() else []
        since = [name for name, is_dir in names.items() if is_dir and name != part and folder_number(name)[0] is not None
                 and name_key(plain_name(name)) == name_key(part)]
        in_project = is_project(here)
        documents = in_project and is_working_dir(part)
        since = [name for name in since if (in_project and is_working_dir(name)) == documents]
        there = written.is_dir()
        if documents:
            fits = since
        elif there and (is_project(written) or has_content(written)):
            fits = []
        else:
            projects = [name for name in since if is_project(here / name)]
            fits = projects or ([] if there else since)
        if not found and not fits:
            fits = renamed_by_hand(here, part, names)
        return found + fits if len(fits) == 1 else found

    def renamed_by_hand(here: Path, part: str, names: dict) -> list:
        """The folder a project's folder was renamed to by hand, as scan_projects finds it: its folder in Project info/
        still has the name as written, and beside where it was, one folder has its number, or else its name under
        another number, and is no other project's folder, archive or Documents folder."""
        try:
            if not (info_mirror(pace, here / part) / PROJECT_FILE).is_file():
                return []
        except (OSError, ValueError):
            return []
        number, plain = folder_number(part)
        pool = [name for name, is_dir in names.items() if is_dir and name != part and not name.startswith(".")
                and not is_archive_dir(name) and not is_working_dir(name) and not is_project(here / name)]
        by_number = [name for name in pool if number is not None and folder_number(name)[0] == number]
        by_name = [name for name in pool if name_key(plain_name(name)) == name_key(plain)
                   and folder_number(name)[0] != number]
        fits = by_number or by_name
        return fits if len(fits) == 1 else []

    led_nowhere: set = set()

    def follow(here: Path, index: int):
        if index == len(parts):
            return []
        if (here, index) in led_nowhere:
            return None
        for name in ways(here, parts[index]):
            rest = follow(here / name, index + 1)
            if rest is not None:
                return [name] + rest
        led_nowhere.add((here, index))
        return None

    followed = follow(pace, 0)
    return Path(*followed) if followed else None


def system_rename_no_replace(source: Path, target: Path) -> bool:
    """Ask the system itself to rename without replacing anything at the target, as Linux (renameat2) and macOS
    (renamex_np) can: True once renamed; False where it cannot be asked, or this folder cannot do it. Raises OSError,
    such as FileExistsError when something is at the target, when the system refused."""
    linux, mac = sys.platform.startswith("linux"), sys.platform == "darwin"
    if os.name == "nt" or not (linux or mac):
        return False
    try:
        import ctypes  # some Python builds have no ctypes; then the target is looked for just before
        call = getattr(ctypes.CDLL(None, use_errno=True), "renameat2" if linux else "renamex_np")
    except (ImportError, OSError, AttributeError):
        return False
    old, new = os.fsencode(str(source)), os.fsencode(str(target))
    if linux:
        call.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
        here = -100  # AT_FDCWD
        arguments = (here, old, here, new, 1)  # RENAME_NOREPLACE
    else:
        call.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
        arguments = (old, new, 4)  # RENAME_EXCL
    call.restype = ctypes.c_int
    if call(*arguments) == 0:
        return True
    failed = ctypes.get_errno()
    if failed in (errno.EINVAL, errno.ENOSYS, errno.ENOTSUP, errno.EOPNOTSUPP):
        return False
    raise OSError(failed, os.strerror(failed), str(target))


def rename_no_replace(source: Path, target: Path) -> None:
    """Rename, refusing to replace a file or folder already at the target. Windows always refuses; on Linux and macOS
    the system is asked to refuse; elsewhere, or where a folder cannot do that, the target is looked for just before."""
    if system_rename_no_replace(source, target):
        return
    if os.name != "nt" and os.path.lexists(target):
        raise FileExistsError(errno.EEXIST, os.strerror(errno.EEXIST), str(target))
    os.rename(source, target)  # on Windows this refuses an existing target itself


def has_content(folder: Path) -> bool:
    """True when a folder holds anything but the files systems leave behind; one that cannot be listed counts as full."""
    try:
        with os.scandir(folder) as entries:
            return any(entry.name.lower() not in IGNORED_NAMES for entry in entries)
    except OSError:
        return True


def same_folder(one_path: Path, other: Path) -> bool:
    """True when two paths are one folder, for example a link or junction kept under the old name."""
    try:
        return os.path.samefile(one_path, other)
    except OSError:
        return False


def old_folder_steps(pace: Path) -> list:
    """What to do about each folder still named as before 3.11.0: rename it, or move what is in it when both exist.
    A link under the old name that leads to the numbered folder needs nothing doing."""
    steps = []
    for name, new in RENAMED_FOLDERS.items():
        old, numbered = pace / name, pace / new
        if not old.is_dir() or same_folder(old, numbered):
            continue
        if not numbered.exists():
            steps.append(f"rename {name}/ to {new}/")
        elif not numbered.is_dir():
            steps.append(f"{new} is a file, not a folder: move it aside, then rename {name}/ to {new}/")
        elif has_content(old):
            steps.append(f"move what is in {name}/ into {new}/, then remove the empty {name}/")
    return steps


def old_folder_names(pace: Path) -> str:
    """A sentence naming folders still called what they were before 3.11.0 and what to do, or "" when there are none."""
    steps = old_folder_steps(pace)
    if not steps:
        return ""
    return (" This Pace folder still has folders named as before release 3.11.0: " + "; ".join(steps) +
            ". Updates help, under Folder names from 3.11.0, gives the steps.")


def confirmation_file(pace: Path, recorded: str) -> Path:
    # A recorded relative path always starts from the Pace folder. An act's file is never looked for by its fingerprint:
    # a copy with the same bytes elsewhere, such as one OneDrive made again, is not the file the owner confirmed.
    return recorded_path(pace, recorded)


def check_act(pace: Path, fields: dict, path: str | None = None) -> str | None:
    recorded = one(fields, "act-file")
    expected = confirmation_file(pace, recorded)
    supplied = given_file(pace, path) if path and Path(path).expanduser().is_absolute() else recorded_path(pace, path) if path else None
    if path and supplied != expected:
        return "The supplied act file is not the one named in the record."
    try:
        current = sha256(act_bytes(expected))
    except (OSError, ValueError) as error:
        return f"The exact act file could not be checked: {error}."
    if current != one(fields, "act-sha256"):
        return "The exact act content has changed since it was shown and recorded. Obtain new words for the changed act."
    return None


def cmd_propose(args) -> tuple:
    pace = pace_folder(args.pace)
    try:
        digest = sha256(act_bytes(given_file(pace, args.act_file)))
    except (OSError, ValueError) as error:
        return result("pending", f"Could not show the proposed act: {error}", False)
    return result("proposed", "Proposed only. Show the exact file and its source or before-and-after to the owner; no confirmation has been recorded.",
                  True, act=args.act, act_file=act_location(pace, args.act_file), act_sha256=digest)


def cmd_confirm(args) -> tuple:
    pace = pace_folder(args.pace)
    if not args.owner_current or not tidy_value(args.owner_words or ""):
        return result("proposed", "No current, explicit owner words for this exact act. A source quote or a guessed yes is not a confirmation.", False)
    if not args.source:
        return result("proposed", "Show and name at least one source or before-and-after for this act before requesting confirmation.", False)
    if not re.fullmatch(r"[0-9a-f]{64}", args.shown_sha256 or ""):
        return result("proposed", "The fingerprint of the exact content shown to the owner is needed.", False)
    location = act_location(pace, args.act_file)
    try:
        digest = sha256(act_bytes(given_file(pace, args.act_file)))
    except (OSError, ValueError) as error:
        return result("pending", f"Cannot check the act now: {error}", False)
    if digest != args.shown_sha256:
        return result("proposed", "The act has changed since it was shown. Show the new act and obtain new owner words.", False)
    fields = {"request": [args.request], "project": [args.project], "kind": ["confirmation"],
              "subject": [tidy_value(args.subject)], "from": ["owner"],
              "words": [tidy_value(args.owner_words)], "source": [tidy_value(s) for s in args.source],
              "by": [tidy_value(args.by)], "act": [tidy_value(args.act)],
              "act-file": [location], "act-sha256": [digest]}
    if args.corrects:
        fields["corrects"] = [args.corrects]
    out, code = save_record(pace, args, fields, "Owner's current words above confirm the exact act named here, not any later changed content.")
    if code or out["status"] not in ("saved", "already-saved"):
        out["confirmation_state"] = "pending"
        return out, 1
    # A file could change during the save. Do not return confirmed until the act and record read back together.
    checked, check_code = confirmation_state(pace, args.request, args.act_file)
    if check_code or checked["status"] != "confirmed":
        checked["save_status"] = out["status"]
        return checked, 1
    checked["save_status"] = out["status"]
    return checked, 0


def confirmation_state(pace: Path, request: str, path: str | None = None) -> tuple:
    if not is_request(request):
        return result("pending", "Not a record request id.", False)
    record_dir = pace / RECORD_DIR
    if not record_dir.is_dir():
        return result("pending", "Record/ is not available for read-back.", False)
    item = load(record_dir, record_name(record_dir, request))
    if item["state"] != "readable" or one(item.get("fields") or {}, "kind") != "confirmation":
        return result("pending", "No readable exact-act confirmation record for this request. A create receipt alone is not confirmation.", False)
    names, copies, _ = scan_record_names(record_dir)
    if any(r == request for r, _ in copies):
        return result("pending", "A competing copy exists for this record; compare it before relying on either.", False)
    fields = item["fields"]
    # Corrections are looked for in every record of the project, so one whose request id is earlier than this one, as a
    # computer with a wrong clock can make, still counts, and any file there that cannot be read could be one, as for
    # history.
    later, _, issues = corrections_of(record_dir, one(fields, "project"))
    # Damaged or unreadable files in the scanned project, or anything in Record/ not read, could hide a correction.
    if any(i.get("type") in ("damaged", "unreadable", "newer-format", "conflict-copy") for i in issues) or \
            unread_parts(issues, one(fields, "project")):
        return result("pending", "The correction search has unreadable or competing files; no current confirmation can be established here.", False, issues=issues)
    if later.get(request):
        return result("superseded", "This confirmation has a later correction or withdrawal. Read the later record and obtain fresh words if the act changed.",
                      False, corrected_by=sorted(later[request]))
    problem = check_act(pace, fields, path)
    if problem:
        return result("pending", problem, False, request=request)
    return result("confirmed", f"Confirmed (recorded): {RECORD_DIR}/{record_name(record_dir, request)} was read back and the exact act still matches. {CLOUD_NOTE}",
                  True, request=request, act_sha256=one(fields, "act-sha256"))


def cmd_confirmation_status(args) -> tuple:
    pace = pace_folder(args.pace)
    out, code = confirmation_state(pace, args.request, args.act_file)
    if args.reference_request:
        reference, ref_code = approval_reference_state(pace, args.reference_request, args.request)
        out["client_approval_reference"] = reference
        if ref_code:
            return result("pending", "The client approval reference could not be checked; do not claim a client decision for this act.",
                          False, owner_confirmation=out, client_approval_reference=reference)
    return out, code


def approval_reference_state(pace: Path, request: str, linked: str) -> tuple:
    if not is_request(request):
        return result("pending", "Not a record request id.", False)
    item = load(pace / RECORD_DIR, record_name(pace / RECORD_DIR, request))
    fields = item.get("fields") or {}
    if item["state"] != "readable" or one(fields, "kind") != "approval-reference" or one(fields, "confirmation-request") != linked:
        return result("pending", "No readable client approval reference linked to this confirmation.", False)
    current, current_code = confirmation_state(pace, linked)
    if current_code:
        return result("pending", "The linked owner confirmation is not current or its exact content cannot be checked.", False)
    confirmed = load(pace / RECORD_DIR, record_name(pace / RECORD_DIR, linked))
    if confirmed["state"] != "readable" or one(confirmed["fields"], "kind") != "confirmation":
        return result("pending", "The linked confirmation could not be read back.", False)
    if (one(fields, "act-sha256") != one(confirmed["fields"], "act-sha256") or
            one(fields, "act-file") != one(confirmed["fields"], "act-file") or
            one(fields, "act") != one(confirmed["fields"], "act")):
        return result("pending", "Client reference and confirmation name different acts or fingerprints.", False)
    if check_act(pace, fields):
        return result("pending", "The exact content no longer matches the client's recorded reference.", False)
    names, copies, _ = scan_record_names(pace / RECORD_DIR)
    if any(r == request for r, _ in copies):
        return result("pending", "The client reference has a competing copy.", False)
    later, _, issues = corrections_of(pace / RECORD_DIR, one(fields, "project"))  # as confirmation_state
    if later.get(request) or any(i.get("type") in ("damaged", "unreadable", "newer-format", "conflict-copy") for i in issues) \
            or unread_parts(issues, one(fields, "project")):
        return result("pending", "The client reference was corrected or its history cannot be checked.", False)
    decision = one(fields, "approval-decision")
    return result("reference-recorded", f"Client {decision} decision reference recorded and content checked locally. This tool has not contacted the client's approval system or verified the account.",
                  True, decision=decision, approver=one(fields, "approval-approver"), reference=one(fields, "approval-reference"))


def cmd_approval_reference(args) -> tuple:
    pace = pace_folder(args.pace)
    if not args.available:
        return result("pending", "Client approval result unavailable. No client reference was saved or inferred.", False)
    if args.decision not in ("accepted", "declined") or args.system not in ("teams", "power-automate") or not parse_time(args.decision_time):
        return result("pending", "A client system, accepted or declined decision, and decision time with UTC offset are needed.", False)
    owner, code = confirmation_state(pace, args.confirmation_request)
    if code:
        return result("pending", "The linked exact act is not currently confirmed; do not attach a client decision to changed content.", False, owner_confirmation=owner)
    original = load(pace / RECORD_DIR, record_name(pace / RECORD_DIR, args.confirmation_request))["fields"]
    if args.project != one(original, "project"):
        return result("pending", "Client reference must stay in the confirmation's project.", False)
    fields = {"request": [args.request], "project": [args.project], "kind": ["approval-reference"],
              "subject": [tidy_value(args.subject)], "from": ["agent"], "by": [tidy_value(args.by)],
              "source": [tidy_value(args.source)], "act": [one(original, "act")],
              "act-file": [one(original, "act-file")], "act-sha256": [one(original, "act-sha256")],
              "confirmation-request": [args.confirmation_request], "approval-system": [args.system],
              "approval-approver": [tidy_value(args.approver)], "approval-decision": [args.decision],
              "approval-time": [args.decision_time], "approval-reference": [tidy_value(args.reference)]}
    out, code = save_record(pace, args, fields, "Reference supplied from the client's approval system; no live account or integration was checked by Pace.")
    if code:
        out["confirmation_state"] = "pending"
        return out, 1
    checked, check_code = approval_reference_state(pace, args.request, args.confirmation_request)
    return checked, check_code


# ---------------------------------------------------------------- project commands

BAD_FOLDER = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
# Projects can sit inside projects to any depth; what runs out is room for file paths. Excel cannot open
# or save a file whose full path is longer than 218 characters (Microsoft KB 213983), and other Office and
# Windows tools stop at about 260.
EXCEL_PATH_LIMIT = 218
WINDOWS_PATH_LIMIT = 260  # MAX_PATH, which counts the null ending a path: 260 characters or more is too long
ROOM_FOR_FILES = 100   # two folders and a long dated file name, such as Final/2026-12-04 <name> v3.xlsx
TYPICAL_ROOT = 60      # a Pace folder in OneDrive, such as C:\Users\<name>\OneDrive - <Company>\PACE\


def path_room(pace: Path, folder: Path) -> int:
    """Characters left for folders and file names inside a project's folder (inside its Documents/, for a project not
    moved over yet) before Excel's limit.

    The Pace folder's own place counts at no less than a typical OneDrive place, since the computer
    the files are opened on may not be this one."""
    try:
        here = len(str(pace.resolve())) + 1
    except OSError:
        here = 0
    return EXCEL_PATH_LIMIT - max(here, TYPICAL_ROOT) - len(rel(pace, working_dir(folder))) - 1


def path_note(pace: Path, folder: Path) -> tuple:
    room = path_room(pace, folder)
    if room >= ROOM_FOR_FILES:
        return room, ""
    return room, (f" Long path: inside {working_dir(folder).name}/ there is room for about {max(room, 0)} more characters "
                  f"of folder and file names before Excel's {EXCEL_PATH_LIMIT}-character path limit, counting a Pace folder "
                  "kept in OneDrive. A shorter folder name here, or on a project above it, leaves more room; a project "
                  "can be renamed at any time with project-move, keeping its number, since its id does not change.")


def name_problem(name: str) -> str:
    """Why a name cannot be a project folder's, or ""."""
    if not name or BAD_FOLDER.search(name) or name.endswith((".", " ")) or name.startswith("."):
        return f"{name!r} cannot be used as a project folder's name."
    if documents_like(name) or is_archive_dir(name) or name_key(name) in (name_key(FINAL_DIR), name_key(SOURCES_DIR)):
        return (f"{name!r} cannot be a project's name: a folder named {ARCHIVE_DIR}, numbered or not, is the archive of "
                f"the folder it is in, and {FINAL_DIR}, {SOURCES_DIR} and Documents are a project's own folders.")
    if folder_number(name)[0] is not None:
        return (f"{name!r} starts as a numbered folder does, with two digits, a full stop and a space, so they would be "
                f"read as its number. Give the name without a number, such as {plain_name(name)!r}: the folder is "
                f"numbered for it. If the digits are part of the name, write it another way, such as "
                f"{name[:2] + ' ' + name[4:]!r}.")
    return ""


def folder_name_problem(name: str) -> str:
    """Why a name cannot be a folder made with a project, or ""."""
    if not name or BAD_FOLDER.search(name) or name.endswith((".", " ")) or name in (".", "..") or name.startswith("."):
        return f"{name!r} cannot be used as a folder name inside the project's folder"
    if is_archive_dir(name) or name_key(name) == name_key(FINAL_DIR):
        which = FINAL_DIR if name_key(name) == name_key(FINAL_DIR) else ARCHIVE_DIR
        return (f"{which}/ is not made with a project: {FINAL_DIR}/ appears when a version first goes out, and "
                f"{ARCHIVE_DIR}/ when one is replaced, as keep-version does")
    if documents_like(name):
        return (f"{name}/ is not made: from release 3.22.0 a project keeps its files in its own folder, so it has no "
                "Documents folder")
    if folder_number(name)[0] is not None:
        return (f"{name!r} starts as a numbered folder does, and a numbered folder inside a project is a project inside "
                "it: make that with project-new and --parent, or give the folder a name with no number")
    return ""


def add_moves(pace: Path, rows: list) -> str:
    """Add rows to Project info/Moves.csv, making it with its header when it is new, so a path a record wrote is followed
    to the new place. Returns "" or why it could not be written."""
    import csv
    path = pace / INFO_DIR / MOVES_FILE
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        new = not path.exists()
        with open(path, "a", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            if new:
                writer.writerow(MOVES_HEADER)
            for row in rows:
                writer.writerow([str(row.get(key, "")) for key in MOVES_HEADER])
    except OSError as error:
        return f"{rel(pace, path)} could not be written ({error})"
    return ""


def move_row(pace: Path, step: str, unit: str, action: str, old: Path, new: Path, flag: str = "", size="", digest="") -> dict:
    return {"step": step, "unit": unit, "action": action, "old_path": rel(pace, old), "new_path": rel(pace, new),
            "size": size, "sha256": digest, "done_at": local_text(now_utc()), "flag": flag}


def project_fields(pid: str, parent: str, by: str, created: str = "") -> dict:
    return {"format": [PROJECT_FORMAT], "id": [pid], "parent": [parent], "created": [created or local_text(now_utc())],
            "by": [tidy_value(by)]}


def cmd_project_new(args) -> tuple:
    pace = pace_folder(args.pace)
    pid, parent, name = args.id, args.parent or NO_PROJECT, (args.name or "").strip()
    if not valid_project_id(pid):
        return result("not-saved", f"Not saved: {pid!r} is not a usable project id (lowercase letters, digits and single hyphens, up to {MAX_ID} characters, not 'none').", False)
    problem = name_problem(name)
    if problem:
        return result("not-saved", f"Not saved: {problem} Nothing was created.", False)
    if not args.by:
        return result("not-saved", "Not saved: --by (who is creating the project) is needed.", False)
    folders, seen = [], set()
    for given in args.folder or []:
        folder_name = (given or "").strip()
        problem = folder_name_problem(folder_name)
        if problem:
            return result("not-saved", f"Not saved: {problem}. Nothing was created.", False)
        if name_key(folder_name) in seen:
            return result("not-saved", f"Not saved: the folder {folder_name!r} is named twice. Nothing was created.", False)
        seen.add(name_key(folder_name))
        folders.append(folder_name)
    base = pace / PROJECTS_DIR
    if not base.is_dir() or (pace / "Projects").is_dir() and has_content(pace / "Projects"):
        # A project kept in an old-named folder is not read, so a new one could take its id.
        where = f"{PROJECTS_DIR}/ was not found in {pace}." if not base.is_dir() else "projects may still be kept under an old name."
        return result("not-saved", f"Not saved: {where}{old_folder_names(pace)}", False)
    if (pace / INFO_DIR).exists() and not (pace / INFO_DIR).is_dir():
        return result("not-saved", f"Not saved: {INFO_DIR} in this Pace folder is a file, not a folder: ask the owner to move "
                      "it aside. Nothing was created.", False)
    projects, issues, _ = scan_projects(pace)
    by_id = {}
    for entry in projects:
        by_id.setdefault(entry["id"], []).append(entry)
    if parent == NO_PROJECT:
        level, info_here, whose = base, pace / INFO_DIR, "with no parent"
    else:
        parents = by_id.get(parent, [])
        if len(parents) != 1:
            return result("not-saved", f"Not saved: parent {parent} {'is not defined' if not parents else 'is defined more than once'} under {PROJECTS_DIR}/ or {INFO_DIR}/.", False)
        above = parents[0]
        if not above["folder_found"]:
            return result("not-saved", f"Not saved: the folder of parent {parent} was not found in {PROJECTS_DIR}/; its "
                          f"pages are in {above['info']}/. Find its folder first: relink preview shows the folders it "
                          "could be. Nothing was created.", False, parent=parent)
        level, info_here, whose = pace / above["folder"], info_level(pace, above), f"of {above['name']}"
    # The folder is numbered after the others beside it. A folder already there with this name, numbered or not, is
    # used instead: this project when the command is repeated, or a folder the owner is making a project of.
    key = name_key(name)
    known_here = projects_at(pace, projects, level)
    try:
        with os.scandir(level) as entries:
            same = [entry.name for entry in entries if (name_key(entry.name) == key or (
                folder_number(entry.name)[0] is not None and name_key(plain_name(entry.name)) == key)) and entry.is_dir()]
        number = next_number(level, parent != NO_PROJECT, projects_here=known_here, also_used=numbers_in(info_here))
    except OSError as error:
        return result("not-saved", f"Not saved: {rel(pace, level)}/ could not be read ({error}). Nothing was created.", False)
    if len(same) > 1:
        return result("not-saved", f"Not saved: {rel(pace, level)}/ already has {len(same)} folders named {name}: "
                      f"{', '.join(sorted(same))}. Ask the owner which is the project. Nothing was created.", False)
    # Another project of this name with the same parent, wherever its folder is now, such as moved into 99. Archive/,
    # would look the same on every page, and the new folder could get its old number, leading the paths recorded for it
    # into the new one. Only a folder beside that is already a project, this one or another, is left to the checks below:
    # a folder of the owner's own, or one left empty where the other was, is not.
    if not (same and (holds_project(level / same[0]) or same[0] in known_here)):
        twins = [entry for entry in projects if (entry["parent"] or NO_PROJECT) == parent and entry["id"] != pid
                 and name_key(entry["name"]) == key]
        if twins:
            named = ", ".join(f"{entry['folder']} (id {entry['id']})" for entry in twins)
            beside = (f" {rel(pace, level / same[0])}/ has that name too, and is not a project: ask the owner what it is."
                      if same else "")
            return result("not-saved", f"Not saved: another project {whose} is already named {twins[0]['name']}: {named}. "
                          "Pages would show the two alike, and the new folder could get the other's old number, so paths "
                          "recorded for the other would lead into it. Give this project a name of its own, such as one "
                          f"with its year, or ask the owner whether that project is the one meant.{beside} Nothing was "
                          "created.", False, same_name=[entry["folder"] for entry in twins])
    # A project in a folder the scan could not read was not checked for, by id or by name.
    unread = sorted({issue["folder"] for issue in issues if issue["type"] in PROJECTS_NOT_READ and issue.get("folder")})
    unread_note = (f" Not all of {PROJECTS_DIR}/ and {INFO_DIR}/ could be checked, such as {unread[0]}/, so a project "
                   "there with this id or name may have been missed." if unread else "")
    if not same and number is None:
        return result("not-saved", f"Not saved: every number from 01 to {HIGHEST_NUMBER} is taken in {rel(pace, level)}/. "
                      "Ask the owner which project this one belongs inside, and make it there with --parent; or free a "
                      "number there by hand, such as by taking the number off a folder of the owner's own that is not a "
                      "project. Nothing was created.", False)
    folder = level / (same[0] if same else numbered_name(number, name))
    where = rel(pace, folder)
    info = info_here / folder.name
    info_where = rel(pace, info)
    id_path = info / PROJECT_FILE
    for entry in [entry for entry in projects if entry["folder"] == where and entry["folder_found"]]:
        if entry["id"] == pid and (entry["parent"] or NO_PROJECT) == parent:
            room, note = path_note(pace, folder)
            pages = f" Its {PROJECT_FILE} is in {entry['info']}/." if entry["info"] != where else ""
            if not folders:
                return result("already-saved", f"Already saved: {where} is project {pid}.{pages} Nothing new was "
                              f"written.{note}", True, id=pid, folder=where, info=entry["info"], path_room=room)
            made, missed = make_project_folders(folder, folders)
            return result("already-saved", f"Already saved: {where} is project {pid}; its project file was not written "
                          "again. " + folders_message(where, made, missed, folder) + note, not missed, id=pid,
                          folder=where, info=entry["info"], folders=made, path_room=room,
                          **({"folders_not_made": missed} if missed else {}))
        return result("conflict", f"Conflict: {where} is already the folder of project {entry['id']}. Nothing was "
                      "overwritten.", False, folder=where)
    for path in (folder / PROJECT_FILE, id_path):
        if os.path.lexists(path):
            return result("conflict", f"Conflict: {rel(pace, path)} is already there, and is not this project. Nothing "
                          "was overwritten; run the health check, which says what it is.", False, folder=where)
    if pid in by_id:
        used = ", ".join(entry["folder"] for entry in by_id[pid])
        return result("not-saved", f"Not saved: project id {pid} is already used by {used}.", False, id=pid)
    fields = project_fields(pid, parent, args.by)
    purpose = tidy_body(args.purpose or "")
    data = render(fields, purpose, PROJECT_ORDER)
    unreadable = header_problems(fields) or read_back_problems(data, fields, purpose)
    if unreadable:
        return result("not-saved", f"Not saved: {info_where}/{PROJECT_FILE} would not read back as written ({'; '.join(unreadable)}). Nothing was created.",
                      False, problems=unreadable)
    try:
        folder.mkdir(parents=False, exist_ok=True)
        info.mkdir(parents=True, exist_ok=True)
        # Record/ shows whether this Pace folder keeps temporary files; the new folder cannot.
        outcome = place_new(id_path, data, direct=holds_temp_file(pace / RECORD_DIR))
    except PartialPlacement as error:
        return result("placed-not-confirmed", f"Not confirmed: {info_where}/{PROJECT_FILE} was created but writing it failed ({error}).", False)
    except OSError as error:
        return result("not-saved", f"Not saved: could not create {where} and {info_where} ({error}).", False)
    if outcome == "exists":
        return result("conflict", f"Conflict: {info_where}/{PROJECT_FILE} appeared while saving. Nothing was overwritten; check it before relying on it.", False, folder=where)
    try:
        back = read_back(id_path)
    except OSError as error:
        return result("placed-not-confirmed", f"Placed {info_where}/{PROJECT_FILE} but could not read it back ({error}).", False, id=pid, folder=where)
    if back != data or read_back_problems(back, fields, purpose):
        return result("placed-not-confirmed", f"Placed {info_where}/{PROJECT_FILE} but it did not read back the same.", False, id=pid, folder=where)
    after = [entry for entry in scan_projects(pace)[0] if entry["id"] == pid]
    clash = [entry["folder"] for entry in after if entry["info"] != info_where]
    if clash:
        return result("conflict", f"Created {where}, but project id {pid} is now also used by {', '.join(clash)}. Ask the owner which to keep.",
                      False, id=pid, folder=where, placed=True)
    if len(after) != 1 or after[0]["folder"] != where or not after[0]["folder_found"]:
        return result("placed-not-confirmed", f"Placed {info_where}/{PROJECT_FILE}, but the project does not read back with "
                      f"{where}/ as its folder. Run the health check before relying on it.", False, id=pid, folder=where,
                      info=info_where)
    room, note = path_note(pace, folder)
    not_read = {"not_read": unread} if unread else {}
    said = f"Saved and read back: project {pid} in {where}, with its {PROJECT_FILE} in {info_where}/."
    if not folders:
        return result("saved", f"{said} {CLOUD_NOTE}{note}{unread_note}", True, id=pid, folder=where, info=info_where,
                      parent=parent, path_room=room, **not_read)
    made, missed = make_project_folders(folder, folders)
    return result("saved", f"{said} " + folders_message(where, made, missed, folder) + f" {CLOUD_NOTE}{note}{unread_note}",
                  True, id=pid, folder=where, info=info_where, parent=parent, folders=made, path_room=room,
                  **({"folders_not_made": missed} if missed else {}), **not_read)


def make_project_folders(folder: Path, names: list) -> tuple:
    """Make each named folder in the project's folder (in its Documents/, for a project not moved over yet) and check it
    is there. Returns (made, missed)."""
    made, missed = [], []
    documents = working_dir(folder)
    for name in names:
        path = documents / name
        try:
            path.mkdir(exist_ok=True)
        except OSError as error:
            missed.append(f"{name} ({error})")
            continue
        (made if path.is_dir() else missed).append(name)
    return made, missed


def folders_message(where: str, made: list, missed: list, folder: Path) -> str:
    said, documents = [], working_dir(folder)
    inside = documents.name if documents != folder else "the project's folder"
    if made:
        said.append(f"Folders made in {inside}, each checked: {', '.join(name + '/' for name in made)}.")
    if missed:
        said.append(f"Not made in {rel(folder.parent, documents) if documents != folder else where}: "
                    f"{', '.join(missed)}. Make them by hand or try again.")
    return " ".join(said)


def cmd_projects(args) -> tuple:
    pace = pace_folder(args.pace)
    projects, issues, unlabelled = scan_projects(pace)
    places = f"{PROJECTS_DIR}/ and {INFO_DIR}/" if (pace / INFO_DIR).is_dir() else f"{PROJECTS_DIR}/"
    message = f"{len(projects)} project(s) found in {places}."
    if issues:
        message += f" {len(issues)} issue(s) need the owner's attention."
    return result("listed" if not issues else "issues", message, not issues,
                  projects=projects, issues=issues, folders_without_id=unlabelled)


# ---------------------------------------------------------------- moving, joining up and keeping versions

def one_project(projects: list, pid: str) -> tuple:
    """(the project, "") or (None, why not)."""
    mine = [entry for entry in projects if entry["id"] == pid]
    if not mine:
        return None, f"no project has the id {pid}"
    if len(mine) > 1:
        return None, f"project id {pid} is used by {len(mine)} folders; ask the owner which one it is first"
    return mine[0], ""


def save_change(pace: Path, pid: str, subject: str, origin: str, words: str, by: str, text: str, corrects: str = "") -> tuple:
    """Save a change record for a project and read it back: (its request id, its file, "") or ("", "", why not)."""
    request = make_request(pid)
    fields = {"format": [RECORD_FORMAT], "request": [request], "created": [local_text(request_time(request))],
              "project": [pid], "kind": ["change"], "subject": [subject], "from": [origin]}
    if words:
        fields["words"] = [tidy_value(words)]
    if corrects:
        fields["corrects"] = [corrects]
    fields["by"] = [tidy_value(by)]
    body = tidy_body(text)
    problems = record_problems(fields, body, request)
    if problems:
        return "", "", "; ".join(problems)
    saved, _ = save_record(pace, argparse.Namespace(not_a_duplicate=True, allow_unknown_project=True, pace_path=pace),
                           fields, body)
    if saved.get("status") != "saved":
        return "", "", saved.get("message", "not saved")
    return request, saved.get("file", ""), ""


def replace_project_file(pace: Path, folder: Path, entry: dict, parent: str, by: str) -> str:
    """Give a project that moved to another parent a Pace project.md naming that parent, keeping its id, its created time
    and its purpose, and keep the one it had beside it, renamed with the day it stopped standing. A Pace project.md is
    never edited: this one is replaced, as a new file, and the change record says why. Returns "" or what went wrong."""
    current = folder / PROJECT_FILE
    try:
        fields, body, problems = parse(read_back(current))
    except OSError as error:
        return f"{rel(pace, current)} could not be read ({error})"
    if fields is None:
        return f"{rel(pace, current)} could not be read ({'; '.join(problems)})"
    day = now_utc().astimezone().date().isoformat()
    kept = folder / f"Pace project until {day}.md"
    count = 2
    while os.path.lexists(kept):
        kept = folder / f"Pace project until {day} ({count}).md"
        count += 1
    new_fields = project_fields(one(fields, "id"), parent, by, one(fields, "created"))
    data = render(new_fields, body, PROJECT_ORDER)
    try:
        rename_no_replace(current, kept)
    except OSError as error:
        return f"{rel(pace, current)} could not be set aside ({error})"
    try:
        outcome = place_new(current, data, direct=holds_temp_file(pace / RECORD_DIR))
        if outcome == "exists" or read_back(current) != data:
            return f"{rel(pace, current)} did not read back as written"
    except OSError as error:
        try:
            rename_no_replace(kept, current)
        except OSError:
            pass
        return f"{rel(pace, current)} could not be written ({error})"
    return ""


def where_for_children(pace: Path, projects: list, level: Path):
    """(the project a folder of 1 Projects/ belongs to as a place for projects, its folder in Project info/ for them):
    1 Projects/ itself, a project's folder, or an archive in either. (None, None) for any other folder."""
    base = pace / PROJECTS_DIR
    owner, inside_archive = level, None
    if level != base and is_archive_dir(level.name):
        owner, inside_archive = level.parent, level.name
    if owner == base:
        info = pace / INFO_DIR
        found = {"id": NO_PROJECT}
    else:
        matches = [entry for entry in projects if entry["folder"] == rel(pace, owner) and entry["folder_found"]]
        if len(matches) != 1:
            return None, None
        found, info = matches[0], info_level(pace, matches[0])
    return found, (info / inside_archive if inside_archive else info)


def cmd_project_move(args) -> tuple:
    pace = pace_folder(args.pace)
    pid = args.id
    if sum(bool(way) for way in (args.name, args.parent, args.close)) != 1:
        return result("not-moved", "Give one of --name (a new name, keeping its number), --parent (the id of the project "
                      "it moves into) or --close (it moves into the archive of the project it is in). Nothing was moved.",
                      False)
    projects, issues, _ = scan_projects(pace)
    entry, why = one_project(projects, pid)
    if entry is None:
        return result("not-moved", f"Not moved: {why}. Nothing was moved.", False)
    if not entry["folder_found"]:
        return result("not-moved", f"Not moved: the folder of project {pid} was not found in {PROJECTS_DIR}/; its pages are "
                      f"in {entry['info']}/. relink preview shows the folders it could be. Nothing was moved.", False)
    folder, info = pace / entry["folder"], pace / entry["info"]
    inside = entry["layout"] == "inside"
    parent_now = entry["parent"] or NO_PROJECT
    new_parent = None
    if args.name:
        name = args.name.strip()
        problem = name_problem(name)
        if problem:
            return result("not-moved", f"Not moved: {problem} Nothing was moved.", False)
        number = folder_number(folder.name)[0]
        new_name = numbered_name(number, name) if number is not None else name
        twins = [other for other in projects if other["id"] != pid and (other["parent"] or NO_PROJECT) == parent_now
                 and name_key(other["name"]) == name_key(name)]
        if twins:
            return result("not-moved", f"Not moved: another project with the same parent is already named {name}: "
                          f"{twins[0]['folder']}. Give it a name of its own. Nothing was moved.", False)
        target = folder.parent / new_name
        target_info = target if inside else info.parent / new_name
        verb = "renamed"
    elif args.parent:
        above, why = one_project(projects, args.parent)
        if above is None or not above["folder_found"]:
            return result("not-moved", f"Not moved: {why or 'the folder of project ' + args.parent + ' was not found'}. "
                          "Nothing was moved.", False)
        if above["id"] == pid or Path(above["folder"]).as_posix().startswith(entry["folder"] + "/"):
            return result("not-moved", f"Not moved: {args.parent} is this project or inside it. Nothing was moved.", False)
        if (entry["parent"] or NO_PROJECT) == args.parent:
            return result("not-moved", f"Not moved: {pid} is already inside {args.parent}. Nothing was moved.", False)
        twins = [other for other in projects if other["id"] != pid and (other["parent"] or NO_PROJECT) == args.parent
                 and name_key(other["name"]) == name_key(entry["name"])]
        if twins:
            return result("not-moved", f"Not moved: {args.parent} already has a project named {entry['name']}: "
                          f"{twins[0]['folder']}. Rename one of them first. Nothing was moved.", False)
        level, info_here = pace / above["folder"], info_level(pace, above)
        try:
            number = next_number(level, True, projects_here=projects_at(pace, projects, level),
                                 also_used=numbers_in(info_here))
        except OSError as error:
            return result("not-moved", f"Not moved: {rel(pace, level)}/ could not be read ({error}). Nothing was moved.", False)
        if number is None:
            return result("not-moved", f"Not moved: every number is taken in {rel(pace, level)}/. Nothing was moved.", False)
        target = level / numbered_name(number, entry["name"])
        target_info = target if inside else info_here / target.name
        new_parent, verb = args.parent, "moved"
    else:
        around = folder.parent
        if is_archive_dir(around.name):
            return result("not-moved", f"Not moved: {entry['folder']}/ is already in an archive, so the project is closed. "
                          "Nothing was moved.", False)
        try:
            with os.scandir(around) as entries:
                archives = sorted(item.name for item in entries if item.is_dir() and is_archive_dir(item.name))
        except OSError as error:
            return result("not-moved", f"Not moved: {rel(pace, around)}/ could not be read ({error}). Nothing was moved.", False)
        if len(archives) > 1:
            return result("not-moved", f"Not moved: {rel(pace, around)}/ has {len(archives)} archives "
                          f"({', '.join(name + '/' for name in archives)}); one is kept in each folder, so ask the owner "
                          "which it is. Nothing was moved.", False)
        archive = archives[0] if archives else ARCHIVE_DIR
        target = around / archive / folder.name
        info_around = info.parent if not inside else None
        target_info = target if inside else info_around / archive / folder.name
        verb = "closed"
    where_now, where_new = rel(pace, folder), rel(pace, target)
    sides = [(folder, target)] + ([] if inside else [(info, target_info)])
    for _, new in sides:
        if os.path.lexists(new):
            return result("not-moved", f"Not moved: {rel(pace, new)} is already there, and nothing is moved over another "
                          "folder. Nothing was moved.", False)
    said = "; ".join(f"{rel(pace, old)}/ to {rel(pace, new)}/" for old, new in sides)
    plan = (f"Project {pid} is {verb}: {said}." + (f" Its parent becomes {new_parent}: its {PROJECT_FILE} is replaced by one "
            f"naming {new_parent}, and the one it had is kept beside it." if new_parent else ""))
    if not args.go_ahead:
        return result("preview", f"{plan} Nothing was moved. Anything that finds a file in the folder by its path stops "
                      "finding it, such as links between workbooks, Power Query sources and pinned folders; records and "
                      "Pace's tools still find their files. Close any file open from the folder and let OneDrive finish "
                      "syncing, then, on the owner's yes in their own words, run this again with --go-ahead.", True,
                      id=pid, moves=[{"from": rel(pace, old), "to": rel(pace, new)} for old, new in sides])
    if not args.by:
        return result("not-moved", "Not moved: --by (who is moving it) is needed. Nothing was moved.", False)
    request, file, problem = save_change(pace, pid, f"Project {verb}", "owner", args.go_ahead, args.by,
                                         f"On the owner's yes, {plan[0].lower() + plan[1:]} Paths recorded for files in the "
                                         f"folder are followed to the new place through {INFO_DIR}/{MOVES_FILE}.")
    if problem:
        return result("not-moved", f"Not moved: the change record could not be saved first ({problem}). Nothing was moved.", False)
    done = []
    failed = ""
    for old, new in sides:
        try:
            new.parent.mkdir(parents=True, exist_ok=True)
            rename_no_replace(old, new)
            done.append((old, new))
        except OSError as error:
            failed = f"{rel(pace, old)}/ could not be moved to {rel(pace, new)}/ ({error.strerror or error})"
            break
    if not failed and new_parent:
        failed = replace_project_file(pace, target_info, entry, new_parent, args.by)
    if failed:
        undone = []
        for old, new in reversed(done):
            try:
                rename_no_replace(new, old)
                undone.append(rel(pace, old))
            except OSError:
                pass
        left = [rel(pace, new) for old, new in done if rel(pace, old) not in undone]
        text = (f"The move did not finish: {failed}. " + (f"Put back where it was: {', '.join(undone)}. " if undone else "")
                + (f"Left at its new place, to look at by hand: {', '.join(left)}." if left else "Nothing is left moved."))
        correction, _, problem = save_change(pace, pid, f"Project {verb}", "agent", "", args.by, text, corrects=request)
        return result("not-moved" if not left else "partly-moved", f"{text} The change record was saved first: {file}." +
                      (f" A correction saying what happened was saved: {correction}." if correction else
                       f" A correction could not be saved ({problem}): tell the owner what happened."), False, record=request)
    rows = [move_row(pace, request, where_now, "move-folder", old, new) for old, new in done]
    problem = add_moves(pace, rows)
    after, _ = one_project(scan_projects(pace)[0], pid)
    checked = after is not None and after["folder"] == where_new and after["folder_found"]
    message = (f"Project {pid} was {verb}: {said}. The change record was saved and read back first: {file}." +
               ("" if checked else " The project does not read back at its new place: run the health check.") +
               (f" The move list could not be added to ({problem}), so paths recorded for its files may not be followed."
                if problem else f" {INFO_DIR}/{MOVES_FILE} lists the move, so paths recorded for its files are followed."))
    return result("moved" if checked and not problem else "moved-not-checked", f"{message} {CLOUD_NOTE}", checked and not problem,
                  id=pid, folder=where_new, info=rel(pace, target_info), record=request)


def relink_plan(pace: Path) -> dict:
    projects, issues, unlabelled = scan_projects(pace)
    renames = []
    for entry in projects:
        if entry["layout"] == "info" and entry["found"] in ("number", "name"):
            info = pace / entry["info"]
            renames.append({"id": entry["id"], "folder": entry["folder"], "info": entry["info"],
                            "to": rel(pace, info.parent / Path(entry["folder"]).name), "found_by": entry["found"]})
    spare = [where for where in unlabelled if folder_number(Path(where).name)[0] is not None]
    lost, pairs = [], []
    for entry in projects:
        if entry["folder_found"]:
            continue
        lost.append({"id": entry["id"], "name": entry["name"], "expected": entry["folder"], "info": entry["info"]})
        same = [where for where in spare if name_key(plain_name(Path(where).name)) == name_key(entry["name"])]
        if len(same) == 1:
            pairs.append({"id": entry["id"], "folder": same[0], "why": "it has the project's name"})
    return {"renames": renames, "pairs": pairs, "lost": lost, "spare": spare, "projects": projects}


def cmd_relink_preview(args) -> tuple:
    pace = pace_folder(args.pace)
    plan = relink_plan(pace)
    said = []
    if plan["renames"]:
        said.append(f"{len(plan['renames'])} project folder(s) were renamed by hand and are found by their number or "
                    f"name; their folders in {INFO_DIR}/ can take the same names: " +
                    "; ".join(f"{item['info']}/ to {Path(item['to']).name}/ (project {item['id']})"
                              for item in plan["renames"][:10]) + ".")
    if plan["pairs"]:
        said.append(f"{len(plan['pairs'])} project(s) with no folder found could be joined to a numbered folder with "
                    "nothing matching it: " + "; ".join(f"{item['id']} to {item['folder']}/, as {item['why']}"
                                                         for item in plan["pairs"][:10]) + ".")
    others = [item for item in plan["lost"] if item["id"] not in {pair["id"] for pair in plan["pairs"]}]
    if others:
        said.append(f"{len(others)} project(s) have no folder found and no single folder that could be theirs: " +
                    ", ".join(f"{item['id']} (expected at {item['expected']}/)" for item in others[:10]) +
                    ". Ask the owner where each one's folder is now.")
    if not said:
        return result("nothing-to-relink", "Nothing to join up: every project's folder was found under its own name. "
                      "Nothing was changed.", True, renames=[], pairs=[], lost=[], spare=plan["spare"])
    said.append("Nothing was changed. On the owner's yes in their own words, run relink apply with --id, the folder with "
                "--folder where it is not the one shown, and their words.")
    return result("ready", " ".join(said), True, renames=plan["renames"], pairs=plan["pairs"], lost=plan["lost"],
                  spare=plan["spare"])


def cmd_relink_apply(args) -> tuple:
    pace = pace_folder(args.pace)
    projects, issues, _ = scan_projects(pace)
    entry, why = one_project(projects, args.id)
    if entry is None:
        return result("not-relinked", f"Not joined up: {why}. Nothing was changed.", False)
    if entry["layout"] != "info":
        return result("not-relinked", f"Not joined up: project {args.id} keeps its {PROJECT_FILE} in its own folder, so it "
                      "goes wherever the folder goes. Nothing was changed.", False)
    base = pace / PROJECTS_DIR
    if args.folder:
        given = Path(args.folder)
        target = (given if given.is_absolute() else pace / given)
        try:
            target.relative_to(base)
        except ValueError:
            return result("not-relinked", f"Not joined up: {args.folder} is not in {PROJECTS_DIR}/. Nothing was changed.", False)
        if not target.is_dir():
            return result("not-relinked", f"Not joined up: {args.folder} is not a folder. Nothing was changed.", False)
        target = Path(os.path.normpath(target))
        others = [other for other in projects if other["folder"] == rel(pace, target) and other["id"] != args.id
                  and other["folder_found"]]
        if others or holds_project(target):
            return result("not-relinked", f"Not joined up: {rel(pace, target)}/ is already the folder of another project. "
                          "Nothing was changed.", False)
    elif entry["found"] in ("number", "name"):
        target = pace / entry["folder"]
    else:
        return result("not-relinked", f"Not joined up: no folder was found for project {args.id}, so give the one the owner "
                      "names with --folder. relink preview lists the folders it could be. Nothing was changed.", False)
    owner, info_parent = where_for_children(pace, projects, target.parent)
    if owner is None:
        return result("not-relinked", f"Not joined up: {rel(pace, target.parent)}/ is not {PROJECTS_DIR}/, a project's "
                      "folder or an archive in one, so a project's folder cannot be there. Nothing was changed.", False)
    if owner["id"] == args.id or Path(rel(pace, target)).as_posix().startswith(entry["folder"] + "/") and entry["folder_found"]:
        return result("not-relinked", "Not joined up: that folder is inside the project itself. Nothing was changed.", False)
    info = pace / entry["info"]
    target_info = info_parent / target.name
    new_parent = owner["id"] if owner["id"] != (entry["parent"] or NO_PROJECT) else None
    if os.path.normcase(str(target_info)) == os.path.normcase(str(info)) and not new_parent:
        return result("nothing-to-relink", f"Nothing to join up: project {args.id}'s pages are already in "
                      f"{entry['info']}/, beside its folder's name. Nothing was changed.", True)
    if os.path.lexists(target_info) and os.path.normcase(str(target_info)) != os.path.normcase(str(info)):
        return result("not-relinked", f"Not joined up: {rel(pace, target_info)} is already there. Nothing was changed.", False)
    old_owner = pace / entry["folder"] if not entry["folder_found"] else target.parent / info.name
    plan = (f"Project {args.id}'s folder is {rel(pace, target)}/: its pages move from {entry['info']}/ to "
            f"{rel(pace, target_info)}/." + (f" Its parent becomes {new_parent}: its {PROJECT_FILE} is replaced by one "
                                              f"naming {new_parent}, and the one it had is kept beside it." if new_parent else ""))
    if not args.go_ahead:
        return result("preview", f"{plan} Nothing was changed. On the owner's yes in their own words, run this again with "
                      "--go-ahead.", True, id=args.id, folder=rel(pace, target), info=rel(pace, target_info))
    if not args.by:
        return result("not-relinked", "Not joined up: --by (who is doing it) is needed. Nothing was changed.", False)
    request, file, problem = save_change(pace, args.id, "Project joined up with its folder", "owner", args.go_ahead,
                                         args.by, f"On the owner's yes, {plan[0].lower() + plan[1:]}")
    if problem:
        return result("not-relinked", f"Not joined up: the change record could not be saved first ({problem}). Nothing was "
                      "changed.", False)
    failed = ""
    moved = os.path.normcase(str(target_info)) != os.path.normcase(str(info))
    try:
        if moved:
            target_info.parent.mkdir(parents=True, exist_ok=True)
            rename_no_replace(info, target_info)
    except OSError as error:
        failed = f"{entry['info']}/ could not be moved to {rel(pace, target_info)}/ ({error.strerror or error})"
    if not failed and new_parent:
        failed = replace_project_file(pace, target_info, entry, new_parent, args.by)
    if failed:
        correction, _, problem = save_change(pace, args.id, "Project joined up with its folder", "agent", "", args.by,
                                             f"It did not finish: {failed}.", corrects=request)
        return result("not-relinked", f"Not joined up: {failed}. The change record was saved first: {file}." +
                      (f" A correction saying so was saved: {correction}." if correction else
                       f" A correction could not be saved ({problem}): tell the owner."), False, record=request)
    rows = []
    if moved:
        rows.append(move_row(pace, request, rel(pace, target), "move-folder", info, target_info, flag="joined up by relink"))
    if rel(pace, old_owner) != rel(pace, target):
        rows.append(move_row(pace, request, rel(pace, target), "move-folder", old_owner, target,
                             flag="moved by hand; joined up by relink"))
    problem = add_moves(pace, rows) if rows else ""
    after, _ = one_project(scan_projects(pace)[0], args.id)
    checked = after is not None and after["folder"] == rel(pace, target) and after["found"] == "same"
    return result("relinked" if checked else "relinked-not-checked",
                  f"Joined up: {plan} The change record was saved and read back first: {file}." +
                  ("" if checked else " It does not read back as joined up: run the health check.") +
                  (f" The move list could not be added to ({problem})." if problem else ""), checked, id=args.id,
                  folder=rel(pace, target), info=rel(pace, target_info), record=request)


VERSION_STEM = re.compile(r"^(\d{4}-\d{2}-\d{2}) (.+?)(?: v([0-9]+))?$")


def version_of(path: Path) -> tuple:
    """(date, name, version, extension) for a dated copy such as 2026-12-04 Budget v3.xlsx; None for another file."""
    match = VERSION_STEM.match(path.stem)
    if not match or parse_date(match.group(1)) is None:
        return None
    return match.group(1), match.group(2), int(match.group(3) or 0), path.suffix


def project_of(pace: Path, projects: list, path: Path):
    """The project whose folder holds a file, the one furthest in; None when no project's does."""
    try:
        inside = path.relative_to(pace).as_posix()
    except ValueError:
        return None
    holding = [entry for entry in projects if entry["folder_found"] and inside.startswith(entry["folder"] + "/")]
    return max(holding, key=lambda entry: len(entry["folder"]), default=None)


def archive_in(folder: Path) -> tuple:
    """(the archive kept in a folder, or the Archive/ it gets, "" or why there is no one archive)."""
    try:
        with os.scandir(folder) as entries:
            archives = sorted(entry.name for entry in entries if entry.is_dir() and is_archive_dir(entry.name))
    except OSError as error:
        return None, f"{folder.name}/ could not be read ({error})"
    if len(archives) > 1:
        return None, f"{folder.name}/ has {len(archives)} archives ({', '.join(name + '/' for name in archives)})"
    return folder / (archives[0] if archives else ARCHIVE_DIR), ""


def superseded(final: Path) -> list:
    """(older copy, the copy that replaced it) for each copy in Final/ with a later one of the same thing beside it: the
    same name and extension, a later date or, on the same date, a higher version."""
    try:
        with os.scandir(final) as entries:
            files = [final / entry.name for entry in entries if entry.is_file()]
    except OSError:
        return []
    groups: dict = {}
    for path in files:
        found = version_of(path)
        if found:
            groups.setdefault((name_key(found[1]), found[3].lower()), []).append((found[0], found[2], path))
    pairs = []
    for copies in groups.values():
        copies.sort()
        newest = copies[-1][2]
        pairs += [(path, newest) for _, _, path in copies[:-1]]
    return sorted(pairs)


def move_to_archive(pace: Path, paths: list, archive: Path, step: str, unit: str) -> tuple:
    """Move each file into the archive, never over a file already there. Returns (rows, moved, left)."""
    rows, moved, left = [], [], []
    for path in paths:
        target = archive / path.name
        try:
            archive.mkdir(exist_ok=True)
            size = path.stat().st_size
            digest = sha256(path.read_bytes())
            rename_no_replace(path, target)
        except OSError as error:
            left.append(f"{rel(pace, path)} ({error.strerror or error})")
            continue
        moved.append(rel(pace, target))
        rows.append(move_row(pace, step, unit, "move", path, target, size=size, digest=digest))
    return rows, moved, left


def cmd_keep_version(args) -> tuple:
    pace = pace_folder(args.pace)
    projects = scan_projects(pace)[0]
    if args.tidy:
        entry, why = one_project(projects, args.project or "")
        if entry is None or not entry["folder_found"]:
            return result("not-kept", f"Not tidied: {why or 'its folder was not found'}. Nothing was moved.", False)
        base = working_dir(pace / entry["folder"])
        final = base / FINAL_DIR
        pairs = superseded(final)
        if not pairs:
            return result("nothing-to-tidy", f"Nothing to tidy: {rel(pace, final)}/ holds one copy of each thing. Nothing "
                          "was moved.", True)
        archive, why = archive_in(base)
        if archive is None:
            return result("not-kept", f"Not tidied: {why}; one archive is kept in each folder, so ask the owner which it "
                          "is. Nothing was moved.", False)
        if not args.by:
            return result("not-kept", "Not tidied: --by (who is doing it) is needed. Nothing was moved.", False)
        request = make_request(entry["id"])
        rows, moved, left = move_to_archive(pace, [old for old, _ in pairs], archive, request, entry["folder"])
        problem = add_moves(pace, rows) if rows else ""
        return result("tidied" if not left else "partly-tidied",
                      f"{len(moved)} copy or copies replaced by a later version moved from {rel(pace, final)}/ to "
                      f"{rel(pace, archive)}/." + (f" Left where they were: {'; '.join(left)}." if left else "") +
                      (f" The move list could not be added to ({problem})." if problem else ""), not left and not problem,
                      moved=moved, left=left)
    if not args.file:
        return result("not-kept", "Give the working file with --file, or --tidy with --project. Nothing was kept.", False)
    source = given_file(pace, args.file)
    if not source.is_file():
        return result("not-kept", f"Not kept: {rel(pace, source)} is not a file. Nothing was kept.", False)
    entry = project_of(pace, projects, source)
    if entry is None:
        return result("not-kept", f"Not kept: {rel(pace, source)} is not in a project's folder. Nothing was kept.", False)
    if not args.by:
        return result("not-kept", "Not kept: --by (who is keeping it) is needed. Nothing was kept.", False)
    base = working_dir(pace / entry["folder"])
    inside = source.relative_to(base).parts if source.is_relative_to(base) else source.parts
    if any(name_key(part) in (name_key(FINAL_DIR), name_key(SOURCES_DIR)) or is_archive_dir(part) for part in inside[:-1]):
        return result("not-kept", f"Not kept: {rel(pace, source)} is already a copy that is kept, in {FINAL_DIR}/, "
                      f"{ARCHIVE_DIR}/ or {SOURCES_DIR}/: keep a version of the working file. Nothing was kept.", False)
    name = (args.name or source.stem).strip()
    if not name or BAD_FOLDER.search(name):
        return result("not-kept", f"Not kept: {name!r} cannot be used in a file name. Nothing was kept.", False)
    if args.date:
        if parse_date(args.date) is None:
            return result("not-kept", f"Not kept: --date must be a real date like 2026-12-04. Nothing was kept.", False)
        day = args.date
    else:
        try:
            _, zone = owner_time_zone(pace)
        except ValueError:
            zone = None
        day = (now_utc().astimezone(zone) if zone else now_utc().astimezone()).date().isoformat()
    final = base / FINAL_DIR
    archive, why = archive_in(base)
    if archive is None:
        return result("not-kept", f"Not kept: {why}; one archive is kept in each folder, so ask the owner which it is. "
                      "Nothing was kept.", False)
    versions = []
    for folder in (final, archive):
        try:
            with os.scandir(folder) as entries:
                for item in entries:
                    found = version_of(Path(item.name))
                    if found and name_key(found[1]) == name_key(name) and found[3].lower() == source.suffix.lower():
                        versions.append((found, folder / item.name))
        except OSError:
            continue
    version = args.version or max((found[2] for found, _ in versions), default=0) + 1
    target = final / f"{day} {name} v{version}{source.suffix}"
    if os.path.lexists(target):
        return result("not-kept", f"Not kept: {rel(pace, target)} is already there. Nothing was kept.", False)
    replaced = [path for found, path in versions if path.parent == final]
    try:
        data = source.read_bytes()
        final.mkdir(exist_ok=True)
        outcome = place_new(target, data)
        if outcome == "exists":
            return result("not-kept", f"Not kept: {rel(pace, target)} appeared while copying. Nothing was replaced.", False)
        back = read_back(target)
    except OSError as error:
        return result("not-kept", f"Not kept: the copy could not be made ({error}).", False)
    digest = sha256(data)
    if back != data:
        return result("placed-not-confirmed", f"Copied to {rel(pace, target)}, but it did not read back the same as "
                      f"{rel(pace, source)}. Nothing was replaced.", False, file=rel(pace, target))
    request = make_request(entry["id"])
    rows, moved, left = move_to_archive(pace, replaced, archive, request, entry["folder"])
    problem = add_moves(pace, rows) if rows else ""
    fields = {"format": [RECORD_FORMAT], "request": [request], "created": [local_text(request_time(request))],
              "project": [entry["id"]], "kind": ["result"], "subject": [name], "from": [args.origin or "agent"]}
    if args.words:
        fields["words"] = [tidy_value(args.words)]
    if args.who:
        fields["who"] = [tidy_value(args.who)]
    fields["source"] = [f"{rel(pace, target)} sha256:{digest}"]
    fields["by"] = [tidy_value(args.by)]
    text = (f"Version {version} of {name} went out{': ' + tidy_value(args.note) if args.note else ''}. A copy of "
            f"{rel(pace, source)} is kept as {rel(pace, target)}." +
            (f" It replaces {', '.join(Path(path).name for path in moved)}, moved to {rel(pace, archive)}/."
             if moved else "") + (f" Not moved from {FINAL_DIR}/: {'; '.join(left)}." if left else ""))
    saved, _ = save_record(pace, argparse.Namespace(not_a_duplicate=True, allow_unknown_project=True, pace_path=pace),
                           fields, tidy_body(text))
    ok = saved.get("status") == "saved" and not left and not problem
    message = (f"Kept version {version}: {rel(pace, target)}, read back the same as {rel(pace, source)}." +
               (f" Moved to {rel(pace, archive)}/, as it replaces them: {', '.join(Path(path).name for path in moved)}."
                if moved else "") +
               (f" Left in {FINAL_DIR}/: {'; '.join(left)}; run keep-version --tidy later." if left else "") +
               (f" The move list could not be added to ({problem})." if problem else "") +
               (f" The result record was saved and read back: {saved.get('file')}." if saved.get("status") == "saved" else
                f" The result record was not saved ({saved.get('message')}): save one by hand naming the copy and its "
                f"fingerprint, sha256:{digest}."))
    return result("kept" if ok else "kept-with-problems", f"{message} {CLOUD_NOTE}", ok, file=rel(pace, target),
                  sha256=digest, version=version, moved=moved, left=left, record=request)


def cmd_where(args) -> tuple:
    pace = pace_folder(args.pace)
    path, how = followed_path(pace, args.path, args.sha256 or "")
    if how == "nowhere":
        return result("not-found", f"{args.path} leads nowhere: no file is there, and no move list, Documents folder, "
                      f"{FINAL_DIR}/ copy or fingerprint led to one.", False, path=args.path)
    said = {"as written": "is where it was written", "renamed": "is in a folder renamed or numbered since",
            "move list": "was moved, as a move list says", "documents": "is in its project's own folder, as its "
            "Documents folder is no more", "final to archive": "was replaced by a later version and is in the archive",
            "fingerprint": "was found by its fingerprint"}[how]
    return result("found", f"{args.path} {said}: {rel(pace, path)}.", True, path=rel(pace, path), how=how)


# ---------------------------------------------------------------- command line

def build_parser() -> argparse.ArgumentParser:
    parser = Parser(prog="pace_record.py", description=__doc__.split("\n\n")[0])
    parser.add_argument("--pace", help="the Pace folder (default: PACE_FOLDER, or the folder this Product sits in)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("new-request", help="make a fresh request id; nothing is written")
    p.add_argument("--project", required=True, help="project id, or none")
    p.add_argument("--at", help=argparse.SUPPRESS)
    p.set_defaults(run=cmd_new_request)

    p = sub.add_parser("create", help="save one new record and read it back")
    p.add_argument("--spec", help="JSON file (or - for input) with the record's fields and body")
    p.add_argument("--request")
    p.add_argument("--created", help="when the record was made (default: the request's time)")
    p.add_argument("--project")
    p.add_argument("--kind", choices=KINDS + LATER_KINDS + SPECIAL_KINDS, metavar="KIND")
    p.add_argument("--subject", action="append", default=[])
    p.add_argument("--from", dest="origin", choices=ORIGINS)
    p.add_argument("--who")
    p.add_argument("--words")
    p.add_argument("--source", action="append", default=[])
    p.add_argument("--by")
    p.add_argument("--captured", choices=CAPTURED)
    p.add_argument("--corrects")
    p.add_argument("--source-file", action="append", default=[], help="a source file; its place and fingerprint are recorded")
    p.add_argument("--start", help="on an action: the day work needs to begin, like 2026-11-23")
    p.add_argument("--due")
    p.add_argument("--owed-by")
    p.add_argument("--for", dest="owed_to")
    p.add_argument("--state", choices=ACTION_STATES)
    p.add_argument("--important", help="on an action: yes or no")
    p.add_argument("--objective", help="on an action: a short name for the objective it sits under")
    p.add_argument("--urgent", help="on an action: yes when the owner flagged it or something live is wrong")
    p.add_argument("--rank", help="on an action: its place in its project's ranked list, a whole number from 1")
    p.add_argument("--owner", help="on a change: who leads the project now (none clears it)")
    p.add_argument("--target", help="on a change: the project's target date, like 2026-11-05 (none clears it)")
    p.add_argument("--status", help="on a change: a short status in words (none clears it)")
    p.add_argument("--value")
    p.add_argument("--unit")
    p.add_argument("--period")
    p.add_argument("--definition")
    p.add_argument("--field", action="append", help="an extra field as key=value")
    p.add_argument("--body")
    p.add_argument("--body-file")
    p.add_argument("--not-a-duplicate", action="store_true", help="the owner says this is a separate record")
    p.add_argument("--allow-unknown-project", action="store_true")
    p.set_defaults(run=cmd_create)

    p = sub.add_parser("update-action", help="save a correction that marks an action done or cancelled, or changes its start "
                       "or due day, who owes it, how it is ranked or its text, carrying over the rest of its current account")
    p.add_argument("--request", required=True, help="a new request id in the action's project (reuse it for a retry)")
    p.add_argument("--corrects", required=True, help="the request id of the action's current account")
    p.add_argument("--state", choices=ACTION_STATES)
    p.add_argument("--start", help="the new start day, when work needs to begin, like 2026-11-23, or none to clear it")
    p.add_argument("--due", help="the new due day, like 2026-11-05, or none to clear it")
    p.add_argument("--owed-by", help="who owes it now, or none")
    p.add_argument("--for", dest="owed_to", help="who it is for now, or none")
    p.add_argument("--important", help="yes or no, or none to clear it")
    p.add_argument("--objective", help="a short name for the objective it sits under, or none to clear it")
    p.add_argument("--urgent", help="yes when the owner flagged it or something live is wrong, or none to clear it")
    p.add_argument("--rank", help="its place in its project's ranked list, a whole number from 1, or none to clear it")
    p.add_argument("--from", dest="origin", choices=ORIGINS, required=True)
    p.add_argument("--who")
    p.add_argument("--words")
    p.add_argument("--source", action="append", default=[])
    p.add_argument("--source-file", action="append", default=[], help="a source file; its place and fingerprint are recorded")
    p.add_argument("--by", required=True)
    p.add_argument("--captured", choices=CAPTURED)
    p.add_argument("--note", help="a line to add below the change, in plain words, such as the next step; on its own, "
                   "it is the change")
    p.add_argument("--body", help="the whole text instead of the carried-over text and the change")
    p.add_argument("--not-a-duplicate", action="store_true", help="the owner says this is a separate record")
    p.set_defaults(run=cmd_update_action, allow_unknown_project=True)

    p = sub.add_parser("propose", help="fingerprint an exact act file to show the owner; does not save")
    p.add_argument("--act", required=True, help="plain description of the exact act")
    p.add_argument("--act-file", required=True, help="file with the exact proposed content")
    p.set_defaults(run=cmd_propose)

    p = sub.add_parser("confirm", help="record the owner's current words for the exact act shown")
    p.add_argument("--request", required=True, help="a new request id (reuse it for a retry)")
    p.add_argument("--project", required=True)
    p.add_argument("--subject", required=True)
    p.add_argument("--act", required=True)
    p.add_argument("--act-file", required=True)
    p.add_argument("--shown-sha256", required=True, help="fingerprint from the exact act shown to the owner")
    p.add_argument("--source", action="append", default=[], help="source or before-and-after reference")
    p.add_argument("--owner-words", help="current owner words in the conversation, not from a document")
    p.add_argument("--owner-current", action="store_true", help="assert these were the owner's own current words about this shown act")
    p.add_argument("--by", required=True)
    p.add_argument("--corrects", help="earlier confirmation request id, for a fresh exact-act correction")
    p.add_argument("--not-a-duplicate", action="store_true", help="the owner says this is a separate confirmation")
    p.set_defaults(run=cmd_confirm, allow_unknown_project=False)

    p = sub.add_parser("confirmation-status", help="read back the confirmation, corrections and current exact content")
    p.add_argument("--request", required=True)
    p.add_argument("--act-file", help="optional file to compare; must be the file named by the record")
    p.add_argument("--reference-request", help="also check one client approval reference record")
    p.set_defaults(run=cmd_confirmation_status)

    p = sub.add_parser("approval-reference", help="record client-supplied Teams or Power Automate decision details; no live integration")
    p.add_argument("--request", required=True)
    p.add_argument("--project", required=True)
    p.add_argument("--subject", required=True)
    p.add_argument("--confirmation-request", required=True)
    p.add_argument("--available", action="store_true", help="client supplied an actual decision result, not just an expected one")
    p.add_argument("--system", choices=("teams", "power-automate"), required=True)
    p.add_argument("--approver", required=True)
    p.add_argument("--decision", choices=("accepted", "declined"), required=True)
    p.add_argument("--decision-time", required=True)
    p.add_argument("--reference", required=True)
    p.add_argument("--source", required=True, help="client-supplied decision evidence")
    p.add_argument("--by", required=True)
    p.add_argument("--not-a-duplicate", action="store_true", help="the owner says this is a separate client reference")
    p.set_defaults(run=cmd_approval_reference, allow_unknown_project=False)

    p = sub.add_parser("read", help="read one record back by its request id")
    p.add_argument("--request", required=True)
    p.set_defaults(run=cmd_read)

    p = sub.add_parser("find", help="search records, newest first, one page at a time")
    p.add_argument("--project")
    p.add_argument("--kind", action="append")
    p.add_argument("--subject")
    p.add_argument("--from", dest="origin", choices=ORIGINS)
    p.add_argument("--text")
    p.add_argument("--since")
    p.add_argument("--until")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--max-open", type=int, default=200)
    p.add_argument("--cursor")
    p.add_argument("--current", action="store_true",
                   help="only records that are their item's current account, so each item is listed once, as it stands")
    p.add_argument("--full", action="store_true", help="include every field and the full text")
    p.set_defaults(run=cmd_find)

    p = sub.add_parser("history", help="one record's earlier and later versions")
    p.add_argument("--request", required=True)
    p.add_argument("--all-projects", action="store_true")
    p.add_argument("--full", action="store_true")
    p.set_defaults(run=cmd_history)

    p = sub.add_parser("listing", help="list Record/ file names, save that list, or compare with an earlier one")
    p.add_argument("--digests", action="store_true", help="also fingerprint each file (opens every file)")
    p.add_argument("--save", help="save the listing to this new file, outside Record/")
    p.add_argument("--compare", help="compare with an earlier saved listing")
    p.set_defaults(run=cmd_listing)

    p = sub.add_parser("project-new", help="create a project: its folder in 1 Projects/ and its Pace project.md, with its "
                       "stable id, in the folder of the same name and place in Project info/")
    p.add_argument("--id", required=True)
    p.add_argument("--name", required=True, help="the folder name")
    p.add_argument("--parent", help="the parent project's id (for example the client)")
    p.add_argument("--purpose")
    p.add_argument("--folder", action="append", default=[],
                   help="a folder to make in the project's folder; give it once for each folder")
    p.add_argument("--by", required=True)
    p.set_defaults(run=cmd_project_new)

    p = sub.add_parser("projects", help="list projects and their ids")
    p.set_defaults(run=cmd_projects)

    p = sub.add_parser("project-move", help="rename, move or close a project, changing its folder and its folder in "
                       "Project info/ together; without --go-ahead it only shows what would move")
    p.add_argument("--id", required=True)
    p.add_argument("--name", help="its new name, without a number: it keeps its number")
    p.add_argument("--parent", help="the id of the project it moves into")
    p.add_argument("--close", action="store_true", help="move it into the archive of the project it is in")
    p.add_argument("--go-ahead", help="the owner's yes, in their own words, after seeing what would move")
    p.add_argument("--by", help="who is moving it")
    p.set_defaults(run=cmd_project_move)

    p = sub.add_parser("relink", help="join a project up with its folder after one was renamed or moved by hand")
    relink = p.add_subparsers(dest="relink", required=True)
    q = relink.add_parser("preview", help="show what could be joined up; changes nothing")
    q.set_defaults(run=cmd_relink_preview)
    q = relink.add_parser("apply", help="join one project up with its folder, on the owner's yes")
    q.add_argument("--id", required=True)
    q.add_argument("--folder", help="its folder in 1 Projects/, where it is not the one found by number or name")
    q.add_argument("--go-ahead", help="the owner's yes, in their own words; without it, only shows what would change")
    q.add_argument("--by")
    q.set_defaults(run=cmd_relink_apply)

    p = sub.add_parser("keep-version", help="keep a dated copy of a working file in its project's Final/, move the copy it "
                       "replaces to Archive/, and save a result record with its fingerprint")
    p.add_argument("--file", help="the working file")
    p.add_argument("--name", help="what it is, for the copy's name (default: the file's name)")
    p.add_argument("--date", help="the day it went out, like 2026-12-04 (default: today)")
    p.add_argument("--version", type=int, help="its version number (default: one more than the last kept)")
    p.add_argument("--note", help="how it went out, such as sent to the board")
    p.add_argument("--from", dest="origin", choices=ORIGINS, help="who said it went out (default: agent)")
    p.add_argument("--who")
    p.add_argument("--words")
    p.add_argument("--by")
    p.add_argument("--tidy", action="store_true", help="move each copy in Final/ that a later one replaced to Archive/")
    p.add_argument("--project", help="with --tidy: the project's id")
    p.set_defaults(run=cmd_keep_version)

    p = sub.add_parser("where", help="where a file a record names is now")
    p.add_argument("path", help="the path as the record wrote it")
    p.add_argument("--sha256", help="the fingerprint the record holds, to look for the file by it")
    p.set_defaults(run=cmd_where)
    # --pace also works after the command; left out there, the one before it (or the default) stands.
    for p in sub.choices.values():
        p.add_argument("--pace", default=argparse.SUPPRESS, help="the Pace folder, as before the command")
    for q in relink.choices.values():
        q.add_argument("--pace", default=argparse.SUPPRESS, help="the Pace folder, as before the command")
    return parser


def print_result(out: dict) -> None:
    """Print one JSON object. A file name that is not valid text, as a folder can hold, is escaped rather than lost."""
    try:
        print(json.dumps(out, indent=1, ensure_ascii=False))
    except UnicodeEncodeError:
        print(json.dumps(out, indent=1, ensure_ascii=True))


def report_kept_temp_files(out: dict, args) -> None:
    """Name each temporary file this command could not delete, in its result."""
    try:
        names = [rel(pace_folder(args.pace), path) for path in KEPT_TEMP_FILES]
    except NoPaceFolder:
        names = [str(path) for path in KEPT_TEMP_FILES]
    out["kept_temp_files"] = names
    out["message"] += f" This folder did not let Pace delete the save's temporary file {', '.join(names)}. {TEMP_NOTE}"


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    args, refused = read_command_line(build_parser(), argv)
    if refused:
        print_result(refused)
        return 2
    if getattr(args, "limit", 1) < 1 or getattr(args, "max_open", 1) < 1:
        print(json.dumps({"status": "not-read", "message": "--limit and --max-open must be at least 1."}))
        return 1
    KEPT_TEMP_FILES.clear()
    _MOVE_CACHE.clear()
    try:
        out, code = args.run(args)
    except NoPaceFolder as error:
        out, code = {"status": "not-run", "message": str(error)}, 1
    except Exception as error:  # a command that fails must still say so, as one JSON object
        out, code = {"status": "not-run", "message": f"Stopped on an unexpected error ({type(error).__name__}: {error}). "
                     "Read back anything this was saving before relying on it."}, 1
    if KEPT_TEMP_FILES:
        report_kept_temp_files(out, args)
    print_result(out)
    return code


if __name__ == "__main__":
    sys.exit(main())
