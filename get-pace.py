#!/usr/bin/env python3
"""Copy the newest released PACE folder into a chosen location (Python and git only)."""

import sys

OLDEST = (3, 9)


def too_old() -> str:
    """What to say when this Python is older than Pace needs, or "" when it will do."""
    if tuple(sys.version_info[:2]) >= OLDEST:
        return ""
    return ("Not copied: Pace needs Python {}.{} or later, and this is Python {}.{}. Install a newer Python, such as from "
            "python.org, and run get-pace.py with it.").format(OLDEST[0], OLDEST[1], *sys.version_info[:2])


if __name__ == "__main__" and too_old():
    # Said before Pace's updater is read, which a Python older than 3.7 cannot even read. So this file must read on
    # Python 3.6: no annotations import from __future__, and annotations that only Python 3.9 can work out are quoted.
    print(too_old())
    sys.exit(1)

import argparse  # noqa: E402 - after the version check above
import importlib.util  # noqa: E402
from pathlib import Path  # noqa: E402

sys.dont_write_bytecode = True

TOOL = Path(__file__).resolve().parent / "PACE/Product/Tools/pace_update.py"
spec = importlib.util.spec_from_file_location("pace_update_for_download", TOOL)
update = importlib.util.module_from_spec(spec)
spec.loader.exec_module(update)


def get_pace(to: Path, repo: str) -> "tuple[str, str]":
    """Create only to/PACE, with a release note of where it came from; leave existing folders untouched."""
    parent = to.expanduser().resolve()
    if not parent.is_dir():
        raise update.Stop(f"{parent} is not a folder. Create it first, then try again.")
    destination = parent / "PACE"
    if destination.exists() or destination.is_symlink():
        raise update.Stop(f"{destination} already exists. Do not copy over it. Use its Product updater to preview an update instead.")
    tag, commit = update.latest_release(repo)
    release = update.fetch_release(repo, tag, commit, folder="PACE", legacy_folder="starter")
    # An exclusive create prevents a second download from replacing an existing copy.
    try:
        destination.mkdir()
    except FileExistsError:
        raise update.Stop(f"{destination} already exists. Use its Product updater instead.") from None
    try:
        for name, data in release["files"].items():
            update._write_new(destination / name, data)
        if update.read_tree(destination) != release["entries"]:
            raise update.Stop("The copied files did not read back as the release's files.")
        update.note_first_copy(destination, repo, tag, commit)
    except BaseException:
        update._remove_tree(destination)
        raise
    return tag, commit


def reads_time_zones() -> bool:
    """True when this Python can read time zones, which Pace's date searches and overview need: Windows' Python
    cannot until its tzdata package is installed, and Python 3.8 cannot at all."""
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo("UTC")
    except Exception:  # noqa: BLE001 - any failure means time zones cannot be read here
        return False
    return True


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Get the newest released PACE folder without touching an existing copy.")
    parser.add_argument("--to", required=True, help="existing destination folder that will receive PACE/")
    parser.add_argument("--repo", default=update.DEFAULT_REPO, help="release repository (default: the Pace repository)")
    args = parser.parse_args(argv)
    if too_old():
        print(too_old())
        return 1
    try:
        tag, commit = get_pace(Path(args.to), args.repo)
    except (update.Stop, OSError) as error:
        print(f"Not copied: {error}")
        return 1
    print(f"Copied PACE from release {tag}, full commit {commit}, into {Path(args.to).expanduser().resolve() / 'PACE'}.")
    print(f"Where it came from and which release it is are noted in PACE/{update.RELEASE_RECORD}/{update.NOTE}.")
    if not reads_time_zones():
        print("This computer's Python cannot read time zones yet, which Pace's date searches and overview need: on the "
              "owner's yes, install Python's tzdata package with the same Python, such as with "
              "`python -m pip install tzdata`.")
    print("Open PACE/Pace.md to begin, and in your first chat ask your assistant to set up Pace with the Getting started "
          "add-in. To check for a later release, run from the PACE folder: "
          "python3 Product/Tools/pace_update.py preview --root . --latest")
    return 0


if __name__ == "__main__":
    sys.exit(main())
