# Paragon PR7-H: notes for Claude

**Paragon PR7-H** is the owner's batch renamer and media manager: Python (**PySide6**) that **renames the way Advanced
Renamer works** and (stages 2-7) **manages media libraries the way tinyMediaManager works**, in the Paragon family look
(PR7-Z, PR7-W, PR7-L, PR7-F, PR7-E, PR7-R, PR7-P, PR7-M ...). It's the owner's original **Paragon Publisher**
(`paragon_publisher.py`, "PyRenamer – Paragon Edition", CustomTkinter, ~21,700 lines; the owner uploads it when
needed, it isn't in this repo) rebuilt as a family app. **Read `PR7-H PLAN.md`**: the stages agreed with the owner, a
release each. The skeleton (theme, settings, finish, updates, update_ui, family, widgets, installer, CI) is PR7-M's.
Windows 10/11 x64 is the target; it runs on Linux for tests. The owner writes Python; explain the why of changes.

## How it's built

- `pr7h/files.py` (no Qt): `FileItem` (path, is_dir; `stem` / `ext` by `split_name`: folders and ".name" files have
  no extension; `metadata` read lazily: dates, size, music tags by mutagen (`AUDIO_TAGS`, plus `year`, `track`), photo
  EXIF by Pillow (lower-case names incl. the Exif sub-IFD, `width` / `height`)), `scan` (files, folders' contents,
  `recursive`, `include_folders`; natural order), `data_dir` (%APPDATA%\Paragon\PR7-H; **PR7H_DATA** in tests),
  `write_json` (atomic).
- `pr7h/rename.py` (no Qt): the methods (`Method` dataclasses with `KIND`, `TITLE`, `enabled`, `apply_to`
  name|ext|both, `transform(text, Context)`, `summary()`): Replace, Remove, Insert, Case, Number, TVShow, DateTime,
  Metadata, Swap (`METHODS`, `method_from` skips unknown kinds / fields). `new_name` / `preview`, `problems` (empty,
  illegal, trailing dot / space, reserved names, duplicates case-insensitively, a target held outside the batch or by
  a batch file keeping its name). `run(pairs)`: files whose target is held by a batch file (or a case-only change) go
  to `.pr7h-<hex>` first, then everything to its target; never overwrites; a failure puts the file back and is listed.
  `undo(batch)` = run reversed. `History` (<data>\history.json, 50 batches, `last_undoable`), `export_log`, presets
  (<data>\presets\*.json, `{"app","format":1,"name","methods"}`), `from_pyrenamer` converts the script's presets
  (`~/.pyrenamer/presets`, its fixed rule order; Swap -> `only_selected`).
- `pr7h/main_window.py`: Advanced Renamer's layout: toolbar (SmallKeys, SUBFOLDERS / FOLDERS TOO, filter, undo,
  START BATCH), methods panel (list with check boxes, numbered; up / down / remove; PRESETS; `MethodEditor` built
  from `SPEC`), `FileModel` (plain lists, never QStandardItemModel) in `FileTable` (drops). Preview is debounced
  (`schedule`, 120 ms) and only shown files (the filter) are numbered and renamed. `_ask(kind)` for every question
  (tests: `window.answers`). `acts` holds the menu actions.
- Media (stage 2+), no Qt: `scrapers.py` (`TMDB`, `FanartTV`; every request through module-level `fetch`, which
  tests replace with `tests/tmdb_fake.FakeWeb`; failures raise `ScrapeError` with a sentence to show), `nfo.py` (Kodi
  NFOs written line for line as the original's NFOGenerator, tolerant parsing, `find_*`, `probe` = ffprobe,
  `fix_movie_nfos`), `media.py` (`parse_movie` / `parse_episode`, cache in <data>\cache, `scan_movies` /
  `load_movies`, `movie_rename_pairs` (run with `rename.run` + `window.history`, so Undo Batch covers media renames),
  `save_movie`, `pyrenamer_config`), `keys.py` (the user's keys: Credential Manager on Windows, settings elsewhere;
  `keys.STORE`).
- Artwork: `art.py` (no Qt: `choices(media_type, id, kind, source, tmdb, fanart, tvdb_id, season)`, `best`
  (language, no-text, votes / likes), `pick_all`), `artwork_ui.ImageChooser` (`chosen`), `media.download_missing_art`.
  Movie art names: `media.ART_FILES` in a movie's own folder, "<video>-poster.jpg" beside loose videos.
- TV: `tv.py` (no Qt: `show_entry` / `scan_shows` / `load_shows` (cache "tv"), `episode_entry`, `match` (all
  seasons), `fetch_seasons` (skips a season TMDB hasn't got), `save_show` (tvshow.nfo + `SHOW_ART` +
  `season_poster_name` in the show's folder), `save_episode` ("<video>.nfo", "<video>-thumb.jpg"),
  `episode_rename_pairs`, `scrape_episodes` (rename first, NFOs under the new names), `capture_frame`),
  `tv_ui.py` (`TVPage` tree, `TVEditor`).
- Music: `tags.py` (no Qt, mutagen easy keys; `FIELDS`, `read_tags` / `write_tags` (returns fields the format can't
  hold), MP3 comment registered as COMM and mood as TXXX:MOOD so they survive ID3v2.3, covers by kind
  (`read_cover` / `write_cover(None = remove)`), `tags_to_name` / `name_to_tags` / `rename_pairs`), `musicbrainz.py`
  (through `scrapers.fetch`, one request a second for real; `auto_match` = the original's scoring), `music.py`
  (library scan, cache "music"), `music_ui.py` (`TagEditor` (apply-all writes only `dirty` fields),
  `TagFilenameDialog`, `MusicBrainzDialog`, `AlbumLookup`, `MusicPage`). The window's `tag_editor` / `album_lookup` /
  `tag_filename` (Tags menu on `renamer_audio()`), `record_batch` for every media rename.
- Harvester: `harvester.py` (no Qt; ported from ARYEZ/paragon-Harvester's `video_organizer_enhanced.py`: `parse_name`,
  `process_file` / `run_harvest` (counters in <data>\harvester\summaries.json, 24 a season), `run_monitor` (polling),
  `episode_nfo` (keeps the YouTube id), `extended_name`; yt-dlp through module-level `RUN` / `POPEN` / `ytdlp()`,
  which tests replace (`tests/test_harvester.FakeYtdlp`); `download_urls` logs "[PHPROGRESS] n%"; fixes
  `retitle_*`, `refetch_plots_in_folder`, `find_episodes_by_duration`), `harvester_ui.py` (`HarvesterPage`: work on a
  thread, `_Bridge` brings log lines and questions (`NewShowDialog`, confirm) to the GUI thread; subscriptions in
  settings `harvester_subscriptions`; archive `<source>\.paragon_archive.txt`).
- Files: `library.py` (no Qt: `TYPES`, `scan_library`, `shown`), `library_ui.FilesPage` (section "files", ticks in
  `FileListModel.ticked`, SEND TO RENAMER = `window.open_paths`). The window's `manage_presets`, `set_files_only`
  (F11, hides `methods_panel`). `harvester_ui.startup_ytdlp_check` (from `app.py`, like `update_ui.start`: never in
  tests).
- Media, Qt: `work.run(fn, done, failed, owner)` (thread pool, answers on the GUI thread), `media_ui.py` (`Picture`,
  `GenreChips`, `TagChips`, `FoldersDialog`, `MediaSettings`, library folders / custom genres in settings),
  `movies_ui.py` (`MoviesPage`, `MovieEditor`). The window's sections (`SECTIONS`, `show_section`, a QStackedWidget):
  the renamer is page "renamer". Dialogs go through `_ask("dialog", dlg)` (also `_ask("choose", title, label, items)`, `_ask("json_file", title)`) (tests drive them in `window.answers`).
- `pr7h/app.py`: one window per user (QLocalSocket hand-off with a list of paths; Explorer starts one process per
  selected file, so a launch that can't `listen` hands over too), `--register` / `--unregister` (shell.py: "Rename
  with PR7-H" for `*`, `Directory`, `Directory\Background`, HKCU), `--selftest FOLDER OUT.json` (rename + undo
  offscreen; CI runs the installed exe).
- `tools/sample_files.py`: real test files: `mp3` (silent MPEG frames by hand + EasyID3 tags), `jpeg` (EXIF with
  DateTimeOriginal). Tests rename real files in temp folders.
- Installer `installer/pr7h.iss` (per user, AppId **{3FA27636-2A77-4815-B2CF-00BABAAF7502}** permanent, task
  `explorer`); CI installs, `tools/verify_install.py installed` runs the selftest and checks the Explorer menu.
- Updates: `updates.py` / `update_ui.py` (the family's, in step with every app), `family.py` (all AppIds; PR7-H's
  added here; the siblings' copies and PR7-U's catalog don't know PR7-H yet: other repos).
- `finish.py`: the family's OBSIDIAN / AURORA, shared through HKCU\Software\Paragon\Family (PARAGON_FAMILY_FILE in
  tests). Same file in every family app.

## The look (family rules)

- Theme is PR7-M's (`theme.py` + `main_window.stylesheet` additions: the methods list, START BATCH in the family
  gradient). Colours: the family's only (hues ~318 -> 0 -> 42 deg, pearl and onyx greys); new names in LED orange,
  problems in meter red; Inter; labels UPPER CASE; file names keep case.
- The PR7-H mark: PR7 `Logo.cpp` geometry plus an H (`widgets.H_SHAPE`, bar at 0.4-0.6 clear of the speed cuts);
  icon by `tools/make_icon.py`, wizard art by `tools/make_installer_art.py`. Check visuals with
  `QT_SCALE_FACTOR=2 python tools/screenshots.py OUT`.

## Rules

- Behaviour questions: renaming does what Advanced Renamer does; media management what tinyMediaManager does; where
  the original Paragon Publisher did something its own way the owner relies on (Swap on selected files, Title Case
  keeping "it's"), keep it.
- Tests: `python -m pytest` (offscreen). Never the real settings (conftest), data folder (PR7H_DATA), home folder
  (`Path.home` is patched) or, outside CI, the registry.
- The user manual `docs/manual/index.html` (family colours, Inter, screenshots as WebP in `docs/manual/img`; also
  published as the owner's claude.ai artifact "PR7-H User Manual") describes every feature: change it with the feature.
- Releases: bump `__version__` in `pr7h/__init__.py` and add a `## x.y.z` section to CHANGELOG.md. **CI publishes a
  new version only from `main`** (other branches build the installer as an artifact): a deliberate difference from
  the siblings, so nothing is released before the owner has tried it. Run workflow / `v*` tags still work.
