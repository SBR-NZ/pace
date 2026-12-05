"""Release 3.19.0: the Research brief add-in, its brief tool and page, and Getting started's offer of a brief.

Invented data only, in temporary copies of the PACE folder.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True  # keep PACE's Product folder free of cache files

from test_addins import HEADINGS, INDEX_LINE, PACE_FOLDER, PURPOSE, catalogue_lines, section
from test_archive import run
from test_brand_kits_and_client_data import KIT, add_line, check, findings, switch_on

ROOT = Path(__file__).resolve().parents[1]
TOOLS = PACE_FOLDER / "Product/Tools"
ADD_IN = PACE_FOLDER / "Product/Pace add-ins/Research brief/ADD-IN.md"
GETTING_STARTED = PACE_FOLDER / "Product/Pace add-ins/Getting started/ADD-IN.md"
HELP = PACE_FOLDER / "Product/Help/research-briefs.md"
TEMPLATE = PACE_FOLDER / "Product/Pace add-ins/Project overview/overview-template.html"
MARK = "<!-- Your lines go below this one. Pace updates never change them. -->"
BRIEF = "Weekly brief"
RUN_DATE = "2026-11-30"  # a Monday: the window is 17 to 30 November, the latest week from 24 November

_spec = importlib.util.spec_from_file_location("pace_brief_for_tests", TOOLS / "pace_brief.py")
pb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pb)
pt = pb.pt

SECTIONS = """## Sections

### Industry
- **Rules and standards** - changes from regulators that affect the owner's work.
- **Market news** (general) - prices, demand and moves by competitors.

### Clients
- **Retail** (label: Kowhai Books) - sector news for a retail client.
"""


def item(priority: str, headline: str, url: str, published: str = "2026-11-28", **extra) -> dict:
    out = {"priority": priority, "catchup": False, "headline": headline, "url": url, "published": published,
           "summary": "An invented summary.", "why": "An invented reason.", "sources": [{"name": "Invented", "url": url}]}
    out.update(extra)
    return out


def research(**sections) -> dict:
    data = {"summary": [{"text": "Invented rule change.", "section": "rules-and-standards", "url": "https://example.com/rule"}],
            "sections": {"rules-and-standards": [item("HIGH", "Invented rule change", "https://example.com/rule")],
                         "market-news": [], "retail": []},
            "watch": [{"topic": "Laptops: a light laptop under $2,000", "items": []}]}
    data["sections"].update(sections)
    return data


class BriefCase(unittest.TestCase):
    """A temporary copy of PACE with an invented owner, time zone and one brief with sections and a watch-list topic."""

    def setUp(self):
        self._temp = tempfile.TemporaryDirectory(prefix="pace-brief-")
        self.base = Path(self._temp.name)
        self.pace = self.base / "PACE"
        shutil.copytree(PACE_FOLDER, self.pace, ignore=shutil.ignore_patterns("__pycache__"))
        self.work = self.base / "work"
        self.work.mkdir()
        self.set_part("## The owner's name", "Owner: Rangi Parata")
        self.set_part("## Time zone", "Time zone: Pacific/Auckland")

    def tearDown(self):
        self._temp.cleanup()

    def set_part(self, heading: str, line: str) -> None:
        pace_md = self.pace / "Pace.md"
        text = pace_md.read_text(encoding="utf-8")
        at = text.index(MARK, text.index(heading)) + len(MARK)
        pace_md.write_text(text[:at] + "\n" + line + text[at:], encoding="utf-8")

    def tool(self, *argv) -> tuple:
        return run(pb, "--pace", str(self.pace), *argv)

    @property
    def folder(self) -> Path:
        return self.pace / "3 My add-ins" / BRIEF

    def make(self, sections: str = SECTIONS, topics=("Laptops: a light laptop under $2,000",)) -> dict:
        out, code = self.tool("new", "--brief", BRIEF)
        self.assertEqual((out["status"], code), ("made", 0), out)
        brief = self.folder / "Brief.md"
        text = brief.read_text(encoding="utf-8")
        brief.write_text(re.sub(r"## Sections\n.*?(?=## Sources)", sections + "\n", text, flags=re.S), encoding="utf-8")
        watch = self.folder / "Watch list.md"
        watch.write_text(watch.read_text(encoding="utf-8") + "".join(f"\n- {topic}" for topic in topics) + "\n",
                         encoding="utf-8")
        return out

    def build(self, data: dict, *argv) -> tuple:
        source = self.work / "brief.json"
        source.write_text(json.dumps(data), encoding="utf-8")
        target = argv or ("--out", str(self.work / "brief.html"))
        return self.tool("build", "--brief", BRIEF, "--research", str(source), "--run-date", RUN_DATE, *target)

    def page(self, data: dict) -> str:
        out, code = self.build(data)
        self.assertEqual((out["status"], code), ("made", 0), out)
        return (self.work / "brief.html").read_text(encoding="ascii")


class AddInTests(unittest.TestCase):
    def test_it_ships_with_an_index_line_and_a_help_row(self):
        [line] = [line for line in catalogue_lines() if "**Research brief**" in line]
        match = INDEX_LINE.match(line)
        self.assertEqual(match["path"], "Product/Pace add-ins/Research brief/ADD-IN.md")
        self.assertEqual(PURPOSE.search(ADD_IN.read_text(encoding="utf-8"))["purpose"], match["purpose"])

    def test_the_add_in_says_what_the_action_asks(self):
        text = ADD_IN.read_text(encoding="utf-8")
        steps = section(text, "Steps")
        for part in ("### Setting up a brief", "### Running a brief", "### Taking over a brief"):
            self.assertIn(part, steps)
        for phrase in ("weekly unless they say otherwise", "`3 My add-ins/`", "**Run it once,**", "Set it up only on their yes",
                       "call it set only once the host confirms it", "switch off the task's connectors in the Claude app",
                       "The assistant cannot switch them off for the owner", "private Claude page", "`2 Views/`",
                       "never make a second page for the brief", "keeping its sections and its page",
                       "`Before Research brief`", "Nothing is deleted.", "every section in the same order",
                       "its page's link in Settings", "the same link as before"):
            self.assertIn(phrase, steps)
        limits = section(text, "Limits")
        self.assertIn("It never sends, emails, posts or shares anything.", limits)
        self.assertIn("only on the owner's yes", limits)

    def test_getting_started_offers_it_and_asks_what_and_how_often(self):
        steps = section(GETTING_STARTED.read_text(encoding="utf-8"), "Steps")
        offer = re.search(r"(?m)^9\. (.+)$", steps)[1]
        for phrase in ("**A research brief.**", "ask what to research and how often, weekly unless they say otherwise",
                       "switch on Research brief", "Setting up a brief", "`3 My add-ins/`", "run it once",
                       "offer a scheduled run"):
            self.assertIn(phrase, offer)
        self.assertRegex(steps, r"(?m)^10\. \*\*Backups\.\*\*")
        self.assertRegex(steps, r"(?m)^11\. Check again")

    def test_the_help_commands_are_ones_the_tool_reads(self):
        block = re.search(r"## The brief tool\n.*?```text\n(.*?)```", HELP.read_text(encoding="utf-8"), re.S)[1]
        lines = [line for line in block.splitlines() if line]
        self.assertEqual([line.split()[2] for line in lines], ["new", "check", "dates", "blank", "build", "build"])
        for line in lines:
            argv = re.findall(r'"[^"]*"|\S+', line.replace("<working folder>", "/work"))[2:]
            args = pb.build_parser().parse_args([arg.strip('"') for arg in argv])
            self.assertEqual(args.brief, BRIEF)

    def test_the_shipped_files_name_no_client_or_person(self):
        for path in (ADD_IN, HELP, TOOLS / "pace_brief.py"):
            text = path.read_text(encoding="utf-8")
            for word in ("Damar", "Whakat", "WMOL", "Pro Kiwi", "JKelly", "Daniel", "Simply Better Reports"):
                self.assertNotIn(word, text, f"{path.name} names {word}")
            self.assertNotIn("—", text)


class ThemeTests(unittest.TestCase):
    def test_sbrs_look_is_the_overview_templates_own(self):
        style = re.search(r"<style>(.*?)</style>", TEMPLATE.read_text(encoding="utf-8"), re.S)[1]
        blocks = {"light": style[:style.index("@media (prefers-color-scheme: dark)")],
                  "dark": style[style.index("@media (prefers-color-scheme: dark)"):style.index("* {")],
                  "print": style[style.index("@media print"):]}
        for mode, colours in pt.SBR_LOOK.items():
            for role, colour in colours.items():
                self.assertRegex(blocks[mode], rf"--{role}: {colour};", f"{mode} {role}")

    def test_page_tokens_follow_the_viewer_unless_told_and_print_light(self):
        tokens = pt.page_tokens(pt.default())
        self.assertIn(':root:not([data-theme="light"])', tokens)
        self.assertIn(':root[data-theme="dark"]', tokens)
        self.assertIn("@media print", tokens)
        self.assertIn(f"--font: {pt.SBR_FONT};", tokens)


class NewBriefTests(BriefCase):
    def test_new_makes_the_three_files_and_gives_the_index_line(self):
        out = self.make()
        self.assertEqual(sorted(out["made"]), ["ADD-IN.md", "Brief.md", "Watch list.md"])
        match = INDEX_LINE.match(out["index_line"])
        self.assertEqual(match["path"], f"3 My add-ins/{BRIEF}/ADD-IN.md")
        own = (self.folder / "ADD-IN.md").read_text(encoding="utf-8")
        self.assertTrue(own.startswith(f"# {BRIEF}\n\n**Purpose:** {match['purpose']}\n"))
        self.assertEqual(tuple(re.findall(r"^## (.+)$", own, re.M)), HEADINGS)
        self.assertIn("These steps apply only", section(own, "Limits"))
        self.assertIn("Rangi Parata reads it", (self.folder / "Brief.md").read_text(encoding="utf-8"))

    def test_the_brief_switched_on_has_no_link_leading_nowhere(self):
        out = self.make()
        add_line(self.pace, out["index_line"])
        self.assertEqual(findings(check(self.pace), "add-in-links"), [])
        for link in re.findall(r"\]\(([^)\s]+)\)", (self.folder / "ADD-IN.md").read_text(encoding="utf-8")):
            self.assertTrue((self.folder / link.replace("%20", " ")).resolve().is_file(), link)

    def test_new_never_replaces_a_file(self):
        self.make()
        before = {path.name: path.read_bytes() for path in self.folder.iterdir()}
        out, code = self.tool("new", "--brief", BRIEF)
        self.assertEqual((out["status"], code, out["made"]), ("unchanged", 0, []), out)
        self.assertEqual({path.name: path.read_bytes() for path in self.folder.iterdir()}, before)

    def test_a_name_that_cannot_be_a_folder_is_refused(self):
        for name in ("../Elsewhere", "a/b", ".hidden", "What?", "x" * 61):
            with self.subTest(name=name):
                out, code = self.tool("new", "--brief", name)
                self.assertEqual((out["status"], code), ("not-run", 1), out)
        self.assertEqual(sorted(p.name for p in (self.pace / "3 My add-ins").iterdir()), [".gitkeep"])


class CheckTests(BriefCase):
    def test_a_new_brief_is_not_ready_until_it_has_sections(self):
        self.tool("new", "--brief", BRIEF)
        out, code = self.tool("check", "--brief", BRIEF)
        self.assertEqual((out["status"], code), ("not-ready", 1), out)
        self.assertIn("no section lines yet", out["message"])

    def test_check_reads_groups_labels_general_and_the_watch_list(self):
        self.make()
        out, code = self.tool("check", "--brief", BRIEF)
        self.assertEqual((out["status"], code), ("ready", 0), out)
        self.assertEqual([group["title"] for group in out["groups"]], ["Industry", "Clients"])
        sections = [section for group in out["groups"] for section in group["sections"]]
        self.assertEqual([(s["id"], s["label"], s["general"]) for s in sections],
                         [("rules-and-standards", "", False), ("market-news", "", True), ("retail", "Kowhai Books", False)])
        self.assertEqual(out["watch_list"], ["Laptops: a light laptop under $2,000"])
        self.assertEqual((out["how_often"], out["items_per_section"], out["page"]), ("weekly", 3, None))

    def test_lines_it_cannot_read_are_named(self):
        bad = ("## Sections\n\n- Rules without bold - text\n- **Retail** (urgent) - text\n- **Retail** - again\n"
               "- **Retail!** - same id\n")
        self.make(bad)
        brief = self.folder / "Brief.md"
        brief.write_text(brief.read_text(encoding="utf-8").replace("- How often: weekly", "- How often: hourly"),
                         encoding="utf-8")
        out, code = self.tool("check", "--brief", BRIEF)
        self.assertEqual((out["status"], code), ("not-ready", 1), out)
        said = " ".join(out["problems"])
        for phrase in ("not in the form", "'urgent'", "Two sections are called", "'hourly'"):
            self.assertIn(phrase, said)


class DatesTests(BriefCase):
    def test_each_how_often_gives_its_edition_and_window(self):
        day = pb.dt.date(2026, 11, 26)  # a Thursday: the nearest Monday is 23 November
        expected = {"daily": ("Thursday 26 November 2026", "2026-11-25", "2026-11-26"),
                    "weekly": ("Week of 23 November 2026", "2026-11-13", "2026-11-20"),
                    "fortnightly": ("Fortnight of 23 November 2026", "2026-10-30", "2026-11-13"),
                    "monthly": ("December 2026", "2026-09-26", "2026-10-27")}
        for how_often, (edition, start, recent) in expected.items():
            with self.subTest(how_often=how_often):
                dates = pb.dates_for(day, how_often)
                self.assertEqual((dates["edition"], dates["window_start"].isoformat(), dates["recent_start"].isoformat()),
                                 (edition, start, recent))
        self.assertEqual(pb.dates_for(pb.dt.date(2026, 11, 27), "weekly")["edition"], "Week of 30 November 2026")

    def test_dates_command_uses_the_run_date_given(self):
        self.make()
        out, code = self.tool("dates", "--brief", BRIEF, "--run-date", RUN_DATE)
        self.assertEqual(code, 0, out)
        self.assertEqual((out["edition"], out["window_start"], out["recent_start"], out["time_zone"]),
                         ("Week of 30 November 2026", "2026-11-17", "2026-11-24", "Pacific/Auckland"))


class BuildTests(BriefCase):
    def setUp(self):
        super().setUp()
        self.make()

    def test_the_page_has_the_owners_name_at_the_top_and_a_small_credit(self):
        text = self.page(research())
        self.assertLess(text.index('<p class="owner">Rangi Parata</p>'), text.index("<h1>"))
        self.assertIn("<h1>Weekly brief</h1>", text)
        self.assertIn('<p class="edition">Week of 30 November 2026</p>', text)
        self.assertIn('<p class="credit">Pace by SBR</p>', text)
        self.assertNotIn("<!DOCTYPE", text)  # a Claude page adds the document around it
        self.assertIn("[hidden] { display: none !important; }", text)  # so the priority buttons hide what they say
        self.assertIn('<span class="tagline">Kowhai Books</span>', text)
        self.assertIn(f"--accent: {pt.SBR_LOOK['light']['accent']};", text)

    def test_the_page_needs_nothing_from_the_internet_and_escapes_the_research(self):
        data = research(retail=[item("MED", "Invented <b>bold</b> & “quoted” — Rēwi", "https://example.com/r")])
        text = self.page(data)
        self.assertTrue(text.isascii())
        self.assertIn("Invented &lt;b&gt;bold&lt;/b&gt; &amp; &#8220;quoted&#8221; - R&#275;wi", text)
        self.assertNotRegex(text, r"(?i)<link|src=|@import|url\(")
        for href in re.findall(r'href="([^"]*)"', text):
            self.assertRegex(href, r"^(#|https?://)")

    def test_it_tidies_what_it_safely_can_and_says_so(self):
        data = research(**{
            "rules-and-standards": [item("HIGH", "Invented rule change", "https://example.com/rule"),
                                    item("MED", "Too old", "https://example.com/old", published="2026-11-01"),
                                    item("FYI", "Earlier week", "https://example.com/earlier", published="2026-11-18")],
            "market-news": [item("FYI", "Same link, general section", "https://example.com/retail")],
            "retail": [item("MED", "Retail news", "https://example.com/retail")]})
        data["watch"][0]["items"] = [item("HIGH", "Invented laptop deal", "https://example.com/laptop", published="")]
        out, code = self.build(data)
        self.assertEqual((out["status"], code), ("made", 0), out)
        notes = " ".join(out["notes"])
        self.assertIn("dropped an item dated 2026-11-01, before the research window starting 2026-11-17", notes)
        self.assertIn("rules-and-standards[2]: set catchup to true", notes)
        self.assertIn("market-news[0]: dropped a second item for https://example.com/retail", notes)
        self.assertIn("added the High watch-list item 'Invented laptop deal'", notes)
        self.assertEqual((out["items"], out["priorities"]["high"]), (4, 2))
        text = (self.work / "brief.html").read_text(encoding="ascii")
        self.assertIn("Catch-up", text)
        self.assertEqual(text.count('<article class="item"'), 4)

    def test_research_it_cannot_use_makes_no_page(self):
        cases = {
            "a section the brief does not have": (research(other=[]), "which Brief.md does not have"),
            "a watch-list topic missing": (dict(research(), watch=[]), "watch covers 0 topics but Watch list.md has 1"),
            "no summary for its items": (dict(research(), summary=[]), "summary is empty although the research has items"),
            "an item with no priority": (research(retail=[item("URGENT", "x", "https://example.com/x")]), "priority"),
        }
        for name, (data, said) in cases.items():
            with self.subTest(case=name):
                (self.work / "brief.html").unlink(missing_ok=True)
                out, code = self.build(data)
                self.assertEqual((out["status"], code), ("not-made", 1), out)
                self.assertIn(said, out["message"])
                self.assertFalse((self.work / "brief.html").exists())

    def test_saved_pages_go_to_2_views_as_whole_documents_and_never_replace(self):
        first, code = self.build(research(), "--save")
        self.assertEqual((first["status"], code, first["page"]), ("saved", 0, "2 Views/2026-11-30-weekly-brief.html"), first)
        second, _ = self.build(research(), "--save")
        self.assertEqual(second["page"], "2 Views/2026-11-30-weekly-brief-2.html")
        text = (self.pace / first["page"]).read_text(encoding="utf-8")
        self.assertTrue(text.startswith("<!DOCTYPE html>"))
        self.assertIn('<meta charset="utf-8">', text)

    def test_a_page_is_never_written_inside_the_pace_folder_except_by_saving(self):
        out, code = self.build(research(), "--out", str(self.pace / "2 Views" / "brief.html"))
        self.assertEqual((out["status"], code), ("not-made", 1), out)
        self.assertIn("outside the Pace folder", out["message"])
        out, code = self.tool("blank", "--brief", BRIEF, "--out", str(self.folder / "brief.json"))
        self.assertEqual((out["status"], code), ("not-run", 1), out)
        out, code = self.build(research(), "--out", str(self.work / "a.html"), "--save")
        self.assertEqual((out["status"], code), ("not-made", 1), out)

    def test_blank_lists_every_section_and_topic(self):
        out, code = self.tool("blank", "--brief", BRIEF, "--out", str(self.work / "blank.json"))
        self.assertEqual((out["status"], code), ("made", 0), out)
        data = json.loads((self.work / "blank.json").read_text(encoding="utf-8"))
        self.assertEqual(data, {"summary": [], "sections": {"rules-and-standards": [], "market-news": [], "retail": []},
                                "watch": [{"topic": "Laptops: a light laptop under $2,000", "items": []}]})

    def test_a_brand_kit_gives_the_page_its_colours_and_font(self):
        switch_on(self.pace, "Kowhai brand kit")
        out, _ = self.build(research())
        text = (self.work / "brief.html").read_text(encoding="ascii")
        self.assertIn("The page uses Kowhai Books's look", out["message"])
        self.assertIn('--font: "Montserrat"', text)
        self.assertIn(f"--text: {KIT['colours']['ink']};", text)
        self.assertNotIn(f"--accent: {pt.SBR_LOOK['light']['accent']};", text.split("@media")[0])

    def test_without_an_owner_line_the_page_shows_no_name_and_says_so(self):
        pace_md = self.pace / "Pace.md"
        pace_md.write_text(pace_md.read_text(encoding="utf-8").replace("\nOwner: Rangi Parata", ""), encoding="utf-8")
        out, _ = self.build(research())
        self.assertIn("no Owner: line", out["message"])
        self.assertNotIn('class="owner"', (self.work / "brief.html").read_text(encoding="ascii"))


class TakeoverTests(BriefCase):
    """A brief made before the add-in, with its own steps and page builder, keeps its sections, watch list and page."""

    def test_an_existing_brief_gets_only_the_missing_add_in_file(self):
        self.folder.mkdir(parents=True)
        old = self.folder / "Before Research brief"
        old.mkdir()
        (old / "ADD-IN.md").write_text("# Weekly brief\n\nIts own steps, moved aside.\n", encoding="utf-8")
        (self.folder / "Brief.md").write_text(
            "# Weekly brief: what to research\n\n## Settings\n\n- Title: Invented Weekly Brief\n- How often: weekly\n"
            "- Page: https://claude.ai/artifact/invented-page\n\n" + SECTIONS, encoding="utf-8")
        (self.folder / "Watch list.md").write_text("# Watch list\n\n- Laptops: a light laptop under $2,000\n", encoding="utf-8")
        kept = {name: (self.folder / name).read_bytes() for name in ("Brief.md", "Watch list.md")}
        out, code = self.tool("new", "--brief", BRIEF)
        self.assertEqual((out["status"], code, out["made"], sorted(out["kept"])),
                         ("made", 0, ["ADD-IN.md"], ["Brief.md", "Watch list.md"]), out)
        self.assertEqual({name: (self.folder / name).read_bytes() for name in kept}, kept)
        self.assertEqual(out["index_line"].split("`")[1], f"3 My add-ins/{BRIEF}/ADD-IN.md")
        checked, _ = self.tool("check", "--brief", BRIEF)
        self.assertEqual((checked["status"], checked["page"]), ("ready", "https://claude.ai/artifact/invented-page"))
        built, _ = self.build(research())
        self.assertEqual(built["claude_page"], "https://claude.ai/artifact/invented-page")
        self.assertIn("<title>Invented Weekly Brief</title>", (self.work / "brief.html").read_text(encoding="ascii"))


if __name__ == "__main__":
    unittest.main()
