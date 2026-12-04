# Paragon PR7-H

The Paragon family's batch renamer and media manager: it renames the way **Advanced Renamer** does and (from the next
stages) manages movie, TV and music libraries the way **tinyMediaManager** does, in the family look (PR7-Z, PR7-W,
PR7-L, PR7-F, PR7-E, PR7-M ...). Python and PySide6. It's the original Paragon Publisher (PyRenamer) rebuilt as a
family app, a stage at a time: see [PR7-H PLAN.md](PR7-H%20PLAN.md).

![PR7-H](docs/screenshots/main_window.png)

## What it does (0.1.0)

- **Renaming methods**, as many as you like, in any order, each switched on or off, each applied to the name, the
  extension or both: **Replace** (all / first / last, case, regular expressions), **Remove** (characters by position,
  digits, spaces, illegal characters, brackets, punctuation), **Insert**, **New Case** (Title Case that leaves "it's"
  alone), **Add Number**, **TV Episode** (S01E01, 1x01, Season 1 Episode 1 ...; episodes per season), **Date and
  Time** (modified, created, photo taken, today), **Tags and Metadata** (`{track:2} {artist} - {title}`, photo EXIF),
  **Swap** ("Artist - Title" to "Title - Artist").
- **Live preview**: the new names as you type, orange where they change; the **PROBLEM** column says why a name won't
  work (empty, characters Windows refuses, two files getting the same name, a file already there). Nothing is renamed
  while there's a problem.
- **START BATCH** renames safely: swaps and chains work (a -> b while b -> a), nothing is ever overwritten, a file that
  fails stays as it was and the others carry on.
- **Undo Batch** (Ctrl+Z), even after closing and opening PR7-H again; **Export Log** (TXT, CSV, JSON).
- **Files**: add files or folders (with subfolders, with the folders themselves), drop them from Explorer, filter by
  name or extension (`.mkv,.mp4`), sort by any column (numbering follows the list's order).
- **Presets**: save the method list, load it again; **Import PyRenamer Presets** brings the original program's presets
  across, renaming the same way.
- **"Rename with PR7-H"** on Explorer's right-click menu: select any number of files, they all open in one window.
- OBSIDIAN and AURORA (one choice for the whole family), Check for Updates.

## Install

Download `PR7-H-Setup-x.y.z.exe` from a release (or the latest build: Actions > build > artifacts). It installs for
your user only (no administrator rights).

## Develop

```
pip install -r requirements.txt -r requirements-dev.txt
python -m pr7h [files or folders]
python -m pytest
QT_SCALE_FACTOR=2 python tools/screenshots.py OUT
```
