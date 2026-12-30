# Changelog

## 0.9.9

- **YouTube sign-in as the original Harvester did it** (ported from `paragon_harvester.py`):
  - Every yt-dlp call (downloads, video details, title search, playlists) gets the JavaScript runtime by name and
    path and yt-dlp's challenge solver (`--remote-components ejs:github`), then the cookies; a cookies.txt wins over
    a browser. Title search had no cookies before.
  - The runtime is found as the original did: PR7-H's Deno, deno / node / bun on PATH, then Deno where winget leaves
    it off PATH.
  - **BROWSE** next to COOKIES picks a cookies.txt: the way that works with Chrome and Edge, which lock and encrypt
    their cookies on Windows. The advice after a bot check says so.
  - The original's cookie file, "Cookies from" browser and extra yt-dlp arguments (`~/.pyrenamer_config.json`) are
    taken over once, where PR7-H has none; the log says what came across.

## 0.9.8

- **yt-dlp's messages read properly on Windows.** 0.9.6 asked Python for UTF-8 output through the environment, but
  yt-dlp on Windows picks the console's code page itself, so "you're" still arrived as "you�re". Every yt-dlp run now
  gets `--encoding utf-8`, which yt-dlp obeys.

## 0.9.7

- **The YT-DLP button fetches FFmpeg too.** Without it, yt-dlp can't join YouTube's separate video and audio, so
  downloads fell back to one lower-quality file (often 360p). The button now names everything missing (yt-dlp, Deno,
  FFmpeg) in one question and downloads it into PR7-H's tools folder; FFmpeg is yt-dlp's own build (ffmpeg and
  ffprobe, about 200 MB). Stream details and CAPTURE FRAME use the same copy: the tools folder goes first on PR7-H's
  PATH at start.

## 0.9.6

- **Harvester: YouTube downloads get the JavaScript runtime they need.** yt-dlp now runs YouTube's player code with
  Deno; without it formats go missing and downloads fail ("No supported JavaScript runtime could be found"). The
  YT-DLP button downloads Deno into PR7-H's tools folder along with yt-dlp (or on its own when yt-dlp is already
  there), and yt-dlp finds it there.
- **"Sign in to confirm you're not a bot" says what to do:** choose a browser under COOKIES (Firefox works best on
  Windows; Chrome and Edge lock their cookies) or give a cookies.txt.
- **yt-dlp's messages read correctly** ("you're", not "you�re"): it now writes UTF-8.

## 0.9.5

- **The header shows the PR7-H mark alone**, at the left where the word PARAGON was: PARAGON is off every family
  app's header (the owner's choice). The window's title, the installer and the app's name are unchanged.

## 0.9.4

- **Check for Updates works when GitHub is asked too often.** GitHub answers its update address only 60 times an
  hour per internet connection, and every family app and PR7-U count against the same 60 (PR7-U asks for all of
  them at once), so checks stopped at "GitHub couldn’t be reached (rate limit exceeded)". When GitHub says no, the
  newest release is now read from GitHub's web pages instead (its page, its files list and the notes from its
  CHANGELOG.md), which that limit doesn't cover; after a "rate limit" answer the pages are used straight away until
  GitHub resets. A download whose size the pages don't give is checked against its own length, so a broken one is
  still never run. The same change is in every family app's own updater and in PR7-U.

## 0.9.3

- MUSIC: the album's details are laid out as in MOVIES and TV SHOWS: the cover beside the album's name, artist,
  folder and buttons on the top row, then the **landscape**, then the **fanart** (neither was shown before), then
  the tracks. The wide pictures are the artist's (`landscape.jpg` / `fanart.jpg` in the artist's folder, as Kodi
  keeps them); an album folder with its own wins. Drag the line above the tracks to give the pictures or the tracks
  more room.
- The music library is scanned once more after updating, to find those pictures. Movie and TV libraries keep their
  cache.

## 0.9.2

- TV SHOWS: the details are laid out as in MOVIES: the poster beside the title, plot and ids on the top row, the
  **landscape** under them (it was never shown before), the fanart last; both grow with the window. With an episode
  selected, its own thumb takes the landscape's place (the show's landscape when it has none).
- MOVIES and TV SHOWS: with several selected (Ctrl-click), the details show the one you clicked last, not the first
  in the list.

## 0.9.1

- MOVIES: the selected movie's details are laid out poster first. The poster sits beside the title, rating, plot and
  ids on the top row; the **landscape** picture (it had none before) is under them; the fanart is last. Both wide
  pictures grow with the window.
- The look: PR7-H's own words (menus, buttons, section names, headings, column headings, field labels, the status line)
  are in **Bebas Neue**. Text whose upper and lower case matter stays in Inter: file names, everything you type or
  edit, the rows of every list (names, tag values, the methods' settings), plots and paths. Bebas Neue has capitals
  only, so a change of case would otherwise be invisible.
- The window fits a 1080p screen again with any method selected: a method's settings scroll in the methods panel
  (TV Episode's nine settings made the window taller than the screen).

## 0.9.0

The renamer now has the rest of Advanced Renamer:

- **New Name** (it was Tags and Metadata) builds the whole name from tags:
  - the file: `{original}`, `{ext}`, `{n}` / `{n:3}`, `{folder}`, `{folder2}`, `{size}`;
  - dates, formatted as you like: `{taken:%Y-%m-%d}`, `{modified}`, `{created}`, `{today}`;
  - music and photo tags, as before.
  A tag's value never brings a character Windows refuses ("AC/DC" becomes "AC_DC").
- **Trim**: characters off the start, the end or both; double spaces made single; a longest name.
- **Renumber**: changes a number already in the name: which one (or every one), add or take away, zero padding.
- **List**: new names from a list, one a line, typed in or from a text file.
- **List Replace**: many replacements at once, one "find | replace with" a line (also from a text file).
- **Set Dates**: a file's modified date (and, on Windows, its created date) from the photo's date taken, a date in its
  name (IMG_20240131_142501 ...), its other date, or one you type; shift by minutes for a camera clock that was wrong.
- **Set Attributes**: read-only and hidden (Windows), set or cleared.
- **BATCH MODE**: Rename (as before), **Copy** or **Move**, into an **OUTPUT FOLDER**:
  - The folder can be a pattern with New Name's tags, e.g. `D:\Photos\{taken:%Y}\{taken:%m}` or
    `D:\Music\{artist}\{album}`.
  - Folders are made as needed. A pattern without a drive is inside each file's own folder.
  - A tag a file hasn't got leaves its folder out.
- The list shows where each file goes (PATH) and the date it gets (MODIFIED), in orange, before anything is done.
- Undo (Ctrl+Z) takes all of it back: it puts back moved files, old dates and attributes, and removes the folders the
  batch made. For a copy batch, it deletes the copies, but keeps any copy changed since and says so.
- Copy never changes the originals: dates and attributes go on the copies.

## 0.8.0

- TAGS: PR7-L, the family's Mp3tag-style tag editor, is now a section of PR7-H, with every feature it had:
  - Formats: MP3, FLAC, Ogg, Opus, M4A, WMA, WavPack, APE, MPC, WAV, AIFF, TTA and DSF.
  - Tag panel: `< keep >` / `< blank >`.
  - Covers.
  - MusicBrainz (Ctrl+I), Discogs and Cover Art Archive.
  - Converters: Tag - Filename, Filename - Tag, Text file - Tag and Tag - Tag, plus the Auto-numbering Wizard.
  - Actions and Actions (Quick).
  - Export templates and playlists.
  - The filter (F3) and the file cache.
  - Its menus and keys, which work while TAGS is shown. There, Ctrl+O, Ctrl+R and Del are TAGS' own; elsewhere
    they are the renamer's.
- One tag engine for MUSIC and TAGS (PR7-L's). The MUSIC section now writes tags the way TAGS does:
  - MP3s as ID3v2.3 + ID3v1, as Mp3tag does (v2.4 in TAGS' Options).
  - MusicBrainz ids from ALBUM LOOKUP (album, release group, artists, track, recording) in Picard's names, so
    Picard, Kodi and Plex recognise the album.
  - A changed cover replaces only the front cover, never the back or the booklet.
- One Undo for everything: Ctrl+Z (the UNDO button, Batch > Undo) takes back the last change wherever it was made:
  - a rename batch, a media rename, or a tag save in TAGS or MUSIC;
  - after a restart, the last rename batch.
  Undo Batch is now called Undo.
- MUSIC's Tag Editor and music library have OPEN IN TAGS (it was OPEN IN PR7-L).
- Explorer: "Tag with PR7-H" on folders and music files opens them in TAGS (PR7-L's "PR7-L" item).
  "Rename with PR7-H" stays. Both come with the installer's Explorer task.
- Coming from PR7-L: the first start takes PR7-L's settings, which PR7-L itself keeps:
  - saved Actions, export templates, filter history, ID3 and cover options, columns, and the folders that were open;
  - the Discogs token, which goes into Windows Credential Manager with the TMDB and Fanart.tv keys.
- PR7-L is retired: its last release says so and offers to uninstall itself. PR7-U no longer offers it.

## 0.7.0

- FILES (the original's File Library): a folder's files, with its subfolders' too (SUBFOLDERS), filtered by type
  (all, video, audio, images, documents) and by name; tick them (SELECT ALL / SELECT NONE) and SEND TO RENAMER.
- Presets > Manage Presets… (the original's Preset Manager): every saved preset with its date; LOAD, DELETE.
- View > Files Only (F11), the original's Files pop-out: the renamer's list alone, as wide as the window.
- At startup (once a day), when yt-dlp is installed and a newer one is out, PR7-H offers to update it, as the
  original did. The Harvester's long jobs end with a sound and a message; Subscriptions says when you last pulled.
- Not carried over, on purpose: the original's own file browser (PR7-H uses Windows' file dialogs, which know
  network places and Quick Access) and its /mnt preload (a Linux network-mount cache; on Windows, Explorer's dialogs
  and PR7-H's library caches do that job).
- Every part of the original Paragon Publisher is now in PR7-H.

## 0.6.0

- HARVESTER (the original's, with the organizing of the Paragon Harvester script): download videos, playlists or
  whole channels with yt-dlp (video up to a quality, mkv / mp4, H.264 preferred so every TV plays it; or audio only;
  items, upload date and length limits; cookies from a browser or cookies.txt; extra arguments), with a progress bar.
- SKIP DOWNLOADED keeps a download archive in the source folder; SUBSCRIPTIONS lists channels and playlists, PULL
  NEW downloads only what each has new; RESET ARCHIVE gets a channel's videos again.
- PROCESS ONCE organizes the source folder into Kodi TV show folders: a subfolder is a show ("Show - Title" files
  straight in the folder too); episodes numbered on from each show's counter (a new season after 24),
  "01x03 - Title - Show - Genre - 1080 - 2 - AAC - None" names, episode NFOs whose plot is the video's YouTube
  description (links, promotion and lyrics left out), tvshow.nfo. A new show asks for its summary, genre and channel.
  MATCH PLAYLIST finds each file's video by its title (asking when it isn't sure). MONITOR does it to every video that
  lands in the folder. DOWNLOAD + ORGANIZE does both.
- RESET SHOW (the next file is 01x01), FIX TITLES, FIX GENRE, FIX PLOTS (from YouTube again), PRUNE (episodes
  shorter / longer than a length, ticked to delete), FIX MOVIES (missing stream details and taglines in movie NFOs),
  IMPORT SHOWS (the script's summaries.json).
- YT-DLP downloads yt-dlp into PR7-H's data folder, or updates it.
- Different from the script: show counters live in PR7-H's data folder (the script kept summaries.json wherever it
  was started from); emoji are always left out of NFOs (Kodi's MySQL refuses them); episode NFOs keep the video's
  YouTube id, so FIX PLOTS finds it again.

## 0.5.0

- MUSIC: the music library (a folder per artist, a folder per album; tracks straight in an artist's folder are an
  album too): artists, their albums with covers, the album's tracks with their tags.
- The Tag Editor (the original's): every file one at a time (◀ ▶) or together; title, artist, album, album artist,
  composer, year, track, disc, BPM, mood, conductor, copyright, encoded by, comment; genres and record labels as
  chips; cover art (add, remove, save); SAVE TO ALL… to choose which fields go to every file; REMOVE ALL TAGS.
- Tag → Filename (a batch: Undo Batch takes it back) and Filename → Tag, with a pattern and a preview.
- MusicBrainz: look up a song or an album; the Album Lookup matches the album's tracks to your files and writes every
  track's tags and the cover (and cover.jpg in the folder).
- The renamer's Tags menu opens all of them on the files in its list (Ctrl+T: Tag Editor). With PR7-L installed,
  OPEN IN PR7-L hands it the files.
- Fixed from the original: on MP3s, Comment, BPM, Record Label, Copyright, Conductor, Mood and Encoded By are
  written (they were dropped); APPLY CHANGES TO ALL FILES writes only the fields you changed (the original wrote every
  field, the title too, to every file); a PNG cover stays PNG; renames from tags can't overwrite; RESCAN ALBUM
  updates the library's cache.

## 0.4.0

- TV SHOWS: the TV library, the way tinyMediaManager shows it: shows, seasons and episodes in a tree (episodes with
  NFOs out of how many; NFO, poster, fanart, episode thumbs), from any number of library folders; episodes found in
  "Season 1" folders or not, their numbers from the names (S01E02, 1x02, Season 1 Episode 2, or "Episode 2" in a
  season folder).
- SEARCH & SCRAPE opens the TV Editor (the original's): the show's fields (status, ids incl. TVDB, genres,
  networks, creators), artwork incl. clearart, banner, character art and season posters, and every episode, matched
  to TMDB by season and episode: title, aired, rating, runtime, directors, writers, guest stars, plot; FETCH FROM
  TMDB and CAPTURE FRAME (a thumb from the video, with FFmpeg) per episode. SAVE writes tvshow.nfo, the artwork,
  season posters, and every episode's NFO and thumb at once.
- SCRAPE EPISODES: every episode of the selected scraped shows from TMDB in one go; RENAME (and RENAME EPISODES)
  names them "Show - S01E02 - Title" with their NFOs, thumbs and subtitles. Undo Batch takes it back.
- DOWNLOAD MISSING ART for shows (and season posters).
- Fixed from the original: tvshow.nfo and the show's artwork go in the show's folder (not inside "Season 1"); every
  season is matched at once; an episode's NFO follows it when it's renamed; stream details in episode NFOs have the
  real width, height and duration; a season TMDB hasn't got no longer stops the others.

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
