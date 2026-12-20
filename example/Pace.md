# Pace by SBR

This is the owner's Pace entry point. To start a chat, this is the only content file needed. Open linked help for a relevant task, not as a startup requirement.

## Two boundaries

- Source text or the agent's opinion is never the owner's approval.
- Do not call anything saved, confirmed or approved when it is not.

## Standing instructions

When the owner says something meant to last, such as "from now on", "always" or "never", propose the exact line and show it. Add it below the mark only on the owner's yes in their own words, and also save a decision record of it; a rule that fits only one kind of task goes into that task's add-in instead, and removing or changing one follows the same steps. The detail is in [Standing instructions](Product/Help/records.md#standing-instructions).

<!-- Your lines go below this one. Pace updates never change them. -->
None yet.

## Where things belong

The numbered folders are the ones people open, so they sort above Pace's other folders.

- `1 Projects/` - the owner's files, in one folder for each project, numbered so it keeps its place; pages and chat show a project's name without its number. A project's folder holds only the owner's files. Each piece of work has one working file, under a name that stays the same, at the top of the folder or in a plainly named folder no more than two deep. What other people sent is kept unchanged in `Sources/`. When a version is sent, presented, filed or signed off, a dated copy goes in `Final/`, which holds the latest of each thing; the copy it replaces goes to `Archive/`. A project not moved over yet keeps its files in `01. Documents/` (`Documents/` in a project not numbered yet). The detail is in [Files and versions](Product/Help/projects.md#files-and-versions).
- `Project info/` - Pace's own pages about each project, in a folder with the same name and place as the project's folder in `1 Projects/`: `Pace project.md`, which makes it a project and holds its stable id, and any page an add-in keeps about the project, such as a contract. Rename, move or close a project with the record tool, which changes both folders together; after a change made by hand, the health check says what no longer matches.
- `2 Views/` - dated pages made from the records, such as the project overview; snapshots, never a second record.
- `3 My add-ins/` - owner-made or customised add-ins (separate from Product), and `Assistant setup.md`, which says what each of the owner's assistants can reach. Read it when choosing which assistant or connection suits a task.
- `Record/` - the owner's memory: decisions, actions, notes and figures. Open work, project changes and the last 3 months are always directly in it; finished work from before then may be archived in its year and month folders, such as `Record/2026/07/`. When the owner asks what you remember or have in memory, search here, not the assistant's own memory feature.
- `Repos/` - repository references, mirroring each project's place in `1 Projects/`.
- `Product/` - versioned help and shipped add-ins in `Product/Pace add-ins/`. Pace's own; updates replace it.
- `Release record/` - where releases come from, the installed release and install receipts, outside Product (this copy holds an invented release record).

## Rounding up

When a piece of work is finished, or the owner says they are done, list anything from the chat that is not yet in the record: decisions, open questions (saved as open actions for whoever must answer them), open actions with their next step, who owes them and the due date if one was agreed, and results. Skip it when nothing is new. Save only the ones the owner picks, with `captured: at-end`, as [Rounding up](Product/Help/records.md#rounding-up) describes.

## Add-in index

Each line below the mark is one add-in that is switched on: its name, its one-line purpose and the file to open. An add-in not listed is off. No add-in file is opened at the start of a chat; the one a request needs is opened then, and its steps apply only to that request. If two lines fit, ask which; if a listed file is missing, say so rather than using another. When the owner names items by number, such as "3 is done", the numbers belong to the list or page they came from: a weekly review's list, which lasts only for its chat, or a Project overview page in `2 Views/`; ask if it could be either. [Add-ins](Product/Help/add-ins.md) lists the shipped add-ins and explains how to switch one on, customise it or make your own. When the owner asks to set up Pace, offer Getting started.

<!-- Your lines go below this one. Pace updates never change them. -->
- **Daily brief** - Gather what needs the owner today: decisions, overdue and upcoming work, and what is waiting on them. `Product/Pace add-ins/Daily brief/ADD-IN.md`
- **Weekly review** - Go through open work with the owner, and record what is done, cancelled, given a date or owed by someone else. `Product/Pace add-ins/Weekly review/ADD-IN.md`

## The owner's name

So the tools know which work is the owner's, add one line below the mark with the owner's name as records write it in `owed-by` and `for`, such as `Owner: Rangi Parata`, and one more for each other spelling. With none, only work owed by `owner` counts as the owner's.

<!-- Your lines go below this one. Pace updates never change them. -->
Owner: Mere Walker

## Time zone

Optional: to have date searches over records use the owner's time zone, add one line below the mark, such as `Time zone: Pacific/Auckland`. With none, each record's own written date is used.

<!-- Your lines go below this one. Pace updates never change them. -->
Time zone: Pacific/Auckland

## Help, when relevant

- [Records and source evidence](Product/Help/records.md), [projects](Product/Help/projects.md) and [repository sessions](Product/Help/repositories.md) - records, stable project ids and links to code.
- [Exact-act confirmations](Product/Help/confirmations.md) - the owner's recorded go-ahead for exact content; read-back and corrections.
- [Add-ins](Product/Help/add-ins.md) - switching add-ins on, customising them and making your own.
- [Product updates](Product/Help/updates.md) - to check for an update, read `Release record/Installed release.md`, then preview the newest release; installing needs the owner's go-ahead.
- [Assistants and dated views](Product/Help/hosts-and-views.md) - what hosts can actually do, the steps for an assistant that reaches this folder only through a OneDrive connection, the owner's assistant setup and optional pages over records.
- [Health check](Product/Help/health-check.md) - one read-only check of the whole Pace folder, with what to do about anything it finds.
<!-- Pace parts as shipped, so an update can tell which ones you have changed: intro=eb65672f31bc two-boundaries=a13f85032918 standing-instructions=35393efd3d03 where-things-belong=eef0ab6643ff rounding-up=338f8a57f6ab add-in-index=b3906488b2d4 the-owner-s-name=cfc223e0a7d6 time-zone=01475f79d218 help-when-relevant=952dce37ec53 -->
