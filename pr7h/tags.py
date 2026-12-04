"""Music tags (no Qt), through mutagen: reading and writing tags and cover art for MP3, FLAC, M4A, OGG / Opus and the
rest, tag <-> filename patterns, and the renames they make. Ported from the original's TagManager.

Fixes from the original: on MP3s, Comment, BPM, Record Label, Copyright, Conductor, Mood and Encoded By are written
(the original only wrote nine frames and dropped the rest without a word); a cover keeps its real type (PNG stays
PNG); tag -> filename renames can't overwrite (they go through rename.run) and can be undone."""

from __future__ import annotations

import base64
import os
import re

AUDIO_EXTS = (".mp3", ".flac", ".m4a", ".mp4", ".ogg", ".opus", ".wma", ".wav", ".aiff", ".ape", ".aac")
# our field -> what mutagen's easy interface calls it
FIELDS = ["title", "artist", "album", "albumartist", "date", "tracknumber", "discnumber", "genre", "comment",
          "composer", "bpm", "copyright", "encodedby", "mood", "conductor", "publisher"]
EASY_NAME = {"publisher": "organization"}
ALIASES = {"year": "date", "track": "tracknumber", "disc": "discnumber", "label": "publisher"}
LABELS = {"title": "Title", "artist": "Artist", "album": "Album", "albumartist": "Album Artist", "date": "Year",
          "tracknumber": "Track", "discnumber": "Disc", "genre": "Genre", "comment": "Comment", "composer": "Composer",
          "bpm": "BPM", "copyright": "Copyright", "encodedby": "Encoded By", "mood": "Mood", "conductor": "Conductor",
          "publisher": "Record Label"}
MULTI_SPLIT = re.compile(r"\s*[;/,]\s*")
_registered = False


class TagError(Exception):
    """Shown to the user as it is."""


def is_audio(path: str) -> bool:
    return os.path.splitext(path)[1].lower() in AUDIO_EXTS


def _register():
    """EasyID3 has no "comment": the original's MP3 comments were never written. Register it (COMM, English)."""
    global _registered
    if _registered:
        return
    from mutagen.easyid3 import EasyID3
    from mutagen.id3 import COMM

    def get(id3, key):
        return [t for f in id3.getall("COMM") for t in f.text if f.desc == ""] or \
               [t for f in id3.getall("COMM") for t in f.text]

    def set_(id3, key, value):
        id3.delall("COMM")
        id3.add(COMM(encoding=3, lang="eng", desc="", text=list(value)))

    def delete(id3, key):
        id3.delall("COMM")

    EasyID3.RegisterKey("comment", get, set_, delete)
    # TMOO is an ID3v2.4 frame: saved as v2.3 (what older players read, as the original saved) it would be dropped.
    # TXXX:MOOD survives v2.3, and Mp3tag / foobar2000 read it as Mood.
    EasyID3.RegisterTXXXKey("mood", "MOOD")
    _registered = True


def _open(path: str, easy: bool = True):
    import mutagen
    _register()
    try:
        audio = mutagen.File(path, easy=easy)
    except Exception as e:  # noqa: BLE001 - mutagen raises many kinds for a broken file
        raise TagError(f"{os.path.basename(path)} can't be read: {e}") from e
    if audio is None:
        raise TagError(f"{os.path.basename(path)} isn't a music file mutagen knows.")
    return audio


def read_tags(path: str) -> dict:
    """{field: text} (lists joined with "; "), plus year / track / disc and _duration, _bitrate, _samplerate."""
    audio = _open(path)
    out = {}
    tags = audio.tags or {}
    for f in FIELDS:
        try:
            v = tags.get(EASY_NAME.get(f, f))
        except Exception:  # noqa: BLE001 - a format without the key
            v = None
        if v:
            out[f] = "; ".join(str(x) for x in v) if isinstance(v, list) else str(v)
    out["year"] = out.get("date", "")[:4]
    out["track"] = out.get("tracknumber", "").split("/")[0]
    out["disc"] = out.get("discnumber", "").split("/")[0]
    info = getattr(audio, "info", None)
    out["_duration"] = float(getattr(info, "length", 0) or 0)
    out["_bitrate"] = int(getattr(info, "bitrate", 0) or 0)
    out["_samplerate"] = int(getattr(info, "sample_rate", 0) or 0)
    return out


def write_tags(path: str, values: dict) -> list[str]:
    """Set fields (an empty value takes the field away). Returns the fields this format can't hold (left out)."""
    audio = _open(path)
    if audio.tags is None:
        try:
            audio.add_tags()
        except Exception:  # noqa: BLE001
            pass
    skipped = []
    for key, value in values.items():
        f = ALIASES.get(key, key)
        if f.startswith("_") or f not in FIELDS:
            continue
        name = EASY_NAME.get(f, f)
        value = "" if value is None else str(value).strip()
        try:
            if value:
                audio[name] = value
            elif name in audio:
                del audio[name]
        except (KeyError, ValueError, TypeError):
            skipped.append(f)
    try:
        if type(audio).__name__ == "EasyMP3" or path.lower().endswith(".mp3"):
            audio.save(v2_version=3)
        else:
            audio.save()
    except Exception as e:  # noqa: BLE001
        raise TagError(f"{os.path.basename(path)} can't be saved: {e}") from e
    return skipped


def remove_all_tags(path: str) -> None:
    audio = _open(path, easy=False)
    try:
        audio.delete()
    except Exception as e:  # noqa: BLE001
        raise TagError(f"{os.path.basename(path)}: {e}") from e


# ------------------------------------------------------------------------------------------------ covers
def mime_of(data: bytes) -> str:
    return "image/png" if data[:8] == b"\x89PNG\r\n\x1a\n" else "image/jpeg"


def read_cover(path: str) -> bytes | None:
    audio = _open(path, easy=False)
    tags = audio.tags
    if tags is None:
        pics = getattr(audio, "pictures", None)
        return pics[0].data if pics else None
    name = type(audio).__name__
    if hasattr(tags, "getall"):                                      # ID3
        frames = tags.getall("APIC")
        front = [f for f in frames if f.type == 3]
        return (front or frames)[0].data if frames else None
    if name == "FLAC":
        return audio.pictures[0].data if audio.pictures else None
    if "covr" in tags:
        return bytes(tags["covr"][0])
    for key in ("metadata_block_picture", "METADATA_BLOCK_PICTURE"):
        if key in tags:
            from mutagen.flac import Picture
            return Picture(base64.b64decode(tags[key][0])).data
    return None


def _picture(data: bytes):
    from mutagen.flac import Picture
    pic = Picture()
    pic.type, pic.mime, pic.desc, pic.data = 3, mime_of(data), "Cover", data
    try:
        from io import BytesIO
        from PIL import Image
        im = Image.open(BytesIO(data))
        pic.width, pic.height, pic.depth = im.width, im.height, 24
    except Exception:  # noqa: BLE001 - size is optional
        pass
    return pic


def write_cover(path: str, data: bytes | None) -> None:
    """Put a cover in (replacing any), or take it away (None)."""
    audio = _open(path, easy=False)
    name = type(audio).__name__
    try:
        if name in ("MP3", "AIFF", "WAVE") or path.lower().endswith(".mp3"):
            from mutagen.id3 import APIC
            if audio.tags is None:
                audio.add_tags()
            audio.tags.delall("APIC")
            if data:
                audio.tags.add(APIC(encoding=3, mime=mime_of(data), type=3, desc="Cover", data=data))
            audio.save(v2_version=3) if name == "MP3" else audio.save()
        elif name == "FLAC":
            audio.clear_pictures()
            if data:
                audio.add_picture(_picture(data))
            audio.save()
        elif name in ("MP4", "M4A"):
            from mutagen.mp4 import MP4Cover
            if audio.tags is None:
                audio.add_tags()
            if data:
                fmt = MP4Cover.FORMAT_PNG if mime_of(data) == "image/png" else MP4Cover.FORMAT_JPEG
                audio.tags["covr"] = [MP4Cover(data, imageformat=fmt)]
            elif "covr" in audio.tags:
                del audio.tags["covr"]
            audio.save()
        elif name in ("OggVorbis", "OggOpus", "OggFLAC"):
            for key in ("metadata_block_picture", "METADATA_BLOCK_PICTURE"):
                if key in audio.tags:
                    del audio.tags[key]
            if data:
                audio.tags["metadata_block_picture"] = [base64.b64encode(_picture(data).write()).decode("ascii")]
            audio.save()
        else:
            raise TagError(f"{os.path.basename(path)}: covers can't be put in this kind of file.")
    except TagError:
        raise
    except Exception as e:  # noqa: BLE001
        raise TagError(f"{os.path.basename(path)}: {e}") from e


# ------------------------------------------------------------------------------------------------ patterns
PLACEHOLDERS = ("artist", "title", "album", "albumartist", "year", "track", "disc", "genre", "composer", "comment")
PRESETS = [("%artist% - %title%", "Artist - Title"), ("%track%. %title%", "01. Title"),
           ("%track% - %artist% - %title%", "01 - Artist - Title"),
           ("%artist% - %album% - %track% - %title%", "Full")]


def _value(tags: dict, name: str, filename: str = "") -> str:
    if name == "_filename":
        return filename
    if name == "track":
        t = (tags.get("track") or tags.get("tracknumber", "")).split("/")[0].strip()
        return t.zfill(2) if t.isdigit() else t
    if name == "disc":
        return (tags.get("disc") or tags.get("discnumber", "")).split("/")[0].strip()
    if name == "year":
        return (tags.get("year") or tags.get("date", ""))[:4]
    return str(tags.get(ALIASES.get(name, name), tags.get(name, "")) or "")


def tags_to_name(tags: dict, pattern: str, filename: str = "") -> str:
    """A new file name (no extension) from the tags: "%artist% - %title%". Missing tags leave nothing; characters
    Windows refuses become "_"; empty when nothing's left."""
    name = re.sub(r"%(\w+)%", lambda m: _value(tags, m.group(1), filename), pattern)
    name = re.sub(r'[<>:"/\\|?*]', "_", name)
    name = re.sub(r"\s+", " ", name).strip(" -_.")
    return name


def name_to_tags(filename: str, pattern: str) -> dict | None:
    """Tags read out of a file name with a pattern ("%track% - %title%"); None when it doesn't fit."""
    stem = os.path.splitext(os.path.basename(filename))[0]
    parts = re.split(r"(%\w+%)", pattern)
    rx = ""
    for p in parts:
        m = re.fullmatch(r"%(\w+)%", p)
        if not m:
            rx += re.escape(p)
            continue
        name = m.group(1)
        if name == "year":
            rx += r"(?P<year>\d{4})"
        elif name in ("track", "disc"):
            rx += rf"(?P<{name}>\d+)"
        elif name == "_filename":
            rx += r"(?P<_filename>.+?)"
        else:
            rx += rf"(?P<{name}>.+?)"
    try:
        m = re.fullmatch(rx, stem)
    except re.error:
        return None
    if not m:
        return None
    return {k: v.strip() for k, v in m.groupdict().items() if v and not k.startswith("_")}


def rename_pairs(files: list[str], pattern: str) -> list[tuple[str, str]]:
    """(old, new) for "tag -> filename"; files whose tags give nothing are left as they are."""
    out = []
    for f in files:
        try:
            t = read_tags(f)
        except TagError:
            continue
        stem, ext = os.path.splitext(os.path.basename(f))
        new = tags_to_name(t, pattern, stem)
        if new and new + ext != os.path.basename(f):
            out.append((f, os.path.join(os.path.dirname(f), new + ext)))
    return out


def split_multi(text: str) -> list[str]:
    return [x for x in MULTI_SPLIT.split(text or "") if x]
