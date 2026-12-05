"""Release 3.18.0: the owner's own brand on the pages Pace makes, the client-data question in Getting started, and
links that lead nowhere inside add-ins. Each test here fails on 3.17.1 (2e90c53), except where its class says otherwise.

Invented data only, in temporary folders.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import sys
import unittest

sys.dont_write_bytecode = True  # keep PACE's Product folder free of cache files

from test_archive import run
from test_folder_numbers import pc
from test_overview_page import FORBIDDEN, Page
from test_overview_tool import OverviewCase, po

ROOT = Path(__file__).resolve().parents[1]
GETTING_STARTED = ROOT / "PACE/Product/Pace add-ins/Getting started/ADD-IN.md"
MARK = "<!-- Your lines go below this one. Pace updates never change them. -->"
SBR_WORDMARK = '<svg class="wordmark"'
KIT = {"name": "Kowhai Books", "colours": {"ink": "#1f2a44", "paper": "#fbfaf7", "rust": "#a4441c", "honey": "#f2d16b"},
       "page": {"text": "ink", "background": "paper", "accent": "rust", "highlight": "honey", "font": "Montserrat"}}
pt = getattr(po, "pt", None)


def switch_on(root: Path, folder: str, tokens=KIT, index_path: str = "") -> Path:
    """An add-in of the owner's own in 3 My add-ins/, with brand-tokens.json beside it (written as given: a dict as JSON,
    text as it is, None for none), switched on in Pace.md's add-in index."""
    where = root / "3 My add-ins" / folder
    where.mkdir(parents=True, exist_ok=True)
    (where / "ADD-IN.md").write_text(f"# {folder}\n\n**Purpose:** Invented brand.\n\n## When to use it\n\nFor tests.\n\n"
                                     "## Steps\n\n1. Nothing.\n", encoding="utf-8")
    if tokens is not None:
        (where / "brand-tokens.json").write_text(tokens if isinstance(tokens, str) else json.dumps(tokens), encoding="utf-8")
    add_line(root, f"- **{folder}** - Invented brand for pages. `{index_path or f'3 My add-ins/{folder}/ADD-IN.md'}`")
    return where


def add_line(root: Path, line: str) -> None:
    pace_md = root / "Pace.md"
    text = pace_md.read_text(encoding="utf-8")
    start = text.index(MARK, text.index("## Add-in index")) + len(MARK)
    rest = text[start:].replace("\nNone switched on yet.", "", 1) if text[start:].startswith("\nNone switched on yet.") else text[start:]
    pace_md.write_text(text[:start] + "\n" + line + rest, encoding="utf-8")


def check(root: Path) -> dict:
    return run(pc, "--pace", str(root))[0]


def findings(out: dict, kind: str) -> list:
    return [item for item in out["findings"] if item["check"] == kind]


class BrandKitPageTests(OverviewCase):
    """The page kept SBR's look, whatever the owner's brand: there was no way to give it theirs."""

    def made(self, *argv):
        out, code = self.f.run("--save", *argv)
        self.assertEqual((out["status"], code), ("saved", 0), out)
        return out, self.page(out)

    def test_a_brand_kit_gives_the_page_its_name_colours_and_font(self):
        self.f.action(self.budget, "Invented late one", due="2026-10-28", owed_by="owner")
        switch_on(self.f.root, "Kowhai brand kit")
        out, text = self.made()
        self.assertNotIn(SBR_WORDMARK, text)
        self.assertIn('<p class="brandname">Kowhai Books</p>', text)
        self.assertIn('<p class="product">Pace by SBR</p>', text)
        self.assertIn("- Pace by SBR</title>", text)
        added = text[text.index("</style>") + len("</style>"):text.index("</head>")]
        for colour in ("#1f2a44", "#fbfaf7", "#a4441c", "#f2d16b"):
            self.assertIn(colour, added)
        self.assertIn('font-family: "Montserrat"', added)
        self.assertEqual(Page(text).problems, [])
        self.assertIsNone(FORBIDDEN.search(text))
        self.assertEqual(out["brand_kit"], {"used": True, "name": "Kowhai Books",
                                            "from": "3 My add-ins/Kowhai brand kit/brand-tokens.json", "kept": [],
                                            "notes": []})
        self.assertIn("The page uses Kowhai Books's look, from 3 My add-ins/Kowhai brand kit/brand-tokens.json.",
                      out["message"])

    def test_every_colour_the_page_shows_is_readable_where_it_is_read(self):
        theme = pt.from_tokens(KIT, "kit", ["kit"])["colours"]
        for mode, colours in theme.items():
            for word, ground in (("text", "bg"), ("muted", "bg"), ("accent", "bg"), ("text", "panel"),
                                 ("muted", "panel"), ("on-mark", "mark")):
                with self.subTest(mode=mode, colour=word, on=ground):
                    self.assertGreaterEqual(pt.contrast(colours[word], colours[ground]), 4.5)

    def test_a_colour_too_hard_to_read_keeps_pace_s_own(self):
        pale = dict(KIT, page=dict(KIT["page"], accent="#f2d16b", highlight="#1f2a44"))
        switch_on(self.f.root, "Kowhai brand kit", pale)
        out, text = self.made()
        self.assertEqual(out["brand_kit"]["kept"], ["accent", "highlight"])
        self.assertIn("Its accent is too close to its background to read", " ".join(out["brand_kit"]["notes"]))
        self.assertIn("Its text is too hard to read on its highlight", out["message"])
        added = text[text.index("</style>") + len("</style>"):text.index("</head>")]
        self.assertIn(f"--accent: {pt.SBR['accent']};", added)
        self.assertIn("Kowhai Books", text)

    def test_a_kit_that_cannot_be_used_keeps_sbr_s_look_and_says_why(self):
        cases = {
            "not JSON": ("{not json", "could not be read as JSON"),
            "no page part": ({"name": "Kowhai Books"}, "has no page part"),
            "a colour that is not one": (dict(KIT, page=dict(KIT["page"], text="dark blue")), "no usable text colour"),
            "light text": (dict(KIT, page=dict(KIT["page"], text="paper", background="ink")), "no darker than its background"),
            "too close": (dict(KIT, page={"text": "#777777", "background": "#888888", "accent": "#000000"}), "too close to read"),
        }
        for label, (tokens, said) in cases.items():
            with self.subTest(label=label):
                where = switch_on(self.f.root, f"Kit {len(label)}", tokens)
                out, text = self.made()
                self.assertIn(SBR_WORDMARK, text)
                self.assertEqual(text.count("<style>"), 1)
                self.assertFalse(out["brand_kit"]["used"])
                self.assertIn(said, out["message"])
                (where / "brand-tokens.json").unlink()

    def test_two_brand_kits_keep_sbr_s_look(self):
        switch_on(self.f.root, "Kowhai brand kit")
        switch_on(self.f.root, "Pohutu brand kit", dict(KIT, name="Pohutu Trust"))
        out, text = self.made()
        self.assertIn(SBR_WORDMARK, text)
        self.assertIn("Two or more brand kits are switched on", out["message"])

    def test_nothing_in_a_kit_can_add_markup_or_styles(self):
        hostile = {"name": "<script>alert(1)</script> & Co",
                   "colours": {"ink": "#1f2a44;} body {display:none"},
                   "page": {"text": "#1f2a44", "background": "#fbfaf7", "accent": "#a4441c",
                            "font": "Evil\"; } body { display: none; } .x { font-family: \"x"}}
        switch_on(self.f.root, "Kowhai brand kit", hostile)
        out, text = self.made()
        self.assertIn('<p class="brandname">&lt;script&gt;alert(1)&lt;/script&gt; &amp; Co</p>', text)
        self.assertNotIn("body{display:none", text.replace(" ", ""))
        self.assertNotIn("Evil", text)
        self.assertIn("Its font is not a plain font name", out["message"])
        self.assertEqual(Page(text).problems, [])
        self.assertIsNone(FORBIDDEN.search(text))


class BrandKitCheckTests(OverviewCase):
    """The health check said nothing of a brand kit, so a look the pages could not use went unnoticed."""

    def test_a_kit_that_cannot_be_used_is_a_warning_and_a_partial_one_a_note(self):
        where = switch_on(self.f.root, "Kowhai brand kit", {"name": "Kowhai Books"})
        [item] = findings(check(self.f.root), "brand-kit")
        self.assertEqual(item["level"], "warning")
        self.assertIn("has no page part", item["message"])
        self.assertEqual(item["files"], ["3 My add-ins/Kowhai brand kit/brand-tokens.json"])
        (where / "brand-tokens.json").write_text(json.dumps(dict(KIT, page=dict(KIT["page"], accent="#f2d16b"))),
                                                 encoding="utf-8")
        out = check(self.f.root)
        [item] = findings(out, "brand-kit")
        self.assertEqual(item["level"], "note")
        self.assertIn("Its accent is too close to its background to read", item["message"])
        self.assertIn("Brand kit: pages use Kowhai Books's look", " ".join(out["checked"]))


class ClientDataStepTests(unittest.TestCase):
    """Getting started never asked whether the owner's work holds other people's details, though everything an assistant
    reads goes to its model provider."""

    def test_getting_started_asks_and_proposes_the_standing_instruction(self):
        text = GETTING_STARTED.read_text(encoding="utf-8")
        step = re.search(r"^5\. \*\*Client data\.\*\*(.*?)^6\. ", text, re.S | re.M)
        self.assertIsNotNone(step)
        self.assertIn("everything an assistant reads goes to its model provider", step.group(1))
        self.assertIn("On their yes in their own words", step.group(1))
        self.assertIn("save a decision record", step.group(1))
        [line] = re.findall(r"^    - \*\*Client data stays in files\*\*.*$", step.group(1), re.M)
        self.assertIn("swapped for stable stand-ins such as PERSON-0412", line)
        self.assertIn("ask the owner first", line)
        # 10 steps in 3.18.0; 11 since 3.19.0 offers a research brief before Backups.
        self.assertEqual(re.findall(r"^(\d+)\. ", text, re.M), [str(number) for number in range(1, 12)])


class AddinLinkTests(OverviewCase):
    """A link inside an add-in that leads nowhere, such as to a project folder by its name before numbering, was never
    named, so the add-in quietly failed to find what it needs."""

    def test_a_link_to_a_file_that_is_not_there_is_named(self):
        where = self.f.root / "3 My add-ins/Kowhai voice"
        where.mkdir(parents=True)
        (self.f.root / "1 Projects/Kowhai Books/Documents/Style guide.md").write_text("Invented.\n", encoding="utf-8")
        (where / "ADD-IN.md").write_text(
            "# Kowhai voice\n\n**Purpose:** Invented.\n\n## Steps\n\n"
            "1. Read [the style guide](<../../Projects/Kowhai Books/Documents/Style guide.md>).\n"
            "2. And [the same, where it is](<../../1 Projects/Kowhai Books/Documents/Style guide.md>), [also](../../1%20Projects/"
            "Kowhai%20Books/Documents/Style%20guide.md#top), [a page](https://example.com/x), [a part](#steps), "
            "`[in code](nowhere.md)` and [the notes](Notes.md).\n", encoding="utf-8")
        (where / "Notes.md").write_text("See [the old list](<../Lists/Old list.md>) and [the steps](ADD-IN.md#steps).\n",
                                        encoding="utf-8")
        add_line(self.f.root, "- **Kowhai voice** - Invented. `3 My add-ins/Kowhai voice/ADD-IN.md`")
        [item] = findings(check(self.f.root), "add-in-links")
        self.assertEqual(item["level"], "warning")
        self.assertIn("The Kowhai voice add-in links to 2 files that are not there: ../../Projects/Kowhai Books/Documents/"
                      "Style guide.md (in 3 My add-ins/Kowhai voice/ADD-IN.md), ../Lists/Old list.md (in 3 My add-ins/"
                      "Kowhai voice/Notes.md).", item["message"])
        self.assertEqual(item["files"], ["3 My add-ins/Kowhai voice/ADD-IN.md", "3 My add-ins/Kowhai voice/Notes.md"])


class SameAsBeforeTests(OverviewCase):
    """What stays as it was, so this class passes on 3.17.1 too: a page with no brand kit, a brand kit switched off or
    outside the Pace folder, and the shipped add-ins, whose links all lead somewhere."""

    def made(self):
        out, code = self.f.run("--save")
        self.assertEqual((out["status"], code), ("saved", 0), out)
        return out, self.page(out)

    def test_without_a_brand_kit_nothing_changes(self):
        out, text = self.made()
        self.assertIn(SBR_WORDMARK, text)
        self.assertEqual(text.count("<style>"), 1)
        self.assertNotIn("brand_kit", out)

    def test_a_brand_kit_switched_off_or_outside_the_pace_folder_is_not_used(self):
        where = switch_on(self.f.root, "Kowhai brand kit")
        pace_md = self.f.root / "Pace.md"
        pace_md.write_text(pace_md.read_text(encoding="utf-8").replace(
            "- **Kowhai brand kit** - Invented brand for pages. `3 My add-ins/Kowhai brand kit/ADD-IN.md`\n", ""),
            encoding="utf-8")
        self.assertIn(SBR_WORDMARK, self.made()[1])
        add_line(self.f.root, f"- **Outside** - Invented. `../Elsewhere/{where.name}/ADD-IN.md`")
        out, text = self.made()
        self.assertIn(SBR_WORDMARK, text)
        self.assertNotIn("brand_kit", out)

    def test_the_shipped_add_ins_links_all_lead_somewhere(self):
        for line in [line for line in (ROOT / "PACE/Product/Help/add-ins.md").read_text(encoding="utf-8").splitlines()
                     if line.startswith("- **") and "Product/Pace add-ins/" in line]:
            add_line(self.f.root, line)
        self.assertEqual(findings(check(self.f.root), "add-in-links"), [])


if __name__ == "__main__":
    unittest.main()
