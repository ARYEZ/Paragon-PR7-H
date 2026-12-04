# PR7-H plan

PR7-H is the original **Paragon Publisher** (`paragon_publisher.py`, "PyRenamer – Paragon Edition", CustomTkinter)
rebuilt as a Paragon family app: Python + PySide6, the family look, installer, updates, tests. Everything the script
does comes across, a stage at a time, each stage a release (the way the PR7 siblings were built).

Two reference programs, one for each half (the owner's choice):

- **Advanced Renamer** for renaming: a list of renaming methods, a live preview, START BATCH, undo.
- **tinyMediaManager** for the media side: libraries of movies and TV shows, scraping from TMDB, Kodi NFOs, artwork.

| Stage | Version | What | From the script |
|---|---|---|---|
| **1** | **0.1.0** | **The renamer**: its own family app, Advanced Renamer's layout, every rename rule as a method, presets (and the old PyRenamer presets), undo after a restart, Explorer's "Rename with PR7-H" | `RenameRule` classes, `FileItem`, `UndoManager`, presets, export log, drag and drop |
| **2** | **0.2.0** | **Movies** (done): movie library folders, title / year from file names, TMDB search and scrape, Kodi `movie.nfo`, the movie renamer (`{title} ({year})`), the movie editor | `TMDBAPI`, `NFOGenerator` / `NFOParser` (movies), `MediaFileParser`, `MovieScraperDialog`, `MovieLibraryDialog`, `MovieEditorDialog`, `LibraryCache` |
| **3** | **0.3.0** | **Artwork** (done): posters, fanart, logos, clearart, banners from TMDB and Fanart.tv; the image chooser | `FanartTVAPI`, `ImageChooserDialog` |
| **4** | **0.4.0** | **TV shows** (done): TV library, TMDB TV scrape, `tvshow.nfo` and episode NFOs, season art, episode renaming from the scrape, the TV editor | `TVScraperDialog`, `TVLibraryDialog`, `TVEditorDialog`, TV parts of `NFOGenerator` |
| **5** | **0.5.0** | **Music** (done): tag editor panel, tag <-> filename, cover art, MusicBrainz album lookup, music library | `TagManager`, `MusicBrainzAPI`, `TagEditorPanel` / `TagEditorDialog`, `TagFilenameDialog`, `MusicBrainzDialog`, `MusicBrainzAlbumLookup`, `MusicLibraryDialog` |
| **6** | **0.6.0** | **Harvester** (done): download with yt-dlp, organize a folder of videos into Kodi show folders with NFOs, monitor a folder, subscriptions, yt-dlp updates | `HarvesterDialog`, `NewShowDialog`, `SubscriptionsDialog`; `paragon_harvester.py` wasn't available: PR7-H's `harvester.py` ports `video_organizer_enhanced.py` (repo `ARYEZ/paragon-Harvester`) and adds the download API the window called |
| **7** | **0.7.0** | **The rest** (done): file library, the Preset Manager, Files Only (the pop-out), the yt-dlp startup check; the custom file browser and the /mnt preload are left out on purpose (Windows' own dialogs do their job) | `FileLibraryDialog`, NFS preload |
| **8** | **0.8.0** | **PR7-L joins** (done): PR7-L's Mp3tag-style editor as the TAGS section (its menus and keys there), one tag engine for MUSIC and TAGS, one Undo (Ctrl+Z) for renames and tag saves, PR7-L's settings migrated, Explorer's "Tag with PR7-H"; PR7-L retired (a farewell release that offers to uninstall it, PR7-U stops offering it) | the whole of `ARYEZ/paragon-pr7-l` (`pr7l/` -> `pr7h/tagger/`) |
| **9** | **0.9.0** | **The rest of Advanced Renamer** (done): New Name (the whole name from tags, dates, folders, counters), Trim, Renumber, List, List Replace, Set Dates (Timestamp), Set Attributes, and the Copy / Move batch modes with an output folder pattern; Undo covers all of it | Advanced Renamer's own methods and batch modes (the script had Metadata and Rename only) |

Afterwards: PR7-H joins PR7-U's catalog and every family app's `family.py` (those are other repositories: a change in
each, with the owner's go-ahead).

## Open questions for later stages

- **API keys** (stage 2-3): the script asks the user for their own TMDB and Fanart.tv keys. Keep that (keys in Windows
  Credential Manager), never ship a key in the program. Done in 0.2.0 (`keys.py`).
- **Music overlap** (stage 5): PR7-L is the family's Mp3tag. Decided by "carry over everything in the script": the
  whole tag editor came across, and OPEN IN PR7-L handed the files to PR7-L. Stage 8 (the owner's choice) took the
  rest of PR7-L in as the TAGS section and retired PR7-L, so the family has one tag editor.
