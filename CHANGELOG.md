# Changelog

## 0.3.0

- Artwork: click any picture in the Movie Editor to choose another from everything TMDB or Fanart.tv has (the
  original's image chooser): a grid of small copies with their size and language, or Fanart.tv's likes.
- Clearart, banner and disc art (Fanart.tv) beside poster, fanart, landscape and logo. Scraping picks each one by
  itself the way tinyMediaManager does: your language first, then pictures without text, then the best voted.
- DOWNLOAD MISSING ART: for the selected scraped movies, every kind of artwork they haven't got yet (what's there is
  kept).
- Fixed from the original: a picture chosen from Fanart.tv downloads (it used to be sent to TMDB's address).

## 0.2.0

- MOVIES: the movie library the way tinyMediaManager shows it, from any number of library folders (a folder per
  movie, collections inside folders, or the movies' files side by side): title, year, and whether each has an NFO,
  poster, fanart, logo; filter (title, year, genre), "No NFO / No poster / No fanart", sort by name, date added, year
  or rating; the selected movie's fanart, poster, plot and ids. The last scan is kept: UPDATE SOURCES looks again.
- SEARCH & SCRAPE opens the Movie Editor: TMDB search (by itself for a movie without an NFO), every field (title,
  original and sort title, set, tagline, dates, runtime, certification, director, writers, ids, trailer, plot,
  genres, studios, countries, tags), stream details from ffprobe when FFmpeg is installed, poster / fanart /
  landscape / logo from TMDB. SAVE writes the Kodi NFO (the original program's, line for line) and the artwork.
- Fixed from the original: edits to the ids, sort title, set, writer and trailer are saved; the library shows a save
  straight away; two movies in one folder no longer overwrite each other's poster ("Movie-poster.jpg").
- RENAME gives movies the name "Title (Year)": the video, the files named after it, and its folder. Undo Batch
  (Ctrl+Z) takes it back, like any batch.
- File > Media Settings: your own TMDB and Fanart.tv API keys (kept in Windows Credential Manager), the movie, TV and
  music library folders, and Import PyRenamer Settings (the original program's keys, folders and genres).

## 0.1.0

- First version: the batch renamer of the original Paragon Publisher (PyRenamer), rebuilt as a Paragon family app
  that works the way Advanced Renamer works.
- Renaming methods in a list: Replace, Remove, Insert, New Case, Add Number, TV Episode, Date and Time, Tags and
  Metadata, Swap; any number of each, in any order, on or off, applied to the name, the extension or both.
- Live preview with a PROBLEM column; nothing is renamed while a new name has a problem.
- START BATCH: swaps and chains work, nothing is overwritten, failures are listed and leave their files as they were.
- Undo Batch, kept after a restart; Export Log as TXT, CSV or JSON.
- Add files and folders (subfolders, folders too), drag and drop, filter, sort.
- Presets, and Import PyRenamer Presets for the original program's.
- "Rename with PR7-H" on Explorer's right-click menu (an installer option), one window for every file opened.
- OBSIDIAN and AURORA, Check for Updates, the family installer (PR7-U) offered when it's installed.
