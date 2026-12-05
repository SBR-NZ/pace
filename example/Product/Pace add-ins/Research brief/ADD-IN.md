# Research brief

**Purpose:** Set up a research brief of the owner's own, on what they choose and as often as they choose, and run it: researched from public sources and published to its own page.

## When to use it

- When the owner asks for a research brief, a regular round-up of news on topics they choose, or to set one up. Getting started offers it. Follow Setting up a brief.
- When one of the owner's own briefs, made with this add-in, says to run it: follow Running a brief, with that brief's folder.
- When the owner asks to move a brief they already have onto this add-in: follow Taking over a brief.

A quick question about one piece of news does not need it. On a scheduled run, or whenever no one is there to answer, never wait for an answer: stop at the step that needs one and report which step and why.

## What it needs

- The Pace folder on a computer that can run Python 3.9 or later, for the brief tool that checks a brief, gives its dates and builds its page, as [Research briefs](../../Help/research-briefs.md) describes. Read a brief's files from the computer's copy.
- Web search and the ability to open web pages, to find and check sources.
- For the page, Claude's Artifact tool, which keeps it as a private Claude page at one link. An assistant without it keeps each page as a new file in `2 Views/`.
- The owner's name from the `Owner:` lines in `Pace.md`, shown at the top of the page, and their time zone from its `Time zone:` line.
- The owner, there to answer, when setting up or taking over a brief. A run needs no one.

## Steps

### Setting up a brief

1. **What to research.** Ask what the owner wants to keep up with and who reads it, such as their industry, their clients' sectors, rules that affect their work or the tools they use. Propose a few sections, each a short title with what to look for, in groups if that helps, and any watch-list topics: things to check on every run, such as a product they want to buy. Keep only what the owner agrees.
2. **How often.** Ask how often it should run, weekly unless they say otherwise (daily, fortnightly and monthly also work), and what to call it, such as Weekly brief.
3. **Make it.** On the owner's yes, make the brief's folder in `3 My add-ins/` with the brief tool, as [Research briefs](../../Help/research-briefs.md) describes. Write the agreed sections, who it is for and any rules of the owner's into its `Brief.md`, and the watch-list topics into its `Watch list.md`. Check it with the brief tool until it says it is ready, then show the owner the sections and topics as written.
4. **Switch it on.** Show the owner the index line the brief tool gave and, on their yes, add it below the mark in the add-in index of `Pace.md`, as [Add-ins](../../Help/add-ins.md) describes, and read `Pace.md` back. The brief is on only once `Pace.md` shows its line.
5. **Run it once,** following Running a brief below, so the owner sees the page. When this makes the brief's private Claude page, write the page's link into the Page line of the Settings in `Brief.md`, show the changed line and read the file back.
6. **A scheduled run.** Where the host can set up a scheduled task that can open this Pace folder, such as a scheduled task in the Claude app, offer one at a time that suits the owner, such as Monday at 7 am for a weekly brief. Set it up only on their yes, and call it set only once the host confirms it. Its instruction names the Pace folder and the brief, such as "Open Pace.md in my Pace folder and run the Weekly brief.", and copies nothing else into the host's app. Then ask the owner to switch off the task's connectors in the Claude app, such as email, calendar and other apps' files: a run needs only web search and the Pace folder, and nothing read on the web should reach anything else. The assistant cannot switch them off for the owner. On the owner's yes, add the task to this assistant's part of `3 My add-ins/Assistant setup.md`, as [Assistants and dated views](../../Help/hosts-and-views.md) describes.

### Running a brief

1. **Set up.** Keep every file the run makes in the assistant's own working folder, never in the Pace folder. Check the brief with the brief tool; if it is not ready, stop and say why. Get the run's dates from the brief tool, and give its run date to every later step, even if the run passes midnight.
2. **Check this edition.** If `Brief.md` names a Claude page, read it with Claude's Artifact tool. If it already shows this edition and the owner did not ask for a refresh, say so and stop. Without a Claude page, look in `2 Views/` for a page of this brief with this run date in the same way.
3. **Read the rules.** Read the brief's `Brief.md` and `Watch list.md` in full, fresh. Do not work from memory or from an earlier page.
4. **Research.** Search section by section as `Brief.md` describes, within the research window the dates gave, and cover every watch-list topic. Open each primary source to check its facts and date, and drop anything that cannot be checked. Where the assistant can, research groups of sections side by side, then merge them so that each item appears once.
5. **Write the research file.** Make an empty one with the brief tool, fill it in as [Research briefs](../../Help/research-briefs.md) describes, and write the summary bullets last.
6. **Build the page** with the brief tool, giving the run date and who researched it. If it stops, fix what it names and build again. If it lists notes, such as an item dropped for falling outside the window, check that each is right; fix a wrong date or link at its source, never by bending the rules.
7. **Publish.**
   - **With Claude's Artifact tool**, build the page for a Claude page. If `Brief.md` names a page, read that page first, then publish the page exactly as built to that same link. Never edit the page by hand, and never make a second page for the brief. With no page yet, publish it as a new private page and write its link into `Brief.md`, as step 5 of Setting up a brief says. If publishing is refused or fails, say what the tool said and have the brief tool save the page in `2 Views/` instead.
   - **Otherwise**, have the brief tool save the page as a new file in `2 Views/`. It never replaces a file, and reads the page back.
8. **Check.** Read the page back and confirm that it shows this edition and the number of items the brief tool gave. Only then call it published or, in `2 Views/`, saved.

### Taking over a brief

For a brief the owner already has in `3 My add-ins/`, with its own steps, page builder or rules, that should now run on this add-in while keeping its sections and its page.

1. Read the brief's files in full. Show the owner what will change: its sections, rules, watch list and page carry over; its own steps and page builder are no longer used; its folder and index line stay where they are.
2. On the owner's yes, move the files the new form replaces, such as its `ADD-IN.md`, its own page builder and its old rules file, into a folder named `Before Research brief` inside the brief's folder. Leave `Watch list.md` where it is. Nothing is deleted.
3. Write its `Brief.md` from the old rules, as [Research briefs](../../Help/research-briefs.md) describes: every section in the same order, with its group, its label and what to look for, and marked general where it took an item only when no other section did; its title, how often it runs and its page's link in Settings; and its other rules, sources and who it is for, in their own words where they still apply.
4. Have the brief tool make what is missing in the brief's folder. It adds the new `ADD-IN.md` and leaves `Brief.md` and `Watch list.md` as they are. Check the brief until the tool says it is ready, and show the owner the sections as the tool read them.
5. If the brief's index line in `Pace.md` should now read differently, show the new line and change it on the owner's yes; its path stays the same. A scheduled task that names the brief keeps working.
6. On the next run, the page is published to the same link as before. Run it now if the owner asks.

## What it gives back

- **Setting up or taking over:** a short list in chat of what was made or moved, the brief's index line, its page's link, and whether a scheduled task was set and the owner has switched its connectors off, as far as the owner has said.
- **A run:** a short message in chat. Its first line says whether this edition was published, saved in `2 Views/`, or which step stopped it and why. Then the edition, the number of items and how many are High, one line for each High item, and any note from the build the owner should know about. A private Claude page's card carries its link.

## Limits

- These steps apply only while setting up, taking over or running a brief. Nothing here carries over to the rest of the chat.
- Public sources only, and nothing confidential about anyone: the owner's clients and other people appear only as section labels the owner chose.
- It publishes only the page the brief tool built, only to the brief's own private Claude page or as a new page in `2 Views/`. It never sends, emails, posts or shares anything.
- A page is a dated snapshot, never a record. A decision the owner makes along the way is kept as [Records and source evidence](../../Help/records.md) describes, and called saved only after read-back.
- It changes `Brief.md`, `Watch list.md` and `Pace.md`, and sets up a scheduled task, only on the owner's yes.
