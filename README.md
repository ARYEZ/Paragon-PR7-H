# Paragon PR7-H

The Paragon family's batch renamer and media manager: it renames the way **Advanced Renamer** does and manages
movie, TV and music libraries the way **tinyMediaManager** does, in the family look (PR7-Z, PR7-W,
PR7-L, PR7-F, PR7-E, PR7-M ...). Python and PySide6. It's the original Paragon Publisher (PyRenamer) rebuilt as a
family app, a stage at a time: see [PR7-H PLAN.md](PR7-H%20PLAN.md).

**User manual:** [docs/manual/index.html](docs/manual/index.html), every part of PR7-H explained, in the family
look (open the file in a browser; download the repository or the `docs/manual` folder first, as GitHub shows HTML as
code).

![PR7-H](docs/screenshots/main_window.png)

## What it does

### Renamer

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

### Movies (0.2.0)

![Movies](docs/screenshots/movies.png)

- **The movie library** from any number of folders (a folder per movie, collections, or files side by side): which
  movies have an NFO, poster, fanart, logo; filter, sort, the selected movie's fanart, poster and plot.
- **SEARCH & SCRAPE**: the Movie Editor finds the movie on TMDB, shows every field to check or change, and writes a
  Kodi NFO (read by Kodi, Jellyfin, Emby, Plex with its NFO agent) plus poster, fanart, landscape and logo. Stream
  details (codec, resolution, audio, subtitles) when FFmpeg's ffprobe is installed.
- **RENAME** to "Title (Year)": the movie, its NFO, artwork and subtitles, and its folder; Undo Batch takes it back.
- **Your own API keys**: TMDB's is free (themoviedb.org > Settings > API), Fanart.tv's too. File > Media Settings;
  they're kept in Windows Credential Manager. Import PyRenamer Settings takes the original program's keys and folders.

![Movie Editor](docs/screenshots/movie_editor.png)

### Artwork (0.3.0)

- Poster, fanart, landscape, logo, clearart, banner and disc art, from TMDB and Fanart.tv: picked by itself when you
  scrape (your language, then the best voted), or click a picture in the editor to choose another.
- **DOWNLOAD MISSING ART** fills in what scraped movies haven't got, keeping what's there.

### TV shows (0.4.0)

![TV shows](docs/screenshots/tv.png)

- **The TV library**: shows, seasons, episodes, and which have NFOs, posters and thumbs.
- **SEARCH & SCRAPE**: the TV Editor matches every episode file to TMDB by season and episode; check the show's and
  each episode's fields, choose artwork and season posters, SAVE writes tvshow.nfo, every episode NFO and thumb.
- **SCRAPE EPISODES** for whole shows at once, and **RENAME** to "Show - S01E02 - Title" (Undo Batch takes it back).
- **CAPTURE FRAME**: an episode thumb from the video itself (FFmpeg).

![TV Editor](docs/screenshots/tv_editor.png)

### Music (0.5.0)

![Music](docs/screenshots/music.png)

- **The music library**: artists, albums, covers, every track's tags.
- **Tag Editor**: one file at a time or all together, every common tag, genres and record labels, cover art; **SAVE
  TO ALL…** chooses which fields go to every file.
- **Tag → Filename** and **Filename → Tag** with patterns like `%track% - %artist% - %title%` (renames can be undone).
- **MusicBrainz**: a song's or a whole album's tags and cover, the album's tracks matched to your files.
- The renamer's **Tags** menu does all of this for the files in its list; **OPEN IN PR7-L** when PR7-L is installed.

![Tag Editor](docs/screenshots/tag_editor.png)

### Files (0.7.0)

![Files](docs/screenshots/files.png)

- **The file library**: a folder's files (and its subfolders'), filtered by type and name, ticked and sent to the
  renamer.
- **Presets > Manage Presets…** and **View > Files Only** (F11) for the renamer.

### Harvester (0.6.0)

![Harvester](docs/screenshots/harvester.png)

- **Download** videos, playlists or channels with yt-dlp (quality, container, audio only, length and date limits,
  cookies); **SUBSCRIPTIONS** and **PULL NEW** get only what's new.
- **Organize** a folder of videos into Kodi TV show folders: numbered episodes, NFOs with the YouTube description as
  the plot, tvshow.nfo; **MONITOR** does it as videos arrive.
- **Fixes**: titles, genre, plots, prune by length, reset a show's numbering, movie NFOs' stream details and taglines.
- yt-dlp and FFmpeg aren't included: **YT-DLP** downloads yt-dlp for you; FFmpeg is needed for merging and stream
  details.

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
