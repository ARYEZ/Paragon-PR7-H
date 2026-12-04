"""Music tags for the MUSIC section (no Qt): its view of PR7-H's one tag engine, pr7h/tagger/tags.py (PR7-L's, moved
into PR7-H in 0.8.0). The section speaks in lower-case names (title, tracknumber, publisher ...); the engine in
Mp3tag's (TITLE, TRACK, LABEL ...) and writes every format the way Mp3tag and Picard do, changing only the fields
it's given. Tag <-> filename patterns and the renames they make are here too (ported from the original's
TagManager).

Every write takes `snaps`: a list that gets each file's whole tag as it was (once per file), so the window can put
them back with Undo (Ctrl+Z), as the TAGS section does.

Fixes from the original: on MP3s, Comment, BPM, Record Label, Copyright, Conductor, Mood and Encoded By are written
(the original only wrote nine frames); a cover keeps its real type (PNG stays PNG); tag -> filename renames can't
overwrite (they go through rename.run) and can be undone."""

from __future__ import annotations

import os
import re

from .tagger import tags as engine

AUDIO_EXTS = tuple(sorted(engine.AUDIO_EXTENSIONS))
FIELDS = ["title", "artist", "album", "albumartist", "date", "tracknumber", "discnumber", "genre", "comment",
          "composer", "bpm", "copyright", "encodedby", "mood", "conductor", "publisher",
          "musicbrainz_albumid", "musicbrainz_trackid", "musicbrainz_releasetrackid", "musicbrainz_artistid",
          "musicbrainz_albumartistid", "musicbrainz_releasegroupid"]
# our field -> the engine's (Mp3tag's) name
ENGINE_NAME = {"date": "YEAR", "tracknumber": "TRACK", "publisher": "LABEL"}
# read as well, for files tagged before (mutagen's easy interface wrote the label as ORGANIZATION in FLAC / Ogg)
ALSO_READ = {"publisher": ("ORGANIZATION", "PUBLISHER")}
MULTI_VALUED = {"genre", "publisher",          # chips in the Tag Editor: several values, not one "Rock; Pop" text
                "musicbrainz_artistid", "musicbrainz_albumartistid"}   # one id per credited artist, as Picard writes
ALIASES = {"year": "date", "track": "tracknumber", "disc": "discnumber", "label": "publisher"}
LABELS = {"title": "Title", "artist": "Artist", "album": "Album", "albumartist": "Album Artist", "date": "Year",
          "tracknumber": "Track", "discnumber": "Disc", "genre": "Genre", "comment": "Comment", "composer": "Composer",
          "bpm": "BPM", "copyright": "Copyright", "encodedby": "Encoded By", "mood": "Mood", "conductor": "Conductor",
          "publisher": "Record Label"}
MULTI_SPLIT = re.compile(r"\s*[;/,]\s*")


class TagError(Exception):
    """Shown to the user as it is."""


def is_audio(path: str) -> bool:
    return os.path.splitext(path)[1].lower() in engine.AUDIO_EXTENSIONS


def _name(field: str) -> str:
    return ENGINE_NAME.get(field, field.upper())


def options() -> engine.WriteOptions:
    """How tags are written, for the whole of PR7-H: the TAGS section's Options (ID3v2.3 + ID3v1 by default)."""
    try:
        from .tagger import settings
        return engine.WriteOptions(id3v2_version=settings.get_int("id3v2_version", 3),
                                   id3v1=settings.get_bool("id3v1", True),
                                   preserve_mtime=settings.get_bool("preserve_mtime", False))
    except Exception:  # noqa: BLE001 - no settings (no Qt): Mp3tag's defaults
        return engine.WriteOptions()


def _read(path: str) -> engine.TagFile:
    try:
        return engine.read(path)
    except engine.UnsupportedFile as e:
        raise TagError(f"{os.path.basename(path)} isn't a music file PR7-H can read.") from e
    except Exception as e:  # noqa: BLE001 - mutagen raises many kinds for a broken file
        raise TagError(f"{os.path.basename(path)} can't be read: {e}") from e


def _snap(path: str, snaps: list | None) -> None:
    if snaps is not None and all(os.path.normcase(s.path) != os.path.normcase(path) for s in snaps):
        try:
            snaps.append(engine.snapshot(path))
        except Exception:  # noqa: BLE001 - the save itself reports a file that can't be read
            pass


def read_tags(path: str) -> dict:
    """{field: text} (several values joined with "; "), plus year / track / disc and _duration, _bitrate,
    _samplerate."""
    tf = _read(path)
    out = {}
    for f in FIELDS:
        values = tf.fields.get(_name(f)) or next((tf.fields[k] for k in ALSO_READ.get(f, ()) if tf.fields.get(k)), [])
        if values:
            out[f] = "; ".join(values)
    out["year"] = out.get("date", "")[:4]
    out["track"] = out.get("tracknumber", "").split("/")[0]
    out["disc"] = out.get("discnumber", "").split("/")[0]
    out["_duration"] = float(tf.info.length or 0)
    out["_bitrate"] = int(tf.info.bitrate or 0)
    out["_samplerate"] = int(tf.info.sample_rate or 0)
    return out


def write_tags(path: str, values: dict, snaps: list | None = None) -> list[str]:
    """Set fields (an empty value takes the field away); the rest of the tag stays as it is. Returns the fields this
    format can't hold (left out): an MP4 keeps BPM only as a number."""
    changes, skipped = {}, []
    for key, value in values.items():
        f = ALIASES.get(key, key)
        if f.startswith("_") or f not in FIELDS:
            continue
        text = "" if value is None else str(value).strip()
        parts = [p for p in re.split(r"\s*;\s*", text) if p] if f in MULTI_VALUED else ([text] if text else [])
        if f == "bpm" and parts and not parts[0].isdigit() and path.lower().endswith((".m4a", ".mp4", ".m4b")):
            skipped.append(f)
            continue
        changes[_name(f)] = parts or None
        for old in ALSO_READ.get(f, ()):
            changes.setdefault(old, None)        # the label written the old way goes, so it isn't read twice
    if not changes:
        return skipped
    _snap(path, snaps)
    try:
        engine.save(path, changes, None, options())
    except engine.UnsupportedFile as e:
        raise TagError(f"{os.path.basename(path)} isn't a music file PR7-H can write.") from e
    except Exception as e:  # noqa: BLE001
        raise TagError(f"{os.path.basename(path)} can't be saved: {e}") from e
    return skipped


def remove_all_tags(path: str, snaps: list | None = None) -> None:
    _snap(path, snaps)
    try:
        engine.remove_tags(path, options())
    except Exception as e:  # noqa: BLE001
        raise TagError(f"{os.path.basename(path)}: {e}") from e


# ------------------------------------------------------------------------------------------------ covers
def mime_of(data: bytes) -> str:
    return engine.image_mime(data)


def read_cover(path: str) -> bytes | None:
    """The front cover (or the first picture when none is marked front)."""
    pics = _read(path).pictures
    front = next((p for p in pics if p.type == engine.FRONT), pics[0] if pics else None)
    return front.data if front else None


def write_cover(path: str, data: bytes | None, snaps: list | None = None) -> None:
    """Put a front cover in (replacing the front cover; other pictures stay), or take every picture away (None)."""
    keep = [p for p in _read(path).pictures if p.type != engine.FRONT] if data else []
    pictures = ([engine.Picture(data, type=engine.FRONT, desc="Cover")] if data else []) + keep
    _snap(path, snaps)
    try:
        engine.save(path, {}, pictures, options())
    except Exception as e:  # noqa: BLE001
        raise TagError(f"{os.path.basename(path)}: covers can't be put in this file ({e}).") from e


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
