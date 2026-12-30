"""Stage 6: the Harvester (organizing real files in temp folders; yt-dlp and ffprobe are fakes)."""

import json
import os
import sys
import subprocess
import types

import pytest

from pr7h import harvester

META = {"id": "abcdefghijk", "title": "Ignition (Official Video)", "upload_date": "20240301",
        "description": "The first single from Night Drive.\nhttps://merch.example\nSubscribe for more!"}
INFO = {"video": {"codec": "h264", "width": 1920, "height": 1080, "aspect": 1.778, "duration_seconds": 200,
                  "scantype": "progressive"}, "audio": {"codec": "aac", "channels": 2}}


class FakeYtdlp:
    """yt-dlp's answers: --dump-json, --get-id, --flat-playlist, --version; Popen for downloads."""

    def __init__(self):
        self.calls = []
        self.playlist = [("abcdefghijk", "Ignition (Official Video)"), ("zyxwvutsrqp", "Something Else")]

    def run(self, cmd, **kw):
        self.calls.append(cmd)
        out = ""
        if "--dump-json" in cmd:
            out = json.dumps(dict(META, id=cmd[-1].split("=")[-1]))
        elif "--get-id" in cmd:
            out = "abcdefghijk\n"
        elif "--flat-playlist" in cmd:
            out = "".join(f"{i}\t{t}\n" for i, t in self.playlist)
        elif "--version" in cmd:
            out = "2026.11.01\n"
        return subprocess.CompletedProcess(cmd, 0, out, "")

    def popen(self, cmd, **kw):
        self.calls.append(cmd)
        src = os.path.dirname(cmd[cmd.index("-o") + 1])
        lines = ["[youtube] abcdefghijk: Downloading webpage", "[download]  10.0% of 5MiB",
                 "[download] 100% of 5MiB in 00:01", '[Merger] Merging formats into "x.mkv"',
                 "ERROR: [youtube] zyxwvutsrqp: Video unavailable"]
        open(os.path.join(src, "Signals - Ignition [abcdefghijk].mkv"), "wb").write(b"video")
        return types.SimpleNamespace(stdout=iter(l + "\n" for l in lines), wait=lambda: 0, terminate=lambda: None)


@pytest.fixture
def yt(monkeypatch):
    fake = FakeYtdlp()
    monkeypatch.setattr(harvester, "ytdlp", lambda: "yt-dlp")
    monkeypatch.setattr(harvester, "RUN", fake.run)
    monkeypatch.setattr(harvester, "POPEN", fake.popen)
    monkeypatch.setattr(harvester, "stream_info", lambda v, run=None: INFO)
    harvester.set_logger(lambda _t: None)
    return fake


def _probe(_v):
    return INFO


def test_text_rules():
    assert harvester.clean_episode_title("Ignition (Official Video) [4K] ft. Someone") == "Ignition"
    assert harvester.clean_episode_title("Song by Band - official video") == "Song"
    assert harvester.strip_4byte_chars("Hi 😀 there") == "Hi  there"
    d = harvester.clean_description("Great song about driving.\nhttps://x.y\nSubscribe now\nmore text", "T", "C")
    assert d == "Great song about driving."
    assert harvester.clean_description("", "T", "C") == "T from C"
    assert harvester.build_channel_search_url("@band", "a b") == "https://www.youtube.com/@band/search?query=a%20b"
    assert harvester.build_channel_search_url("https://www.youtube.com/@band/videos", "x").endswith("@band/search?query=x")
    assert harvester.extract_video_id("Show - T [abcdefghijk].mkv") == "abcdefghijk"
    assert harvester.extended_name(1, 3, "Ignition", "Signals", "Music", INFO) == \
        "01x03 - Ignition - Signals - Music - 1080 - 2 - AAC - None"


def test_organize_numbers_names_and_nfos(tmp_path, yt):
    src, dst = tmp_path / "in", tmp_path / "tv"
    (src / "Signals").mkdir(parents=True)
    dst.mkdir()
    (src / "Signals" / "Ignition (Official Video) [abcdefghijk].mkv").write_bytes(b"1")
    (src / "Signals" / "Long Road.mp4").write_bytes(b"2")
    (src / "Other Band - First Song.mkv").write_bytes(b"3")
    asked = []

    def new_show(key, name, suggested, genre):
        asked.append(key)
        return {"summary": f"About {key}.", "genre": "Rock", "channel": "@" + key.replace(" ", "")}

    n = harvester.run_harvest(str(src), str(dst), "Music", new_show_cb=new_show, prober=_probe)
    assert n == 3
    assert asked == ["Other Band", "Signals"]
    sig = sorted(os.listdir(dst / "Signals"))
    assert "tvshow.nfo" in sig
    assert "01x01 - Ignition - Signals - Rock - 1080 - 2 - AAC - None.mkv" in sig
    assert "01x02 - Long Road - Signals - Rock - 1080 - 2 - AAC - None.mp4" in sig
    ep = (dst / "Signals" / "01x01 - Ignition - Signals - Rock - 1080 - 2 - AAC - None.nfo").read_text("utf-8")
    assert "<plot>The first single from Night Drive.</plot>" in ep
    assert "<aired>2024-03-01</aired>" in ep and "<season>1</season>" in ep and "<episode>1</episode>" in ep
    assert '<uniqueid type="youtube" default="true">abcdefghijk</uniqueid>' in ep
    assert "<plot>About Signals.</plot>" in (dst / "Signals" / "tvshow.nfo").read_text("utf-8")
    data = harvester.load_show_data()
    assert data["Signals"]["episode"] == 2 and data["Signals"]["channel"] == "@Signals"
    assert not list(src.rglob("*.mkv"))

    # the next run continues the counter; a reset starts it over
    (src / "Signals" / "Lights.mkv").write_bytes(b"4")
    harvester.run_harvest(str(src), str(dst), "Music", prober=_probe)
    assert any(f.startswith("01x03 - Lights") for f in os.listdir(dst / "Signals"))
    ok, _msg = harvester.reset_show_counter("Signals")
    assert ok and harvester.load_show_data()["Signals"]["episode"] == 0


def test_season_rollover(tmp_path, yt):
    harvester.save_show_data({"Band": {"season": 1, "episode": 24, "genre": "Music", "summary": "s"}})
    src, dst = tmp_path / "in", tmp_path / "tv"
    (src / "Band").mkdir(parents=True)
    dst.mkdir()
    (src / "Band" / "Next.mkv").write_bytes(b"x")
    harvester.run_harvest(str(src), str(dst), prober=_probe)
    assert any(f.startswith("02x01 - Next") for f in os.listdir(dst / "Band"))


def test_playlist_match_asks_when_unsure(tmp_path, yt):
    entries = [{"id": "abcdefghijk", "title": "Ignition (Official Video)"}, {"id": "zzzzzzzzzzz", "title": "Other"}]
    assert harvester.match_in_playlist("Ignition", entries) == "abcdefghijk"
    asked = []
    assert harvester.match_in_playlist("Ignitions Live", entries,
                                       lambda f, t, s: asked.append(t) or False) is None
    assert asked == ["Ignition (Official Video)"]


def test_download_args_and_progress(tmp_path, yt):
    lines = []
    harvester.set_logger(lines.append)
    ok, fail = harvester.download_urls(["https://youtu.be/x"], str(tmp_path / "dl"), resolution="1080",
                                       archive_file=str(tmp_path / "a.txt"), min_duration=60, date_after="20240101")
    assert (ok, fail) == (1, 1)
    assert "[PHPROGRESS] 10.0%" in lines
    cmd = yt.calls[-1]
    assert "--download-archive" in cmd and "--no-playlist" in cmd and "--match-filter" in cmd
    assert any("height<=1080" in a for a in cmd) and cmd[-1] == "https://youtu.be/x"
    audio = harvester.ytdlp_args(["u"], "s", audio_only=True, audio_format="flac", cookies_from_browser="firefox")
    assert ["-x", "--audio-format", "flac"] == audio[audio.index("-x"):audio.index("-x") + 3]
    assert "--cookies-from-browser" in audio


def test_reset_archive(tmp_path, yt):
    a = tmp_path / ".paragon_archive.txt"
    a.write_text("youtube abcdefghijk\nyoutube keepkeepkee\n")
    assert harvester.reset_channel_archive(str(a), "https://youtube.com/@x") == 1
    assert a.read_text() == "youtube keepkeepkee\n"


def _episode(folder, name, genre="Music", seconds=200, plot="old"):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.mkv").write_bytes(b"v")
    (folder / f"{name}.nfo").write_text(
        f"<episodedetails>\n    <title>x</title>\n    <plot>{plot} 😀</plot>\n    <genre>{genre}</genre>\n"
        f"    <file>{name}.mkv</file>\n    <durationinseconds>{seconds}</durationinseconds>\n</episodedetails>",
        "utf-8")


def test_fix_titles_genre_plots_prune(tmp_path, yt):
    show = tmp_path / "tv" / "Signals"
    _episode(show, "01x01 - Ignition (Official Video) - Signals - Music - 1080 - 2 - AAC - None")
    _episode(show, "01x02 - Short Clip - Signals - Music - 1080 - 2 - AAC - None", seconds=20)
    (show / "tvshow.nfo").write_text("<tvshow><genre>Music</genre></tvshow>", "utf-8")
    root = str(tmp_path / "tv")
    assert harvester.count_extended_videos(root) == 2

    preview = harvester.retitle_extended_files(root)
    assert preview["renames"] == [("01x01 - Ignition (Official Video) - Signals - Music - 1080 - 2 - AAC - None.mkv",
                                   "01x01 - Ignition - Signals - Music - 1080 - 2 - AAC - None.mkv")]
    assert (show / "01x01 - Ignition (Official Video) - Signals - Music - 1080 - 2 - AAC - None.mkv").exists()
    harvester.retitle_extended_files(root, apply=True)
    nfo = show / "01x01 - Ignition - Signals - Music - 1080 - 2 - AAC - None.nfo"
    assert "<title>Ignition</title>" in nfo.read_text("utf-8") and "😀" not in nfo.read_text("utf-8")

    r = harvester.retitle_genre_in_folder(root, "Rock", apply=True)
    assert len(r["renames"]) == 2 and r["tvshows"] == ["Signals"]
    assert (show / "01x01 - Ignition - Signals - Rock - 1080 - 2 - AAC - None.mkv").exists()
    assert "<genre>Rock</genre>" in (show / "tvshow.nfo").read_text("utf-8")

    updated = harvester.refetch_plots_in_folder(root)
    assert len(updated) == 2
    text = (show / "01x01 - Ignition - Signals - Rock - 1080 - 2 - AAC - None.nfo").read_text("utf-8")
    assert "<plot>The first single from Night Drive.</plot>" in text and 'type="youtube"' in text

    matches, unknown = harvester.find_episodes_by_duration(root, min_seconds=60)
    assert [m[0] for m in matches] == ["01x02 - Short Clip - Signals - Rock - 1080 - 2 - AAC - None.mkv"]
    assert harvester.delete_episode_files(matches[0][1])
    assert sorted(os.listdir(show)) == ["01x01 - Ignition - Signals - Rock - 1080 - 2 - AAC - None.mkv",
                                        "01x01 - Ignition - Signals - Rock - 1080 - 2 - AAC - None.nfo", "tvshow.nfo"]


def test_import_script_summaries(tmp_path):
    p = tmp_path / "summaries.json"
    p.write_text(json.dumps({"Old Show": [2, 5, "Comedy"], "New": {"season": 1, "episode": 3}}))
    assert harvester.import_script_summaries(str(p)) == 2
    data = harvester.load_show_data()
    assert data["Old Show"]["season"] == 2 and data["Old Show"]["genre"] == "Comedy"


def test_sanitize_existing_nfos(tmp_path):
    (tmp_path / "a.nfo").write_text("<plot>hi 😀</plot>", "utf-8")
    (tmp_path / "tvshow.nfo").write_text("<plot>ok 🎵</plot>", "utf-8")
    assert harvester.sanitize_existing_nfos(str(tmp_path)) == ["a"]


# ------------------------------------------------------------------------------------------------ the section
def test_harvester_section_process(window, wait, tmp_path, yt):
    src, dst = tmp_path / "in", tmp_path / "tv"
    (src / "Signals").mkdir(parents=True)
    dst.mkdir()
    (src / "Signals" / "Ignition [abcdefghijk].mkv").write_bytes(b"1")
    window.show_section("harvester")
    page = window.harvester
    page.source.setText(str(src))
    page.dest.setText(str(dst))
    page.genre.setCurrentText("Music")

    def drive(dlg):
        dlg.summary.setPlainText("My summary.")
        dlg.genre.setCurrentText("Synthwave")
        return True
    window.answers["dialog"] = drive
    page.process()
    wait(lambda: not page.busy)
    files = os.listdir(dst / "Signals")
    assert "01x01 - Ignition - Signals - Synthwave - 1080 - 2 - AAC - None.mkv" in files
    assert "Done: 1 video(s) organized." in page.log.toPlainText()
    assert "<plot>My summary.</plot>" in (dst / "Signals" / "tvshow.nfo").read_text("utf-8")

    window.answers["choose"] = lambda *a: "Signals"
    page.reset_show()
    assert harvester.load_show_data()["Signals"]["episode"] == 0


def test_harvester_section_download_and_subscriptions(window, wait, tmp_path, yt):
    from pr7h import harvester_ui
    src = tmp_path / "dl"
    src.mkdir()
    window.show_section("harvester")
    page = window.harvester
    page.source.setText(str(src))
    page.urls.setPlainText("https://youtu.be/abcdefghijk")
    page.download()
    wait(lambda: not page.busy)
    assert (src / "Signals - Ignition [abcdefghijk].mkv").exists()
    assert "Done: 1 downloaded, 1 failed" in page.log.toPlainText()
    assert page.bar.value() > 0

    def subs(dlg):
        dlg.name.setText("Signals")
        dlg.url.setText("https://www.youtube.com/@signals")
        dlg.add()
        return True
    window.answers["dialog"] = subs
    page.edit_subscriptions()
    assert harvester_ui.subscriptions() == [{"name": "Signals", "url": "https://www.youtube.com/@signals"}]
    page.pull_new()
    wait(lambda: not page.busy)
    cmd = yt.calls[-1]
    assert "--yes-playlist" in cmd and cmd[cmd.index("--download-archive") + 1].endswith(".paragon_archive.txt")


def test_harvester_section_fix_genre_and_prune(window, wait, tmp_path, yt):
    show = tmp_path / "tv" / "Signals"
    _episode(show, "01x01 - Ignition - Signals - Music - 1080 - 2 - AAC - None", seconds=10)
    window.show_section("harvester")
    page = window.harvester
    window.answers["library_folder"] = str(tmp_path / "tv")
    page.genre.setCurrentText("Rock")
    page.fix_genre()
    wait(lambda: (show / "01x01 - Ignition - Signals - Rock - 1080 - 2 - AAC - None.mkv").exists())
    wait(lambda: not page.busy)
    page.min_len.setValue(1)
    window.answers["dialog"] = True
    page.prune()
    wait(lambda: not os.path.exists(show / "01x01 - Ignition - Signals - Rock - 1080 - 2 - AAC - None.mkv"))
    wait(lambda: not page.busy)
    assert "Deleted 1 episode(s)." in page.log.toPlainText()


def test_startup_ytdlp_check(window, wait, yt):
    from pr7h import harvester_ui, settings
    updated = []
    yt_run = harvester.RUN

    def run(cmd, **kw):
        if "-U" in cmd:
            updated.append(cmd)
        return yt_run(cmd, **kw)
    harvester.RUN = run
    asked = []
    window.answers["confirm"] = lambda text: asked.append(text) or True
    window.answers["info"] = lambda text: asked.append(text)
    harvester_ui.startup_ytdlp_check(window, delay_ms=0, latest=lambda: "2026.12.01")
    wait(lambda: len(asked) == 2)
    assert "yt-dlp 2026.12.01 is out (you have 2026.11.01)" in asked[0]
    assert asked[1] == "yt-dlp updated to 2026.12.01." and updated
    harvester_ui.startup_ytdlp_check(window, delay_ms=0, latest=lambda: "2026.12.01")   # once a day
    wait(lambda: False, timeout=0.3)
    assert len(asked) == 2 and settings.get_float("harvester_ytdlp_checked") > 0


def test_yt_dlp_runs_with_deno_and_utf8(yt, tmp_path, monkeypatch):
    """yt-dlp gets PR7-H's tools folder first on PATH (it looks for Deno there) and UTF-8 output; GET (the YT-DLP
    button) fetches Deno from its zip when there's none."""
    import io
    import zipfile
    seen = {}
    real_popen = yt.popen
    monkeypatch.setattr(harvester, "POPEN", lambda cmd, **kw: (seen.update(kw), real_popen(cmd, **kw))[1])
    harvester.download_urls(["https://youtu.be/abcdefghijk"], str(tmp_path / "src"))
    env = seen["env"]
    assert yt.calls[-1][1:3] == ["--encoding", "utf-8"]                       # yt-dlp told to write UTF-8 too
    assert env["PATH"].split(os.pathsep)[0] == str(harvester.tools_dir()) and env["PYTHONIOENCODING"] == "utf-8"
    name = "deno.exe" if sys.platform == "win32" else "deno"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(name, b"deno program")
    asked = []
    path = harvester.get_deno(fetch=lambda url: asked.append(url) or buf.getvalue())
    assert asked[0].endswith(harvester.DENO_ASSET) and open(path, "rb").read() == b"deno program"
    assert harvester.deno() == path and harvester.check_environment()["js_runtime"] == "deno"
    os.remove(path)


def test_youtube_bot_check_says_what_to_do(yt, tmp_path, monkeypatch):
    lines = []
    harvester.set_logger(lines.append)
    bot = ["ERROR: [youtube] 5qhZEAIzZGU: Sign in to confirm you\u2019re not a bot. This helps protect our community."]
    monkeypatch.setattr(harvester, "POPEN", lambda cmd, **kw: types.SimpleNamespace(
        stdout=iter(x + "\n" for x in bot), wait=lambda: 0, terminate=lambda: None))
    assert harvester.download_urls(["https://youtu.be/5qhZEAIzZGU"], str(tmp_path)) == (0, 1)
    assert "BROWSE to it next to COOKIES" in lines[-1]
    harvester.download_urls(["https://youtu.be/5qhZEAIzZGU"], str(tmp_path), cookies_from_browser="chrome")
    assert "Chrome locks and encrypts" in lines[-1] and "cookies.txt" in lines[-1]
    harvester.download_urls(["https://youtu.be/5qhZEAIzZGU"], str(tmp_path), cookies_file="c.txt")
    assert "out of date" in lines[-1]
    harvester.set_logger(lambda _t: None)


def test_ffmpeg_fetched_from_yt_dlps_builds(tmp_path, monkeypatch):
    """The YT-DLP button's FFmpeg: ffmpeg and ffprobe out of yt-dlp's FFmpeg build (only the bin folder's two), into
    the tools folder, which goes first on PATH so stream details and CAPTURE FRAME find them too."""
    import io
    exe = ".exe" if sys.platform == "win32" else ""
    top = "ffmpeg-master-latest-win64-gpl/" if exe else "ffmpeg-master-latest-linux64-gpl/"
    files = {top + "bin/ffmpeg" + exe: b"ffmpeg!", top + "bin/ffprobe" + exe: b"ffprobe!",
             top + "bin/ffplay" + exe: b"not wanted", top + "doc/ffmpeg" + exe: b"not the program"}
    buf = io.BytesIO()
    if harvester.FFMPEG_ASSET.endswith(".zip"):
        import zipfile
        with zipfile.ZipFile(buf, "w") as z:
            for n, b in files.items():
                z.writestr(n, b)
    else:
        import tarfile
        with tarfile.open(fileobj=buf, mode="w:xz") as t:
            for n, b in files.items():
                info = tarfile.TarInfo(n)
                info.size = len(b)
                t.addfile(info, io.BytesIO(b))
    monkeypatch.setenv("PATH", "/usr/bin")
    path = harvester.get_ffmpeg(fetch=lambda url: buf.getvalue())
    d = harvester.tools_dir()
    assert open(path, "rb").read() == b"ffmpeg!" and (d / ("ffprobe" + exe)).read_bytes() == b"ffprobe!"
    assert not (d / ("ffplay" + exe)).exists() and harvester.ffmpeg() == path
    assert os.environ["PATH"].split(os.pathsep)[0] == str(d)
    assert "FFmpeg" not in harvester.missing_tools() and harvester.check_environment()["ffmpeg"]
    with pytest.raises(OSError):
        harvester.get_ffmpeg(fetch=lambda url: _empty_archive())
    for n in ("ffmpeg", "ffprobe"):
        (d / (n + exe)).unlink()


def _empty_archive():
    import io
    buf = io.BytesIO()
    if harvester.FFMPEG_ASSET.endswith(".zip"):
        import zipfile
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("readme.txt", b"nothing")
    else:
        import tarfile
        with tarfile.open(fileobj=buf, mode="w:xz"):
            pass
    return buf.getvalue()


def test_yt_dlp_button_asks_once_for_whatever_is_missing(qapp, tmp_path, monkeypatch):
    """The YT-DLP button names each missing tool in one question; with all three there, it updates yt-dlp."""
    from pr7h import harvester_ui
    asked, started = [], []
    page = types.SimpleNamespace(window=types.SimpleNamespace(_ask=lambda kind, text: asked.append(text) or False),
                                 start=lambda fn, title, done: started.append(title), _env=None)
    monkeypatch.setattr(harvester, "missing_tools", lambda: ["Deno", "FFmpeg"])
    harvester_ui.HarvesterPage.ytdlp_menu(page)
    assert "Deno (the JavaScript runtime" in asked[0] and "FFmpeg (joins video and audio" in asked[0]
    assert "update yt-dlp" in asked[0] and started == []                  # declined: nothing runs
    monkeypatch.setattr(harvester, "missing_tools", lambda: [])
    harvester_ui.HarvesterPage.ytdlp_menu(page)
    assert started == ["Update yt-dlp"]


def test_every_youtube_call_gets_the_old_harvesters_sign_in(tmp_path, monkeypatch):
    """As paragon_harvester's _ytdlp_extractor_args: the JavaScript runtime by name and path, the ejs:github
    challenge solver, then cookies (a cookies.txt wins over a browser), in downloads, details, search and playlists."""
    monkeypatch.setattr(harvester, "js_runtime", lambda: ("deno", "/tools/deno"))
    assert harvester._cookie_args("c.txt", "chrome") == ["--js-runtimes", "deno:/tools/deno", "--remote-components",
                                                         "ejs:github", "--cookies", "c.txt"]
    assert harvester._cookie_args(None, "firefox")[-2:] == ["--cookies-from-browser", "firefox"]
    monkeypatch.setattr(harvester, "js_runtime", lambda: ("", ""))
    assert harvester._cookie_args(None, None) == []
    monkeypatch.setattr(harvester, "js_runtime", lambda: ("node", "/usr/bin/node"))
    assert "--js-runtimes" in harvester.ytdlp_args(["u"], str(tmp_path), cookies_file="c.txt")
    seen = []
    monkeypatch.setattr(harvester, "ytdlp", lambda: "yt-dlp")
    monkeypatch.setattr(harvester, "RUN", lambda cmd, **kw: seen.append(cmd) or types.SimpleNamespace(
        returncode=0, stdout="abcdefghijk\n"))
    harvester.search_youtube_by_title("Show Title", None, "c.txt")
    harvester.search_youtube_by_title("Show Title", "SomeChannel", "c.txt")
    harvester.playlist_entries("https://youtube.com/playlist?list=x", "c.txt")
    for cmd in seen:
        assert "ejs:github" in cmd and cmd[cmd.index("--cookies") + 1] == "c.txt"


def test_js_runtime_finds_deno_off_path(tmp_path, monkeypatch):
    """The original's detect_js_runtime: winget's Deno is often off PATH; it's found in its usual places."""
    monkeypatch.setattr(harvester, "deno", lambda: None)
    monkeypatch.setattr(harvester.shutil, "which", lambda name: None)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert harvester.js_runtime() == ("", "")
    links = tmp_path / "Microsoft" / "WinGet" / "Links"
    links.mkdir(parents=True)
    (links / "deno.exe").write_bytes(b"")
    assert harvester.js_runtime() == ("deno", str(links / "deno.exe"))


def test_old_harvester_sign_in_settings_come_across_once(qapp, monkeypatch):
    """The original's "Cookie file", "Cookies from" and extra arguments (~/.pyrenamer_config.json) become PR7-H's,
    once, where PR7-H has none."""
    from pr7h import harvester_ui, media, settings
    old = {"harvester_cookies_file": "C:/Users/me/cookies.txt", "harvester_cookies": "chrome",
           "harvester_extra_args": "--extractor-args youtube:player_client=web_safari"}
    monkeypatch.setattr(media, "pyrenamer_config", lambda: old)
    for k in ("harvester_imported_old", "harvester_cookies", "harvester_browser", "harvester_extra"):
        settings.set(k, "" if k != "harvester_imported_old" else False)
    assert harvester_ui.import_old_settings() == ["cookie file", "cookies browser", "extra yt-dlp arguments"]
    assert settings.get("harvester_cookies") == "C:/Users/me/cookies.txt"
    assert settings.get("harvester_browser") == "chrome"
    settings.set("harvester_cookies", "mine.txt")
    assert harvester_ui.import_old_settings() == [] and settings.get("harvester_cookies") == "mine.txt"
    for k in ("harvester_cookies", "harvester_browser", "harvester_extra"):
        settings.set(k, "")
