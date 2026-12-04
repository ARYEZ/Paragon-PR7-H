"""Real files for tests and screenshots: an MP3 with ID3 tags (silent MPEG frames written by hand, tagged with
mutagen) and a JPEG with EXIF (Pillow)."""
from __future__ import annotations

from pathlib import Path

# One MPEG-1 Layer III frame: 128 kbit/s, 44.1 kHz, no padding -> 417 bytes (header + silence).
FRAME = bytes([0xFF, 0xFB, 0x90, 0x64]) + bytes(413)


def mp3(path, seconds: float = 1.0, **tags) -> Path:
    """A playable silent MP3 with EasyID3 tags (title, artist, album, date, tracknumber, genre ...)."""
    path = Path(path)
    frames = max(1, int(seconds * 44100 / 1152))
    path.write_bytes(FRAME * frames)
    if tags:
        from mutagen.easyid3 import EasyID3
        from mutagen.id3 import ID3NoHeaderError
        try:
            t = EasyID3(str(path))
        except ID3NoHeaderError:
            t = EasyID3()
        for k, v in tags.items():
            t[k] = str(v)
        t.save(str(path))
    return path


def jpeg(path, taken: str = "2024:07:14 18:30:05", model: str = "PR7 Camera", size=(64, 48)) -> Path:
    """A small JPEG whose EXIF says when it was taken and by which camera."""
    from PIL import Image
    path = Path(path)
    img = Image.new("RGB", size, (200, 40, 50))
    exif = Image.Exif()
    exif[0x0110] = model                   # Model
    exif[0x010F] = "Paragon"               # Make
    exif[0x0132] = taken                   # DateTime
    exif.get_ifd(0x8769)[0x9003] = taken   # DateTimeOriginal, in the Exif sub-IFD
    img.save(str(path), "JPEG", exif=exif)
    return path
