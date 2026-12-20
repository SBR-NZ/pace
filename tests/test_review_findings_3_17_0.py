"""The independent review of 3.17.0 at 6f51828. Each finding has a test here that fails on that commit, except where a
class says it was found by one of the review's mutants: then it fails on that mutant, which the class names.

Invented data only, in temporary folders.
"""

from __future__ import annotations

import ast
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import types
import unittest
from unittest import mock

sys.dont_write_bytecode = True  # keep PACE's Product folder free of cache files

from test_folder_numbers import Case, pc, pr
from test_names_and_needs import ROOT, GetCase, check, findings, get, project

TOOLS = ROOT / "PACE/Product/Tools"
HELP = ROOT / "PACE/Product/Help"


def flat(path: Path) -> str:
    return " ".join(path.read_text(encoding="utf-8").split())


def without_time_zones(code: str, *args: str) -> subprocess.CompletedProcess:
    """Run code in a new Python that cannot read time zones, as Windows' Python cannot until its tzdata package is
    installed: it has no time zone folder to read, and no tzdata package."""
    env = dict(os.environ, PYTHONTZPATH="", PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run([sys.executable, "-c", "import sys\nsys.modules['tzdata'] = None\n" + code, *args], env=env,
                          capture_output=True, encoding="utf-8", errors="replace", timeout=300)


def moved_away(case: Case) -> None:
    """Dezember Feier made, then moved into 99. Archive/ with its number. Made before 3.22.0, so its Pace project.md is
    in its folder and goes with it."""
    project(case.pace, "feier-2025", "01. Dezember Feier")
    (case.pace / "1 Projects/99. Archive").mkdir()
    (case.pace / "1 Projects/01. Dezember Feier").rename(case.pace / "1 Projects/99. Archive/01. Dezember Feier")


class FolderBesideTests(Case):
    """Finding 1 (medium): project-new skipped its name check whenever a folder of that name sat beside, so a folder of
    the owner's own, or one left empty where a moved project was, became a second project of that name, even with the
    other's old name and number."""

    def test_a_folder_left_where_the_other_was_does_not_let_its_name_through(self):
        moved_away(self)
        for beside in ("01. Dezember Feier", "Dezember Feier", "dezember feier"):
            with self.subTest(beside=beside):
                folder = self.pace / "1 Projects" / beside
                folder.mkdir()
                if beside == "Dezember Feier":
                    (folder / "Guest list.txt").write_text("Invented guests.\n", encoding="utf-8")
                out, code = self.new("feier-2026", "Dezember Feier")
                self.assertEqual((out["status"], code), ("not-saved", 1), out)
                self.assertIn("another project with no parent is already named Dezember Feier: 1 Projects/99. Archive/"
                              "01. Dezember Feier (id feier-2025).", out["message"])
                self.assertIn(f"1 Projects/{beside}/ has that name too, and is not a project: ask the owner what it is.",
                              out["message"])
                self.assertFalse((folder / pr.PROJECT_FILE).exists())
                shutil.rmtree(folder)


class ProjectBesideTests(Case):
    """Found by mutant R1, which checked the name even when the folder beside is a project: a folder beside that is
    already a project, this one or another, is still left to the checks after the name, as before 3.17.0."""

    def test_a_project_beside_is_found_again_or_reported_as_a_conflict(self):
        moved_away(self)
        project(self.pace, "feier-2026", "01. Dezember Feier")  # made by hand, as before 3.17.0
        out, code = self.new("feier-2026", "Dezember Feier")
        self.assertEqual((out["status"], code), ("already-saved", 0), out)
        out, code = self.new("feier-2027", "Dezember Feier")
        self.assertEqual((out["status"], code), ("conflict", 1), out)
        self.assertIn("1 Projects/01. Dezember Feier is already the folder of project feier-2026", out["message"])


class PartialScanTests(Case):
    """Finding 3: project-new looked for a project of the same id or name only among those the scan read, and said
    nothing of the folders it could not, such as one past the scan's limits or a Pace project.md it could not read."""

    def test_a_project_where_the_scan_did_not_look_may_have_been_missed_and_that_is_said(self):
        archive = self.pace / "1 Projects/99. Archive"
        for index in range(pr.MAX_FOLDERS_INSIDE_UNNAMED):
            (archive / f"{index:03d} old job").mkdir(parents=True)
        project(self.pace, "feier-2025", "99. Archive/Dezember Feier")
        out, code = self.new("feier-2026", "Dezember Feier")
        self.assertEqual((out["status"], code), ("saved", 0), out)
        self.assertEqual(out["not_read"], ["1 Projects/99. Archive"])
        self.assertIn("Not all of 1 Projects/ and Project info/ could be checked, such as 1 Projects/99. Archive/, so a "
                      "project there with this id or name may have been missed.", out["message"])
        out, code = self.new("garden", "Garden plans")
        self.assertEqual(out.get("not_read"), ["1 Projects/99. Archive"], out)

    def test_a_project_file_that_cannot_be_read_is_said_too(self):
        broken = self.pace / "1 Projects/99. Archive/Dezember Feier"
        broken.mkdir(parents=True)
        (broken / pr.PROJECT_FILE).write_text("Invented notes, not a project file.\n", encoding="utf-8")
        out, code = self.new("feier-2026", "Dezember Feier")
        self.assertEqual((out["status"], code), ("saved", 0), out)
        self.assertEqual(out["not_read"], ["1 Projects/99. Archive/Dezember Feier"])

    def test_nothing_is_said_when_every_folder_was_read(self):
        out, code = self.new("garden", "Garden plans")
        self.assertEqual((out["status"], code), ("saved", 0), out)
        self.assertNotIn("not_read", out)
        self.assertNotIn("could be checked", out["message"])


class EmptyParentTests(Case):
    """Finding 4: a Pace project.md with no parent line, or an empty one, is read with parent "", which neither the name
    check nor the health check took for none, though pages show such a project at the top."""

    def test_a_project_with_no_parent_written_is_one_with_no_parent(self):
        for line in (None, ""):
            with self.subTest(parent=line):
                twin = project(self.pace, "feier-2025", "99. Archive/01. Dezember Feier", parent=line)
                out, code = self.new("feier-2026", "Dezember Feier")
                self.assertEqual((out["status"], code), ("not-saved", 1), out)
                self.assertIn("another project with no parent is already named Dezember Feier", out["message"])
                project(self.pace, "feier-2026", "01. Dezember Feier")
                [item] = findings(check(self.pace), "project-names")
                self.assertIn("2 projects with no parent are named Dezember Feier", item["message"])
                shutil.rmtree(twin)
                shutil.rmtree(self.pace / "1 Projects/01. Dezember Feier")


class NameWarningTests(Case):
    """Finding 5: the name warning counted folders as projects, and its fix did not say which project to rename, though
    only renaming the later one stops the earlier one's recorded paths leading into it."""

    def test_projects_are_counted_once_and_the_later_one_is_named(self):
        made = "2025-11-03T10:00:00+13:00"
        project(self.pace, "feier-2025", "99. Archive/01. Dezember Feier", created=made)
        project(self.pace, "feier-2025", "98. Copy/Dezember Feier", created=made)
        project(self.pace, "feier-2026", "01. Dezember Feier")
        [item] = findings(check(self.pace), "project-names")
        self.assertIn("2 projects with no parent are named Dezember Feier: 1 Projects/01. Dezember Feier/, "
                      "1 Projects/98. Copy/Dezember Feier/, 1 Projects/99. Archive/01. Dezember Feier/.", item["message"])
        self.assertIn("rename 1 Projects/01. Dezember Feier/, made after feier-2025, keeping its number, such as by "
                      "adding a year, so paths recorded for feier-2025 no longer lead into it.", item["fix"])

    def test_several_made_later_are_all_named(self):
        project(self.pace, "feier-2025", "99. Archive/01. Dezember Feier", created="2025-11-03T10:00:00+13:00")
        project(self.pace, "feier-2026", "01. Dezember Feier")
        project(self.pace, "feier-2027", "Kowhai/Dezember Feier", created="2027-01-05T10:00:00+13:00")
        [item] = findings(check(self.pace), "project-names")
        self.assertIn("3 projects with no parent are named Dezember Feier", item["message"])
        self.assertIn("rename 1 Projects/01. Dezember Feier/, 1 Projects/Kowhai/Dezember Feier/, made after feier-2025, "
                      "keeping each number, such as by adding a year, so paths recorded for feier-2025 no longer lead "
                      "into them.", item["fix"])

    def test_without_dates_to_go_by_the_fix_says_how_to_choose(self):
        project(self.pace, "feier-2025", "99. Archive/01. Dezember Feier", created="last December")
        project(self.pace, "feier-2026", "01. Dezember Feier")
        [item] = findings(check(self.pace), "project-names")
        self.assertIn("On the owner's yes, rename all but the one made first, keeping each number, such as by adding a "
                      "year, so paths recorded for the first no longer lead into the others.", item["fix"])


class OneProjectTwoFoldersTests(Case):
    """Found by mutant C2, which warned of one id in two folders as two projects of one name: that is one project,
    which the warning for an id used twice already names."""

    def test_one_project_in_two_folders_is_not_two_of_one_name(self):
        project(self.pace, "feier-2025", "99. Archive/01. Dezember Feier")
        project(self.pace, "feier-2025", "01. Dezember Feier")
        out = check(self.pace)
        self.assertEqual(findings(out, "project-names"), [])
        self.assertTrue(any("feier-2025" in item["message"] for item in out["findings"]), out["findings"])


class RefusalWordingTests(Case):
    """Finding 6: the refusal named the project as typed rather than the one there, said a project whose folder sits in
    another client was inside this one, and said a record's path cannot tell the two apart, though their paths differ."""

    def test_the_refusal_names_the_project_there_and_what_could_go_wrong(self):
        moved_away(self)
        out, _ = self.new("feier-2026", "DEZEMBER FEIER")
        self.assertIn("is already named Dezember Feier:", out["message"])
        self.assertNotIn("DEZEMBER", out["message"])
        self.assertNotIn("cannot tell them apart", out["message"])
        self.assertIn("Pages would show the two alike, and the new folder could get the other's old number, so paths "
                      "recorded for the other would lead into it.", out["message"])

    def test_a_project_of_the_parent_by_its_record_is_called_one_of_it(self):
        self.new("kowhai", "Kowhai Books")
        self.new("lodge", "Lodge")
        project(self.pace, "kowhai-web", "02. Lodge/02. Website", parent="kowhai")
        out, _ = self.new("kowhai-web-2027", "Website", "kowhai")
        self.assertIn("another project of Kowhai Books is already named Website: 1 Projects/02. Lodge/02. Website "
                      "(id kowhai-web).", out["message"])
        self.assertNotIn("inside Kowhai Books", out["message"])


class GitTests(Case):
    """Finding 7: "git found" meant only that a file named git was on the PATH, such as a Mac's stand-in before Apple's
    Command Line Tools are installed, which cannot run an update and opens a window offering them when it is run."""

    def test_a_git_that_does_not_run_is_said(self):
        with mock.patch.object(pc.subprocess, "run", return_value=subprocess.CompletedProcess(["git"], 1)):
            out = check(self.pace)
        [item] = findings(out, "this-computer")
        self.assertIn("git is on this computer but did not run", item["message"])
        self.assertIn("git does not run", " ".join(out["checked"]))

    def test_a_mac_s_stand_in_git_is_said_and_never_run(self):
        ran = []

        def run(command, **_):
            ran.append(command[0])
            return subprocess.CompletedProcess(command, 2 if command[0] == "xcode-select" else 0)

        with mock.patch.object(pc.platform, "system", return_value="Darwin"), \
                mock.patch.object(pc.shutil, "which", return_value="/usr/bin/git"), \
                mock.patch.object(pc.subprocess, "run", side_effect=run):
            out = check(self.pace)
        self.assertEqual(ran, ["xcode-select"])
        [item] = findings(out, "this-computer")
        self.assertIn("git on this Mac is only Apple's stand-in until its Command Line Tools are installed", item["message"])
        self.assertIn("`xcode-select --install`", item["fix"])
        self.assertIn("git only Apple's stand-in", " ".join(out["checked"]))

    def test_a_mac_with_apple_s_tools_runs_its_git(self):
        ran = []

        def run(command, **_):
            ran.append(command[0])
            return subprocess.CompletedProcess(command, 0)

        with mock.patch.object(pc.platform, "system", return_value="Darwin"), \
                mock.patch.object(pc.shutil, "which", return_value="/usr/bin/git"), \
                mock.patch.object(pc.subprocess, "run", side_effect=run):
            out = check(self.pace)
        self.assertEqual(ran, ["xcode-select", "git"])
        self.assertEqual(findings(out, "this-computer"), [])


class OldPythonTimeZoneTests(Case):
    """Finding 8: on Python 3.8 the time zone warning's fix said to install tzdata, which cannot help there."""

    def test_on_python_3_8_the_fix_is_a_newer_python(self):
        with mock.patch.object(pc.pr, "ZoneInfo", None):
            out = check(self.pace)  # Pace.md names Pacific/Auckland
        [item] = findings(out, "time-zone")
        self.assertIn("run Pace's tools with Python 3.9 or later", item["fix"])
        self.assertNotIn("tzdata", item["fix"])


class OldPythonOnceTests(Case):
    """Found by mutants C6, which caught only KeyError around the time zone probe, so Python 3.8, where there is no
    ZoneInfo to call, stopped the health check, as would any other failure to read a time zone; and C7, which also gave
    the time zone note on Python 3.8, though tzdata cannot help there: it is said once, by the warning to use a newer
    Python."""

    def setUp(self):
        super().setUp()
        text = (self.pace / "Pace.md").read_text(encoding="utf-8").replace("Time zone: Pacific/Auckland\n", "")
        (self.pace / "Pace.md").write_text(text, encoding="utf-8")

    def test_any_failure_to_read_a_time_zone_means_they_cannot_be_read(self):
        for error in (KeyError("No time zone found with key UTC"), ValueError("Invalid TZif file: magic not found"),
                      OSError(5, "Input/output error")):
            with self.subTest(error=type(error).__name__):
                with mock.patch.object(pc.pr, "ZoneInfo", side_effect=error):
                    out = check(self.pace)
                [item] = findings(out, "this-computer")
                self.assertIn("This computer's Python cannot read time zones", item["message"])

    def test_python_3_8_is_said_once(self):
        found = pc.Findings()
        with mock.patch.object(pc.pr, "ZoneInfo", None), \
                mock.patch.object(pc, "sys", types.SimpleNamespace(version_info=(3, 8, 20))):
            pc.check_this_computer(self.pace, found)
        said = [item for item in found.items if item["check"] == "this-computer"]
        self.assertEqual([(item["level"], "Python 3.8" in item["message"]) for item in said], [("warning", True)])
        self.assertIn("time zones not readable", " ".join(found.checked))


class RealTimeZoneTests(Case):
    """Found by mutants G3, which let a time zone that cannot be found stop get-pace.py after the copy, and G4, which
    never tried a time zone: until now, time zones that cannot be read were only ever mocked. Here a new Python has no
    time zone folder and no tzdata package, as on Windows before tzdata is installed."""

    def test_get_pace_finds_time_zones_cannot_be_read(self):
        code = ("import importlib.util\n"
                "spec = importlib.util.spec_from_file_location('get_pace_without_zones', sys.argv[1])\n"
                "get = importlib.util.module_from_spec(spec)\n"
                "spec.loader.exec_module(get)\n"
                "print(get.reads_time_zones())\n")
        done = without_time_zones(code, str(ROOT / "get-pace.py"))
        self.assertEqual(done.stdout.strip(), "False", done.stderr)

    def test_the_health_check_finds_it_too(self):
        text = (self.pace / "Pace.md").read_text(encoding="utf-8").replace("Time zone: Pacific/Auckland\n", "")
        (self.pace / "Pace.md").write_text(text, encoding="utf-8")
        code = ("import runpy\n"
                "sys.argv = [sys.argv[1], '--pace', sys.argv[2]]\n"
                "runpy.run_path(sys.argv[0], run_name='__main__')\n")
        done = without_time_zones(code, str(TOOLS / "pace_check.py"), str(self.pace))
        out = json.loads(done.stdout)
        [item] = findings(out, "this-computer")
        self.assertIn("This computer's Python cannot read time zones", item["message"])
        self.assertIn("time zones not readable", " ".join(out["checked"]))


class TimeZoneLineAfterCopyTests(GetCase):
    """Found by mutant G5, which said time zones cannot be read before the copy as well: the line comes after the copy,
    once there is a PACE folder for it to be about."""

    def test_the_time_zone_line_comes_after_the_copy(self):
        with mock.patch.object(get, "reads_time_zones", return_value=False):
            code, said = self.get()
        self.assertEqual(code, 0, said)
        self.assertEqual(said.count("cannot read time zones"), 1, said)
        self.assertGreater(said.index("cannot read time zones"), said.index("Copied PACE from release"), said)


class OldestPythonTests(GetCase):
    """Finding 9: get-pace.py read Pace's updater before checking the Python, and its annotations import from __future__
    cannot be read by Python 3.6 at all, so a Python older than 3.7 stopped with a SyntaxError instead of saying why."""

    def test_the_python_is_checked_before_the_updater_is_read(self):
        code = ("import runpy, sys\n"
                "sys.version_info = (3, 6, 15)\n"
                "try:\n"
                "    runpy.run_path(sys.argv[1], run_name='__main__')\n"
                "finally:\n"
                "    print('updater read:', 'pace_update_for_download' in sys.modules)\n")
        done = subprocess.run([sys.executable, "-B", "-c", code, str(ROOT / "get-pace.py"), "--to", str(self.place),
                               "--repo", str(self.repo.path)], capture_output=True, encoding="utf-8", errors="replace",
                              timeout=300)
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn("Not copied: Pace needs Python 3.9 or later, and this is Python 3.6.", done.stdout)
        self.assertIn("updater read: False", done.stdout)
        self.assertFalse((self.place / "PACE").exists())

    def test_python_3_6_can_read_get_pace(self):
        tree = ast.parse((ROOT / "get-pace.py").read_text(encoding="utf-8"))
        futures = [alias.name for node in tree.body if isinstance(node, ast.ImportFrom) and node.module == "__future__"
                   for alias in node.names]
        self.assertEqual(futures, [], "Python 3.6 cannot read an annotations import from __future__")


class HelpTests(unittest.TestCase):
    """Finding 2 (medium): the help said listing projects reports two projects of one name, which only the health
    check does. Finding 10: the help's steps for making a project by hand checked only the id, and pace_record.py still
    said Python 3.8."""

    def test_the_help_says_which_tool_names_a_shared_name(self):
        text = flat(HELP / "projects.md")
        listing = text.split("Listing projects reports, rather than guesses:")[1].split("A record whose project id")[0]
        self.assertNotIn("one name", listing)
        self.assertIn("The health check also warns of two projects with one parent and one name", text)

    def test_by_hand_the_name_is_checked_too(self):
        by_hand = flat(HELP / "projects.md").split("By hand: check")[1].split(", create the folder")[0]
        self.assertIn("the same name", by_hand)

    def test_no_tool_says_python_3_8_will_do(self):
        for path in sorted(TOOLS.glob("*.py")):
            with self.subTest(tool=path.name):
                self.assertNotIn("from 3.8 on", path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
