#!/usr/bin/env python3
"""Pace research briefs: make a brief's folder, check it, give its dates, and build its page from the research.

A research brief is an add-in of the owner's own, made with the Research brief add-in: a folder in 3 My add-ins/ holding
its ADD-IN.md, Brief.md (what to research, in which sections, and how often) and Watch list.md (topics covered on every
run). The assistant does the research and writes it into a research file; this tool checks that file against the brief,
tidies what it safely can, and builds one self-contained page in Pace's shared theme, with the owner's name at the top:
for a private Claude page, or, with --save, as a new page in 2 Views/. Every command prints one JSON object: "status" is
the honest outcome and "message" says it in plain words. It changes nothing outside the brief's own folder and 2 Views/,
and replaces no file in either.

Standard library only; Python 3.9 or later. Help: Product/Help/research-briefs.md and the Research brief add-in.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import importlib.util
import json
import math
import os
import re
import sys
import unicodedata
from pathlib import Path

sys.dont_write_bytecode = True  # keep Product/ free of cache files

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("pace_record", HERE / "pace_record.py")
pr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pr)
_spec = importlib.util.spec_from_file_location("pace_theme", HERE / "pace_theme.py")
pt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pt)

OWN_ADDINS = "3 My add-ins"
VIEWS_DIR = "2 Views"
BRIEF_FILE = "Brief.md"
WATCH_FILE = "Watch list.md"
ADDIN_FILE = "ADD-IN.md"
PRODUCT_NAME = "Pace by SBR"
SHIPPED_ADDIN = "Product/Pace add-ins/Research brief/ADD-IN.md"

HOW_OFTEN = {"daily": 1, "weekly": 7, "fortnightly": 14, "monthly": 31}  # days in one run's period
DEFAULT_HOW_OFTEN = "weekly"
PRIORITIES = ("HIGH", "MED", "FYI")
BADGE = {"HIGH": "High", "MED": "Med", "FYI": "FYI"}
BADGE_HELP = {"HIGH": "Needs action soon", "MED": "Worth planning for", "FYI": "Background"}
DEFAULT_ITEMS = 3
MOST_ITEMS = 10
MAX_SUMMARY = 5
MAX_SOURCES = 3
MAX_NAME = 60
MAX_FILE_BYTES = 256 * 1024
WATCH = "watch"
EM_DASH = chr(0x2014)
WORDS_PER_MINUTE = 200
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
SHORT_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

SECTION_LINE = re.compile(r"^- \*\*(?P<title>[^*]+?)\*\*(?: \((?P<tags>[^)]*)\))? - (?P<what>\S.*)$")
SETTING_LINE = re.compile(r"^- (?P<key>[A-Za-z][A-Za-z ]*?)\s*:\s*(?P<value>.*)$")
BULLET = re.compile(r"^\s*[-*]\s+(?P<text>.*\S)\s*$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LINK = re.compile(r"^https?://\S+$")
FOLDER_NAME = re.compile(r'^[^<>:"/\\|?*\x00-\x1f.][^<>:"/\\|?*\x00-\x1f]*$')


class Stop(Exception):
    """The command cannot go on; the message says why in plain words."""


class ResearchError(ValueError):
    """The research file cannot be used; the message says why."""


def esc(text) -> str:
    return html.escape(str(text), quote=True)


def plain(text) -> str:
    return " ".join(str(text or "").split())


def day_words(day: dt.date) -> str:
    return pr.day_words(day)


def plural(count: int, word: str) -> str:
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def short_day(day: dt.date) -> str:
    return f"{day.day} {SHORT_MONTHS[day.month - 1]}"


# ------------------------------------------------------------------ the brief's folder

def brief_folder(pace: Path, given: str) -> Path:
    """The brief's folder: a name alone is a folder in 3 My add-ins/, any other path starts from the Pace folder."""
    written = (given or "").strip().replace("\\", "/").rstrip("/")
    if not written:
        raise Stop("Say which brief with --brief, such as --brief \"Weekly brief\".")
    if "/" not in written and not re.match(r"^[A-Za-z]:", written):
        return pace / OWN_ADDINS / written
    return pr.given_file(pace, written)


def read_text(path: Path, what: str) -> str:
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            raise Stop(f"{what} is larger than {MAX_FILE_BYTES // 1024} KB, so it was not read.")
        return path.read_bytes().decode("utf-8-sig")
    except FileNotFoundError:
        raise Stop(f"{what} was not found.") from None
    except UnicodeDecodeError:
        raise Stop(f"{what} is not UTF-8 text; save it as UTF-8.") from None
    except OSError as error:
        raise Stop(f"{what} could not be read ({error}).") from None


def readable_lines(text: str) -> list:
    """The lines of a Markdown file, leaving out fenced code and HTML comments, where examples and notes go."""
    kept, fence, comment = [], False, False
    for line in text.splitlines():
        stripped = line.strip()
        if comment:
            if "-->" in stripped:
                comment = False
            continue
        if stripped.startswith(("```", "~~~")):
            fence = not fence
            continue
        if fence:
            continue
        if stripped.startswith("<!--"):
            comment = "-->" not in stripped
            continue
        kept.append(line.rstrip())
    return kept


def part_id(heading: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", heading.lower()).strip("-")


def parts_of(lines: list) -> dict:
    """The lines under each ## heading, by the heading's id."""
    parts, current = {}, None
    for line in lines:
        if line.startswith("## "):
            current = part_id(line[3:])
            parts.setdefault(current, [])
            continue
        if current is not None:
            parts[current].append(line)
    return parts


def section_id(title: str, taken: set) -> str:
    folded = unicodedata.normalize("NFKD", title)
    base = re.sub(r"[^a-z0-9]+", "-", "".join(ch for ch in folded if not unicodedata.combining(ch)).lower()).strip("-")
    return base or f"section-{len(taken) + 1}"


def read_brief(folder: Path) -> dict:
    """The brief's settings, groups and sections from its Brief.md, with anything that stops a page under problems."""
    if not folder.is_dir():
        raise Stop(f"There is no brief folder at {folder}.")
    text = read_text(folder / BRIEF_FILE, f"{BRIEF_FILE} in {folder.name}")
    parts = parts_of(readable_lines(text))
    problems, notes = [], []

    settings = {}
    for line in parts.get("settings", []):
        match = SETTING_LINE.match(line.strip())
        if match:
            settings[match["key"].strip().casefold()] = match["value"].strip().strip("`").strip()
    if "settings" not in parts:
        notes.append(f"{BRIEF_FILE} has no Settings part, so the brief is named after its folder and runs weekly.")

    title = plain(settings.get("title")) or folder.name
    if len(title) > MAX_NAME or not title.isprintable():
        problems.append(f"Its title is longer than {MAX_NAME} characters or has a character a page cannot show.")
        title = folder.name
    how_often = plain(settings.get("how often") or DEFAULT_HOW_OFTEN).casefold()
    if how_often not in HOW_OFTEN:
        problems.append(f"How often is {how_often!r}; write daily, weekly, fortnightly or monthly.")
        how_often = DEFAULT_HOW_OFTEN
    page = plain(settings.get("page"))
    if not LINK.match(page):
        page = None
    items = settings.get("items per section", "")
    most = DEFAULT_ITEMS
    if items:
        if items.isdigit() and 1 <= int(items) <= MOST_ITEMS:
            most = int(items)
        else:
            problems.append(f"Items per section is {items!r}; write a number from 1 to {MOST_ITEMS}.")

    groups, taken = [], set()
    if "sections" not in parts:
        problems.append(f"{BRIEF_FILE} has no Sections part, so there is nothing to research yet.")
    for line in parts.get("sections", []):
        if line.startswith("### "):
            groups.append({"title": plain(line[4:]), "sections": []})
            continue
        if not line.lstrip().startswith(("- ", "* ")):
            continue
        match = SECTION_LINE.match(line.strip())
        if not match:
            problems.append(f"This line in Sections is not in the form - **Title** - what to look for: {plain(line)[:120]}")
            continue
        label, general = "", False
        for tag in (match["tags"] or "").split(","):
            tag = plain(tag)
            if not tag:
                continue
            if tag.casefold() == "general":
                general = True
            elif tag.casefold().startswith("label:") and plain(tag[6:]):
                label = plain(tag[6:])
            else:
                problems.append(f"The section {plain(match['title'])} has {tag!r} in brackets; only general and "
                                "label: <name> are read there.")
        name = plain(match["title"])
        sid = section_id(name, taken)
        if sid in taken:
            problems.append(f"Two sections are called {name}, or close enough to share the id {sid}; give each its own title.")
            continue
        taken.add(sid)
        if not groups:
            groups.append({"title": "", "sections": []})
        groups[-1]["sections"].append({"id": sid, "title": name, "label": label, "general": general,
                                       "what": plain(match["what"])})
    groups = [group for group in groups if group["sections"]]
    if "sections" in parts and not groups:
        problems.append("Sections has no section lines yet, such as - **Housing market** - prices, rents and lending rules.")
    if groups and all(section["general"] for group in groups for section in group["sections"]):
        notes.append("Every section is marked general, which makes no difference: general only matters beside others.")

    topics, watch_note = read_watch_list(folder)
    if watch_note:
        notes.append(watch_note)
    return {"folder": folder, "title": title, "how_often": how_often, "page": page, "most": most, "groups": groups,
            "sections": [section for group in groups for section in group["sections"]], "topics": topics,
            "problems": problems, "notes": notes}


def read_watch_list(folder: Path) -> tuple:
    """The watch-list topics, one bullet each, in order; and a note when there is no watch list."""
    path = folder / WATCH_FILE
    if not path.is_file():
        return [], f"There is no {WATCH_FILE}, so the page leaves the Watch list out."
    topics = []
    for line in readable_lines(read_text(path, f"{WATCH_FILE} in {folder.name}")):
        match = BULLET.match(line)
        if match:
            topics.append(plain(match["text"]))
    return topics, ""


# ------------------------------------------------------------------ dates

def owner_now(pace: Path, at: str | None = None) -> tuple:
    """(now in the owner's time zone, the zone's name, a note when this computer's own zone was used)."""
    try:
        name, zone = pr.owner_time_zone(pace)
    except ValueError as error:
        raise Stop(f"The owner's time zone cannot be used: {error}. Nothing was made.") from None
    note = "" if zone else "Pace.md names no time zone, so this computer's own was used."
    zone = zone or dt.datetime.now().astimezone().tzinfo
    moment = dt.datetime.now(dt.timezone.utc) if at is None else at
    return moment.astimezone(zone), name, note


def run_day(text: str | None, today: dt.date) -> dt.date:
    if not text:
        return today
    if not DATE.match(text):
        raise Stop(f"--run-date must be a date such as 2026-11-30, not {text!r}.")
    try:
        return dt.date.fromisoformat(text)
    except ValueError:
        raise Stop(f"--run-date {text} is not a real date.") from None


def nearest_monday(day: dt.date) -> dt.date:
    weekday = day.weekday()
    return day - dt.timedelta(days=weekday) if weekday <= 3 else day + dt.timedelta(days=7 - weekday)


def dates_for(run_date: dt.date, how_often: str) -> dict:
    """The edition a run is for, and its research window: two periods up to the run date, the latest period first."""
    days = HOW_OFTEN[how_often]
    if how_often == "daily":
        edition = f"{WEEKDAYS[run_date.weekday()]} {day_words(run_date)}"
    elif how_often == "monthly":
        month = run_date + dt.timedelta(days=15)  # the month nearest the run, as a weekly brief takes the Monday nearest
        edition = f"{pr.MONTHS[month.month - 1]} {month.year}"
    else:
        edition = f"{'Week' if how_often == 'weekly' else 'Fortnight'} of {day_words(nearest_monday(run_date))}"
    return {"run_date": run_date, "edition": edition, "window_start": run_date - dt.timedelta(days=2 * days - 1),
            "recent_start": run_date - dt.timedelta(days=days - 1), "window_days": 2 * days}


def stamp(moment: dt.datetime) -> str:
    hour = moment.hour % 12 or 12
    return (f"{WEEKDAYS[moment.weekday()][:3]} {moment.day} {SHORT_MONTHS[moment.month - 1]} {moment.year}, "
            f"{hour}:{moment.minute:02d} {'am' if moment.hour < 12 else 'pm'} {moment.tzname() or ''}").strip()


# ------------------------------------------------------------------ the research file

def blank(brief: dict) -> dict:
    return {"summary": [], "sections": {section["id"]: [] for section in brief["sections"]},
            "watch": [{"topic": topic, "items": []} for topic in brief["topics"]]}


def is_link(value) -> bool:
    return isinstance(value, str) and LINK.match(value.strip()) is not None


def clean_text(value: str) -> str:
    """House style: no em dashes in prose."""
    return re.sub(r"\s*" + EM_DASH + r"\s*", " - ", value).strip()


def require(condition, message: str) -> None:
    if not condition:
        raise ResearchError(message)


def valid_date(value) -> bool:
    if value == "":
        return True
    if not isinstance(value, str) or not DATE.match(value):
        return False
    try:
        dt.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def topic_key(value) -> str:
    return plain(value) if isinstance(value, str) else ""


def one_item(raw, where: str, notes: list, dated: bool):
    require(isinstance(raw, dict), f"{where} is not an object")
    for key in ("headline", "summary", "why"):
        require(isinstance(raw.get(key), str) and raw[key].strip(), f"{where}.{key} is missing")
    require(raw.get("priority") in PRIORITIES, f"{where}.priority is not HIGH, MED or FYI")
    require(isinstance(raw.get("catchup", False), bool), f"{where}.catchup is not true or false")
    require(isinstance(raw.get("sources", []), list), f"{where}.sources is not a list")
    published = raw.get("published", "")
    if not valid_date(published):
        if dated:
            notes.append(f"{where}: dropped an item with an unreadable date {published!r}")
            return None
        notes.append(f"{where}: left out an unreadable date {published!r}")
        published = ""
    sources = []
    for source in raw.get("sources", []):
        if isinstance(source, dict) and is_link(source.get("url")) and isinstance(source.get("name"), str) \
                and source["name"].strip():
            sources.append({"name": clean_text(source["name"]), "url": source["url"].strip()})
    url = raw.get("url", "")
    if not is_link(url):
        if not sources:
            notes.append(f"{where}: dropped an item with no working link")
            return None
        url = sources[0]["url"]
    if not sources:
        sources = [{"name": "Source", "url": url.strip()}]
    return {"priority": raw["priority"], "catchup": bool(raw.get("catchup", False)), "headline": clean_text(raw["headline"]),
            "url": url.strip(), "published": published, "summary": clean_text(raw["summary"]),
            "why": clean_text(raw["why"]), "sources": sources[:MAX_SOURCES]}


def item_list(raw_list, where: str, seen: set, notes: list, most: int, dates=None) -> list:
    require(isinstance(raw_list, list), f"{where} is not a list")
    kept = []
    for index, raw in enumerate(raw_list):
        item = one_item(raw, f"{where}[{index}]", notes, dates is not None)
        if item is None:
            continue
        if dates is not None and item["published"]:
            published = dt.date.fromisoformat(item["published"])
            if published < dates["window_start"]:
                notes.append(f"{where}[{index}]: dropped an item dated {item['published']}, before the research window "
                             f"starting {dates['window_start'].isoformat()}")
                continue
            if published > dates["run_date"]:
                notes.append(f"{where}[{index}]: dropped an item dated {item['published']}, after the run date "
                             f"{dates['run_date'].isoformat()}")
                continue
            catchup = published < dates["recent_start"]
            if item["catchup"] != catchup:
                item["catchup"] = catchup
                notes.append(f"{where}[{index}]: set catchup to {str(catchup).lower()}")
        if item["url"] in seen:
            notes.append(f"{where}[{index}]: dropped a second item for {item['url']}")
            continue
        if len(kept) == most:
            notes.append(f"{where}: kept the first {most} items")
            break
        seen.add(item["url"])
        kept.append(item)
    return kept


def ordered_watch(raw_watch: list, topics: list) -> list:
    """The research for each watch-list topic, in the watch list's order."""
    wanted = {topic_key(topic): topic for topic in topics}
    matched = {}
    for index, raw in enumerate(raw_watch):
        require(isinstance(raw, dict), f"watch[{index}] is not an object")
        key = topic_key(raw.get("topic"))
        if key in wanted:
            require(key not in matched, f"watch has the topic {wanted[key]!r} twice")
            matched[key] = (index, raw)
    if not matched:
        if not topics:
            return []
        require(len(topics) == 1, "the watch part's topics do not match Watch list.md; copy each topic's text exactly")
        return list(enumerate(raw_watch))
    ordered = []
    for topic in topics:
        key = topic_key(topic)
        require(key in matched, f"watch is missing the topic {topic!r}")
        ordered.append(matched[key])
    return ordered


def normalise(data, brief: dict, dates: dict) -> tuple:
    """The research checked against the brief: (brief page content, notes). What the page cannot use raises
    ResearchError; overruns it can safely repair, such as too many items or a link given twice, are fixed and noted."""
    notes = []
    require(isinstance(data, dict), "the research file is not one JSON object")
    raw_sections = data.get("sections")
    require(isinstance(raw_sections, dict), "sections is missing")
    known = [section["id"] for section in brief["sections"]]
    unknown = [key for key in raw_sections if key not in known]
    require(not unknown, f"sections has {', '.join(map(repr, unknown))}, which {BRIEF_FILE} does not have; its sections "
                         f"are {', '.join(known)}")
    general = {section["id"] for section in brief["sections"] if section["general"]}
    seen, sections = set(), {}
    # A link found in a general section and another stays in the other, so specific sections are read first.
    for sid in (sid for sid in known if sid not in general):
        sections[sid] = item_list(raw_sections.get(sid), sid, seen, notes, brief["most"], dates)

    topics = brief["topics"]
    raw_watch = data.get(WATCH, [])
    require(isinstance(raw_watch, list), "watch is not a list")
    require(len(raw_watch) == len(topics),
            f"watch covers {len(raw_watch)} topic{'s' if len(raw_watch) != 1 else ''} but {WATCH_FILE} has {len(topics)}")
    watch = []
    for topic, (index, raw) in zip(topics, ordered_watch(raw_watch, topics)):
        watch.append({"topic": topic, "items": item_list(raw.get("items"), f"watch[{index}]", seen, notes, brief["most"])})
    for sid in (sid for sid in known if sid in general):
        sections[sid] = item_list(raw_sections.get(sid), sid, seen, notes, brief["most"], dates)
    sections = {sid: sections[sid] for sid in known}

    raw_summary = data.get("summary")
    require(isinstance(raw_summary, list), "summary is missing")
    urls = {sid: {item["url"] for item in items} for sid, items in sections.items()}
    urls[WATCH] = {item["url"] for entry in watch for item in entry["items"]}
    summary = []
    for index, bullet in enumerate(raw_summary):
        if not (isinstance(bullet, dict) and isinstance(bullet.get("text"), str) and bullet["text"].strip()):
            notes.append(f"summary[{index}]: dropped an empty bullet")
            continue
        url = str(bullet.get("url") or "").strip()
        if not is_link(url) or url not in urls.get(bullet.get("section"), set()):
            notes.append(f"summary[{index}]: dropped a bullet that does not point at an item in its section")
            continue
        if len(summary) == MAX_SUMMARY:
            notes.append(f"summary: kept the first {MAX_SUMMARY} bullets")
            break
        summary.append({"text": clean_text(bullet["text"]), "section": bullet["section"], "url": url})
    high = [item for entry in watch for item in entry["items"] if item["priority"] == "HIGH"]
    high_urls = {item["url"] for item in high}
    covered = {bullet["url"] for bullet in summary if bullet["section"] == WATCH}
    for item in high:
        if item["url"] in covered:
            continue
        if len(summary) == MAX_SUMMARY:
            at = next((index for index in range(len(summary) - 1, -1, -1) if summary[index]["url"] not in high_urls),
                      len(summary) - 1)
            del summary[at]
        summary.append({"text": item["headline"], "section": WATCH, "url": item["url"]})
        covered.add(item["url"])
        notes.append(f"summary: added the High watch-list item {item['headline']!r}")
    total = sum(len(items) for items in sections.values()) + sum(len(entry["items"]) for entry in watch)
    require(summary or total == 0, "summary is empty although the research has items")
    return {"summary": summary, "sections": sections, "watch": watch}, notes


# ------------------------------------------------------------------ the page

STYLE = """
* { box-sizing: border-box; }
[hidden] { display: none !important; }
html { -webkit-text-size-adjust: 100%; text-size-adjust: 100%; }
body {
  margin: 0;
  background: var(--bg);
  color: var(--text);
  font: 17px/1.55 var(--font);
  padding: 0 16px 48px;
}
.page { max-width: 42rem; margin: 0 auto; }
a { color: var(--accent); text-underline-offset: 0.18em; text-decoration-thickness: 1px; }
a:focus-visible, button:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; border-radius: 4px; }
.masthead { padding: 28px 0 16px; display: grid; gap: 4px; border-bottom: 2px solid var(--text); }
.owner {
  margin: 0; color: var(--muted); font-size: 0.8rem; font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase;
  overflow-wrap: anywhere;
}
h1 { margin: 0; font-size: 2.2rem; font-weight: 500; line-height: 1.1; letter-spacing: -0.02em; overflow-wrap: anywhere; }
.edition { margin: 0; font-size: 1.2rem; }
.meta { margin: 4px 0 0; color: var(--muted); font-size: 0.85rem; }
nav.jump {
  position: sticky; top: 0; z-index: 2; background: var(--bg); border-bottom: 1px solid var(--rule);
  margin: 0 -16px; padding: 10px 16px; display: flex; gap: 8px; overflow-x: auto; scrollbar-width: none;
}
nav.jump::-webkit-scrollbar { display: none; }
.chip {
  flex: none; font: 600 0.85rem/1 var(--font); color: var(--text); text-decoration: none; background: var(--panel);
  border: 1px solid var(--rule); border-radius: 999px; padding: 8px 12px; cursor: pointer;
}
.chip[aria-pressed="true"] { background: var(--text); color: var(--bg); border-color: var(--text); }
.filters { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; padding: 16px 0 4px; }
.filters .label { color: var(--muted); font-size: 0.75rem; letter-spacing: 0.06em; text-transform: uppercase; margin-right: 4px; }
.count { font-variant-numeric: tabular-nums; }
.summary { background: var(--panel); border: 1px solid var(--rule); border-radius: 12px; padding: 16px 20px; margin: 16px 0 8px; }
.summary h2 { margin: 0 0 10px; font-size: 1.2rem; font-weight: 600; }
.summary ol { margin: 0; padding-left: 1.3em; display: grid; gap: 10px; }
.summary li::marker { color: var(--accent); font-weight: 600; }
.summary .where { font-size: 0.85rem; white-space: nowrap; }
.group { padding-top: 28px; scroll-margin-top: 64px; }
.group > h2 {
  margin: 0; color: var(--muted); font-size: 0.8rem; font-weight: 600; letter-spacing: 0.1em; text-transform: uppercase;
  display: flex; align-items: center; gap: 10px;
}
.group > h2::after { content: ""; flex: 1; height: 1px; background: var(--rule); }
section.sec { padding-top: 18px; scroll-margin-top: 64px; }
.sec-head { display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; margin: 0 0 4px; }
.sec-head h3 { margin: 0; font-size: 1.3rem; font-weight: 600; overflow-wrap: anywhere; }
.sec-head .tagline { color: var(--muted); font-size: 0.8rem; }
.pill {
  font-size: 0.75rem; font-weight: 600; font-variant-numeric: tabular-nums; color: var(--muted); background: var(--panel);
  border: 1px solid var(--rule); border-radius: 999px; padding: 1px 8px;
}
.pill.hot { background: var(--mark); color: var(--on-mark); border-color: var(--mark); }
.quiet { color: var(--muted); font-size: 0.95rem; margin: 2px 0 0; }
.topic { color: var(--muted); font-size: 0.9rem; margin: 0 0 4px; }
article.item { padding: 14px 0; border-top: 1px solid var(--rule); display: grid; gap: 6px; }
section.sec > article.item:first-of-type { border-top: 0; }
.tags { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; font-size: 0.75rem; }
.badge { font-weight: 600; letter-spacing: 0.06em; text-transform: uppercase; border-radius: 4px; padding: 1px 7px; border: 1px solid transparent; }
.badge.high { background: var(--mark); color: var(--on-mark); border-color: var(--on-mark); }
.badge.med { color: var(--accent); border-color: var(--accent); }
.badge.fyi { color: var(--muted); border-color: var(--rule); }
.badge.catchup { color: var(--muted); border-style: dashed; border-color: var(--muted); }
.date { color: var(--muted); }
h4 { margin: 0; font-size: 1.08rem; font-weight: 700; line-height: 1.35; overflow-wrap: anywhere; }
h4 a { color: var(--text); text-decoration: none; }
h4 a:hover { color: var(--accent); text-decoration: underline; }
.sum { margin: 0; }
.why { margin: 0; padding-left: 12px; border-left: 2px solid var(--accent); }
.why b { color: var(--accent); }
.src { margin: 0; font-size: 0.85rem; color: var(--muted); overflow-wrap: anywhere; }
.src a { color: var(--muted); }
footer { margin-top: 40px; padding-top: 16px; border-top: 1px solid var(--rule); font-size: 0.85rem; color: var(--muted); display: grid; gap: 4px; }
footer p { margin: 0; }
.credit { font-size: 0.75rem; font-weight: 600; }
@media (max-width: 480px) {
  body { font-size: 16px; }
  h1 { font-size: 1.9rem; }
  .summary { padding: 14px 16px; }
}
@media (prefers-reduced-motion: no-preference) {
  html { scroll-behavior: smooth; }
}
@media print {
  body { font-size: 10.5pt; padding: 0; }
  nav.jump, .filters { display: none; }
  article.item { break-inside: avoid; }
  .group > h2, .sec-head { break-after: avoid; }
}
"""

SCRIPT = """
(function () {
  var bar = document.querySelector('.filters');
  if (!bar) { return; }
  var buttons = Array.prototype.slice.call(bar.querySelectorAll('[data-filter]'));
  function show(level) {
    buttons.forEach(function (b) { b.setAttribute('aria-pressed', String(b.getAttribute('data-filter') === level)); });
    document.querySelectorAll('article.item').forEach(function (a) {
      a.hidden = level !== 'ALL' && a.getAttribute('data-priority') !== level;
    });
    document.querySelectorAll('section.sec').forEach(function (s) {
      s.hidden = level !== 'ALL' && !s.querySelector('article.item:not([hidden])');
    });
  }
  buttons.forEach(function (b) { b.addEventListener('click', function () { show(b.getAttribute('data-filter')); }); });
  bar.hidden = false;
})();
"""


def link(url: str, text: str) -> str:
    if LINK.match(url or ""):
        return f'<a href="{esc(url)}" rel="noopener">{esc(text)}</a>'
    return esc(text)


def all_items(content: dict):
    for items in content["sections"].values():
        yield from items
    for entry in content["watch"]:
        yield from entry["items"]


def reading_minutes(content: dict) -> int:
    words = sum(len(bullet["text"].split()) for bullet in content["summary"])
    for item in all_items(content):
        words += sum(len(item[key].split()) for key in ("headline", "summary", "why"))
    return max(1, math.ceil(words / WORDS_PER_MINUTE))


def render_item(item: dict) -> str:
    level = item["priority"]
    tags = [f'<span class="badge {level.lower()}" title="{esc(BADGE_HELP[level])}">{BADGE[level]}</span>']
    if item["catchup"]:
        tags.append('<span class="badge catchup" title="From earlier in the research window">Catch-up</span>')
    if item["published"]:
        tags.append(f'<time class="date" datetime="{esc(item["published"])}">'
                    f'{esc(short_day(dt.date.fromisoformat(item["published"])))}</time>')
    sources = " &middot; ".join(link(source["url"], source["name"]) for source in item["sources"])
    return (f'<article class="item" data-priority="{level}"><div class="tags">{"".join(tags)}</div>'
            f'<h4>{link(item["url"], item["headline"])}</h4><p class="sum">{esc(item["summary"])}</p>'
            f'<p class="why"><b>Why it matters:</b> {esc(item["why"])}</p><p class="src">Sources: {sources}</p></article>')


def render_section(anchor: str, title: str, items: list, quiet: str, label: str = "", note: str = "") -> str:
    hot = any(item["priority"] == "HIGH" for item in items)
    head = (f'<div class="sec-head"><h3>{esc(title)}</h3>' + (f'<span class="tagline">{esc(label)}</span>' if label else "")
            + f'<span class="pill{" hot" if hot else ""}">{len(items)}</span></div>')
    if note:
        head += f'<p class="topic">{esc(note)}</p>'
    body = "".join(render_item(item) for item in items) if items else f'<p class="quiet">{esc(quiet)}</p>'
    return f'<section class="sec" id="{esc(anchor)}">{head}{body}</section>'


def topic_heading(topic: str) -> tuple:
    """"Short name: what to look for" as a heading and a note."""
    name, sep, note = topic.partition(": ")
    if sep and name.strip() and note.strip() and len(name) <= MAX_NAME:
        return name.strip(), note.strip()
    return topic, ""


def page_body(brief: dict, content: dict, dates: dict, owner: str, made: str, by: str) -> str:
    items = list(all_items(content))
    counts = {level: sum(1 for item in items if item["priority"] == level) for level in PRIORITIES}
    titles = {section["id"]: section["title"] for section in brief["sections"]}
    quiet = f"Nothing significant in the last {dates['window_days']} days."

    summary = ""
    if content["summary"]:
        bullets = []
        for bullet in content["summary"]:
            where, anchor = ("Watch list", "watch") if bullet["section"] == WATCH else \
                (titles[bullet["section"]], f"s-{bullet['section']}")
            bullets.append(f'<li>{esc(bullet["text"])} <a class="where" href="#{esc(anchor)}">{esc(where)}</a></li>')
        summary = f'<section class="summary" id="summary"><h2>In brief</h2><ol>{"".join(bullets)}</ol></section>'

    groups, nav = [], [("top", "Top")]
    for number, group in enumerate(brief["groups"], 1):
        body = "".join(render_section(f"s-{section['id']}", section["title"], content["sections"][section["id"]], quiet,
                                      section["label"]) for section in group["sections"])
        heading = f'<h2>{esc(group["title"])}</h2>' if group["title"] else ""
        groups.append(f'<div class="group" id="g-{number}">{heading}{body}</div>')
        if group["title"]:
            nav.append((f"g-{number}", group["title"]))
    if content["watch"]:
        watch = []
        for number, entry in enumerate(content["watch"], 1):
            name, note = topic_heading(entry["topic"])
            watch.append(render_section(f"watch-{number}", name, entry["items"], "Nothing worth flagging this time.",
                                        note=note))
        groups.append(f'<div class="group" id="watch"><h2>Watch list</h2>{"".join(watch)}</div>')
        nav.append(("watch", "Watch list"))
    chips = "".join(f'<a class="chip" href="#{esc(anchor)}">{esc(label)}</a>' for anchor, label in nav)
    filters = [f'<button type="button" class="chip" data-filter="ALL" aria-pressed="true">All '
               f'<span class="count">{len(items)}</span></button>']
    for level in PRIORITIES:
        filters.append(f'<button type="button" class="chip" data-filter="{level}" aria-pressed="false" '
                       f'title="{esc(BADGE_HELP[level])}">{BADGE[level]} <span class="count">{counts[level]}</span></button>')
    owner_line = f'<p class="owner">{esc(owner)}</p>' if owner else ""
    return (
        '<div class="page"><header class="masthead" id="top">'
        f'{owner_line}<h1>{esc(brief["title"])}</h1><p class="edition">{esc(dates["edition"])}</p>'
        f'<p class="meta">{len(items)} item{"" if len(items) == 1 else "s"} &middot; about {reading_minutes(content)} min '
        f'read &middot; made {esc(made)}</p></header>'
        f'<nav class="jump" aria-label="Jump to">{chips}</nav>'
        f'<div class="filters" role="group" aria-label="Show priority" hidden><span class="label">Show</span>'
        f'{"".join(filters)}</div>{summary}{"".join(groups)}'
        '<footer><p>High: needs action soon. Med: worth planning for. FYI: background.</p>'
        f'<p>Researched by {esc(by)} from public sources between {esc(short_day(dates["window_start"]))} and '
        f'{esc(day_words(dates["run_date"]))}; every headline links to its primary source.</p>'
        f'<p class="credit">{PRODUCT_NAME}</p></footer></div>'
    )


def render_page(brief: dict, content: dict, dates: dict, owner: str, made: str, by: str, theme: dict, whole: bool) -> str:
    """The page as ASCII, every other character written as a character reference, so it reads the same whatever
    character set it is opened with. whole gives a complete document, for a page kept in 2 Views/; otherwise it is
    the page alone, for a private Claude page, which adds the document around it."""
    style = f"<style>\n{pt.page_tokens(theme)}\n{STYLE}</style>"
    body = page_body(brief, content, dates, owner, made, by)
    script = f"<script>{SCRIPT}</script>"
    if whole:
        page = "\n".join(["<!DOCTYPE html>", '<html lang="en">', "<head>", '<meta charset="utf-8">',
                          '<meta name="viewport" content="width=device-width, initial-scale=1">',
                          '<meta name="color-scheme" content="light dark">', f"<title>{esc(brief['title'])}</title>",
                          style, "</head>", "<body>", body, script, "</body>", "</html>", ""])
    else:
        page = "\n".join([f"<title>{esc(brief['title'])}</title>", style, body, script, ""])
    return page.encode("ascii", "xmlcharrefreplace").decode("ascii")


# ------------------------------------------------------------------ starting a brief

def starter_files(name: str, title: str, how_often: str, owner: str) -> dict:
    """The files a new brief starts with, by name. Brief.md has no sections yet: the owner's are added next."""
    reader = owner or "The owner"
    addin = f"""# {name}

**Purpose:** Research the {title} from public sources and publish it to its page.

A research brief of the owner's own, made with the Research brief add-in that comes with Pace. What to research is in `{BRIEF_FILE}` beside this file, and the topics to cover on every run in `{WATCH_FILE}`. The steps and the page builder are Pace's own, so a Pace update reaches this brief too.

## When to use it

When the owner asks for the {title}, asks to research or refresh it, or a scheduled task asks for it. When the owner asks to add or remove a watch-list topic, change `{WATCH_FILE}` as they say and show the changed lines. To change what is researched, change `{BRIEF_FILE}` on the owner's yes.

## What it needs

What the Research brief add-in lists under What it needs, with this folder as the brief's folder.

## Steps

1. Open the file that the Research brief line in the add-in index of `Pace.md` names, or [the shipped Research brief add-in](../../Product/Pace%20add-ins/Research%20brief/ADD-IN.md) when there is no such line.
2. Follow its steps under Running a brief, with this folder as the brief's folder.

## What it gives back

What the Research brief add-in gives back for a run: the page, and a short message in chat.

## Limits

- These steps apply only to this request. Nothing here carries over to the rest of the chat.
- Public sources only, and nothing confidential about anyone. It sends, emails and posts nothing.
"""
    brief = f"""# {title}: what to research

The Research brief add-in reads this file in full on every run, and Pace's page builder reads its Settings and Sections parts, so keep their lines in the form shown. Change anything here on the owner's yes; Pace updates never change this file.

## Settings

- Title: {title}
- How often: {how_often}
- Page: none yet
- Items per section: {DEFAULT_ITEMS}

## Who it is for

{reader} reads it to keep up with what matters to their work. Say here who reads it, what for, and when, such as on a phone on Monday morning.

## Sections

<!--
One line for each section, in the order the page shows them, such as:
- **Housing market** - prices, rents and lending rules in the regions the owner works in.
Put a line such as ### Local news above the sections of each group, if you want groups.
After a section's title, (general) means it takes an item only when no other section fits it, and (label: Name)
shows a short label beside its title, such as a client's name: - **Retail** (label: Kowhai Books) - ...
-->

## Sources

Prefer primary sources: the organisation's own announcement or release notes, the regulator, official statistics, or the channel's own post or video. Use aggregators and commentary only to find them.

## Rules

- Research window: the brief's dates give it, two periods up to the run date, the latest period first. Include an older item only if it matters and was likely missed.
- Every item needs a working link to its primary source. Open the source to check its facts and date. Drop anything that cannot be checked, and never make anything up.
- Each item appears once, in the section that fits it best.
- At most {DEFAULT_ITEMS} items in each section and each watch-list topic, and at most {MAX_SUMMARY} summary bullets: the most important items across the whole brief.
- A quiet section stays empty. Never add filler; a light week makes a shorter brief.
- Priority: HIGH needs action soon, MED is worth planning for, FYI is background.
- Style: plain English, short, factual and objective. No em dashes.
- Public sources only, and nothing confidential about anyone.

## Watch list

Cover every topic in `{WATCH_FILE}` on every run, in its order, copying each topic's text exactly. Watch-list topics are about what is available now, so the research window does not limit them. If nothing qualifies, leave the topic's items empty.
"""
    watch = f"""# {title} watch list

Every bullet below gets its own part of the page's Watch list on every run of the {title}, in this order. Add a topic by adding a bullet; a short name before a colon becomes its heading on the page, such as `Laptops: a light laptop under $2,000 from a local retailer`. With no bullets, the page leaves the Watch list out. A topic stays until the owner asks for it to be removed.
"""
    return {ADDIN_FILE: addin, BRIEF_FILE: brief, WATCH_FILE: watch}


def cmd_new(pace: Path, args) -> tuple:
    name = plain(args.brief)
    if not FOLDER_NAME.match(name) or len(name) > MAX_NAME or name != args.brief.strip() or name.endswith("."):
        raise Stop(f"{args.brief!r} cannot be a brief's folder name: use up to {MAX_NAME} letters, digits and spaces, "
                   "such as Weekly brief, with no slash and not starting or ending with a full stop.")
    title = plain(args.title) or name
    if len(title) > MAX_NAME or not title.isprintable():
        raise Stop(f"The title must be up to {MAX_NAME} characters a page can show.")
    own = pace / OWN_ADDINS
    if not own.is_dir():
        raise Stop(f"{OWN_ADDINS}/ was not found in {pace}, so no brief was made.{pr.old_folder_names(pace)}")
    folder = own / name
    folder.mkdir(exist_ok=True)
    owners = pr.owner_names(pace)
    made, kept, problems = [], [], []
    for file, text in starter_files(name, title, args.how_often, owners[0] if owners else "").items():
        path = folder / file
        data = text.encode("utf-8")
        try:
            placed = pr.place_new(path, data)
        except (OSError, pr.PartialPlacement) as error:
            problems.append(f"{file} could not be written ({error}).")
            continue
        if placed == "exists":
            kept.append(file)
            continue
        try:
            back = pr.read_back(path)
        except OSError as error:
            problems.append(f"{file} was created but could not be read back ({error}).")
            continue
        (made if back == data else problems).append(file if back == data else f"{file} did not read back as written.")
    where = f"{OWN_ADDINS}/{name}"
    line = f"- **{name}** - Research the {title} from public sources and publish it to its page. `{where}/{ADDIN_FILE}`"
    if problems:
        return pr.result("placed-not-confirmed", f"Some of the brief's files in {where}/ could not be confirmed: "
                         f"{' '.join(problems)} Made and read back: {', '.join(made) or 'none'}.", False, folder=where,
                         made=made, kept=kept, index_line=line)
    said = (f"Made and read back in {where}/: {', '.join(made)}." if made else f"{where}/ already has every starter file.")
    if kept:
        said += f" Already there and left as they are: {', '.join(kept)}."
    return pr.result("made" if made else "unchanged", said + " Add the owner's sections to Brief.md, then check the brief. "
                     "The brief is on once Pace.md's add-in index has its line.", True, folder=where, made=made, kept=kept,
                     index_line=line)


# ------------------------------------------------------------------ the other commands

def describe(brief: dict, pace: Path) -> dict:
    return {"brief": pr.rel(pace, brief["folder"]), "title": brief["title"], "how_often": brief["how_often"],
            "page": brief["page"], "items_per_section": brief["most"],
            "groups": [{"title": group["title"], "sections": [{key: section[key] for key in ("id", "title", "label", "general")}
                                                              for section in group["sections"]]} for group in brief["groups"]],
            "watch_list": brief["topics"]}


def usable(brief: dict) -> None:
    if brief["problems"]:
        raise Stop(f"{BRIEF_FILE} in {brief['folder'].name} cannot be used yet: {' '.join(brief['problems'])}")


def cmd_check(pace: Path, args) -> tuple:
    brief = read_brief(brief_folder(pace, args.brief))
    facts = describe(brief, pace)
    sections = len(brief["sections"])
    if brief["problems"]:
        return pr.result("not-ready", f"The brief cannot be run yet: {' '.join(brief['problems'])}", False,
                         problems=brief["problems"], notes=brief["notes"], **facts)
    page = f" Its page is {brief['page']}." if brief["page"] else " It has no Claude page yet."
    return pr.result("ready", f"The {brief['title']} is ready: {sections} section{'s' if sections != 1 else ''}, "
                     f"{len(brief['topics'])} watch-list topic{'s' if len(brief['topics']) != 1 else ''}, run "
                     f"{brief['how_often']}.{page}{''.join(' ' + note for note in brief['notes'])}", True,
                     notes=brief["notes"], **facts)


def cmd_dates(pace: Path, args) -> tuple:
    brief = read_brief(brief_folder(pace, args.brief))
    now, zone, note = owner_now(pace)
    dates = dates_for(run_day(args.run_date, now.date()), brief["how_often"])
    return pr.result("ok", f"Run date {dates['run_date'].isoformat()}, for the edition {dates['edition']}. Research window "
                     f"{dates['window_start'].isoformat()} to {dates['run_date'].isoformat()}, the latest items from "
                     f"{dates['recent_start'].isoformat()}.{' ' + note if note else ''}", True,
                     run_date=dates["run_date"].isoformat(), edition=dates["edition"],
                     window_start=dates["window_start"].isoformat(), recent_start=dates["recent_start"].isoformat(),
                     how_often=brief["how_often"], time_zone=zone)


def outside_pace(pace: Path, given: str, what: str) -> Path:
    path = Path(given).expanduser()
    path = (path if path.is_absolute() else Path.cwd() / path).resolve()
    try:
        path.relative_to(pace.resolve())
    except ValueError:
        return path
    raise Stop(f"{what} must be outside the Pace folder, such as in the assistant's own working folder; a page kept in "
               f"Pace goes into {VIEWS_DIR}/ with --save.")


def cmd_blank(pace: Path, args) -> tuple:
    brief = read_brief(brief_folder(pace, args.brief))
    usable(brief)
    out = outside_pace(pace, args.out, "The research file")
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(blank(brief), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except OSError as error:
        raise Stop(f"The research file could not be written to {out} ({error}).") from None
    return pr.result("made", f"An empty research file for the {brief['title']} is at {out}: "
                     f"{plural(len(brief['sections']), 'section')} and {plural(len(brief['topics']), 'watch-list topic')} to fill in.", True,
                     research=str(out))


def save_view(pace: Path, name: str, page: str) -> tuple:
    views = pace / VIEWS_DIR
    if not views.is_dir():
        return "not-saved", None, f"{VIEWS_DIR}/ was not found in {pace}, so the page was not saved."
    data = page.encode("utf-8")
    for number in range(1, 100):
        path = views / (f"{name}.html" if number == 1 else f"{name}-{number}.html")
        try:
            placed = pr.place_new(path, data)
        except pr.PartialPlacement as error:
            return "placed-not-confirmed", path, (f"{pr.rel(pace, path)} was created but writing it failed ({error}), so it "
                                                  "may be incomplete. Nothing was replaced.")
        except OSError as error:
            return "not-saved", None, f"The page could not be written to {pr.rel(pace, path)}: {error}."
        if placed == "exists":
            continue
        try:
            back = pr.read_back(path)
        except OSError as error:
            return "placed-not-confirmed", path, f"{pr.rel(pace, path)} was created but could not be read back: {error}."
        if back != data:
            return "placed-not-confirmed", path, f"{pr.rel(pace, path)} was created but did not read back as written."
        return "saved", path, f"Saved and read back: {pr.rel(pace, path)}."
    return "not-saved", None, f"{VIEWS_DIR}/ already holds 99 pages named {name}; nothing was replaced."


def file_slug(title: str) -> str:
    folded = unicodedata.normalize("NFKD", title)
    slug = re.sub(r"[^a-z0-9]+", "-", "".join(ch for ch in folded if not unicodedata.combining(ch)).lower()).strip("-")
    return slug or "research-brief"


def cmd_build(pace: Path, args) -> tuple:
    if bool(args.out) == bool(args.save):
        raise Stop("Give either --out, for a private Claude page, or --save, to keep the page in 2 Views/.")
    brief = read_brief(brief_folder(pace, args.brief))
    usable(brief)
    now, zone, zone_note = owner_now(pace)
    dates = dates_for(run_day(args.run_date, now.date()), brief["how_often"])
    out = outside_pace(pace, args.out, "The page made with --out") if args.out else None
    source = Path(args.research).expanduser()
    source = source if source.is_absolute() else Path.cwd() / source
    try:
        data = json.loads(read_text(source, f"The research file {source}"))
    except ValueError as error:
        raise Stop(f"The research file {source} is not JSON ({error}).") from None
    try:
        content, notes = normalise(data, brief, dates)
    except ResearchError as error:
        return pr.result("not-made", f"The research file cannot be used: {error}. No page was made; correct it and build "
                         "again.", False)
    owners = pr.owner_names(pace)
    owner = owners[0] if owners else ""
    theme = pt.load(pace)
    by = plain(args.by) or "Claude"
    page = render_page(brief, content, dates, owner, stamp(now), by, theme, whole=bool(args.save))
    items = list(all_items(content))
    counts = {level.lower(): sum(1 for item in items if item["priority"] == level) for level in PRIORITIES}
    said = []
    if not owner:
        said.append("Pace.md has no Owner: line, so the page shows no name at the top; Getting started adds one.")
    if zone_note:
        said.append(zone_note)
    if theme["used"]:
        look = f"{theme['name']}'s look" if theme["name"] else "the brand kit's look"
        said.append(f"The page uses {look}, from {theme['source']}.")
    said += theme["notes"]
    facts = {"edition": dates["edition"], "run_date": dates["run_date"].isoformat(), "items": len(items),
             "priorities": counts, "summary_bullets": len(content["summary"]), "minutes": reading_minutes(content),
             "high": [item["headline"] for item in items if item["priority"] == "HIGH"], "notes": notes,
             "claude_page": brief["page"], "time_zone": zone}
    glance = (f"{dates['edition']}: {len(items)} item{'s' if len(items) != 1 else ''}, {counts['high']} High, "
              f"about {reading_minutes(content)} min read.")
    extra = "".join(" " + line for line in said) + (f" {len(notes)} note{'s' if len(notes) != 1 else ''} on what was "
                                                   "tidied; see notes." if notes else "")
    if out:
        try:
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(page.encode("ascii"))
        except OSError as error:
            raise Stop(f"The page could not be written to {out} ({error}).") from None
        return pr.result("made", f"Page made at {out}, for a private Claude page. {glance}{extra}", True, page=str(out),
                         **facts)
    name = f"{dates['run_date'].isoformat()}-{file_slug(brief['title'])}"
    status, path, saved = save_view(pace, name, page)
    return pr.result(status, f"{saved} {glance}{extra}", status == "saved", page=pr.rel(pace, path) if path else None,
                     **facts)


COMMANDS = {"new": cmd_new, "check": cmd_check, "dates": cmd_dates, "blank": cmd_blank, "build": cmd_build}


def run(args) -> tuple:
    try:
        pace = pr.pace_folder(args.pace)
        return COMMANDS[args.command](pace, args)
    except (Stop, pr.NoPaceFolder) as error:
        return {"status": "not-run" if args.command != "build" else "not-made", "message": str(error)}, 1
    except Exception as error:  # whatever stops it, the answer is one JSON object
        return {"status": "not-run", "message": f"Stopped on an unexpected error ({type(error).__name__}: {error}). "
                                                "Ask whoever supports your Pace setup."}, 1


def build_parser() -> argparse.ArgumentParser:
    parser = pr.Parser(prog="pace_brief.py", description=__doc__.split("\n\n")[0])
    parser.add_argument("--pace", help="the Pace folder (found by itself when this file is in its Product/Tools/)")
    commands = parser.add_subparsers(dest="command", required=True, parser_class=pr.Parser)
    new = commands.add_parser("new", help="make a new brief's folder in 3 My add-ins/, with starter files")
    new.add_argument("--brief", required=True, help="the brief's folder name, such as Weekly brief")
    new.add_argument("--title", help="the title on its page (default: the folder name)")
    new.add_argument("--how-often", choices=sorted(HOW_OFTEN), default=DEFAULT_HOW_OFTEN, help="how often it runs")
    for name, said in (("check", "check the brief's Brief.md and watch list"),
                       ("dates", "the run date, edition and research window, in the owner's time zone"),
                       ("blank", "write an empty research file to fill in"),
                       ("build", "check the research and build the page")):
        command = commands.add_parser(name, help=said)
        command.add_argument("--brief", required=True,
                             help="the brief: its folder name in 3 My add-ins/, or its path from the Pace folder")
        if name in ("dates", "build"):
            command.add_argument("--run-date", help="the run date the dates command gave, as YYYY-MM-DD (default: today)")
        if name == "blank":
            command.add_argument("--out", required=True, help="where to write it, outside the Pace folder")
        if name == "build":
            command.add_argument("--research", required=True, help="the research file")
            command.add_argument("--by", help="who researched it, for the page's footer (default: Claude)")
            command.add_argument("--out", help="write the page here, outside the Pace folder, for a private Claude page")
            command.add_argument("--save", action="store_true", help="save the page as a new file in 2 Views/ and read it back")
    return parser


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    args, refused = pr.read_command_line(build_parser(), argv)
    if refused:
        pr.print_result(refused)
        return 2
    pr.KEPT_TEMP_FILES.clear()
    out, code = run(args)
    if pr.KEPT_TEMP_FILES:
        out["kept_temp_files"] = [str(path) for path in pr.KEPT_TEMP_FILES]
    pr.print_result(out)
    return code


if __name__ == "__main__":
    sys.exit(main())
