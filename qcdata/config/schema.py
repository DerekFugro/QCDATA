"""config.yaml: defaults, loading, and validation.

Every threshold the checks use lives here with its documented default. Unknown
keys and wrong types are rejected with a message that names the key.
"""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml

# C12 (sample-photo receipts) was removed: only photos in the root Images
# folder matter (confirmed by Derek). C13 (database) was dropped: QCDATA does
# not check the database (Derek, 2026-12-04). Neither ID is reused.
CHECK_IDS = ("C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8", "C9", "C10", "C11",
             "C14", "C15", "C16", "C17", "C18", "C19", "C20", "C21", "C22", "C23")

DEFAULTS: dict[str, Any] = {
    "data_drives": ["F:", "G:"],
    "folders": {"images": "Images", "gocator": "GoCatorData", "sbg": "SBGData"},
    "pc_names": ["ARAN01-SERVER", "ARANSW1-SERVER"],
    "local_timezone": "America/New_York",
    "tai_minus_utc_s": 37,
    "sbg_match_tolerance_s": 2,
    "expected_step_mm": 750,
    "partial_copy_threshold": 0.5,
    "max_findings_per_check": 500,
    "expected_acs_version": "2.6.5.774",   # C23: any other version in the Daily is a WARN
    "checks": {cid: True for cid in CHECK_IDS},
    "thresholds": {
        "c6_warn_m": 3.0,              # tail shortfall (photo count x 0.75 m vs recorded end)
        "c6_fail_m": 8.0,
        "c10_max_abs_diff": 25,        # laser L/R row-count difference allowed...
        "c10_max_pct_diff": 1.0,       # ...or this percent, whichever is larger
        "laser_short_pulses": 2,       # pulses outside laser data before WARN (~1.5 m)
        "min_pulse_gap_s": 0.13,       # a pulse closer than this to the previous gets no photo
        "normal_end_short": 2,         # photos short at the end that are normal
        "stop_s": 5.0,                 # pulse gap counted as a stop
        "clock_drift_note_s": 2.0,     # PC-vs-GPS drift within a day worth highlighting
        "frame_log_tolerance_s": 0.1,  # FrameID self-check: allowed deviation from the day's typical log delay
        "c18_warn_m": 1.5,             # van moved this far with no laser data at the start/end -> WARN
        "c18_fail_m": 8.0,             # ... this far -> FAIL
        "c19_warn_m": 1.5,             # van moved this far with no photos at the start/end -> WARN
        "c19_mid_warn_m": 3.0,         # two photos in a row this far apart -> WARN
        "c19_fail_m": 8.0,             # any photo gap this long -> FAIL
        "sbg_zero_tail_kb": 4,         # zeros at the end of an SBG file, this many KB or more -> damaged
        "sbg_cover_tolerance_s": 5.0,  # a session may start/end this long outside the SBG recording
    },
}

_DRIVE_RE = re.compile(r"^[A-Za-z]:$")


class ConfigError(ValueError):
    """config.yaml is unreadable or invalid. The message names the key."""


@dataclass(frozen=True)
class Thresholds:
    c6_warn_m: float
    c6_fail_m: float
    c10_max_abs_diff: int
    c10_max_pct_diff: float
    laser_short_pulses: int
    min_pulse_gap_s: float
    normal_end_short: int
    stop_s: float
    clock_drift_note_s: float
    frame_log_tolerance_s: float
    c18_warn_m: float
    c18_fail_m: float
    c19_warn_m: float
    c19_mid_warn_m: float
    c19_fail_m: float
    sbg_zero_tail_kb: int
    sbg_cover_tolerance_s: float


@dataclass(frozen=True)
class Config:
    data_drives: tuple[str, ...]
    folder_images: str
    folder_gocator: str
    folder_sbg: str
    pc_names: tuple[str, ...]
    local_timezone: str
    tai_minus_utc_s: float
    sbg_match_tolerance_s: int
    expected_step_mm: int
    partial_copy_threshold: float
    max_findings_per_check: int
    expected_acs_version: str
    checks: dict[str, bool]
    thresholds: Thresholds

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.local_timezone)

    def enabled(self, check_id: str) -> bool:
        return self.checks.get(check_id, False)


def _merge(defaults: dict, given: dict, path: str) -> dict:
    out = copy.deepcopy(defaults)
    for key, value in given.items():
        where = f"{path}{key}"
        if key not in defaults:
            raise ConfigError(f"Unknown setting '{where}' in config.yaml.")
        want = defaults[key]
        if isinstance(want, dict):
            if not isinstance(value, dict):
                raise ConfigError(f"'{where}' must be a section (key: value lines).")
            out[key] = _merge(want, value, where + ".")
        elif isinstance(want, bool):
            if not isinstance(value, bool):
                raise ConfigError(f"'{where}' must be true or false.")
            out[key] = value
        elif isinstance(want, float):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ConfigError(f"'{where}' must be a number.")
            out[key] = float(value)
        elif isinstance(want, int):
            if isinstance(value, bool) or not isinstance(value, int):
                raise ConfigError(f"'{where}' must be a whole number.")
            out[key] = value
        elif isinstance(want, str):
            if not isinstance(value, str) or not value.strip():
                raise ConfigError(f"'{where}' must be text.")
            out[key] = value.strip()
        elif isinstance(want, list):
            if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                raise ConfigError(f"'{where}' must be a list of text values.")
            out[key] = list(value)
    return out


def _validate(d: dict) -> Config:
    for drive in d["data_drives"]:
        if not _DRIVE_RE.match(drive):
            raise ConfigError(f"'data_drives' entry '{drive}' must look like 'F:'.")
    try:
        ZoneInfo(d["local_timezone"])
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ConfigError(f"'local_timezone' '{d['local_timezone']}' is not a known time zone.") from exc
    t = d["thresholds"]
    for key, value in t.items():
        if value < 0:
            raise ConfigError(f"'thresholds.{key}' must not be negative.")
    for lo, hi in (("c6_warn_m", "c6_fail_m"), ("c18_warn_m", "c18_fail_m"),
                   ("c19_warn_m", "c19_fail_m"), ("c19_mid_warn_m", "c19_fail_m")):
        if t[hi] < t[lo]:
            raise ConfigError(f"'thresholds.{hi}' must be at least 'thresholds.{lo}'.")
    if not 0 < d["partial_copy_threshold"] <= 1:
        raise ConfigError("'partial_copy_threshold' must be between 0 and 1.")
    for key in ("expected_step_mm", "max_findings_per_check"):
        if d[key] <= 0:
            raise ConfigError(f"'{key}' must be greater than zero.")
    return Config(
        data_drives=tuple(x.upper() for x in d["data_drives"]),
        folder_images=d["folders"]["images"],
        folder_gocator=d["folders"]["gocator"],
        folder_sbg=d["folders"]["sbg"],
        pc_names=tuple(d["pc_names"]),
        local_timezone=d["local_timezone"],
        tai_minus_utc_s=float(d["tai_minus_utc_s"]),
        sbg_match_tolerance_s=d["sbg_match_tolerance_s"],
        expected_step_mm=d["expected_step_mm"],
        partial_copy_threshold=d["partial_copy_threshold"],
        max_findings_per_check=d["max_findings_per_check"],
        expected_acs_version=d["expected_acs_version"],
        checks=dict(d["checks"]),
        thresholds=Thresholds(**t),
    )


def _fmt(value: Any) -> str:
    if isinstance(value, str):
        return '"' + value.replace('"', "") + '"'
    return f"{value:g}" if isinstance(value, float) else str(value)


def save_settings(path: Path, updates: dict[str, Any]) -> Config:
    """Change settings in config.yaml and return the new Config.

    `updates` maps 'thresholds.<name>' or a top-level name to its new value.
    The values are validated first (ConfigError if not); then only those lines
    of the file are rewritten, so the comments Derek wrote stay where they are.
    """
    path = Path(path)
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    given = yaml.safe_load(text) or {} if text else {}
    if not isinstance(given, dict):
        raise ConfigError("config.yaml must contain 'key: value' settings.")
    for dotted, value in updates.items():
        if "." in dotted:
            section, key = dotted.split(".", 1)
            given.setdefault(section, {})[key] = value
        else:
            given[dotted] = value
    cfg = _validate(_merge(DEFAULTS, given, ""))            # raises ConfigError before anything is written

    lines = text.splitlines()
    for dotted, value in updates.items():
        section, _, key = dotted.rpartition(".")
        pattern = re.compile(rf"^(\s*{re.escape(key)}\s*:\s*)([^#]*?)(\s*(#.*)?)$")
        for i, line in enumerate(lines):
            m = pattern.match(line)
            if m and bool(section) == line.startswith((" ", "\t")):
                lines[i] = f"{m.group(1)}{_fmt(value)}{m.group(3)}"
                break
        else:
            if section:
                head = next((i for i, l in enumerate(lines) if l.rstrip() == f"{section}:"), None)
                if head is None:
                    lines += ["", f"{section}:"]
                    head = len(lines) - 1
                lines.insert(head + 1, f"  {key}: {_fmt(value)}")
            else:
                lines.append(f"{key}: {_fmt(value)}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return cfg


def default_config() -> Config:
    return _validate(copy.deepcopy(DEFAULTS))


def load_config(path: Path | None) -> Config:
    """Load config.yaml, or defaults if `path` is None or the file doesn't exist."""
    if path is None or not Path(path).exists():
        return default_config()
    try:
        with open(path, "r", encoding="utf-8") as fh:
            given = yaml.safe_load(fh) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"config.yaml could not be read: {exc}") from exc
    if not isinstance(given, dict):
        raise ConfigError("config.yaml must contain 'key: value' settings.")
    return _validate(_merge(DEFAULTS, given, ""))
