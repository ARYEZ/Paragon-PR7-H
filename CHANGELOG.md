# Changelog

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
