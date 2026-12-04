"""Shared SBG time and distance helpers for C18-C21.

- Odo: wheel speed (odometer.txt) turned into "how far did the van move
  between these two moments".
- run_time(): when a session ran, in GPS time (UTC).
- recorded_spans(): the stretches of time the raw SBG recordings really hold.
"""

from __future__ import annotations

import bisect
import statistics
from dataclasses import dataclass
from datetime import datetime, timezone

from qcdata.core.loader import DayData, RunData, run_start_pc
from qcdata.core.model import FileScan, SbgSession
from qcdata.core.parsers.sbg import UtcConverter
from qcdata.core.photo_times import naive_epoch


def hms(utc: float | None) -> str:
    if utc is None:
        return "unknown"
    return datetime.fromtimestamp(utc, timezone.utc).strftime("%H:%M:%S")


def mb(n: int) -> str:
    return f"{n / 1_048_576:.1f} MB"


class Odo:
    """Distance travelled, from the SBG wheel speed, on the GPS clock."""

    def __init__(self, rd: RunData):
        self.t: list[float] = []
        self.cum: list[float] = []
        sbg = rd.sbg
        if not (sbg and sbg.odometer and len(sbg.utc_table) >= 2):
            return
        conv = UtcConverter(sbg.utc_table)
        total, prev_t, prev_v = 0.0, None, 0.0
        for dev, v in sbg.odometer:
            u = conv.to_utc(dev)
            if u is None or (prev_t is not None and u <= prev_t):
                continue
            v = abs(v)
            if prev_t is not None:
                total += (u - prev_t) * (v + prev_v) / 2
            self.t.append(u)
            self.cum.append(total)
            prev_t, prev_v = u, v

    def __bool__(self) -> bool:
        return len(self.t) >= 2

    @property
    def start(self) -> float:
        return self.t[0]

    @property
    def end(self) -> float:
        return self.t[-1]

    def _at(self, u: float) -> float:
        if u <= self.t[0]:
            return 0.0
        if u >= self.t[-1]:
            return self.cum[-1]
        j = bisect.bisect_right(self.t, u)
        a, b = self.t[j - 1], self.t[j]
        return self.cum[j - 1] + (self.cum[j] - self.cum[j - 1]) * (u - a) / (b - a)

    def dist(self, t0: float, t1: float) -> float:
        """Metres the van moved between two moments (0 if t1 is not after t0)."""
        return max(0.0, self._at(t1) - self._at(t0)) if t1 > t0 else 0.0


def severity_for(metres: float, warn_m: float, fail_m: float):
    from qcdata.core.model import Severity

    if metres > fail_m:
        return Severity.FAIL
    return Severity.WARN if metres > warn_m else None


# ------------------------------------------------------------------ run times
def pc_to_utc_offset(day: DayData) -> float | None:
    """Seconds to add to a folder-name time (PC clock) to get GPS time, taken
    from every folder of the day whose first record time is known."""
    samples: list[float] = []
    for rd in day.runs.values():
        if rd.sbg and rd.sbg.utc_table:
            samples.append(rd.sbg.utc_table[0][1] - naive_epoch(run_start_pc(rd.sbg.folder_run)))
    for s in day.sbg_sessions:
        first = next((f.first_utc for f in s.files if f.first_utc is not None and f.part == 0), None)
        if first is not None:
            samples.append(first - naive_epoch(run_start_pc(s.run)))
    return statistics.median(samples) if samples else None


@dataclass(frozen=True)
class RunTime:
    start: float
    end: float
    estimated: bool      # True = worked out from the session name, not from utcTime.txt


def run_time(rd: RunData, day: DayData, offset: float | None) -> RunTime | None:
    if rd.sbg and len(rd.sbg.utc_table) >= 1:
        return RunTime(rd.sbg.utc_table[0][1], rd.sbg.utc_table[-1][1], False)
    if offset is None:
        return None
    start = naive_epoch(run_start_pc(rd.run)) + offset
    return RunTime(start, start, True)


# ------------------------------------------------------------------ recordings
def is_damaged(f: FileScan, tail_min_bytes: int) -> bool:
    return f.error is not None or f.all_zero or (f.size > 0 and f.zero_tail >= tail_min_bytes)


def recorded_spans(sessions: list[SbgSession], tail_min_bytes: int, join_s: float = 2.0
                   ) -> list[tuple[float, float]]:
    """Merged stretches of GPS time held by recording files that are whole.
    A file with zeros in it is left out: Batch007 showed the processing can't
    use any of such a file, not even the part before the zeros."""
    spans = sorted((f.first_utc, f.last_utc) for s in sessions for f in s.files
                   if not is_damaged(f, tail_min_bytes) and f.first_utc is not None and f.last_utc is not None)
    out: list[tuple[float, float]] = []
    for a, b in spans:
        if out and a <= out[-1][1] + join_s:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def uncovered_s(rt: RunTime, spans: list[tuple[float, float]], tol: float) -> float:
    """Seconds of the run that no good recording holds (after the tolerance)."""
    if rt.end <= rt.start:
        return 0.0 if any(a - tol <= rt.start <= b + tol for a, b in spans) else 1.0
    covered = sum(max(0.0, min(rt.end, b + tol) - max(rt.start, a - tol)) for a, b in spans)
    return max(0.0, (rt.end - rt.start) - covered)


def owner_session(rd: RunData, sessions: list[SbgSession]) -> SbgSession | None:
    """The recording that was running when the session started: the latest one
    whose folder name (start time) is not after the session's."""
    before = [s for s in sessions if s.run <= rd.run]
    return max(before, key=lambda s: s.run) if before else None
