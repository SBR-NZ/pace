"""Files and versions: Pace.md and projects help agree, and the help's own example works. Before 3.22.0 the section was
Documents and versions, and its old link still leads to it.

Invented data only, in temporary Pace folders.
"""

from datetime import date, datetime, timezone
from pathlib import Path
import hashlib
import re
import shlex
import sys
import unittest
from unittest import mock

sys.dont_write_bytecode = True  # keep PACE's Product folder free of cache files

from test_records import BUDGET, BUDGET_DIR, EXAMPLE, HELP, PACE_FOLDER, PaceFolder, pr

PROJECTS_HELP = HELP / "projects.md"
HEADING = "## Files and versions"
LINK = "[Files and versions](Product/Help/projects.md#files-and-versions)"
OLD_ANCHOR = '<a id="documents-and-versions"></a>'  # what Pace.md linked to before 3.22.0
COPY_NAME = re.compile(r"^(\d{4}-\d{2}-\d{2}) (.+) v([1-9][0-9]*)\.([A-Za-z0-9]+)$")


def versions_section():
    text = PROJECTS_HELP.read_text(encoding="utf-8")
    match = re.search(rf"^{HEADING}\n.*?(?=^## |\Z)", text, re.S | re.M)
    return match.group(0) if match else ""


def pace_md_rule(root):
    """The working-file sentences on the Projects line of a Pace.md."""
    text = (root / "Pace.md").read_text(encoding="utf-8")
    line = next(l for l in text.splitlines() if l.startswith("- `1 Projects/` - "))
    return line[line.index("Each piece of work has one working file"):]


class RuleTests(unittest.TestCase):
    def test_both_pace_md_files_carry_the_same_rule_and_link(self):
        # Only Pace.md is read at the start of a chat, so it says where the working file is and when a version is kept.
        rules = [pace_md_rule(root) for root in (PACE_FOLDER, EXAMPLE)]
        self.assertEqual(rules[0], rules[1])
        for phrase in ("one working file", "under a name that stays the same", "sent, presented, filed or signed off",
                       "a dated copy goes in `Final/`, which holds the latest of each thing",
                       "the copy it replaces goes to `Archive/`", "What other people sent is kept unchanged in `Sources/`",
                       "A project not moved over yet keeps its files in `01. Documents/`"):
            self.assertIn(phrase, rules[0])
        self.assertTrue(rules[0].endswith(f"The detail is in {LINK}."))
        text = PROJECTS_HELP.read_text(encoding="utf-8")
        self.assertIn(f"\n{HEADING}\n{OLD_ANCHOR}\n", text)  # so a Pace.md still linking to the old section finds it

    def test_help_holds_each_rule_pace_md_points_to(self):
        section = versions_section()
        self.assertTrue(section, "projects help has no Files and versions section")
        for phrase in (
            "sent, presented, filed or signed off",  # the same moments Pace.md names
            "`YYYY-MM-DD <name> v<N>.<extension>`",
            "never a copy in `Final/` or `Archive/`",
            "`Final/` holds only the latest version of each thing",
            "the copy it replaces moves to the project's `Archive/`",
            "in `Sources/`, never edited",
            "**Which version went out last?** The newest copy of it in `Final/`.",
            "Saving as you work does not make a version",
            "Never overwrite",
            "Open the copy again",
            "is never edited or replaced, and only the record tool moves one",
            "a `result` record",
            "keep-version --tidy",
            "out of file names",
            "(confirmations.md)",
            "Do not keep a list of which file is current",
            "cannot update a working file",
            "versions in git",
            "(repositories.md)",
        ):
            self.assertIn(phrase, section)

    def test_the_layout_example_follows_the_naming_rule(self):
        block = re.search(r"```text\n(\d\d\. [^\n]*/\n.*?)```", versions_section(), re.S).group(1)
        lines = [line.split("<-")[0].rstrip() for line in block.splitlines()[1:]]
        working = [line.strip() for line in lines if re.match(r"^  \S", line) and not line.endswith("/")]
        self.assertEqual(working, ["Budget 2027.xlsx"])
        self.assertIn("  Final/", lines)
        self.assertIn("  Archive/", lines)
        held, place = {"Final": [], "Archive": []}, None
        for line in lines:
            if line in ("  Final/", "  Archive/"):
                place = line.strip().rstrip("/")
            elif line.startswith("    "):
                held[place].append(line.strip())
        numbers_by_day = {}
        for where, names in held.items():
            for name in names:
                match = COPY_NAME.match(name)
                self.assertIsNotNone(match, name)
                day, work, number, _ = match.groups()
                date.fromisoformat(day)
                self.assertEqual(work, Path(working[0]).stem, name)
                numbers_by_day.setdefault(day, set()).add(int(number))
        # Files that went out together share a date and a number; later days get higher numbers, from v1. Final/ holds
        # only the latest, and Archive/ what it replaced.
        self.assertTrue(all(len(numbers) == 1 for numbers in numbers_by_day.values()), numbers_by_day)
        numbers = [min(numbers_by_day[day]) for day in sorted(numbers_by_day)]
        self.assertEqual(numbers, list(range(1, len(numbers) + 1)))
        latest = {int(COPY_NAME.match(name).group(3)) for name in held["Final"]}
        self.assertEqual(latest, {max(numbers)})
        self.assertTrue(all(int(COPY_NAME.match(name).group(3)) < max(numbers) for name in held["Archive"]))


class HelpCommandTests(PaceFolder):
    def help_commands(self):
        block = re.search(r"```text\n(python3 Product/Tools/pace_record\.py keep-version .*?)```", versions_section(),
                          re.S).group(1)
        return [shlex.split(line)[2:] for line in block.strip().splitlines()]

    def keep(self, command, when):
        with mock.patch.object(pr, "now_utc", return_value=when):
            return self.run_tool(*command)

    def test_the_help_commands_keep_each_version_and_find_them(self):
        keep, find = self.help_commands()
        self.assertEqual((keep[0], find[0]), ("keep-version", "find"))
        working = self.pace / keep[keep.index("--file") + 1]
        # The help's working file sits at the top of this invented project's folder.
        self.assertEqual(working.parent, self.pace / BUDGET_DIR)
        self.assertEqual(pr.working_dir(working.parent), working.parent)
        self.assertEqual(find[find.index("--project") + 1], BUDGET)
        working.write_bytes(b"Invented budget workbook, version 1.")
        first_day = datetime(2026, 11, 3, 22, 0, tzinfo=timezone.utc)  # 4 November in Auckland
        out, code = self.keep(keep + ["--date", "2026-11-04"], first_day)
        self.assertEqual((out["status"], code), ("kept", 0), out)
        first_copy = self.pace / out["file"]
        self.assertEqual(out["file"], f"{BUDGET_DIR}/Final/2026-11-04 Budget 2027 v1.xlsx")
        self.assertEqual(first_copy.read_bytes(), working.read_bytes())

        # The record names the copy by its place in the Pace folder, spaces and all, with its fingerprint.
        fields, _, problems = pr.parse((self.record / f"{out['record']}.md").read_bytes())
        self.assertEqual(problems, [])
        fingerprint = hashlib.sha256(first_copy.read_bytes()).hexdigest()
        self.assertEqual(fields["source"], [f"{out['file']} sha256:{fingerprint}"])
        self.assertEqual((pr.one(fields, "kind"), fields["subject"]), ("result", ["Budget 2027"]))

        # A later version: Final/ then holds only it, and the copy it replaces moves to the project's Archive/.
        working.write_bytes(b"Invented budget workbook, version 2.")
        out, code = self.keep(keep + ["--date", "2026-11-18"], datetime(2026, 11, 17, 22, 0, tzinfo=timezone.utc))
        self.assertEqual((out["status"], code), ("kept", 0), out)
        self.assertEqual(out["file"], f"{BUDGET_DIR}/Final/2026-11-18 Budget 2027 v2.xlsx")
        self.assertEqual(sorted(p.name for p in (self.pace / BUDGET_DIR / "Final").iterdir()),
                         ["2026-11-18 Budget 2027 v2.xlsx"])
        archived = self.pace / BUDGET_DIR / "Archive/2026-11-04 Budget 2027 v1.xlsx"
        self.assertEqual(archived.read_bytes(), b"Invented budget workbook, version 1.")
        # The record of version 1 still finds its copy, through the move list.
        self.assertEqual(pr.followed_path(self.pace, fields["source"][0].rpartition(" sha256:")[0], fingerprint),
                         (archived.resolve(), "move list"))
        out, code = self.run_tool(*find)
        self.assertEqual(code, 0, out)
        requests = [found["request"] for found in out["records"]]
        self.assertEqual(len(requests), 2, out["records"])
        self.assertEqual(requests, sorted(requests, reverse=True))  # newest first
        self.assertEqual(requests[1], fields["request"][0])
        self.assertTrue(out["coverage"]["complete"])

        # An edit to a kept copy shows: its fingerprint no longer matches the one in its record.
        archived.write_bytes(b"Invented budget workbook, edited after it went out.")
        self.assertNotEqual(hashlib.sha256(archived.read_bytes()).hexdigest(), fingerprint)


if __name__ == "__main__":
    unittest.main()
