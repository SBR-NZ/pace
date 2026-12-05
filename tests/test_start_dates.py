"""Start dates on actions: the record tool saves and changes them, the overview shows them, and the review list has a
Start this week group for work due later that needs to begin within the next 7 days.

Invented data only, in temporary Pace folders made fresh for each test.
"""

import re
import sys
import unittest

sys.dont_write_bytecode = True  # keep PACE's Product folder free of cache files

from test_overview_tool import OWNER, OverviewCase
from test_records import BUDGET, PaceFolder, at, pr
from test_addins import PACE_FOLDER, SHIPPED, section
from test_weekly_review import with_owner_line

HELP = PACE_FOLDER / "Product" / "Help"
ADD_IN = PACE_FOLDER / SHIPPED / "Weekly review/ADD-IN.md"


def flat(text: str) -> str:
    return " ".join(text.split())


class StartThisWeekTests(OverviewCase):
    """The review is as at Monday 2 November 2026, so the next 7 days run to Monday 9 November."""

    def setUp(self):
        super().setUp()
        with_owner_line(self.f, OWNER)

    def review(self):
        out, code = self.f.run("--review", owner=False)
        self.assertEqual((out["status"], code), ("made", 0), out)
        return out

    def group(self, out, key):
        return next((group["items"] for group in out["groups"] if group["group"] == key), [])

    def test_an_action_starting_in_the_coming_week_is_in_start_this_week(self):
        f = self.f
        annual = f.action(self.budget, "Annual report", start="2026-11-05", due="2026-11-30", owed_by=OWNER)
        out = self.review()
        self.assertEqual([group["group"] for group in out["groups"]], ["start-this-week"])
        self.assertEqual([group["title"] for group in out["groups"]], ["Start this week"])
        [item] = self.group(out, "start-this-week")
        self.assertEqual(item["request"], annual)
        self.assertEqual(item["line"], "1. Start 5 Nov 2026 (in 3 days), due 30 Nov 2026 - Annual report - "
                                       "Kowhai Books > Budget 2027")
        self.assertEqual((item["start"], item["due"], item["when"]), ("2026-11-05", "2026-11-30", "in 28 days"))
        self.assertEqual(out["counts"]["start-this-week"], 1)
        self.assertEqual(out["counts"]["due_later"], 0)
        self.assertIn("1 to go through: 0 recorded two ways, 0 overdue, 0 due today or in the next 7 days, 1 to start this "
                      "week, 0 waiting on others with no due date and 0 with no due date.", out["message"])

    def test_an_action_with_no_start_date_is_listed_as_before(self):
        f = self.f
        soon = f.action(self.site, "Launch note", due="2026-11-09", owed_by=OWNER)
        later = f.action(self.site, "Domain renewal", due="2026-11-30", owed_by=OWNER)
        undated = f.action(self.budget, "Fix the forecast tab", owed_by=OWNER, created="2026-10-10T09:00:00+13:00")
        out = self.review()
        self.assertEqual([(group["group"], [item["request"] for item in group["items"]]) for group in out["groups"]],
                         [("due-soon", [soon]), ("no-due-date", [undated])])
        self.assertNotIn(later, str(out["groups"]))
        self.assertEqual(out["counts"], {"two-ways": 0, "overdue": 0, "due-soon": 1, "start-this-week": 0, "waiting": 0,
                                         "no-due-date": 1, "due_later": 1})
        self.assertNotIn("start this week", out["message"])
        self.assertIn("2 to go through: 0 recorded two ways, 0 overdue, 1 due today or in the next 7 days, 0 waiting on "
                      "others with no due date and 1 with no due date. 1 more is due later, from 2026-11-30",
                      out["message"])
        for group in out["groups"]:
            for item in group["items"]:
                self.assertIsNone(item["start"])
                self.assertFalse(item["line"].split(" - ")[0].endswith(")"))

    def test_each_action_is_listed_once_in_the_first_group_it_belongs_to(self):
        f = self.f
        late = f.action(self.budget, "Board pack", start="2026-10-20", due="2026-10-30", owed_by=OWNER)
        due_soon = f.action(self.site, "Launch note", start="2026-11-01", due="2026-11-06", owed_by=OWNER)
        passed = f.action(self.site, "Copy edit", start="2026-10-30", due="2026-12-15", owed_by="Ana Ruiz")
        today = f.action(self.solo, "Trust accounts", start="2026-11-02", due="2026-11-20")
        last_day = f.action(self.budget, "Forecast model", start="2026-11-09", due="2026-11-27", owed_by=OWNER)
        undated = f.action(self.budget, "Pricing review", start="2026-11-04", owed_by=OWNER)
        too_far = f.action(self.budget, "Audit pack", start="2026-11-10", due="2026-11-30", owed_by=OWNER)
        undated_far = f.action(self.budget, "Office move", start="2026-12-01", owed_by=OWNER,
                               created="2026-10-10T09:00:00+13:00")
        out = self.review()
        listed = {group["group"]: [item["request"] for item in group["items"]] for group in out["groups"]}
        self.assertEqual(listed, {
            "overdue": [late],
            "due-soon": [due_soon],
            "start-this-week": [passed, today, undated, last_day],  # the earliest start first
            "no-due-date": [undated_far],
        })
        everything = [request for requests in listed.values() for request in requests]
        self.assertEqual(len(everything), len(set(everything)))
        self.assertNotIn(too_far, everything)
        self.assertEqual(out["counts"]["due_later"], 1)
        lines = [item["line"] for item in self.group(out, "start-this-week")]
        self.assertEqual(lines, [
            "3. Start 30 Oct 2026 (3 days ago), due 15 Dec 2026 - Copy edit - Kowhai Books > Website - owed by Ana Ruiz",
            "4. Start 2 Nov 2026 (today), due 20 Nov 2026 - Trust accounts - Pohutu Trust - no person named",
            "5. Start 4 Nov 2026 (in 2 days), no due date - Pricing review - Kowhai Books > Budget 2027",
            "6. Start 9 Nov 2026 (in 7 days), due 27 Nov 2026 - Forecast model - Kowhai Books > Budget 2027",
        ])
        self.assertIn("4 to start this week", out["message"])

    def test_a_corrected_start_date_is_read_from_the_current_account(self):
        f = self.f
        first = f.action(self.budget, "Annual report", start="2026-11-20", due="2026-11-30", owed_by=OWNER)
        out = self.review()
        self.assertEqual(self.group(out, "start-this-week"), [])
        self.assertEqual(out["counts"]["due_later"], 1)
        moved = f.action(self.budget, "Annual report", start="2026-11-03", due="2026-11-30", owed_by=OWNER, corrects=first)
        out = self.review()
        self.assertEqual([item["request"] for item in self.group(out, "start-this-week")], [moved])

    def test_an_action_recorded_two_ways_shows_each_accounts_start(self):
        f = self.f
        first = f.action(self.client, "Insurance renewal", due="2026-11-30", owed_by=OWNER)
        f.action(self.client, "Insurance renewal", start="2026-11-04", due="2026-11-30", owed_by=OWNER, corrects=first)
        f.action(self.client, "Insurance renewal", due="2026-12-04", owed_by=OWNER, corrects=first)
        [item] = self.group(self.review(), "two-ways")
        self.assertEqual([account["start"] for account in item["accounts"]], ["2026-11-04", None])

    def test_the_page_shows_the_start_date_when_a_line_is_opened(self):
        f = self.f
        f.action(self.budget, "Annual report", start="2026-11-05", due="2026-11-30", owed_by=OWNER)
        f.action(self.budget, "Board pack", due="2026-11-20", owed_by=OWNER)
        out, code = f.run("--project", self.budget, "--save")
        self.assertEqual((out["status"], code), ("saved", 0), out)
        text = self.page(out)
        self.assertIn('<p class="meta">Owed by you &middot; starts 5 Nov 2026 &middot; due 30 Nov 2026 &middot; open</p>',
                      text)
        self.assertIn('<p class="meta">Owed by you &middot; due 20 Nov 2026 &middot; open</p>', text)


class StartDateRecordTests(PaceFolder):
    def create_action(self, *extra, kind="action"):
        return self.save(kind=kind, subjects=("Annual report",), words="Start the annual report on the 23rd.",
                         body="Write the annual report.", extra=extra)

    def update(self, corrects, *options, words="Start it on the 20th"):
        request = self.new_request(BUDGET, at(day=30))
        out, code = self.run_tool("update-action", "--request", request, "--corrects", corrects, *options,
                                  "--from", "owner", "--words", words, "--by", "Test agent")
        return request, out, code

    def read(self, request):
        out, _ = self.run_tool("read", "--request", request)
        return out["record"]

    def test_create_saves_a_start_date_before_the_due_date(self):
        request, out, code = self.create_action("--start", "2026-11-23", "--due", "2026-12-11", "--state", "open")
        self.assertEqual((out["status"], code), ("saved", 0), out)
        record = self.read(request)
        self.assertEqual((record["start"], record["due"]), ("2026-11-23", "2026-12-11"))
        text = (self.record / f"{request}.md").read_text(encoding="utf-8")
        self.assertIn("\nstart: 2026-11-23\ndue: 2026-12-11\n", text)
        found, _ = self.run_tool("find", "--kind", "action")
        self.assertEqual([item.get("start") for item in found["records"]], ["2026-11-23"])

    def test_a_start_on_the_due_day_or_with_no_due_day_is_saved(self):
        for extra in (("--start", "2026-12-11", "--due", "2026-12-11"), ("--start", "2026-12-11")):
            with self.subTest(extra=extra):
                _, out, code = self.create_action(*extra)
                self.assertEqual((out["status"], code), ("saved", 0), out)

    def test_create_refuses_a_start_that_is_not_a_date_after_the_due_day_or_off_an_action(self):
        cases = [
            (("--start", "next Monday"), "action", "start must be a real date like 2026-11-05, not 'next Monday'"),
            (("--start", "2026-11-31"), "action", "start must be a real date"),
            (("--start", "2026-12-12", "--due", "2026-12-11"), "action",
             "start (2026-12-12) is after due (2026-12-11); give a start on or before the due day, or none"),
            (("--start", "2026-11-23"), "decision", "start is the day work on an action needs to begin, so it belongs "
                                                    "only on an action"),
        ]
        for extra, kind, said in cases:
            with self.subTest(said=said):
                files = self.record_files()
                _, out, code = self.create_action(*extra, kind=kind)
                self.assertEqual((out["status"], code), ("not-saved", 1), out)
                self.assertIn(said, out["message"])
                self.assertEqual(self.record_files(), files)

    def test_an_action_without_a_start_date_saves_as_before(self):
        request, out, code = self.create_action("--due", "2026-12-11", "--state", "open")
        self.assertEqual((out["status"], code), ("saved", 0), out)
        self.assertNotIn("start", self.read(request))
        self.assertNotIn("start:", (self.record / f"{request}.md").read_text(encoding="utf-8"))
        changed, out, _ = self.update(request, "--due", "2026-12-18", words="Move it a week")
        self.assertEqual(out["changes"], ["Due 18 December 2026 (was 11 December 2026)."])
        self.assertNotIn("start", self.read(changed))

    def test_update_action_sets_changes_and_clears_the_start_date_in_plain_words(self):
        action, out, _ = self.create_action("--due", "2026-12-11", "--state", "open")
        self.assertEqual(out["status"], "saved", out)
        first, out, code = self.update(action, "--start", "2026-11-20")
        self.assertEqual((out["status"], code), ("saved", 0), out)
        self.assertEqual(out["changes"], ["Starts 20 November 2026."])
        self.assertEqual((self.read(first)["start"], self.read(first)["due"]), ("2026-11-20", "2026-12-11"))
        second, out, _ = self.update(first, "--start", "2026-11-23", "--due", "2026-12-18", words="A bit later")
        self.assertEqual(out["changes"], ["Starts 23 November 2026 (was 20 November 2026).",
                                          "Due 18 December 2026 (was 11 December 2026)."])
        third, out, _ = self.update(second, "--state", "done", words="Done")
        self.assertEqual(out["changes"], ["Done."])
        self.assertEqual(self.read(third)["start"], "2026-11-23")  # carried over when the update does not give it
        fourth, out, _ = self.update(third, "--start", "none", words="No start date")
        self.assertEqual(out["changes"], ["No start date now (was 23 November 2026)."])
        self.assertNotIn("start", self.read(fourth))
        text = (self.record / f"{fourth}.md").read_text(encoding="utf-8")
        self.assertIn("Starts 20 November 2026.\n\nStarts 23 November 2026 (was 20 November 2026). Due 18 December 2026 "
                      "(was 11 December 2026).\n\nDone.\n\nNo start date now (was 23 November 2026).\n", text)

    def test_update_action_refuses_a_start_after_the_due_day_whichever_one_it_changes(self):
        action, out, _ = self.create_action("--start", "2026-11-23", "--due", "2026-12-11", "--state", "open")
        self.assertEqual(out["status"], "saved", out)
        cases = [
            (("--start", "someday"), "start must be a real date like 2026-11-05, or none, not 'someday'"),
            (("--start", "2026-12-14"), "start (2026-12-14) is after due (2026-12-11)"),
            (("--due", "2026-11-20"), "start (2026-11-23) is after due (2026-11-20)"),
        ]
        for options, said in cases:
            with self.subTest(said=said):
                files = self.record_files()
                _, out, code = self.update(action, *options)
                self.assertEqual((out["status"], code), ("not-saved", 1), out)
                self.assertIn(said, out["message"])
                self.assertEqual(self.record_files(), files)
        # Both together, in the right order, are fine.
        _, out, code = self.update(action, "--start", "2026-11-16", "--due", "2026-11-20")
        self.assertEqual((out["status"], code), ("saved", 0), out)

    def test_a_saved_record_with_a_start_that_is_not_a_date_is_not_relied_on(self):
        request = f"20261024T000000Z--{BUDGET}--bad001"
        self.write_raw(f"{request}.md", self.raw_record(request, "Invented account.", kind="action",
                                                        extra="start: soon"))
        out, _ = self.run_tool("read", "--request", request)
        self.assertIn("start must be a real date like 2026-11-05, not 'soon'", str(out))


class StartDateHelpTests(unittest.TestCase):
    def test_the_record_format_names_start_on_an_action(self):
        text = flat((HELP / "record-format.md").read_text(encoding="utf-8"))
        row = next(line for line in text.split("| `") if line.startswith("start`"))
        self.assertIn("Optional, for an action", row)
        self.assertIn("never after the due day", row)

    def test_the_records_help_gives_update_action_and_create_their_start(self):
        text = (HELP / "records.md").read_text(encoding="utf-8")
        row = next(line for line in text.splitlines() if line.startswith("| `update-action"))
        self.assertIn("`--start`", row)
        self.assertIn("`none` clears one of `--start`, `--due`, `--owed-by`, `--for`,", row)
        create = next(line for line in text.splitlines() if line.startswith("| `create"))
        self.assertIn("`--start`", create)
        parser = pr.build_parser()
        for command in ("create", "update-action"):
            self.assertIn("--start", parser._subparsers._group_actions[0].choices[command]._option_string_actions)

    def test_the_weekly_review_add_in_and_the_overview_help_name_the_group(self):
        steps = section(ADD_IN.read_text(encoding="utf-8"), "Steps")
        self.assertIn("**Start this week**", steps)
        order = [steps.index(name) for name in ("**Due today and in the next 7 days**", "**Start this week**",
                                                "**Waiting on others, with no due date**")]
        self.assertEqual(order, sorted(order))
        views = flat((HELP / "hosts-and-views.md").read_text(encoding="utf-8"))
        self.assertIn("Start this week", views)
        self.assertRegex(views, re.compile(r"its start date"))


if __name__ == "__main__":
    unittest.main()
