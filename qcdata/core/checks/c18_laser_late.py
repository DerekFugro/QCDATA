"""C18 - a laser starts late or stops early while the van is moving.

The session's time is the DataLogger recording (odometer.txt). The distance
comes from the SBG wheel speed, so a laser that starts late while the van is
standing still is not reported. Each side is judged on its own.

Rebuilt 2026-12-04 from the wording of the November 2026 reports; the
thresholds are the ones those reports imply (WARN above 1.5 m, FAIL above 8 m).
"""

from __future__ import annotations

from qcdata.core.checks._sbgtime import Odo, severity_for
from qcdata.core.checks.base import SIDE_NAMES, Check, register, cap, rd_label


@register
class C18LaserLate(Check):
    id, title = "C18", "Lasers cover the whole session"

    def run(self, ctx):
        t = ctx.cfg.thresholds
        out = []
        for rd in ctx.checked_runs:
            if not rd.lasers:
                continue
            odo = Odo(rd)
            if not odo:
                continue
            label = cap(rd_label(rd))
            found: dict[str, dict[str, tuple[float, float]]] = {"start": {}, "end": {}}
            for side in ("L", "R"):
                lf = rd.lasers.get(side)
                if lf is None or lf.state != "present" or lf.first_ptp_us is None or lf.last_ptp_us is None:
                    continue                      # C10 reports missing and empty files
                first = lf.first_ptp_us / 1e6 - ctx.cfg.tai_minus_utc_s
                last = lf.last_ptp_us / 1e6 - ctx.cfg.tai_minus_utc_s
                if last < odo.start or first > odo.end:
                    continue                      # no data during the session at all: C10 reports it
                found["start"][side] = (odo.dist(odo.start, first), first - odo.start)
                found["end"][side] = (odo.dist(last, odo.end), odo.end - last)
            for where, sides in found.items():
                groups: list[tuple[list[str], float, float]] = []
                if len(sides) == 2 and abs(sides["L"][0] - sides["R"][0]) < 0.05:
                    groups.append((["L", "R"], *sides["L"]))
                else:
                    groups += [([s], *v) for s, v in sides.items()]
                for who, metres, seconds in groups:
                    sev = severity_for(metres, t.c18_warn_m, t.c18_fail_m)
                    if sev is None:
                        continue
                    name = "both lasers" if len(who) == 2 else f"the {SIDE_NAMES[who[0]]}"
                    s = "" if len(who) == 2 else "s"
                    if where == "start":
                        plain = (f"{label}: {name} start{s} {seconds:.0f} s into the session, after the van had "
                                 f"moved {metres:.1f} m - the first {metres:.1f} m has no laser data.")
                    else:
                        plain = (f"{label}: {name} stop{s} {seconds:.0f} s before the session ended, while the van "
                                 f"moved {metres:.1f} m - the last {metres:.1f} m has no laser data.")
                    out.append(self.crew(ctx, sev, rd.run,
                        "lasers" if len(who) == 2 else SIDE_NAMES[who[0]], plain,
                        f"{rd.run}: {'/'.join(who)} laser {where} {seconds:.1f} s from the session {where}; "
                        f"van moved {metres:.2f} m (SBG wheel speed).",
                        "That stretch of the session has no laser data. Tell the office.",
                        missing_m=round(metres, 2), seconds=round(seconds, 1), sides=who, where=where))
        return out
