"""Raw SBG recordings - SBGData/<yymmdd>/<session>/*.000, .001 ... and the .json.

Two jobs, both read-only:
- scan_zeros(): read every byte of a file and find where the real data stops.
  A file that is all zeros, or real data and then zeros, was not written
  properly by the recorder (Batch007, Oct 19).
- utc_range(): the first and last GPS time in a recording file, read from the
  sbgECom UTC frames at the start and end of the good data. Only two small
  windows are parsed, never the whole file.

sbgECom frame: FF 5A | msg | class | len (u16 LE) | payload | crc (u16) | 33.
UTC time is msg 2, class 0; the payload starts with
timestamp u32, status u16, year u16, month, day, hour, minute, second (i8 each),
nanosecond i32.
"""

from __future__ import annotations

import calendar
import re
import struct
from pathlib import Path

from qcdata.core.model import FileScan, RunId, SbgSession

CHUNK = 4 * 1024 * 1024
WINDOW = 2 * 1024 * 1024
_UTC_SYNC = b"\xff\x5a\x02\x00"
_UTC_HEAD = struct.Struct("<IHHbbbbbi")
PART_RE = re.compile(r"\.(\d{3})$")


def scan_zeros(path: Path, chunk: int = CHUNK) -> tuple[int, int]:
    """(size, good_bytes) - good_bytes is the offset just past the last byte
    that isn't zero. Reads every byte."""
    size = 0
    good = 0
    with open(path, "rb") as fh:
        while True:
            buf = fh.read(chunk)
            if not buf:
                break
            if buf.count(0) != len(buf):
                good = size + len(buf.rstrip(b"\x00"))
            size += len(buf)
    return size, good


def utc_frames(buf: bytes) -> list[float]:
    """UTC epoch seconds of every valid UTC frame in a block of recording data."""
    out: list[float] = []
    i = buf.find(_UTC_SYNC)
    while i != -1:
        if i + 6 + _UTC_HEAD.size <= len(buf):
            length = buf[i + 4] | (buf[i + 5] << 8)
            end = i + 6 + length + 2
            if 21 <= length <= 64 and (end >= len(buf) or buf[end] == 0x33):
                _, _, y, mo, d, h, mi, s, ns = _UTC_HEAD.unpack_from(buf, i + 6)
                if (2015 <= y <= 2100 and 1 <= mo <= 12 and 1 <= d <= 31 and 0 <= h <= 23
                        and 0 <= mi <= 59 and 0 <= s <= 60 and 0 <= ns < 1_000_000_000):
                    out.append(calendar.timegm((y, mo, d, h, mi, s)) + ns / 1e9)
        i = buf.find(_UTC_SYNC, i + 1)
    return out


def utc_range(path: Path, good_bytes: int, window: int = WINDOW) -> tuple[float | None, float | None]:
    """(first, last) GPS time in the good part of a recording file."""
    if good_bytes <= 0:
        return None, None
    with open(path, "rb") as fh:
        head = utc_frames(fh.read(min(window, good_bytes)))
        start = max(0, good_bytes - window)
        fh.seek(start)
        tail = utc_frames(fh.read(good_bytes - start))
    first = head[0] if head else (tail[0] if tail else None)
    last = tail[-1] if tail else (head[-1] if head else None)
    return first, last


def scan_file(path: Path, *, with_utc: bool = False) -> FileScan:
    path = Path(path)
    m = PART_RE.search(path.name)
    part = int(m.group(1)) if m else None
    try:
        size, good = scan_zeros(path)
        first, last = utc_range(path, good) if (with_utc and part is not None) else (None, None)
    except OSError as exc:
        return FileScan(path, part, 0, 0, None, None, error=exc.strerror or str(exc))
    return FileScan(path, part, size, good, first, last)


def scan_session(run: RunId, folder: Path) -> SbgSession:
    """Every recording file (.000, .001 ...) and the .json of one session folder."""
    folder = Path(folder)
    parts: list[FileScan] = []
    json_scan: FileScan | None = None
    try:
        names = sorted(p for p in folder.iterdir() if p.is_file())
    except OSError:
        names = []
    for p in names:
        if PART_RE.search(p.name):
            parts.append(scan_file(p, with_utc=True))
        elif p.suffix.lower() == ".json":
            json_scan = scan_file(p)
    parts.sort(key=lambda f: f.part)
    have = {f.part for f in parts}
    missing = [n for n in range(max(have) + 1) if n not in have] if have else []
    return SbgSession(run=run, folder=folder, files=parts, json=json_scan, missing_parts=missing)


DATALOGGER_FILES = ("eventOutA.txt", "utcTime.txt", "nav.txt", "diag.txt")


def scan_datalogger(folder: Path) -> list[FileScan]:
    """Zero scan of the DataLogger files the processing needs."""
    out = []
    for name in DATALOGGER_FILES:
        p = Path(folder) / name
        if p.is_file():
            out.append(scan_file(p))
    return out
