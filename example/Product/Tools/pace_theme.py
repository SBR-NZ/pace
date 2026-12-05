#!/usr/bin/env python3
"""Pace's page theme: SBR's look by default, or the owner's own brand from a brand kit add-in.

A brand kit is an add-in of the owner's own, switched on in Pace.md's add-in index, whose folder in 3 My add-ins/
holds a brand-tokens.json with a page part: the brand's text, background and accent colours, and optionally a
highlight colour and a font, beside the brand's name. The overview tool uses it in place of SBR's look. Each colour is
checked for contrast, and one too hard to read is replaced by one that is not, and the result says so.

Standard library only; Python 3.9 or later. Help: Product/Help/add-ins.md, under Brand kits.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path, PurePosixPath

TOKENS = "brand-tokens.json"
OWN_ADDINS = ("3 My add-ins", "Pace/Add-ins/My add-ins")  # the second in a folder made before 3.11.0
INDEX_PART = "add-in-index"
YOUR_LINES = "<!-- Your lines go below this one. Pace updates never change them. -->"
INDEX_LINE = re.compile(r"^- \*\*(?P<name>[^*]+)\*\* - (?P<purpose>[^`]+?) `(?P<path>[^`]+)`\s*$")
HEX = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
FONT = re.compile(r"^[^\W_][\w -]{0,59}$")  # letters and digits in any language, spaces, hyphens: nothing CSS reads
MAX_TOKENS_BYTES = 65536
MAX_NAME = 60
READABLE = 4.5  # the contrast WCAG asks of ordinary text
WHITE = "#ffffff"

# SBR's look, as the Project overview template has it: an accent too hard to read falls back to Pace's own.
SBR = {"text": "#35293d", "background": "#faf6f0", "accent": "#4f5c10", "highlight": "#dbf36b"}
ROLES = ("bg", "panel", "text", "muted", "rule", "accent", "mark", "on-mark")
# SBR's look in full, as the Project overview template's style block has it, for a page made without that template,
# such as a research brief's.
SBR_LOOK = {
    "light": {"bg": "#faf6f0", "panel": "#f2ebe2", "text": "#35293d", "muted": "#5e5068", "rule": "#e9e0d8",
              "accent": "#4f5c10", "mark": "#dbf36b", "on-mark": "#35293d"},
    "dark": {"bg": "#35293d", "panel": "#3f3248", "text": "#faf6f0", "muted": "#c9bad6", "rule": "#5a4a66",
             "accent": "#dbf36b", "mark": "#dbf36b", "on-mark": "#35293d"},
    "print": {"bg": "#ffffff", "panel": "#ffffff", "text": "#35293d", "muted": "#4b3f55", "rule": "#b5a79a",
              "accent": "#4f5c10", "mark": "#ffffff", "on-mark": "#35293d"},
}
SBR_FONT = '"Instrument Sans", Arial, sans-serif'


# ------------------------------------------------------------------ colours

def rgb(colour: str) -> tuple:
    value = colour.lstrip("#")
    return tuple(int(value[index:index + 2], 16) for index in (0, 2, 4))


def hex_of(channels) -> str:
    return "#" + "".join(f"{max(0, min(255, int(round(channel)))):02x}" for channel in channels)


def mix(one: str, other: str, share: float) -> str:
    """one moved share of the way towards other."""
    return hex_of(a + (b - a) * share for a, b in zip(rgb(one), rgb(other)))


def luminance(colour: str) -> float:
    def linear(channel: int) -> float:
        value = channel / 255
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
    red, green, blue = (linear(channel) for channel in rgb(colour))
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(one: str, other: str) -> float:
    light, dark = sorted((luminance(one), luminance(other)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def readable(colour: str, *grounds: str) -> bool:
    return all(contrast(colour, ground) >= READABLE for ground in grounds)


def normal(colour: str) -> str:
    """#rgb or #rrggbb as lower-case #rrggbb."""
    value = colour.strip().lower()
    return "#" + "".join(ch * 2 for ch in value[1:]) if len(value) == 4 else value


def towards(start: str, end: str, share: float, *others: str) -> str:
    """start moved up to share of the way towards end, as far as it stays readable with every one of others; start
    itself when no step does."""
    steps = 10
    for step in range(steps, 0, -1):
        colour = mix(start, end, share * step / steps)
        if readable(colour, *others):
            return colour
    return start


def pale(accent: str, background: str, text: str) -> str:
    """The deepest shade of the accent, towards the background, that the text can be read on; the background itself
    when no shade is light enough."""
    for step in range(0, 21):
        colour = mix(accent, background, step / 20)
        if readable(text, colour):
            return colour
    return background


def stand_in(mark: str, background: str) -> str:
    """How a note names what pages use behind work due today in place of the brand's highlight."""
    return "its background" if mark == background else "a pale shade of its accent"


def escape(text: str) -> str:
    """Text made safe for a page, as the page template escapes it: & first, then < > " and '."""
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
            .replace("'", "&#39;"))


# ------------------------------------------------------------------ finding the brand kit

def switched_on(pace: Path) -> list:
    """(name, path) for each add-in that Pace.md's add-in index switches on, in order, read as the health check reads
    it: the lines below the mark in the first Add-in index part. Empty when Pace.md cannot be read."""
    try:
        text = (pace / "Pace.md").read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return []
    found, state = [], "before"
    for line in text.splitlines():
        if line.startswith("## "):
            if state != "before":
                break  # the first Add-in index part has ended
            if re.sub(r"[^a-z0-9]+", "-", line[3:].lower()).strip("-") == INDEX_PART:
                state = "part"
            continue
        if state == "part":
            if line.strip() == YOUR_LINES:
                state = "below"
            continue
        if state == "below":
            match = INDEX_LINE.match(line.strip())
            if match:
                found.append((match["name"].strip(), match["path"]))
    return found


def inside(pace: Path, path: str):
    """The path's parts once tidied, when it names something inside the Pace folder; None when it is absolute or
    leaves the folder."""
    written = path.replace("\\", "/")
    if PurePosixPath(written).is_absolute() or re.match(r"^[A-Za-z]:", written):
        return None
    tidied = os.path.normpath(written).replace("\\", "/")
    if tidied == ".." or tidied.startswith("../") or tidied in ("", "."):
        return None
    return PurePosixPath(tidied).parts


def own_place(parts) -> bool:
    """True when parts name a file in an add-in's own folder among the owner's own add-ins."""
    lowered = [part.casefold() for part in parts]
    for own in OWN_ADDINS:
        root = [part.casefold() for part in PurePosixPath(own).parts]
        if lowered[:len(root)] == root and len(parts) >= len(root) + 2:
            return True
    return False


def brand_kits(pace: Path) -> tuple:
    """([(name, tokens file)], [(name, tokens file)]): the switched-on add-ins of the owner's own whose folder holds
    brand-tokens.json, each folder once, and those that hold one but are not the owner's own, such as a shipped add-in,
    which are never used. An add-in whose path leaves the Pace folder is not looked at."""
    kits, ignored, seen = [], [], set()
    for name, path in switched_on(pace):
        parts = inside(pace, path)
        if parts is None:
            continue
        tokens = pace.joinpath(*parts).parent / TOKENS
        try:
            if not tokens.is_file():
                continue
            key = os.path.normcase(os.path.realpath(tokens))
        except (OSError, ValueError):
            continue
        if key in seen:
            continue
        seen.add(key)
        (kits if own_place(parts) else ignored).append((name, tokens))
    return kits, ignored


def relative(pace: Path, path: Path) -> str:
    try:
        return path.relative_to(pace).as_posix()
    except ValueError:
        return path.as_posix()


# ------------------------------------------------------------------ the theme

def default(notes=None, source=None, kits=None, problems=None) -> dict:
    """SBR's look: nothing to add to the template's styles, and its wordmark kept."""
    return {"used": False, "name": None, "source": source, "kits": kits or [], "css": "", "mark": None, "kept": [],
            "notes": list(notes or []), "problems": sorted(problems or []), "font": None}


def load(pace: Path) -> dict:
    """The theme for the pages Pace makes in this Pace folder.

    used is True when a brand kit's look is used: css then holds the styles to add after the template's, and mark the
    brand's name for the top of the page. notes say, in plain words, anything of a brand kit that was not used, and
    why; problems names their kinds (file, two, place, colour, name, font); kept lists the brand's colours that were
    replaced because they were too hard to read. Nothing in a brand kit stops a page: one that cannot be used keeps
    SBR's look.
    """
    try:
        kits, ignored = brand_kits(pace)
    except (OSError, ValueError, RecursionError):
        kits, ignored = [], []
    names = [relative(pace, path) for _, path in kits]
    placed = [f"{relative(pace, path)} is beside an add-in that is not one of the owner's own, so it is not used: a brand "
              "kit is an add-in in its own folder in 3 My add-ins/." for _, path in ignored]
    if not kits:
        return default(placed, problems={"place"} if placed else None)
    if len(kits) > 1:
        listed = " and ".join(f"{name} ({where})" for (name, _), where in zip(kits, names))
        return default([f"Two or more brand kits are switched on, {listed}, so pages keep SBR's look until all but one are "
                        "switched off."] + placed, kits=names, problems={"two"})
    _, path = kits[0]
    where = names[0]
    try:
        if path.stat().st_size > MAX_TOKENS_BYTES:
            return default([f"{where} is larger than {MAX_TOKENS_BYTES // 1024} KB, so it was not read and pages keep SBR's "
                            "look."] + placed, where, names, {"file"})
        data = json.loads(path.read_bytes().decode("utf-8-sig"))
    except (OSError, UnicodeDecodeError, ValueError, RecursionError) as error:
        said = "nests too deep" if isinstance(error, RecursionError) else str(error)
        return default([f"{where} could not be read as JSON ({said}), so pages keep SBR's look."] + placed, where, names,
                       {"file"})
    try:
        theme = from_tokens(data, where, names)
    except Exception as error:  # noqa: BLE001 - a brand kit never stops a page; it keeps SBR's look
        return default([f"{where} could not be used ({type(error).__name__}), so pages keep SBR's look."] + placed, where,
                       names, {"file"})
    theme["notes"] += placed
    if placed:
        theme["problems"] = sorted(set(theme["problems"]) | {"place"})
    return theme


def from_tokens(data, where: str, names: list) -> dict:
    page = data.get("page") if isinstance(data, dict) else None
    if not isinstance(page, dict):
        return default([f"{where} has no page part, so pages keep SBR's look. Add-ins help, under Brand kits, shows one."],
                       where, names, {"file"})
    named = {}
    colours = data.get("colours")
    if isinstance(colours, dict):
        named = {key: normal(value) for key, value in colours.items()
                 if isinstance(key, str) and isinstance(value, str) and HEX.match(value.strip())}

    def colour(role: str):
        value = page.get(role)
        if isinstance(value, str) and value in named:
            return named[value]
        if isinstance(value, str) and HEX.match(value.strip()):
            return normal(value)
        return None

    text, background, accent = colour("text"), colour("background"), colour("accent")
    missing = [role for role, value in (("text", text), ("background", background), ("accent", accent)) if value is None]
    if missing:
        said = " and ".join(missing)
        return default([f"{where} gives no usable {said} colour in its page part, so pages keep SBR's look. Each is a colour "
                        "such as #1f2a44, or the name of one in its colours part."], where, names, {"file"})
    if luminance(text) >= luminance(background):
        return default([f"{where} gives a text colour no darker than its background. Pages need dark text on a light "
                        "background, so they keep SBR's look."], where, names, {"file"})
    if not readable(text, background):
        return default([f"{where} gives text and background colours too close to read ({contrast(text, background):.1f}:1, "
                        f"where {READABLE}:1 is needed), so pages keep SBR's look."], where, names, {"file"})

    notes, kept, problems = [], [], set()
    highlight = colour("highlight")
    shade = stand_in(pale(accent, background, text), background)
    if page.get("highlight") is not None and highlight is None:
        notes.append(f"Its highlight is not a colour such as #f2d16b, so pages use {shade} there.")
        kept.append("highlight")
        problems.add("colour")
    elif highlight is None and shade == "its background":
        notes.append("It has no highlight, and its text is too hard to read on any shade of its accent, so pages use its "
                     "background there.")
        problems.add("colour")
    theme = derive(text, background, accent, highlight, notes, kept, problems)

    font = page.get("font")
    family = None
    if font is not None:
        if isinstance(font, str) and FONT.match(" ".join(font.split())):
            family = " ".join(font.split())
        else:
            notes.append("Its font is not a plain font name of letters, digits, spaces and hyphens, such as Montserrat, so "
                         "pages keep SBR's font.")
            problems.add("font")

    name = " ".join(data.get("name").split()) if isinstance(data.get("name"), str) else ""
    mark = ""
    if not name:
        notes.append("It has no name, so pages show none at the top.")
    elif len(name) > MAX_NAME:
        notes.append(f"Its name is longer than {MAX_NAME} characters, so pages show none at the top.")
    elif not name.isprintable():
        notes.append("Its name has a character pages cannot show, so they show none at the top.")
    else:
        mark = f'<p class="brandname">{escape(name)}</p>'
    if not mark:
        problems.add("name")
        name = None
    notes = [f"{where}: {note}" for note in notes]
    return {"used": True, "name": name, "source": where, "kits": names, "css": css(theme, family), "mark": mark,
            "kept": kept, "notes": notes, "problems": sorted(problems), "colours": theme, "font": family}


def derive(text: str, background: str, accent: str, highlight, notes: list, kept: list, problems: set) -> dict:
    """The page's colours in light, dark and print, from the brand's text, background and accent colours and its
    highlight (None when it gave none), each checked against what it is read on. notes, kept and problems are added
    to."""
    light = {"text": text, "bg": background, "rule": mix(background, text, 0.12), "on-mark": text}
    if readable(accent, background):
        light["accent"] = accent
    else:
        light["accent"] = SBR["accent"] if readable(SBR["accent"], background) else text
        instead = "Pace's accent" if light["accent"] == SBR["accent"] else "its text colour"
        notes.append(f"Its accent is too close to its background to read ({contrast(accent, background):.1f}:1, where "
                     f"{READABLE}:1 is needed), so pages use {instead} there.")
        kept.append("accent")
        problems.add("colour")
    # A faint shade of the text over the background, only as deep as keeps the text and the accent readable on it.
    light["panel"] = towards(background, text, 0.05, text, light["accent"])
    light["muted"] = towards(text, background, 0.25, background, light["panel"])
    if highlight is None:
        light["mark"] = pale(accent, background, text)
    elif readable(text, highlight):
        light["mark"] = highlight
    else:
        light["mark"] = pale(accent, background, text)
        notes.append(f"Its text is too hard to read on its highlight, so pages use {stand_in(light['mark'], background)} "
                     "there.")
        kept.append("highlight")
        problems.add("colour")

    dark = {"bg": text, "text": background, "rule": mix(text, background, 0.2), "mark": light["mark"], "on-mark": text}
    # The light mark can always be read on the text colour, so plain text is left only when it is the background itself.
    dark["accent"] = next((choice for choice in (light["mark"], accent) if choice != background and readable(choice, text)),
                          background)
    if dark["accent"] == background:
        which = "Its accent does not stand out" if highlight is None else "Neither its accent nor its highlight stands out"
        notes.append(f"{which} on a dark screen, so dark pages show plain text there.")
        problems.add("colour")
    dark["panel"] = towards(text, background, 0.06, background, dark["accent"])
    dark["muted"] = towards(background, text, 0.25, text, dark["panel"])

    printed = {"bg": WHITE, "panel": WHITE, "text": text, "mark": WHITE, "on-mark": text,
               "rule": mix(WHITE, text, 0.35), "muted": towards(text, WHITE, 0.12, WHITE)}
    if readable(light["accent"], WHITE):
        printed["accent"] = light["accent"]
    else:
        printed["accent"] = text
        notes.append("Its accent is too light for printed pages, so they show its text colour there.")
        problems.add("colour")
    return {"light": light, "dark": dark, "print": printed}


def block(colours: dict, indent: str = "  ") -> str:
    return "\n".join(f"{indent}--{role}: {colours[role]};" for role in ROLES)


def css(theme: dict, family) -> str:
    """The styles to add after the template's own: the brand's colours, its font first when it names one, and the
    brand's name at the top of the page."""
    lines = ["<style>", ":root {", block(theme["light"]), "}", "@media (prefers-color-scheme: dark) {", "  :root {",
             block(theme["dark"], "    "), "  }", "}", "@media print {", "  :root {", "    color-scheme: light;",
             block(theme["print"], "    "), "  }", "}"]
    if family:
        lines.append(f'body {{ font-family: "{family}", "Instrument Sans", Arial, sans-serif; }}')
    lines += [".brandname { margin: 0; color: var(--text); font-size: 1.35rem; font-weight: 600; line-height: 1.2; "
              "overflow-wrap: anywhere; }", "</style>"]
    return "\n".join(lines)


def page_tokens(theme: dict) -> str:
    """The colour tokens and font for a page Pace makes without the overview template, such as a research brief's: the
    brand kit's look when theme uses one, otherwise SBR's. Dark colours follow the viewer's setting unless the page
    is told otherwise with data-theme, as a private Claude page can be; printed pages use their own."""
    colours = theme["colours"] if theme.get("used") and theme.get("colours") else SBR_LOOK
    family = f'"{theme["font"]}", {SBR_FONT}' if theme.get("used") and theme.get("font") else SBR_FONT
    return "\n".join([
        ":root {", "  color-scheme: light;", block(colours["light"]), f"  --font: {family};", "}",
        "@media (prefers-color-scheme: dark) {", '  :root:not([data-theme="light"]) {', "    color-scheme: dark;",
        block(colours["dark"], "    "), "  }", "}",
        ':root[data-theme="dark"] {', "  color-scheme: dark;", block(colours["dark"]), "}",
        "@media print {", "  :root, :root[data-theme] {", "    color-scheme: light;", block(colours["print"], "    "), "  }", "}",
    ])
