# Research briefs

A research brief is a regular round-up of news on what the owner chooses, researched by their assistant from public sources and kept on its own page. The Research brief add-in sets one up with the owner and runs it. Each brief is an add-in of the owner's own, in a folder in `3 My add-ins/`, so what it researches is theirs to change and a Pace update never changes it. Its steps and its page builder stay in Product, so a Pace update reaches every brief.

## A brief's folder

```text
3 My add-ins/
  Weekly brief/
    ADD-IN.md        <- its index line opens this; it runs the Research brief add-in's steps on this folder
    Brief.md         <- what to research: settings, who it is for, sections, sources and rules
    Watch list.md    <- topics covered on every run, one bullet each
```

The brief tool's `new` command makes these three files, and never replaces one that is there. The owner can have more than one brief, each in its own folder with its own index line.

## Brief.md

The assistant reads `Brief.md` in full on every run, so anything written there guides the research: who reads the brief and what for, which sources to prefer, and any rules of the owner's, such as how to treat deals on a watch-list topic. The brief tool also reads two of its parts, so keep their lines in the form shown.

**Settings**, one line each:

```text
## Settings

- Title: Weekly brief
- How often: weekly
- Page: none yet
- Items per section: 3
```

- **Title** is shown at the top of the page and on its tab. Without one, the folder's name is used.
- **How often** is `daily`, `weekly`, `fortnightly` or `monthly`; weekly when left out.
- **Page** is the link of the brief's private Claude page, written in once the first run makes it, or `none yet`.
- **Items per section** is the most items each section and each watch-list topic shows, from 1 to 10; 3 when left out.

**Sections**, one line each, in the order the page shows them, with a `###` heading above each group if the brief has groups:

```text
## Sections

### Industry
- **Rules and standards** - changes from regulators and standards bodies that affect the owner's work.
- **Market news** (general) - prices, demand and notable moves by competitors.

### Clients
- **Retail** (label: Kowhai Books) - sector news for a retail client, from public sources only.
```

Each line is the section's title in bold, then ` - ` and what to look for. In brackets after the title:

- `general` marks a section that takes an item only when no other section fits it: when the same link is in a general section and another, it stays in the other.
- `label: <name>` shows a short label beside the section's title, such as the client a section is for. The page shows it as written, so use only names the owner is happy to see there.

Each section's id, used in the research file, is its title in lower case with hyphens, such as `rules-and-standards`; the brief tool's `check` lists them. Two sections cannot share a title. Lines in a code block or a `<!-- -->` comment are not read as settings or sections, so examples can go there.

**Watch list.md** holds the watch-list topics, one bullet each, in the order the page shows them. A short name before a colon becomes the topic's heading on the page, such as `- Laptops: a light laptop under $2,000 from a local retailer`. With no bullets, the page leaves the Watch list out.

## Dates

Each run has a run date, in the owner's time zone from the `Time zone:` line in `Pace.md`, and is for one edition:

| How often | Edition | Research window |
| --- | --- | --- |
| daily | the run date, such as Monday 30 November 2026 | the last 2 days |
| weekly | Week of the Monday nearest the run date | the last 14 days |
| fortnightly | Fortnight of the Monday nearest the run date | the last 28 days |
| monthly | the month nearest the run date, such as December 2026 | the last 62 days |

The window covers two periods up to the run date, so nothing slips between runs. The research favours the latest period, and an item from the earlier one is marked catch-up on the page. Watch-list topics are about what is available now, so the window does not limit them.

## The research file

The research goes into one JSON file in the assistant's own working folder, never in the Pace folder. The brief tool's `blank` command writes it empty, with every section and watch-list topic in place:

```json
{
  "summary": [
    {"text": "One bullet per top item, most important first.", "section": "rules-and-standards", "url": "the item's url, exactly"}
  ],
  "sections": {
    "rules-and-standards": [],
    "market-news": [],
    "retail": []
  },
  "watch": [
    {"topic": "Laptops: a light laptop under $2,000 from a local retailer", "items": []}
  ]
}
```

Each item in a list:

```json
{
  "priority": "HIGH",
  "catchup": false,
  "headline": "What happened, in one line",
  "url": "https://the-primary-source",
  "published": "2026-11-27",
  "summary": "One or two factual sentences.",
  "why": "One or two sentences on why it matters to the reader.",
  "sources": [{"name": "The source's name", "url": "https://the-primary-source"}]
}
```

- `priority` is `HIGH` (needs action soon), `MED` (worth planning for) or `FYI` (background).
- `published` is the source's date, or `""` when it has none.
- `sources` holds 1 to 3 links, the primary source first.
- Each summary bullet points at one item: `section` is the id of the section the item is in, or `watch` for a watch-list topic, and `url` is the item's `url`. At most 5 bullets.

When it builds the page, the brief tool stops on anything it cannot use, such as a section the brief does not have or a watch-list topic missing, and says what to correct. What it can safely put right, it does, and lists it as a note: an item dated outside the research window is dropped, catch-up is set from the date, a link given twice is kept once, in the section that fits it best, a section's items beyond its most are left out, a summary bullet that points at no item is dropped, a High watch-list item always gets a bullet, and an em dash becomes a hyphen.

## The brief tool

`Product/Tools/pace_brief.py` makes a brief's folder, checks it, gives a run's dates and builds the page, with Python 3.9 or later and nothing else, except on Windows Python's `tzdata` package to read the owner's time zone. Run it from the Pace folder. `--brief` takes the brief's folder name in `3 My add-ins/`, or its path from the Pace folder. Give the research file and the page made for a Claude page as full paths in the assistant's own working folder; the tool never writes either inside the Pace folder.

```text
python3 Product/Tools/pace_brief.py new --brief "Weekly brief" --how-often weekly
python3 Product/Tools/pace_brief.py check --brief "Weekly brief"
python3 Product/Tools/pace_brief.py dates --brief "Weekly brief"
python3 Product/Tools/pace_brief.py blank --brief "Weekly brief" --out <working folder>/brief.json
python3 Product/Tools/pace_brief.py build --brief "Weekly brief" --research <working folder>/brief.json --run-date 2026-11-30 --by Claude --out <working folder>/brief.html
python3 Product/Tools/pace_brief.py build --brief "Weekly brief" --research <working folder>/brief.json --run-date 2026-11-30 --by Claude --save
```

- `new` makes the brief's folder in `3 My add-ins/` with its starter files, and `--title` gives it a title other than its folder's name. It makes only the files that are missing, reads each back, and gives the brief's line for the add-in index in `Pace.md`, which is added only on the owner's yes. `Brief.md` starts with no sections; the brief is ready once they are added.
- `check` reads `Brief.md` and `Watch list.md` and says `ready`, with the settings, sections and topics it read, or `not-ready`, with what to correct.
- `dates` gives the run date, the edition and the research window. Give the same run date to `build`.
- `blank` writes an empty research file.
- `build` checks the research and builds the page. With `--out` it writes the page for a private Claude page to that file. With `--save` it saves the page as a new file in `2 Views/`, such as `2 Views/2026-11-30-weekly-brief.html`, never replacing a file, and reads it back.

Each command prints one JSON object. `status` says what happened: `ready` or `not-ready` for `check`; `made`, `saved`, `placed-not-confirmed` (created but not read back as written), `not-saved` or `not-made` for the others; and `message` says it in plain words. `build` also gives the edition, the number of items in each priority, the High headlines and any notes.

## The page

The page is one self-contained file in Pace's shared theme: SBR's look, or the owner's own colours and font when a brand kit is switched on, as [Add-ins](add-ins.md) describes under Brand kits. The owner's name, from the first `Owner:` line in `Pace.md`, is at the top, then the brief's title, its edition and how long it takes to read. A bar jumps to each group, buttons show one priority at a time, and an In brief list leads to the items that matter most. Each item shows its priority, date, headline linked to its primary source, a short summary, why it matters and its sources. The foot explains the priorities and carries a small Pace by SBR credit.

It needs nothing from the internet: no font, image or script is fetched, and its only links are to its sources and to places on the same page. It reads the same on a phone, in light or dark, and printed. A page for a private Claude page is the page alone, since Claude adds the rest of the document around it; one saved in `2 Views/` is a whole document that any browser opens. Either way, it is a dated snapshot, never a record and never edited by hand; the next run makes a new one.

## A scheduled run

A brief does not run on a timer by itself. Where the host can set up a scheduled task that can open the Pace folder, such as a scheduled task in the Claude app, the Research brief add-in offers one, set up only on the owner's yes. Its instruction names only the Pace folder and the brief, such as "Open Pace.md in my Pace folder and run the Weekly brief." The owner then switches off the task's connectors in the Claude app, such as email and calendar: a run needs only web search and the Pace folder, and nothing read on the web should reach anything else. A scheduled run never waits for an answer; it stops at the step that needs one and says why.

## Taking over a brief you already have

A brief made before this add-in, such as one with its own steps and page builder in `3 My add-ins/`, can move onto it and keep its sections and its page. On the owner's yes, the Research brief add-in moves the files the new form replaces into a `Before Research brief` folder inside the brief's folder, deleting nothing; writes its `Brief.md` from the old rules, with every section in the same order, its groups and labels, and its page's link in Settings; keeps its `Watch list.md`; and has the brief tool add the new `ADD-IN.md`. The brief's folder and index line stay where they are, so a scheduled task that names it keeps working, and its next run publishes to the same page.
