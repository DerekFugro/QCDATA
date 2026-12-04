"""Remembered folders: qcdata_state.json beside the app (else %APPDATA%\\QCDATA).

Only the drive/folder to check, the optional log folder and the kinds of data
left unticked are kept. The data
drive's letter can change (F: one day, G: the next), so a remembered folder
that is gone is looked for on each `data_drives` letter. No Qt in here.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath

from qcdata.config.locations import app_dir
from qcdata.core import groups

STATE_NAME = "qcdata_state.json"


@dataclass
class State:
    folder: str = ""
    log_folder: str = ""
    skip_groups: tuple[str, ...] = ()        # core.groups keys left unticked


def state_path() -> Path:
    here = app_dir()
    if os.access(here, os.W_OK):
        return here / STATE_NAME
    return Path(os.environ.get("APPDATA", str(Path.home()))) / "QCDATA" / STATE_NAME


def load_state(path: Path | None = None) -> State:
    path = path or state_path()
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return State()
    if not isinstance(raw, dict):
        return State()
    skip = raw.get("skip_groups")
    return State(folder=str(raw.get("folder") or ""), log_folder=str(raw.get("log_folder") or ""),
                 skip_groups=groups.clean(skip if isinstance(skip, list) else ()))


def save_state(state: State, path: Path | None = None) -> bool:
    """Write the state file (QCDATA's own file - never anything on the data drive)."""
    path = path or state_path()
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps({"folder": state.folder, "log_folder": state.log_folder,
                                         "skip_groups": list(groups.clean(state.skip_groups))}, indent=2),
                              encoding="utf-8")
        return True
    except OSError:
        return False


def resolve_remembered(folder: str, data_drives: tuple[str, ...], exists=os.path.isdir) -> tuple[str, str]:
    """(folder to use, message for the status label). If the remembered folder
    is gone, the same path is tried on each data drive letter."""
    if not folder:
        return "", ""
    if exists(folder):
        return folder, ""
    p = PureWindowsPath(folder)
    if p.drive:
        tail = str(p)[len(p.drive):]
        for letter in data_drives:
            if letter.upper() == p.drive.upper():
                continue
            candidate = f"{letter}{tail or chr(92)}"
            if exists(candidate):
                return candidate, f"Found your last folder on {letter} instead of {p.drive.upper()}"
    return "", f"Your last folder ({folder}) isn't there. Choose the drive to check."


def first_data_drive(data_drives: tuple[str, ...], exists=os.path.isdir) -> str:
    """Where the folder picker opens when nothing is remembered."""
    for letter in data_drives:
        if exists(f"{letter}\\"):
            return f"{letter}\\"
    return ""
