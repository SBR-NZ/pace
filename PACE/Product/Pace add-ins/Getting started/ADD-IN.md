# Getting started

**Purpose:** Set up a new Pace folder with its owner: their name, time zone, first projects, how client data is kept, add-ins and assistants.

## When to use it

When the owner asks to set up Pace, or to go through the set-up again, for example after starting to use another assistant. In a new Pace folder, or when the health check says a folder looks new, offer it, and start only on the owner's yes. A question about one setting does not need it.

## What it needs

- The owner, there to answer, one question at a time.
- A way to change `Pace.md` and make folders. An assistant that can only create files gives the owner the exact lines to paste instead. Read `Pace.md` fresh before each change to it, never from earlier in the chat, make only the change the owner agreed, and read it back. Through a OneDrive connection, follow [Assistants and dated views](../../Help/hosts-and-views.md), under Through a OneDrive connection.
- Nothing else: this add-in sets up no account, password or connection.

## Steps

1. Find out what is already set up. If you can run Python, run the health check, following [Health check](../../Help/health-check.md). It also says what this computer still needs, such as Python's `tzdata` package on Windows, or Apple's Command Line Tools for git on a Mac; install anything only on the owner's yes. Otherwise look at `Pace.md`, `1 Projects/` and `3 My add-ins/` by hand. Skip any step below that is already done, and say which ones were skipped.
2. **The owner's name.** Ask how records should name them in who owes work and who it is for. Show the line, such as `Owner: Rangi Parata`, and on their yes add it below the mark in the part The owner's name in `Pace.md`, with one more line for each other spelling they use. Read `Pace.md` back.
3. **Time zone.** Ask where they work. Do not take it from the host's clock alone, which for a cloud assistant is usually UTC. Show the line, such as `Time zone: Pacific/Auckland`, add it below the mark in the part Time zone on their yes, and read it back. If the health check then says the zone cannot be read here, as on Windows until Python's `tzdata` package is installed, say so, and install it only on the owner's yes, with the Python the tools run in, such as `python -m pip install tzdata`.
4. **Projects.** Ask what they work on: clients, their own business, other work and personal matters. Propose a short list of projects, each with a short name and a stable id (the record tool numbers each folder), with a project that belongs to another, such as one client's report, placed inside it. Make only the ones the owner agrees, as [Projects and repository references](../../Help/projects.md) describes, including the folders it suggests for each project's `Documents/`. A few broad projects are easier to keep up than many small ones.
5. **Client data.** Ask whether their work involves clients' or other people's personal details, such as names, addresses and contact details in spreadsheets, exports or other files. If it does, say that everything an assistant reads goes to its model provider, and propose this standing instruction. On their yes in their own words, add it below the mark in `## Standing instructions` in `Pace.md`, in place of `None yet.` when that is the only line there, save a decision record of it and read both back, as [Records and source evidence](../../Help/records.md) describes under Standing instructions. If it does not, add nothing.

    ```text
    - **Client data stays in files**, since everything read goes to the model provider. This covers clients' and other people's data in files and systems, such as spreadsheets and exports, not Pace's own records and pages. Take only what the task needs, preferring totals and counts from the source; scripts save row-level detail to files and print only totals, counts and pass/fail results, and an assistant that cannot run scripts asks the owner before opening such a file. Spot checks read at most about 20 rows, with the names, addresses and contact details of clients, customers, suppliers, staff and anyone else swapped for stable stand-ins such as PERSON-0412, and screenshots show no unmasked rows. Name a few rows in chat when the owner asks for them; to see specific rows for any other reason, ask the owner first. Real names are fine in deliverables the owner opens.
    ```
6. **Add-ins.** Show the shipped add-ins with their one-line purposes, as [Add-ins](../../Help/add-ins.md) lists them. Suggest Weekly review and Project overview to start with, and Daily brief for an owner who wants a morning summary. Switch on only the ones the owner picks, show the changed index lines and read `Pace.md` back: an add-in is on only once `Pace.md` shows its line. Pages Pace makes use SBR's look; an owner who wants their own brand on them can have a brand kit add-in, as Add-ins describes under Brand kits.
7. **Assistants.** Ask which assistants the owner uses, such as Claude, Copilot or ChatGPT. On their yes, start `3 My add-ins/Assistant setup.md` with this assistant's own part, as [Assistants and dated views](../../Help/hosts-and-views.md) describes. For each other assistant, say how it can reach Pace, such as a Claude project instruction that names the folder, and that the owner can ask it to add its own part, which it writes only on their yes.
8. **A regular review.** Only if Weekly review is switched on, suggest going through open work with it once a week. Where the host can set a reminder or scheduled task that can open this Pace folder when it goes off, offer to set one, and call it set only once the host confirms it. Its instruction names the Pace folder and the review, and copies no names, figures or other private details into the host's app. On a schedule the review only makes its list; the owner goes through it in a chat.
9. **A research brief.** Offer a research brief: a regular round-up of news on what the owner chooses, researched from public sources and kept on its own page. If they want one, ask what to research and how often, weekly unless they say otherwise. On their yes, switch on Research brief as in step 6 and follow its steps under Setting up a brief, which make the owner's own brief in `3 My add-ins/`, run it once and offer a scheduled run.
10. **Backups.** Say plainly that Pace keeps the owner's records in this folder only. OneDrive keeps earlier versions and a recycle bin. A separate backup is the owner's choice, and nothing is set up unless they ask.
11. Check again, with the health check or by hand, and give the owner a short list of what is now set up and anything left, with what to do about each.

## What it gives back

A short list in chat of what was set up, what was skipped because it was already there, and anything left to do. Anything decided along the way, such as a standard set of folders for client projects, is kept as [Records and source evidence](../../Help/records.md) describes, and called saved only after read-back.

## Limits

- These steps apply only while setting up Pace. Nothing here carries over to the rest of the chat.
- Every change to `Pace.md`, every new folder and every add-in switched on needs the owner's yes in their own words. Nothing is changed because it is usual or recommended.
- It sets up no account, connection, password or payment, and never asks for a password or key.
- It sends nothing to anyone.
