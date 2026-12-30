"""The Harvester (no Qt): download videos with yt-dlp, then organize a folder of them into Kodi TV show folders:
"Show/01x03 - Title - Show - Genre - 1080 - 2 - AAC - None.mkv" with an episode NFO (plot from the video's YouTube
description), tvshow.nfo, and each show's episode counter in summaries.json.

Ported from the owner's Paragon Harvester (video_organizer_enhanced.py, repository ARYEZ/paragon-Harvester): the same
show / title parsing, title cleaning, description cleaning, NFO layout, extended names and counters. Its questions
(`input()` in the script) are callbacks here, so the window asks them; summaries.json lives in PR7-H's data folder
(the script kept it in whatever folder it was started from); MONITOR polls the folder (no watchdog needed). The
download side (download_urls, subscriptions, the archive, yt-dlp updates, Fix Titles / Genre / Plots, Prune) is the
API the original Paragon Publisher's Harvester window called; every external program goes through `RUN` / `POPEN`,
which tests replace."""

from __future__ import annotations

import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from urllib.parse import quote
from xml.sax.saxutils import escape as xml_escape

from .files import data_dir, write_json

VIDEO_EXTENSIONS = (".mp4", ".mkv", ".avi", ".mov", ".flv", ".wmv", ".webm", ".m4v")
EPISODES_PER_SEASON = 24
RUN = subprocess.run
POPEN = subprocess.Popen
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_log = print
EXTENDED_RE = re.compile(r"^(?P<s>\d{2,})x(?P<e>\d{2,}) - (?P<title>.+?) - (?P<show>.+?) - (?P<genre>.+?) - "
                         r"(?P<res>\d+) - (?P<ch>[\d.]+) - (?P<codec>[^-]+?) - (?P<tail>[^-]+)$")


def set_logger(cb) -> None:
    global _log
    _log = cb or print


def log(text: str) -> None:
    try:
        _log(text)
    except Exception:  # noqa: BLE001 - a log line never stops the work
        pass


# ------------------------------------------------------------------------------------------------ tools
def tools_dir():
    d = data_dir() / "tools"
    d.mkdir(parents=True, exist_ok=True)
    return d


def ytdlp() -> str | None:
    """yt-dlp: PR7-H's own copy (the YT-DLP button puts one in its data folder), else one on PATH."""
    own = tools_dir() / ("yt-dlp.exe" if sys.platform == "win32" else "yt-dlp")
    if own.is_file():
        return str(own)
    return shutil.which("yt-dlp")


def deno() -> str | None:
    """Deno, the JavaScript runtime yt-dlp needs for YouTube (it solves YouTube's player challenges; without one,
    formats go missing and downloads fail): PR7-H's own copy (the YT-DLP button fetches it too), else one on PATH."""
    own = tools_dir() / ("deno.exe" if sys.platform == "win32" else "deno")
    if own.is_file():
        return str(own)
    return shutil.which("deno")


def js_runtime() -> tuple[str, str]:
    """(name, path) of the JavaScript runtime yt-dlp should use, as the original's detect_js_runtime: PR7-H's own
    Deno, then deno / node / bun on PATH, then Deno where winget or its installer leave it off PATH. ("", "") when
    there's none."""
    own = deno()
    if own:
        return "deno", own
    for name in ("node", "bun"):
        found = shutil.which(name)
        if found:
            return name, found
    import glob
    home = os.path.expanduser("~")
    local = os.environ.get("LOCALAPPDATA", os.path.join(home, "AppData", "Local"))
    places = [os.path.join(home, ".deno", "bin", "deno.exe"),
              os.path.join(local, "Microsoft", "WinGet", "Links", "deno.exe"),
              os.path.join(local, "deno", "deno.exe")]
    places += glob.glob(os.path.join(local, "Microsoft", "WinGet", "Packages", "DenoLand.Deno*", "**", "deno.exe"),
                        recursive=True)
    return next((("deno", c) for c in places if os.path.isfile(c)), ("", ""))


def ffmpeg() -> str | None:
    """FFmpeg: PR7-H's own copy (the YT-DLP button fetches it), else one on PATH."""
    own = tools_dir() / ("ffmpeg.exe" if sys.platform == "win32" else "ffmpeg")
    if own.is_file():
        return str(own)
    return shutil.which("ffmpeg")


def tools_on_path() -> None:
    """Put PR7-H's tools folder first on this process's PATH, so everything that runs ffmpeg / ffprobe (stream
    details, CAPTURE FRAME, the Harvester) finds the copies the YT-DLP button fetched. Called at start (app.py) and
    after fetching."""
    d = str(tools_dir())
    parts = os.environ.get("PATH", "").split(os.pathsep)
    if d not in parts:
        os.environ["PATH"] = os.pathsep.join([d, *[p for p in parts if p]])


def tool_env() -> dict:
    """yt-dlp's environment: PR7-H's tools folder first on PATH (so yt-dlp finds the Deno fetched there, as it looks
    for Deno on PATH), and UTF-8 output (Windows' console code page turned "you're" into "you�re")."""
    env = dict(os.environ)
    env["PATH"] = str(tools_dir()) + os.pathsep + env.get("PATH", "")
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return env


def utf8(cmd: list[str]) -> list[str]:
    """yt-dlp told to write UTF-8 (--encoding): on Windows it picks the console's code page by itself, whatever the
    environment says, and "you're" arrived as "you�re". Other programs unchanged."""
    if cmd and os.path.basename(str(cmd[0])).lower().startswith("yt-dlp") and "--encoding" not in cmd:
        return [cmd[0], "--encoding", "utf-8", *cmd[1:]]
    return cmd


def _run(cmd, timeout=60):
    cmd = utf8(cmd)
    return RUN(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
               creationflags=NO_WINDOW, env=tool_env())


def check_environment() -> dict:
    exe = ytdlp()
    version = ""
    if exe:
        try:
            version = _run([exe, "--version"], 20).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            version = ""
    js, js_path = js_runtime()
    return {"yt_dlp": version, "yt_dlp_path": exe or "", "ffmpeg": bool(ffmpeg()),
            "js_runtime": js, "js_runtime_path": js_path}


def environment_warning(env: dict) -> str:
    missing = []
    if not env.get("yt_dlp"):
        missing.append("yt-dlp missing")
    if not env.get("ffmpeg"):
        missing.append("ffmpeg missing")
    if not env.get("js_runtime"):
        missing.append("no Deno (YouTube needs it: YT-DLP gets it)")
    return ("⚠ " + " · ".join(missing)) if missing else "✓ tools OK"


def _latest_ytdlp() -> str:
    req = urllib.request.Request("https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest",
                                 headers={"User-Agent": "Paragon-PR7-H", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=15) as r:  # noqa: S310 - fixed https service
        return json.loads(r.read().decode("utf-8")).get("tag_name", "")


def check_ytdlp_update(latest=_latest_ytdlp) -> dict:
    current = check_environment()["yt_dlp"]
    try:
        newest = latest()
    except Exception:  # noqa: BLE001 - offline: no update known
        newest = ""
    return {"update_available": bool(current and newest and newest != current), "current": current, "latest": newest}


def get_ytdlp(fetch=None, log_cb=None) -> str:
    """Download yt-dlp's own Windows build into PR7-H's data folder (it updates itself afterwards with -U)."""
    url = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/" + ("yt-dlp.exe" if sys.platform == "win32"
                                                                         else "yt-dlp")
    target = tools_dir() / os.path.basename(url)
    (log_cb or log)(f"Downloading {url}")
    if fetch is None:
        req = urllib.request.Request(url, headers={"User-Agent": "Paragon-PR7-H"})
        with urllib.request.urlopen(req, timeout=120) as r:  # noqa: S310 - fixed https service
            data = r.read()
    else:
        data = fetch(url)
    tmp = str(target) + ".part"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, target)
    if sys.platform != "win32":
        os.chmod(target, 0o755)
    return str(target)


DENO_ASSET = {"win32": "deno-x86_64-pc-windows-msvc.zip", "darwin": "deno-aarch64-apple-darwin.zip"}.get(
    sys.platform, "deno-x86_64-unknown-linux-gnu.zip")


def get_deno(fetch=None, log_cb=None) -> str:
    """Download Deno's own build (one program in a zip, from its GitHub releases) into PR7-H's tools folder, where
    yt-dlp finds it (tool_env)."""
    import io
    import zipfile
    url = "https://github.com/denoland/deno/releases/latest/download/" + DENO_ASSET
    name = "deno.exe" if sys.platform == "win32" else "deno"
    target = tools_dir() / name
    (log_cb or log)(f"Downloading {url}")
    if fetch is None:
        req = urllib.request.Request(url, headers={"User-Agent": "Paragon-PR7-H"})
        with urllib.request.urlopen(req, timeout=300) as r:  # noqa: S310 - fixed https service
            data = r.read()
    else:
        data = fetch(url)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        member = next(n for n in z.namelist() if os.path.basename(n) == name)
        tmp = str(target) + ".part"
        with z.open(member) as src, open(tmp, "wb") as fh:
            shutil.copyfileobj(src, fh)
    os.replace(tmp, target)
    if sys.platform != "win32":
        os.chmod(target, 0o755)
    return str(target)


FFMPEG_ASSET = "ffmpeg-master-latest-win64-gpl.zip" if sys.platform == "win32" else \
    "ffmpeg-master-latest-linux64-gpl.tar.xz"


def get_ffmpeg(fetch=None, log_cb=None) -> str:
    """Download FFmpeg (yt-dlp's own builds, made for it: ffmpeg and ffprobe) into PR7-H's tools folder. yt-dlp joins
    YouTube's separate video and audio with it (without it, downloads fall back to one lower-quality file); stream
    details and CAPTURE FRAME use it too."""
    url = "https://github.com/yt-dlp/FFmpeg-Builds/releases/latest/download/" + FFMPEG_ASSET
    exe = ".exe" if sys.platform == "win32" else ""
    wanted = {"ffmpeg" + exe, "ffprobe" + exe}
    (log_cb or log)(f"Downloading {url} (about 200 MB)")
    archive = tools_dir() / ("ffmpeg-download.part")       # on disk, not in memory: it's big
    try:
        if fetch is None:
            req = urllib.request.Request(url, headers={"User-Agent": "Paragon-PR7-H"})
            with urllib.request.urlopen(req, timeout=120) as r, open(archive, "wb") as fh:  # noqa: S310
                shutil.copyfileobj(r, fh, 1 << 20)
        else:
            archive.write_bytes(fetch(url))
        done = set()

        def take(name, src):
            target = tools_dir() / name
            tmp = str(target) + ".part"
            with open(tmp, "wb") as fh:
                shutil.copyfileobj(src, fh, 1 << 20)
            os.replace(tmp, target)
            if sys.platform != "win32":
                os.chmod(target, 0o755)
            done.add(name)
        if FFMPEG_ASSET.endswith(".zip"):
            import zipfile
            with zipfile.ZipFile(archive) as z:
                for n in z.namelist():
                    if os.path.basename(n) in wanted and "/bin/" in "/" + n:
                        with z.open(n) as src:
                            take(os.path.basename(n), src)
        else:
            import tarfile
            with tarfile.open(archive, mode="r:*") as t:
                for m in t.getmembers():
                    if m.isfile() and os.path.basename(m.name) in wanted and "/bin/" in "/" + m.name:
                        take(os.path.basename(m.name), t.extractfile(m))
    finally:
        archive.unlink(missing_ok=True)
    if done != wanted:
        raise OSError("the download didn't hold ffmpeg and ffprobe")
    tools_on_path()
    return str(tools_dir() / ("ffmpeg" + exe))


def missing_tools() -> list[str]:
    """What the YT-DLP button would fetch: "yt-dlp", "Deno", "FFmpeg"."""
    return [name for name, have in (("yt-dlp", ytdlp), ("Deno", deno), ("FFmpeg", ffmpeg)) if not have()]


def get_tools(log_cb=None) -> None:
    """The YT-DLP button: whatever of yt-dlp, Deno (YouTube needs a JavaScript runtime since late 2025) and FFmpeg
    (to join video and audio) isn't here."""
    out = log_cb or log
    if not ytdlp():
        get_ytdlp(log_cb=out)
    for name, have, get, why in (("Deno", deno, get_deno, "YouTube downloads may fail until it's there"),
                                 ("FFmpeg", ffmpeg, get_ffmpeg, "downloads stay at the quality of one combined file")):
        if not have():
            try:
                get(log_cb=out)
                out(f"{name} is ready.")
            except Exception as e:  # noqa: BLE001 - yt-dlp still works without it, less well
                out(f"{name} couldn't be downloaded ({e}): {why}.")
    tools_on_path()


def update_ytdlp(log_cb=None) -> bool:
    exe = ytdlp()
    out = log_cb or log
    if not exe:
        out("yt-dlp isn't installed: the YT-DLP button downloads it.")
        return False
    try:
        r = _run([exe, "-U"], 300)
        for line in (r.stdout + r.stderr).splitlines():
            out(line)
        if r.returncode == 0:
            return True
    except (OSError, subprocess.SubprocessError) as e:
        out(f"yt-dlp -U failed: {e}")
    try:                                                     # a pip-installed yt-dlp can't update itself
        r = _run([sys.executable, "-m", "pip", "install", "-U", "yt-dlp"], 300)
        for line in (r.stdout + r.stderr).splitlines()[-5:]:
            out(line)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


# ------------------------------------------------------------------------------------------------ text (the script's)
def strip_4byte_chars(text):
    """Drop characters above U+FFFF (emoji): Kodi's utf8 MySQL columns refuse them (error 1366)."""
    if not text:
        return text
    return "".join(ch for ch in text if ord(ch) <= 0xFFFF)


def clean_title(title):
    return strip_4byte_chars(title.strip().title())


def extract_video_id(filename):
    m = re.search(r"\[([a-zA-Z0-9_-]{11})\]", filename)
    return m.group(1) if m else None


def build_channel_search_url(channel, query):
    channel = channel.strip()
    q = quote(query)
    if channel.startswith(("http://", "https://")):
        base = channel.rstrip("/")
        for tab in ("/videos", "/featured", "/streams", "/shorts", "/playlists", "/community", "/about", "/search"):
            if base.lower().endswith(tab):
                base = base[: -len(tab)]
        return f"{base}/search?query={q}"
    if channel.startswith("@"):
        return f"https://www.youtube.com/{channel}/search?query={q}"
    if channel.startswith("UC") and len(channel) == 24:
        return f"https://www.youtube.com/channel/{channel}/search?query={q}"
    return f"https://www.youtube.com/@{channel}/search?query={q}"


REMOVE_KEYWORDS = [
    "merch store", "merch:", "store:", "patreon", "support me on", "special thanks", "thanks to", "follow me",
    "social media", "twitter", "instagram", "facebook", "music:", "music by", "song:", "songs used", "licensed under",
    "creative commons", "cc by", "subscribe", "like and subscribe", "check out", "links:", "equipment:", "gear:",
    "discord:", "join my discord", "outro music", "background music", "footage from", "clips from", "▬▬▬", "━━━",
    "═══", "───", "download", "stream", "listen to", "available now", "out now", "spotify", "apple music", "itunes",
    "descargar", "apoyo", "lyrics", "letra", "[verse", "[chorus", "[bridge", "[intro", "[outro", "(verse", "(chorus",
    "(bridge", "(intro", "(outro", "official lyric video", "lyric video"]


def clean_description(description, video_title, channel_name):
    """The video's description without links, promotion, lyrics and separators (the script's rules)."""
    if not description:
        return f"{video_title} from {channel_name}"
    content = []
    for line in description.split("\n"):
        low = line.lower().strip()
        if not line.strip():
            continue
        if "http://" in low or "https://" in low or "www." in low:
            continue
        if any(d in low for d in (".lnk.to/", "bit.ly/", "youtu.be/", "smarturl.")):
            continue
        if "»" in line or "«" in line:
            continue
        if any(m in low for m in ("[verse", "[chorus", "[bridge", "[intro", "[outro", "[pre-", "[post-")):
            continue
        if low.startswith(("verse ", "chorus ", "bridge ", "intro:", "outro:", "pre-chorus", "post-chorus")):
            continue
        if len(re.findall(r"[▬━═─_\-=*#»«]", line)) / len(line.strip()) > 0.5:
            continue
        promo = any(k in low for k in REMOVE_KEYWORDS)
        if promo and content:
            break
        if promo:
            continue
        content.append(line.strip())
    cleaned = re.sub(r"\s+", " ", " ".join(content)).strip()
    if len(cleaned) < 10:
        return f"{video_title} from {channel_name}"
    if len(cleaned) > 500:
        cleaned = cleaned[:497] + "..."
    return strip_4byte_chars(cleaned)


_SUFFIXES = [" official music video", " music video", " official video", " official audio", " lyric video",
             " official lyric video", " visualizer", " official visualizer", " hd", " hq", " 4k", " 8k",
             " - official video", " - music video", " - audio", " - lyric video", " - hd", " - 4k"]


def clean_episode_title(title):
    """The script's title cleaning: brackets, "official video" endings, "feat." and "by ..." go."""
    original = title
    title = re.sub(r"\s*\([^)]*\)", "", title)
    title = re.sub(r"\s*\[[^\]]*\]", "", title)
    title = re.sub(r"\s*\{[^}]*\}", "", title)
    title = re.sub(r"\s*<[^>]*>", "", title)
    for suffix in _SUFFIXES:
        title = re.sub(re.escape(suffix) + "$", "", title, flags=re.IGNORECASE)
    for sep in (" ft. ", " feat. ", " featuring "):
        if sep in title.lower():
            title = re.split(re.escape(sep), title, flags=re.IGNORECASE)[0]
    if " by " in title:
        title = title.split(" by ")[0]
    title = " ".join(title.split())
    if not title or len(title) < 3:
        title = original
    return strip_4byte_chars(title)


def suggest_show_summary(show_name):
    low = show_name.lower()
    if any(w in low for w in ("band", "music", "artist", "singer", "rock", "metal", "pop", "jazz", "hip hop", "rap",
                              "orchestra")):
        return (f"A collection of powerful tracks by the acclaimed musical act {show_name}. Experience their unique "
                f"sound and artistic evolution through this carefully curated selection.")
    if any(w in low for w in ("comedy", "funny", "laugh", "humor", "stand up", "standup")):
        return (f"Hilarious performances from {show_name} that showcase their unique comedic style and timing. Each "
                f"episode delivers memorable jokes and situations that will leave you laughing.")
    if any(w in low for w in ("documentary", "nature", "history", "science", "discover", "explore")):
        return (f"An insightful documentary series featuring {show_name}. Each episode explores fascinating subjects "
                f"with depth and clarity, providing viewers with a new perspective.")
    return (f"A captivating collection featuring {show_name}. This series showcases their best work, highlighting the "
            f"unique style and creativity that has earned them recognition.")


def generate_plot(show_name, episode_title, series_summary=None, youtube_description=None):
    if youtube_description and len(youtube_description) > 10:
        return youtube_description
    if series_summary:
        return f"{series_summary} This one is called {episode_title}."
    return f"Episode '{episode_title}' of {show_name}."


def sanitize(text):
    for ch in '<>:"/\\|?*':
        text = text.replace(ch, "")
    return text.strip()


# ------------------------------------------------------------------------------------------------ YouTube
def youtube_metadata(video_id, cookies_file=None, cookies_from_browser=None):
    exe = ytdlp()
    if not video_id or not exe:
        return None
    cmd = [exe, "--dump-json", "--no-download", "--no-warnings"] + _cookie_args(cookies_file, cookies_from_browser)
    try:
        r = _run(cmd + [f"https://www.youtube.com/watch?v={video_id}"], 60)
        if r.returncode == 0 and r.stdout.strip():
            return json.loads(r.stdout.splitlines()[0])
    except (OSError, subprocess.SubprocessError, ValueError) as e:
        log(f"Couldn't read the video's details: {e}")
    return None


def search_youtube_by_title(title, channel=None, cookies_file=None, cookies_from_browser=None):
    exe = ytdlp()
    if not exe:
        return None
    auth = _cookie_args(cookies_file, cookies_from_browser)
    cmd = [exe, "--get-id", "--playlist-items", "1", *auth, build_channel_search_url(channel, title)] if channel \
        else [exe, "--get-id", *auth, f"ytsearch1:{title}"]
    try:
        r = _run(cmd, 60)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip().splitlines()[0].strip()
    except (OSError, subprocess.SubprocessError) as e:
        log(f"Couldn't search YouTube: {e}")
    return None


def playlist_entries(url, cookies_file=None, cookies_from_browser=None) -> list[dict]:
    """[{"id", "title"}] of a playlist or channel (flat, fast)."""
    exe = ytdlp()
    if not exe or not url:
        return []
    try:
        r = _run([exe, "--flat-playlist", "--print", "%(id)s\t%(title)s", "--no-warnings"]
                 + _cookie_args(cookies_file, cookies_from_browser) + [url], 300)
    except (OSError, subprocess.SubprocessError):
        return []
    out = []
    for line in r.stdout.splitlines():
        if "\t" in line:
            vid, title = line.split("\t", 1)
            out.append({"id": vid.strip(), "title": title.strip()})
    return out


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", clean_episode_title(text).lower()).strip()


def match_in_playlist(fragment: str, entries: list[dict], confirm_match_cb=None) -> str | None:
    """The playlist video whose title fits a file's title best: sure above 85%, asked (confirm_match_cb) from 50%."""
    if not entries:
        return None
    want = _norm(fragment)
    scored = [(difflib.SequenceMatcher(None, want, _norm(e["title"])).ratio(), e) for e in entries]
    score, best = max(scored, key=lambda x: x[0])
    if score >= 0.85:
        return best["id"]
    if score >= 0.5 and confirm_match_cb is not None and confirm_match_cb(fragment, best["title"], score):
        return best["id"]
    return None


# ------------------------------------------------------------------------------------------------ show data
def summary_file():
    return data_dir() / "harvester" / "summaries.json"


def load_show_data() -> dict:
    try:
        data = json.loads(summary_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    out = {}
    for key, v in (data.items() if isinstance(data, dict) else []):
        if isinstance(v, list):                        # the script's oldest form: [season, episode, genre]
            v = {"season": v[0], "episode": v[1], "genre": v[2] if len(v) > 2 else None}
        v.setdefault("summary", None)
        v.setdefault("genre", None)
        v.setdefault("channel", None)
        out[key] = v
    return out


def save_show_data(data: dict) -> None:
    summary_file().parent.mkdir(parents=True, exist_ok=True)
    write_json(summary_file(), data)


def import_script_summaries(path: str) -> int:
    """The script's own summaries.json (from the folder it ran in): its shows join PR7-H's (PR7-H's win)."""
    with open(path, encoding="utf-8") as fh:
        theirs = json.load(fh)
    data = load_show_data()
    added = 0
    for k, v in theirs.items():
        if k not in data:
            if isinstance(v, list):                    # the script's oldest form: [season, episode, genre]
                v = {"season": v[0], "episode": v[1], "genre": v[2] if len(v) > 2 else None}
            data[k] = v
            added += 1
    save_show_data(data)
    return added


def list_saved_shows() -> dict:
    return load_show_data()


def reset_show_counter(show_key: str, summary=None, genre=None, channel=None) -> tuple[bool, str]:
    """Start a show over: the next file becomes 01x01 (the script's --reset; its channel kept)."""
    data = load_show_data()
    if show_key not in data:
        return False, f"“{show_key}” isn't a saved show."
    old = data[show_key]
    data[show_key] = {"season": 1, "episode": 0, "genre": genre if genre is not None else old.get("genre"),
                      "summary": summary if summary is not None else old.get("summary"),
                      "channel": channel if channel is not None else old.get("channel")}
    save_show_data(data)
    return True, f"“{show_key}” starts over: the next file processed is 01x01."


# ------------------------------------------------------------------------------------------------ NFOs
def stream_info(video_path, run=None):
    """ffprobe's video and audio details in the script's shape; None without ffprobe."""
    try:
        r = (run or RUN)(["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams",
                          str(video_path)], capture_output=True, text=True, timeout=30, creationflags=NO_WINDOW)
        if r.returncode != 0:
            return None
        data = json.loads(r.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    v = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    a = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    if not v:
        return None
    w, h = int(v.get("width", 1920)), int(v.get("height", 1080))
    return {"video": {"codec": v.get("codec_name", "h264"), "width": w, "height": h,
                      "aspect": round(w / h, 3) if h else 1.778,
                      "duration_seconds": int(float((data.get("format") or {}).get("duration", 0) or 0)),
                      "scantype": "progressive"},
            "audio": {"codec": (a or {}).get("codec_name", "aac"), "channels": int((a or {}).get("channels", 2))}}


DEFAULT_STREAM = {"video": {"codec": "h264", "width": 1920, "height": 1080, "aspect": 1.778, "duration_seconds": 0,
                            "scantype": "progressive"}, "audio": {"codec": "aac", "channels": 2}}


def episode_nfo(show_name, episode_title, season, episode, file_path, genre, date_added, series_summary,
                youtube_metadata=None, info=None) -> str:
    """The script's episode NFO, plus the YouTube id (uniqueid), so FIX PLOTS finds the video again."""
    info = info or DEFAULT_STREAM
    youtube_description, aired = None, date_added
    vid = ""
    if youtube_metadata:
        raw = youtube_metadata.get("description", "")
        if raw:
            youtube_description = clean_description(raw, episode_title, show_name)
        up = youtube_metadata.get("upload_date", "")
        if up:
            try:
                aired = datetime.strptime(up, "%Y%m%d").strftime("%Y-%m-%d")
            except ValueError:
                pass
        vid = youtube_metadata.get("id", "")
    plot = generate_plot(show_name, episode_title, series_summary, youtube_description)
    v, a = info["video"], info["audio"]
    uid = f'\n    <uniqueid type="youtube" default="true">{xml_escape(vid)}</uniqueid>' if vid else ""
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<episodedetails>
    <title>{xml_escape(clean_title(episode_title))}</title>
    <showtitle>{xml_escape(clean_title(show_name))}</showtitle>
    <userrating>0</userrating>
    <top250>0</top250>
    <season>{season}</season>
    <episode>{episode}</episode>
    <plot>{xml_escape(strip_4byte_chars(plot))}</plot>
    <mpaa>TV-14</mpaa>
    <playcount>0</playcount>
    <lastplayed>{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</lastplayed>
    <aired>{aired}</aired>
    <genre>{xml_escape(strip_4byte_chars(genre) if genre else "")}</genre>
    <dateadded>{date_added}</dateadded>
    <file>{xml_escape(os.path.basename(file_path))}</file>{uid}
    <fileinfo>
        <streamdetails>
            <video>
                <durationinseconds>{v['duration_seconds']}</durationinseconds>
                <codec>{v['codec']}</codec>
                <aspect>{v['aspect']}</aspect>
                <width>{v['width']}</width>
                <height>{v['height']}</height>
                <scantype>{v['scantype']}</scantype>
            </video>
            <audio>
                <codec>{a['codec']}</codec>
                <channels>{a['channels']}</channels>
            </audio>
        </streamdetails>
    </fileinfo>
    <generator>
        <appname>Paragon Harvester</appname>
        <appversion>1.0.0</appversion>
        <kodiversion>17</kodiversion>
        <datetime>{datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}</datetime>
    </generator>
</episodedetails>"""


def tvshow_nfo(show_name, genre, summary) -> str:
    t = xml_escape(clean_title(show_name))
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<tvshow>
    <title>{t}</title>
    <showtitle></showtitle>
    <sorttitle clear="true">{t}</sorttitle>
    <originaltitle>{t}</originaltitle>
    <!-- No valid ID was defined - using internal DB ID as fallback -->
    <uniqueid default="true" type="mediaelch_fallback">1</uniqueid>
    <userrating>0</userrating>
    <top250>0</top250>
    <episode>1</episode>
    <season>1</season>
    <plot>{xml_escape(strip_4byte_chars(summary) if summary else "")}</plot>
    <mpaa>TV-14</mpaa>
    <premiered></premiered>
    <year></year>
    <dateadded></dateadded>
    <status>Continuing</status>
    <runtime>5</runtime>
    <trailer></trailer>
    <genre>{xml_escape(strip_4byte_chars(genre) if genre else "")}</genre>
    <generator>
        <appname>MediaElch</appname>
        <appversion>2.12.0</appversion>
        <kodiversion>17</kodiversion>
        <datetime>{datetime.now().strftime("%Y-%m-%dT%H:%M:%SZ")}</datetime>
    </generator>
</tvshow>"""


def _write(path, text):
    with open(path + ".part", "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(path + ".part", path)


def extended_name(season, episode, title, show, genre, info) -> str:
    """ "01x03 - Title - Show - Genre - 1080 - 2 - AAC - None" (the script's extended format)."""
    w = int(info["video"].get("width") or 0)
    res = "2160" if w >= 3800 else "1080" if w >= 1900 else "720" if w >= 1260 else "480"
    return (f"{int(season):02d}x{int(episode):02d} - {sanitize(title)} - {sanitize(show)} - "
            f"{sanitize(genre or 'Unknown')} - {res} - {info['audio'].get('channels', 2)} - "
            f"{str(info['audio'].get('codec', 'aac')).upper()} - None")


def _unique(path: str) -> str:
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    n = 1
    while os.path.exists(f"{base}_{n}{ext}"):
        n += 1
    return f"{base}_{n}{ext}"


# ------------------------------------------------------------------------------------------------ organizing
def parse_name(file_path: str, source_folder: str) -> tuple[str, str] | None:
    """(show, episode title): a video in a subfolder of the source is an episode of the folder's show; one straight
    in the source is "Show - Title.ext" (the script's two patterns)."""
    filename = os.path.basename(file_path)
    rel = os.path.relpath(os.path.dirname(file_path), source_folder)
    if rel not in (".", ""):
        return os.path.basename(os.path.dirname(file_path)), os.path.splitext(filename)[0]
    m = re.match(r"(.+?)\s*[-_]\s*(.+?)\.(\w+)$", filename) or re.match(r"(.+?)[\s_\.-]+(.+?)\.(\w+)$", filename)
    if not m:
        return None
    return m.group(1), m.group(2)


def process_file(file_path, source_folder, destination_folder, default_genre=None, nfo_handling="skip",
                 show_data=None, channel=None, new_show_cb=None, playlist=None, confirm_match_cb=None,
                 cookies_file=None, cookies_from_browser=None, prober=stream_info) -> str | None:
    """One video into its show's folder, numbered, with its NFO and the extended name. Returns where it went."""
    show_data = show_data if show_data is not None else {}
    parsed = parse_name(file_path, source_folder)
    if not parsed:
        log(f"Skipping unrecognized file: {os.path.basename(file_path)}")
        return None
    show_name, episode_title = parsed
    show_key = show_name.strip().title()
    if show_key not in show_data:
        suggested = suggest_show_summary(show_name)
        answer = new_show_cb(show_key, show_name, suggested, default_genre) if new_show_cb else None
        answer = answer or {}
        show_data[show_key] = {"season": 1, "episode": 1, "summary": answer.get("summary") or suggested,
                               "genre": answer.get("genre") or default_genre,
                               "channel": answer.get("channel") or channel or None}
        log(f"New show: {show_key}")
    else:
        d = show_data[show_key]
        d.setdefault("channel", None)
        d["episode"] = int(d.get("episode", 0)) + 1
        if d["episode"] > EPISODES_PER_SEASON:
            d["episode"], d["season"] = 1, int(d.get("season", 1)) + 1
    d = show_data[show_key]
    effective_channel = d.get("channel") or channel

    vid = extract_video_id(os.path.basename(file_path))
    if not vid and playlist:
        vid = match_in_playlist(episode_title, playlist, confirm_match_cb)
    if not vid:
        vid = search_youtube_by_title(f"{show_name} {episode_title}", effective_channel, cookies_file,
                                      cookies_from_browser)
    meta = youtube_metadata(vid, cookies_file, cookies_from_browser) if vid else None
    episode_title = clean_episode_title(episode_title)

    show_folder = os.path.join(destination_folder, sanitize(show_key))
    if not os.path.isdir(show_folder):
        os.makedirs(show_folder)
        log(f"Created folder: {show_folder}")
    if not os.path.exists(os.path.join(show_folder, "tvshow.nfo")):
        _write(os.path.join(show_folder, "tvshow.nfo"), tvshow_nfo(show_name, d.get("genre"), d.get("summary")))

    ext = os.path.splitext(file_path)[1]
    season, episode = int(d["season"]), int(d["episode"])
    numbered = _unique(os.path.join(show_folder, f"S{season:02d}E{episode:02d} - {sanitize(episode_title)}{ext}"))
    try:
        shutil.move(file_path, numbered)
    except OSError as e:
        log(f"Couldn't move {os.path.basename(file_path)}: {e}")
        return None
    nfo_path = os.path.splitext(numbered)[0] + ".nfo"
    if nfo_handling == "skip" and os.path.exists(nfo_path):
        log(f"Skipping NFO for {os.path.basename(numbered)} (exists).")
        return numbered
    info = prober(numbered) or DEFAULT_STREAM
    _write(nfo_path, episode_nfo(show_name, episode_title, season, episode, numbered, d.get("genre"), "2000-01-01",
                                 d.get("summary"), meta, info))
    final = os.path.join(show_folder, extended_name(season, episode, clean_title(episode_title), show_name,
                                                     d.get("genre"), info) + ext)
    final = _unique(final) if os.path.abspath(final) != os.path.abspath(numbered) else final
    try:
        os.rename(numbered, final)
        os.rename(nfo_path, os.path.splitext(final)[0] + ".nfo")
    except OSError as e:
        log(f"Extended name failed: {e}")
        return numbered
    log(f"{os.path.basename(file_path)} → {show_key}/{os.path.basename(final)}")
    return final


def _videos(folder):
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for f in sorted(files):
            if f.lower().endswith(VIDEO_EXTENSIONS) and not f.endswith((".part", ".ytdl")):
                yield os.path.join(root, f)


def run_harvest(source, dest, default_genre=None, nfo_handling="skip", channel=None, new_show_cb=None,
                should_stop=lambda: False, cookies_file=None, cookies_from_browser=None, playlist_url=None,
                confirm_match_cb=None, prober=stream_info) -> int:
    """Every video in the source folder (and its subfolders) organized into the destination. Returns how many."""
    data = load_show_data()
    playlist = playlist_entries(playlist_url, cookies_file, cookies_from_browser) if playlist_url else None
    files = list(_videos(source))
    log(f"Found {len(files)} video file(s) in {source}")
    done = 0
    try:
        for i, f in enumerate(files, 1):
            if should_stop():
                log("Stopped.")
                break
            log(f"[{i}/{len(files)}] {os.path.basename(f)}")
            log(f"[PHPROGRESS] {100 * (i - 1) / max(1, len(files)):.1f}%")
            if process_file(f, source, dest, default_genre, nfo_handling, data, channel, new_show_cb, playlist,
                            confirm_match_cb, cookies_file, cookies_from_browser, prober):
                done += 1
            save_show_data(data)                       # after each file: a stop or a crash loses nothing
    finally:
        save_show_data(data)
    log("[PHPROGRESS] 100%")
    return done


def run_monitor(source, dest, default_genre=None, nfo_handling="skip", channel=None, new_show_cb=None,
                stop_event=None, interval=5.0, prober=stream_info) -> None:
    """Watch the source folder: a video whose size has stopped changing is organized (polling, so no watchdog)."""
    sizes: dict[str, int] = {}
    log(f"Watching {source} (STOP ends it)")
    while not (stop_event and stop_event.is_set()):
        for f in list(_videos(source)):
            try:
                size = os.path.getsize(f)
            except OSError:
                continue
            if sizes.get(f) == size and size > 0:
                data = load_show_data()
                process_file(f, source, dest, default_genre, nfo_handling, data, channel, new_show_cb, prober=prober)
                save_show_data(data)
                sizes.pop(f, None)
            else:
                sizes[f] = size
        for _ in range(int(interval * 10)):
            if stop_event and stop_event.is_set():
                break
            time.sleep(0.1)
    log("Stopped watching.")


# ------------------------------------------------------------------------------------------------ downloading
def _cookie_args(cookies_file=None, cookies_from_browser=None) -> list[str]:
    """What every YouTube call of yt-dlp gets (download, details, search, playlists), as the original's
    _ytdlp_extractor_args: the JavaScript runtime by name and path (yt-dlp finds only Deno by itself, and only on
    PATH), yt-dlp's challenge solver from GitHub (--remote-components ejs:github: without it "n challenge solving
    failed" and only images are left), then the sign-in: a cookies.txt wins over a browser, because Chrome and Edge
    lock and encrypt their cookies on Windows."""
    args = []
    js, path = js_runtime()
    if js:
        args += ["--js-runtimes", f"{js}:{path}" if path else js, "--remote-components", "ejs:github"]
    if cookies_file:
        return args + ["--cookies", cookies_file]
    if cookies_from_browser:
        return args + ["--cookies-from-browser", cookies_from_browser]
    return args


def ytdlp_args(urls, source, resolution=None, container="mkv", archive_file=None, whole_playlist=False,
               cookies_from_browser=None, prefer_h264=True, cookies_file=None, extra_args=None, audio_only=False,
               audio_format="mp3", audio_quality="0", playlist_items=None, date_after=None, min_duration=None,
               max_duration=None) -> list[str]:
    """yt-dlp's arguments for the window's choices (without the program itself)."""
    args = ["--newline", "--no-colors", "--ignore-errors", "-o",
            os.path.join(source, "%(channel,uploader|Unknown)s - %(title)s [%(id)s].%(ext)s")]
    if audio_only:
        args += ["-x", "--audio-format", audio_format, "--audio-quality", audio_quality]
    else:
        h = f"[height<={resolution}]" if resolution else ""
        if prefer_h264:
            args += ["-f", f"bv*{h}[vcodec^=avc1]+ba[acodec^=mp4a]/bv*{h}[vcodec^=avc1]+ba/b{h}/bv*{h}+ba/b"]
        else:
            args += ["-f", f"bv*{h}+ba/b{h}/b"]
        args += ["--merge-output-format", container]
    if archive_file:
        args += ["--download-archive", archive_file]
    args += ["--yes-playlist"] if whole_playlist else ["--no-playlist"]
    if playlist_items:
        args += ["--playlist-items", playlist_items]
    if date_after:
        args += ["--dateafter", date_after]
    filters = []
    if min_duration:
        filters.append(f"duration >= {int(min_duration)}")
    if max_duration:
        filters.append(f"duration <= {int(max_duration)}")
    if filters:
        args += ["--match-filter", " & ".join(filters)]
    args += _cookie_args(cookies_file, cookies_from_browser)
    args += list(extra_args or [])
    return args + list(urls)


PROGRESS_RE = re.compile(r"\[download\]\s+([\d.]+)%")


def download_urls(urls, source, should_stop=lambda: False, **opts) -> tuple[int, int]:
    """Download with yt-dlp into the source folder. Progress lines become "[PHPROGRESS] 12.3%". Returns (finished,
    failed) by yt-dlp's own report."""
    exe = ytdlp()
    if not exe:
        log("yt-dlp isn't installed: the YT-DLP button downloads it.")
        return 0, len(urls)
    os.makedirs(source, exist_ok=True)
    cmd = utf8([exe] + ytdlp_args(urls, source, **opts))
    log("yt-dlp " + " ".join(cmd[1:]))
    ok = fail = 0
    bot = False
    try:
        proc = POPEN(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                     errors="replace", creationflags=NO_WINDOW, bufsize=1, env=tool_env())
    except OSError as e:
        log(f"yt-dlp couldn't start: {e}")
        return 0, len(urls)
    for line in proc.stdout:
        line = line.rstrip()
        if should_stop():
            proc.terminate()
            log("Stopped.")
            break
        m = PROGRESS_RE.search(line)
        if m:
            log(f"[PHPROGRESS] {m.group(1)}%")
            if "100%" in line or " in " in line:
                pass
            continue
        if line.startswith(("[Merger]", "[ExtractAudio]")) or "has already been downloaded" in line:
            ok += 1
        if line.startswith("ERROR:"):
            fail += 1
            if "confirm you" in line and "not a bot" in line:
                bot = True
        if line:
            log(line)
    proc.wait()
    if bot:
        log(bot_advice(opts.get("cookies_file"), opts.get("cookies_from_browser")))
    return ok, fail


def bot_advice(cookies_file=None, cookies_from_browser=None) -> str:
    """What to do when YouTube asks yt-dlp to sign in ("confirm you're not a bot")."""
    if cookies_file:
        return ("YouTube still wants a sign-in: the cookies.txt is probably out of date. Export it again from a "
                "browser where you're signed in to YouTube, and try again.")
    if cookies_from_browser in ("chrome", "edge", "brave", "opera", "vivaldi"):
        return (f"YouTube still wants a sign-in. {cookies_from_browser.title()} locks and encrypts its cookies on "
                "Windows, so yt-dlp can't read them. Export a cookies.txt instead: with a \"Get cookies.txt "
                "LOCALLY\" extension, on youtube.com while signed in; then BROWSE to it next to COOKIES (it wins over "
                "the browser) and press DOWNLOAD again.")
    if cookies_from_browser:
        return (f"YouTube still wants a sign-in: sign in to YouTube in {cookies_from_browser.title()}, then try "
                "again, or give a cookies.txt exported from it.")
    return ("YouTube wants a sign-in before it lets yt-dlp download. Export a cookies.txt from the browser you're "
            "signed in to YouTube with (a \"Get cookies.txt LOCALLY\" extension, on youtube.com), BROWSE to it next "
            "to COOKIES and press DOWNLOAD again. (Choosing chrome or edge there doesn't work on Windows: they lock "
            "their cookies; firefox does.)")


def reset_channel_archive(archive_path, url, cookies_file=None, cookies_from_browser=None, log_cb=None) -> int:
    """Take a channel's videos out of the download archive, so PULL NEW downloads them again. Returns how many."""
    out = log_cb or log
    if not archive_path or not os.path.isfile(archive_path):
        out("There's no archive yet.")
        return 0
    ids = {e["id"] for e in playlist_entries(url, cookies_file, cookies_from_browser)}
    with open(archive_path, encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    keep = [ln for ln in lines if not (len(ln.split()) == 2 and ln.split()[1] in ids)]
    with open(archive_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(keep) + ("\n" if keep else ""))
    out(f"{len(lines) - len(keep)} video(s) of {url} taken out of the archive.")
    return len(lines) - len(keep)


# ------------------------------------------------------------------------------------------------ fixing
def _extended_videos(folder):
    for v in _videos(folder):
        m = EXTENDED_RE.match(os.path.splitext(os.path.basename(v))[0])
        if m:
            yield v, m


def count_extended_videos(folder) -> int:
    return sum(1 for _ in _extended_videos(folder))


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def retitle_extended_files(folder, apply: bool = False) -> dict:
    """FIX TITLES: episode titles cleaned again (the current rules), NFO titles in step, emoji out of plots."""
    out = {"renames": [], "nfos": [], "plots": []}
    for v, m in list(_extended_videos(folder)):
        title = clean_title(clean_episode_title(m.group("title")))
        base = os.path.splitext(v)[0]
        nfo = base + ".nfo"
        new_base = os.path.join(os.path.dirname(v), f"{m.group('s')}x{m.group('e')} - {sanitize(title)} - "
                                                     f"{m.group('show')} - {m.group('genre')} - {m.group('res')} - "
                                                     f"{m.group('ch')} - {m.group('codec')} - {m.group('tail')}")
        content = _read(nfo)
        if content:
            new = re.sub(r"<title>.*?</title>", lambda _x: f"<title>{xml_escape(title)}</title>", content, count=1,
                         flags=re.S)
            plot_fixed = strip_4byte_chars(new)
            if new != content:
                out["nfos"].append(nfo)
            if plot_fixed != new:
                out["plots"].append(nfo)
            if apply and plot_fixed != content:
                _write(nfo, plot_fixed)
        if new_base != base:
            out["renames"].append((os.path.basename(v), os.path.basename(new_base) + os.path.splitext(v)[1]))
            if apply:
                for old in (v, nfo, base + "-thumb.jpg"):
                    if os.path.exists(old):
                        os.rename(old, new_base + old[len(base):])
    return out


def retitle_genre_in_folder(folder, new_genre, apply: bool = False) -> dict:
    """FIX GENRE: the genre in every extended name and every tvshow.nfo / episode NFO under the folder."""
    out = {"renames": [], "tvshows": []}
    g = sanitize(new_genre)
    for v, m in list(_extended_videos(folder)):
        if m.group("genre") == g:
            continue
        base = os.path.splitext(v)[0]
        new_base = os.path.join(os.path.dirname(v), f"{m.group('s')}x{m.group('e')} - {m.group('title')} - "
                                                     f"{m.group('show')} - {g} - {m.group('res')} - {m.group('ch')} - "
                                                     f"{m.group('codec')} - {m.group('tail')}")
        out["renames"].append((os.path.basename(v), os.path.basename(new_base) + os.path.splitext(v)[1]))
        if apply:
            nfo = base + ".nfo"
            content = _read(nfo)
            if content:
                _write(nfo, re.sub(r"<genre>.*?</genre>", lambda _x: f"<genre>{xml_escape(new_genre)}</genre>",
                                   content, flags=re.S))
            for old in (v, nfo, base + "-thumb.jpg"):
                if os.path.exists(old):
                    os.rename(old, new_base + old[len(base):])
    for root, _dirs, files in os.walk(folder):
        if "tvshow.nfo" in files:
            p = os.path.join(root, "tvshow.nfo")
            content = _read(p)
            if f"<genre>{xml_escape(new_genre)}</genre>" not in content:
                out["tvshows"].append(os.path.basename(root))
                if apply:
                    _write(p, re.sub(r"<genre>.*?</genre>", lambda _x: f"<genre>{xml_escape(new_genre)}</genre>",
                                     content, flags=re.S))
    if apply:
        data = load_show_data()
        shows = {os.path.basename(os.path.dirname(v)).lower() for v, _m in _extended_videos(folder)}
        for k in data:
            if k.lower() in shows or os.path.basename(folder).lower() == k.lower():
                data[k]["genre"] = new_genre
        save_show_data(data)
    return out


def refetch_plots_in_folder(folder, playlist_url=None, cookies_file=None, cookies_from_browser=None,
                            confirm_match_cb=None, should_stop=lambda: False) -> list[str]:
    """FIX PLOTS: each processed episode's plot from its video's YouTube description again (by the id in its NFO,
    else matched in the playlist, else searched by title on the show's channel)."""
    data = load_show_data()
    playlist = playlist_entries(playlist_url, cookies_file, cookies_from_browser) if playlist_url else None
    updated = []
    for v, m in list(_extended_videos(folder)):
        if should_stop():
            break
        nfo = os.path.splitext(v)[0] + ".nfo"
        content = _read(nfo)
        if not content:
            continue
        idm = re.search(r'<uniqueid type="youtube"[^>]*>([\w-]{11})</uniqueid>', content)
        vid = idm.group(1) if idm else extract_video_id(os.path.basename(v))
        show = m.group("show")
        if not vid and playlist:
            vid = match_in_playlist(m.group("title"), playlist, confirm_match_cb)
        if not vid:
            channel = (data.get(show.title()) or {}).get("channel")
            vid = search_youtube_by_title(f"{show} {m.group('title')}", channel, cookies_file, cookies_from_browser)
        meta = youtube_metadata(vid, cookies_file, cookies_from_browser) if vid else None
        if not meta or not meta.get("description"):
            continue
        plot = clean_description(meta["description"], m.group("title"), show)
        new = re.sub(r"<plot>.*?</plot>", lambda _x: f"<plot>{xml_escape(plot)}</plot>", content, count=1, flags=re.S)
        if not idm:
            new = new.replace("</file>", f'</file>\n    <uniqueid type="youtube" default="true">{vid}</uniqueid>', 1)
        if new != content:
            _write(nfo, new)
            updated.append(nfo)
            log(f"Plot updated: {os.path.basename(v)}")
    return updated


def _duration(video) -> int | None:
    content = _read(os.path.splitext(video)[0] + ".nfo")
    m = re.search(r"<durationinseconds>(\d+)</durationinseconds>", content)
    if m and int(m.group(1)) > 0:
        return int(m.group(1))
    info = stream_info(video)
    return info["video"]["duration_seconds"] if info and info["video"]["duration_seconds"] else None


def find_episodes_by_duration(folder, min_seconds=None, max_seconds=None) -> tuple[list, int]:
    """PRUNE: episodes shorter than min_seconds or longer than max_seconds: ([(name, path, seconds)], unknown)."""
    matches, unknown = [], 0
    for v in _videos(folder):
        d = _duration(v)
        if d is None:
            unknown += 1
            continue
        if (min_seconds and d < min_seconds) or (max_seconds and d > max_seconds):
            matches.append((os.path.basename(v), v, d))
    return matches, unknown


def delete_episode_files(video_path) -> bool:
    """A video and the files named after it (NFO, thumb)."""
    base = os.path.splitext(video_path)[0]
    ok = True
    for p in (video_path, base + ".nfo", base + "-thumb.jpg", base + "-thumb.png"):
        if os.path.exists(p):
            try:
                os.remove(p)
            except OSError:
                ok = False
    return ok


def sanitize_existing_nfos(root_folder) -> list[str]:
    """Emoji out of every NFO under a folder (Kodi MySQL error 1366); the episode NFOs changed, by name."""
    changed = []
    for dirpath, _dirs, files in os.walk(root_folder):
        for name in files:
            if name.lower().endswith(".nfo"):
                p = os.path.join(dirpath, name)
                text = _read(p)
                clean = strip_4byte_chars(text)
                if clean != text:
                    _write(p, clean)
                    if name.lower() != "tvshow.nfo":
                        changed.append(os.path.splitext(name)[0])
    return changed


def kodi_refresh_changed(changed_bases, host, port=8080, user=None, password=None) -> int:
    """Make Kodi re-read the cleaned episode NFOs (JSON-RPC; Kodi's "Allow remote control via HTTP")."""
    import base64

    def rpc(method, params=None):
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}).encode()
        req = urllib.request.Request(f"http://{host}:{port}/jsonrpc", data=body,
                                     headers={"Content-Type": "application/json"})
        if user:
            req.add_header("Authorization", "Basic " + base64.b64encode(f"{user}:{password or ''}".encode()).decode())
        with urllib.request.urlopen(req, timeout=15) as r:  # noqa: S310 - the user's own Kodi
            data = json.loads(r.read().decode())
        if "error" in data:
            raise RuntimeError(data["error"])
        return data.get("result")

    by_base = {os.path.splitext(os.path.basename(e.get("file", "")))[0]: e["episodeid"]
               for e in (rpc("VideoLibrary.GetEpisodes", {"properties": ["file"]}) or {}).get("episodes", [])}
    n = 0
    for b in changed_bases:
        if b in by_base:
            rpc("VideoLibrary.RefreshEpisode", {"episodeid": by_base[b], "ignorenfo": False})
            n += 1
    return n
