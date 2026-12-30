# Paragon PR7-H: notes for Claude

**Paragon PR7-H** is the owner's batch renamer and media manager: Python (**PySide6**) that **renames the way Advanced
Renamer works** and (stages 2-7) **manages media libraries the way tinyMediaManager works**, and (stage 8, PR7-L taken in, PR7-L retired) **edits
tags the way Mp3tag works**, in the Paragon family look
(PR7-Z, PR7-W, PR7-F, PR7-E, PR7-R, PR7-P, PR7-M ...). It's the owner's original **Paragon Publisher**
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
  Metadata (TITLE "New Name": `expand` / `tag_value`, `{tag:arg}` patterns), Trim, Renumber, ListNames ("list"),
  ListReplace, Swap, and the `FILE_METHODS` Timestamp ("Set Dates") / Attributes (they change the file, not the name)
  (`METHODS`, `method_from` skips unknown kinds / fields). Stage 9: `plan(items, methods, mode, folder)` -> `Step`s
  (target, times, attrs; `MODES` rename / copy / move, `target_folder` expands the output pattern), `check(steps,
  mode)`, `execute(steps, mode)` -> `Batch` (mode, copied, made_dirs, changed = old dates / attributes); Copy never
  touches an original. `new_name` / `preview`, `problems` (empty,
  illegal, trailing dot / space, reserved names, duplicates case-insensitively, a target held outside the batch or by
  a batch file keeping its name). `run(pairs)`: files whose target is held by a batch file (or a case-only change) go
  to `.pr7h-<hex>` first, then everything to its target; never overwrites; a failure puts the file back and is listed.
  `undo(batch)` = dates / attributes back, run reversed (a copy batch deletes copies unchanged since), made folders
  removed. `History` (<data>\history.json, 50 batches, `last_undoable`), `export_log`, presets
  (<data>\presets\*.json, `{"app","format":1,"name","methods"}`), `from_pyrenamer` converts the script's presets
  (`~/.pyrenamer/presets`, its fixed rule order; Swap -> `only_selected`).
- `pr7h/main_window.py`: Advanced Renamer's layout: toolbar (SmallKeys, SUBFOLDERS / FOLDERS TOO, filter, undo,
  START BATCH; the BATCH MODE / OUTPUT FOLDER row, settings "batch_mode" / "output_folder"), methods panel (list with check boxes, numbered; up / down / remove; PRESETS; `MethodEditor` built
  from `SPEC`), `FileModel` (plain lists, never QStandardItemModel) in `FileTable` (drops). Preview is debounced
  (`schedule`, 120 ms) and only shown files (the filter) are numbered and renamed. `_ask(kind)` for every question
  (tests: `window.answers`). `acts` holds the menu actions.
- Media (stage 2+), no Qt: `scrapers.py` (`TMDB`, `FanartTV`; every request through module-level `fetch`, which
  tests replace with `tests/tmdb_fake.FakeWeb`; failures raise `ScrapeError` with a sentence to show), `nfo.py` (Kodi
  NFOs written line for line as the original's NFOGenerator, tolerant parsing, `find_*`, `probe` = ffprobe,
  `fix_movie_nfos`), `media.py` (`parse_movie` / `parse_episode`, cache in <data>\cache, `scan_movies` /
  `load_movies`, `movie_rename_pairs` (run with `rename.run` + `window.history`, so Undo covers media renames),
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
- Music: `tags.py` (no Qt; since 0.8 an adapter on the one engine `tagger/tags.py`: easy names <-> the engine's
  (`ENGINE_NAME`, `ALSO_READ`, `MULTI_VALUED`); `FIELDS` incl. Picard's `musicbrainz_*` ids, `read_tags` /
  `write_tags(path, values, snaps)` (returns fields the format can't hold), `remove_all_tags`, `read_cover` /
  `write_cover(None = remove; replaces only the front cover)`; options (ID3v2.3 + v1 by default) from TAGS'
  settings; `tags_to_name` / `name_to_tags` / `rename_pairs`), `musicbrainz.py` (through `scrapers.fetch`, one
  request a second for real; `auto_match` = the original's scoring; `release_tracks` gives each track its `ids`),
  `music.py` (library scan, cache "music"), `music_ui.py` (`TagEditor` (apply-all writes only `dirty` fields),
  `TagFilenameDialog`, `MusicBrainzDialog`, `AlbumLookup`, `MusicPage`; OPEN IN TAGS = `window.open_tags`). The
  window's `tag_editor` / `album_lookup` / `tag_filename` (Tags menu on `renamer_audio()`), `record_batch` for every
  media rename, `record_tag_step(snaps)` for every tag write.
- TAGS (stage 8, PR7-L moved in whole): `pr7h/tagger/` = PR7-L's `pr7l/` (tags engine (mutagen, every format, ID3
  v2.3 + v1, Snapshots), musicbrainz, discogs, script (Mp3tag format strings), convert, actions, export, filter,
  cache (<data>\cache\tags.sqlite), dialogs ...); its MainWindow is `page.TagsPage(window)` with an embedded menu
  bar. `tagger/settings.py` keeps its keys in the group "tagger/" of PR7-H's settings; `migrate_from_pr7l` (once)
  copies HKCU\Software\Paragon\PR7-L, the Discogs token into `keys` ("discogs"). Its menu actions are
  `WidgetWithChildrenShortcut`; the window's actions with the same keys (`page.WINDOW_KEYS_TAKEN`) are disabled while
  TAGS shows (`_window_keys`). Section hooks the window calls: `activate`, `open_paths`, `tags_changed`,
  `files_moved`, `shutdown`, `restyle`. TAGS' questions go through `window._ask` ("save_tags", "discogs_token" ...);
  tests use `conftest.open_tags(paths)`.
- One Undo: `window.undo()` (Ctrl+Z, UNDO, Batch > Undo) takes the newest of `undo_order` ("batch" = a
  `history` batch, "tags" = `tag_steps`: engine Snapshots or `tagger.convert.Rename` records); with nothing this
  session, the last undoable history batch. After a change, `files_changed` / `files_moved` tell the other sections
  (`*_elsewhere(source, ...)` skips the one that did it).
- Harvester: `harvester.py` (no Qt; ported from ARYEZ/paragon-Harvester's `video_organizer_enhanced.py`: `parse_name`,
  `process_file` / `run_harvest` (counters in <data>\harvester\summaries.json, 24 a season), `run_monitor` (polling),
  `episode_nfo` (keeps the YouTube id), `extended_name`; yt-dlp through module-level `RUN` / `POPEN` / `ytdlp()` (with `tool_env()`: the tools folder first on PATH for
  Deno and FFmpeg (`deno()`, `ffmpeg()`, `get_deno`, `get_ffmpeg` = yt-dlp's FFmpeg build, `missing_tools`,
  `get_tools` = the YT-DLP button; `js_runtime()` and `_cookie_args` (runtime + `ejs:github` + cookies, file over
  browser) on every YouTube call, as `paragon_harvester._ytdlp_extractor_args`; `harvester_ui.import_old_settings`; `tools_on_path()` at start so ffprobe / CAPTURE FRAME use them), UTF-8 output),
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
- `pr7h/app.py`: one window per user (QLocalSocket hand-off of `{"paths", "section"}`; Explorer starts one process
  per selected file, so a launch that can't `listen` hands over too; `--tags` = section "tags" = `window.open_tags`),
  `--register` / `--unregister` (shell.py: "Rename with PR7-H" for `*`, `Directory`, `Directory\Background`; "Tag
  with PR7-H" (`--tags`) for `Directory` and every engine audio extension under SystemFileAssociations; HKCU), `--selftest FOLDER OUT.json` (rename + undo
  offscreen; CI runs the installed exe).
- `tools/sample_files.py`: real test files: `mp3` (silent MPEG frames by hand + EasyID3 tags), `jpeg` (EXIF with
  DateTimeOriginal). Tests rename real files in temp folders.
- Installer `installer/pr7h.iss` (per user, AppId **{3FA27636-2A77-4815-B2CF-00BABAAF7502}** permanent, task
  `explorer`); CI installs, `tools/verify_install.py installed` runs the selftest and checks the Explorer menu.
- Updates: `updates.py` / `update_ui.py` (the family's, in step with every app; `find_latest` = the API, then
  `from_web` (latest-release page, `expanded_assets`, the tag's CHANGELOG.md) when it refuses: its 60 an hour), `family.py` (all AppIds; PR7-H's
  added here; PR7-U's catalog has had PR7-H since PR7-U 0.16.0, and PR7-L's `family.py` has it; other siblings: their repos).
- `finish.py`: the family's OBSIDIAN / AURORA, shared through HKCU\Software\Paragon\Family (PARAGON_FAMILY_FILE in
  tests). Same file in every family app.

## The look (family rules)

- Theme is PR7-M's (`theme.py` + `main_window.stylesheet` additions: the methods list, START BATCH in the family
  gradient). Colours: the family's only (hues ~318 -> 0 -> 42 deg, pearl and onyx greys); new names in LED orange,
  problems in meter red; labels UPPER CASE; file names keep case. Fonts (the owner's choice, 0.9.1, PR7-H only):
  **Bebas Neue** for the app's own words, **Inter** where case means something (file names, inputs, every item
  view's rows, labels with property content="true": plots, paths); `main_window.font_rules` after `theme.stylesheet`
  (theme.py stays the family's), painted text in `widgets.Header` / `tagger.widgets` too. Bebas has one weight:
  no font-weight 600/700 on it.
- The PR7-H mark: PR7 `Logo.cpp` geometry plus an H (`widgets.H_SHAPE`, bar at 0.4-0.6 clear of the speed cuts);
  icon by `tools/make_icon.py`, wizard art by `tools/make_installer_art.py`. Check visuals with
  `QT_SCALE_FACTOR=2 python tools/screenshots.py OUT`.

## Rules

- Behaviour questions: renaming does what Advanced Renamer does; media management what tinyMediaManager does; TAGS
  what Mp3tag does (and PR7-L did); where
  the original Paragon Publisher did something its own way the owner relies on (Swap on selected files, Title Case
  keeping "it's"), keep it.
- Tests: `python -m pytest` (offscreen). Never the real settings (conftest), data folder (PR7H_DATA), home folder
  (`Path.home` is patched) or, outside CI, the registry.
- The user manual `docs/manual/index.html` (family colours, Inter, screenshots as WebP in `docs/manual/img`; also
  published as the owner's claude.ai artifact "PR7-H User Manual") describes every feature: change it with the feature.
- Releases: bump `__version__` in `pr7h/__init__.py` and add a `## x.y.z` section to CHANGELOG.md. **CI publishes a
  new version only from `main`** (other branches build the installer as an artifact): a deliberate difference from
  the siblings, so nothing is released before the owner has tried it. Run workflow / `v*` tags still work.
