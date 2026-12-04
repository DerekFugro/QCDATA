"""The five kinds of data the crew can tick on or off in the window.

Every check belongs to exactly one group (a test holds this to the registry).
Leaving a group out of a run changes nothing in config.yaml; the report says
plainly which groups were not checked. No Qt in here.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Group:
    key: str
    label: str
    hint: str
    checks: tuple[str, ...]


GROUPS: tuple[Group, ...] = (
    Group("paperwork", "Paperwork", "The Daily, the run list, every part of the day, the ACS version.",
          ("C1", "C2", "C7", "C11", "C22", "C23")),
    Group("photos", "Photos", "Photo counts, gaps, dropped photos, QC_Video.",
          ("C3", "C4", "C5", "C6", "C14", "C15", "C19")),
    Group("lasers", "Lasers", "Laser files complete; no late start or early stop.",
          ("C10", "C18")),
    Group("sbg", "SBG", "SBG files not full of zeros; a recording covers every session. "
                        "Unticking this also skips the slow read of the SBG files.",
          ("C20", "C21")),
    Group("technical", "Technical info", "Status messages, GPS mode, stops, time sync.",
          ("C8", "C9", "C16", "C17")),
)

KEYS: tuple[str, ...] = tuple(g.key for g in GROUPS)
SBG = "sbg"


def clean(keys) -> tuple[str, ...]:
    """Known group keys only, in the fixed order (drops anything else)."""
    wanted = {str(k) for k in (keys or ())}
    return tuple(k for k in KEYS if k in wanted)


def skipped_checks(skip) -> frozenset[str]:
    skip = set(clean(skip))
    return frozenset(c for g in GROUPS if g.key in skip for c in g.checks)


def labels(keys) -> list[str]:
    keys = set(clean(keys))
    return [g.label for g in GROUPS if g.key in keys]
