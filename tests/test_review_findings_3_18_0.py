"""The independent review of 3.18.0 at 16f5f78. Each finding has a test here that fails on that commit, except where a
class says it was found by the review's mutants: then it fails on those mutants, which the class names. The last class
holds tests for mutants the review ran without naming them as findings.

Invented data only, in temporary folders.
"""

from __future__ import annotations

import json
from pathlib import Path
from random import Random
import re
import sys
import unittest

sys.dont_write_bytecode = True  # keep PACE's Product folder free of cache files

from test_brand_kits_and_client_data import KIT, SBR_WORDMARK, add_line, check, findings, switch_on
from test_overview_tool import OverviewCase, po

ROOT = Path(__file__).resolve().parents[1]
HELP = ROOT / "PACE/Product/Help"
ADD_INS = ROOT / "PACE/Product/Pace add-ins"
pt = getattr(po, "pt", None)
PAIRS = (("text", "bg"), ("muted", "bg"), ("accent", "bg"), ("text", "panel"), ("muted", "panel"), ("accent", "panel"),
         ("on-mark", "mark"))


def added_styles(page: str) -> str:
    """The styles a brand kit adds after the template's own."""
    return page[page.index("</style>") + len("</style>"):page.index("</head>")]


def block(styles: str, mode: str) -> dict:
    """The colours of one block of the added styles, light, dark or print, by role."""
    if mode == "light":
        text = re.search(r"<style>\s*:root \{(.*?)\}", styles, re.S).group(1)
    elif mode == "dark":
        text = re.search(r"@media \(prefers-color-scheme: dark\) \{\s*:root \{(.*?)\}", styles, re.S).group(1)
    else:
        text = re.search(r"@media print \{\s*:root \{(.*?)\}", styles, re.S).group(1)
    return dict(re.findall(r"--([a-z-]+): (#[0-9a-f]{6});", text))


class BrandCase(OverviewCase):
    def made(self):
        out, code = self.f.run("--save")
        self.assertEqual((out["status"], code), ("saved", 0), out)
        return out, self.page(out)


class NoHighlightTests(BrandCase):
    """Finding 1 (medium): with no highlight, the accent stood in for it, and dark text can never be read on an accent
    dark enough to read on the background, so every such kit got Pace's lime behind work due today, as the late colour
    of dark pages too, with a note blaming a highlight the owner never gave. Where the text can be read on no shade of
    the accent, pages use the background there, and the notes say so rather than naming a pale shade."""

    def test_work_due_today_is_marked_in_a_pale_shade_of_the_brand_s_accent(self):
        page = {key: value for key, value in KIT["page"].items() if key != "highlight"}
        switch_on(self.f.root, "Kowhai brand kit", dict(KIT, page=page))
        out, text = self.made()
        self.assertEqual((out["brand_kit"]["notes"], out["brand_kit"]["kept"]), ([], []))
        light, dark = block(added_styles(text), "light"), block(added_styles(text), "dark")
        shades = [pt.mix("#a4441c", "#fbfaf7", step / 20) for step in range(21)]
        self.assertIn(light["mark"], shades)
        self.assertNotEqual(light["mark"], pt.SBR["highlight"])
        self.assertGreaterEqual(pt.contrast("#1f2a44", light["mark"]), 4.5)
        self.assertEqual(dark["accent"], light["mark"])

    def test_where_no_shade_of_the_accent_can_be_read_on_the_notes_say_the_background(self):
        page = {"text": "#767676", "background": "#ffffff", "accent": "#a4441c"}
        plain = "on a dark screen, so dark pages show plain text there."
        said = {
            "#1f2a44": ["Its text is too hard to read on its highlight, so pages use its background there.",
                        f"Neither its accent nor its highlight stands out {plain}"],
            "sunshine": ["Its highlight is not a colour such as #f2d16b, so pages use its background there.",
                         f"Its accent does not stand out {plain}"],
            None: ["It has no highlight, and its text is too hard to read on any shade of its accent, so pages use its "
                   "background there.", f"Its accent does not stand out {plain}"],
        }
        for highlight, notes in said.items():
            with self.subTest(highlight=highlight):
                given = dict(page, highlight=highlight) if highlight else page
                theme = pt.from_tokens({"name": "Invented", "page": given}, "kit", ["kit"])
                self.assertEqual(theme["colours"]["light"]["mark"], "#ffffff")
                self.assertEqual(theme["notes"], [f"kit: {note}" for note in notes])

    def test_a_highlight_that_is_not_a_colour_is_said_once(self):
        switch_on(self.f.root, "Kowhai brand kit", dict(KIT, page=dict(KIT["page"], highlight="sunshine")))
        out, _ = self.made()
        [note] = out["brand_kit"]["notes"]
        self.assertIn("Its highlight is not a colour such as #f2d16b, so pages use a pale shade of its accent there.", note)


class NestedTests(BrandCase):
    """Finding 2 (medium): brand-tokens.json nested too deep raised RecursionError, which stopped both the overview,
    blaming the projects' parent lines, and the health check."""

    def test_a_file_nested_too_deep_keeps_sbr_s_look_and_stops_nothing(self):
        switch_on(self.f.root, "Kowhai brand kit", "[" * 30000 + "]" * 30000)
        out, text = self.made()
        self.assertIn(SBR_WORDMARK, text)
        self.assertFalse(out["brand_kit"]["used"])
        report = check(self.f.root)
        self.assertNotEqual(report["status"], "not-checked", report)
        [item] = findings(report, "brand-kit")
        self.assertEqual(item["level"], "warning")


class ColourTests(BrandCase):
    """Finding 3 (medium), found by the review's mutants towards-unchecked, accent-not-checked-on-panel,
    light-panel-fallback-gone, dark-panel-fallback-gone, dark-accent-accent-first, muted-not-on-panel,
    dark-muted-not-on-panel, print-accent-unchecked, print-block-missing, dark-block-missing,
    highlight-fallback-bg-not-sbr, hex-no-end-anchor, size-cap-gone and name-length-unchecked: the tests looked at one
    kit's colours, never at its dark and printed blocks, at what stands in for a highlight too hard to read, at a colour
    named from the colours part, at the size cap or at the name's length."""

    def kits(self):
        random = Random(318)
        for _ in range(600):
            text, background, accent, highlight = ("#%06x" % random.randrange(0x1000000) for _ in range(4))
            yield {"text": text, "background": background, "accent": accent, "highlight": highlight}
            yield {"text": text, "background": background, "accent": accent}
        for _ in range(600):  # dark text on a light background, so that most can be used
            text = "#" + "".join("%02x" % random.randrange(0x70) for _ in range(3))
            background = "#" + "".join("%02x" % random.randrange(0xb0, 0x100) for _ in range(3))
            accent, highlight = ("#%06x" % random.randrange(0x1000000) for _ in range(2))
            yield {"text": text, "background": background, "accent": accent, "highlight": highlight}
            yield {"text": text, "background": background, "accent": accent}
        for text in ("#767676", "#757575", "#595959", "#1f2a44", "#000000"):
            for accent in ("#767676", "#6f6f6f", "#808080", "#a4441c", "#2e7d32", "#ffffff"):
                for background in ("#ffffff", "#fbfaf7", "#e9e0d8", "#767676"):
                    yield {"text": text, "background": background, "accent": accent}

    def test_every_colour_is_readable_where_it_is_read_in_light_dark_and_print(self):
        used = 0
        for page in self.kits():
            theme = pt.from_tokens({"name": "Invented", "page": page}, "kit", ["kit"])
            if not theme["used"]:
                continue
            used += 1
            for mode, colours in theme["colours"].items():
                for word, ground in PAIRS:
                    self.assertGreaterEqual(pt.contrast(colours[word], colours[ground]), 4.5, (page, mode, word, ground))
        self.assertGreater(used, 1000)

    def test_a_highlight_too_hard_to_read_gives_way_to_a_colour_that_shows(self):
        theme = pt.from_tokens({"name": "Invented", "page": {"text": "#1f2a44", "background": "#fbfaf7", "accent": "#a4441c",
                                                             "highlight": "#1f2a44"}}, "kit", ["kit"])
        light = theme["colours"]["light"]
        self.assertNotEqual(light["mark"], light["bg"])
        self.assertGreaterEqual(pt.contrast(light["on-mark"], light["mark"]), 4.5)

    def test_the_page_has_its_dark_and_printed_colours(self):
        switch_on(self.f.root, "Kowhai brand kit")
        styles = added_styles(self.made()[1])
        dark, printed = block(styles, "dark"), block(styles, "print")
        self.assertEqual(sorted(dark), sorted(pt.ROLES))
        self.assertEqual(sorted(printed), sorted(pt.ROLES))
        self.assertEqual((dark["bg"], dark["text"]), ("#1f2a44", "#fbfaf7"))
        self.assertEqual((printed["bg"], printed["text"]), ("#ffffff", "#1f2a44"))
        self.assertIn("color-scheme: light;", styles[styles.index("@media print"):])

    def test_a_colour_named_from_the_colours_part_must_be_one(self):
        switch_on(self.f.root, "Kowhai brand kit", {"name": "Kowhai Books", "colours": {"ink": "#1f2a44;} body {display:none"},
                                                   "page": {"text": "ink", "background": "#fbfaf7", "accent": "#a4441c"}})
        out, text = self.made()
        self.assertFalse(out["brand_kit"]["used"])
        self.assertIn("no usable text colour", out["message"])
        self.assertNotIn("display:none", added_styles(text).replace(" ", ""))

    def test_a_file_past_64_kb_is_not_read(self):
        switch_on(self.f.root, "Kowhai brand kit", json.dumps(dict(KIT, padding="x" * 70000)))
        out, text = self.made()
        self.assertIn(SBR_WORDMARK, text)
        self.assertIn("is larger than 64 KB", out["message"])

    def test_a_name_past_60_characters_is_not_shown(self):
        switch_on(self.f.root, "Kowhai brand kit", dict(KIT, name="K" * 61))
        out, text = self.made()
        self.assertNotIn('class="brandname"', text)
        self.assertNotIn(SBR_WORDMARK, text)
        self.assertIn("60 characters", out["message"])


class LinkCheckTests(BrandCase):
    """Finding 4 (low to medium): the link check named valid links, such as one with brackets in its file name or in a
    ~~~ fence, and missed broken ones, such as a link by reference, one with a single-quoted title or one in a file in a
    folder inside the add-in's own. Images, fences and shipped add-ins were already right, which mutants
    links-skip-images, links-fences-not-removed and links-check-only-own-addins showed no test held."""

    def test_links_are_read_as_markdown_reads_them(self):
        where = self.f.root / "3 My add-ins/Kowhai voice"
        (where / "Guide").mkdir(parents=True)
        for name in ("Report (1).md", "file(1).md", "x.md", "w.md", "Guide/Deep.md"):
            (where / name).write_text("Invented.\n", encoding="utf-8")
        (where / "ADD-IN.md").write_text(
            "# Kowhai voice\n\n**Purpose:** Invented.\n\n## Steps\n\n"
            "1. Fine: [a](Report%20(1).md), [b](file(1).md \"title\"), [c]( x.md ), [d](x.md 'single'), [e](x.md (paren)), "
            "[wrapped\ntext](w.md), [f](Guide\\Deep.md) and [g](<Guide/Deep.md>).\n"
            "2. Not links: <!-- [h](none1.md) --> ``[i](none2.md)`` \\[j\\](none3.md)\n\n"
            "~~~\n[k](none4.md)\n~~~\n\n"
            "```text\n[l](none5.md)\n```\n\n"
            "3. Gone: [m](gone1.md 'single'), [n](gone2.md (paren)), [wrapped\nlink](gone3.md), [o]( gone4.md ), "
            "[by reference][ref] and ![a logo](gone6.png).\n"
            "4. Not looked at: [p](/root/gone.md), [q](C:\\Users\\gone.md) and [r](../../../outside-gone.md).\n\n"
            "[ref]: gone5.md \"by reference\"\n", encoding="utf-8")
        (where / "Guide/Deep.md").write_text("See [s](../gone7.md).\n", encoding="utf-8")
        add_line(self.f.root, "- **Kowhai voice** - Invented. `3 My add-ins/Kowhai voice/ADD-IN.md`")
        [item] = findings(check(self.f.root), "add-in-links")
        own, deep = "(in 3 My add-ins/Kowhai voice/ADD-IN.md)", "(in 3 My add-ins/Kowhai voice/Guide/Deep.md)"
        for target in ("gone1.md", "gone2.md", "gone3.md", "gone4.md", "gone5.md", "gone6.png"):
            self.assertIn(f"{target} {own}", item["message"])
        self.assertIn(f"../gone7.md {deep}", item["message"])
        self.assertIn("links to 7 files that are not there", item["message"])

    def test_an_image_counts_and_a_fence_does_not(self):
        where = self.f.root / "3 My add-ins/Kowhai logo"
        where.mkdir(parents=True)
        (where / "ADD-IN.md").write_text("# Kowhai logo\n\n**Purpose:** Invented.\n\n![the logo](gone.png)\n\n"
                                         "```text\n[an example](none.md)\n```\n", encoding="utf-8")
        add_line(self.f.root, "- **Kowhai logo** - Invented. `3 My add-ins/Kowhai logo/ADD-IN.md`")
        [item] = findings(check(self.f.root), "add-in-links")
        self.assertIn("links to 1 file that is not there: gone.png (in 3 My add-ins/Kowhai logo/ADD-IN.md).",
                      item["message"])

    def test_a_shipped_add_in_s_links_are_checked_too(self):
        weekly = self.f.root / "Product/Pace add-ins/Weekly review/ADD-IN.md"
        weekly.write_text(weekly.read_text(encoding="utf-8") + "\nSee [the old help](../../Help/gone.md).\n", encoding="utf-8")
        add_line(self.f.root, "- **Weekly review** - Invented. `Product/Pace add-ins/Weekly review/ADD-IN.md`")
        [item] = findings(check(self.f.root), "add-in-links")
        self.assertIn("../../Help/gone.md (in Product/Pace add-ins/Weekly review/ADD-IN.md)", item["message"])


class DuplicateKitTests(BrandCase):
    """Finding 5 (low to medium): one brand kit switched on twice, or two add-ins in one kit's folder, counted as two
    brand kits, so pages lost the brand's look."""

    def test_one_kit_however_often_it_is_switched_on_is_one(self):
        where = switch_on(self.f.root, "Kowhai brand kit")
        add_line(self.f.root, "- **Kowhai brand kit** - Invented brand for pages. `3 My add-ins/Kowhai brand kit/ADD-IN.md`")
        (where / "Second.md").write_text("# Second\n\n**Purpose:** Invented.\n", encoding="utf-8")
        add_line(self.f.root, "- **Kowhai second** - Invented. `3 My add-ins/Kowhai brand kit/Second.md`")
        out, text = self.made()
        self.assertTrue(out["brand_kit"]["used"])
        self.assertIn('<p class="brandname">Kowhai Books</p>', text)


class IndexTests(BrandCase):
    """Finding 6 (low): the brand kit and the health check read the add-in index differently, a kit in an older folder's
    add-ins or beside a shipped add-in was passed over without a word, an add-in file loose in 3 My add-ins/ had the
    files beside it checked as its own, and an add-in outside the Pace folder was opened."""

    def test_the_index_is_read_as_the_health_check_reads_it(self):
        switch_on(self.f.root, "Kowhai brand kit", index_path=" 3 My add-ins/Kowhai brand kit/ADD-IN.md ")
        out, text = self.made()
        self.assertIn(SBR_WORDMARK, text)
        self.assertTrue(any(item["check"] == "add-in-index" for item in check(self.f.root)["findings"]))
        pace_md = self.f.root / "Pace.md"
        pace_md.write_text(pace_md.read_text(encoding="utf-8") + "\n## Add-in index\n\nA second part.\n\n"
                           "<!-- Your lines go below this one. Pace updates never change them. -->\n"
                           "- **Kowhai brand kit** - Invented. `3 My add-ins/Kowhai brand kit/ADD-IN.md`\n", encoding="utf-8")
        self.assertIn(SBR_WORDMARK, self.made()[1])

    def test_a_kit_among_an_older_folder_s_add_ins_is_used(self):
        older = self.f.root / "Pace/Add-ins/My add-ins/Kowhai brand kit"
        older.mkdir(parents=True)
        (older / "ADD-IN.md").write_text("# Kowhai brand kit\n\n**Purpose:** Invented.\n", encoding="utf-8")
        (older / "brand-tokens.json").write_text(json.dumps(KIT), encoding="utf-8")
        add_line(self.f.root, "- **Kowhai brand kit** - Invented. `Pace/Add-ins/My add-ins/Kowhai brand kit/ADD-IN.md`")
        self.assertIn('<p class="brandname">Kowhai Books</p>', self.made()[1])

    def test_a_kit_beside_a_shipped_add_in_is_said_not_to_be_used(self):
        (self.f.root / "Product/Pace add-ins/Weekly review/brand-tokens.json").write_text(json.dumps(KIT), encoding="utf-8")
        add_line(self.f.root, "- **Weekly review** - Invented. `Product/Pace add-ins/Weekly review/ADD-IN.md`")
        out, text = self.made()
        self.assertIn(SBR_WORDMARK, text)
        self.assertIn("Product/Pace add-ins/Weekly review/brand-tokens.json is beside an add-in that is not one of the "
                      "owner's own", out["message"])
        [item] = findings(check(self.f.root), "brand-kit")
        self.assertIn("in a folder of its own in 3 My add-ins/", item["fix"])

    def test_an_add_in_loose_in_3_my_add_ins_is_checked_alone(self):
        (self.f.root / "3 My add-ins/Assistant setup.md").write_text("See [the old list](gone.md).\n", encoding="utf-8")
        (self.f.root / "3 My add-ins/Loose.md").write_text("# Loose\n\n**Purpose:** Invented.\n", encoding="utf-8")
        add_line(self.f.root, "- **Loose** - Invented. `3 My add-ins/Loose.md`")
        self.assertEqual(findings(check(self.f.root), "add-in-links"), [])

    def test_an_add_in_outside_the_pace_folder_is_not_opened(self):
        outside = self.f.root.parent / "Elsewhere/Outside"
        outside.mkdir(parents=True)
        (outside / "ADD-IN.md").write_text("See [a secret](gone-secret.md).\n", encoding="utf-8")
        add_line(self.f.root, "- **Outside** - Invented. `../Elsewhere/Outside/ADD-IN.md`")
        self.assertEqual(findings(check(self.f.root), "add-in-links"), [])


class NoteTests(BrandCase):
    """Finding 7 (low): an accent readable on the background but not on the faint panel was called too light to read on
    its background; the health check gave colour advice for a name or font; a name with a line break counted as none; a
    font named in any language but English was refused; printed pages changed the accent without a word; and help named
    only some of the colours a hard-to-read one is replaced by."""

    def test_an_accent_readable_on_its_background_is_kept(self):
        theme = pt.from_tokens({"name": "Invented", "page": {"text": "#1f2a44", "background": "#ffffff",
                                                             "accent": "#767676"}}, "kit", ["kit"])
        self.assertEqual((theme["notes"], theme["kept"]), ([], []))
        light = theme["colours"]["light"]
        self.assertEqual(light["accent"], "#767676")
        self.assertGreaterEqual(pt.contrast(light["accent"], light["panel"]), 4.5)

    def test_a_name_or_font_problem_gets_advice_about_names_and_fonts(self):
        switch_on(self.f.root, "Kowhai brand kit", {"page": dict(KIT["page"], text="#1f2a44", background="#fbfaf7",
                                                                 accent="#a4441c", highlight="#f2d16b",
                                                                 font="Bad; font")})
        [item] = findings(check(self.f.root), "brand-kit")
        self.assertEqual(item["level"], "note")
        self.assertNotIn("contrast", item["fix"])
        self.assertIn("plain name of up to 60 characters", item["fix"])
        self.assertIn("letters, digits, spaces and hyphens", item["fix"])

    def test_a_name_on_two_lines_and_a_font_in_te_reo_are_used(self):
        switch_on(self.f.root, "Kowhai brand kit", dict(KIT, name="Kowhai\nBooks", page=dict(KIT["page"], font="Kōwhai Sans")))
        out, text = self.made()
        self.assertEqual(out["brand_kit"]["notes"], [])
        self.assertIn('<p class="brandname">Kowhai Books</p>', text)
        self.assertIn('font-family: "Kōwhai Sans"', text)

    def test_printed_pages_say_when_they_change_the_accent(self):
        theme = pt.from_tokens({"name": "Invented", "page": {"text": "#000000", "background": "#767676",
                                                             "accent": "#ffffff"}}, "kit", ["kit"])
        self.assertEqual(theme["colours"]["print"]["accent"], "#000000")
        self.assertIn("Its accent is too light for printed pages, so they show its text colour there.", " ".join(theme["notes"]))

    def test_help_names_every_colour_a_hard_one_is_replaced_by(self):
        text = " ".join((HELP / "add-ins.md").read_text(encoding="utf-8").split())
        self.assertIn("is replaced, by a pale shade of the accent, the background, Pace's own accent, the brand's text colour "
                      "or plain text", text)
        self.assertIn("Name a font with letters, digits, spaces and hyphens", text)


class DocTests(BrandCase):
    """Finding 8 (low): the Project overview add-in said a page is in the owner's brand however it is made, help gave no
    brand kit's ADD-IN.md or index line, the repository's layout left out the page theme, Getting started left None yet.
    above the new standing instruction, and an apostrophe in the brand's name was escaped unlike the page's own."""

    def test_the_help_says_what_it_should(self):
        overview = " ".join((ADD_INS / "Project overview/ADD-IN.md").read_text(encoding="utf-8").split())
        self.assertIn("a page filled in by hand keeps SBR's look", overview)
        add_ins = (HELP / "add-ins.md").read_text(encoding="utf-8")
        self.assertIn("Its `ADD-IN.md` follows the format below", add_ins)
        self.assertIn("`3 My add-ins/Kowhai Books brand kit/ADD-IN.md`", add_ins)
        self.assertIn("its page theme", (ROOT / "docs/layout.md").read_text(encoding="utf-8"))
        self.assertIn("in place of `None yet.` when that is the only line there",
                      (ADD_INS / "Getting started/ADD-IN.md").read_text(encoding="utf-8"))

    def test_an_apostrophe_in_the_name_is_escaped_as_the_page_escapes_one(self):
        switch_on(self.f.root, "Kowhai brand kit", dict(KIT, name="Kowhai's Books"))
        self.assertIn('<p class="brandname">Kowhai&#39;s Books</p>', self.made()[1])


class ClientDataScopeTests(unittest.TestCase):
    """Finding 9 (low): the proposed standing instruction did not say what it covers, so an assistant following it
    could mask the people Pace's own records name, and it did not say what an assistant that cannot run scripts does."""

    def test_the_standing_instruction_says_what_it_covers(self):
        text = (ADD_INS / "Getting started/ADD-IN.md").read_text(encoding="utf-8")
        [line] = re.findall(r"^    - \*\*Client data stays in files\*\*.*$", text, re.M)
        self.assertIn("This covers clients' and other people's data in files and systems, such as spreadsheets and "
                      "exports, not Pace's own records and pages.", line)
        self.assertIn("an assistant that cannot run scripts asks the owner before opening such a file", line)


class UnnamedMutantTests(BrandCase):
    """Not findings: mutants of 16f5f78 that the review ran and no test held, though it did not name them as gaps:
    name-printable-unchecked, own-addins-case-sensitive, links-no-dedupe, links-no-title, links-folder-in-pace-root-all
    and brand-check-two-kits-fix. Each test passes on 16f5f78 and fails on its mutant."""

    def voice(self, link: str) -> None:
        where = self.f.root / "3 My add-ins/Kowhai voice"
        where.mkdir(parents=True, exist_ok=True)
        (where / "ADD-IN.md").write_text(f"# Kowhai voice\n\n**Purpose:** Invented.\n\nSee {link}.\n", encoding="utf-8")
        add_line(self.f.root, "- **Kowhai voice** - Invented. `3 My add-ins/Kowhai voice/ADD-IN.md`")

    def test_a_name_with_a_character_pages_cannot_show_is_not_shown(self):
        switch_on(self.f.root, "Kowhai brand kit", dict(KIT, name="Kowhai\u0007Books"))
        out, text = self.made()
        self.assertTrue(out["brand_kit"]["used"])
        self.assertNotIn('class="brandname"', text)
        self.assertNotIn("\u0007", text)

    def test_the_owner_s_add_ins_folder_counts_however_its_name_is_cased(self):
        where = self.f.root / "3 my add-ins/Kowhai brand kit"
        where.mkdir(parents=True, exist_ok=True)
        (where / "ADD-IN.md").write_text("# Kowhai brand kit\n\n**Purpose:** Invented brand.\n", encoding="utf-8")
        (where / "brand-tokens.json").write_text(json.dumps(KIT), encoding="utf-8")
        add_line(self.f.root, "- **Kowhai brand kit** - Invented brand for pages. `3 my add-ins/Kowhai brand kit/ADD-IN.md`")
        out, text = self.made()
        self.assertTrue(out["brand_kit"]["used"])
        self.assertIn('<p class="brandname">Kowhai Books</p>', text)

    def test_an_add_in_switched_on_twice_is_checked_once(self):
        self.voice("[the list](gone.md)")
        add_line(self.f.root, "- **Kowhai voice** - Invented. `3 My add-ins/Kowhai voice/ADD-IN.md`")
        [item] = findings(check(self.f.root), "add-in-links")
        self.assertIn("links to 1 file that is not there: gone.md (in 3 My add-ins/Kowhai voice/ADD-IN.md).",
                      item["message"])

    def test_a_link_with_a_title_is_checked(self):
        self.voice('[the list](gone.md "The list")')
        [item] = findings(check(self.f.root), "add-in-links")
        self.assertIn("links to 1 file that is not there: gone.md (in 3 My add-ins/Kowhai voice/ADD-IN.md).",
                      item["message"])

    def test_an_add_in_in_the_pace_folder_itself_is_checked_alone(self):
        (self.f.root / "ADD-IN.md").write_text("# Loose\n\n**Purpose:** Invented.\n", encoding="utf-8")
        (self.f.root / "Old notes.md").write_text("See [the list](gone.md).\n", encoding="utf-8")
        add_line(self.f.root, "- **Loose** - Invented. `ADD-IN.md`")
        self.assertEqual(findings(check(self.f.root), "add-in-links"), [])

    def test_two_brand_kits_are_told_to_switch_one_off(self):
        switch_on(self.f.root, "Kowhai brand kit")
        switch_on(self.f.root, "Pohutu brand kit", dict(KIT, name="Pohutu Trust"))
        [item] = findings(check(self.f.root), "brand-kit")
        self.assertEqual(item["fix"], "Switch off all but one brand kit in Pace.md's add-in index.")


if __name__ == "__main__":
    unittest.main()
