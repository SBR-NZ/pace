"""How an action is ranked: important, objective, urgent and rank on the record tool, and each item's box in the
overview tool's review list, with --by-box to list open work in box order.

Invented data only, in temporary Pace folders made fresh for each test.
"""

import re
import sys
import unittest

sys.dont_write_bytecode = True  # keep PACE's Product folder free of cache files

from test_overview_tool import OverviewCase
from test_records import BUDGET, PaceFolder, at, pr
from test_addins import PACE_FOLDER


class CreateTests(PaceFolder):
    def create(self, *extra, kind="action"):
        return self.save(kind=kind, subjects=("Cash flow page",), words="Build the cash flow page.",
                         body="Build the cash flow page.", extra=("--state", "open", *extra) if kind == "action" else extra)

    def test_an_action_carries_the_four_lines_in_their_tidy_form(self):
        request, out, code = self.create("--important", "Yes", "--objective", "Cash visibility", "--urgent", "YES",
                                         "--rank", "02")
        self.assertEqual((out["status"], code), ("saved", 0), out)
        record, _ = self.run_tool("read", "--request", request)
        record = record["record"]
        self.assertEqual((record["important"], record["objective"], record["urgent"], record["rank"]),
                         ("yes", "Cash visibility", "yes", "2"))
        text = (self.record / f"{request}.md").read_text(encoding="utf-8")
        self.assertIn("state: open\nimportant: yes\nobjective: Cash visibility\nurgent: yes\nrank: 2\n", text)

    def test_extra_fields_and_none_are_read_the_same_way(self):
        request, out, _ = self.create("--field", "important=NO", "--field", "rank=7", "--urgent", "none")
        self.assertEqual(out["status"], "saved", out)
        record = self.run_tool("read", "--request", request)[0]["record"]
        self.assertEqual((record["important"], record["rank"]), ("no", "7"))
        self.assertNotIn("urgent", record)

    def test_an_action_without_them_is_saved_as_before(self):
        request, out, _ = self.create()
        self.assertEqual(out["status"], "saved", out)
        text = (self.record / f"{request}.md").read_text(encoding="utf-8")
        for key in pr.PRIORITY_FIELDS:
            self.assertNotIn(f"\n{key}:", text)

    def test_a_bad_value_is_refused_in_plain_words(self):
        cases = [
            (("--important", "maybe"), "action", "important must be yes or no, not 'maybe'"),
            (("--urgent", "no"), "action", "urgent is only ever yes, and left out when the action is not urgent"),
            (("--rank", "0"), "action", "rank must be a whole number from 1"),
            (("--rank", "1.5"), "action", "rank must be a whole number from 1"),
            (("--rank", "first"), "action", "rank must be a whole number from 1"),
            (("--field", "rank=²"), "action", "rank must be a whole number from 1"),
            (("--objective", "x" * 121), "action", "objective must be a short name of at most 120 characters, not 121"),
            (("--important", "yes"), "decision", "important belongs only on an action"),
            (("--field", "rank=1"), "note", "rank belongs only on an action"),
        ]
        for extra, kind, said in cases:
            with self.subTest(said=said, extra=extra):
                files = self.record_files()
                _, out, code = self.create(*extra, kind=kind)
                self.assertEqual((out["status"], code), ("not-saved", 1), out)
                self.assertIn(said, out["message"])
                self.assertEqual(self.record_files(), files)

    def test_a_saved_record_with_a_hand_written_value_still_reads(self):
        request = f"20261024T000000Z--{BUDGET}--hand01"
        self.write_raw(f"{request}.md", self.raw_record(request, "Invented action.", kind="action",
                                                        extra="state: open\nimportant: perhaps"))
        out, code = self.run_tool("read", "--request", request)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["record"]["important"], "perhaps")


class UpdateTests(PaceFolder):
    def setUp(self):
        super().setUp()
        self.action, out, _ = self.save(kind="action", subjects=("Board pack",), words="Send the board pack.",
                                        body="Send the board pack to the board.",
                                        extra=("--due", "2026-11-05", "--owed-by", "Sam Lee", "--state", "open"))
        self.assertEqual(out["status"], "saved", out)
        self.day = 26

    def update(self, corrects, *options):
        self.day += 1
        request = self.new_request(BUDGET, at(day=self.day))
        out, code = self.run_tool("update-action", "--request", request, "--corrects", corrects, *options,
                                  "--from", "owner", "--words", "Rank it", "--by", "Test agent")
        return request, out, code

    def fields(self, request):
        return self.run_tool("read", "--request", request)[0]["record"]

    def test_each_is_set_changed_and_cleared_and_said_in_plain_words(self):
        first, out, code = self.update(self.action, "--important", "yes", "--objective", "Board reporting", "--urgent",
                                       "yes", "--rank", "3")
        self.assertEqual((out["status"], code), ("saved", 0), out)
        self.assertEqual(out["changes"], ["Important.", "Objective: Board reporting.", "Flagged urgent.", "Rank 3."])
        record = self.fields(first)
        self.assertEqual((record["important"], record["objective"], record["urgent"], record["rank"], record["due"]),
                         ("yes", "Board reporting", "yes", "3", "2026-11-05"))

        second, out, _ = self.update(first, "--important", "No", "--objective", "Month-end", "--rank", "1")
        self.assertEqual(out["changes"], ["Not important (was important).", "Objective: Month-end (was Board reporting).",
                                          "Rank 1 (was 3)."])
        self.assertEqual(self.fields(second)["urgent"], "yes")

        third, out, _ = self.update(second, "--important", "none", "--objective", "none", "--urgent", "none", "--rank",
                                    "none")
        self.assertEqual(out["changes"], ["Not marked important or not now (was not important).",
                                          "No objective now (was Month-end).", "No longer flagged urgent.",
                                          "No rank now (was 1)."])
        record = self.fields(third)
        for key in pr.PRIORITY_FIELDS:
            self.assertNotIn(key, record)
        self.assertEqual((record["due"], record["owed-by"]), ("2026-11-05", "Sam Lee"))

    def test_any_other_update_carries_them_over(self):
        first, out, _ = self.update(self.action, "--important", "yes", "--objective", "Board reporting", "--rank", "2",
                                    "--urgent", "yes")
        self.assertEqual(out["status"], "saved", out)
        for options in (("--note", "Waiting on the auditor."), ("--state", "done")):
            with self.subTest(options=options):
                first, out, _ = self.update(first, *options)
                later = first
                self.assertEqual(out["status"], "saved", out)
                record = self.fields(later)
                self.assertEqual((record["important"], record["objective"], record["urgent"], record["rank"]),
                                 ("yes", "Board reporting", "yes", "2"))

    def test_the_same_value_again_changes_nothing(self):
        first, out, _ = self.update(self.action, "--rank", "2")
        self.assertEqual(out["status"], "saved", out)
        _, out, code = self.update(first, "--rank", "02")
        self.assertEqual((out["status"], code), ("not-saved", 1), out)
        self.assertIn("nothing would change", out["message"])
        self.assertIn("--important, --objective, --urgent or --rank", out["message"])

    def test_a_bad_value_is_refused_and_nothing_is_saved(self):
        cases = [
            (("--important", "very"), "important must be yes or no, not 'very', or none to clear it"),
            (("--urgent", "no"), "urgent is only ever yes"),
            (("--rank", "-1"), "rank must be a whole number from 1"),
            (("--objective", "y" * 200), "objective must be a short name of at most 120 characters"),
        ]
        for options, said in cases:
            with self.subTest(said=said):
                files = self.record_files()
                _, out, code = self.update(self.action, *options)
                self.assertEqual((out["status"], code), ("not-saved", 1), out)
                self.assertIn(said, out["message"])
                self.assertEqual(self.record_files(), files)


class BoxTests(OverviewCase):
    """Today is Monday 2 November 2026 in Auckland; the next 7 days run to 9 November."""

    def setUp(self):
        super().setUp()
        f = self.f
        a = f.action
        self.flagged = a(self.budget, "Fix the live report", important="yes", urgent="yes")
        self.late = a(self.budget, "Board pack", due="2026-10-30", important="yes", rank=2)
        self.seventh_day = a(self.site, "Launch note", due="2026-11-09", important="yes", rank=1)
        self.not_important_soon = a(self.site, "Renew the domain", due="2026-11-04", important="no")
        self.eighth_day = a(self.site, "Tidy the brief", due="2026-11-10", important="yes", objective="Brand refresh")
        self.ranked_3 = a(self.budget, "Forecast tab", important="yes", rank=1, objective="Cash visibility")
        self.no_date = a(self.solo, "Trust deed", important="yes", created="2026-10-10T09:00:00+13:00")
        self.neither = a(self.solo, "File old minutes", important="no")
        self.unsorted_flagged = a(self.solo, "Supplier quote", urgent="yes", due="2026-11-03")
        self.unsorted = a(self.solo, "Read the lease")
        f.action(self.solo, "Already done", state="done", important="yes")

    def review(self, *argv):
        out, code = self.f.run("--review", *argv)
        self.assertEqual((out["status"], code), ("made", 0), out)
        return {item["request"]: item for group in out["groups"] for item in group["items"] if "request" in item}, out

    def test_each_item_gets_its_box(self):
        items, _ = self.review("--by-box")
        boxes = {request: item["box"] for request, item in items.items()}
        self.assertEqual(boxes, {
            self.flagged: 1, self.late: 1, self.seventh_day: 1,
            self.not_important_soon: 2,
            self.eighth_day: 3, self.ranked_3: 3, self.no_date: 3,
            self.neither: 4,
            self.unsorted_flagged: "unsorted", self.unsorted: "unsorted",
        })

    def test_the_usual_list_only_gains_the_fields(self):
        items, out = self.review()
        self.assertEqual([group["group"] for group in out["groups"]], ["overdue", "due-soon", "no-due-date"])
        self.assertEqual(set(out["counts"]), {"two-ways", "overdue", "due-soon", "start-this-week", "waiting", "no-due-date", "due_later"})
        self.assertNotIn(self.eighth_day, items)  # due later, counted and not listed, as before
        item = items[self.ranked_3]
        self.assertEqual((item["important"], item["objective"], item["urgent"], item["rank"], item["box"]),
                         ("yes", "Cash visibility", None, 1, 3))
        self.assertEqual((items[self.unsorted]["important"], items[self.unsorted]["rank"], items[self.unsorted]["box"]),
                         (None, None, "unsorted"))
        self.assertNotIn("rank", item["line"])
        self.assertNotIn("objective", item["line"])

    def test_by_box_lists_every_open_item_in_box_then_rank_then_due_order(self):
        items, out = self.review("--by-box")
        groups = [(group["group"], [item["request"] for item in group["items"]]) for group in out["groups"]]
        self.assertEqual(groups, [
            ("box-1", [self.seventh_day, self.late, self.flagged]),
            ("box-2", [self.not_important_soon]),
            ("box-3", [self.ranked_3, self.eighth_day, self.no_date]),
            ("box-4", [self.neither]),
            ("unsorted", [self.unsorted_flagged, self.unsorted]),
        ])
        self.assertEqual([item["number"] for group in out["groups"] for item in group["items"]], list(range(1, 11)))
        self.assertEqual(out["counts"], {"two-ways": 0, "box-1": 3, "box-2": 1, "box-3": 3, "box-4": 1, "unsorted": 2,
                                         "due_later": 0})
        self.assertIn("10 to go through, by box: 0 recorded two ways, 3 important and urgent, 1 urgent but not "
                      "important, 3 important but not urgent, 1 neither, and 2 not yet sorted. Nothing was saved or "
                      "changed.", out["message"])
        self.assertEqual([group["title"] for group in out["groups"]][:2],
                         ["1. Important and urgent", "2. Urgent, not important"])
        self.assertTrue(items[self.ranked_3]["line"].endswith(" - rank 1 - objective: Cash visibility"), items[self.ranked_3])
        self.assertTrue(items[self.eighth_day]["line"].endswith(" - objective: Brand refresh"))

    def test_by_box_keeps_work_recorded_two_ways_first_with_each_accounts_fields(self):
        first = self.f.action(self.client, "Insurance renewal", important="yes")
        self.f.action(self.client, "Insurance renewal", important="yes", rank=1, corrects=first)
        self.f.action(self.client, "Insurance renewal", important="no", corrects=first)
        _, out = self.review("--by-box")
        self.assertEqual(out["groups"][0]["group"], "two-ways")
        accounts = out["groups"][0]["items"][0]["accounts"]
        self.assertEqual(sorted((account["important"], account["rank"]) for account in accounts), [("no", None), ("yes", 1)])

    def test_work_with_a_start_date_sits_in_its_box(self):
        starting = self.f.action(self.site, "Write the annual plan", due="2026-12-01", start="2026-11-04", important="yes",
                                 rank=3)
        items, out = self.review()
        group = next(group for group in out["groups"] if group["group"] == "start-this-week")
        self.assertEqual([item["request"] for item in group["items"]], [starting])
        self.assertEqual((items[starting]["start"], items[starting]["box"]), ("2026-11-04", 3))
        items, out = self.review("--by-box")
        self.assertNotIn("start-this-week", [group["group"] for group in out["groups"]])
        box_3 = next(group for group in out["groups"] if group["group"] == "box-3")
        self.assertEqual([item["request"] for item in box_3["items"]], [self.ranked_3, starting, self.eighth_day, self.no_date])

    def test_by_box_is_only_for_the_review_list(self):
        out, code = self.f.run("--by-box")
        self.assertEqual((out["status"], code), ("not-made", 1), out)
        self.assertIn("--by-box sorts the review list; add --review.", out["message"])


class HelpTests(unittest.TestCase):
    def test_the_records_help_explains_the_fields_and_the_boxes(self):
        text = (PACE_FOLDER / "Product/Help/records.md").read_text(encoding="utf-8")
        section = text.split("## Important, urgent and ranked", 1)[1].split("\n## ", 1)[0]
        for key in pr.PRIORITY_FIELDS:
            self.assertIn(f"`{key}`", section)
        for box in ("Important and urgent", "Urgent, not important", "Important, not urgent", "Neither", "Not yet sorted"):
            self.assertIn(box, section)
        self.assertIn("`--by-box`", section)
        row = next(line for line in text.splitlines() if line.startswith("| `update-action"))
        for option in ("--important", "--objective", "--urgent", "--rank"):
            self.assertIn(f"`{option}`", row)
        views = (PACE_FOLDER / "Product/Help/hosts-and-views.md").read_text(encoding="utf-8")
        self.assertIn("`--by-box`", views)
        self.assertTrue(re.search(r"`box`: 1 important and urgent", views))


if __name__ == "__main__":
    unittest.main()
