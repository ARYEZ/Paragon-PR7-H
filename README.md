# Paragon PR7-H

The Paragon family's batch renamer and media manager: it renames the way **Advanced Renamer** does and manages
movie, TV and music libraries the way **tinyMediaManager** does, edits tags the way **Mp3tag** does (it took in
PR7-L in 0.8.0), in the family look (PR7-Z, PR7-W, PR7-F, PR7-E, PR7-M ...). Python and PySide6. It's the original Paragon Publisher (PyRenamer) rebuilt as a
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
  Time** (modified, created, photo taken, today), **New Name** (the whole name from tags: `{track:2} {artist} -
  {title}`, `{taken:%Y-%m-%d}`, `{folder}`, `{n:3}`, photo EXIF), **Trim**, **Renumber** (a number already in the
  name), **List** (names from a list or a text file), **List Replace** (many "find | replace" at once), **Swap**
  ("Artist - Title" to "Title - Artist"), **Set Dates** (modified / created date from the photo's date taken, a date in
  the name, or one you type) and **Set Attributes** (read-only, hidden).
- **Batch mode**: rename in place, or **Copy** / **Move** into an output folder that can be a pattern
  (`D:\Photos\{taken:%Y}\{taken:%m}`, `D:\Music\{artist}\{album}`); folders are made as needed.
- **Live preview**: the new names, folders and dates as you type, orange where they change; the **PROBLEM** column says why a name won't
  work (empty, characters Windows refuses, two files getting the same name, a file already there). Nothing is renamed
  while there's a problem.
- **START BATCH** renames safely: swaps and chains work (a -> b while b -> a), nothing is ever overwritten, a file that
  fails stays as it was and the others carry on.
- **Undo** (Ctrl+Z) puts back names, folders, dates and attributes and deletes a copy batch's copies, even after
  closing and opening PR7-H again; **Export Log** (TXT, CSV, JSON).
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
- The renamer's **Tags** menu does all of this for the files in its list; **OPEN IN TAGS** hands them to TAGS.

![Tag Editor](docs/screenshots/tag_editor.png)

### Tags (0.8.0, formerly PR7-L)

![Tags](docs/screenshots/tags.png)

PR7-L, the family's Mp3tag-style editor, is a section of PR7-H now (PR7-L itself is retired).

- **Every common format**: MP3, FLAC, Ogg Vorbis, Opus, M4A/MP4, WMA, WavPack, Monkey's Audio, Musepack, WAV, AIFF,
  TTA, DSF. Only the tag is rewritten, never the audio.
- **Tag panel** and **cover**: `< keep >` where the selected files differ, `< blank >` removes a field, several
  values separated by `\\`; Ctrl+S saves, Ctrl+R removes tags, Ctrl+C / Ctrl+V copy and paste a tag, Alt+T shows
  every field. Add, extract, resize or remove covers, or drop an image on one.
- **MusicBrainz** (Ctrl+I), **Discogs** (your free token, kept in Credential Manager) and the **Cover Art Archive**.
- **Convert**: Tag - Filename (Alt+1), Filename - Tag (Alt+2), Text file - Tag (Alt+3), Tag - Tag (Alt+5) with
  Mp3tag's format strings; the Auto-numbering Wizard (Ctrl+K).
- **Actions** (Alt+6, Quick Alt+7): saved groups of replace, regular expression, case, format, remove, guess,
  split / merge and cover steps.
- **Export** (Ctrl+E) with templates, **playlists** (Ctrl+L), the **filter** (F3: `artist HAS beatles AND %year%
  LESS 1970`), a file cache for big libraries; the folders that were open come back.
- TAGS' menus and keys work while TAGS is shown, as they did in PR7-L.
- Explorer's **Tag with PR7-H** on folders and music files opens them here.
- Coming from PR7-L: the first start brings its settings over (Actions, export templates, options, the open folders,
  the Discogs token).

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

### One Undo

**Ctrl+Z** (the UNDO button, Batch > Undo) takes back the last thing done anywhere: a rename batch, a movie or episode
rename, a tag save in TAGS or MUSIC. After a restart it still undoes the last rename batch.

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
