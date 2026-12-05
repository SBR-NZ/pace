"""The second independent review of 3.17.0, at e809bba. Each finding, and each of the two mismatches with records help
fixed with them, has a test here that fails on that commit.

Invented data only, in temporary folders.
"""

from __future__ import annotations

import codecs
import contextlib
import datetime as dt
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.dont_write_bytecode = True  # keep PACE's Product folder free of cache files

from test_overview_tool import Folder
from test_records import BUDGET, BUDGET_DIR, DOCS, HELP, ROOT, PaceFolder, at, pr

TOOLS = ROOT / "PACE/Product/Tools"
ADD_INS = ROOT / "PACE/Product/Pace add-ins"
MARK = "<!-- Your lines go below this one. Pace updates never change them. -->"
SPEC = {"project": BUDGET, "kind": "note", "subject": ["Rēwi and Pītau"], "from": "agent", "by": "Test agent",
        "body": "Kōrero about the whānau figures: ā ē ī ō ū."}
STRAY = "- Time zone: use New Zealand time in every client email"  # a standing instruction, not the owner's zone


def flat(path: Path) -> str:
    return " ".join(path.read_text(encoding="utf-8").split())


def tool(name: str, *args: str, data: bytes = b"", env: dict | None = None) -> tuple:
    """Run one of Pace's tools in a new Python, as an assistant does, with data as its input: (its JSON result, or None
    when it printed something else, its exit code, what it wrote to stderr)."""
    env = dict(os.environ if env is None else env, PYTHONDONTWRITEBYTECODE="1")
    env.pop("PACE_FOLDER", None)  # only the folder each test names
    done = subprocess.run([sys.executable, "-B", str(TOOLS / name), *args], input=data, capture_output=True, env=env,
                          timeout=300)
    try:
        out = json.loads(done.stdout.decode("utf-8"))
    except ValueError:
        out = None
    return out, done.returncode, done.stderr.decode("utf-8", "replace")


def need_time_zones(case: unittest.TestCase) -> None:
    try:
        pr.ZoneInfo("Pacific/Auckland")
    except Exception:  # no zoneinfo, or Windows without the tzdata package
        case.skipTest("this computer's Python cannot read time zones")


def lines_of(body: str) -> list:
    return [line for line in body.splitlines() if line.strip()]


class SpecFromInputTests(PaceFolder):
    """Finding 1 (high): create --spec - read its input as text in this computer's own code page, which is cp1252 on
    most Windows computers, so a spec piped in as UTF-8 had its macrons turned into other letters ("Rēwi" was saved as
    "RÄ“wi" and read back as saved) or stopped on an error, and PowerShell's mark at the start stopped every spec."""

    def spec(self, **more) -> dict:
        return dict(SPEC, request=self.new_request(when=at()), **more)

    def piped(self, data: bytes, *args: str) -> tuple:
        """Run the record tool here with data as its input, which Python reads in cp1252, as on Windows."""
        with mock.patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO(data), encoding="cp1252")):
            return self.run_tool(*args)

    def read(self, request: str) -> dict:
        out, code = self.run_tool("read", "--request", request)
        self.assertEqual(code, 0, out)
        return out["record"]

    def test_a_spec_piped_in_keeps_every_letter_with_or_without_a_mark(self):
        for mark in (b"", codecs.BOM_UTF8):
            with self.subTest(mark=mark):
                spec = self.spec(body=f"{SPEC['body']} {len(mark)}")
                out, code = self.piped(mark + json.dumps(spec, ensure_ascii=False).encode("utf-8"), "create", "--spec", "-")
                self.assertEqual((out["status"], code), ("saved", 0), out)
                record = self.read(spec["request"])
                self.assertEqual(record["subjects"], ["Rēwi and Pītau"])
                self.assertEqual(lines_of(record["body"]), [spec["body"]])

    def test_a_body_piped_in_keeps_every_letter(self):
        request = self.new_request(when=at())
        out, code = self.piped("Kōrero from the pipe: ā ē ī ō ū.\n".encode("utf-8"), "create", "--request", request,
                               "--project", BUDGET, "--kind", "note", "--subject", "Hui", "--from", "agent",
                               "--by", "Test agent", "--body-file", "-")
        self.assertEqual((out["status"], code), ("saved", 0), out)
        self.assertEqual(lines_of(self.read(request)["body"]), ["Kōrero from the pipe: ā ē ī ō ū."])

    def test_input_that_is_not_utf8_is_refused_in_plain_words(self):
        before = self.record_files()
        spec = self.spec(subject=["Café"], body="Café figures.")
        out, code = self.piped(json.dumps(spec, ensure_ascii=False).encode("cp1252"), "create", "--spec", "-")
        self.assertEqual((out["status"], code), ("not-saved", 1), out)
        self.assertIn("the spec is not UTF-8 text; save it as UTF-8 and give it again", out["message"])
        self.assertEqual(self.record_files(), before)

    def test_input_handed_over_as_text_still_works(self):
        # A caller in the same Python can hand the tool text with no bytes beneath it.
        spec = self.spec()
        with mock.patch.object(sys, "stdin", io.StringIO(json.dumps(spec, ensure_ascii=False))):
            out, code = self.run_tool("create", "--spec", "-")
        self.assertEqual((out["status"], code), ("saved", 0), out)
        self.assertEqual(self.read(spec["request"])["subjects"], ["Rēwi and Pītau"])

    def test_through_a_pipe_into_a_new_python(self):
        spec = self.spec()
        out, code, err = tool("pace_record.py", "--pace", str(self.pace), "create", "--spec", "-",
                              data=json.dumps(spec, ensure_ascii=False).encode("utf-8"),
                              env=dict(os.environ, PYTHONIOENCODING="cp1252"))  # as Windows reads a pipe
        self.assertEqual((out and out["status"], code), ("saved", 0), (out, err))
        record = self.read(spec["request"])
        self.assertEqual((record["subjects"], lines_of(record["body"])), (["Rēwi and Pītau"], [SPEC["body"]]))


class CurrentAccountTests(PaceFolder):
    """Finding 2 (high): find marked a record as corrected only when its correction was on the same page, and newest
    first that is seldom so, so following every page of find --kind action listed done, changed and withdrawn actions
    as open. Each record found now says whether it is its item's current account, from every record in its project,
    and --current lists only those; the Open work and Daily brief add-ins say so."""

    def action(self, subject: str, day: int, hour: int = 11, due: str = "2026-10-20") -> str:
        request, out, _ = self.save(when=at(day=day, hour=hour), kind="action", subjects=(subject,),
                                    body=f"{subject}: invented work.", extra=("--state", "open", "--due", due))
        self.assertEqual(out["status"], "saved", out)
        return request

    def story(self) -> tuple:
        """Board pack (A), done later (B), and Old task (C), withdrawn later (W), with notes between them, so that a
        page of one record never holds a correction and the record it corrects."""
        first = self.action("Board pack", 1)
        for day in range(2, 8):
            _, out, _ = self.save(when=at(day=day), kind="note", subjects=(f"Filler {day}",), origin="agent", words=None,
                                  body=f"Invented note {day}.")
            self.assertEqual(out["status"], "saved", out)
        done = self.new_request(when=at(day=30))
        out, _ = self.run_tool("update-action", "--request", done, "--corrects", first, "--state", "done",
                               "--from", "owner", "--words", "That one is done.", "--by", "Test agent")
        self.assertEqual(out["status"], "saved", out)
        old = self.action("Old task", 1, hour=12, due="2026-10-15")
        withdrawal, out, _ = self.save(when=at(day=31), kind="withdrawal", subjects=("Old task",),
                                       body="No longer needed.", extra=("--corrects", old))
        self.assertEqual(out["status"], "saved", out)
        return first, done, old, withdrawal

    def every_page(self, *args: str) -> list:
        found, cursor = [], None
        while True:
            out, code = self.run_tool("find", *args, *(("--cursor", cursor) if cursor else ()))
            self.assertEqual(code, 0, out)
            found += out["records"]
            cursor = out["next_cursor"]
            if not cursor:
                return found

    def test_each_record_says_whether_it_stands_wherever_its_corrections_fall(self):
        first, done, old, withdrawal = self.story()
        for limit in ("1", "20"):
            with self.subTest(limit=limit):
                found = {item["request"]: item for item in self.every_page("--kind", "action", "--limit", limit)}
                self.assertEqual(sorted(found), sorted([first, done, old]))
                self.assertIs(found[done]["current"], True)
                self.assertNotIn("current_accounts", found[done])
                self.assertEqual((found[first]["current"], found[first]["corrected_by"], found[first]["current_accounts"]),
                                 (False, [done], [done]))
                self.assertNotIn("withdrawn", found[first])
                self.assertEqual((found[old]["current"], found[old]["corrected_by"], found[old]["current_accounts"],
                                  found[old]["withdrawn"]), (False, [withdrawal], [], True))

    def test_current_lists_each_item_once_as_it_stands(self):
        _, done, _, _ = self.story()
        for limit in ("1", "20"):
            with self.subTest(limit=limit):
                found = self.every_page("--kind", "action", "--current", "--limit", limit)
                self.assertEqual([item["request"] for item in found], [done])
        out, code = self.run_tool("find", "--kind", "action", "--current")
        self.assertIn("Each record says whether it is its item's current account, from every record in its project; "
                      "only current accounts are listed.", out["message"])
        self.assertTrue(out["coverage"]["complete"], out)

    def test_an_unreadable_record_of_the_project_leaves_where_they_stand_unsettled(self):
        _, done, _, _ = self.story()
        damaged = f"20261001T000000Z--{BUDGET}--dmgd01.md"  # outside the dates searched, so not opened as a match
        self.write_raw(damaged, "Not a record at all.\n")
        out, code = self.run_tool("find", "--kind", "action", "--since", "2026-10-20")
        self.assertEqual([item["request"] for item in out["records"]], [done])
        self.assertEqual([issue["file"] for issue in out["issues"] if issue["type"] == "unsettled"], [damaged])
        self.assertFalse(out["coverage"]["complete"])
        self.assertIn("could not be relied on", out["message"])

    def test_a_second_copy_of_a_record_in_the_story_of_one_found_is_named(self):
        first, done, _, _ = self.story()
        shutil.copy(self.record / f"{first}.md", self.record / f"{first} (1).md")  # as a sync conflict leaves one
        out, code = self.run_tool("find", "--kind", "action", "--since", "2026-10-20")
        self.assertEqual([item["request"] for item in out["records"]], [done])
        self.assertEqual([(issue["type"], issue["file"]) for issue in out["issues"] if issue.get("request") == first],
                         [("conflict-copy", f"{first} (1).md")])
        self.assertFalse(out["coverage"]["complete"])
        out, code = self.run_tool("find", "--kind", "action", "--since", "2026-10-20", "--project", "garden-plans")
        self.assertEqual((out["records"], out["issues"], out["coverage"]["complete"]), ([], [], True), out)

    def test_the_help_and_the_add_ins_say_how_to_list_each_item_once(self):
        self.assertIn("`--current` lists only current accounts, so `find --kind action --current` gives each action "
                      "once, as it stands now.", flat(HELP / "records.md"))
        # Add-ins name no options; they point to the help that does.
        self.assertIn("have the record tool's `find` list current accounts only, as [Records and source evidence]"
                      "(../../Help/records.md) shows: each item is then listed once, as it stands now",
                      flat(ADD_INS / "Open work/ADD-IN.md"))
        brief = flat(ADD_INS / "Daily brief/ADD-IN.md")
        self.assertIn("start from the overview tool's review list", brief)
        self.assertIn("have the record tool's `find` list current accounts only, as [Records and source evidence]"
                      "(../../Help/records.md) shows, so each item is listed once, as it stands now.", brief)


class NoteOnItsOwnTests(PaceFolder):
    """Finding 3 (medium): update-action counted only a new state, due day, owed-by or for as a change, so a next step
    given with --note, or new text with --body, was refused as "nothing would change", leaving only create with every
    field typed again."""

    def setUp(self):
        super().setUp()
        self.first, out, _ = self.save(when=at(day=1), kind="action", subjects=("Board pack",),
                                       body="Send the board pack.",
                                       extra=("--state", "open", "--due", "2026-11-05", "--owed-by", "Rangi Parata"))
        self.assertEqual(out["status"], "saved", out)

    def update(self, *more: str) -> tuple:
        request = self.new_request(when=at(day=2))
        out, code = self.run_tool("update-action", "--request", request, "--corrects", self.first, *more,
                                  "--from", "owner", "--words", "Invented words.", "--by", "Test agent")
        return request, out, code

    def read(self, request: str) -> dict:
        return self.run_tool("read", "--request", request)[0]["record"]

    def test_a_note_on_its_own_is_saved_and_the_rest_carried_over(self):
        request, out, code = self.update("--note", "Next step: send the draft to the CFO.")
        self.assertEqual((out["status"], code), ("saved", 0), out)
        self.assertEqual(out["changes"], ["Note added."])
        self.assertTrue(out["message"].endswith(f"It corrects {self.first}: Note added."), out["message"])
        record = self.read(request)
        self.assertEqual(lines_of(record["body"]), ["Send the board pack.", "Next step: send the draft to the CFO."])
        self.assertEqual((record["state"], record["due"], record["owed-by"], record["corrects"]),
                         ("open", "2026-11-05", "Rangi Parata", self.first))

    def test_new_text_on_its_own_is_saved(self):
        request, out, code = self.update("--body", "Send the board pack and the cash flow.")
        self.assertEqual((out["status"], code), ("saved", 0), out)
        self.assertEqual(out["changes"], ["Text replaced."])
        record = self.read(request)
        self.assertEqual(lines_of(record["body"]), ["Send the board pack and the cash flow."])
        self.assertEqual((record["state"], record["due"]), ("open", "2026-11-05"))

    def test_a_change_with_a_note_says_both(self):
        request, out, code = self.update("--state", "done", "--note", "Sent on Friday.")
        self.assertEqual((out["status"], code, out["changes"]), ("saved", 0, ["Done."]), out)
        self.assertEqual(lines_of(self.read(request)["body"]), ["Send the board pack.", "Done.", "Sent on Friday."])

    def test_nothing_new_is_still_refused(self):
        before = self.record_files()
        for more in ((), ("--note", "  "), ("--body", "Send the board pack."), ("--due", "2026-11-05")):
            with self.subTest(more=more):
                _, out, code = self.update(*more)
                self.assertEqual((out["status"], code), ("not-saved", 1), out)
                self.assertEqual(out["message"], "Not saved: nothing would change. Give a new --state, --start, --due, "
                                 "--owed-by, --for, --important, --objective, --urgent or --rank, or new text with "
                                 "--note or --body.")
        self.assertEqual(self.record_files(), before)

    def test_the_help_says_a_note_is_a_change(self):
        self.assertIn("a note on its own is a change too, and `--body` gives the whole text instead.",
                      flat(HELP / "records.md"))


class MarkedFileTests(PaceFolder):
    """Finding 4 (medium): files were read as UTF-8 without allowing for the mark PowerShell 5.1 and Notepad can put at
    their start, so a spec file was refused ("Unexpected UTF-8 BOM"), a body file was saved with an invisible character
    at the start of the record's text, and listing --compare could not read a listing saved again by PowerShell."""

    def file(self, name: str, data: bytes) -> Path:
        path = Path(self._tmp.name) / name
        path.write_bytes(data)
        return path

    def test_a_spec_file_with_a_mark_is_read(self):
        spec = dict(SPEC, request=self.new_request(when=at()))
        path = self.file("spec.json", codecs.BOM_UTF8 + json.dumps(spec, ensure_ascii=False).encode("utf-8"))
        out, code = self.run_tool("create", "--spec", str(path))
        self.assertEqual((out["status"], code), ("saved", 0), out)
        self.assertEqual(self.run_tool("read", "--request", spec["request"])[0]["record"]["subjects"], ["Rēwi and Pītau"])

    def test_a_body_file_with_a_mark_is_saved_without_it(self):
        path = self.file("body.txt", codecs.BOM_UTF8 + "Kōrero from a file.\n".encode("utf-8"))
        request = self.new_request(when=at())
        out, code = self.run_tool("create", "--request", request, "--project", BUDGET, "--kind", "note",
                                  "--subject", "Hui", "--from", "agent", "--by", "Test agent", "--body-file", str(path))
        self.assertEqual((out["status"], code), ("saved", 0), out)
        self.assertEqual(lines_of(self.run_tool("read", "--request", request)[0]["record"]["body"]), ["Kōrero from a file."])
        self.assertNotIn("﻿", (self.record / f"{request}.md").read_text(encoding="utf-8"))

    def test_a_listing_saved_again_with_a_mark_is_compared(self):
        _, out, _ = self.save()
        self.assertEqual(out["status"], "saved", out)
        path = Path(self._tmp.name) / "listing.json"
        out, code = self.run_tool("listing", "--digests", "--save", str(path))
        self.assertEqual(code, 0, out)
        path.write_bytes(codecs.BOM_UTF8 + path.read_bytes())  # as PowerShell 5.1 saves it again
        out, code = self.run_tool("listing", "--digests", "--compare", str(path))
        self.assertEqual((out["status"], code), ("matches", 0), out)

    def test_a_file_that_is_not_utf8_is_refused_in_plain_words(self):
        before = self.record_files()
        spec = dict(SPEC, request=self.new_request(when=at()), subject=["Café"], body="Café figures.")
        path = self.file("spec.json", json.dumps(spec, ensure_ascii=False).encode("cp1252"))
        out, code = self.run_tool("create", "--spec", str(path))
        self.assertEqual((out["status"], code), ("not-saved", 1), out)
        self.assertIn("the spec is not UTF-8 text; save it as UTF-8 and give it again", out["message"])
        self.assertEqual(self.record_files(), before)


class ConfirmationCase(PaceFolder):
    """A Pace folder with an exact act to confirm."""

    def setUp(self):
        super().setUp()
        self.act = self.pace / BUDGET_DIR / DOCS / "close.txt"
        self.act.write_bytes(b"Invented October close: accept version A.\n")

    def confirm(self) -> str:
        out, _ = self.run_tool("propose", "--act", "Accept October close", "--act-file", str(self.act))
        request = self.new_request(when=at(day=25))
        out, code = self.run_tool("confirm", "--request", request, "--project", BUDGET, "--subject", "October close",
                                  "--act", "Accept October close", "--act-file", str(self.act),
                                  "--shown-sha256", out["act_sha256"], "--source", "Invented close statement",
                                  "--owner-words", "Yes, accept the October close statement you just showed me.",
                                  "--owner-current", "--by", "Test agent")
        self.assertEqual((out["status"], code), ("confirmed", 0), out)
        return request

    def reference(self, confirmed: str) -> str:
        request = self.new_request(when=at(day=25, hour=12))
        out, code = self.run_tool("approval-reference", "--request", request, "--project", BUDGET,
                                  "--subject", "October close", "--confirmation-request", confirmed, "--available",
                                  "--system", "teams", "--approver", "Invented Reviewer", "--decision", "accepted",
                                  "--decision-time", "2026-10-25T11:29:00+13:00", "--reference", "AC-042",
                                  "--source", "Invented client approval result AC-042", "--by", "Test agent")
        self.assertEqual(code, 0, out)
        return request

    def back_dated(self, corrected: str, suffix: str) -> str:
        """A withdrawal saved on a computer whose clock was five days behind: its request id is earlier than the record
        it withdraws, by more than the day the narrower search allows."""
        request = f"20261020T000000Z--{BUDGET}--{suffix}"
        self.assertLess(pr.request_time(request), pr.request_time(corrected) - dt.timedelta(days=1))
        self.write_raw(f"{request}.md", self.raw_record(request, "Withdrawn: the owner changed their mind.",
                                                        corrects=corrected, kind="withdrawal"))
        return request


class BackDatedCorrectionTests(ConfirmationCase):
    """Finding 5 (low to medium): confirmation-status looked for corrections only among records made from a day before
    the confirmation, so a withdrawal saved on a computer whose clock was days behind left it "confirmed", while history
    said it was withdrawn. The same held for a client approval reference."""

    def test_a_back_dated_withdrawal_supersedes_the_confirmation(self):
        confirmed = self.confirm()
        withdrawal = self.back_dated(confirmed, "wdrw01")
        out, code = self.run_tool("confirmation-status", "--request", confirmed)
        self.assertEqual((out["status"], code), ("superseded", 1), out)
        self.assertEqual(out["corrected_by"], [withdrawal])
        history, _ = self.run_tool("history", "--request", confirmed)
        self.assertEqual(history["current"], [], history)  # as history has said since 3.16

    def test_a_back_dated_correction_of_a_client_reference_is_seen(self):
        confirmed = self.confirm()
        reference = self.reference(confirmed)
        out, _ = self.run_tool("confirmation-status", "--request", confirmed, "--reference-request", reference)
        self.assertEqual(out["client_approval_reference"]["status"], "reference-recorded", out)
        self.back_dated(reference, "wdrw02")
        out, code = self.run_tool("confirmation-status", "--request", confirmed, "--reference-request", reference)
        self.assertEqual((out["status"], code), ("pending", 1), out)
        self.assertEqual(out["client_approval_reference"]["message"],
                         "The client reference was corrected or its history cannot be checked.")


class WholeProjectTests(ConfirmationCase):
    """Mismatch 7 of the same review: history followed corrections through every record in the project, whenever made,
    but its coverage line said it had looked only at records made from a day before, and a file made earlier that could
    not be read was passed over, though records help says any file in the project that cannot be read leaves the
    history incomplete: it could be a correction. confirmation-status judged such files the same way."""

    def unreadable_from_before(self) -> str:
        name = f"20261001T000000Z--{BUDGET}--brokn1.md"  # weeks before the records below
        self.write_raw(name, "No header at all.\n")
        return name

    def test_history_says_it_looked_at_every_record_whenever_made(self):
        first, out, _ = self.save(when=at(day=20))
        self.assertEqual(out["status"], "saved", out)
        out, code = self.run_tool("history", "--request", first)
        self.assertEqual((out["status"], code), ("found", 0), out)
        self.assertEqual(out["coverage"], f"Looked for corrections in every record file in project {BUDGET}, whenever "
                         "it was made (1 opened), as visible here. A correction not yet on this computer would not be "
                         "seen.")

    def test_a_file_made_earlier_that_cannot_be_read_leaves_the_history_incomplete(self):
        first, _, _ = self.save(when=at(day=20))
        broken = self.unreadable_from_before()
        out, code = self.run_tool("history", "--request", first)
        self.assertEqual((out["status"], code), ("incomplete", 1), out)
        self.assertIn(broken, [issue.get("file") for issue in out["issues"]])
        self.assertIn("this history is incomplete", out["coverage"])

    def test_a_file_made_earlier_that_cannot_be_read_leaves_a_confirmation_pending(self):
        confirmed = self.confirm()
        self.unreadable_from_before()
        out, code = self.run_tool("confirmation-status", "--request", confirmed)
        self.assertEqual((out["status"], code), ("pending", 1), out)


@contextlib.contextmanager
def working_in(folder: Path):
    previous = os.getcwd()
    os.chdir(folder)
    try:
        yield
    finally:
        os.chdir(previous)  # before the temporary folder is removed, as Windows will not remove the current folder


class RelativePathTests(PaceFolder):
    """Mismatch 4 of the same review: records help says a relative file path starts from the Pace folder, wherever the
    command is run from, as it did for --source-file and --act-file, but --spec, --body-file and a listing's --save and
    --compare started from the current folder, so the same command found another file, or none, when run elsewhere."""

    def setUp(self):
        super().setUp()
        self.elsewhere = Path(self._tmp.name) / "elsewhere"
        self.elsewhere.mkdir()

    def test_a_spec_and_a_body_file_start_from_the_pace_folder(self):
        spec = dict(SPEC, request=self.new_request(when=at()))
        (self.pace / "spec.json").write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
        (self.pace / "body.txt").write_text("Kōrero from the Pace folder.\n", encoding="utf-8")
        (self.elsewhere / "body.txt").write_text("Another file of the same name.\n", encoding="utf-8")
        request = self.new_request(when=at(hour=12))
        with working_in(self.elsewhere):
            out, code = self.run_tool("create", "--spec", "spec.json")
            self.assertEqual((out["status"], code), ("saved", 0), out)
            out, code = self.run_tool("create", "--request", request, "--project", BUDGET, "--kind", "note",
                                      "--subject", "Hui", "--from", "agent", "--by", "Test agent", "--body-file", "body.txt")
            self.assertEqual((out["status"], code), ("saved", 0), out)
        record = self.run_tool("read", "--request", request)[0]["record"]
        self.assertEqual(lines_of(record["body"]), ["Kōrero from the Pace folder."])

    def test_a_listing_is_saved_and_compared_in_the_pace_folder(self):
        self.save()
        with working_in(self.elsewhere):
            out, code = self.run_tool("listing", "--save", "listing.json")
            self.assertEqual((out["status"], code), ("saved", 0), out)
            self.assertTrue((self.pace / "listing.json").is_file())
            self.assertFalse((self.elsewhere / "listing.json").exists())
            out, code = self.run_tool("listing", "--compare", "listing.json")
            self.assertEqual((out["status"], code), ("matches", 0), out)

    def test_a_file_that_is_not_there_is_named_where_it_was_looked_for(self):
        with working_in(self.elsewhere):
            out, code = self.run_tool("create", "--spec", "missing.json")
            self.assertEqual((out["status"], code), ("not-saved", 1), out)
            self.assertIn(f"the spec was not found at {(self.pace / 'missing.json').resolve()} (a relative path starts "
                          "from the Pace folder)", out["message"])
            out, code = self.run_tool("listing", "--compare", "missing.json")
            self.assertEqual((out["status"], code), ("not-read", 1), out)
            self.assertIn("the earlier listing was not found at", out["message"])

    def test_compare_says_when_a_file_is_not_a_listing(self):
        for text in ("[]", "not json", '{"files": []}'):
            with self.subTest(text=text):
                (self.pace / "other.json").write_text(text, encoding="utf-8")
                out, code = self.run_tool("listing", "--compare", "other.json")
                self.assertEqual((out["status"], code), ("not-read", 1), out)
                self.assertEqual(out["message"], "Not compared: the earlier file is not a listing this tool saved.")

    def test_the_help_names_each_of_them(self):
        self.assertIn("A relative file path, such as for `--spec`, `--body-file`, `--source-file`, `--act-file`, or a "
                      "listing's `--save` and `--compare`, starts from the Pace folder, wherever the command is run "
                      "from; `-` for `--spec` or `--body-file` reads the text from the input instead, as UTF-8.",
                      flat(HELP / "records.md"))


def part(title: str, *lines: str) -> str:
    return "\n".join([f"## {title}", "", MARK, *lines])


class TimeZonePartTests(PaceFolder):
    """Finding 6 (low): every line of Pace.md that started "Time zone:" was read as the owner's zone, so a standing
    instruction such as "- Time zone: use New Zealand time in every client email" stopped the overview and every date
    search ("names more than one"). The lines in the Time zone part are read now; a line elsewhere only when that part
    names none and it is written as a zone's name is, as one added before the part was there would be."""

    def pace_md(self, *parts: str) -> None:
        (self.pace / "Pace.md").write_text("\n\n".join(["# Pace by SBR", *parts]) + "\n", encoding="utf-8")

    def test_the_part_is_read_and_a_standing_instruction_is_not(self):
        text = "\n\n".join([part("Standing instructions", STRAY), part("Time zone", "Time zone: Pacific/Auckland")])
        self.assertEqual(pr.time_zone_names(text), ["Pacific/Auckland"])

    def test_a_line_elsewhere_is_read_only_when_the_part_names_none_and_it_is_a_zone_name(self):
        self.assertEqual(pr.time_zone_names("# Pace by SBR\n\nTime zone: Europe/Berlin\n"), ["Europe/Berlin"])
        self.assertEqual(pr.time_zone_names("\n\n".join([part("Time zone"), "Time zone: Europe/Berlin"])),
                         ["Europe/Berlin"])
        self.assertEqual(pr.time_zone_names("\n\n".join([part("Standing instructions", STRAY), part("Time zone")])), [])

    def test_the_part_is_read_as_written(self):
        # A line there is the owner's, so one that is not a zone is said to be unknown rather than skipped.
        self.pace_md(part("Time zone", "Time zone: Auckland time"))
        with self.assertRaisesRegex(ValueError, "Auckland time"):
            pr.owner_time_zone(self.pace)
        self.pace_md(part("Time zone", "Time zone: Pacific/Auckland", "Time zone: Europe/Berlin"))
        with self.assertRaisesRegex(ValueError, r"names more than one \(Europe/Berlin, Pacific/Auckland\)"):
            pr.owner_time_zone(self.pace)

    def test_find_compares_dates_in_the_zone_of_the_part(self):
        need_time_zones(self)
        self.pace_md(part("Standing instructions", STRAY), part("Time zone", "Time zone: Pacific/Auckland"))
        _, out, _ = self.save()
        self.assertEqual(out["status"], "saved", out)
        out, code = self.run_tool("find", "--since", "2026-10-01")
        self.assertEqual((out["status"], code, out["time_zone"]), ("found", 0, "Pacific/Auckland"), out)

    def test_the_overview_is_made_beside_a_standing_instruction(self):
        need_time_zones(self)
        with tempfile.TemporaryDirectory(prefix="pace-zone-") as temp:
            folder = Folder(Path(temp))
            pace_md = folder.root / "Pace.md"
            head, rest = pace_md.read_text(encoding="utf-8").split("## Standing instructions", 1)
            rest = rest.replace(f"{MARK}\nNone yet.", f"{MARK}\n{STRAY}", 1)
            pace_md.write_text(f"{head}## Standing instructions{rest}", encoding="utf-8")
            self.assertIn(f"{MARK}\n{STRAY}", pace_md.read_text(encoding="utf-8"))
            folder.project("kowhai", "Kowhai Books")
            folder.action("kowhai", "Board pack", due="2026-11-05")
            out, code = folder.run()
            self.assertEqual((out["status"], out.get("time_zone")), ("made", "Pacific/Auckland"), out)

    def test_the_help_says_where_the_line_goes(self):
        self.assertIn("add one line naming it below the mark in the Time zone part of `Pace.md`, such as `Time zone: "
                      "Pacific/Auckland`; a line elsewhere that starts `Time zone:`, such as a standing instruction, is "
                      "read only when that part names none", flat(HELP / "records.md"))


CHECKED = (("pace_record.py", ("find",)), ("pace_overview.py", ()), ("pace_archive.py", ("preview",)),
           ("pace_folders.py", ("preview",)), ("pace_check.py", ()))


class CommandLineTests(PaceFolder):
    """Finding 7 (low): a command line a tool could not read gave argparse's usage text on stderr, not the one JSON
    result every other outcome gives, and the archive and folders tools took --pace only after the command, while the
    record tool takes it on either side."""

    def test_every_tool_answers_a_command_line_it_cannot_read_in_json(self):
        for name, command in CHECKED:
            with self.subTest(tool=name):
                out, code, err = tool(name, "--pace", str(self.pace), *command, "--no-such-option")
                self.assertEqual((code, err), (2, ""), out)
                self.assertIsNotNone(out, "the answer was not one JSON object")
                self.assertEqual(out["status"], "not-run")
                self.assertIn(f"({name}: unrecognized arguments: --no-such-option)", out["message"])
                self.assertIn("Nothing was read or changed; run it with --help to see its options.", out["message"])

    def test_a_bad_value_or_a_missing_option_is_answered_the_same_way(self):
        for args in ((), ("find", "--limit", "many"), ("update-action", "--corrects", "x"),
                     ("create", "--kind", "no-such-kind")):
            with self.subTest(args=args):
                before = self.record_files()
                out, code = self.run_tool(*args)
                self.assertEqual((out["status"], code), ("not-run", 2), out)
                self.assertEqual(self.record_files(), before)

    def test_help_is_still_text(self):
        for name, _ in CHECKED:
            with self.subTest(tool=name):
                env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
                env.pop("PACE_FOLDER", None)
                done = subprocess.run([sys.executable, "-B", str(TOOLS / name), "--help"], capture_output=True,
                                      env=env, timeout=300)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertIn(f"usage: {name}", done.stdout.decode("utf-8", "replace"))

    def test_pace_goes_before_or_after_the_command(self):
        elsewhere = Path(self._tmp.name) / "Not a Pace folder"
        for name, status in (("pace_archive.py", "nothing-to-archive"), ("pace_folders.py", "nothing-to-number")):
            for args in (("--pace", str(self.pace), "preview"), ("preview", "--pace", str(self.pace)),
                         ("--pace", str(elsewhere), "preview", "--pace", str(self.pace))):  # after stands over before
                with self.subTest(tool=name, args=args):
                    out, code, err = tool(name, *args)
                    self.assertEqual((out and out["status"], code), (status, 0), (out, err))


if __name__ == "__main__":
    unittest.main()
