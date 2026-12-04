"""C22 - a session that holds both kept (C/V) and deleted (X) sections.

One session can have several Daily rows, one per section. Such a session is
checked as normal - it is only "not checked" when ALL of its rows are X.
The processing once dropped the whole session because one section was X, and
good sections were never processed (Batch007), so the mix is pointed out.
"""

from __future__ import annotations

from qcdata.core.checks.base import Check, register
from qcdata.core.model import Severity


@register
class C22MixedSession(Check):
    id, title = "C22", "Sessions with kept and deleted sections"

    def run(self, ctx):
        out = []
        for rd in ctx.checked_runs:
            kept, deleted = rd.checked_rows, rd.deleted_rows
            if not (kept and deleted):
                continue
            k = ", ".join(r.section or "(no section)" for r in kept)
            x = ", ".join(r.section or "(no section)" for r in deleted)
            out.append(self.crew(ctx, Severity.WARN, rd.run, "",
                f"Session {rd.run} holds sections that were kept ({k}) and sections that were deleted ({x}). "
                f"QCDATA checked the session as normal.",
                f"{rd.run}: Daily rows C/V {[r.section for r in kept]}, X {[r.section for r in deleted]}.",
                "Tell the office this session has both kept and deleted sections, so the kept ones are "
                "still processed.",
                kept=[r.section for r in kept], deleted=[r.section for r in deleted]))
        return out
