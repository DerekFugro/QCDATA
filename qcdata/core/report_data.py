"""Everything the HTML report, the JSON file, and the CLI render from - as plain,
deterministically ordered data. Two runs on unchanged data give identical output
apart from `generated_at`."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any

from qcdata import __version__
from qcdata.revision import revision
from qcdata.core import groups
from qcdata.core.checks.base import cap, rd_label
from qcdata.core.parsers.daily import comment_kind
from qcdata.core.engine import CheckRun, by_section
from qcdata.core.model import Finding, Severity

VERDICT_WORDS = {"PASS": "PASS", "WARN": "NEEDS A LOOK", "FAIL": "PROBLEM FOUND"}


def finding_dict(f: Finding) -> dict[str, Any]:
    return {
        "check": f.check_id, "severity": f.severity.value, "section": f.section, "day": f.day,
        "run": str(f.run) if f.run else None, "subject": f.subject, "message": f.message_plain,
        "technical": f.message_technical, "what_to_do": f.what_to_do,
        "details": {k: v for k, v in sorted(f.details.items())},
    }


def status_words(row) -> str:
    if row.status == "C" and comment_kind(row.comment) == "collected_short":
        return "Collected short"
    return {"C": "Collected", "V": "Verification", "X": "Deleted"}.get(row.status, row.status)


def images_rows(r) -> list[dict[str, Any]]:
    """Photo counts per checked run - never the per-photo list (that is the CSV)."""
    out = []
    for run in sorted(r.data.runs):
        rd = r.data.runs[run]
        if not (rd.daily and rd.daily.is_checked):
            continue
        counts = {v: (seq.count if seq else None) for v, seq in sorted(rd.photos.items())}
        out.append({"run": str(run), "label": cap(rd_label(rd)),
                    "row": counts.get("ROW"), "rear": counts.get("Rear"),
                    "expected": len(rd.pulse_plan.photo_pulses_us) + 1 if rd.pulse_plan else None})
    return out


_PREFIX_RE = re.compile(r"^\s*(?:\((ROW|Rear)\))?\s*[:,]?\s*")


def short_reason(message: str, label: str) -> str:
    """A finding's message without the 'Session ... (section ...):' lead-in,
    for a table that already names the section and session."""
    if not message.startswith(label):
        return message
    rest = message[len(label):]
    m = _PREFIX_RE.match(rest)
    view = m.group(1)
    rest = rest[m.end():]
    rest = rest[:1].upper() + rest[1:]
    return f"{view} camera: {rest}" if view else rest


def section_rows(r) -> dict[str, Any]:
    """The day by SECTION (the crew is paid by section): which to re-collect
    (red), which need a look (yellow), how many are fine (green), and the
    sessions that have no section."""
    by_run: dict[Any, list[Finding]] = {}
    for f in r.findings:
        if f.section == "crew" and f.run is not None:
            by_run.setdefault(f.run, []).append(f)
    recollect, look, fine = [], [], []
    for run in sorted(r.data.runs):
        rd = r.data.runs[run]
        label = cap(rd_label(rd))
        found = by_run.get(run, [])
        for row in rd.checked_rows:
            km = row.length_km if row.length_km is not None else row.collected_length_km
            base = {"section": row.section or "(no section)", "session": str(run), "km": km,
                    "status": row.status}
            fails = [f for f in found if f.severity is Severity.FAIL]
            warns = [f for f in found if f.severity is Severity.WARN]
            if fails:
                recollect.append({**base, "reasons": [short_reason(f.message_plain, label) for f in fails],
                                  "also": [short_reason(f.message_plain, label) for f in warns],
                                  "checks": sorted({f.check_id for f in fails}, key=lambda c: int(c[1:]))})
            elif warns:
                look.append({**base, "reasons": [short_reason(f.message_plain, label) for f in warns],
                             "also": [], "checks": sorted({f.check_id for f in warns}, key=lambda c: int(c[1:]))})
            else:
                fine.append(base)
    no_section = []
    for run in sorted(r.data.runs):
        rd = r.data.runs[run]
        if rd.daily_rows:
            continue
        parts = [w for w, has in (("photos", rd.has_image_dir), ("laser files", rd.has_gocator_dir),
                                  ("an SBG logger folder", rd.sbg is not None),
                                  ("status messages", rd.in_status_messages)) if has]
        no_section.append({"session": str(run), "why": "Not in the Daily (usually a false start).",
                           "has": ", ".join(parts)})
    for run in r.data.unmatched_dataloggers:
        no_section.append({"session": str(run), "why": "SBG logger folder only - no session with this name.",
                           "has": "an SBG logger folder"})
    km = lambda rows: round(sum(x["km"] or 0 for x in rows), 3)   # noqa: E731
    return {"recollect": recollect, "look": look, "fine": fine, "fine_count": len(fine),
            "recollect_km": km(recollect), "look_km": km(look), "fine_km": km(fine),
            "no_section": sorted(no_section, key=lambda x: x["session"])}


def plain_day(day: str) -> str:
    try:
        d = datetime.strptime(day, "%Y%m%d")
    except ValueError:
        return day
    return f"{d:%a} {d:%b} {d.day}"


def target_name(target) -> str:
    """What the crew calls the place they checked: 'F:\\' or the folder name."""
    p = Path(target)
    return str(p) if p.anchor and str(p) == p.anchor else (p.name or str(p))


def build(result: CheckRun, generated_at: datetime | None = None) -> dict[str, Any]:
    days = []
    for day in sorted(result.days):
        r = result.days[day]
        sections = by_section(r)
        todo: list[str] = []
        for f in sections["crew"]:
            if f.what_to_do and f.what_to_do not in todo:
                todo.append(f.what_to_do)
        daily_rows = []
        if r.data.daily:
            for row in r.data.daily.rows:
                daily_rows.append({
                    "run": str(row.run) if row.run else row.raw_filename,
                    "status": row.status,
                    "status_words": status_words(row),
                    "section": row.section, "length_km": row.length_km,
                    "collected_length_km": row.collected_length_km, "comment": row.comment,
                    "initials": row.initials,
                })
        days.append({
            "day": day, "verdict": r.verdict.value, "verdict_words": VERDICT_WORDS[r.verdict.value],
            "stats": r.stats, "what_to_do": todo,
            "timing": {"seconds": round(r.seconds, 1),
                       "sbg_scan_seconds": round(r.data.sbg_scan_seconds, 1)},
            "sections": section_rows(r),
            "other_findings": [finding_dict(f) for f in sections["crew"] if f.run is None],
            "findings": [finding_dict(f) for f in sections["crew"]],
            "explained": [finding_dict(f) for f in sections["explained"]],
            "technical": [finding_dict(f) for f in sections["technical"]],
            "daily": daily_rows,
            "images": images_rows(r),
        })
    when = generated_at or datetime.now()
    many = len(days) > 1
    overall_todo: list[str] = []
    for d in days:
        for item in d["what_to_do"]:
            line = f"{plain_day(d['day'])}: {item}" if many else item
            if line not in overall_todo:
                overall_todo.append(line)
    totals = {k: sum(len(d["sections"][k]) for d in days) for k in ("recollect", "look", "fine")}
    totals.update({f"{k}_km": round(sum(d["sections"][f"{k}_km"] for d in days), 3)
                   for k in ("recollect", "look", "fine")})
    return {
        "app": "QCDATA", "version": __version__, "revision": revision(),
        "timing": {"seconds": round(result.seconds, 1)},
        "section_totals": totals,
        "not_checked": groups.labels(result.skipped_groups),
        "generated_at": when.isoformat(timespec="seconds"),
        "checked_at_words": f"{when:%B} {when.day}, {when.year} at {when:%I:%M %p}".replace(" 0", " "),
        "target": str(result.target), "target_name": target_name(result.target),
        "overall_verdict": result.verdict.value, "what_to_do": overall_todo,
        "overall_verdict_words": VERDICT_WORDS[result.verdict.value],
        "days": days,
    }
