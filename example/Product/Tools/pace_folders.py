#!/usr/bin/env python3
"""Pace folders: number the folders in 1 Projects/, on the owner's yes, so each keeps its place as more are added.

From release 3.16.0 each project folder starts with a number, a full stop and a space: from 01. at the top of
1 Projects/, and from 02. inside a project, whose Documents/ is 01. Documents/. The record tool numbers each new
project itself. This tool numbers the folders a Pace folder already has: each project folder and each project's
Documents/. A folder that already starts with a number keeps it; the rest take the lowest numbers free, in the order a
file browser lists them now, after each Documents/. Only the names change: everything in each folder stays as it is.
Pages and chat show each project's name without its number, and records keep the paths they were saved with, which
the tools still find through the numbered folders.

shorten moves projects over to the layout of release 3.22.0, on the owner's yes: each project's Pace project.md, with
its other pages of Pace's such as Vision.md and contracts, goes to its folder in Project info/, and what is at the top
of its Documents folder moves up into the project's own folder. preview, apply, check and undo work as below, and every
move is listed in Project info/Moves.csv with each item's size and fingerprint.

preview shows each new name and changes nothing. apply renames exactly what the preview showed, on the owner's
go-ahead in their own words: it saves a record of the renames first and reads it back, then renames each folder, the
deepest first, never over a folder already there, and checks it. A folder that cannot be renamed keeps its name, and a
correction of the record says what happened to each. Every command prints one JSON object: "status" is the honest outcome and
"message" says it in plain words.

Standard library only; Python 3.9 or later. Help: Product/Help/projects.md, under Numbered folders.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import re
import stat
import sys
import unicodedata
from pathlib import Path

sys.dont_write_bytecode = True  # keep Product/ free of cache files

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("pace_record_for_folders", HERE / "pace_record.py")
pr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pr)

SUBJECT = "Numbering folders"
BATCH = 300                     # renames one run makes, in whole folders; a larger Pace folder takes more than one run
# Bytes of a run's list of renames, so its record fits in one, and so does a correction naming each folder that kept its
# name, even where Windows' reasons for each are left out to make it fit.
LIST_ROOM = 32 * 1024
MAX_LOOKED_AT = 200_000         # files and folders checked for path length, so a preview stays quick
# Without these, nothing is in place to number: 1 Projects/ is missing, or projects are still under a name from before
# 3.11.0. Anything else that stops a folder being read leaves only that folder, and what is inside it, as it is.
BLOCKING = ("missing-folder", "old-folder-names")
SKIP_FOR = {"unreadable": "it could not be read", "damaged": "its Pace project.md could not be read"}
STOPS_A_RENAME = ("A file open from the folder, OneDrive still syncing it, no right to rename it, or a new path too long "
                  "for Windows can each stop a rename.")
LINK_TAGS = (0xA0000003, 0xA000000C)  # Windows: a junction, a symbolic link
# Letters a file browser sorts with another, which have no accent to take off.
FOLD = str.maketrans({"Æ": "AE", "æ": "ae", "Ø": "O", "ø": "o", "Ł": "L", "ł": "l", "Đ": "D", "đ": "d", "Ð": "D",
                      "ð": "d", "Þ": "Th", "þ": "th", "ß": "ss", "Œ": "OE", "œ": "oe", "Ħ": "H", "ħ": "h", "Ŋ": "N",
                      "ŋ": "n", "Ŧ": "T", "ŧ": "t", "ı": "i", "ĸ": "k", "ŉ": "n"})
# Windows' sort passes over hyphens and apostrophes, so Co-op sorts as Coop and O'Brien as OBrien.
PASSED_OVER = set("-\u2010\u2011'\u2019\u00ad")


class Stop(Exception):
    """Numbering cannot go ahead; the message says why in plain words."""


def plural(count: int, word: str, words: str = "") -> str:
    return f"{count:,} {word if count == 1 else (words or word + 's')}"


def browser_order(name: str) -> list:
    """The order Windows File Explorer lists folders in, near enough: case and accents ignored, hyphens and apostrophes
    passed over, spaces and other punctuation before digits, each run of digits taken as one number, then letters."""
    plain = "".join(char for char in unicodedata.normalize("NFKD", name.translate(FOLD)) if not unicodedata.combining(char))
    order: list = []
    for part in re.split(r"([0-9]+)", plain):  # before passing over hyphens, so 2025-26 stays two numbers
        if re.fullmatch(r"[0-9]+", part):
            order.append((1, int(part)))
        else:
            order += [(2, char.casefold()) if char.isalpha() else (0, char) for char in part if char not in PASSED_OVER]
    return order


def plan_id(renames: list) -> str:
    """One fingerprint for exactly what would be renamed: each folder's place now and its new name."""
    return pr.sha256("".join(f"{rename['from']}\t{rename['to']}\n" for rename in renames).encode("utf-8"))


redirected = pr.redirected


def writable(text: str) -> bool:
    """True when a folder's place can be written in a record as one line of UTF-8 text. A name that is not valid text,
    as Linux or a damaged entry on Windows can hold, cannot be, nor one with a line break, a tab or another control
    character in it, as macOS and Linux allow."""
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return not any(unicodedata.category(char) in ("Cc", "Zl", "Zp") for char in text)


def is_link(path: Path) -> bool:
    """True for a symbolic link, or on Windows a junction, which a walk of the folders must not follow."""
    try:
        st = os.lstat(path)
    except OSError:
        return True
    return stat.S_ISLNK(st.st_mode) or getattr(st, "st_reparse_tag", 0) in LINK_TAGS


def numbers_for(in_project: bool, here: list, waiting: list) -> tuple:
    """A number for each project folder waiting in this folder, as ([(folder, number)], [folders no number is left
    for]): the lowest numbers no folder here starts with, given in the order a file browser lists the folders waiting,
    so they keep their order among themselves. A folder already numbered keeps its number, wherever that falls among
    theirs. Each run gives the lowest numbers then free, so folders that kept their names in an earlier run get the
    numbers planned for them then, unless a folder beside them has been made, removed or renamed since. In a project
    01 is its Documents/."""
    used = {pr.folder_number(name)[0] for name, is_dir in here if is_dir} - {None}
    floor = pr.DOCUMENTS_NUMBER if in_project else 0
    free = [number for number in range(floor + 1, pr.HIGHEST_NUMBER + 1) if number not in used]
    return list(zip(waiting, free)), waiting[len(free):]


def make_plan(pace: Path) -> dict:
    """What would be renamed, whole folder by whole folder, the deepest first; and what stays as it is, with why."""
    projects, issues, unlabelled = pr.scan_projects(pace)
    base = pace / pr.PROJECTS_DIR
    # 1 Projects/ itself unreadable leaves nothing known to number.
    blocked = [issue["message"] for issue in issues if issue.get("type") in BLOCKING or
               issue.get("type") == "unreadable" and issue.get("folder") == pr.PROJECTS_DIR]
    not_all_seen = [issue["message"] for issue in issues if issue.get("type") in ("too-many-folders", "too-deep")]
    skipped: list = []
    unusable = set()
    for issue in issues:
        if issue.get("type") in SKIP_FOR and issue.get("folder"):
            unusable.add(issue["folder"])
            skipped.append(f"{issue['folder']}/ keeps its name, and so does everything in it, as {SKIP_FOR[issue['type']]}")
    try:
        inside = os.path.normcase(os.path.realpath(base)) + os.sep
    except OSError:
        inside = None
    every = {entry["folder"] for entry in projects}
    by_folder = {pace / entry["folder"]: entry for entry in projects if entry["folder_found"]}
    folders, left, behind, unwritable = set(), set(), {}, []
    for entry in sorted(projects, key=lambda entry: entry["folder"]):  # each folder before those inside it
        where = entry["folder"]
        folder = pace / where
        around = [parent.as_posix() for parent in Path(where).parents if parent.parts[1:]]
        if where in unusable or any(parent in unusable or parent in left for parent in around):
            continue  # said once, for the folder around it
        if any(pr.is_archive_dir(part) for part in Path(where).parts):
            left.add(where)  # a closed project: nothing in an archive moves again
            continue
        if not entry["folder_found"]:
            left.add(where)
            skipped.append(f"project {entry['id']} keeps its pages in {entry['info']}/ as they are, as its folder in "
                           f"{pr.PROJECTS_DIR}/ was not found: relink preview shows the folders it could be")
            continue
        if entry["layout"] == "info" and entry["found"] != "same":
            left.add(where)
            skipped.append(f"{where}/ keeps its name, and so does everything in it, as it was found by its "
                           f"{'number' if entry['found'] == 'number' else 'name'}, not under the name of its folder in "
                           f"{pr.INFO_DIR}/: join them up with relink first")
            continue
        if not writable(where):
            left.add(where)
            shown = repr(where)[1:-1]  # with each character a record cannot hold written out, such as \r or \udce9
            unwritable.append(shown)
            skipped.append(f"{shown}/ keeps its name, and so does everything in it, as its name is not valid text or holds a "
                           "line break or another control character, so a record could not name it; rename it first")
            continue
        if redirected(pace, folder):
            left.add(where)
            try:
                real = os.path.normcase(os.path.realpath(folder))
            except OSError:
                real = ""
            if inside and real.startswith(inside):
                skipped.append(f"{where}/ is reached through a link or junction to a folder in {pr.PROJECTS_DIR}/, which "
                               "is numbered where it really is; once it is, the link no longer leads there, so make the "
                               "link again afterwards")
            else:
                skipped.append(f"{where}/ keeps its name, and so does everything in it, as it is reached through a link "
                               "or junction to a folder outside the Pace folder")
            continue
        # A project inside a folder that is not one, such as a repository checkout or a copy of a Pace folder, is not
        # one of the owner's own project folders, so it is left as it is.
        between = [parent for parent in around if parent not in every]
        if between:
            behind.setdefault(between[-1], []).append(where)
            continue
        folders.add(folder)
    for outer, inside_it in sorted(behind.items()):
        one = len(inside_it) == 1
        skipped.append(f"{plural(len(inside_it), 'project')} inside {outer}/ {'keeps its name' if one else 'keep their names'}, "
                       f"as {outer}/ has no Pace project.md: it may be a repository checkout or a copy of a Pace folder, "
                       "and the health check says what to do")
    levels: dict = {}
    for folder in folders:
        levels.setdefault(folder.parent, []).append(folder)
        levels.setdefault(folder, [])
    groups, kept, clashes, held, full = [], [], [], [], []
    for level in sorted(levels, key=lambda path: pr.rel(pace, path)):
        where = pr.rel(pace, level)
        if where in unusable or (level != base and level not in folders):
            continue
        try:
            with os.scandir(level) as entries:
                here = [(entry.name, entry.is_dir()) for entry in entries]
        except OSError as error:
            skipped.append(f"what is in {where}/ keeps its names, as it could not be listed ({error.strerror or error})")
            continue
        dirs = [name for name, is_dir in here if is_dir]
        in_project = level in folders
        entry_here = by_folder.get(level)
        renames = []
        # The numbers the folders in the matching place in Project info/ start with are taken too, so both sides keep
        # one name.
        if level == base:
            info_here = pace / pr.INFO_DIR
        elif entry_here is not None:
            info_here = pr.info_level(pace, entry_here)
        else:
            info_here = None
        mirror = [(pr.numbered_name(number, "-"), True) for number in sorted(pr.numbers_in(info_here))] if info_here else []
        if in_project and entry_here is not None and entry_here["layout"] == "inside":
            documents = sorted(name for name in dirs if pr.is_working_dir(name))
            if len(documents) > 1:
                clashes.append(f"{where}/ has more than one Documents folder ({', '.join(name + '/' for name in documents)}), "
                               "so they keep their names; the health check says what to do")
            elif documents and pr.folder_number(documents[0])[0] is None and redirected(pace, level / documents[0]):
                skipped.append(f"{where}/{documents[0]}/ keeps its name, as it is reached through a link or junction")
            elif documents and pr.folder_number(documents[0])[0] is None:
                others = [name for name in dirs if pr.folder_number(name)[0] == pr.DOCUMENTS_NUMBER]
                if others:
                    clashes.append(f"{where}/{documents[0]}/ becomes {pr.numbered_name(pr.DOCUMENTS_NUMBER, documents[0])}/, "
                                   f"which {', '.join(name + '/' for name in others)} beside it starts with too")
                renames.append((documents[0], pr.numbered_name(pr.DOCUMENTS_NUMBER, documents[0])))
        waiting = []
        for folder in sorted(levels[level], key=lambda folder: (browser_order(folder.name), folder.name)):
            if pr.folder_number(folder.name)[0] is not None:
                kept.append(f"{pr.rel(pace, folder)}/, shown as {pr.plain_name(folder.name)}")
                continue
            same = [name for name in dirs if name != folder.name and
                    pr.name_key(pr.plain_name(name)) == pr.name_key(folder.name)]
            if same:
                clashes.append(f"{pr.rel(pace, folder)}/ keeps its name, as {', '.join(name + '/' for name in same)} beside "
                               "it has the same name once numbered, and a record naming one could find the other; rename "
                               "one of them first")
                held.append(pr.rel(pace, folder))
                continue
            waiting.append(folder)
        given, none_left = numbers_for(in_project, here + mirror, waiting)
        for folder in none_left:
            clashes.append(f"{pr.rel(pace, folder)}/ keeps its name, as every number from 01 to {pr.HIGHEST_NUMBER} is "
                           f"taken in {where}/")
            held.append(pr.rel(pace, folder))
            full.append(pr.rel(pace, folder))
        renames += [(folder.name, pr.numbered_name(number, folder.name)) for folder, number in given]
        group = []
        for old, new in renames:
            if os.path.lexists(level / new):
                clashes.append(f"{where}/{new}/ is already there, so {where}/{old}/ keeps its name")
                held.append(f"{where}/{old}")
                continue
            # A project laid out with Project info/ has its folder there renamed in the same plan, so both keep one name.
            entry_of = by_folder.get(level / old)
            info_old = pace / entry_of["info"] if entry_of is not None and entry_of["layout"] == "info" else None
            if info_old is not None and os.path.lexists(info_old.parent / new):
                clashes.append(f"{pr.rel(pace, info_old.parent / new)}/ is already there, so {where}/{old}/ keeps its name")
                held.append(f"{where}/{old}")
                continue
            group.append({"from": pr.rel(pace, level / old), "to": new})
            if info_old is not None:
                group.append({"from": pr.rel(pace, info_old), "to": new})
        if group:
            groups.append({"level": where, "depth": len(level.relative_to(pace).parts), "renames": group})
    groups.sort(key=lambda group: (-group["depth"], group["level"]))
    batch, more, room = [], 0, 0
    for group in groups:
        size = len(rename_lines(group["renames"]).encode("utf-8"))
        if batch and (len(batch) + len(group["renames"]) > BATCH or room + size > LIST_ROOM):
            more += len(group["renames"])
            continue
        batch += group["renames"]
        room += size
    # held: what keeps its name until the owner sorts it out, which the health check names; full: those of them held
    # because every number is taken where they are; unwritable: those whose names a record cannot hold.
    return {"renames": batch, "more": more, "kept": sorted(kept), "clashes": clashes,
            "held": sorted(held + unwritable), "full": sorted(full), "unwritable": sorted(unwritable), "skipped": skipped,
            "not_all_seen": not_all_seen, "blocked": blocked, "not_projects": unlabelled, "projects": len(projects)}


def too_long(pace: Path, renames: list) -> tuple:
    """Files whose full path would pass a limit only once the folders around them are numbered, counting the Pace
    folder's own place as at least a typical OneDrive one: (those past Windows' usual limit, past which Office and other
    Windows tools stop; those past only Excel's; whether every file was looked at)."""
    if not renames:
        return [], [], True
    try:
        root = max(len(str(pace.resolve())) + 1, pr.TYPICAL_ROOT)
    except OSError:
        root = pr.TYPICAL_ROOT
    growth = {Path(rename["from"]): len(rename["to"]) - len(Path(rename["from"]).name) for rename in renames}
    extra_of: dict = {}
    windows, excel, looked = [], [], 0
    for current, dirs, files in os.walk(pace / pr.PROJECTS_DIR):
        dirs[:] = sorted(name for name in dirs if not is_link(Path(current) / name))  # nor junctions, on Windows
        where = Path(current).relative_to(pace)
        extra = extra_of.get(where.parent, 0) + growth.get(where, 0)
        extra_of[where] = extra
        looked += 1 + len(files)
        if looked > MAX_LOOKED_AT:
            return windows, excel, False
        if not extra:
            continue
        for name in sorted(files):
            now = root + len(str(where / name))
            if now < pr.WINDOWS_PATH_LIMIT <= now + extra:
                windows.append((where / name).as_posix())
            elif now <= pr.EXCEL_PATH_LIMIT < now + extra:
                excel.append((where / name).as_posix())
    return windows, excel, True


def rename_lines(renames: list) -> str:
    return "".join(f"{rename['from']}/ -> {rename['to']}/\n" for rename in renames)


def record_text(renames: list) -> str:
    parts = [f"On the owner's yes, Pace's folders tool numbers these {plural(len(renames), 'folder')} in "
             f"{pr.PROJECTS_DIR}/, with the folder of the same name in {pr.INFO_DIR}/ of each project that has one, so each "
             "keeps its place as more are added. Only their names change: everything in "
             "each folder stays as it is. Records keep the paths they were saved with, and Pace's tools still find each "
             "file through the numbered folders. A folder that cannot be renamed keeps its name, and a correction of "
             "this record then says what happened to each.",
             rename_lines(renames).rstrip("\n")]
    return "\n\n".join(parts)


def outcome_text(planned: int, outcomes: list, reasons: bool = True) -> str:
    """The correction's text, which becomes the record's current account: what happened to each folder it lists, from
    (rename, outcome, why) for each. Without reasons, for when Windows' own words would make it too long for a record,
    it names each folder that kept its name or was not checked, and says the rest were renamed and checked."""
    done = [rename for rename, outcome, _ in outcomes if outcome == "renamed"]
    unchecked = [(rename, why) for rename, outcome, why in outcomes if outcome == "unchecked"]
    failed = [(rename, why) for rename, outcome, why in outcomes if outcome == "not-renamed"]

    def were(count: int) -> str:
        return f"{count or 'none'} {'was' if count < 2 else 'were'}"

    said = [f"{were(len(done))} renamed and checked"]
    if unchecked:
        said.append(f"{were(len(unchecked))} renamed but not checked afterwards")
    if failed:
        said.append(f"{len(failed)} kept {'its name' if len(failed) == 1 else 'their names'}, for a later run to number")
    parts = [f"Of the {plural(planned, 'folder')} this numbering set out to rename, " +
             (", ".join(said[:-1]) + ", and " + said[-1] if len(said) > 1 else said[0]) + "."]
    if failed:
        lines = [why if reasons else f"{rename['from']}/" for rename, why in failed]
        parts.append(f"{'Kept its name' if len(failed) == 1 else 'Kept their names'}:\n" + "\n".join(lines) + "\n" +
                     ("" if reasons else "The reasons Windows gave were too long to keep in this record. ") + STOPS_A_RENAME)
    if unchecked:
        lines = [why if reasons else f"{rename['from']}/ -> {rename['to']}/" for rename, why in unchecked]
        parts.append("Renamed, but not checked afterwards; look at each by hand:\n" + "\n".join(lines))
    if done and reasons:
        parts.append("Renamed and checked:\n" + rename_lines(done).rstrip("\n"))
    elif done:
        parts.append("Every other folder that record lists was renamed and checked.")
    return "\n\n".join(parts)


def rename_one(pace: Path, rename: dict) -> tuple:
    """Rename one folder in place, never over another: ("renamed", ""), or ("not-renamed" or "unchecked", why)."""
    source = pace / rename["from"]
    target = source.parent / rename["to"]
    try:
        if not source.is_dir() or redirected(pace, source):
            return "not-renamed", f"{rename['from']}/: no longer there as it was"
        if os.path.lexists(target):
            return "not-renamed", f"{rename['from']}/: {rename['to']}/ is already there"
        pr.rename_no_replace(source, target)
    except FileExistsError:
        return "not-renamed", f"{rename['from']}/: {rename['to']}/ is already there"
    except OSError as error:
        return "not-renamed", f"{rename['from']}/: could not be renamed ({error.strerror or type(error).__name__})"
    try:
        if not target.is_dir() or os.path.lexists(source) and not pr.same_folder(source, target):
            return "unchecked", f"{rename['from']}/ -> {rename['to']}/: renamed, but did not read back as it should"
    except OSError as error:
        return "unchecked", f"{rename['from']}/ -> {rename['to']}/: renamed, but could not be checked ({error.strerror or error})"
    return "renamed", ""


def save(fields: dict, text: str, pace: Path) -> tuple:
    """Save one record and read it back: (the save's result, or None, and "" or why it was not saved)."""
    data = pr.render(fields, text, pr.RECORD_ORDER)
    problems = pr.record_problems(fields, text, fields["request"][0]) + pr.read_back_problems(data, fields, text)
    if len(data) > pr.MAX_RECORD_BYTES:
        problems.append(f"it would be {len(data):,} bytes, more than a record may be ({pr.MAX_RECORD_BYTES:,})")
    if problems:
        return None, "; ".join(problems)
    options = argparse.Namespace(not_a_duplicate=True, allow_unknown_project=True, pace_path=pace)
    saved, _ = pr.save_record(pace, options, dict(fields), text)
    return saved, "" if saved.get("status") == "saved" else saved.get("message", "not saved")


def new_fields(origin: str, by: str, words: str = "", corrects: str = "") -> dict:
    request = pr.make_request(pr.NO_PROJECT)
    fields = {"format": [pr.RECORD_FORMAT], "request": [request], "created": [pr.local_text(pr.request_time(request))],
              "project": [pr.NO_PROJECT], "kind": ["note"], "subject": [SUBJECT], "from": [origin]}
    if words:
        fields["words"] = [words]
    if corrects:
        fields["corrects"] = [corrects]
    fields["by"] = [by]
    return fields


def preview(args) -> tuple:
    pace = pr.pace_folder(args.pace)
    plan = make_plan(pace)
    renames = plan["renames"]
    details = {"kept": plan["kept"], "clashes": plan["clashes"], "skipped": plan["skipped"],
               "not_all_seen": plan["not_all_seen"], "not_projects": plan["not_projects"]}
    if plan["blocked"]:
        return pr.result("not-ready", "No folder can be numbered until this is sorted out: " + " ".join(plan["blocked"]) +
                         " Run the health check, which says what to do. Nothing was renamed.", False,
                         problems=plan["blocked"], **details)
    left = [f"{'; '.join(plan[key])}." for key in ("clashes", "skipped") if plan[key]]
    if plan["not_all_seen"]:
        left.append("Not every folder was looked into, so any project inside these keeps its name: " +
                    " ".join(plan["not_all_seen"]))
    left = [part[0].upper() + part[1:] for part in left]
    if not renames:
        return pr.result("nothing-to-number", f"Nothing to number: every project folder in {pr.PROJECTS_DIR}/ that can be "
                         "numbered, and every project's Documents/, already has its number. Nothing was renamed." +
                         "".join(" " + part for part in left), True, renames=[], **details)
    past_windows, long_paths, every_file = too_long(pace, renames)
    said = [f"Numbering would rename {plural(len(renames), 'folder')} in {pr.PROJECTS_DIR}/, keeping everything in "
            "each: " + "; ".join(f"{rename['from']}/ to {rename['to']}/" for rename in renames[:20]) +
            (f"; and {plural(len(renames) - 20, 'more')}" if len(renames) > 20 else "") + "."]
    if plan["kept"]:
        one = len(plan["kept"]) == 1
        said.append(f"{plural(len(plan['kept']), 'project folder')} already {'starts' if one else 'start'} with a number "
                    f"and {'keeps it' if one else 'keep them'}: {'; '.join(plan['kept'][:10])}"
                    f"{' and more' if len(plan['kept']) > 10 else ''}.")
    plain = [name for name in plan["not_projects"] if pr.folder_number(Path(name).name)[0] is None]
    if plain:
        said.append("Not numbered, as they are not projects, and so listed after the numbered folders: "
                    f"{', '.join(name + '/' for name in plain[:10])}{' and more' if len(plain) > 10 else ''}.")
    said += left
    if plan["more"]:
        said.append(f"{plural(plan['more'], 'more folder')} can be numbered by a later run.")
    if past_windows:
        one = len(past_windows) == 1
        said.append(f"{plural(len(past_windows), 'file')} would have a path of {pr.WINDOWS_PATH_LIMIT} characters or more "
                    f"once numbered, where Office and other Windows tools cannot open {'it' if one else 'them'}: "
                    f"{'; '.join(past_windows[:5])}{' and more' if len(past_windows) > 5 else ''}. Shorten a folder or "
                    "file name on the way first, or ask the owner.")
    if long_paths:
        said.append(f"{plural(len(long_paths), 'file')} would have a path longer than Excel's {pr.EXCEL_PATH_LIMIT}-character "
                    f"limit once numbered, so Excel could not open {'it' if len(long_paths) == 1 else 'them'}: "
                    f"{'; '.join(long_paths[:5])}{' and more' if len(long_paths) > 5 else ''}. Shorten a folder or file "
                    "name on the way first, or ask the owner.")
    if not every_file:
        said.append(f"Only the first {MAX_LOOKED_AT:,} files and folders were checked for path length.")
    said.append("Anything that finds a file in these folders by its path stops finding it: links between Excel workbooks "
                "in different folders, Power Query and Power BI file sources, shortcuts and pinned folders. Records and "
                "Pace's tools still find their files. Close any file open from these folders and let OneDrive finish "
                "syncing first. Nothing was renamed. To number them, show the owner this and, on their yes in their own "
                "words, run apply with this plan and their words.")
    return pr.result("ready", " ".join(said), True, plan=plan_id(renames), renames=renames, more=plan["more"],
                     too_long_after=long_paths[:50], past_windows_limit_after=past_windows[:50],
                     every_file_checked=every_file, **details)


def apply(args) -> tuple:
    pace = pr.pace_folder(args.pace)
    words, by = pr.tidy_value(args.go_ahead or ""), pr.tidy_value(args.by or "")
    if not words:
        return pr.result("not-numbered", "The owner's go-ahead in their own words is needed, given after they have seen the "
                         "preview. Nothing was renamed.", False)
    if not by:
        return pr.result("not-numbered", "Say who is numbering the folders with --by, such as \"Claude Code\". Nothing was "
                         "renamed.", False)
    plan = make_plan(pace)
    if plan["blocked"]:
        return pr.result("not-numbered", "Nothing was renamed: " + " ".join(plan["blocked"]) + " Run the health check, which "
                         "says what to do.", False, problems=plan["blocked"])
    renames = plan["renames"]
    if not renames:
        return pr.result("nothing-to-number", "Nothing was renamed: every folder that can be numbered already has its "
                         "number. Preview again.", False)
    if args.plan != plan_id(renames):
        return pr.result("plan-changed", "Nothing was renamed: what would be renamed is not what that preview showed, for "
                         "example because a project was made or a folder renamed since. Preview again and show the owner "
                         "the new plan.", False, plan=plan_id(renames))
    # The record of the renames is saved, and read back, before any folder is renamed, so every folder renamed is
    # listed, whatever stops it part-way.
    saved, problem = save(new_fields("owner", by, words=words), record_text(renames), pace)
    if problem:
        # A run's list of renames is kept small enough for its record, so a record too large means long words.
        why = f"{problem}; give the owner's go-ahead in fewer words" if "more than a record may be" in problem else problem
        placed = bool(saved) and saved.get("status") == "placed-not-confirmed"
        return pr.result("not-numbered", f"Nothing was renamed: the record of the renames could not be saved ({why})." +
                         (f" {saved.get('file')} may hold it although nothing was renamed, so tell the owner not to rely on "
                          "it." if placed else ""), False, record=saved.get("request") if placed else None)
    outcomes = []
    for rename in renames:
        # One that cannot be renamed keeps its name; the deepest are first, so the rest are still where the plan says.
        outcomes.append((rename, *rename_one(pace, rename)))
    done = [rename for rename, outcome, _ in outcomes if outcome == "renamed"]
    unchecked = [why for _, outcome, why in outcomes if outcome == "unchecked"]
    failed = [why for _, outcome, why in outcomes if outcome == "not-renamed"]
    counts = {"renamed": len(done), "planned": len(renames), "more": plan["more"], "record": saved.get("request"),
              "file": saved.get("file"), "renames": done, "not_checked": unchecked, "not_renamed": failed}
    told = f"The record of the renames was saved and read back first: {saved.get('file')}."
    if unchecked or failed:
        # The record listed every folder as being numbered, so a correction says what happened to each.
        fields = new_fields("agent", by, corrects=saved.get("request"))
        text = outcome_text(len(renames), outcomes)
        if len(pr.render(fields, text, pr.RECORD_ORDER)) > pr.MAX_RECORD_BYTES:
            text = outcome_text(len(renames), outcomes, reasons=False)
        correction, problem = save(fields, text, pace)
        counts["correction"] = correction.get("request") if correction and not problem else None
        told += (f" A correction saying what happened to each folder was saved and read back: {correction.get('file')}."
                 if counts["correction"] else f" A correction saying what happened to each folder could not be saved "
                 f"({problem}): tell the owner what happened to each, as renames, not_checked and not_renamed list.")
        if done:
            said = [f"{plural(len(done), 'folder was', 'folders were')} numbered, each checked"]
        else:
            said = ["No folder was both renamed and checked" if unchecked else "Nothing was renamed"]

        def first(lines: list) -> str:
            return lines[0] + (f"; and {len(lines) - 1} more" if len(lines) > 1 else "")

        if unchecked:
            said.append(f"{plural(len(unchecked), 'folder was', 'folders were')} renamed but not checked afterwards, so "
                        f"look at {'it' if len(unchecked) == 1 else 'each'} by hand: {first(unchecked)}")
        if failed:
            said.append(f"{plural(len(failed), 'folder')} kept {'its name' if len(failed) == 1 else 'their names'}: "
                        f"{first(failed)}")
        after = (f" {STOPS_A_RENAME} Close any file open from the folders that kept their names, let OneDrive finish "
                 "syncing, then preview again." if failed else " Then preview again.")
        status = "partly-numbered" if done or unchecked else "not-numbered"
        return pr.result(status, "; ".join(said) + f". {told}{after}", False, **counts)
    more = f" {plural(plan['more'], 'more folder')} can be numbered by another run: preview again." if plan["more"] else ""
    return pr.result("numbered", f"{plural(len(done), 'folder was', 'folders were')} numbered, each checked, with everything "
                     f"in it as it was. {told}{more} {pr.CLOUD_NOTE}", True, **counts)


# ---------------------------------------------------------------- shorten: moving over to release 3.22.0

SHORTEN_SUBJECT = "Moving project folders over to release 3.22.0"
BIG_FILE = 200 * 1024 * 1024  # a file larger than this is checked by its size, not its fingerprint, so a run stays quick
CONTRACT_PAGE = re.compile(r"contract", re.I)
LINK_SUFFIXES = {".md", ".txt", ".py", ".ps1", ".bat", ".cmd", ".json", ".csv", ".yml", ".yaml", ".html", ".htm", ".xml",
                 ".ini", ".cfg", ".toml", ".sql", ".sh", ".m", ".r"}
MAX_LINK_FILE = 2 * 1024 * 1024  # text files larger than this are not looked into for links


def tree_digest(path: Path) -> tuple:
    """(size, fingerprint, files over BIG_FILE) of a file, or of a folder from the names, sizes and fingerprints of the
    files in it, so one value checks everything a move took. A file over BIG_FILE counts by its size."""
    if path.is_file():
        size = path.stat().st_size
        if size > BIG_FILE:
            return size, "", 1
        return size, pr.sha256(path.read_bytes()), 0
    lines, total, big = [], 0, 0
    for current, dirs, files in os.walk(path):
        dirs.sort()
        for name in sorted(files):
            file = Path(current) / name
            size = file.stat().st_size
            total += size
            inside = file.relative_to(path).as_posix()
            if size > BIG_FILE:
                big += 1
                lines.append(f"{inside}\t{size}\t-\n")
            else:
                lines.append(f"{inside}\t{size}\t{pr.sha256(file.read_bytes())}\n")
    return total, pr.sha256("".join(lines).encode("utf-8")), big


def shorten_plan(pace: Path, add_pages=(), leave_pages=()) -> dict:
    """What moving over to 3.22.0 would move, project by project: for each project not moved over yet, outside an
    archive, its Pace project.md, a Vision.md and its contract pages into its folder in Project info/, and everything else
    at the top of its Documents folder up into the project's own folder, its archive into the archive already there; then
    the emptied Documents folder is removed. Nothing is moved over a file or folder already there."""
    projects, issues, unlabelled = pr.scan_projects(pace)
    blocked = [issue["message"] for issue in issues if issue.get("type") in BLOCKING + ("duplicate-id",) or
               issue.get("type") == "unreadable" and issue.get("folder") == pr.PROJECTS_DIR]
    base = pace / pr.PROJECTS_DIR
    every = {entry["folder"] for entry in projects}
    add = {Path(page).as_posix().strip("/") for page in add_pages}
    leave = {Path(page).as_posix().strip("/") for page in leave_pages}
    moving, skipped = {}, []
    for entry in sorted(projects, key=lambda entry: Path(entry["folder"]).parts):
        if not entry["folder_found"]:
            continue
        if entry["layout"] != "inside" and pr.working_dir(pace / entry["folder"]) == pace / entry["folder"]:
            continue  # moved over, with no Documents folder left from a move that stopped part-way
        where = entry["folder"]
        if any(pr.is_archive_dir(part) for part in Path(where).parts):
            continue  # a closed project: nothing in an archive moves again
        if pr.outside_numbering(pace, entry, every):
            skipped.append(f"{where}/ stays as it is, as it is reached through a link or junction, or sits inside a folder "
                           "that is not a project")
            continue
        if not writable(where):
            skipped.append(f"{repr(where)[1:-1]}/ stays as it is, as a record could not name it; rename it first")
            continue
        moving[where] = entry
    steps, clashes, pages, lifts, merges, numbered = [], [], 0, 0, 0, []
    for where, entry in moving.items():
        folder = pace / where
        above = pr.rel(pace, folder.parent)
        holder = [other for other in projects if other["folder"] == above and other["folder_found"]]
        if entry["layout"] == "info":
            info = pace / entry["info"]  # already moved over: only what its Documents folder still holds moves
        elif folder.parent == base:
            info = pace / pr.INFO_DIR / folder.name
        elif holder and holder[0]["layout"] == "info":
            info = pace / holder[0]["info"] / folder.name
        else:
            info = pr.info_mirror(pace, folder)
        if entry["layout"] == "inside" and os.path.lexists(info / pr.PROJECT_FILE):
            clashes.append(f"{where}/ stays as it is, as {pr.rel(pace, info)}/{pr.PROJECT_FILE} is already there")
            continue
        documents = pr.working_dir(folder)
        items = ([{"what": "page", "from": pr.rel(pace, folder / pr.PROJECT_FILE), "to": pr.rel(pace, info / pr.PROJECT_FILE)}]
                 if entry["layout"] == "inside" else [])
        names = []
        if documents != folder:
            try:
                with os.scandir(documents) as listing:
                    names = sorted((item.name, item.is_dir()) for item in listing)
            except OSError as error:
                clashes.append(f"{pr.rel(pace, documents)}/ stays as it is, as it could not be listed ({error.strerror or error})")
                names = None
        if names is None:
            continue
        lifted_names = []
        for name, is_dir in names:
            path = documents / name
            here = pr.rel(pace, path)
            if here in add or (not is_dir and here not in leave and (
                    pr.name_key(name) == pr.name_key(pr.VISION_FILE) or
                    name.lower().endswith(".md") and CONTRACT_PAGE.search(name))):
                if os.path.lexists(info / name):
                    clashes.append(f"{here} stays with the owner's files, as {pr.rel(pace, info / name)} is already there")
                    lifted_names.append((name, is_dir))
                    continue
                items.append({"what": "page", "from": here, "to": pr.rel(pace, info / name)})
                continue
            if is_dir and pr.name_key(name) == pr.name_key(pr.CONTRACTS_DIR):
                try:
                    with os.scandir(path) as listing:
                        inside = sorted((item.name, item.is_file()) for item in listing)
                except OSError:
                    inside = []
                for inner, is_file in inside:
                    inner_rel = pr.rel(pace, path / inner)
                    if is_file and (inner.lower().endswith(".md") or inner_rel in add) and inner_rel not in leave:
                        if os.path.lexists(info / pr.CONTRACTS_DIR / inner):
                            clashes.append(f"{inner_rel} stays with the owner's files, as "
                                           f"{pr.rel(pace, info / pr.CONTRACTS_DIR / inner)} is already there")
                            continue
                        items.append({"what": "page", "from": inner_rel,
                                      "to": pr.rel(pace, info / pr.CONTRACTS_DIR / inner)})
                lifted_names.append((name, is_dir))
                continue
            lifted_names.append((name, is_dir))
        for page in sorted(add):  # a page named further in than the top of Documents/
            if page.startswith(pr.rel(pace, documents) + "/") and page not in {item["from"] for item in items} and (
                    pace / page).is_file():
                items.append({"what": "page", "from": page, "to": pr.rel(pace, info / Path(page).name)})
        top_archives = []
        try:
            with os.scandir(folder) as listing:
                top_archives = sorted(item.name for item in listing if item.is_dir() and pr.is_archive_dir(item.name)
                                      and not pr.is_working_dir(item.name))
        except OSError:
            pass
        moved_pages = {item["from"] for item in items}
        emptied = []  # a Documents folder's archive whose items join the archive beside it
        for name, is_dir in lifted_names:
            path = documents / name
            if is_dir and pr.is_archive_dir(name) and len(top_archives) == 1:
                target_archive = folder / top_archives[0]
                try:
                    with os.scandir(path) as listing:
                        inside = sorted(item.name for item in listing)
                except OSError as error:
                    clashes.append(f"{pr.rel(pace, path)}/ stays where it is, as it could not be listed ({error.strerror or error})")
                    continue
                for inner in inside:
                    if os.path.lexists(target_archive / inner):
                        clashes.append(f"{pr.rel(pace, path / inner)} stays where it is, as "
                                       f"{pr.rel(pace, target_archive / inner)} is already there")
                        continue
                    items.append({"what": "merge", "from": pr.rel(pace, path / inner),
                                  "to": pr.rel(pace, target_archive / inner)})
                    merges += 1
                emptied.append(pr.rel(pace, path))
                continue
            if is_dir and pr.is_archive_dir(name) and len(top_archives) > 1:
                clashes.append(f"{pr.rel(pace, path)}/ stays where it is, as {where}/ has {len(top_archives)} archives")
                continue
            target = folder / name
            if os.path.lexists(target):
                clashes.append(f"{pr.rel(pace, path)} stays where it is, as {pr.rel(pace, target)} is already there")
                continue
            if is_dir and pr.folder_number(name)[0] is not None:
                numbered.append(pr.rel(pace, target))
            items.append({"what": "lift", "from": pr.rel(pace, path), "to": pr.rel(pace, target)})
            lifts += 1
        pages += sum(1 for item in items if item["what"] == "page")
        steps.append({"unit": where, "id": entry["id"], "info": pr.rel(pace, info), "items": items,
                      "documents": pr.rel(pace, documents) if documents != folder else "", "emptied": emptied})
    lines = "".join(f"{item['from']}\t{item['to']}\n" for step in steps for item in step["items"])
    return {"steps": steps, "plan": pr.sha256(lines.encode("utf-8")) if steps else "", "pages": pages, "lifts": lifts,
            "merges": merges, "clashes": clashes, "skipped": skipped, "blocked": blocked, "numbered": numbered,
            "projects": len(projects)}


def shorten_preview(args) -> tuple:
    pace = pr.pace_folder(args.pace)
    plan = shorten_plan(pace, args.page or (), args.leave_page or ())
    if plan["blocked"]:
        return pr.result("not-ready", "Nothing can be moved over until this is sorted out: " + " ".join(plan["blocked"]) +
                         " Run the health check, which says what to do. Nothing was moved.", False, problems=plan["blocked"])
    if not plan["steps"]:
        return pr.result("nothing-to-move", "Nothing to move over: every project outside an archive already keeps its "
                         f"files in its own folder and its {pr.PROJECT_FILE} in {pr.INFO_DIR}/. Nothing was moved." +
                         "".join(f" {line[0].upper() + line[1:]}." for line in plan["clashes"] + plan["skipped"]), True,
                         steps=[])
    page_list = [item["from"] for step in plan["steps"] for item in step["items"]
                 if item["what"] == "page" and Path(item["from"]).name != pr.PROJECT_FILE]
    said = [f"Moving over would change {plural(len(plan['steps']), 'project')}: each one's {pr.PROJECT_FILE} goes to its "
            f"folder in {pr.INFO_DIR}/ ({plural(len(plan['steps']), 'file')}), with {plural(len(page_list), 'other page')} "
            f"of Pace's, such as Vision.md and contracts; {plural(plan['lifts'], 'item')} at the top of a Documents folder "
            f"move up into the project's own folder, a folder moving whole; {plural(plan['merges'], 'item')} of a Documents "
            "archive join the archive already beside it; and each emptied Documents folder is removed."]
    if page_list:
        said.append(f"The pages proposed for {pr.INFO_DIR}/, besides each {pr.PROJECT_FILE}: {'; '.join(page_list[:30])}"
                    f"{' and more' if len(page_list) > 30 else ''}. Show the owner this list: a page they want kept with "
                    "their files is left out with --leave-page, and one more is added with --page.")
    if plan["numbered"]:
        said.append(f"{plural(len(plan['numbered']), 'numbered folder')} would arrive in a project's folder, where it reads "
                    f"as not a project yet until the owner says what it is: {listed(plan['numbered'], 5)}.")
    if plan["clashes"] or plan["skipped"]:
        said.append("Left as they are: " + "; ".join(plan["clashes"] + plan["skipped"]) + ".")
    said.append(f"Every move is listed in {pr.INFO_DIR}/{pr.MOVES_FILE} with each item's size and fingerprint, so records' "
                "paths are followed and shorten undo can put each one back and check it. Records are never changed. "
                "Close every file open from 1 Projects/ and let OneDrive finish syncing first. Nothing was moved. To move "
                "them, show the owner this and, on their yes in their own words, run shorten apply with this plan and "
                "their words.")
    return pr.result("ready", " ".join(said), True, plan=plan["plan"], projects=len(plan["steps"]),
                     pages=page_list, lifts=plan["lifts"], merges=plan["merges"], clashes=plan["clashes"],
                     skipped=plan["skipped"], numbered=plan["numbered"],
                     steps=[{"unit": step["unit"], "info": step["info"], "moves": len(step["items"])} for step in plan["steps"]])


def listed(names, limit: int = 8) -> str:
    names = list(names)
    return ", ".join(names[:limit]) + (f" and {len(names) - limit} more" if len(names) > limit else "")


def shorten_fields(origin: str, by: str, words: str = "", corrects: str = "", request: str = "") -> dict:
    request = request or pr.make_request(pr.NO_PROJECT)
    fields = {"format": [pr.RECORD_FORMAT], "request": [request], "created": [pr.local_text(pr.request_time(request))],
              "project": [pr.NO_PROJECT], "kind": ["note"], "subject": [SHORTEN_SUBJECT], "from": [origin]}
    if words:
        fields["words"] = [words]
    if corrects:
        fields["corrects"] = [corrects]
    fields["by"] = [by]
    return fields


READ_ONLY = "read-only"


def remove_folder(folder: Path) -> str:
    """Remove an empty folder. Windows will not remove a folder marked read-only, as OneDrive marks most of its
    folders, so there the mark is taken off first, and put back if the folder still cannot be removed. Returns
    READ_ONLY when the folder had the mark, so an undo can put it back, and "" otherwise."""
    try:
        folder.rmdir()
        return ""
    except PermissionError:
        try:
            marked = os.name == "nt" and bool(os.stat(folder).st_file_attributes & stat.FILE_ATTRIBUTE_READONLY)
        except (OSError, AttributeError):
            marked = False
        if not marked:
            raise
    os.chmod(folder, stat.S_IWRITE)
    try:
        folder.rmdir()
    except OSError:
        try:
            os.chmod(folder, stat.S_IREAD)
        except OSError:
            pass
        raise
    return READ_ONLY


def mark_read_only(folder: Path) -> None:
    """Put back the read-only mark a folder had when shorten removed it, on Windows only."""
    if os.name == "nt":
        try:
            os.chmod(folder, stat.S_IREAD)
        except OSError:
            pass


def removed_flag(kind: str, mark: str) -> str:
    return f"{kind}; {mark}" if mark else kind


def holds_anything(folder: Path) -> bool:
    """Whether a folder holds any file or folder, closing what it opened to look, so the folder can then be removed."""
    with os.scandir(folder) as entries:
        return any(True for _ in entries)


def remove_if_empty(folder: Path, stop: Path) -> list:
    """Remove a folder left empty, and each folder above it left empty in turn, up to stop. Returns those removed."""
    removed = []
    while folder != stop and stop in folder.parents:
        try:
            if holds_anything(folder):
                break
            remove_folder(folder)
        except OSError:
            break
        removed.append(folder)
        folder = folder.parent
    return removed


def shorten_apply(args) -> tuple:
    pace = pr.pace_folder(args.pace)
    words, by = pr.tidy_value(args.go_ahead or ""), pr.tidy_value(args.by or "")
    if not words or not by:
        return pr.result("not-moved", "The owner's go-ahead in their own words, given after they have seen the preview, "
                         "and --by are needed. Nothing was moved.", False)
    plan = shorten_plan(pace, args.page or (), args.leave_page or ())
    if plan["blocked"]:
        return pr.result("not-moved", "Nothing was moved: " + " ".join(plan["blocked"]), False)
    if not plan["steps"]:
        return pr.result("nothing-to-move", "Nothing was moved: every project is already moved over. Preview again.", False)
    if args.plan != plan["plan"]:
        return pr.result("plan-changed", "Nothing was moved: what would move is not what that preview showed, for example "
                         "because a file was added or moved since. Preview again and show the owner the new plan.", False,
                         plan=plan["plan"])
    count = sum(len(step["items"]) for step in plan["steps"])
    text = (f"On the owner's yes, Pace's folders tool moves {plural(len(plan['steps']), 'project')} over to the layout of "
            f"release 3.22.0, by plan {plan['plan'][:12]}: each one's {pr.PROJECT_FILE}, with its other pages of Pace's, "
            f"goes to its folder in {pr.INFO_DIR}/, and the {plural(count, 'item')} at the top of its Documents folder move "
            "up into the project's own folder. Records keep the paths they were saved with, and the tools follow them. "
            f"Every move is listed in {pr.INFO_DIR}/{pr.MOVES_FILE} under this record's request id, with each item's size "
            "and fingerprint; shorten undo puts them back. If anything cannot be moved, a correction of this record says "
            "what happened.\n\n" + "\n".join(f"{step['unit']}/: {len(step['items'])} moves" for step in plan["steps"]))
    fields = shorten_fields("owner", by, words=words)
    saved, problem = save(fields, text, pace)
    if problem:
        return pr.result("not-moved", f"Nothing was moved: the record of the move could not be saved ({problem}).", False)
    run = fields["request"][0]
    moved, failed, removed, big, cleared = 0, [], [], 0, 0
    problem_rows = ""
    for step in plan["steps"]:
        for item in step["items"]:
            source, target = pace / item["from"], pace / item["to"]
            if item["what"] == "lift" and source.is_dir() and not os.path.lexists(target):
                try:
                    empty = not holds_anything(source)
                except OSError:
                    empty = False
                if empty:  # such as a Contracts folder whose pages went to Project info/
                    try:
                        mark = remove_folder(source)
                        problem_rows = pr.add_moves(pace, [pr.move_row(pace, run, step["unit"], "remove-folder", source,
                                                                       source, flag=removed_flag("emptied folder", mark))]) or problem_rows
                        moved += 1
                        cleared += 1
                    except OSError as error:
                        failed.append(f"{item['from']}/ was empty but not removed ({error.strerror or error})")
                    continue
            try:
                size, digest, over = tree_digest(source)
                target.parent.mkdir(parents=True, exist_ok=True)
                pr.rename_no_replace(source, target)
            except OSError as error:
                failed.append(f"{item['from']} ({error.strerror or type(error).__name__})")
                continue
            if not os.path.lexists(target) or os.path.lexists(source):
                failed.append(f"{item['from']} (did not read back at {item['to']})")
            moved += 1
            big += over
            row = pr.move_row(pace, run, step["unit"], "move-folder" if target.is_dir() else "move", source, target,
                              flag=f"{over} file(s) over 200 MB checked by size" if over else item["what"], size=size,
                              digest=digest)
            problem_rows = pr.add_moves(pace, [row]) or problem_rows
        for gone in step.get("emptied", ()):
            folder = pace / gone
            try:
                if not holds_anything(folder):
                    mark = remove_folder(folder)
                    problem_rows = pr.add_moves(pace, [pr.move_row(pace, run, step["unit"], "remove-folder", folder,
                                                                   folder, flag=removed_flag("emptied archive", mark))]) or problem_rows
            except OSError as error:
                failed.append(f"{gone}/ was emptied but not removed ({error.strerror or error})")
        if step["documents"]:
            documents = pace / step["documents"]
            try:
                left = [entry.name for entry in os.scandir(documents)]
            except OSError:
                left = None
            if left == []:
                try:
                    mark = remove_folder(documents)
                    removed.append(step["documents"])
                    problem_rows = pr.add_moves(pace, [pr.move_row(pace, run, step["unit"], "remove-folder", documents,
                                                                   documents, flag=removed_flag("emptied Documents folder", mark))]) or problem_rows
                except OSError as error:
                    failed.append(f"{step['documents']}/ was emptied but not removed ({error.strerror or error})")
            elif left:
                failed.append(f"{step['documents']}/ still holds {plural(len(left), 'item')}, so it stays")
    counts = {"run": run, "record": saved.get("file"), "projects": len(plan["steps"]), "moved": moved, "planned": count,
              "removed": len(removed), "emptied_folders": cleared, "big_files": big, "not_moved": failed}
    told = f"The record of the move was saved and read back first: {saved.get('file')}."
    if problem_rows:
        told += f" The move list could not be written in full ({problem_rows}): keep this result, which lists the run."
    if failed:
        correction, problem = save(shorten_fields("agent", by, corrects=run),
                                   f"Of the {plural(count, 'item')} this move set out to move, {moved} moved. Not moved or "
                                   "not finished:\n" + "\n".join(failed[:200]), pace)
        told += (f" A correction saying what happened was saved: {correction.get('file')}." if not problem else
                 f" A correction could not be saved ({problem}): tell the owner what not_moved lists.")
        return pr.result("partly-moved", f"{moved} of {plural(count, 'item')} moved; {len(failed)} not moved or not finished: "
                         f"{listed(failed, 5)}. {told} Close any file open from these folders and preview again; a second "
                         f"run finishes the job, or shorten undo --run {run} puts back what moved.", False, **counts)
    return pr.result("moved", f"{plural(len(plan['steps']), 'project')} moved over: {moved - cleared} items moved, "
                     + (f"{plural(cleared, 'folder')} left empty removed, " if cleared else "")
                     + f"and {plural(len(removed), 'emptied Documents folder')} removed. {told} Every move is listed in "
                     f"{pr.INFO_DIR}/{pr.MOVES_FILE} under {run}; shorten check --run {run} compares every fingerprint, "
                     f"and shorten undo --run {run} puts every item back. {pr.CLOUD_NOTE}", True, **counts)


def run_rows(pace: Path, run: str) -> tuple:
    """(the rows a run wrote, whether it was undone), from Project info/Moves.csv."""
    import csv
    path = pace / pr.INFO_DIR / pr.MOVES_FILE
    rows, undone = [], False
    try:
        with open(path, encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                if row.get("step") == run:
                    rows.append(row)
                elif (row.get("flag") or "") == f"undo of {run}":
                    undone = True
    except OSError:
        pass
    return rows, undone


def shorten_check(args) -> tuple:
    pace = pr.pace_folder(args.pace)
    rows, undone = run_rows(pace, args.run_id)
    emptied = sum(row.get("action") == "remove-folder" for row in rows)
    rows = [row for row in rows if row.get("action") in ("move", "move-folder")]
    if not rows and emptied:
        return pr.result("nothing-to-compare", f"{args.run_id} moved nothing: it removed {plural(emptied, 'empty folder')}, "
                         "so there is no fingerprint to compare.", True, same=0, changed=[], missing=[], undone=undone)
    if not rows:
        return pr.result("not-found", f"{pr.INFO_DIR}/{pr.MOVES_FILE} lists no moves under {args.run_id}.", False)
    same, changed, missing = 0, [], []
    for row in rows:
        place = pace / (row["old_path"] if undone else row["new_path"])
        if not os.path.lexists(place):
            missing.append(pr.rel(pace, place))
            continue
        try:
            size, digest, _ = tree_digest(place)
        except OSError as error:
            changed.append(f"{pr.rel(pace, place)} ({error})")
            continue
        if str(size) != row.get("size") or digest != (row.get("sha256") or ""):
            changed.append(pr.rel(pace, place))
        else:
            same += 1
    where = "back at its old place" if undone else "at its new place"
    ok = not changed and not missing
    return pr.result("same" if ok else "differs", f"{same} of {plural(len(rows), 'item')} moved by {args.run_id} {'is' if same == 1 else 'are'} "
                     f"{where} with the same size and fingerprint." + (f" Changed since: {listed(changed, 5)}." if changed else "")
                     + (f" Not there: {listed(missing, 5)}." if missing else ""), ok, same=same, changed=changed,
                     missing=missing, undone=undone)


def shorten_undo(args) -> tuple:
    pace = pr.pace_folder(args.pace)
    words, by = pr.tidy_value(args.go_ahead or ""), pr.tidy_value(args.by or "")
    if not words or not by:
        return pr.result("not-undone", "The owner's go-ahead in their own words and --by are needed. Nothing was moved.", False)
    rows, undone = run_rows(pace, args.run_id)
    if undone:
        return pr.result("already-undone", f"{args.run_id} was already undone. Nothing was moved.", True)
    moves = [row for row in rows if row.get("action") in ("move", "move-folder")]
    if not moves and not any(row.get("action") == "remove-folder" for row in rows):
        return pr.result("not-found", f"{pr.INFO_DIR}/{pr.MOVES_FILE} lists no moves under {args.run_id}. Nothing was moved.", False)
    undo_fields = shorten_fields("owner", by, words=words)
    saved, problem = save(undo_fields,
                          f"On the owner's yes, the move over to release 3.22.0 recorded as {args.run_id} is undone: each of "
                          f"its {plural(len(moves), 'item')} goes back where it was, checked against its size and "
                          f"fingerprint, and each Documents folder it removed is made again.", pace)
    if problem:
        return pr.result("not-undone", f"Nothing was moved: the record of the undo could not be saved ({problem}).", False)
    undo_run = undo_fields["request"][0]
    back, failed, changed, made = 0, [], [], []
    links_back, links_left = shorten_links_undo(pace, args.run_id)
    failed += links_left
    for row in reversed(rows):
        old, new = pace / row["old_path"], pace / row["new_path"]
        if row.get("action") == "remove-folder":
            try:
                old.mkdir(parents=True, exist_ok=True)
                if (row.get("flag") or "").endswith(READ_ONLY):
                    mark_read_only(old)
                made.append(row["old_path"])
            except OSError as error:
                failed.append(f"{row['old_path']}/ could not be made again ({error.strerror or error})")
            continue
        if row.get("action") not in ("move", "move-folder"):
            continue
        try:
            old.parent.mkdir(parents=True, exist_ok=True)
            pr.rename_no_replace(new, old)
        except OSError as error:
            failed.append(f"{row['new_path']} ({error.strerror or type(error).__name__})")
            continue
        back += 1
        try:
            size, digest, _ = tree_digest(old)
            if str(size) != row.get("size") or digest != (row.get("sha256") or ""):
                changed.append(row["old_path"])
        except OSError:
            changed.append(row["old_path"])
        pr.add_moves(pace, [pr.move_row(pace, undo_run, row.get("unit", ""), row["action"], new, old,
                                        flag=f"undo of {args.run_id}", size=row.get("size", ""), digest=row.get("sha256", ""))])
        remove_if_empty(new.parent, pace / pr.INFO_DIR if row["new_path"].startswith(pr.INFO_DIR + "/") else
                        pace / pr.PROJECTS_DIR)
    ok = not failed and not changed
    if not ok:
        save(shorten_fields("agent", by, corrects=undo_run), f"The undo put {back} of {plural(len(moves), 'item')} back. "
             "Not put back:\n" + "\n".join(failed[:200]) + ("\nBack, but not the same as when moved:\n" +
                                                             "\n".join(changed[:200]) if changed else ""), pace)
    return pr.result("undone" if ok else "partly-undone", (f"{links_back} text file(s) whose links were updated put back "
                     "as they were; " if links_back else "") + f"{back} of {plural(len(moves), 'item')} put back"
                     + (", each with the same size and fingerprint as when it moved" if not changed else "")
                     + f"; {plural(len(made), 'emptied folder')} made again. The record of the undo was saved first: "
                     f"{saved.get('file')}." + (f" Not put back: {listed(failed, 5)}." if failed else "")
                     + (f" Back but changed: {listed(changed, 5)}." if changed else ""), ok, back=back, not_back=failed,
                     changed=changed, record=saved.get("file"))


def recorded_fingerprints(pace: Path) -> set:
    """Every fingerprint a record holds, of a source it names or of an exact act. A file with one of them is a copy a
    record keeps, so it is never rewritten: the record would no longer match it, and could no longer find it by it."""
    record_dir = pace / pr.RECORD_DIR
    records, copies, _ = pr.scan_record_names(record_dir)
    found = set()
    for name in list(records.values()) + [name for _, name in copies]:
        try:
            fields, _, _ = pr.parse((record_dir / name).read_bytes())
        except OSError:
            continue
        for value in (fields or {}).get("source", []):
            found.update(digest.lower() for digest in re.findall(r"sha256:([0-9a-fA-F]{64})", value))
        found.update(value.strip().lower() for value in (fields or {}).get("act-sha256", [])
                     if re.fullmatch(r"[0-9a-fA-F]{64}", value.strip()))
    return found


def link_changes(pace: Path, run: str) -> tuple:
    """For a run: the text files in 1 Projects/, outside archives, Final/ and Sources/, that name a moved item by its old
    path, and what each would read; with the add-in files that name one, and how many times, which are only listed; and
    the text files that name one but are kept as they are, since a record holds each one's fingerprint."""
    rows, _ = run_rows(pace, run)
    pairs = []
    for row in rows:
        if row.get("action") in ("move", "move-folder"):
            pairs.append((row["old_path"], row["new_path"]))
    pairs.sort(key=lambda pair: -len(pair[0]))  # the longest first, so a file's own move comes before its folder's
    variants = []
    for old, new in pairs:
        variants.append((old, new))
        variants.append((old.replace("/", "\\"), new.replace("/", "\\")))
    changes, addins, kept = [], [], []
    recorded = recorded_fingerprints(pace)
    for top, counted in ((pace / pr.PROJECTS_DIR, False), (pace / "3 My add-ins", True)):
        for current, dirs, files in os.walk(top):
            dirs[:] = [name for name in dirs if not name.startswith(".") and not is_link(Path(current) / name)
                       and not pr.is_archive_dir(name) and pr.name_key(name) not in (pr.name_key(pr.FINAL_DIR),
                                                                                    pr.name_key(pr.SOURCES_DIR))]
            for name in files:
                path = Path(current) / name
                if path.suffix.lower() not in LINK_SUFFIXES:
                    continue
                try:
                    if path.stat().st_size > MAX_LINK_FILE:
                        continue
                    data = path.read_bytes()
                    text = data.decode("utf-8")
                except (OSError, UnicodeDecodeError):
                    continue
                if pr.MOVES_FILE == name:
                    continue
                new_text, found = text, 0
                for old, new in variants:
                    if old in new_text:
                        found += new_text.count(old)
                        new_text = new_text.replace(old, new)
                if not found:
                    continue
                if counted:
                    addins.append((path, found))
                    continue
                if pr.sha256(data) in recorded:
                    kept.append((path, found))
                    continue
                changes.append((path, data, new_text.encode("utf-8"), found))
    return changes, addins, kept


def shorten_links(args) -> tuple:
    pace = pr.pace_folder(args.pace)
    changes, addin_files, kept = link_changes(pace, args.run_id)
    mentions = sum(found for _, _, _, found in changes)
    addins = sum(found for _, found in addin_files)
    one, whose = len(kept) == 1, "its" if len(kept) == 1 else "each one's"
    kept_text = (f" {plural(len(kept), 'more text file')} {'names' if one else 'name'} "
                 f"{plural(sum(found for _, found in kept), 'path')} too, and {'is' if one else 'are'} kept as "
                 f"{'it is' if one else 'they are'}, since a record holds {whose} fingerprint: "
                 f"{listed([pr.rel(pace, path) for path, _ in kept], 5)}." if kept else "")
    kept_list = [{"file": pr.rel(pace, path), "paths": found} for path, found in kept]
    if not args.go_ahead:
        return pr.result("ready" if changes else "nothing-to-update", f"{plural(len(changes), 'text file')} in "
                         f"{pr.PROJECTS_DIR}/ name {plural(mentions, 'path')} that {args.run_id} moved, and would be updated to "
                         f"the new places, each kept as it was in {pr.INFO_DIR}/{pr.MOVES_BACKUP_DIR}/ for undo.{kept_text} The "
                         f"owner's add-ins name {plural(addins, 'more path')}, which are shown to the owner first and never "
                         "updated here. Records are never changed. Nothing was changed.", True, files=len(changes),
                         mentions=mentions, addin_mentions=addins, kept_files=len(kept),
                         to_update=[{"file": pr.rel(pace, path), "paths": found} for path, _, _, found in changes],
                         kept_as_recorded=kept_list,
                         addins=[{"file": pr.rel(pace, path), "paths": found} for path, found in addin_files])
    by = pr.tidy_value(args.by or "")
    if not by:
        return pr.result("not-updated", "--by is needed. Nothing was changed.", False)
    updated, failed = 0, []
    backup = pace / pr.INFO_DIR / pr.MOVES_BACKUP_DIR / args.run_id
    for path, data, new_data, _ in changes:
        keep = backup / path.relative_to(pace)
        try:
            keep.parent.mkdir(parents=True, exist_ok=True)
            if pr.place_new(keep, data) == "exists" and keep.read_bytes() != data:
                failed.append(f"{pr.rel(pace, path)} (its backup is already there and differs)")
                continue
            was = path.stat()
            os.utime(keep, ns=(was.st_atime_ns, was.st_mtime_ns))  # so the undo gives the file back its own date too
            if path.read_bytes() != data:
                failed.append(f"{pr.rel(pace, path)} (changed while updating)")
                continue
            path.write_bytes(new_data)
        except OSError as error:
            failed.append(f"{pr.rel(pace, path)} ({error.strerror or error})")
            continue
        updated += 1
        pr.add_moves(pace, [pr.move_row(pace, args.run_id, pr.rel(pace, path.parent), "edit", path, keep, size=len(data),
                                        digest=pr.sha256(data), flag=f"links updated; now sha256:{pr.sha256(new_data)}")])
    return pr.result("updated" if not failed else "partly-updated", f"{updated} of {plural(len(changes), 'text file')} "
                     f"updated, {plural(mentions, 'path')} in all; each was kept as it was in "
                     f"{pr.INFO_DIR}/{pr.MOVES_BACKUP_DIR}/{args.run_id}/." + (f" Not updated: {listed(failed, 5)}." if failed else "")
                     + kept_text, not failed, updated=updated, mentions=mentions, not_updated=failed, kept_files=len(kept),
                     kept_as_recorded=kept_list)


def shorten_links_undo(pace: Path, run: str) -> tuple:
    """Put back each text file the run's link update changed, where it has not changed since: (back, left)."""
    rows, _ = run_rows(pace, run)
    back, left = 0, []
    for row in rows:
        if row.get("action") != "edit":
            continue
        path, keep = pace / row["old_path"], pace / row["new_path"]
        now = (row.get("flag") or "").rsplit("sha256:", 1)[-1]
        try:
            if pr.sha256(path.read_bytes()) != now:
                left.append(f"{row['old_path']} (changed since its links were updated)")
                continue
            path.write_bytes(keep.read_bytes())
            kept = keep.stat()
            os.utime(path, ns=(kept.st_atime_ns, kept.st_mtime_ns))
            back += 1
        except OSError as error:
            left.append(f"{row['old_path']} ({error.strerror or error})")
    return back, left


def build_parser() -> argparse.ArgumentParser:
    parser = pr.Parser(prog="pace_folders.py", description=__doc__.split("\n\n")[0])
    # --pace works before or after the command, as it does for the record tool; after it, it stands over one before it.
    parser.add_argument("--pace", help="the Pace folder (found by itself when this file is in its Product/Tools/)")
    sub = parser.add_subparsers(dest="command", required=True)
    for name, run, text in (("preview", preview, "show each folder's new name; changes nothing"),
                            ("apply", apply, "rename what the preview showed, on the owner's go-ahead")):
        command = sub.add_parser(name, help=text)
        command.add_argument("--pace", default=argparse.SUPPRESS, help="the Pace folder, as before the command")
        command.set_defaults(run=run)
        if name == "apply":
            command.add_argument("--plan", required=True, help="the plan the preview gave")
            command.add_argument("--go-ahead", required=True, help="the owner's yes, in their own words")
            command.add_argument("--by", required=True, help="the assistant or person running it")
    shorten = sub.add_parser("shorten", help="move projects over to the layout of release 3.22.0: each one's Pace "
                             "project.md and pages to Project info/, its files up out of Documents/")
    steps = shorten.add_subparsers(dest="step", required=True)
    for name, run, text in (("preview", shorten_preview, "show what would move; changes nothing"),
                            ("apply", shorten_apply, "move what the preview showed, on the owner's go-ahead"),
                            ("check", shorten_check, "compare each item a run moved with its size and fingerprint"),
                            ("undo", shorten_undo, "put back every item a run moved, on the owner's go-ahead"),
                            ("links", shorten_links, "update the paths a run moved in the owner's text files in "
                                                     "1 Projects/; without --go-ahead only counts them")):
        command = steps.add_parser(name, help=text)
        command.add_argument("--pace", default=argparse.SUPPRESS, help="the Pace folder, as before the command")
        command.set_defaults(run=run)
        if name in ("preview", "apply"):
            command.add_argument("--page", action="append", default=[], help="one more page of Pace's to move to "
                                 "Project info/, from the Pace folder; give it once for each")
            command.add_argument("--leave-page", action="append", default=[], help="a proposed page to leave with the "
                                 "owner's files, from the Pace folder; give it once for each")
        if name == "apply":
            command.add_argument("--plan", required=True, help="the plan the preview gave")
        if name in ("check", "undo", "links"):
            command.add_argument("--run", dest="run_id", required=True, help="the request id of the move's record")
        if name in ("apply", "undo"):
            command.add_argument("--go-ahead", required=True, help="the owner's yes, in their own words")
            command.add_argument("--by", required=True, help="the assistant or person running it")
        if name == "links":
            command.add_argument("--go-ahead", help="the owner's yes, in their own words; without it, only counts")
            command.add_argument("--by")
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
        out, code = args.run(args)
    except (Stop, pr.NoPaceFolder) as error:
        out, code = {"status": "not-numbered" if args.command == "apply" else "not-ready", "message": str(error)}, 1
    except OSError as error:  # a move stopped part-way: what moved is in Project info/Moves.csv
        out, code = {"status": "stopped", "message": f"Stopped on a file error ({error}). Every item moved so far is listed "
                     f"in {pr.INFO_DIR}/{pr.MOVES_FILE}; run the health check, then preview again."}, 1
    except Exception as error:  # whatever stops it, the answer is one JSON object and every folder is whole
        out, code = {"status": "stopped", "message": f"Stopped on an unexpected error ({type(error).__name__}: {error}). "
                     "Every folder is whole, under its old name or its new one. Run the health check, then preview "
                     "again."}, 1
    pr.print_result(out)
    return code


if __name__ == "__main__":
    sys.exit(main())
