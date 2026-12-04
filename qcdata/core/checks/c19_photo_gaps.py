"""C19 - photo gaps while the van is moving: at the start, in the middle, at the end.

A photo is taken on every camera pulse, one pulse every 0.75 m. If the van
moves a long way with no pulse, photos were never taken:
- start: the van moved before the first photo,
- middle: two photos in a row are far apart on the ground,
- end: the van kept moving after the last photo.
Distance is from the SBG wheel speed; the session's time is the DataLogger
recording (odometer.txt).

Rebuilt 2026-12-04 from the wording of the November 2026 reports; thresholds
are the ones those reports imply (start/end WARN above 1.5 m, middle WARN above
3 m, FAIL above 8 m).
"""

from __future__ import annotations

from qcdata.core.checks._pulses import photo_vs_pulses, pulse_utcs
from qcdata.core.checks._sbgtime import Odo, severity_for
from qcdata.core.checks.base import Check, register, cap, rd_label


@register
class C19PhotoGaps(Check):
    id, title = "C19", "No photo gaps while moving"

    def run(self, ctx):
        t = ctx.cfg.thresholds
        out = []
        for rd in ctx.checked_runs:
            if rd.pulse_plan is None:
                continue
            utcs = pulse_utcs(rd)
            odo = Odo(rd)
            if not odo or not utcs:
                continue
            label = cap(rd_label(rd))
            # where each view's photos start and stop, as pulse numbers
            ends: dict[str, tuple[int, int]] = {}
            for view, seq in sorted(rd.photos.items()):
                if seq is None or seq.count < 2:
                    continue
                r = photo_vs_pulses(rd, seq, ctx.day)
                first = min(len(utcs) - 1, (r.pulses_before_camera_start or 0) if r else 0)
                last = min(len(utcs) - 1, first + seq.count - 2)
                ends[view] = (first, last)
            if not ends:
                continue
            step_m = next((s.step_mm for s in rd.photos.values() if s and s.step_mm),
                          ctx.cfg.expected_step_mm) / 1000.0

            for where in ("start", "end"):
                by_value: dict[tuple[float, float], list[str]] = {}
                for view, (first, last) in ends.items():
                    if where == "start":
                        m, s = odo.dist(odo.start, utcs[first]), utcs[first] - odo.start
                    else:
                        m, s = odo.dist(utcs[last], odo.end), odo.end - utcs[last]
                    by_value.setdefault((round(m, 2), round(s, 1)), []).append(view)
                for (metres, seconds), views in sorted(by_value.items()):
                    sev = severity_for(metres, t.c19_warn_m, t.c19_fail_m)
                    if sev is None:
                        continue
                    who = "both cameras" if len(views) == len(rd.photos) > 1 else f"the {'/'.join(views)} camera"
                    s = "" if who == "both cameras" else "s"
                    n = max(1, round(metres / step_m))
                    if where == "start":
                        plain = (f"{label}: {who} start{s} {seconds:.0f} s into the session, after the van had "
                                 f"moved {metres:.1f} m - about {n} photo(s) missing at the start.")
                    else:
                        plain = (f"{label}: {who} stop{s} {seconds:.0f} s before the session ended, while the van "
                                 f"moved {metres:.1f} m - about {n} photo(s) missing at the end.")
                    out.append(self.crew(ctx, sev, rd.run, "cameras", plain,
                        f"{rd.run}: {'/'.join(views)} photos {where} {seconds:.1f} s from the session {where}; "
                        f"van moved {metres:.2f} m (SBG wheel speed).",
                        "That stretch of the session has no photos. Tell the office.",
                        missing_m=metres, seconds=seconds, views=views, where=where))

            lo = min(f for f, _ in ends.values())
            hi = max(l for _, l in ends.values())
            for i in range(lo, hi):
                metres = odo.dist(utcs[i], utcs[i + 1])
                sev = severity_for(metres, t.c19_mid_warn_m, t.c19_fail_m)
                if sev is None:
                    continue
                k = i + 2                                     # photo k <-> pulse k - 1
                before, after = (f"{int(n * step_m * 1000):012d}.jpg" for n in (k, k + 1))
                seconds = utcs[i + 1] - utcs[i]
                from_m = odo.dist(odo.start, utcs[i])
                n = max(1, round(metres / step_m - 1))
                out.append(self.crew(ctx, sev, rd.run, "cameras",
                    f"{label}: no photos for {metres:.1f} m between {before} and {after}, about "
                    f"{from_m:.0f} m into the session - about {n} photo(s) never taken.",
                    f"{rd.run}: photos {k}->{k + 1} ({before} -> {after}) are {seconds:.1f} s apart while the "
                    f"van moved {metres:.2f} m.",
                    "The camera trigger stopped while the van was moving. Tell the office.",
                    after_file=after, before_file=before, from_m=round(from_m, 2),
                    gap_m=round(metres, 2), seconds=round(seconds, 1)))
        return out
