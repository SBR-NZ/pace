# Health check

The health check looks over the whole Pace folder at once and says what, if anything, needs doing. It only reads: it writes, moves and deletes nothing, so it is safe to run at any time, for example when something seems wrong, after an update, or before Pace is set up for someone else.

## Running it

An assistant that can run Python 3.9 or later runs it from the Pace folder:

```text
python3 Product/Tools/pace_check.py
python3 Product/Tools/pace_check.py --latest
```

The second also asks the release repository named in `Release record/Installed release.md`, with git, which release is newest. Nothing is fetched or installed; installing still needs the owner's go-ahead, as [Product updates](updates.md) describes.

It prints one JSON object. `status` is `healthy` when nothing needs doing, `attention` when something should be fixed soon and `problems` when something needs fixing; `message` says it in plain words. `findings` lists each thing found, problems first, each with its level, what was found and what to do (`fix`). `checked` says what was looked at. It checks this computer's copy only, not whether OneDrive or another cloud copy has every file. The exit code is 0 only when the status is `healthy`.

## What it checks

- **This computer:** that its Python is 3.9 or later and can read time zones, as Windows' Python can only once its `tzdata` package is installed, and whether git runs, which checking for and installing updates needs: on a Mac, git is only a stand-in until Apple's Command Line Tools are installed.
- **Folders:** `Record/`, `1 Projects/`, `Product/` and `Release record/` are there, and no folder still has its name from before release 3.11.0.
- **Pace.md:** that it can be read and records Pace's parts as shipped, which parts the owner has changed, the `Owner:` and `Time zone:` lines (on Windows, Python reads a time zone only once its `tzdata` package is installed), that every add-in index line opens a file that is there, and any line naming a folder by its old name.
- **Add-ins:** that every link inside a switched-on add-in to a file in the Pace folder leads to one that is there, as one can stop doing once a folder is renamed or numbered, and whether a brand kit's look can be used for the pages Pace makes, in full or in part, as [Add-ins](add-ins.md) describes under Brand kits.
- **Records:** every file in `Record/` is opened. It names second copies, files that are not records, records that do not follow [the record format](record-format.md), corrections of records that are missing, corrections that loop, items recorded two ways, targets that are not real dates, and project ids that no project has. A save's leftover temporary file is named as harmless when it reads the same as its record. From 4,000 items it notes how close `Record/`, or one of its month folders, is to 5,000, past which OneDrive's web pages show a folder slowly or with errors. When finished work could be archived it says so, as a warning once `Record/` itself is past 5,000. Otherwise it is only a note: syncing and Pace's tools work the same at any size.
- **Projects and repository references:** a `Pace project.md` that cannot be read, two folders with one id, two projects with one parent and one name (and which to rename), projects in the wrong parent, a project whose folder in `1 Projects/` was not found, or was found by its number or name under another name than its folder in `Project info/`, a page or folder in `Project info/` that is not in any project's folder there, a folder that is one project's and holds another's `Pace project.md`, folders in `1 Projects/` that are not projects yet, a project with two Documents folders, folders the folders tool would number that are not numbered yet and any it cannot number until the owner sorts them out, and references in `Repos/` whose project id no project has or that are not in their project's place.
- **Project folders:** projects that still keep their files in Documents and their `Pace project.md` in their own folder, as before release 3.22.0, with how to move them over; copies in a project's `Final/` that a later version of the same thing replaced; how many files in `1 Projects/` have a full address longer than Excel's 218 characters and how many reach the 260 at which other Office and Windows tools stop, counting the Pace folder's own place as at least 60 characters, with the longest named; and files more than two folders below their project's folder, leaving out its `Final/`, `Sources/` and archive. These are notes: nothing needs doing at once.
- **The release and Product:** that the release note can be read, whether an update was left part-way, and whether files inside `Product/` differ from the installed release, which the next update would replace.
- **The owner's assistant setup:** whether `3 My add-ins/Assistant setup.md` is there, and whether it was checked in the last 90 days.
- **Archiving:** once `Record/` itself holds 2,000 records and at least 500 could be archived, a note suggests it. Every record an archive lists is checked against the record of that archive: in its month folder and, by the folder's digest, unchanged, or still directly in `Record/` when the archive stopped before moving it. A record in a month folder that no archive lists, a record moved out of its month folder by hand, a record whose request id's time is not a real date and time, and a folder inside `Record/` that archiving did not make, are named.
- **A new folder:** one whose `Record/` and `1 Projects/` are both empty is pointed to the Getting started add-in. A folder that could not be read in full is never called new.

## Acting on what it finds

Show the owner the findings, problems first, with what to do about each. Fix nothing on the check's say-so alone: renaming or moving a folder, changing `Pace.md`, settling an item recorded two ways or deleting a leftover file each needs the owner's yes, and a saved record is never edited, only corrected, as [Records and source evidence](records.md) describes. A note needs no action unless the owner wants it.

An assistant that cannot run Python can make the same checks by hand from this page, one at a time, and says which it could not make.
