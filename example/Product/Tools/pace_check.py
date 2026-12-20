#!/usr/bin/env python3
"""Pace health check: one read-only look over a whole Pace folder, with what to do about anything it finds.

It reads Pace.md, Record/, 1 Projects/, Repos/, 3 My add-ins/, Release record/ and Product/ with the record
tool's, the overview tool's and the updater's own readers, and changes nothing: it writes, moves and deletes
no file. With --latest it also asks the release repository, through git, which release is newest; nothing is
fetched or installed. It prints one JSON object: "status" is healthy, attention or problems, "message" says
it in plain words, and "findings" lists each thing found, its level (problem, warning or note) and what to do.

Standard library only; Python 3.9 or later. Help: Product/Help/health-check.md.
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import unquote

sys.dont_write_bytecode = True  # keep Product/ free of cache files

HERE = Path(__file__).resolve().parent


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"{name}_for_check", HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


po = _load("pace_overview")
pr = po.pr
pt = po.pt
pu = _load("pace_update")
pf = _load("pace_folders")

LEVELS = ("problem", "warning", "note")
OWNER_ADDINS = pu.OWNER_ADDINS
SETUP_FILE = "Assistant setup.md"
SETUP_AGE_DAYS = 90  # an assistant setup list checked longer ago than this may be out of date
INDEX_LINE = pt.INDEX_LINE
# Markdown links: [words](target), [words](<target with spaces>), [words](target "title") and an image's ![words](...),
# with words over two lines and one level of brackets in a target, such as Report (1).md; and [label]: target, the
# target of a link by reference. What is never a link: code, an HTML comment, and an escaped \[.
LINK = re.compile(r"(?<!\\)\[(?:[^\[\]\n]|\n(?![ \t]*\n))*\]\(\s*(?:<([^<>\n]+)>|((?:[^\s()]|\([^\s()]*\))+))"
                  r"(?:\s+(?:\"[^\"\n]*\"|'[^'\n]*'|\([^()\n]*\)))?\s*\)")
REFERENCE = re.compile(r"^ {0,3}\[[^\]\n]+\]:[ \t]*(?:<([^<>\n]+)>|(\S+))", re.M)
FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,})")
SPAN = re.compile(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)")
COMMENT = re.compile(r"<!--.*?-->", re.S)
SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
LINK_DEPTH = 2  # folders inside an add-in's own folder looked in for links
LINK_FILES = 100  # Markdown files looked at in one add-in
LINK_FILE_BYTES = 1048576
NO_ADDINS = "None switched on yet."
LAST_CHECKED = re.compile(r"^\s*Last checked:\s*`?([^`\s]+)`?\s*$", re.I | re.M)
REPO_ID = re.compile(r"^\s*(Home|Using) project id:\s*(\S+)\s*$", re.I | re.M)
LEFTOVER_PREFIXES = (pr.TEMP_PREFIX, pu.CHECK_PREFIX)
RENAME_HELP = "Updates help, under Folder names from 3.11.0, gives the steps."
# OneDrive for Business shows a folder of more than 5,000 items slowly, or with errors, on its web pages (SharePoint's
# list view threshold). Syncing and Pace's tools are not affected and there is nothing to do, so it is only a note.
RECORD_FOLDER_NOTE = 4000
RECORD_FOLDER_LIMIT = 5000
# Files an empty folder can still hold: Pace's own placeholder, and what Finder and Windows Explorer leave.
PLACEHOLDERS = {".gitkeep"} | set(pu.SYSTEM_FILES)
GETTING_STARTED = "Getting started"


class Findings:
    def __init__(self):
        self.items: list = []
        self.checked: list = []

    def add(self, level: str, check: str, message: str, fix: str = "", **extra) -> None:
        item = {"level": level, "check": check, "message": message}
        if fix:
            item["fix"] = fix
        item.update({key: value for key, value in extra.items() if value})
        self.items.append(item)

    def counts(self) -> dict:
        found = Counter(item["level"] for item in self.items)
        return {level: found.get(level, 0) for level in LEVELS}


def plural(count: int, word: str, words: str = "") -> str:
    return f"{count} {word if count == 1 else (words or word + 's')}"


def listed(names, limit: int = 8) -> str:
    names = list(names)
    shown = ", ".join(names[:limit])
    return shown + (f" and {len(names) - limit} more" if len(names) > limit else "")


def pace_folder(given: str | None) -> Path:
    """The folder to check: --pace, then PACE_FOLDER, then the Pace folder this Product sits in. Unlike the other
    tools it does not need Pace.md or Record/ to be there, since saying that they are missing is its job."""
    if given:
        return Path(given).expanduser().resolve()
    if os.environ.get("PACE_FOLDER"):
        return Path(os.environ["PACE_FOLDER"]).expanduser().resolve()
    return Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------- folders

def projects_under_old_name(pace: Path) -> bool:
    """True while projects are kept in a Projects/ folder named as before 3.11.0, so the tools cannot read them."""
    old, numbered = pace / "Projects", pace / pr.PROJECTS_DIR
    if not old.is_dir() or pr.same_folder(old, numbered):
        return False
    return not numbered.is_dir() or pr.has_content(old)


def holds_nothing(folder: Path) -> bool:
    """True only when the folder could be listed and holds nothing but the files an empty folder can have. A folder
    that cannot be listed is never taken as empty."""
    try:
        with os.scandir(folder) as listing:
            return all(entry.is_file() and entry.name.lower() in PLACEHOLDERS for entry in listing)
    except OSError:
        return False


def check_folders(pace: Path, found: Findings) -> None:
    held = projects_under_old_name(pace)
    for name, level, why in (
        (pr.RECORD_DIR, "problem", "records cannot be read or saved"),
        (pr.PROJECTS_DIR, "problem", "no project can be found or made"),
        ("Product", "problem", "the help, add-ins and tools are not here"),
        (pu.RELEASE_RECORD, "warning", "an update cannot tell which release is installed or where releases come from"),
    ):
        if not (pace / name).is_dir() and not (name == pr.PROJECTS_DIR and held):
            found.add(level, "folders", f"{name}/ was not found in this Pace folder, so {why}.",
                      "Check that this is the Pace folder and that it is fully available on this computer, for example "
                      "that OneDrive has finished syncing it.")
    for step in pr.old_folder_steps(pace):
        if step.split("/", 1)[0].split()[-1] == "Projects" and held:
            # One cause, said once: until projects are under the numbered name, nothing that needs them can be checked.
            found.add("problem", "folder-names", f"Projects are kept under the folder name from before release 3.11.0, so no "
                      f"tool can find them: {step}. Until then, the projects records use and the Repos/ references were "
                      "not checked.", f"Close any file open from it and let OneDrive finish syncing, then {step}. "
                      f"{RENAME_HELP}")
            continue
        found.add("warning", "folder-names", f"This Pace folder still has a folder named as before release 3.11.0: {step}.",
                  f"Close any file open from it and let OneDrive finish syncing, then {step}. {RENAME_HELP}")
    found.checked.append("The top-level folders and their names.")


# ---------------------------------------------------------------- Pace.md

def read_pace_md(pace: Path, found: Findings) -> str | None:
    path = pace / "Pace.md"
    if not path.is_file():
        found.add("problem", "pace-md", "Pace.md is missing, so an assistant opening this folder has nothing to start from.",
                  "Put Pace.md back from OneDrive's version history or recycle bin; an update does not make a new one.")
        return None
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        found.add("problem", "pace-md", f"Pace.md could not be read as plain text ({error}).",
                  "Open it and save it again as UTF-8 text, or put back an earlier version from OneDrive.")
        return None
    return text.replace("\r\n", "\n")


def index_lines(text: str | None) -> list:
    """The add-in index lines below its mark, leaving out the placeholder line."""
    if text is None:
        return []
    parts, _ = pu.pace_md_parts(text)
    index = next((part for part in parts if part["id"] == "add-in-index"), None)
    lines = [line.strip() for line in (index["yours"] if index and index["yours"] else []) if line.strip()]
    return [line for line in lines if line != NO_ADDINS]


def switched_on(text: str | None) -> set:
    """The names of the add-ins the index switches on."""
    return {match["name"].strip() for match in map(INDEX_LINE.match, index_lines(text)) if match}


def check_pace_md(pace: Path, text: str, found: Findings, people: dict, steps: list) -> None:
    owed, named = people["owed"], people["named"]
    parts, shipped = pu.pace_md_parts(text)
    ids = [part["id"] for part in parts]
    if shipped is None:
        found.add("warning", "pace-md", "Pace.md does not record Pace's parts as shipped, so updates leave it as it is.",
                  "Updates help, under Pace.md, says how to start from the release's Pace.md and put your own lines back.")
    elif len(set(ids)) != len(ids):
        twice = sorted({part["title"] for part in parts if ids.count(part["id"]) > 1})
        found.add("warning", "pace-md", f"Two parts of Pace.md have the same heading ({listed(twice)}), so updates leave it as "
                  "it is.", "Give each heading once, keeping your lines below its mark.")
    else:
        changed = [part["title"] for part in parts if part["id"] in shipped and part["fingerprint"] != shipped[part["id"]]]
        if changed:
            found.add("note", "pace-md", f"These parts of Pace.md differ from how Pace shipped them, so updates keep them as "
                      f"yours: {listed(changed)}.", "Nothing to do, unless you want a release's wording: compare them with "
                      "that release's Pace.md.")

    # Whose work is the owner's.
    names = pr.owner_names(pace)
    if not names:
        hint = ""
        people_named = Counter({name: count for name, count in owed.items() if po.name_key(name) not in po.OWNER_WORDS})
        if people_named:
            hint = (" Records most often name these people as owing work: "
                    + ", ".join(f"{name} ({count})" for name, count in people_named.most_common(3)) + ".")
        found.add("warning", "owner", "Pace.md has no Owner: line, so the overview and the weekly review count only work owed "
                  f"by \"owner\" as yours.{hint}", "Add one line below the mark in the part The owner's name, with your name "
                  "as records write it, such as `Owner: Rangi Parata`, and one more line for each other spelling.")
    else:
        keys = {po.name_key(name) for name in names} | po.OWNER_WORDS
        if sum(named.values()) >= 10 and not any(po.name_key(name) in keys for name in named):
            found.add("note", "owner", f"No action names {listed(names)} or \"owner\" as owing it or as who it is for, while "
                      f"actions name {listed(name for name, _ in named.most_common(3))}.",
                      "Check that the Owner: line spells your name as records write it.")

    try:
        zone_name, _ = pr.owner_time_zone(pace)
    except ValueError as error:
        reads = ("run Pace's tools with Python 3.9 or later, such as the newest from python.org" if pr.ZoneInfo is None
                 else "on Windows, install Python's tzdata package on the owner's yes, such as with "
                 "`python -m pip install tzdata`")
        found.add("warning", "time-zone", f"Pace.md's time zone cannot be used here: {error}. Date searches and the overview "
                  "stop rather than guess.", f"Keep one Time zone line, with a name such as Pacific/Auckland; {reads}.")
    else:
        if not zone_name:
            found.add("note", "time-zone", "Pace.md names no time zone, so dates use each record's own written date, which "
                      "is often UTC when a cloud assistant saved it.", "Add one line below the mark in the part Time zone, "
                      "such as `Time zone: Pacific/Auckland`.")

    # The add-in index: every line names a file that is there.
    index = next((part for part in parts if part["id"] == "add-in-index"), None)
    lines = [line.strip() for line in (index["yours"] if index and index["yours"] else []) if line.strip()]
    entries = [line for line in lines if line != NO_ADDINS]
    for line in entries:
        match = INDEX_LINE.match(line)
        if not match:
            found.add("warning", "add-in-index", f"This add-in index line is not in the form add-ins help shows: \"{line}\".",
                      "Write it as - **Name** - its one-line purpose `path/ADD-IN.md`, or remove it.")
            continue
        target = pace / match["path"]
        if not target.is_file():
            found.add("problem", "add-in-index", f"The {match['name']} add-in's file, {match['path']}, is missing, so that add-in "
                      "cannot be opened.", "Point the line at the add-in's file (if its folder was renamed, use the new "
                      "name, such as 3 My add-ins/), or switch the add-in off by removing the line.")
    if entries and NO_ADDINS in lines:
        found.add("note", "add-in-index", f"The add-in index still says \"{NO_ADDINS}\" beside switched-on add-ins.",
                  "Remove that line.")

    # Lines naming a folder by its name before 3.11.0.
    old = [line.strip() for line in text.split("\n") if pu.OLD_FOLDER_PATH.search(line)]
    if old and steps:
        found.add("note", "folder-names", "Once the folders are renamed, change these lines in Pace.md to the numbered "
                  f"names: {'; '.join(chr(34) + line + chr(34) for line in old)}.", RENAME_HELP)
    elif old:
        for line in old:
            found.add("warning", "folder-names", f"Pace.md still names a folder as it was named before 3.11.0: \"{line}\".",
                      "Change it to the numbered name it has had since 3.11.0, such as 3 My add-ins/ for My add-ins/.")
    found.checked.append("Pace.md: its parts, its Owner and Time zone lines, the add-in index and the folders it names.")


# ---------------------------------------------------------------- records and projects

def check_records(pace: Path, found: Findings) -> tuple:
    """Every file in Record/, every record's story, and the projects records use.

    Returns (folder, people): people["owed"] counts who owes open work, and people["named"] every name an action
    gives in owed-by or for, so the Owner: line can be checked against them."""
    record_dir = pace / pr.RECORD_DIR
    people = {"owed": Counter(), "named": Counter()}
    owed = people["owed"]
    if not record_dir.is_dir():
        return None, people
    try:
        names, copies, issues = pr.scan_record_names(record_dir)
    except OSError as error:
        found.add("problem", "record-files", f"{pr.RECORD_DIR}/ could not be listed ({error}).",
                  "Check that the folder is available on this computer.")
        return None, people
    for issue in issues:
        kind = issue.get("type")
        if kind == "unfinished-save":
            if po.Folder._leftover_copy(record_dir, issue):
                found.add("note", "record-files", f"{pr.RECORD_DIR}/{issue['file']} is a leftover copy of a record that saved "
                          "and reads the same.", "It is harmless; someone with delete rights can delete it.",
                          files=[f"{pr.RECORD_DIR}/{issue['file']}"])
            else:
                found.add("warning", "record-files", issue["message"], "Compare it with the record it is named after, if "
                          "that is there; ask the owner before deleting it, since it may hold a save that did not finish.",
                          files=[f"{pr.RECORD_DIR}/{issue['file']}"])
        elif kind == "unexpected-folder":
            found.add("problem", "record-files", issue["message"], "Records belong directly in Record/, or in the year and "
                      "month folders archiving makes. Ask the owner what the folder holds before moving anything.",
                      files=[f"{pr.RECORD_DIR}/{issue['file']}"])
        elif kind == "misplaced-record":
            place = f"{pr.RECORD_DIR}/{pr.archive_folder(issue['request'])}/"
            found.add("problem", "record-files", issue["message"], "Archiving puts a record only in the folder for the year "
                      f"and month in its request id, so this one was moved by hand. With the owner's yes, move it to {place}, "
                      "changing nothing in it; if a file with its name is already there or directly in Record/, compare "
                      "the two first.", files=[f"{pr.RECORD_DIR}/{issue['file']}"])
        elif kind == "unreadable":
            found.add("problem", "record-files", issue["message"], "Check that this computer may read the folder and that "
                      "it has finished syncing, then run the check again.", files=[f"{pr.RECORD_DIR}/{issue['file']}"])
        elif kind == "misnamed-record":
            found.add("problem", "record-files", issue["message"], "No tool reads it, so it was made by hand. Ask the owner "
                      "what it should say, save that as a new record with a request id from new-request, and with the "
                      "owner's yes move this file out of Record/.", files=[f"{pr.RECORD_DIR}/{issue['file']}"])
        else:
            found.add("warning", "record-files", issue["message"], "Ask the owner what it is; nothing in Record/ but "
                      "records is read.", files=[f"{pr.RECORD_DIR}/{issue['file']}"])
    sizes = folder_sizes(record_dir, names, copies)
    for stem, name in sorted(names.items()):
        item = pr.load(record_dir, name)
        if item["state"] == "readable":
            continue
        if item["state"] == "missing":
            continue  # gone between listing and opening; the overview reader names it below
        fix = {
            "newer-format": "Install a newer Pace, which reads it.",
            "unreadable": "Check that the file has finished syncing and that this computer may read it, then run the check "
                          "again.",
            "invalid": "A saved record is never edited: save a new record that corrects it, as records help describes.",
        }.get(item["state"], "The record tool cannot correct a file it cannot read. Ask the owner what it should say, save "
                             "that as a new record that names this file in its text, and with the owner's yes move the "
                             "damaged file out of Record/.")
        found.add("problem", "records", pr.problem_issue(item)["message"], fix, files=[f"{pr.RECORD_DIR}/{name}"])

    try:
        folder = po.Folder(pace, pr.owner_names(pace), None, zone_problem_ok=True)
    except (po.Stop, OSError) as error:
        found.add("problem", "records", f"The records could not be read together ({error}).", "Run the check again; if it "
                  "stops the same way, ask whoever supports your Pace setup.")
        check_copies(found, record_dir, copies, None)
        check_size(found, sizes, None, None)
        return None, people
    for earlier, pointers in folder.missing_corrected.items():
        found.add("problem", "corrections", f"{listed(folder.where(p) for p in pointers)} "
                  f"{'corrects' if len(pointers) == 1 else 'correct'} {earlier}, but no file for it is in {pr.RECORD_DIR}/ here.",
                  "It may not have synced to this computer yet, or it was moved or removed: look for it in OneDrive, "
                  "including its recycle bin, before anything else.")
    for cycle in folder.correction_loops:
        found.add("problem", "corrections", f"The corrections {listed(cycle)} correct each other, so none of them is the "
                  "current account.", "Ask the owner which account stands, and save it as a new record, not a correction: the "
                  "record tool cannot correct records that correct each other.")
    looped = {stem for cycle in folder.correction_loops for stem in cycle}
    for chain in folder.chains:
        current = chain["current"]
        if len(current) > 1 and not set(current) <= looped:  # a loop is named above, once
            first = folder.entry(current[0])
            found.add("warning", "two-ways", f"\"{first['subject']}\" ({folder.label(first['project'])}) is recorded two ways: "
                      f"{listed(current)}.", "Ask the owner which stands, then withdraw the other and correct the one that "
                      "stands if it needs a change, as records help describes. The weekly review lists these first.")
        elif current:
            stem = current[0]
            if folder.field(stem, "kind") == "action":
                for key in ("owed-by", "for"):
                    name = " ".join(folder.field(stem, key).split())
                    if name:
                        people["named"][name] += 1
                        if key == "owed-by" and folder.field(stem, "state") not in ("done", "cancelled"):
                            owed[name] += 1
            target = folder.field(stem, "target")
            if folder.field(stem, "kind") == "change" and target and target != pr.NO_PROJECT and not pr.parse_date(target):
                found.add("warning", "records", f"{folder.where(stem)} gives the target {target!r}, which is not a real "
                          "date, so it is not used.", "Save a change that corrects it with a date such as 2026-11-27.")
    archived = sum(1 for name in names.values() if "/" in name)
    found.checked.append(f"{pr.RECORD_DIR}/: {plural(len(names), 'record file')}"
                         + (f", {archived} of them archived in its year and month folders" if archived else "")
                         + ", each opened, with corrections followed to the current account.")
    plan = folder.archive_plan()
    lists = archive_lists(folder)
    check_copies(found, record_dir, copies, lists, folder)
    check_size(found, sizes, folder, plan)
    check_archives(found, folder, lists)
    return folder, people


def archive_lists(folder) -> dict:
    """Every month folder list in the records of archives: request id -> [(record of the archive, month, digest, the
    ids in that list, whether the list adds up)]."""
    lists: dict = {}
    for stem in sorted(folder.items):
        item = folder.items[stem]
        for month, requests, digest, said in po.archive_sections(item["fields"], item["body"]):
            entry = (stem, month, digest, requests, said == len(requests))
            for request in requests:
                lists.setdefault(request, []).append(entry)
    return lists


def month_sha(record_dir: Path, month: str, request: str):
    """The SHA-256 of a record in its month folder, or None when it is not there or cannot be read."""
    try:
        return pr.sha256((record_dir / month / f"{request}.md").read_bytes())
    except OSError:
        return None


def listed_state(folder, record_dir: Path, month: str, request: str) -> tuple:
    """Where a record an archive lists is now, and its SHA-256: ("moved", sha) in its month folder, ("waiting", sha)
    still directly in Record/, or ("missing", None). A record that is there but could not be read has sha None.
    A rename keeps every byte, so a waiting record counts towards its month's digest as it is."""
    name = folder.names.get(request)
    if name == f"{month}/{request}.md":
        item = folder.items.get(request)
        return "moved", item["sha256"] if item else None
    sha = month_sha(record_dir, month, request)  # one record in two places: the copy in its month folder
    if sha is not None:
        return "moved", sha
    if name == f"{request}.md":
        item = folder.items.get(request)
        return "waiting", item["sha256"] if item else None
    return "missing", None


def vouched(folder, record_dir: Path, request: str, lists: dict, data: bytes) -> bool:
    """True when this content of the record is what an archive listed, by that list's digest."""
    if folder is None:
        return False
    for _, month, digest, requests, adds_up in (lists or {}).get(request, []):
        if not adds_up:
            continue
        shas = [pr.sha256(data) if other == request else listed_state(folder, record_dir, month, other)[1]
                for other in requests]
        if None not in shas and po.month_digest(list(zip(requests, shas))) == digest:
            return True
    return False


def check_copies(found: Findings, record_dir: Path, copies: list, lists, folder=None) -> None:
    """Second copies, and one record in two places, with the fix that keeps the copy an archive vouches for."""
    for request, name in copies:
        original = pr.record_name(record_dir, request)
        try:
            copy, kept = (record_dir / name).read_bytes(), (record_dir / original).read_bytes()
        except OSError:
            copy, kept = None, b""
        files = [f"{pr.RECORD_DIR}/{name}", f"{pr.RECORD_DIR}/{original}"]
        if pr.base_name(name) == pr.base_name(original):  # one record, directly in Record/ and in its month folder
            month_copy = name if "/" in name else original
            flat_copy = original if "/" in name else name
            month_data = copy if month_copy == name else kept
            flat_data = kept if month_copy == name else copy
            month_ok = month_data is not None and vouched(folder, record_dir, request, lists, month_data)
            flat_ok = flat_data is not None and vouched(folder, record_dir, request, lists, flat_data)
            same = copy == kept
            message = (f"{pr.RECORD_DIR}/{month_copy} and {pr.RECORD_DIR}/{flat_copy} are one record in two places"
                       + (", and read the same." if same else ", and they differ."))
            if same and month_ok:
                fix = (f"It adds nothing: with the owner's yes, move {pr.RECORD_DIR}/{flat_copy} out of Record/. "
                       f"{pr.RECORD_DIR}/{month_copy} is the one archiving moved, as the record of that archive shows.")
            elif same:
                fix = (f"It adds nothing: with the owner's yes, move {pr.RECORD_DIR}/{month_copy} out of Record/. No archive "
                       "lists it there, so it was copied there by hand; the one directly in Record/ stays, and archiving "
                       "moves it once its work is finished.")
            else:
                vouch = (f" {pr.RECORD_DIR}/{month_copy} matches the record of the archive that moved it." if month_ok else
                         f" {pr.RECORD_DIR}/{flat_copy} matches the record of the archive that moved it, so the copy in "
                         "its month folder has changed since." if flat_ok else "")
                fix = ("Compare the two with the owner." + vouch + " A record is never replaced: if the other copy holds "
                       "what is right, save a new record that corrects the record with it, as records help describes. "
                       "Then, with the owner's yes, move the copy that is not kept out of Record/, changing nothing in "
                       "either.")
            found.add("problem", "record-files", message, fix, files=files)
            continue
        if copy is not None and copy == kept:
            message = (f"{pr.RECORD_DIR}/{name} is a second copy of record {request}, for example from file syncing, and "
                       "reads the same as it.")
            fix = ("It adds nothing: with the owner's yes, move the copy out of Record/. The record itself stays as it is.")
        else:
            message = pr.copy_issue(request, name)["message"]
            fix = ("Compare the two with the owner. The record itself is never replaced: if the copy holds what is right, "
                   "save a new record that corrects the record with it, as records help describes. Then, with the owner's "
                   "yes, move the copy out of Record/.")
        found.add("problem", "record-files", message, fix, files=files)


def folder_sizes(record_dir: Path, names: dict, copies: list) -> dict:
    """How many items OneDrive counts in Record/ itself ("") and in each month folder ("2026/07/")."""
    inside = [name for name in names.values() if "/" in name] + [name for _, name in copies if "/" in name]
    try:
        with os.scandir(record_dir) as listing:
            sizes = {"": sum(1 for _ in listing)}
    except OSError:
        sizes = {"": len(names) + len(copies) - len(inside)}
    for name in inside:
        place = name.rsplit("/", 1)[0] + "/"
        sizes[place] = sizes.get(place, 0) + 1
    return sizes


def check_size(found: Findings, sizes: dict, folder, plan) -> None:
    """Record/ itself, or a month folder, nearing OneDrive's 5,000 items; and archiving, once it is worth suggesting."""
    ready = len(plan["moves"]) + plan["more"] if plan else 0
    months = po.ARCHIVE_AFTER_MONTHS
    route = (f"Ask the assistant to preview archiving, as records help describes under Archiving finished work; nothing "
             "moves without the owner's yes.")
    for place, items in sorted(sizes.items()):
        if items < RECORD_FOLDER_NOTE:
            continue
        where = f"{pr.RECORD_DIR}/{place}"
        past = (f", more than the {RECORD_FOLDER_LIMIT:,} past which OneDrive's web pages show a folder slowly or with "
                "errors" if items > RECORD_FOLDER_LIMIT else f". Past {RECORD_FOLDER_LIMIT:,} items in one folder, "
                "OneDrive's web pages show it slowly or with errors")
        message = f"{where} holds {items:,} items{past}, and a OneDrive connection lists it more slowly."
        if place == "" and ready:
            found.add("warning" if items > RECORD_FOLDER_LIMIT else "note", "record-files", message,
                      f"Archive finished work: {ready:,} {'record' if ready == 1 else 'records'} of it "
                      f"{'is' if ready == 1 else 'are'} more than {months} months old and could move, unchanged, into "
                      f"their year and month folders. {route}")
        else:
            found.add("note", "record-files", message, "Nothing needs doing: syncing and Pace's tools work the same at any "
                      "size. If OneDrive's web pages are slow, open the folder on a computer instead. Never move or rename a "
                      f"record by hand: only archiving moves records, and only finished work more than {months} months old.")
    if folder is not None and sizes.get("", 0) < RECORD_FOLDER_NOTE and folder.archive_suggested(plan):
        found.add("note", "archive", f"{ready:,} {'record' if ready == 1 else 'records'} of finished work "
                  f"{'is' if ready == 1 else 'are'} more than {months} months old and could be archived, which keeps "
                  f"{pr.RECORD_DIR}/ itself, now {plan['in_record']:,} records, quicker to open on OneDrive's web pages "
                  "and through a connection.", route)


def check_archives(found: Findings, folder, lists: dict) -> None:
    """Every record an archive lists is in its month folder and, by its digest, unchanged, or still directly in Record/
    when the archive stopped before moving it; and every record in a month folder is listed by an archive."""
    record_dir = folder.pace / pr.RECORD_DIR
    checked, sections = 0, {}
    for entries in lists.values():
        for stem, month, digest, requests, adds_up in entries:
            sections[(stem, month, digest)] = (requests, adds_up)
    for (stem, month, digest), (requests, adds_up) in sorted(sections.items()):
        place = f"{pr.RECORD_DIR}/{month}/"
        checked += len(requests)
        if not adds_up:
            found.add("problem", "archive", f"The list of {place} in {folder.where(stem)} does not add up: it says one number "
                      "of records and lists another, so it was edited or damaged.", "A record is never edited. Compare it "
                      "with OneDrive's version history, and ask the owner before changing anything.")
            continue
        states = {request: listed_state(folder, record_dir, month, request) for request in requests}
        missing = [request for request, (state, _) in states.items() if state == "missing"]
        waiting = [request for request, (state, _) in states.items() if state == "waiting"]
        if missing:
            found.add("problem", "archive", f"{listed(missing)} {'is' if len(missing) == 1 else 'are'} not in {place}, "
                      f"where {folder.where(stem)} says archiving moved {'it' if len(missing) == 1 else 'them'}.",
                      "Look in OneDrive, including its recycle bin and version history, before anything else. A record "
                      f"is never made again by hand; one moved out by hand goes back to {place} on the owner's yes, "
                      "changing nothing in it.", requests=missing[:10])
            continue
        if waiting:
            one = len(waiting) == 1
            found.add("note", "archive", f"{listed(waiting)} {'is' if one else 'are'} still directly in Record/, whole, "
                      f"though {folder.where(stem)} lists {'it' if one else 'them'} as moving to {place}.", "Nothing is "
                      f"lost. A later archive moves {'it' if one else 'them'} once {'its' if one else 'their'} work is "
                      f"finished and more than {po.ARCHIVE_AFTER_MONTHS} months old.")
        shas = [sha for _, sha in states.values()]
        if None not in shas and po.month_digest(list(zip(requests, shas))) != digest:  # one that cannot be read is named above
            found.add("problem", "archive", f"Something in the {plural(len(requests), 'record')} that {folder.where(stem)} "
                      f"archived into {place} has changed since: their digest no longer matches.", "A record is never "
                      "edited. Compare them with OneDrive's version history to find the change, and ask the owner before "
                      "changing anything.")
    unlisted = [name for request, name in sorted(folder.names.items()) if "/" in name and request not in lists]
    unread = [stem for stem in folder.names if stem not in folder.items]
    if unlisted and unread:
        found.add("note", "archive", f"{plural(len(unlisted), 'record')} in month folders "
                  f"{'is' if len(unlisted) == 1 else 'are'} not listed by any archive this check could read, and "
                  f"{plural(len(unread), 'record')} could not be read, so one may be the record of their archive. They are "
                  "not judged until every record can be read.", "Let OneDrive finish syncing and put right the records "
                  "named above that could not be read, then run the check again.",
                  files=[f"{pr.RECORD_DIR}/{name}" for name in unlisted[:10]])
    elif unlisted:
        one = len(unlisted) == 1
        found.add("problem", "archive", f"{listed(f'{pr.RECORD_DIR}/{name}' for name in unlisted)} "
                  f"{'is in a month folder, but no archive lists it' if one else 'are in month folders, but no archive lists them'}.",
                  "First let OneDrive finish syncing and run the check again: the record of their archive may not be on "
                  "this computer yet. If they are still not listed, they were moved there by hand: with the owner's yes, "
                  f"move {'it' if one else 'each'} back directly into Record/, changing nothing in it. Archiving moves "
                  f"{'it' if one else 'them'} again once {'its' if one else 'their'} work is finished and more than "
                  f"{po.ARCHIVE_AFTER_MONTHS} months old.", files=[f"{pr.RECORD_DIR}/{name}" for name in unlisted[:10]])
    if checked:
        found.checked.append(f"Archived records: {plural(checked, 'record')} checked against the records of the archives "
                             "that moved them.")


def check_projects(pace: Path, found: Findings, folder) -> list:
    """The project folders: ids, parents and folders with no id, and the project ids records use that no project has.
    Returns the projects found."""
    if not (pace / pr.PROJECTS_DIR).is_dir() or projects_under_old_name(pace):
        return []
    projects, issues, unlabelled = pr.scan_projects(pace)
    # Not every project could be read, so a project id records use may still be in a folder that was not read.
    partial = any(issue.get("type") in ("unreadable", "damaged", "too-many-folders", "too-deep", "folder-loop")
                  for issue in issues)
    for issue in issues:
        kind = issue.get("type")
        if kind in ("missing-folder", "old-folder-names"):
            continue  # named with the folders
        if kind == "unreadable" and issue.get("folder") == pr.PROJECTS_DIR:
            found.add("problem", "projects", issue["message"], "Check that this computer may read the folder and that it "
                      "has finished syncing, then run the check again.")
            continue
        if kind in ("damaged", "duplicate-id", "duplicate-folder"):
            fix = {"duplicate-id": "Two folders with one id are two projects claiming one name: ask the owner which keeps it, "
                                   "and give the other a new id with project-new.",
                   "duplicate-folder": f"Ask the owner which project the folder is. Move the other one's {pr.PROJECT_FILE} "
                                       f"to its own folder in {pr.INFO_DIR}/, beside its own folder in {pr.PROJECTS_DIR}/, "
                                       "on their yes."}.get(
                kind, "Ask the owner; Pace project.md is a project's identity and is never rewritten to track work.")
            found.add("problem", "projects", issue["message"], fix)
        elif kind == "parent-mismatch":
            found.add("warning", "projects", issue["message"], "Move the project into its parent's folder with project-move "
                      "--parent, or ask the owner which parent is right.")
        elif kind == "no-folder":
            found.add("warning", "projects", issue["message"], "If the owner renamed, moved or deleted the folder by hand, "
                      "relink preview shows the folders it could be now, and relink apply joins it up on their yes. Its "
                      "records keep its id whatever happens to the folder; never make the project again.",
                      files=[issue.get("info", "")])
        elif kind == "name-differs":
            found.add("note", "projects", issue["message"], "Nothing needs doing: the folder is found by its number or "
                      f"name. To give its folder in {pr.INFO_DIR}/ the same name, run relink apply on the owner's yes.",
                      files=[issue.get("folder", "")])
        elif kind == "info-without-project":
            found.add("warning", "projects", issue["message"], f"Every folder in {pr.INFO_DIR}/ is a project's, or holds "
                      "projects further in. Ask the owner what each one is: move it into its project's folder there, or "
                      "delete it on their yes.", files=issue.get("files", [])[:10])
        else:
            found.add("warning", "projects", issue["message"], "Check the folder is available on this computer.")
    if unlabelled:
        one = len(unlabelled) == 1
        found.add("warning", "projects", f"{plural(len(unlabelled), 'folder')} in {pr.PROJECTS_DIR}/ "
                  f"{'is not a project' if one else 'are not projects'} yet: {listed(unlabelled)}.",
                  "Ask the owner what each one is: make it a project with project-new, which uses the folder as it is; "
                  "take the number off a folder that is simply theirs; or move it into a project's folder, as projects "
                  "help describes.", files=unlabelled)
    check_project_names(found, projects)
    check_numbers(pace, found, projects)
    check_layout(pace, found, projects)
    if folder is not None:
        known = {entry["id"] for entry in projects}
        used: dict = {}
        for stem in folder.items:
            pid = folder.field(stem, "project")
            if pid and pid != pr.NO_PROJECT and pid not in known:
                used.setdefault(pid, []).append(stem)
        if used:
            said = listed(f"{pid} ({plural(len(stems), 'record')})" for pid, stems in sorted(used.items()))
            requests = sorted(stem for stems in used.values() for stem in stems)[:10]
            if partial:
                found.add("warning", "projects", f"Records use project ids that were not found: {said}. Not every project "
                          "folder could be read, so they may be in one of those.", "Fix the folders named above, then run "
                          "the check again. Do not make these projects again: a project may still be in a folder that was "
                          "not read, and two folders with one id is a problem of its own.", requests=requests)
            else:
                found.add("problem", "projects", f"Records use project ids that no project in {pr.PROJECTS_DIR}/ or "
                          f"{pr.INFO_DIR}/ has: {said}.",
                          f"Find each project's {pr.PROJECT_FILE}, which holds its id: it may have been moved out of "
                          f"{pr.INFO_DIR}/ or {pr.PROJECTS_DIR}/, or deleted. Only if a project is truly gone, make it again "
                          "with the same id, as projects help describes.", requests=requests)
    found.checked.append(f"{pr.PROJECTS_DIR}/: {plural(len(projects), 'project')}.")
    return projects


MAX_FILES_MEASURED = 200_000  # files whose address is measured, so the check stays quick
DEEPEST_FOLDERS = 2           # folders a working file may be below its project's folder


def check_layout(pace: Path, found: Findings, projects: list) -> None:
    """From 3.22.0: projects not moved over yet; copies in Final/ that a later one replaced; files whose full address
    is past Excel's or Windows' limit, counting the Pace folder's own place as at least a typical OneDrive one; and
    files more than two folders below their project's folder, leaving out its Final/, Sources/ and archive."""
    waiting = sorted(entry["folder"] for entry in projects if entry["layout"] == "inside" and entry["folder_found"]
                     and not any(pr.is_archive_dir(part) for part in Path(entry["folder"]).parts)
                     and not pr.outside_numbering(pace, entry, {item["folder"] for item in projects}))
    if waiting:
        one = len(waiting) == 1
        found.add("note", "layout", f"{plural(len(waiting), 'project')} {'keeps its' if one else 'keep their'} files in "
                  f"Documents and {'its' if one else 'their'} {pr.PROJECT_FILE} in {'its' if one else 'their'} own folder, "
                  f"as before release 3.22.0: {listed(waiting, 5)}.", "Both layouts work. To move them over, on the "
                  "owner's yes, run the folders tool's shorten preview, then shorten apply, as projects help describes "
                  "under Moving over to 3.22.0.", files=waiting[:10])
    doubled = []
    for entry in projects:
        if not entry["folder_found"]:
            continue
        final = pr.working_dir(pace / entry["folder"]) / pr.FINAL_DIR
        pairs = pr.superseded(final) if final.is_dir() else []
        if pairs:
            doubled.append((entry, len(pairs)))
    for entry, count in doubled:
        found.add("note", "layout", f"{entry['folder']}/{pr.FINAL_DIR}/ holds {plural(count, 'copy', 'copies')} that a later "
                  "version of the same thing replaced, so the latest is not the only one there.", "Run the record "
                  f"tool's keep-version --tidy --project {entry['id']}, which moves each one to the project's archive.",
                  files=[entry["folder"]])
    base = pace / pr.PROJECTS_DIR
    if not base.is_dir():
        return
    try:
        root = max(len(str(pace.resolve())) + 1, pr.TYPICAL_ROOT)
    except OSError:
        root = pr.TYPICAL_ROOT
    owners = {}  # a project's folder, and where its files are worked on: its own folder, or its Documents/
    for entry in projects:
        if entry["folder_found"]:
            owners[entry["folder"]] = pr.rel(pace, pr.working_dir(pace / entry["folder"]))
    excel, windows, deep, looked = [], 0, [], 0
    state = {pr.PROJECTS_DIR: None}  # for each folder walked: (its project's working folder, folders below it) or None
    for current, dirs, files in os.walk(base):
        here = Path(current)
        where = pr.rel(pace, here)
        dirs[:] = sorted(name for name in dirs if not name.startswith(".") and not pf.is_link(here / name))
        mine = state.get(where)
        for name in dirs:
            inner = f"{where}/{name}"
            if inner in owners:
                start = owners[inner]
                state[inner] = (start, 0) if start == inner else None
                if start != inner:
                    state[start] = (start, 0)
            elif mine is None or (pr.name_key(name) in (pr.name_key(pr.FINAL_DIR), pr.name_key(pr.SOURCES_DIR))
                                  or pr.is_archive_dir(name)) and mine[1] == 0:
                state.setdefault(inner, None)
            else:
                state[inner] = (mine[0], mine[1] + 1)
        looked += 1 + len(files)
        if looked > MAX_FILES_MEASURED:
            found.add("note", "layout", f"Only the first {MAX_FILES_MEASURED:,} files and folders in {pr.PROJECTS_DIR}/ "
                      "were measured.", "")
            break
        for name in files:
            if name.lower() in PLACEHOLDERS:
                continue
            length = root + len(where) + 1 + len(name)
            if length >= pr.WINDOWS_PATH_LIMIT:
                windows += 1
            if length > pr.EXCEL_PATH_LIMIT:
                excel.append((length, f"{where}/{name}"))
            if mine is not None and mine[1] > DEEPEST_FOLDERS:
                deep.append(f"{where}/{name}")
    if excel:
        longest = [path for _, path in sorted(excel, reverse=True)[:3]]
        found.add("note", "layout", f"{plural(len(excel), 'file')} in {pr.PROJECTS_DIR}/ {'has' if len(excel) == 1 else 'have'} "
                  f"a full address longer than Excel's {pr.EXCEL_PATH_LIMIT} characters, {windows} of them "
                  f"{pr.WINDOWS_PATH_LIMIT} or more, past which Office and other Windows tools stop, counting this Pace "
                  f"folder's own place as at least {pr.TYPICAL_ROOT} characters. The longest: {listed(longest, 3)}.",
                  "On the owner's yes, shorten a folder or file name on the way, or keep a long-pathed set as one zip in "
                  "the project's archive, as projects help describes under Long paths.", files=longest)
    if deep:
        folders = sorted({str(Path(path).parent.as_posix()) for path in deep})
        found.add("note", "layout", f"{plural(len(deep), 'working file')} {'is' if len(deep) == 1 else 'are'} more than "
                  f"{DEEPEST_FOLDERS} folders below {'its' if len(deep) == 1 else 'their'} project's folder, in "
                  f"{plural(len(folders), 'folder')}: {listed(folders, 5)}.", "Nothing needs doing now. When the owner "
                  "next tidies, move a finished set into the project's archive, or ask whether it is a project of its own.",
                  files=folders[:10])


def check_project_names(found: Findings, projects: list) -> None:
    """Two projects with one parent, by their Pace project.md, and one name, wherever their folders are now: pages show
    them alike, and a later one may have the folder name and number of an earlier one moved away, so the earlier one's
    recorded paths lead into it."""
    names: dict = {}
    for entry in projects:
        names.setdefault((entry["parent"] or pr.NO_PROJECT, pr.name_key(entry["name"])), []).append(entry)
    parents = {entry["id"]: entry["name"] for entry in projects}
    for (parent, _), entries in sorted(names.items()):
        ids = {entry["id"] for entry in entries}
        if len(ids) < 2:
            continue  # one id in two folders is named as two folders with one id
        whose = "with no parent" if parent == pr.NO_PROJECT else f"of {parents.get(parent, parent)}"
        folders = sorted(entry["folder"] for entry in entries)
        found.add("warning", "project-names", f"{plural(len(ids), 'project')} {whose} are named {entries[0]['name']}: "
                  f"{listed(f'{folder}/' for folder in folders)}. Pages show them alike, and paths recorded for one can "
                  "lead into another.", rename_advice(entries), files=folders)


def rename_advice(entries: list) -> str:
    """Rename every project but the one made first, by each Pace project.md's created time: a later one may have taken
    the first one's folder name and number, and only renaming it stops the first one's recorded paths leading into it."""
    first: dict = {}
    for entry in entries:
        moment = pr.parse_time(entry.get("created") or "")
        if moment is None:
            first = {}
            break
        first[entry["id"]] = min(moment, first.get(entry["id"], moment))
    ids = ("Records name projects by id, so they are not affected, except a confirmation of a file in a renamed folder, "
           "which then needs the owner's words again.")
    if not first or len(set(first.values())) < len(first):
        return ("On the owner's yes, rename all but the one made first, keeping each number, such as by adding a year, so "
                f"paths recorded for the first no longer lead into the others. {ids}")
    oldest = min(first, key=first.get)
    later = sorted(entry["folder"] for entry in entries if entry["id"] != oldest)
    each, into = ("its", "it") if len(later) == 1 else ("each", "them")
    return (f"On the owner's yes, rename {listed(f'{folder}/' for folder in later)}, made after {oldest}, keeping {each} "
            f"number, such as by adding a year, so paths recorded for {oldest} no longer lead into {into}. {ids}")


def time_zones_readable() -> bool:
    """Whether this Python reads time zones: Python 3.8 cannot at all, and Windows' Python only once its tzdata package
    is installed."""
    if pr.ZoneInfo is None:
        return False
    try:
        pr.ZoneInfo("UTC")
    except Exception:  # noqa: BLE001 - any failure means time zones cannot be read here
        return False
    return True


def git_state() -> str:
    """"runs", "missing", "stand-in" or "fails": git, which updates need, run as the updater runs it. On a Mac,
    /usr/bin/git is only Apple's stand-in until its Command Line Tools are installed, and running it then opens a window
    offering them, so xcode-select is asked first."""
    if platform.system() == "Darwin":
        found = shutil.which("git")
        if found and "/usr/bin/git" in (found, os.path.realpath(found)) and not apple_tools():
            return "stand-in"
    try:
        return "runs" if succeeds("git", "--version") else "fails"
    except FileNotFoundError:
        return "missing"


def apple_tools() -> bool:
    """Whether Apple's Command Line Tools, or Xcode, are installed on this Mac: only then does xcode-select name a folder."""
    try:
        return succeeds("xcode-select", "-p")
    except FileNotFoundError:
        return False


def succeeds(*command: str) -> bool:
    """True when the command runs and succeeds; FileNotFoundError when it is not on this computer."""
    try:
        done = subprocess.run(command, capture_output=True, timeout=30, check=False)
    except FileNotFoundError:
        raise
    except (OSError, subprocess.SubprocessError):
        return False
    return done.returncode == 0


def addin_files(pace: Path, path: str) -> list:
    """The files of a switched-on add-in to look for links in: its own file and, when it is an ADD-IN.md in a folder of
    its own, the other Markdown files in that folder and the folders inside it. Nothing outside the Pace folder."""
    parts = pt.inside(pace, path)
    if parts is None:
        return []
    own = pace.joinpath(*parts)
    try:
        if not own.is_file():
            return []
    except OSError:
        return []
    roots = {pace.resolve()} | {(pace / root).resolve() for root in (*pt.OWN_ADDINS, "Product/Pace add-ins")}
    if own.name.casefold() != "add-in.md" or own.parent.resolve() in roots:
        return [own]
    beside = []
    for folder, dirs, names in os.walk(own.parent):
        depth = len(Path(folder).relative_to(own.parent).parts)
        dirs[:] = sorted(name for name in dirs if not name.startswith(".")) if depth < LINK_DEPTH else []
        beside += sorted(Path(folder) / name for name in names if name.lower().endswith(".md"))
        if len(beside) > LINK_FILES:
            break
    return [own] + [item for item in beside[:LINK_FILES] if item != own]


def without_code(text: str) -> str:
    """Markdown with its code blocks, code spans and HTML comments taken out, as links there are not links."""
    text = COMMENT.sub("", text)
    kept, fence = [], None
    for line in text.split("\n"):
        opened = FENCE.match(line)
        if fence is None and opened:
            fence = opened.group(1)
            continue
        if fence is not None:
            if re.match(rf"^[ \t]*{re.escape(fence[0])}{{{len(fence)},}}\s*$", line):
                fence = None
            continue
        kept.append(SPAN.sub("", line))
    return "\n".join(kept)


def link_targets(text: str) -> list:
    """Every link's target, inline or by reference, as written."""
    text = without_code(text)
    targets = [(match.group(1) or match.group(2)).strip() for match in LINK.finditer(text)]
    targets += [(match.group(1) or match.group(2)).strip() for match in REFERENCE.finditer(text)]
    return targets


def broken_links(pace: Path, file: Path) -> list:
    """The targets of the file's links to files in the Pace folder that are not there. A web address, a link within a
    page, a path from the top of a drive and a link that leaves the Pace folder are not checked."""
    try:
        if file.stat().st_size > LINK_FILE_BYTES:
            return []
        text = file.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return []
    top = os.path.normcase(os.path.realpath(pace))
    missing = []
    for target in link_targets(text):
        written = target.replace("\\", "/")
        if not written or written.startswith(("#", "/")) or SCHEME.match(written):
            continue
        place = unquote(re.split(r"[#?]", written, maxsplit=1)[0])
        if not place:
            continue
        full = os.path.normpath(os.path.join(file.parent, place))
        try:
            if os.path.commonpath([os.path.normcase(os.path.realpath(full)), top]) != top:
                continue
        except ValueError:  # on another drive
            continue
        if not os.path.exists(full) and target not in missing:
            missing.append(target)
    return missing


def check_addin_links(pace: Path, found: Findings, text: str) -> None:
    """Links inside switched-on add-ins that lead to no file, such as to a folder renamed or numbered since the add-in
    was written."""
    seen = set()
    for line in index_lines(text):
        match = INDEX_LINE.match(line)
        if not match:
            continue
        files = addin_files(pace, match["path"])
        key = os.path.normcase(os.path.realpath(files[0])) if files else None
        if key is None or key in seen:
            continue
        seen.add(key)
        broken, named = [], []
        for file in files:
            for target in broken_links(pace, file):
                broken.append(f"{target} (in {pr.rel(pace, file)})")
                named.append(pr.rel(pace, file))
        if broken:
            found.add("warning", "add-in-links", f"The {match['name'].strip()} add-in links to {plural(len(broken), 'file')} "
                      f"that {'is' if len(broken) == 1 else 'are'} not there: {listed(broken)}.",
                      "On the owner's yes, point each link at where the file is now: a folder renamed in 3.11.0 or "
                      "numbered in 3.16.0 is the usual cause.", files=sorted(set(named)))


BRAND_FIXES = {
    "two": "Switch off all but one brand kit in Pace.md's add-in index.",
    "file": "Correct brand-tokens.json as add-ins help shows under Brand kits, or switch the brand kit off. Until then "
            "pages keep SBR's look.",
    "place": "Keep a brand kit's brand-tokens.json beside its own ADD-IN.md, in a folder of its own in 3 My add-ins/, "
             "as add-ins help describes under Brand kits.",
    "colour": "Pages stay readable as they are. To have the brand's own colour there too, choose one with more contrast, "
              "as add-ins help describes under Brand kits.",
    "name": "Give the brand a plain name of up to 60 characters in brand-tokens.json, as add-ins help shows under Brand "
            "kits.",
    "font": "Name the font with letters, digits, spaces and hyphens only, such as Montserrat, or leave it out.",
}


def check_brand_kit(pace: Path, found: Findings) -> None:
    """A brand kit add-in whose look cannot be used, in full or in part, for the pages Pace makes."""
    theme = pt.load(pace)
    if not theme["kits"] and not theme["notes"]:
        return
    fix = " ".join(BRAND_FIXES[kind] for kind in ("two", "file", "place", "colour", "name", "font")
                   if kind in theme["problems"])
    files = theme["kits"] or [note.split(" is beside ", 1)[0] for note in theme["notes"] if " is beside " in note]
    if not theme["used"]:
        found.add("warning", "brand-kit", " ".join(theme["notes"]), fix, files=files)
        return
    if theme["notes"]:
        found.add("note", "brand-kit", " ".join(theme["notes"]), fix, files=files)
    look = f"{theme['name']}'s look" if theme["name"] else "the brand kit's look"
    found.checked.append(f"Brand kit: pages use {look}, from {theme['source']}.")


def check_this_computer(pace: Path, found: Findings) -> None:
    """What this computer's Python and git can do for Pace, so anything missing is said before it is needed."""
    version = sys.version_info[:2]
    zones = time_zones_readable()
    git = git_state()
    if version < (3, 9):
        found.add("warning", "this-computer", f"This computer runs Python {version[0]}.{version[1]}: Pace's tools need Python "
                  "3.9 or later, and older ones cannot read time zones.", "Install Python 3.9 or later, such as the newest "
                  "from python.org, and run Pace's tools with it.")
    elif not zones:
        try:
            named = pr.owner_time_zone(pace)[0]
        except ValueError:
            named = "named"  # Pace.md names one that cannot be used here: the time zone check says so
        if not named:
            found.add("note", "this-computer", "This computer's Python cannot read time zones, as on Windows until Python's "
                      "tzdata package is installed. Once Pace.md names the owner's time zone, date searches and the overview "
                      "stop rather than guess.", "On the owner's yes, install it with the Python that runs Pace's tools, "
                      "such as `python -m pip install tzdata`.")
    if git == "missing":
        found.add("note", "this-computer", "git is not installed on this computer, so Pace's updates cannot be checked for "
                  "or installed from it.", "Install git, such as from git-scm.com, if updates are to be run from this "
                  "computer; another computer with git can run them instead.")
    elif git == "stand-in":
        found.add("note", "this-computer", "git on this Mac is only Apple's stand-in until its Command Line Tools are "
                  "installed, so Pace's updates cannot be checked for or installed from it yet.", "If updates are to be "
                  "run from this Mac, install Apple's Command Line Tools on the owner's yes, such as with "
                  "`xcode-select --install`; another computer with git can run the updates instead.")
    elif git == "fails":
        found.add("note", "this-computer", "git is on this computer but did not run, so Pace's updates cannot be checked "
                  "for or installed from it.", "Check that `git --version` runs in a terminal, and reinstall git, such as "
                  "from git-scm.com, if it does not; another computer with git can run the updates instead.")
    said = {"runs": "git runs", "missing": "git not found", "stand-in": "git only Apple's stand-in",
            "fails": "git does not run"}[git]
    found.checked.append(f"This computer: Python {platform.python_version()}, time zones {'readable' if zones else 'not readable'}"
                         f", {said}.")


def check_numbers(pace: Path, found: Findings, projects: list) -> None:
    """From 3.16.0 the folders in 1 Projects/ are numbered: say what the folders tool would number still, and what it
    cannot until the owner sorts it out, from the tool's own plan, and when a project has two Documents folders, which
    leaves its files in two places."""
    doubled = []
    every = {entry["folder"] for entry in projects}
    for entry in projects:
        if pr.outside_numbering(pace, entry, every):
            continue  # left as it is, such as a project in a repository checkout
        try:
            with os.scandir(pace / entry["folder"]) as listing:
                documents = sorted(item.name for item in listing if pr.is_working_dir(item.name) and item.is_dir())
        except OSError:
            continue
        if len(documents) > 1:
            doubled.append((entry["folder"], documents))
    for where, documents in doubled:
        keep = pr.working_dir(pace / where).name
        found.add("warning", "projects", f"{where}/ has {len(documents)} Documents folders: {listed(name + '/' for name in documents)}, "
                  "so its files are in more than one place.", f"With the owner's yes, move each file into {keep}/, the one "
                  "the tools use, never over a file of the same name: where both folders hold one, ask the owner which to "
                  "keep. Then remove the emptied folder.", files=[where])
    plan = pf.make_plan(pace)
    if plan["blocked"]:
        return  # the folders and projects checks say what to do first
    waiting = sorted(rename["from"] for rename in plan["renames"])
    count = len(waiting) + plan["more"]
    more = " Not every folder was looked into, so there may be more." if plan["not_all_seen"] else ""
    if count:
        one = count == 1
        found.add("note", "folder-numbers", f"{plural(count, 'folder')} in {pr.PROJECTS_DIR}/ {'is' if one else 'are'} not "
                  f"numbered yet, so new projects, which are, sort above {'it' if one else 'them'}: "
                  f"{', '.join(waiting[:5])}{f' and {count - len(waiting[:5])} more' if count > len(waiting[:5]) else ''}."
                  f"{more}",
                  "Number them with the folders tool on the owner's yes, as projects help describes under Numbered "
                  "folders. Close any file open from them and let OneDrive finish syncing first.", files=waiting[:10])
    if plan["held"]:
        one = len(plan["held"]) == 1
        steps = []
        if set(plan["held"]) - set(plan["full"]) - set(plan["unwritable"]):
            steps.append("where a folder beside it would have the same name once numbered, or one is already there under "
                         "its new name, rename one of them")
        if plan["unwritable"]:
            steps.append("where a folder's name is not valid text or holds a line break or another control character, "
                         "rename it")
        if plan["full"]:
            steps.append("where every number from 01 to 99 is taken, free one by hand, such as by taking the number off a "
                         "folder of the owner's own that is not a project, or leave the folder as it is, listed after the "
                         "numbered ones")
        found.add("note", "folder-numbers", f"{plural(len(plan['held']), 'folder')} in {pr.PROJECTS_DIR}/ cannot be numbered "
                  f"until the owner sorts {'it' if one else 'them'} out: {listed(plan['held'], 5)}.",
                  "The folders tool's preview says why for each. With the owner's yes, " + "; and ".join(steps) +
                  ". Then number the rest with the folders tool.", files=plan["held"][:10])


REFERENCE_NAMES = ("Pace repo.md", "Pace repo link.md")


def reference_files(pace: Path, base: Path, found: Findings) -> list:
    """Every repository reference under Repos/. Each folder is read once, however it is reached (through a link or a
    junction too), no deeper than the record tool reads projects, and a folder that cannot be listed is named."""
    seen, files = set(), []

    def visit(folder: Path, depth: int) -> None:
        try:
            st = os.stat(folder)
            key = (st.st_dev, st.st_ino) if st.st_ino else str(folder.resolve())
        except OSError:
            key = str(folder.absolute())
        if key in seen or depth > pr.MAX_PROJECT_DEPTH:
            return
        seen.add(key)
        try:
            with os.scandir(folder) as listing:
                entries = sorted(listing, key=lambda entry: entry.name)
        except OSError as error:
            found.add("warning", "repos", f"{pr.rel(pace, folder)}/ could not be listed ({error}), so a reference inside it "
                      "was not checked.", "Check that this computer may read the folder, then run the check again.")
            return
        for entry in entries:
            path = folder / entry.name
            try:
                if entry.is_dir():
                    visit(path, depth + 1)
                elif entry.name in REFERENCE_NAMES and entry.is_file():
                    files.append(path)
            except OSError:
                continue

    visit(base, 0)
    return files


def check_repos(pace: Path, found: Findings, projects: list) -> None:
    base = pace / "Repos"
    if not base.is_dir() or projects_under_old_name(pace):
        return
    known = {entry["id"]: entry for entry in projects}
    count = 0
    for path in reference_files(pace, base, found):
        count += 1
        where = pr.rel(pace, path)
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as error:
            found.add("warning", "repos", f"{where} could not be read ({error}).", "Open it and save it again as plain text.")
            continue
        ids = {label.lower(): pid for label, pid in REPO_ID.findall(text)}
        own = ids.get("using" if path.name == "Pace repo link.md" else "home")
        if not own:
            found.add("warning", "repos", f"{where} names no {'Using' if path.name == 'Pace repo link.md' else 'Home'} project "
                      "id.", "Add the line, with the id from the project's Pace project.md, as repositories help shows.")
            continue
        for label, pid in sorted(ids.items()):
            if pid not in known:
                found.add("warning", "repos", f"{where} names project id {pid}, which no project in {pr.PROJECTS_DIR}/ has.",
                          "Check the id against the project's Pace project.md.")
        entry = known.get(own)
        if entry:
            # Repos/ mirrors the projects' names; a folder's number in 1 Projects/ makes no difference to its place,
            # and a Repos/ folder may carry the number too.
            expected = [pr.name_key(pr.plain_name(part)) for part in Path(entry["folder"]).relative_to(pr.PROJECTS_DIR).parts]
            try:
                place = path.parent.parent.relative_to(base) if path.parent != base else None
            except ValueError:
                place = None
            fits = place is not None and expected in ([pr.name_key(part) for part in place.parts],
                                                      [pr.name_key(pr.plain_name(part)) for part in place.parts])
            expected = Path(*[pr.plain_name(part) for part in Path(entry["folder"]).relative_to(pr.PROJECTS_DIR).parts])
            if not fits:
                found.add("note", "repos", f"{where} is not in its project's place: Repos/ mirrors {pr.PROJECTS_DIR}/ by the "
                          f"projects' names, so it belongs in a folder of its own under Repos/{expected.as_posix()}/.",
                          "Move it there when the owner agrees; the project id keeps it linked either way.")
    if count:
        found.checked.append(f"Repos/: {plural(count, 'repository reference')}.")


# ---------------------------------------------------------------- the release and Product

def check_release(pace: Path, found: Findings, latest: bool) -> None:
    if not (pace / pu.RELEASE_RECORD).is_dir():
        return
    note = pu.read_release_note(pace)
    if note["state"] == "missing":
        found.add("warning", "release", note["message"] + " So a check for an update needs the release repository's address.",
                  "Give --repo the first time you preview an update; the next install writes the note.")
    elif note["state"] != "readable":
        found.add("warning", "release", note["message"], "Updates help, under Checking for an update, says what the note "
                  "holds; ask whoever set up Pace before changing it.")
    if pu._work_area(pace).exists():
        state, _ = pu._leftover(pace)
        if state == "staging":
            found.add("note", "update", pu.STAGING_LEFTOVER, "Nothing to do now.")
        elif state in ("finished", "rolled back"):
            found.add("warning", "update", pu._leftover_message(state, "preview again"), "Run it on a computer that can "
                      "replace files in the Pace folder.")
        else:
            found.add("problem", "update", pu._leftover_message(state, "preview again"), "Do not move files by hand; updates "
                      "help, under If something goes wrong, says what to do.")
    prior = pu.installed_release(pace)
    if not prior:
        found.add("note", "product", "No install is recorded in this folder, so Product cannot be compared with a release.",
                  "Nothing to do; the next install records one.")
    elif (pace / pu.PRODUCT).is_dir():
        try:
            tree = pu.read_tree(pace / pu.PRODUCT)
            changed = pu.product_changes(prior, tree)
            system = sorted(path for path in tree if path.rsplit("/", 1)[-1].lower() in pu.SYSTEM_FILES)
            if system:
                found.add("note", "product", f"Product holds files that Finder or Windows Explorer leave in folders: "
                          f"{listed(system)}.", "They are harmless and are not edits; the next update replaces Product, "
                          "and them with it.", files=system[:20])
        except (pu.Stop, OSError) as error:
            changed = None
            found.add("warning", "product", f"Product could not be read to compare it with the installed release ({error}).",
                      "Check the folder is available on this computer.")
        if changed and changed.get("not_checked"):
            found.add("note", "product", "Release record/ keeps no Product file list, so whether Product was edited cannot be "
                      "checked.", "Nothing to do; the next install records one.")
        elif changed:
            files = changed["added"] + changed["changed"] + changed["removed"]
            what = (f"Files inside Product differ from the release noted as installed ({prior.get('tag')})" if not files else
                    f"{plural(len(files), 'file')} inside Product differ{'s' if len(files) == 1 else ''} from the installed "
                    f"release {prior.get('tag')}: {listed(files)}")
            found.add("warning", "product", what + ".", "Product is replaced as a whole by the next update, so copy anything "
                      "worth keeping into 3 My add-ins/ first, as updates help describes.", files=files[:20])
    if latest:
        try:
            source = pu.release_source(pace)
            tag, commit = pu.latest_release(source["repository"])
        except (pu.Stop, OSError) as error:
            found.add("note", "newer-release", f"Could not check for a newer release: {error}", "Check again later, or "
                      "preview an update as updates help describes.")
        else:
            installed = prior or {}
            how = pu.compare_with_installed(installed, tag, commit)
            if how == "newer":
                found.add("note", "newer-release", f"Pace {tag} is out; {installed.get('tag')} is installed.",
                          "Preview it as updates help describes; installing needs the owner's own go-ahead.",
                          tag=tag, commit=commit)
            elif how == "moved":
                found.add("warning", "newer-release", f"The tag {tag} now points to a different commit from the one installed.",
                          "Check with whoever published it before installing anything.", tag=tag, commit=commit)
            elif how == "same":
                found.checked.append(f"The newest release, {tag}, is installed.")
            elif how == "older":
                found.checked.append(f"The newest release in the repository, {tag}, is older than the installed "
                                     f"{installed.get('tag')}.")
            else:
                found.add("note", "newer-release", f"The newest release is {tag}, but the installed release is not known, so "
                          "they cannot be compared.", "Preview it as updates help describes.", tag=tag, commit=commit)
    else:
        found.checked.append("Whether a newer release is out was not checked; add --latest to ask the release repository.")
    found.checked.append("Release record/ and Product/: the installed release, any update left part-way, and Product's files.")


# ---------------------------------------------------------------- the rest

def check_assistant_setup(pace: Path, found: Findings, today: dt.date) -> None:
    path = pace / OWNER_ADDINS / SETUP_FILE
    where = f"{OWNER_ADDINS}/{SETUP_FILE}"
    if not path.is_file():
        found.add("note", "assistant-setup", f"There is no list of the owner's assistants and what each can reach ({where}).",
                  "Ask an assistant to start one, as the hosts help describes under The owner's assistants.")
        return
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        found.add("warning", "assistant-setup", f"{where} could not be read ({error}).", "Open it and save it again as plain text.")
        return
    match = LAST_CHECKED.search(text)
    day = pr.parse_date(match.group(1)) if match else None
    if not day:
        found.add("note", "assistant-setup", f"{where} has no Last checked: line with a date, so how current it is cannot be told.",
                  "Add one, such as `Last checked: 2026-10-26`, when it is next checked.")
    elif (today - day).days > SETUP_AGE_DAYS:
        found.add("note", "assistant-setup", f"{where} was last checked {(today - day).days} days ago.",
                  "Ask each assistant to check its own part against what it can see now, and update the date.")
    found.checked.append(f"{where}.")


def check_leftovers(pace: Path, found: Findings) -> None:
    for place in (po.VIEWS_DIR, pu.RELEASE_RECORD):
        folder = pace / place
        if not folder.is_dir():
            continue
        try:
            names = sorted(entry.name for entry in os.scandir(folder) if entry.is_file())
        except OSError:
            continue
        for name in names:
            if name.startswith(LEFTOVER_PREFIXES):
                found.add("note", "leftovers", f"{place}/{name} is a leftover work file from a save or an update check.",
                          "It is harmless; someone with delete rights can delete it.", files=[f"{place}/{name}"])


def run(args) -> tuple:
    pace = pace_folder(args.pace)
    found = Findings()
    if not pace.is_dir():
        return {"status": "not-checked", "message": f"{pace} is not a folder here, so nothing was checked."}, 1
    today = dt.datetime.now().astimezone().date()
    check_this_computer(pace, found)
    check_folders(pace, found)
    steps = pr.old_folder_steps(pace)
    folder, people = check_records(pace, found)
    text = read_pace_md(pace, found)
    if text is not None:
        check_pace_md(pace, text, found, people, steps)
    projects = check_projects(pace, found, folder)
    # New only when both folders were read in full and hold nothing: Getting started makes projects, and a project
    # made again beside one that could not be read would be two folders with one id.
    if not steps and not projects and holds_nothing(pace / pr.RECORD_DIR) and holds_nothing(pace / pr.PROJECTS_DIR):
        found.add("note", "new-folder", "This Pace folder looks new: it has no projects and no records yet.",
                  f"Ask the assistant to set up Pace with {GETTING_STARTED}." if GETTING_STARTED in switched_on(text) else
                  f"Switch on {GETTING_STARTED} and ask the assistant to set up Pace with it, as add-ins help describes.")
    if text is not None:
        check_addin_links(pace, found, text)
    check_brand_kit(pace, found)
    check_repos(pace, found, projects)
    check_release(pace, found, args.latest)
    check_assistant_setup(pace, found, today)
    check_leftovers(pace, found)
    found.items.sort(key=lambda item: LEVELS.index(item["level"]))
    counts = found.counts()
    status = "problems" if counts["problem"] else "attention" if counts["warning"] else "healthy"
    said = (f"{plural(counts['problem'], 'problem')}, {plural(counts['warning'], 'warning')} and "
            f"{plural(counts['note'], 'note')}")
    lead = {"healthy": "Nothing needs doing.", "attention": "Something should be fixed soon; see findings.",
            "problems": "Something needs fixing; see findings, problems first."}[status]
    message = (f"Health check of {pace}: {said}. {lead} Nothing was changed. This computer's copy only; no cloud copy "
               "was checked.")
    out = {"status": status, "message": message, "pace": str(pace), "counts": counts, "findings": found.items,
           "checked": found.checked}
    return out, 0 if status == "healthy" else 1


def build_parser() -> argparse.ArgumentParser:
    parser = pr.Parser(prog="pace_check.py", description=__doc__.split("\n\n")[0])
    parser.add_argument("--pace", help="the Pace folder (found by itself when this file is in its Product/Tools/)")
    parser.add_argument("--latest", action="store_true", help="also ask the release repository, with git, which release is newest")
    return parser


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    args, refused = pr.read_command_line(build_parser(), argv)
    if refused:
        pr.print_result(refused)
        return 2
    try:
        out, code = run(args)
    except OSError as error:
        out, code = {"status": "not-checked", "message": f"The check stopped on a file error ({error}); nothing was changed."}, 1
    except Exception as error:  # a check that fails must still say so, as one JSON object
        out, code = {"status": "not-checked", "message": f"The check stopped on an unexpected error "
                     f"({type(error).__name__}: {error}); nothing was changed. Ask whoever supports your Pace setup."}, 1
    pr.print_result(out)
    return code


if __name__ == "__main__":
    sys.exit(main())
