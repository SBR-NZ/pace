"""Release 3.17.0: one name per project inside its parent, and what this computer needs said up front, by the health
check and by get-pace.py. Each test here fails on 3.16.2 (39638e9), except where its class says otherwise.

Invented data only, in temporary folders.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.dont_write_bytecode = True  # keep PACE's Product folder free of cache files

from test_archive import run
from test_folder_numbers import Case, pc
from test_updates import GIT_ENV, Repo

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("get_pace_for_needs", ROOT / "get-pace.py")
get = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(get)


def project(pace: Path, pid: str, folder: str, parent: str | None = "none",
            created: str = "2026-08-01T09:00:00+12:00") -> Path:
    """A project folder made by hand, as the owner may, with any name; parent None leaves its line out."""
    where = pace / "1 Projects" / folder
    (where / "01. Documents").mkdir(parents=True, exist_ok=True)
    parent_line = "" if parent is None else f"parent: {parent}\n"
    (where / "Pace project.md").write_text(f"---\nformat: project-1\nid: {pid}\n{parent_line}created: {created}\n"
                                           "by: Test\n---\n\nInvented work.\n", encoding="utf-8")
    return where


def check(pace: Path) -> dict:
    return run(pc, "--pace", str(pace))[0]


def findings(out: dict, kind: str) -> list:
    return [item for item in out["findings"] if item["check"] == kind]


class OneNameTests(Case):
    """project-new made a project with the name of another inside the same parent whose folder had moved, such as into
    99. Archive/, so the two looked the same on every page and the new one could take the old one's number too."""

    def test_a_name_another_project_in_the_parent_has_is_refused_wherever_it_is(self):
        project(self.pace, "feier-2025", "01. Dezember Feier")  # made before 3.22.0: its Pace project.md goes with it
        (self.pace / "1 Projects/99. Archive").mkdir()
        (self.pace / "1 Projects/01. Dezember Feier").rename(self.pace / "1 Projects/99. Archive/01. Dezember Feier")
        for name in ("Dezember Feier", "dezember feier"):
            with self.subTest(name=name):
                out, code = self.new("feier-2026", name)
                self.assertEqual((out["status"], code), ("not-saved", 1), out)
                self.assertIn("another project with no parent is already named Dezember Feier: 1 Projects/99. Archive/"
                              "01. Dezember Feier (id feier-2025).", out["message"])
                self.assertEqual(out["same_name"], ["1 Projects/99. Archive/01. Dezember Feier"])
                self.assertFalse((self.pace / "1 Projects/01. Dezember Feier").exists())
        self.assertEqual(self.new("feier-2026", "Dezember Feier 2026")[0]["status"], "saved")

    def test_a_project_whose_folder_was_moved_by_hand_keeps_its_name(self):
        # From 3.22.0 its Pace project.md stays in Project info/ when its folder is moved by hand, so its folder is not
        # found, never guessed, and the name is refused, naming where its folder should be.
        self.assertEqual(self.new("feier-2025", "Dezember Feier")[0]["folder"], "1 Projects/01. Dezember Feier")
        (self.pace / "1 Projects/99. Archive").mkdir()
        (self.pace / "1 Projects/01. Dezember Feier").rename(self.pace / "1 Projects/99. Archive/01. Dezember Feier")
        out, code = self.new("feier-2026", "Dezember Feier")
        self.assertEqual((out["status"], code), ("not-saved", 1), out)
        self.assertIn("another project with no parent is already named Dezember Feier: 1 Projects/01. Dezember Feier "
                      "(id feier-2025).", out["message"])
        self.assertFalse((self.pace / "1 Projects/01. Dezember Feier").exists())

    def test_inside_a_client_too(self):
        self.new("kowhai", "Kowhai Books")
        self.new("kowhai-web", "Website", "kowhai")
        client = self.pace / "1 Projects/01. Kowhai Books"
        (client / "Old work").mkdir()
        (client / "02. Website").rename(client / "Old work/02. Website")
        out, code = self.new("kowhai-web-2027", "Website", "kowhai")
        self.assertEqual((out["status"], code), ("not-saved", 1), out)
        # Moved by hand, its folder is not found, and the name is refused, naming where its folder should be.
        self.assertIn("another project of Kowhai Books is already named Website: 1 Projects/01. Kowhai Books/02. Website "
                      "(id kowhai-web).", out["message"])


class SameNameElsewhereTests(Case):
    """What stays as it was, so this class passes on 3.16.2 too: the same name inside different parents, and the same
    command repeated."""

    def test_the_same_name_in_another_parent_and_the_same_command_again_are_fine(self):
        for client in ("kowhai", "lodge"):
            self.new(client, client.title())
            out, code = self.new(f"{client}-budget", "Budget 2027", client)
            self.assertEqual((out["status"], code), ("saved", 0), out)
        out, code = self.new("lodge-budget", "Budget 2027", "lodge")
        self.assertEqual((out["status"], code), ("already-saved", 0), out)


class SharedNameCheckTests(Case):
    """The health check said nothing of two projects inside one parent with one name, as an owner can make by hand."""

    def test_two_projects_in_one_parent_with_one_name_are_named(self):
        project(self.pace, "feier-2025", "99. Archive/Dezember Feier", created="2025-11-03T10:00:00+13:00")
        project(self.pace, "feier-2026", "01. Dezember Feier")
        project(self.pace, "kowhai", "02. Kowhai Books")
        project(self.pace, "kowhai-budget", "02. Kowhai Books/02. Budget 2027", parent="kowhai")
        project(self.pace, "lodge", "03. Lodge")
        project(self.pace, "lodge-budget", "03. Lodge/02. Budget 2027", parent="lodge")
        [item] = findings(check(self.pace), "project-names")
        self.assertEqual(item["level"], "warning")
        self.assertEqual(item["files"], ["1 Projects/01. Dezember Feier", "1 Projects/99. Archive/Dezember Feier"])
        self.assertIn("2 projects with no parent are named Dezember Feier", item["message"])
        self.assertIn("rename 1 Projects/01. Dezember Feier/, made after feier-2025, keeping its number", item["fix"])


class ThisComputerTests(Case):
    """What this computer lacks for Pace was said only once it was needed, if at all: time zones only after Pace.md
    named one, git only when an update ran, an old Python not at all."""

    def no_time_zone_line(self) -> None:
        text = (self.pace / "Pace.md").read_text(encoding="utf-8").replace("Time zone: Pacific/Auckland\n", "")
        (self.pace / "Pace.md").write_text(text, encoding="utf-8")

    def test_time_zones_that_cannot_be_read_are_said_before_a_zone_is_named(self):
        self.no_time_zone_line()
        with mock.patch.object(pc.pr, "ZoneInfo", side_effect=KeyError("No time zone found with key UTC")):
            out = check(self.pace)
        [item] = findings(out, "this-computer")
        self.assertEqual(item["level"], "note")
        self.assertIn("cannot read time zones", item["message"])
        self.assertIn("python -m pip install tzdata", item["fix"])
        self.assertIn("This computer: Python", " ".join(out["checked"]))

    def test_a_named_zone_that_cannot_be_read_is_said_once(self):
        with mock.patch.object(pc.pr, "ZoneInfo", side_effect=KeyError("No time zone found")):
            out = check(self.pace)
        self.assertEqual(findings(out, "this-computer"), [])
        [item] = findings(out, "time-zone")
        self.assertIn("python -m pip install tzdata", item["fix"])

    def test_missing_git_is_said(self):
        nothing = self.pace.parent / "no programs"
        nothing.mkdir()
        with mock.patch.dict(os.environ, {"PATH": str(nothing)}):
            out = check(self.pace)
        [item] = findings(out, "this-computer")
        self.assertIn("git is not installed on this computer", item["message"])
        self.assertIn("git not found", " ".join(out["checked"]))

    def test_an_old_python_is_said(self):
        found = pc.Findings()
        with mock.patch.object(pc, "sys", types.SimpleNamespace(version_info=(3, 8, 20))):
            pc.check_this_computer(self.pace, found)
        [item] = [item for item in found.items if item["check"] == "this-computer"]
        self.assertEqual(item["level"], "warning")
        self.assertIn("Python 3.8", item["message"])

    def test_nothing_is_said_when_this_computer_has_all_it_needs(self):
        out = check(self.pace)
        self.assertEqual(findings(out, "this-computer"), [])
        self.assertIn("time zones readable, git runs", " ".join(out["checked"]))


class GetCase(unittest.TestCase):
    """A release repository with one invented release, and a place to copy it to."""

    def setUp(self):
        self._temp = tempfile.TemporaryDirectory(prefix="pace-get-needs-")
        self.base = Path(self._temp.name)
        self.env = mock.patch.dict("os.environ", GIT_ENV)
        self.env.start()
        self.repo = Repo(self.base / "releases")
        self.repo.write("PACE/Pace.md", "# Invented copy\n")
        self.repo.write("PACE/Record/.gitkeep", "")
        self.repo.commit("Invented release")
        self.repo.tag("v3.17.0")
        self.place = self.base / "chosen place"
        self.place.mkdir()

    def tearDown(self):
        self.env.stop()
        self._temp.cleanup()

    def get(self) -> tuple:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = get.main(["--to", str(self.place), "--repo", str(self.repo.path)])
        return code, output.getvalue()


class GetPaceTests(GetCase):
    """get-pace.py found an old Python only when something failed partway, and never said time zones could not be
    read, though Pace's date searches and overview need them."""

    def test_an_old_python_stops_before_anything_is_fetched(self):
        with mock.patch.object(get, "sys", types.SimpleNamespace(version_info=(3, 8, 20))), \
                mock.patch.object(get.update, "latest_release", side_effect=AssertionError("fetched")):
            code, said = self.get()
        self.assertEqual(code, 1)
        self.assertIn("Not copied: Pace needs Python 3.9 or later, and this is Python 3.8.", said)
        self.assertFalse((self.place / "PACE").exists())

    def test_time_zones_that_cannot_be_read_are_said_after_the_copy(self):
        for readable in (False, True):
            with self.subTest(readable=readable):
                for path in sorted(self.place.rglob("*"), reverse=True):
                    path.unlink() if path.is_file() else path.rmdir()
                with mock.patch.object(get, "reads_time_zones", return_value=readable):
                    code, said = self.get()
                self.assertEqual(code, 0, said)
                self.assertEqual("cannot read time zones yet" in said, not readable)
        self.assertTrue(get.reads_time_zones() or sys.platform.startswith("win"))


if __name__ == "__main__":
    unittest.main()
