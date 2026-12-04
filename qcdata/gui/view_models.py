"""Turn the report data (core.report_data.build) into rows the window shows.

No Qt in here, so what the crew sees can be tested without a screen. The
window shows exactly what the HTML report shows - section first.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

CHIP = {"FAIL": "RE-COLLECT", "WARN": "NEEDS A LOOK", "PASS": "FINE"}
FINDING_CHIP = {"FAIL": "PROBLEM", "WARN": "NEEDS A LOOK"}


@dataclass(frozen=True)
class SectionCard:
    severity: str          # "FAIL" (re-collect) or "WARN" (needs a look)
    chip: str
    title: str             # "Section 301630"
    where: str             # "Mon Oct 19 - session 20261019.141538 - 0.100 km"
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class FindingCard:
    severity: str
    chip: str
    message: str
    session: str
    what_to_do: str


@dataclass(frozen=True)
class Banner:
    verdict: str
    text: str


def _day_words(day: str) -> str:
    from qcdata.core.report_data import plain_day
    return plain_day(day)


def section_cards(data: dict[str, Any]) -> list[SectionCard]:
    """Sections to re-collect first, then sections that need a look."""
    out: list[SectionCard] = []
    for kind, sev in (("recollect", "FAIL"), ("look", "WARN")):
        for d in data["days"]:
            for s in d["sections"][kind]:
                km = f" - {s['km']:.3f} km" if s["km"] is not None else ""
                out.append(SectionCard(sev, CHIP[sev], f"Section {s['section']}",
                                       f"{_day_words(d['day'])} - session {s['session']}{km}",
                                       tuple(s["reasons"]) + tuple(f"Also: {a}" for a in s["also"])))
    return out


def other_cards(data: dict[str, Any]) -> list[FindingCard]:
    """Things found that aren't tied to one section (a damaged file, a missing log)."""
    out = []
    for d in data["days"]:
        for f in d["other_findings"]:
            out.append(FindingCard(f["severity"], FINDING_CHIP.get(f["severity"], ""), f["message"],
                                   _day_words(d["day"]), f["what_to_do"]))
    return out


def banner(data: dict[str, Any]) -> Banner:
    t = data["section_totals"]
    verdict = data["overall_verdict"]
    if t["recollect"]:
        text = f"PROBLEM FOUND - {t['recollect']} section(s) to re-collect before you leave the area"
    elif verdict == "FAIL":
        text = "PROBLEM FOUND - see the list on the Results tab"
    elif verdict == "WARN":
        n = t["look"]
        text = f"NEEDS A LOOK - {n} section(s) need a look" if n else "NEEDS A LOOK - see the Results tab"
    else:
        text = f"PASS - all {t['fine']} section(s) are fine"
    return Banner(verdict, text + not_checked_text(data))


def not_checked_text(data: dict[str, Any]) -> str:
    """Says plainly which kinds of data were left out, so a PASS can't be read as a full pass."""
    left_out = data.get("not_checked") or []
    return f"  (NOT CHECKED: {', '.join(left_out)})" if left_out else ""


def summary_text(data: dict[str, Any]) -> str:
    t = data["section_totals"]
    sessions = sum(d["stats"]["runs_checked"] for d in data["days"])
    return (f"{t['recollect']} section(s) to re-collect ({t['recollect_km']:.2f} km), "
            f"{t['look']} need a look, {t['fine']} fine. "
            f"{sessions} session(s) checked in {data['timing']['seconds']:.0f} s.{not_checked_text(data)}")


COLLECTED_HEADERS = ("Day", "Session", "Status", "Section", "Length km", "Crew comment")


def collected_rows(data: dict[str, Any]) -> list[tuple[str, ...]]:
    out = []
    for d in data["days"]:
        for row in d["daily"]:
            km = "" if row["length_km"] is None else f"{row['length_km']:g}"
            out.append((_day_words(d["day"]), row["run"], row["status_words"], row["section"], km, row["comment"]))
    return out


SESSION_HEADERS = ("Session", "ROW photos", "Rear photos", "Expected", "Checks that found something")


def session_rows(data: dict[str, Any]) -> list[tuple[str, ...]]:
    """One row per checked session - technical, for the office."""
    out = []
    for d in data["days"]:
        found: dict[str, set[str]] = {}
        for f in d["findings"]:
            if f["run"]:
                found.setdefault(f["run"], set()).add(f["check"])
        for im in d["images"]:
            n = lambda v: "none" if v is None else f"{v:,}"   # noqa: E731
            checks = ", ".join(sorted(found.get(im["run"], ()), key=lambda c: int(c[1:])))
            out.append((im["label"], n(im["row"]), n(im["rear"]), n(im["expected"]), checks or "-"))
    return out


def no_section_rows(data: dict[str, Any]) -> list[tuple[str, str]]:
    return [(s["session"], s["why"]) for d in data["days"] for s in d["sections"]["no_section"]]
