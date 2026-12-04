"""The explained-by-the-crew rule.

Runs the Daily marks X are not checked; they are listed with the crew's comment.
A run whose comment contains 'Section Collected Short' has its short-tail (C6)
findings moved to "Explained by the crew". Explained findings stay visible and
never raise the verdict - never warn about something the crew already explained.
"""

from __future__ import annotations

from dataclasses import replace

from qcdata.core.checks.base import cap, run_label
from qcdata.core.loader import DayData
from qcdata.core.model import CREW, EXPLAINED, Finding, Severity


def apply(day: DayData, findings: list[Finding]) -> list[Finding]:
    out: list[Finding] = []
    sections = {rd.run: rd.sections for rd in day.runs.values() if rd.daily}
    mixed = {rd.run for rd in day.runs.values() if rd.checked_rows and rd.deleted_rows}

    def noted(kind: str) -> dict:
        """Sessions with a checked Daily row carrying this kind of comment."""
        found = {}
        for rd in day.runs.values():
            comments = [r.comment for r in rd.checked_rows if r.comment_kind == kind]
            if comments:
                found[rd.run] = "; ".join(dict.fromkeys(comments))
        return found

    short_runs, delete_noted = noted("collected_short"), noted("delete")
    for f in findings:
        if f.section == CREW and f.run in delete_noted:
            f = replace(f, message_plain=f"{f.message_plain} The crew wrote \u201c{delete_noted[f.run]}\u201d "
                                      f"but the Daily still marks this session as collected.",
                        what_to_do=f"Check whether {run_label(f.run, sections.get(f.run))} should have been marked deleted (X) in the Daily.")
        if f.section == CREW and f.check_id == "C6" and f.run in short_runs:
            out.append(replace(f, severity=Severity.PASS, section=EXPLAINED,
                               message_plain=f"{f.message_plain} The crew noted: “{short_runs[f.run]}”",
                               what_to_do=""))
        else:
            out.append(f)
    if day.daily:
        for row in day.daily.run_rows:
            if row.status == "X":
                comment = f" — “{row.comment}”" if row.comment else ""
                if row.run in mixed:
                    plain = (f"Section {row.section} of session {row.run} was deleted by the crew{comment}. "
                             f"The session's other sections were checked.")
                    tech = f"{row.run}: Daily row for section {row.section} is X; session still checked."
                else:
                    plain = f"{cap(run_label(row.run, row.section))} was deleted by the crew{comment}."
                    tech = f"{row.run}: Daily status X; not checked."
                out.append(Finding("Daily", Severity.PASS, EXPLAINED, day.day, row.run, "", plain, tech, "",
                                   {"status": "X", "comment": row.comment, "section": row.section}))
            elif row.status not in ("C", "V"):
                out.append(Finding("Daily", Severity.PASS, "technical", day.day, row.run, "",
                                   f"{cap(run_label(row.run, row.section))} has an unknown Daily status "
                                   f"“{row.status}”, so it wasn't checked.",
                                   f"{row.run}: Daily status {row.status!r}.", "", {}))
    return out
