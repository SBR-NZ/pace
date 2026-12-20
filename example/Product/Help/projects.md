# Projects and repository references

Projects keep the owner's work in order. A project can sit inside a **parent project**, usually a client, or stand on its own, and a project can have projects of its own. Each has a **stable id** that records use to say which project they belong to.

## How projects are laid out

From release 3.22.0, each project has two folders with the same name and number in the same place: one in `1 Projects/` for the owner's files, and one in `Project info/` for Pace's own pages about it.

```text
1 Projects/                       <- the owner's files, and nothing else
  01. Kowhai Books/               <- a client
    Budget notes.docx             <- a working file
    Meetings/
    Sources/                      <- what other people sent, unchanged
    Final/                        <- what went out, the latest of each thing
    Archive/                      <- what it replaced; closed projects
    02. Budget 2027/              <- a project inside it
      Budget 2027.xlsx
      Final/
        2026-12-04 Budget 2027 v3.xlsx
      Archive/
        2026-11-20 Budget 2027 v2.xlsx
  02. Garden plans/               <- a project on its own
    Planting plan.docx
Project info/                     <- Pace's: one folder for each project, same name, same place
  01. Kowhai Books/
    Pace project.md               <- makes it a project and holds its id, kowhai-books
    Vision.md
    02. Budget 2027/
      Pace project.md             <- id kowhai-budget
      Contracts/
        Board pack contract.md
  02. Garden plans/
    Pace project.md               <- id garden-plans
```

- A project's own projects are numbered folders inside its folder, with their pages in the matching place in `Project info/`, as many levels down as the work needs. Two or three levels are usually enough, such as a client, a piece of work for it and one part of that, because every level makes the path of each file kept below it longer: see Long paths below. An area becomes a project only when it has work of its own to record, never to get more folders.
- A project on its own needs no client.
- `Final/`, `Archive/` and `Sources/` are made when first needed, so a new project's folder starts empty. Any folder named `Archive`, numbered or not, such as a client's `99. Archive/`, is that folder's archive, and each folder has one at most.
- `Project info/` is the owner's, not Product's: updates never change it. It holds only Pace's pages: `Pace project.md`, and any page an add-in keeps about the project, such as `Vision.md` or a contract in `Contracts/`. When a version of such a page goes to someone, its dated copy goes in the project's `Final/`, like anything else that goes out.
- The folder's name after its number is the project's name. Pages and chat show a project's name without its number.

### The rules

1. Each project has a numbered folder in `1 Projects/`. Everything in it is the owner's. Pace keeps its own pages about the project in `Project info/`, in a folder of the same name.
2. Work in a file at the top of the project's folder, under a name that stays the same. Group files in a plainly named folder when there are many. Two folders deep at most.
3. What other people send goes in `Sources/`, unchanged.
4. When something goes out, or is signed off, a dated copy goes in `Final/`. `Final/` holds the latest of each thing. What it replaced is in `Archive/` under the same name. Nothing in `Final/`, `Archive/` or `Sources/` is edited.
5. To rename, move or close a project, ask the assistant, so both folders change together, as Renaming, moving and closing a project describes. An assistant with no tools renames or moves the folder in `Project info/` in the same step, and says so. `Pace project.md` is never edited; it moves with its folder. If the owner renames or moves a folder by hand, the health check says what no longer matches.

### Before release 3.22.0

A project made before 3.22.0 keeps its `Pace project.md` in its own folder in `1 Projects/`, with its files in `01. Documents/` (`Documents/` in a project not numbered yet). The tools read it as before, so nothing has to move at once, and the folders tool moves projects over on the owner's yes, as Moving over to 3.22.0 describes. Its Documents folder keeps its `01.`: renumbered, it is no longer the project's Documents folder, and records do not find their files in it. A closed project already inside an archive keeps its `Pace project.md` inside it: nothing in an archive moves again. The tools find such a project directly in the archive or one folder further in, such as in `99. Archive/2025/`, and never list anything in an archive as not a project yet.

### Numbered folders

Each project folder in `1 Projects/` starts with its number, a full stop and a space, such as `02. Budget 2027`, so it keeps its place as more are added rather than moving with the alphabet: at the top from `01.`, and inside a project from `02.`, as `01.` was a project's Documents folder before 3.22.0 and stays free. Its folder in `Project info/` has the same name and number, so the two can be matched at a glance, and the number is what lets a rename be followed.

- **The full stop marks a number.** A name that starts with digits but no full stop, such as `24 Hour Fitness` or `2026 Tax return`, has no number: its folder is numbered in front of that, as `03. 24 Hour Fitness`. A folder already named with two digits, a full stop and a space, such as `24. Dezember Feier`, counts as numbered, so if those digits are part of its name, rename it first, such as to `24 Dezember Feier`. A record saved before the rename that names a file in it does not find that file afterwards.
- **Two digits, `01` to `99`**, so folders list in order even where names are sorted as plain text. The tools never change a number once given. To put project folders in another order, rename them by hand on the owner's yes, keeping each name after its new number, rename the matching folders in `Project info/` the same way, and save a decision record of the new order. A project's folder renamed or renumbered by hand is followed the way the tools find the project, as After a change made by hand describes, for as long as its folder in `Project info/` keeps the name the record wrote: the one folder beside it with its number, or else with its name. Once relink joins it up, the move is listed in `Project info/Moves.csv` and records follow it from then on. Records do not follow any other folder's number changed or taken off by hand, since nothing says which folder was meant: a confirmation of a file in such a folder then reads as not checked and needs the owner's words again. A record finds whichever folder now has the name and number it wrote, even one made since, such as a new project given the name and number of one since deleted. The record tool refuses a name another project there still has, but cannot know one deleted, so give a new project a name no project there has had before, and never give a number to another folder of the same name.
- **Each new project gets the next number:** one more than the highest a project folder beside it has, never one a folder of the owner's own already starts with, such as `99. Archive`, nor one a folder in the matching place in `Project info/` starts with. Once those run out, it gets a free number below; when all 99 are taken, make the new project inside the project it belongs to, or free a number by hand, such as by taking the number off a folder of the owner's own that is not a project. The record tool numbers each new project itself, so give it the name without a number; by hand, give both folders the next number in the same way.
- **A numbered folder that no project matches**, at the top of `1 Projects/` or directly in a project's folder, is not a project yet: the health check names it, and the owner says what it is. A folder with no number is simply the owner's, and so is everything in it, numbered or not, such as months numbered in order. In a project's folder, a `Pace project.md` inside such a folder, as in a copy of a Pace folder kept with the project's files, makes no project, just as nothing in a project's Documents folder did before 3.22.0.

A Pace folder made before release 3.16.0 numbers the folders it already has with the folders tool, on the owner's yes:

```text
python3 Product/Tools/pace_folders.py preview
python3 Product/Tools/pace_folders.py apply --plan <plan> --go-ahead "<the owner's words>" --by "Claude Code"
```

- `preview` shows each new name and changes nothing. In a project not moved over yet, each `Documents/` becomes `01. Documents/`. A project laid out with `Project info/` has its folder there renamed in the same plan, so both keep one name. A folder that already starts with a number keeps it, and the other project folders take the lowest numbers no folder beside them starts with, in the order a file browser lists them now, as Windows File Explorer does near enough (ignoring case, accents, hyphens and apostrophes). So they keep their order among themselves, and a folder already numbered, such as the owner's own `05. Admin`, keeps its place among them by its number. Folders that are not projects keep their names, so those without a number come after the numbered ones.
- It leaves as they are, and says why: a folder reached through a link or junction, a project inside a folder that is not a project (such as a repository checkout), a project inside an archive, a project whose folder was not found or was found only by its number or name, a project that could not be read, or whose name is not valid text or holds a line break, and everything in it, a folder that would have the same name as one beside it once numbered, and both Documents folders of a project that has two.
- Before saying yes, the owner should know that anything that finds a file in these folders by its path stops finding it: links between Excel workbooks in different folders, Power Query and Power BI file sources, shortcuts and pinned folders. The preview also names any file whose path would then pass Excel's limit, or reach the 260 characters at which other Office and Windows tools stop, as Long paths describes. Close any file open from these folders and let OneDrive finish syncing first.
- `apply` saves a record of the renames and reads it back, then renames each folder, the deepest first, never over a folder already there, and checks it. A folder that cannot be renamed, for example because a file in it is open, keeps its name while the rest are renamed, and a correction of the record says what happened to each; a later run gives the folders still waiting the lowest numbers then free, in the same order, so each gets the number planned for it unless a folder beside it has been made, removed or renamed since.
- Records keep the paths they were saved with. The tools still find each file through folders numbered since, by each folder's name after its number, and only as the same kind of folder. A path written before numbering holds no numbers, so where its project has since been renamed, moved or deleted and another of the same name made, it can lead to the other. By hand, look for the folder with the same name after a number.

The health check says when the folders tool would still number some folders, and names any it cannot number until the owner sorts them out.

### Long paths

Each level adds its folder's name, with its number, to the path of every file kept under it. Excel cannot open or save a file whose full path, from the drive letter, is longer than 218 characters, and other Office and Windows tools stop at 260. A Pace folder kept in OneDrive already uses about 60 of them, such as `C:\Users\<name>\OneDrive - <Company>\PACE\`. So keep project folder names short, the lower down the shorter, and leave the rest of the room for the files. When the record tool makes a project, it reports how many characters are left inside its folder for folders and file names, counting the Pace folder's own place as at least that long, and warns when fewer than 100 are left: enough for two folders and a long dated file name. A project can be renamed at any time with `project-move`, since its id does not change.

The health check counts the files in `1 Projects/` whose full address is longer than 218 characters, and those at 260 or more, counting the Pace folder's own place as at least 60 characters, and names the longest. To bring one back within the limit, on the owner's yes, shorten a folder or file name on the way, or keep a set of long-pathed files as one zip in the project's archive.

## The project id

An id is short, lowercase letters, digits and single hyphens, up to 40 characters, such as `kowhai-books` or `kowhai-budget`. It is chosen once, never changed and never reused for another project. `none` is not an id: it is what a record uses when it belongs to no project.

The id lives in a small file, `Pace project.md`, in the project's folder in `Project info/` (in its own folder in `1 Projects/` for a project not moved over yet). Like a record, it is created once and never edited:

```text
---
format: project-1
id: kowhai-budget
parent: kowhai-books
created: 2026-10-23T11:00:00+13:00
by: Claude Code
---

Budget for the 2027 year.
```

`parent` is the parent's id, or `none` for a project at the top. The line under the header is an optional purpose. Header lines follow the same rules as a record's, described in [Record format: record-1](record-format.md).

When a project moves into another parent, with `project-move --parent` or `relink apply`, the record tool keeps the file it had, renamed `Pace project until <date>.md` beside it, and writes a new `Pace project.md` with the same id, created time and purpose, naming the new parent. The change record of the move says so. Nothing else ever replaces the file.

## Making a project

With the record tool: `python3 Product/Tools/pace_record.py project-new --id kowhai-budget --name "Budget 2027" --parent kowhai-books --by "Claude Code"`. The parent can be any project, at any level, whose folder is found. It refuses an id that is already used, and a name another project with the same parent already has, wherever its folder is now, such as one moved into `99. Archive/`, even when a folder of that name is left where the other was: two projects of one name look the same on every page, and the new one could get the other's old number, so that paths recorded for the other lead into it. It makes the project's folder inside its parent's folder, numbered after the others there, and its folder of the same name in the matching place in `Project info/`, writes `Pace project.md` there as a new file and reads both back. Give the name without a number. `Archive`, `Final`, `Sources` and `Documents`, numbered or not, cannot be a project's name, as each is a folder of a project's own. A folder already there with that name, numbered or not, is used rather than a second one made, so repeating the command is safe. If some of `1 Projects/` or `Project info/` could not be checked, such as a folder that cannot be read, it says so, since a project there with the same id or name could not be ruled out. It reports the same outcomes as a record save, with `path_room`, the characters left for paths inside the project's folder, and a warning in its message when that is short. `projects` lists every project with its id, parent, folder and folder in `Project info/`.

In a Pace folder whose projects are not moved over yet, a new project still gets both folders: from then on, the projects in `Project info/` are read in the new way, and the others as before.

By hand: check no other `Pace project.md` already uses the id, and no other project with the same parent has the same name, wherever its folder is. Make the project's folder (inside its parent's folder when it has one) with the next number, then its folder of the same name in the matching place in `Project info/`, then create `Pace project.md` there as a new file, and open it again before calling it made. If the path to the new folder is long, as Long paths above describes, tell the owner and suggest a shorter name.

### Folders in a project's folder

When making a project, recommend a small set of folders for its folder, chosen from what the project is: two to four, each named for a kind of work. Leave out a catch-all such as `Other/`, which fills up and hides things. Do not make `Final/` or `Archive/`: they appear when the first version goes out, as Files and versions below describes.

1. If the owner has already confirmed a standard set for this type of project, it is a standing instruction in `Pace.md`. Use it, say so, and skip the next two steps.
2. Otherwise show the recommended set and ask whether to change any or add any.
3. Then ask whether this should be the standard set for this type of project. On the owner's yes in their own words, keep it as a standing instruction below the mark in the `## Standing instructions` section of `Pace.md`, and save a decision record of it, as [Records and source evidence](records.md) describes. For example: `- Client projects get these folders: Meetings/, Sources/.`

These are starting points, not rules. Client work might get `Meetings/` and `Sources/`; an internal or personal project gets none until the owner asks. `Sources/` holds what other people send, kept exactly as received and never edited, so a client's marked-up copy goes there, never over the working file.

With the record tool, give `--folder` once for each folder: `python3 Product/Tools/pace_record.py project-new --id kowhai-plans --name "Plans" --parent kowhai-books --folder Meetings --folder Sources --by "Claude Code"`. It refuses a name it cannot use, `Final`, `Archive`, a Documents folder, a name with a number (a numbered folder inside a project is a project inside it) or the same name twice before it makes anything, and lists the folders it made and checked. By hand: make each folder inside the project's folder, and check it is there before calling it made.

## Renaming, moving and closing a project

With the record tool, which changes both folders together, never over a folder already there:

```text
python3 Product/Tools/pace_record.py project-move --id kowhai-budget --name "Budget 2027-28"
python3 Product/Tools/pace_record.py project-move --id kowhai-budget --parent kowhai-holdings
python3 Product/Tools/pace_record.py project-move --id kowhai-budget --close
```

- `--name` gives it a new name and keeps its number. `--parent` moves it into another project's folder, with the next number there. `--close` moves it into the archive of the folder it is in, such as its client's `99. Archive/`, or into a new `Archive/` there when there is none; its folder in `Project info/` moves into the matching place.
- Without `--go-ahead` it shows what would move and changes nothing. Show the owner, and on their yes in their own words run it again with `--go-ahead "<their words>" --by "Claude Code"`.
- It saves a `change` record of the move first and reads it back, moves both folders and checks the project reads back at its new place. If a folder cannot be moved, for example because a file in it is open, it puts back what moved and saves a correction saying so. It lists each move in `Project info/Moves.csv`, so paths recorded for files in the folder are followed to the new place.
- Anything else that finds a file in the folder by its path stops finding it, such as links between workbooks, Power Query sources and pinned folders, so say so before the owner's yes.

A project not moved over yet keeps its `Pace project.md` inside its own folder, so only that folder moves.

## After a change made by hand

The tools find each project's folder from `Project info/`: a folder there that holds `Pace project.md` is a project, and a folder inside another is a project inside that one. Its files are in the folder with the same name in the same place under `1 Projects/`. If no folder is there under that name, the tools try, in the same place only:

- the folder with the same number and another name: the owner renamed it;
- the folder with the same name and another number, or none: the owner renumbered it.

One match is used, and the tools say how it was found; the health check notes that the two names differ. Two matches, or none, are not guessed: the project is listed as having no folder found, still with its id and all its records, and the health check names any numbered folder that no project matches.

```text
python3 Product/Tools/pace_record.py relink preview
python3 Product/Tools/pace_record.py relink apply --id kowhai-budget --folder "1 Projects/03. Kowhai Holdings/02. Budget 2027"
```

- `relink preview` changes nothing. It lists each project found by its number or name, whose folder in `Project info/` can take the same name, each project with no folder found, and, where one numbered folder with nothing matching it has the project's name, that folder.
- `relink apply` joins one project up on the owner's yes in their own words: give `--folder` where its folder is not the one found by number or name, and `--go-ahead "<their words>" --by "Claude Code"`; without `--go-ahead` it only shows what would change. It saves a `change` record first, moves the project's folder in `Project info/` beside its folder's new name and place, replaces `Pace project.md` as The project id describes when the parent changes, and lists the move in `Project info/Moves.csv`, so paths recorded for its files are followed.
- A folder dragged into another project's folder belongs to that project once joined up; a folder deleted is gone, and its project stays listed with no folder found until the owner says what happened. Never make the project again with a new id: its records name it by its id.

An assistant with no tools follows the same steps by reading folder names.

## Owner, target and status

Who leads a project, the date it is aiming for and where it stands change over time, so they are kept in records, never in `Pace project.md`. Save a `change` record for the project with any of these header lines:

- `owner`: who leads the project now, written as records write names in `owed-by`, such as `Ana Ruiz`, or `owner` for the owner;
- `target`: the date the project is aiming for, a real calendar date such as `2026-11-27`;
- `status`: a short line in words, such as `Waiting on the wage sign-off`. Say what is true; leave out on-track, at-risk or colour ratings. Its date is the record's own.

Each stands until a `change` record for the same project that was first recorded later sets it again, and `none` clears it. Only current accounts count, so corrections and withdrawals work as for any record, and correcting a change fixes that change without making it the newest. When a change is recorded two ways and its accounts give different values, that value shows as recorded two ways until the owner says which stands. A target that is not a real date is not used, and the Project overview says so. The text below the header says the same thing in a sentence, and `from` says whose words it is, as for any record.

With the record tool: `python3 Product/Tools/pace_record.py create --request <request> --project kowhai-budget --kind change --subject "Budget 2027" --from owner --words "Ana leads the budget now, and we are aiming for 27 November." --owner "Ana Ruiz" --target 2026-11-27 --status "Waiting on the wage sign-off" --by "Claude Code" --body "Ana Ruiz leads the 2027 budget; the target is 27 November, and it is waiting on the wage sign-off."`. The Project overview shows each project's owner, target and status.

## When something does not fit

Listing projects reports, rather than guesses:

- the same id in two places (ask the owner which is right);
- a project whose `parent` does not match where its folder sits;
- a `Pace project.md` that cannot be read;
- a project with no folder found, and one found by its number or name only, as After a change made by hand describes;
- a folder in `Project info/` with no `Pace project.md` and no project inside it, or a file there outside any project's folder;
- a folder in `1 Projects/` that is the folder of one project and holds another project's `Pace project.md` of its own;
- numbered folders that no project matches, which are simply not projects yet. In a project not moved over yet, any folder with no `Pace project.md` beside its `Documents/` is listed the same way, numbered or not. Folders whose names start with a dot, such as `.git`, are left out unless they hold a `Pace project.md`, and so is a project's Documents folder;
- a folder that cannot be read. So that every command stays quick, no more than 5,000 folders in `Project info/` are read, no more than 5,000 folders with no `Pace project.md` are looked into in all, none holding more than 500 folders (an archive counts with the folders in its year folders), and nothing more than 40 levels below `1 Projects/`; anything past these is named too. A new project's folder name cannot start with a dot, since that hides the folder on some computers.

Once `Project info/` holds a project, the tools read `1 Projects/` in the new way: of the folders that hold no project, only numbered ones are listed, as not projects yet, and `Final/` and `Sources/` are not looked into. A project not moved over yet is still found wherever its folder holds its own `Pace project.md`.

A record whose project id has no matching project is still shown, with that gap named.

The health check also warns of two projects with one parent and one name, wherever their folders are, which pages show alike, and says which to rename on the owner's yes: the one made later.

Whenever projects are listed, for example when making a project, in a project overview or in a daily brief, name any folder that is not a project yet and ask the owner what it is. A numbered folder can be made a project with `project-new`, which uses the folder as it is, have its number taken off when it is simply the owner's, or be moved into a project's folder. Make or move nothing without the owner's yes.

## Files and versions
<a id="documents-and-versions"></a>

A project's folder can be arranged in whatever plainly named folders suit the owner, no more than two deep. Wherever a file sits, these rules keep the current version easy to see and keep every version that went out.

**One working file for each piece of work.** It sits at the top of the project's folder, or in a plainly named folder, under a name that stays the same, with no version, date or status in it, so links to it from other files, reports and shortcuts keep working. To change a piece of work, open its working file, never a copy in `Final/` or `Archive/`.

**What other people send stays as it came,** in `Sources/`, never edited. A client's marked-up copy goes there, never over the working file.

**A dated copy of each version that goes out, in `Final/`.** A version is the working file as it was when it was sent, presented, filed or signed off. Saving as you work does not make a version; storage such as OneDrive may keep its own history of saves, but Pace does not read it or rely on it. Each version is a copy in the project's `Final/`, named `YYYY-MM-DD <name> v<N>.<extension>`: the day it went out (in the owner's time zone when `Pace.md` names one), the piece of work's name and the version number. `Final/` holds only the latest version of each thing; the copy it replaces moves to the project's `Archive/` under the same name.

```text
02. Budget 2027/
  Budget 2027.xlsx                       <- the working file
  Final/
    2026-11-18 Budget 2027 v2.xlsx       <- what went out last
    2026-11-18 Budget 2027 v2.pdf        <- the PDF of it that was sent too
  Archive/
    2026-11-04 Budget 2027 v1.xlsx       <- what it replaced
    2026-11-04 Budget 2027 v1.pdf
```

**Which version went out last?** The newest copy of it in `Final/`. The records say the rest: each kept version has a `result` record naming the copy and its fingerprint, under the piece of work's name as its subject.

**Working papers and before copies.** The working papers behind a version, and a before copy kept only where it matters, go in the project's `Archive/` as a dated file or folder, or as one zip where their paths would be too long.

A project not moved over yet keeps its versions as before: a dated copy in an `Archive/` folder beside the working file in its Documents folder. Those copies stay where they are.

### Keeping a version

With the record tool, when the work goes out:

```text
python3 Product/Tools/pace_record.py keep-version --file "1 Projects/01. Kowhai Books/02. Budget 2027/Budget 2027.xlsx" --note "sent to the board" --from owner --words "The budget went to the board this morning." --by "Claude Code"
python3 Product/Tools/pace_record.py find --project kowhai-budget --kind result --subject "Budget 2027"
```

- It copies the working file into the project's `Final/` as a new file, dated today in the owner's time zone or the day given with `--date`, with the next version number for that piece of work in `Final/` and the archive, or the one given with `--version`, and reads the copy back. `--name` names the piece of work when it differs from the file's name. For each file that went out, such as a PDF of it too, run it once with the same date and `--version`.
- It moves each earlier copy of the same thing from `Final/` to the project's archive, never over a file already there, and lists each move in `Project info/Moves.csv`.
- It saves a `result` record naming the copy and its fingerprint, and reads it back. `find` lists the versions newest first.
- `keep-version --tidy --project <id> --by "Claude Code"` moves each copy in `Final/` that a later copy of the same thing replaced to the archive, such as copies an assistant added that could not move files. The health check says when a project's `Final/` holds such copies.

By hand:

1. Make the copy when the work goes out, before anything else changes the working file. If the working file has already changed, copy what actually went out instead, such as the email attachment, and say so in the record.
2. Create `Final/` in the project's folder if it is not there. The version number is one more than the highest already in `Final/` or the archive for this piece of work, or `v1` for the first. Each file that went out gets its own copy, with the same date and number.
3. Copy each file in as a new file. Never overwrite: if a file with that name is already there, stop and tell the owner.
4. Open the copy again and check it is what went out before calling the version kept.
5. Save a `result` record that names each copy in `source` with its fingerprint, as [Records and source evidence](records.md) describes. Use the piece of work's name as the subject every time, so a search by that subject finds every version. `from` is whoever said it went out, usually the owner in their own words.
6. Only the record tool moves the copy it replaces. An assistant that cannot run it leaves the earlier copy in `Final/` and says so; `keep-version --tidy` moves it later.

### What never changes

- A copy in `Final/` or `Archive/` is never edited or replaced, and only the record tool moves one, from `Final/` to the archive when a later version replaces it. If one turns out to be wrong, leave it and save a record that corrects that version's record, saying what is wrong.
- The fingerprint in the record shows whether a copy has changed since it was kept: compare it with the copy's SHA-256 now.
- Leave words such as final, approved or signed off out of file names. They stop being true, and a file name is never anyone's approval. Whether a version was approved belongs in a record; the owner's go-ahead on that exact file follows [Exact-act confirmations](confirmations.md).
- Do not keep a list of which file is current. The place says it: a file at the top of the project's folder or in a plainly named folder is the working file, the newest copy in `Final/` is what went out last, and the records hold the history.

### Finding a file a record names

Records keep the paths they were saved with and are never changed. When a file has moved since, the tools follow it, in this order: the path as written; through folders renamed or numbered since, a project's folder renamed by hand included; through the moves listed in `Project info/Moves.csv` and in any `Moves.csv` in an archive at the top of `1 Projects/` or of a client's folder, each followed in turn, and where they disagree, as after a move was undone and made again, the way that leads to the file; up out of a Documents folder that is no more; from `Final/` to the archive, when a later version replaced it; and last, by the fingerprint the record holds, among files of the same name in the folder of the project the path names, never in another project's. When a numbered folder on the path is gone, it may have been another project, so the file is not looked for by its fingerprint. A path that matches none of these leads nowhere and is said to. The tools still find each file through folders numbered since, by each folder's name after its number, and only as the same kind of folder: a project's `Documents/` only as its own `01. Documents/`.

`python3 Product/Tools/pace_record.py where "<the path as the record wrote it>" --sha256 <the fingerprint the record holds>` says where the file is now and how it was found. A confirmation is checked against the file found this way, except by fingerprint: a copy with the same bytes somewhere else, such as one OneDrive made again, is not the file the owner confirmed, so the confirmation then reads as not checked and needs the owner's words again.

### Hosts and repositories

Keeping a version by hand only creates a folder, files and a record. Nothing is moved, renamed or deleted, so it works where a host can create files but not replace or delete them; the earlier copy stays in `Final/` until the record tool moves it. Such a host cannot update a working file, though: it says so and gives the owner the new content to put in place, rather than saving a second working file beside the first.

Files kept in a git repository have their versions in git, so this section does not apply to them. See [Repository references and coding sessions](repositories.md).

## Moving over to 3.22.0

A Pace folder made before 3.22.0 moves its projects over with the folders tool, on the owner's yes:

```text
python3 Product/Tools/pace_folders.py shorten preview
python3 Product/Tools/pace_folders.py shorten apply --plan <plan> --go-ahead "<the owner's words>" --by "Claude Code"
python3 Product/Tools/pace_folders.py shorten check --run <run>
python3 Product/Tools/pace_folders.py shorten links --run <run>
python3 Product/Tools/pace_folders.py shorten undo --run <run> --go-ahead "<the owner's words>" --by "Claude Code"
```

- `shorten preview` changes nothing. For each project not moved over yet, outside an archive, it shows what would move: its `Pace project.md` to its folder in `Project info/`, with a `Vision.md` and any contract page at the top of its Documents folder or in `Contracts/` there; everything else at the top of its Documents folder up into the project's own folder, a folder moving whole; and the items of a Documents folder's `Archive/` into the archive already beside the Documents folder. Each emptied Documents folder is removed. The pages proposed for `Project info/` are listed, for the owner to see: `--leave-page` leaves one with the owner's files and `--page` adds one more, each given from the Pace folder and once for each page.
- Nothing is moved over a file or folder already there; each such item stays where it is and is named. Closed projects in an archive, and projects reached through a link or inside a folder that is not a project, are left as they are.
- Before saying yes, the owner should know that anything that finds a file by its path stops finding it, as for numbering. Close every file open from `1 Projects/`, such as Excel workbooks, and let OneDrive finish syncing first.
- `shorten apply` saves a record of the move first and reads it back, then moves each item, never over another, and lists every move in `Project info/Moves.csv` under the record's request id, its run, with each item's size and fingerprint: for a folder, one fingerprint of every file in it. A file over 200 MB is checked by its size only, to keep the run quick. If an item cannot be moved, such as a file that is open, the rest still move and a correction of the record says which; a second preview and apply finishes the job.
- `shorten check` compares every item the run moved with its size and fingerprint. `shorten undo` puts every item back, the last first, checks each against its size and fingerprint, makes each removed Documents folder again and saves a record of the undo first.
- `shorten links` counts the owner's text files in `1 Projects/`, outside archives, `Final/` and `Sources/`, that name a moved item by its old path; with `--go-ahead` and `--by` it updates them, keeping each as it was in `Project info/Moves backup/<run>/`, which `shorten undo` puts back. A file a record holds the fingerprint of, such as a kept version or a source, is listed and kept as it is, so the record still matches it. Mentions in the owner's add-ins are only counted, to be shown to the owner. Records are never changed: the tools follow their paths.

The health check notes projects not moved over yet; both layouts work, so there is no hurry.

## Repository references

`Repos/` uses the same project names, without their numbers, and stable ids, with one home per repository and explicit links from any other project that uses it. Prefer links over checkouts. [Repository references and coding sessions](repositories.md) shows the format and how to keep a job's status, branch or link and outcome in the project's records. The repository's own instructions govern coding.
