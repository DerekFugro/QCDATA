"""C20 - SBG files full of zeros.

Every byte of every raw SBG recording file (and its .json) and of the
DataLogger files eventOutA / utcTime / nav / diag is read. A file that is all
zeros, or real data that turns to zeros, was not written properly and the GPS
for that time is lost (Batch007, Oct 19). Which sessions lose their GPS is
reported per session by C21; this check names the damaged files.
"""

from __future__ import annotations

from qcdata.core.checks._sbgtime import hms, is_damaged, mb, owner_session, pc_to_utc_offset, run_time
from qcdata.core.checks.base import Check, register, cap, rd_label
from qcdata.core.model import Severity

REDO = "The GPS for that time is lost and can't be fixed later. Re-collect the sections listed before you leave the area."


@register
class C20SbgZeros(Check):
    id, title = "C20", "SBG files are not full of zeros"

    def run(self, ctx):
        d = ctx.day
        if not d.sbg_scanned:
            return []
        tail_min = ctx.cfg.thresholds.sbg_zero_tail_kb * 1024
        offset = pc_to_utc_offset(d)
        out = []

        def runs_between(a: float | None, b: float | None) -> str:
            """Checked sessions whose time touches a..b, as words."""
            hit = []
            for rd in ctx.checked_runs:
                rt = run_time(rd, d, offset)
                if rt and a is not None and rt.end >= a and (b is None or rt.start <= b):
                    hit.append(rd_label(rd))
            return "; ".join(hit)

        for s in d.sbg_sessions:
            files = s.files + ([s.json] if s.json else [])
            unread = [f for f in files if f.error]
            for f in unread:
                out.append(self.crew(ctx, Severity.WARN, None, s.run.value,
                    f"SBG recording {s.run}: the file {f.path.name} couldn't be read ({f.error}).",
                    f"{f.path}: {f.error}", "Copy the SBG recording again and check again."))
            zero = [f for f in files if f.all_zero]
            if s.files and all(f.all_zero for f in s.files):
                owned = [rd_label(rd) for rd in ctx.checked_runs if owner_session(rd, d.sbg_sessions) is s]
                which = f" Sessions recorded while it ran: {'; '.join(owned)}." if owned else ""
                js = ", the settings (.json) file too" if s.json and s.json.all_zero else ""
                out.append(self.crew(ctx, Severity.FAIL, None, s.run.value,
                    f"SBG recording {s.run}: every file is full of zeros ({len(s.files)} recording file(s), "
                    f"{mb(sum(f.size for f in s.files))}{js}). It holds no GPS data at all.{which}",
                    f"{s.folder}: all-zero files {[f.path.name for f in zero]}.", REDO,
                    files=[f.path.name for f in zero], kind="all_zero"))
                continue
            for i, f in enumerate(s.files):
                if f.error or not is_damaged(f, tail_min):
                    continue
                nxt = next((g.first_utc for g in s.files[i + 1:] if g.first_utc is not None), None)
                if f.all_zero:
                    out.append(self.crew(ctx, Severity.FAIL, None, s.run.value,
                        f"SBG recording {s.run}: the file {f.path.name} is full of zeros ({mb(f.size)}).",
                        f"{f.path}: all zeros.", REDO, files=[f.path.name], kind="all_zero"))
                    continue
                lost = runs_between(f.last_utc, nxt)
                held = runs_between(f.first_utc, nxt)
                until = hms(nxt) if nxt is not None else "the end of the file"
                plain = (f"SBG recording {s.run}: the file {f.path.name} is real data up to {mb(f.good_bytes)}, "
                         f"then zeros for the last {mb(f.zero_tail)}. The last good record is at "
                         f"{hms(f.last_utc)} UTC; {hms(f.last_utc)} to {until} UTC is lost.")
                if lost:
                    plain += f" Sessions in the lost time: {lost}."
                if held and held != lost:
                    plain += (f" The processing can't use a damaged file at all, so every session in this "
                              f"file is affected: {held}.")
                out.append(self.crew(ctx, Severity.FAIL, None, s.run.value, plain,
                    f"{f.path}: {f.size} bytes, good to byte {f.good_bytes}; UTC {hms(f.first_utc)}-"
                    f"{hms(f.last_utc)}; next file starts {hms(nxt)}.", REDO,
                    files=[f.path.name], kind="zero_tail", good_bytes=f.good_bytes,
                    last_good_utc=hms(f.last_utc)))
            if s.json and s.json.all_zero:
                out.append(self.crew(ctx, Severity.FAIL, None, s.run.value,
                    f"SBG recording {s.run}: the settings file {s.json.path.name} is full of zeros.",
                    f"{s.json.path}: all zeros.", "Tell the office - the recording may not process without it.",
                    files=[s.json.path.name], kind="json_zero"))

        by_folder = {rd.sbg.folder_run: rd for rd in d.runs.values() if rd.sbg}
        for folder_run, scans in sorted(d.datalogger_scans.items()):
            bad = [f for f in scans if is_damaged(f, tail_min)]
            if not bad:
                continue
            rd = by_folder.get(folder_run)
            names = ", ".join(f.path.name for f in bad)
            every = len(bad) == len(scans)
            what = "every file checked is" if every and len(bad) > 1 else f"{names} is" if len(bad) == 1 else f"{names} are"
            tech = "; ".join(f"{f.path.name}: {f.size} bytes, good to {f.good_bytes}" for f in bad)
            if rd is not None and rd.daily is not None and rd.daily.is_checked:
                out.append(self.crew(ctx, Severity.FAIL, rd.run, "DataLogger",
                    f"{cap(rd_label(rd))}: in its SBG DataLogger folder {what} full of zeros"
                    f"{'' if every else ' (or turns to zeros)'}.",
                    f"{folder_run} DataLogger: {tech}.",
                    "This session's SBG data was not written properly. Re-collect the section before you "
                    "leave the area, and tell the office.", files=[f.path.name for f in bad], kind="datalogger"))
            else:
                out.append(self.note(ctx, rd.run if rd else None, "DataLogger",
                    f"SBG DataLogger folder {folder_run} (not a session that is checked): {what} full of zeros.",
                    f"{folder_run} DataLogger: {tech}."))

        out.append(self.note(ctx, None, "",
            f"Read every byte of the SBG files for {d.day}: {mb(d.sbg_scan_bytes)} "
            f"({len(d.sbg_sessions)} recording(s), {len(d.datalogger_scans)} DataLogger folder(s)). "
            f"How long it took is at the top of the day.",
            f"SBG zero scan: {d.sbg_scan_bytes} bytes.", scan_bytes=d.sbg_scan_bytes))
        return out
