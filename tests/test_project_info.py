"""Release 3.22.0: a project's folder in 1 Projects/ holds only the owner's files, and Pace's pages about it are in the
folder of the same name and place in Project info/.

Finding projects by name, then number, then name; a folder moved by hand reported and never guessed; project-new,
project-move, relink, keep-version and where; the new health check findings; the folders tool moving a Pace folder made
before 3.22.0 over, checking it, updating links and undoing it, with a move stopped part way and a folder OneDrive marks
read-only; the updater's stop; the example.

Invented data only, in temporary Pace folders.
"""

from __future__ import annotations

import csv
import importlib.util
import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile
import unittest
from unittest import mock

sys.dont_write_bytecode = True  # keep PACE's Product folder free of cache files

from test_archive import EXAMPLE, PACE_FOLDER, run, write_project, write_record
from test_folder_numbers import Case, pc, pf, pr

INFO = "Project info"
_spec = importlib.util.spec_from_file_location("pace_update_for_project_info", PACE_FOLDER / "Product/Tools/pace_update.py")
pu = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pu)


def tree(root: Path, skip=()) -> dict:
    """Every file under a folder with its bytes and modified time, leaving out the folders named in skip."""
    found = {}
    for path in sorted(root.rglob("*")):
        where = path.relative_to(root).as_posix()
        if path.is_file() and not any(where == item or where.startswith(item + "/") for item in skip):
            found[where] = (path.read_bytes(), path.stat().st_mtime_ns)
    return found


def moves(pace: Path) -> list:
    path = pace / INFO / pr.MOVES_FILE
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def old_project(pace: Path, pid: str, folder: str, parent: str = "none") -> Path:
    """A project as a Pace folder made before 3.22.0 has it: its Pace project.md in its own folder, its files in
    01. Documents/."""
    write_project(pace, pid, folder, parent)
    where = pace / "1 Projects" / folder
    (where / "Documents").rename(where / "01. Documents")
    return where / "01. Documents"


class LayoutCase(Case):
    def projects(self):
        out, code = self.tool("projects")
        return {entry["id"]: entry for entry in out["projects"]}, out

    def check(self):
        return run(pc, "--pace", str(self.pace))[0]

    def found(self, out, check, level=None):
        return [item for item in out["findings"] if item["check"] == check and (level is None or item["level"] == level)]


class FindingTests(LayoutCase):
    def test_a_project_is_found_by_its_name_then_its_number_then_its_name_and_two_are_never_chosen_between(self):
        self.new("kowhai", "Kowhai Books")
        self.new("kowhai-budget", "Budget 2027", "kowhai")
        by_id, _ = self.projects()
        self.assertEqual({key: by_id["kowhai"][key] for key in ("folder", "info", "layout", "found", "folder_found")},
                         {"folder": "1 Projects/01. Kowhai Books", "info": f"{INFO}/01. Kowhai Books", "layout": "info",
                          "found": "same", "folder_found": True})
        top = self.pace / "1 Projects"
        # Renamed by hand, keeping its number: found by the number, and its own projects inside it by their names.
        (top / "01. Kowhai Books").rename(top / "01. Kowhai Books Ltd")
        by_id, out = self.projects()
        self.assertEqual((by_id["kowhai"]["found"], by_id["kowhai"]["folder"]), ("number", "1 Projects/01. Kowhai Books Ltd"))
        self.assertEqual((by_id["kowhai-budget"]["found"], by_id["kowhai-budget"]["folder"]),
                         ("same", "1 Projects/01. Kowhai Books Ltd/02. Budget 2027"))
        self.assertEqual(out["folders_without_id"], [])
        self.assertTrue(any("01. Kowhai Books Ltd" in item["message"] for item in self.found(self.check(), "projects")))
        # Renumbered by hand, keeping its name: found by the name.
        (top / "01. Kowhai Books Ltd").rename(top / "05. Kowhai Books")
        by_id, _ = self.projects()
        self.assertEqual((by_id["kowhai"]["found"], by_id["kowhai"]["folder"]), ("name", "1 Projects/05. Kowhai Books"))
        # Two folders it could be: neither is chosen, the project is listed with no folder found, and both are named.
        (top / "07. Kowhai Books").mkdir()
        by_id, out = self.projects()
        self.assertEqual((by_id["kowhai"]["found"], by_id["kowhai"]["folder_found"], by_id["kowhai"]["folder"]),
                         ("none", False, "1 Projects/01. Kowhai Books"))
        self.assertEqual(sorted(out["folders_without_id"]), ["1 Projects/05. Kowhai Books", "1 Projects/07. Kowhai Books"])

    def test_a_folder_moved_by_hand_is_reported_never_guessed_and_joined_up_on_the_owners_words(self):
        self.new("kowhai", "Kowhai Books")
        self.new("garden", "Garden plans")
        self.new("kowhai-budget", "Budget 2027", "kowhai")
        old = self.pace / "1 Projects/01. Kowhai Books/02. Budget 2027"
        (old / "Budget.xlsx").write_bytes(b"Invented budget.")
        new = self.pace / "1 Projects/02. Garden plans/02. Budget 2027"
        old.rename(new)  # dragged into another project by hand
        by_id, out = self.projects()
        self.assertEqual((by_id["kowhai-budget"]["found"], by_id["kowhai-budget"]["folder_found"]), ("none", False))
        self.assertEqual(by_id["kowhai-budget"]["folder"], "1 Projects/01. Kowhai Books/02. Budget 2027")
        self.assertEqual(out["folders_without_id"], ["1 Projects/02. Garden plans/02. Budget 2027"])  # not a project yet
        lost = [item["message"] for item in self.found(self.check(), "projects") if "kowhai-budget" in item["message"]]
        self.assertTrue(lost, "the health check does not name the project whose folder was not found")
        preview, code = self.tool("relink", "preview")
        self.assertEqual((preview["status"], code), ("ready", 0), preview)
        self.assertEqual([item["id"] for item in preview["lost"]], ["kowhai-budget"])
        # Nothing joins it up without the folder named and the owner's words.
        out, code = self.tool("relink", "apply", "--id", "kowhai-budget", "--go-ahead", "Yes.", "--by", "Test")
        self.assertEqual((out["status"], code), ("not-relinked", 1), out)
        self.assertTrue((self.pace / INFO / "01. Kowhai Books/02. Budget 2027" / pr.PROJECT_FILE).is_file())
        out, code = self.tool("relink", "apply", "--id", "kowhai-budget", "--folder", "1 Projects/02. Garden plans/02. Budget 2027",
                              "--go-ahead", "Yes, the budget is part of the garden plans now.", "--by", "Test")
        self.assertEqual((out["status"], code), ("relinked", 0), out)
        info = self.pace / INFO / "02. Garden plans/02. Budget 2027"
        fields, _, _ = pr.parse((info / pr.PROJECT_FILE).read_bytes())
        self.assertEqual((pr.one(fields, "id"), pr.one(fields, "parent")), ("kowhai-budget", "garden"))
        kept = [path.name for path in info.glob("Pace project until *.md")]
        self.assertEqual(len(kept), 1, kept)
        self.assertEqual(pr.one(pr.parse((info / kept[0]).read_bytes())[0], "parent"), "kowhai")
        by_id, out = self.projects()
        self.assertEqual((by_id["kowhai-budget"]["found"], by_id["kowhai-budget"]["parent"]), ("same", "garden"))
        self.assertEqual(out["folders_without_id"], [])
        flags = sorted(row["flag"] for row in moves(self.pace))
        self.assertEqual(flags, ["joined up by relink", "moved by hand; joined up by relink"])
        # A record's path from before the move finds the file through the move list.
        self.assertEqual(pr.followed_path(self.pace, "1 Projects/01. Kowhai Books/02. Budget 2027/Budget.xlsx"),
                         ((new / "Budget.xlsx").resolve(), "move list"))

    def test_numbered_folders_no_project_matches_are_not_projects_yet_and_the_rest_are_the_owners(self):
        self.new("kowhai", "Kowhai Books")
        client = self.pace / "1 Projects/01. Kowhai Books"
        for folder in ("1 Projects/02. Ideas", "1 Projects/Loose notes", "1 Projects/01. Kowhai Books/03. Draft",
                       "1 Projects/01. Kowhai Books/Meetings/04. Minutes", "1 Projects/01. Kowhai Books/Sources/05. Scans",
                       "1 Projects/01. Kowhai Books/Final/06. Pack", "1 Projects/01. Kowhai Books/99. Archive/07. Old"):
            (self.pace / folder).mkdir(parents=True)
        _, out = self.projects()
        # Only a numbered folder at the top or directly in a project's folder: what is inside the owner's own folders,
        # Final/, Sources/ and an archive is the owner's, numbered or not.
        self.assertEqual(sorted(out["folders_without_id"]), ["1 Projects/01. Kowhai Books/03. Draft", "1 Projects/02. Ideas"])
        self.assertTrue(client.is_dir())
        [said] = [item["message"] for item in self.found(self.check(), "projects") if "not projects yet" in item["message"]]
        self.assertIn("2 folders in 1 Projects/ are not projects yet", said)

    def test_a_project_made_before_3_22_is_still_found_beside_the_new_ones(self):
        self.new("kowhai", "Kowhai Books")
        old_project(self.pace, "lodge", "02. Lodge")
        by_id, out = self.projects()
        self.assertEqual((by_id["lodge"]["layout"], by_id["lodge"]["found"], by_id["lodge"]["folder"]),
                         ("inside", "inside", "1 Projects/02. Lodge"))
        self.assertEqual(by_id["kowhai"]["layout"], "info")
        self.assertEqual(out["issues"], [])
        [note] = [item for item in self.found(self.check(), "layout") if "as before release 3.22.0" in item["message"]]
        self.assertEqual(note["level"], "note")
        self.assertIn("1 project keeps its files in Documents and its Pace project.md in its own folder, as before release "
                      "3.22.0: 1 Projects/02. Lodge.", note["message"])
        # The new project numbers after it, and its folders take the next number on both sides.
        out, _ = self.new("garden", "Garden plans")
        self.assertEqual((out["folder"], out["info"]), ("1 Projects/03. Garden plans", f"{INFO}/03. Garden plans"))

    def test_a_pace_project_file_among_the_owners_files_in_a_project_is_not_read_as_a_project(self):
        # Such as a test copy of a Pace folder kept with a project's files, which before 3.22.0 sat in its Documents/,
        # where the tools never looked.
        self.new("kowhai", "Kowhai Books")
        self.new("garden", "Garden plans")
        copy = self.pace / "1 Projects/01. Kowhai Books/Development/Test copy/1 Projects"
        write_project(copy.parent, "garden", "01. Garden plans")
        (copy / "02. Loose").mkdir()
        by_id, out = self.projects()
        self.assertEqual(sorted(by_id), ["garden", "kowhai"])
        self.assertEqual((out["issues"], out["folders_without_id"]), ([], []))
        # A project made before 3.22.0 directly in the project's folder is still found, numbered or not, and so is one
        # behind a folder Project info/ has too.
        write_project(self.pace, "kowhai-old", "01. Kowhai Books/Old website", parent="kowhai")
        (self.pace / INFO / "01. Kowhai Books/Group").mkdir()
        write_project(self.pace, "kowhai-grouped", "01. Kowhai Books/Group/04. Grouped", parent="kowhai")
        by_id, out = self.projects()
        self.assertEqual(sorted(by_id), ["garden", "kowhai", "kowhai-grouped", "kowhai-old"])
        self.assertEqual([(issue["type"], issue["id"]) for issue in out["issues"]], [("parent-mismatch", "kowhai-grouped")])

    def test_a_projects_folder_that_cannot_be_listed_is_said_once_and_no_project_is_called_missing(self):
        self.new("kowhai", "Kowhai Books")
        self.new("kowhai-budget", "Budget 2027", "kowhai")
        self.new("garden", "Garden plans")
        top = self.pace / "1 Projects"
        real = os.scandir

        def scandir(path="."):
            if Path(path).resolve() == top.resolve():
                raise PermissionError(13, "Permission denied", str(path))
            return real(path)

        with mock.patch.object(pr.os, "scandir", scandir):
            projects, issues, _ = pr.scan_projects(self.pace)
        self.assertEqual([issue["type"] for issue in issues], ["unreadable"])
        self.assertEqual(sorted(entry["id"] for entry in projects), ["garden", "kowhai", "kowhai-budget"])
        self.assertFalse(any(entry["folder_found"] for entry in projects))

    def test_a_closed_project_is_found_in_an_archive_or_one_folder_further_in_and_nothing_there_is_listed(self):
        self.new("kowhai", "Kowhai Books")
        archive = self.pace / "1 Projects/01. Kowhai Books/99. Archive"
        old_project(self.pace, "kowhai-2024", "01. Kowhai Books/99. Archive/02. Budget 2024", parent="kowhai")
        old_project(self.pace, "kowhai-2025", "01. Kowhai Books/99. Archive/2025/03. Budget 2025", parent="kowhai")
        old_project(self.pace, "kowhai-2023", "01. Kowhai Books/99. Archive/Older/2023/04. Budget 2023", parent="kowhai")
        (archive / "2025/05. Loose").mkdir()
        by_id, out = self.projects()
        self.assertEqual(by_id["kowhai-2024"]["folder"], "1 Projects/01. Kowhai Books/99. Archive/02. Budget 2024")
        self.assertEqual(by_id["kowhai-2025"]["folder"], "1 Projects/01. Kowhai Books/99. Archive/2025/03. Budget 2025")
        self.assertNotIn("kowhai-2023", by_id)  # two folders further in: not looked for
        self.assertEqual((out["issues"], out["folders_without_id"]), ([], []))
        self.assertFalse([item for item in self.found(self.check(), "layout") if "as before release 3.22.0" in item["message"]])


class ProjectNewTests(LayoutCase):
    def test_both_folders_are_made_and_a_number_taken_in_project_info_is_not_given_again(self):
        out, code = self.new("kowhai", "Kowhai Books")
        self.assertEqual((out["status"], code), ("saved", 0), out)
        fields, _, problems = pr.parse((self.pace / out["info"] / pr.PROJECT_FILE).read_bytes())
        self.assertEqual((problems, pr.one(fields, "id"), pr.one(fields, "parent")), ([], "kowhai", "none"))
        self.assertEqual(list((self.pace / out["folder"]).iterdir()), [])  # the owner's folder starts empty
        shutil.rmtree(self.pace / out["folder"])  # deleted by hand: 01 is still the project's, in Project info/
        out, code = self.new("garden", "Garden plans")
        self.assertEqual((out["status"], code, out["folder"]), ("saved", 0, "1 Projects/02. Garden plans"), out)
        by_id, _ = self.projects()
        self.assertEqual((by_id["kowhai"]["found"], by_id["kowhai"]["folder_found"]), ("none", False))


class ProjectMoveTests(LayoutCase):
    def setUp(self):
        super().setUp()
        self.new("kowhai", "Kowhai Books")
        self.new("garden", "Garden plans")
        self.new("kowhai-web", "Website", "kowhai")
        self.client = self.pace / "1 Projects/01. Kowhai Books"
        (self.client / "02. Website/Brief.txt").write_bytes(b"Invented brief.")

    def move(self, *argv, words="Yes, move it.", by="Test"):
        return self.tool("project-move", *argv, "--go-ahead", words, "--by", by)

    def test_a_rename_keeps_the_number_and_changes_both_folders_together(self):
        before = tree(self.pace)
        out, code = self.tool("project-move", "--id", "kowhai-web", "--name", "Web shop")
        self.assertEqual((out["status"], code), ("preview", 0), out)
        self.assertEqual(tree(self.pace), before, "the preview changed something")
        out, code = self.move("--id", "kowhai-web", "--name", "Web shop")
        self.assertEqual((out["status"], code), ("moved", 0), out)
        self.assertTrue((self.client / "02. Web shop/Brief.txt").is_file())
        self.assertTrue((self.pace / INFO / "01. Kowhai Books/02. Web shop" / pr.PROJECT_FILE).is_file())
        self.assertFalse((self.client / "02. Website").exists())
        self.assertEqual(len([row for row in moves(self.pace) if row["action"] == "move-folder"]), 2)
        self.assertEqual(pr.followed_path(self.pace, "1 Projects/01. Kowhai Books/02. Website/Brief.txt"),
                         ((self.client / "02. Web shop/Brief.txt").resolve(), "move list"))
        by_id, _ = self.projects()
        self.assertEqual((by_id["kowhai-web"]["found"], by_id["kowhai-web"]["name"]), ("same", "Web shop"))

    def test_a_move_into_another_project_takes_the_next_number_there_and_keeps_the_old_project_file(self):
        out, code = self.move("--id", "kowhai-web", "--parent", "garden")
        self.assertEqual((out["status"], code), ("moved", 0), out)
        self.assertEqual(out["folder"], "1 Projects/02. Garden plans/02. Website")
        info = self.pace / INFO / "02. Garden plans/02. Website"
        self.assertEqual(pr.one(pr.parse((info / pr.PROJECT_FILE).read_bytes())[0], "parent"), "garden")
        [kept] = list(info.glob("Pace project until *.md"))
        self.assertEqual(pr.one(pr.parse(kept.read_bytes())[0], "parent"), "kowhai")
        by_id, out = self.projects()
        self.assertEqual((by_id["kowhai-web"]["parent"], by_id["kowhai-web"]["found"]), ("garden", "same"))
        self.assertEqual(out["issues"], [])

    def test_closing_moves_it_into_the_archive_beside_it_and_it_is_still_found(self):
        (self.client / "99. Archive").mkdir()
        out, code = self.move("--id", "kowhai-web", "--close")
        self.assertEqual((out["status"], code), ("moved", 0), out)
        self.assertTrue((self.client / "99. Archive/02. Website/Brief.txt").is_file())
        self.assertTrue((self.pace / INFO / "01. Kowhai Books/99. Archive/02. Website" / pr.PROJECT_FILE).is_file())
        by_id, out = self.projects()
        self.assertEqual((by_id["kowhai-web"]["folder"], by_id["kowhai-web"]["folder_found"]),
                         ("1 Projects/01. Kowhai Books/99. Archive/02. Website", True))
        self.assertEqual((out["issues"], out["folders_without_id"]), ([], []))
        # With no archive there, closing makes Archive/.
        out, code = self.move("--id", "garden", "--close")
        self.assertEqual((out["status"], code), ("moved", 0), out)
        self.assertTrue((self.pace / "1 Projects/Archive/02. Garden plans").is_dir())

    def test_a_move_onto_a_folder_already_there_is_refused_and_nothing_moves(self):
        (self.client / "02. Web shop").mkdir()
        before = tree(self.pace)
        out, code = self.move("--id", "kowhai-web", "--name", "Web shop")
        self.assertEqual((out["status"], code), ("not-moved", 1), out)
        self.assertEqual(tree(self.pace), before)
        self.assertEqual(moves(self.pace), [])


class KeepVersionTests(LayoutCase):
    def test_tidy_moves_copies_a_later_version_replaced_and_the_health_check_says_when_to(self):
        self.new("kowhai", "Kowhai Books")
        final = self.pace / "1 Projects/01. Kowhai Books/Final"
        final.mkdir()
        (final / "2026-11-04 Plan v1.txt").write_bytes(b"Invented plan, version 1.")  # left by an assistant that
        (final / "2026-11-18 Plan v2.txt").write_bytes(b"Invented plan, version 2.")  # could not move files
        [note] = [item for item in self.found(self.check(), "layout") if "Final/" in item["message"]]
        self.assertIn("holds 1 copy that a later version of the same thing replaced", note["message"])
        out, code = self.tool("keep-version", "--tidy", "--project", "kowhai", "--by", "Test")
        self.assertEqual((out["status"], code), ("tidied", 0), out)
        self.assertEqual(sorted(path.name for path in final.iterdir()), ["2026-11-18 Plan v2.txt"])
        self.assertTrue((self.pace / "1 Projects/01. Kowhai Books/Archive/2026-11-04 Plan v1.txt").is_file())
        self.assertFalse([item for item in self.found(self.check(), "layout") if "Final/" in item["message"]])
        self.assertEqual(pr.followed_path(self.pace, "1 Projects/01. Kowhai Books/Final/2026-11-04 Plan v1.txt")[1],
                         "move list")

    def test_a_copy_already_kept_is_never_kept_again(self):
        self.new("kowhai", "Kowhai Books")
        for folder in ("Final", "Archive", "Sources"):
            copy = self.pace / "1 Projects/01. Kowhai Books" / folder / "2026-11-04 Plan v1.txt"
            copy.parent.mkdir()
            copy.write_bytes(b"Invented plan.")
            out, code = self.tool("keep-version", "--file", str(copy), "--by", "Test")
            self.assertEqual((out["status"], code), ("not-kept", 1), out)
            self.assertIn("is already a copy that is kept", out["message"])


class WhereTests(LayoutCase):
    def test_each_way_a_path_is_followed_and_never_into_another_project(self):
        self.new("kowhai", "Kowhai Books")
        self.new("garden", "Garden plans")
        client = self.pace / "1 Projects/01. Kowhai Books"
        (client / "Letter.txt").write_bytes(b"Invented letter.")
        (client / "Archive").mkdir()
        (client / "Archive/2026-11-04 Plan v1.txt").write_bytes(b"Invented plan.")
        (client / "Meetings").mkdir()
        (client / "Meetings/Report.txt").write_bytes(b"Invented report.")
        (self.pace / "1 Projects/02. Garden plans/Notes.txt").write_bytes(b"Invented notes.")
        cases = (("1 Projects/01. Kowhai Books/Letter.txt", "", client / "Letter.txt", "as written"),
                 ("1 Projects/01. Kowhai Books/01. Documents/Letter.txt", "", client / "Letter.txt", "documents"),
                 ("1 Projects/Kowhai Books/Documents/Letter.txt", "", client / "Letter.txt", "documents"),
                 ("1 Projects/01. Kowhai Books/Final/2026-11-04 Plan v1.txt", "", client / "Archive/2026-11-04 Plan v1.txt",
                  "final to archive"),
                 ("1 Projects/01. Kowhai Books/Report.txt", pr.sha256(b"Invented report."), client / "Meetings/Report.txt",
                  "fingerprint"),
                 # The same file in another project is never taken for it.
                 ("1 Projects/01. Kowhai Books/Notes.txt", pr.sha256(b"Invented notes."), client / "Notes.txt", "nowhere"),
                 # A fingerprint that does not match is not followed either.
                 ("1 Projects/01. Kowhai Books/Report.txt", pr.sha256(b"Something else."), client / "Report.txt", "nowhere"))
        for recorded, fingerprint, expected, how in cases:
            with self.subTest(recorded=recorded, how=how):
                self.assertEqual(pr.followed_path(self.pace, recorded, fingerprint), (expected.resolve(), how))
        out, code = self.tool("where", "1 Projects/01. Kowhai Books/01. Documents/Letter.txt")
        self.assertEqual((out["status"], code, out["path"], out["how"]),
                         ("found", 0, "1 Projects/01. Kowhai Books/Letter.txt", "documents"))
        out, code = self.tool("where", "1 Projects/01. Kowhai Books/Gone.txt")
        self.assertEqual((out["status"], code), ("not-found", 1))


class AddressTests(LayoutCase):
    def test_long_addresses_and_deep_working_files_are_noted(self):
        self.new("kowhai", "Kowhai Books")
        client = self.pace / "1 Projects/01. Kowhai Books"
        (client / ("A" * 40 + ".txt")).write_bytes(b"Invented.")  # 200 + 27 + 1 + 44 = 272 with the place at 200
        (client / "B.txt").write_bytes(b"Invented.")  # 200 + 27 + 1 + 5 = 233: past Excel's 218 only
        (client / "One/Two").mkdir(parents=True)
        (client / "One/Two/Fine.txt").write_bytes(b"Invented.")  # two folders below the project's folder
        (client / "One/Two/Three").mkdir()
        (client / "One/Two/Three/Deep.txt").write_bytes(b"Invented.")  # three
        (client / "Archive/Old/Older/Oldest").mkdir(parents=True)
        (client / "Archive/Old/Older/Oldest/Kept.txt").write_bytes(b"Invented.")  # an archive is not working files
        with mock.patch.object(pc.pr, "TYPICAL_ROOT", 200):
            notes = [item["message"] for item in self.found(self.check(), "layout", "note")]
        [long] = [note for note in notes if "Excel" in note]
        self.assertIn("files in 1 Projects/ have a full address longer than Excel's 218 characters", long)
        self.assertIn("of them 260 or more", long)
        self.assertIn("counting this Pace folder's own place as at least 200 characters", long)
        [deep] = [note for note in notes if "folders below" in note]
        self.assertIn("1 working file is more than 2 folders below its project's folder", deep)
        self.assertIn("1 Projects/01. Kowhai Books/One/Two/Three", deep)


class ShortenTests(LayoutCase):
    """A Pace folder made before 3.22.0, moved over by the folders tool and put back."""

    def setUp(self):
        super().setUp()
        documents = old_project(self.pace, "kowhai", "01. Kowhai Books")
        (documents / "Board packs").mkdir()
        (documents / "Board packs/Pack.txt").write_bytes(b"Invented board pack.")
        (documents / "Plan.txt").write_text("The pack is at 1 Projects/01. Kowhai Books/01. Documents/Board packs/Pack.txt.\n",
                                            encoding="utf-8")
        (documents / "Vision.md").write_text("# Vision\n\nInvented.\n", encoding="utf-8")
        (documents / "Contracts").mkdir()
        (documents / "Contracts/Cash contract.md").write_text("# Cash\n\nInvented.\n", encoding="utf-8")
        (documents / "Archive").mkdir()
        (documents / "Archive/2026-10-01 Plan v1.txt").write_bytes(b"Invented plan, version 1.")
        (self.pace / "1 Projects/01. Kowhai Books/99. Archive").mkdir()
        (self.pace / "1 Projects/01. Kowhai Books/99. Archive/Old.txt").write_bytes(b"Invented old work.")
        website = old_project(self.pace, "kowhai-web", "01. Kowhai Books/02. Website", parent="kowhai")
        (website / "Brief.txt").write_bytes(b"Invented brief.")
        garden = old_project(self.pace, "garden", "02. Garden plans")
        (garden / "Notes.txt").write_bytes(b"Invented notes.")
        closed = old_project(self.pace, "kowhai-2025", "01. Kowhai Books/99. Archive/2025/03. Budget 2025", parent="kowhai")
        (closed / "Budget.txt").write_bytes(b"Invented closed budget.")  # nothing in an archive moves again
        self.client = self.pace / "1 Projects/01. Kowhai Books"

    def shorten(self, step, *argv):
        return run(pf, "shorten", step, "--pace", str(self.pace), *argv)

    def apply(self, plan, words="Yes, move them over."):
        return self.shorten("apply", "--plan", plan, "--go-ahead", words, "--by", "Test")

    def undo(self, run_id):
        return self.shorten("undo", "--run", run_id, "--go-ahead", "Yes, put them back.", "--by", "Test")

    def test_preview_apply_check_links_and_undo_put_everything_back(self):
        before = tree(self.pace, skip=("Record",))
        preview, code = self.shorten("preview")
        self.assertEqual((preview["status"], code, preview["projects"]), ("ready", 0, 3), preview)
        self.assertEqual(sorted(preview["pages"]), ["1 Projects/01. Kowhai Books/01. Documents/Contracts/Cash contract.md",
                                                    "1 Projects/01. Kowhai Books/01. Documents/Vision.md"])
        self.assertEqual(tree(self.pace, skip=("Record",)), before, "the preview changed something")
        out, code = self.apply(preview["plan"])
        self.assertEqual((out["status"], code), ("moved", 0), out)
        run_id = out["run"]
        info = self.pace / INFO / "01. Kowhai Books"
        for page in (pr.PROJECT_FILE, "Vision.md", "Contracts/Cash contract.md"):
            self.assertTrue((info / page).is_file(), page)
        for item in ("Plan.txt", "Board packs/Pack.txt", "02. Website/Brief.txt", "99. Archive/Old.txt",
                     "99. Archive/2026-10-01 Plan v1.txt"):
            self.assertTrue((self.client / item).is_file(), item)
        closed = self.client / "99. Archive/2025/03. Budget 2025"
        left = [path for path in (self.pace / "1 Projects").rglob("*") if path.name in ("01. Documents", pr.PROJECT_FILE)]
        self.assertEqual(sorted(left), [closed / "01. Documents", closed / pr.PROJECT_FILE])
        self.assertTrue((closed / "01. Documents/Budget.txt").is_file())
        by_id, listed = self.projects()
        self.assertEqual({pid: (entry["layout"], entry["found"]) for pid, entry in by_id.items()},
                         {**{pid: ("info", "same") for pid in ("kowhai", "kowhai-web", "garden")},
                          "kowhai-2025": ("inside", "inside")})
        self.assertEqual((listed["issues"], listed["folders_without_id"]), ([], []))
        out, code = self.shorten("check", "--run", run_id)
        self.assertEqual((out["status"], code), ("same", 0), out)
        # A record's path from before still finds its file.
        self.assertEqual(pr.followed_path(self.pace, "1 Projects/01. Kowhai Books/01. Documents/Board packs/Pack.txt")[0],
                         (self.client / "Board packs/Pack.txt").resolve())
        # Links: counted first, then updated on the owner's words, each file kept as it was, with its time.
        out, code = self.shorten("links", "--run", run_id)
        self.assertEqual((out["status"], code, out["files"], out["mentions"]), ("ready", 0, 1, 1), out)
        self.assertEqual(out["to_update"], [{"file": "1 Projects/01. Kowhai Books/Plan.txt", "paths": 1}])
        plan_file = self.client / "Plan.txt"
        was = plan_file.stat().st_mtime_ns
        out, code = self.shorten("links", "--run", run_id, "--go-ahead", "Yes, update them.", "--by", "Test")
        self.assertEqual((out["status"], code, out["updated"]), ("updated", 0, 1), out)
        self.assertIn("1 Projects/01. Kowhai Books/Board packs/Pack.txt.", plan_file.read_text(encoding="utf-8"))
        backup = self.pace / INFO / pr.MOVES_BACKUP_DIR / run_id / "1 Projects/01. Kowhai Books/Plan.txt"
        self.assertEqual(backup.stat().st_mtime_ns, was)
        # Undo puts every item back, the links too, byte for byte and time for time.
        out, code = self.undo(run_id)
        self.assertEqual((out["status"], code), ("undone", 0), out)
        self.assertEqual(tree(self.pace, skip=("Record", INFO)), {where: kept for where, kept in before.items()
                                                                   if not where.startswith(INFO + "/")})
        self.assertEqual(sorted(p.relative_to(self.pace / INFO).as_posix() for p in (self.pace / INFO).rglob("*")
                                if p.is_file() and pr.MOVES_BACKUP_DIR not in p.parts),
                         [".gitkeep", pr.MOVES_FILE])
        out, code = self.undo(run_id)
        self.assertEqual((out["status"], code), ("already-undone", 0), out)

    def test_a_file_a_record_holds_the_fingerprint_of_is_kept_as_it_is_and_still_found(self):
        documents = self.client / "01. Documents"
        (documents / "Minutes.txt").write_text("Minutes. Pack: 1 Projects/01. Kowhai Books/01. Documents/Board packs/Pack.txt\n",
                                               encoding="utf-8")
        minutes = (documents / "Minutes.txt").read_bytes()
        # The record wrote the file's place before it went into a folder of its own, so only its fingerprint finds it.
        (documents / "Meetings").mkdir()
        (documents / "Minutes.txt").rename(documents / "Meetings/Minutes.txt")
        written = "1 Projects/01. Kowhai Books/01. Documents/Minutes.txt"
        write_record(self.pace, "20261020T010203Z--kowhai--min001", kind="result", subject="Minutes",
                     source=f"{written} sha256:{pr.sha256(minutes)}")
        preview, _ = self.shorten("preview")
        out, _ = self.apply(preview["plan"])
        run_id = out["run"]
        out, code = self.shorten("links", "--run", run_id)
        self.assertEqual((out["status"], code, out["files"], out["kept_files"]), ("ready", 0, 1, 1), out)
        self.assertEqual(out["kept_as_recorded"], [{"file": "1 Projects/01. Kowhai Books/Meetings/Minutes.txt", "paths": 1}])
        self.assertIn("1 more text file names 1 path too, and is kept as it is, since a record holds its fingerprint: "
                      "1 Projects/01. Kowhai Books/Meetings/Minutes.txt.", out["message"])
        out, code = self.shorten("links", "--run", run_id, "--go-ahead", "Yes, update them.", "--by", "Test")
        self.assertEqual((out["status"], code, out["updated"], out["kept_files"]), ("updated", 0, 1, 1), out)
        self.assertEqual((self.client / "Meetings/Minutes.txt").read_bytes(), minutes)
        self.assertEqual(pr.followed_path(self.pace, written, pr.sha256(minutes)),
                         ((self.client / "Meetings/Minutes.txt").resolve(), "fingerprint"))
        self.assertEqual(self.undo(run_id)[0]["status"], "undone")
        self.assertEqual((documents / "Meetings/Minutes.txt").read_bytes(), minutes)

    def test_paths_are_followed_after_an_undo_a_second_move_and_a_rename_or_a_drag_by_hand(self):
        preview, _ = self.shorten("preview")
        out, _ = self.apply(preview["plan"])
        self.assertEqual(self.undo(out["run"])[0]["status"], "undone")
        preview, _ = self.shorten("preview")
        out, _ = self.apply(preview["plan"], "Yes, move them over again.")
        self.assertEqual(out["status"], "moved", out)
        pack = "1 Projects/01. Kowhai Books/01. Documents/Board packs/Pack.txt"
        brief = "1 Projects/01. Kowhai Books/02. Website/01. Documents/Brief.txt"
        self.assertEqual(pr.followed_path(self.pace, pack), ((self.client / "Board packs/Pack.txt").resolve(), "move list"))
        # The client's folder renamed by hand, keeping its number: followed by its number, with nothing to do.
        renamed = self.client.with_name("01. Kowhai Books Ltd")
        self.client.rename(renamed)
        self.assertEqual(pr.followed_path(self.pace, pack), ((renamed / "Board packs/Pack.txt").resolve(), "move list"))
        self.assertEqual(pr.followed_path(self.pace, "1 Projects/01. Kowhai Books/Board packs/Pack.txt"),
                         ((renamed / "Board packs/Pack.txt").resolve(), "renamed"))
        self.assertEqual(pr.followed_path(self.pace, brief), ((renamed / "02. Website/Brief.txt").resolve(), "move list"))
        # Joined up: Project info/ takes the new name, and the move list carries the paths on.
        out, code = self.tool("relink", "apply", "--id", "kowhai", "--go-ahead", "Yes, it is the same client.", "--by", "Test")
        self.assertEqual((out["status"], code), ("relinked", 0), out)
        self.assertEqual(pr.followed_path(self.pace, pack), ((renamed / "Board packs/Pack.txt").resolve(), "move list"))
        # The website dragged into another project by hand: never followed by a guess, and followed once joined up.
        dragged = self.pace / "1 Projects/02. Garden plans/02. Website"
        (renamed / "02. Website").rename(dragged)
        self.assertEqual(pr.followed_path(self.pace, brief)[1], "nowhere")
        out, code = self.tool("relink", "apply", "--id", "kowhai-web", "--folder", "1 Projects/02. Garden plans/02. Website",
                              "--go-ahead", "Yes, it is the garden's now.", "--by", "Test")
        self.assertEqual((out["status"], code), ("relinked", 0), out)
        self.assertEqual(pr.followed_path(self.pace, brief), ((dragged / "Brief.txt").resolve(), "move list"))

    def test_a_move_stopped_part_way_is_finished_by_a_second_run_and_both_are_undone(self):
        before = tree(self.pace, skip=("Record", INFO))
        preview, _ = self.shorten("preview")
        real = pf.pr.rename_no_replace

        def rename(source, target):
            if Path(source).name == "Board packs":
                raise PermissionError(13, "The process cannot access the file because it is being used by another process")
            return real(source, target)

        with mock.patch.object(pf.pr, "rename_no_replace", rename):
            first, code = self.apply(preview["plan"])
        self.assertEqual((first["status"], code), ("partly-moved", 1), first)
        self.assertTrue((self.client / "01. Documents/Board packs/Pack.txt").is_file())
        self.assertTrue((self.client / "Plan.txt").is_file())
        again, code = self.shorten("preview")
        self.assertEqual((again["status"], code), ("ready", 0), again)
        second, code = self.apply(again["plan"], "Yes, finish moving them over.")
        self.assertEqual((second["status"], code), ("moved", 0), second)
        self.assertTrue((self.client / "Board packs/Pack.txt").is_file())
        self.assertFalse((self.client / "01. Documents").exists())
        self.assertEqual(self.shorten("preview")[0]["status"], "nothing-to-move")
        for run_id in (second["run"], first["run"]):
            out, code = self.undo(run_id)
            self.assertEqual((out["status"], code), ("undone", 0), out)
        self.assertEqual(tree(self.pace, skip=("Record", INFO)), before)

    @unittest.skipUnless(os.name == "nt", "OneDrive's read-only mark on folders is Windows'")
    def test_a_documents_folder_marked_read_only_is_removed_and_marked_again_on_undo(self):
        documents = self.pace / "1 Projects/02. Garden plans/01. Documents"
        os.chmod(documents, stat.S_IREAD)  # as OneDrive marks the folders it keeps

        def clear():
            if documents.exists():
                os.chmod(documents, stat.S_IWRITE)

        self.addCleanup(clear)
        preview, _ = self.shorten("preview")
        out, code = self.apply(preview["plan"])
        self.assertEqual((out["status"], code), ("moved", 0), out)
        self.assertFalse(documents.exists())
        [row] = [row for row in moves(self.pace) if row["action"] == "remove-folder"
                 and row["old_path"] == "1 Projects/02. Garden plans/01. Documents"]
        self.assertTrue(row["flag"].endswith("; read-only"), row)
        out, code = self.undo(out["run"])
        self.assertEqual((out["status"], code), ("undone", 0), out)
        self.assertTrue(os.stat(documents).st_file_attributes & stat.FILE_ATTRIBUTE_READONLY)
        self.assertTrue((documents / "Notes.txt").is_file())


class UpdaterTests(LayoutCase):
    def test_an_earlier_release_is_stopped_once_project_info_holds_a_project(self):
        older = {"tag": "v3.21.0", "files": {"Tools/pace_record.py": b'PROJECTS_DIR = "1 Projects"'}}
        knows = {"tag": "v3.22.0", "files": {"Tools/pace_record.py": pu.INFO_READER}}
        self.assertEqual(pu.info_stop(self.pace, older), "")
        self.new("kowhai", "Kowhai Books")
        self.assertIn("Install Pace 3.22.0 or later instead", pu.info_stop(self.pace, older))
        self.assertEqual(pu.info_stop(self.pace, knows), "")
        self.assertIn("Project info/", pu.PROTECTED)
        self.assertIn(pu.INFO_READER, (PACE_FOLDER / "Product/Tools/pace_record.py").read_bytes())


class ExampleTests(unittest.TestCase):
    def test_the_example_and_a_new_pace_folder_are_laid_out_as_from_3_22(self):
        self.assertTrue((PACE_FOLDER / INFO / ".gitkeep").is_file())  # a new Pace folder starts with Project info/
        with tempfile.TemporaryDirectory() as temp:
            copy = Path(temp) / "example"
            shutil.copytree(EXAMPLE, copy, ignore=shutil.ignore_patterns("__pycache__"))
            out, code = run(pr, "--pace", str(copy), "projects")
            self.assertEqual((out["status"], code), ("listed", 0), out)
            self.assertTrue(out["projects"])
            self.assertEqual({(entry["layout"], entry["found"]) for entry in out["projects"]}, {("info", "same")})
            self.assertEqual((out["issues"], out["folders_without_id"]), ([], []))
            self.assertFalse(list((copy / "1 Projects").rglob(pr.PROJECT_FILE)))
            self.assertFalse([path for path in (copy / "1 Projects").rglob("*") if pr.is_working_dir(path.name)])
            out, code = run(pf, "shorten", "preview", "--pace", str(copy))
            self.assertEqual((out["status"], code), ("nothing-to-move", 0), out)


if __name__ == "__main__":
    unittest.main()
