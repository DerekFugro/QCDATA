"""C21 - an SBG recording covers every session.

A session's time (first to last record of its utcTime.txt) must fall inside a
raw SBG recording that is whole. If it doesn't, the session gets no GPS and
that can't be fixed later (Batch007: Oct 20, 14 sessions; Oct 22, one).
Also flags empty recording folders and a missing hourly file.
"""

from __future__ import annotations

from qcdata.core.checks._sbgtime import (hms, is_damaged, owner_session, pc_to_utc_offset,
                                         recorded_spans, run_time, uncovered_s)
from qcdata.core.checks.base import Check, register, cap, rd_label
from qcdata.core.model import Severity


@register
class C21SbgCovers(Check):
    id, title = "C21", "An SBG recording covers every session"

    def run(self, ctx):
        d, t = ctx.day, ctx.cfg.thresholds
        if not d.sbg_scanned or not d.sbg_day_dir_present:
            return []                                  # C11 reports a missing SBG folder
        out = []
        runs = [rd for rd in ctx.checked_runs if rd.sbg is not None]
        if not d.sbg_sessions:
            if runs:
                out.append(self.crew(ctx, Severity.WARN, None, "",
                    f"No SBG recording folders for {d.day} were found, so QCDATA can't tell whether the "
                    f"{len(runs)} session(s) have GPS.",
                    f"SBGData/{d.day[2:]} has DataLogger folders but no raw session folders.",
                    "If the SBG recordings weren't copied, copy them and check again. If they aren't on the "
                    "buggy either, tell the office before you leave the area."))
            return out

        tail_min = t.sbg_zero_tail_kb * 1024
        for s in d.sbg_sessions:
            if s.empty:
                out.append(self.crew(ctx, Severity.WARN, None, s.run.value,
                    f"SBG recording folder {s.run} is empty - nothing was recorded in it.",
                    f"{s.folder}: no .000 file.",
                    "If sessions were collected while it should have been recording, they have no GPS. "
                    "See the sessions listed as having no SBG recording."))
            if s.missing_parts:
                parts = ", ".join(f".{n:03d}" for n in s.missing_parts)
                out.append(self.crew(ctx, Severity.WARN, None, s.run.value,
                    f"SBG recording {s.run} is missing an hourly file ({parts}).",
                    f"{s.folder}: parts present {[f.part for f in s.files]}, missing {s.missing_parts}.",
                    "Copy the SBG recording again. If the file isn't on the buggy, tell the office."))

        spans = recorded_spans(d.sbg_sessions, tail_min)
        offset = pc_to_utc_offset(d)
        for rd in runs:
            rt = run_time(rd, d, offset)
            if rt is None:
                continue
            lost = uncovered_s(rt, spans, t.sbg_cover_tolerance_s)
            if lost <= 0:
                continue
            label = cap(rd_label(rd))
            own = owner_session(rd, d.sbg_sessions)
            when = (f"about {hms(rt.start)} UTC" if rt.estimated
                    else f"{hms(rt.start)} to {hms(rt.end)} UTC")
            good = [f for f in own.files if not is_damaged(f, tail_min) and f.last_utc] if own else []
            if own is None:
                why = "No SBG recording had been started."
            elif own.empty:
                why = f"The SBG recording folder {own.run} is empty."
            elif all(f.all_zero for f in own.files):
                why = f"The SBG recording {own.run} for that time is full of zeros."
            elif any(is_damaged(f, tail_min) for f in own.files):
                why = f"The SBG recording {own.run} for that time is damaged (it turns to zeros part way)."
            elif good and good[-1].last_utc < rt.end:
                why = (f"The SBG recording {own.run} ended at {hms(good[-1].last_utc)} UTC, before this "
                       f"session {'started' if good[-1].last_utc < rt.start else 'ended'}.")
            else:
                why = f"The SBG recording {own.run} doesn't hold that time."
            whole = rt.estimated or lost >= (rt.end - rt.start) - 1
            part = "" if whole else f" for {lost:.0f} s of it"
            secs = rd.sections
            redo = (f"Re-collect section{'s' if len(secs) > 1 else ''} {', '.join(secs)}" if secs
                    else "Re-collect this session")
            out.append(self.crew(ctx, Severity.FAIL, rd.run, "SBG",
                f"{label} has no SBG recording{part} ({when}), so it has no GPS. {why}",
                f"{rd.run}: run UTC {hms(rt.start)}-{hms(rt.end)}"
                f"{' (estimated from the session name)' if rt.estimated else ''}; {lost:.0f} s not inside "
                f"good recordings {[(hms(a), hms(b)) for a, b in spans]}; owner {own.run if own else None}.",
                f"This can't be fixed later. {redo} before you leave the area.",
                uncovered_s=round(lost, 1), owner=str(own.run) if own else None, estimated=rt.estimated))
        return out
