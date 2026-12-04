"""Which code made a report: '<commit date>-<time>_<commit count>[+changes]'.

Worked out from git when QCDATA runs from its source folder; a packaged build
reads the `_revision.txt` written beside this file at build time. Never fails:
no git and no file gives ''.
"""

from __future__ import annotations

import subprocess
from functools import lru_cache
from pathlib import Path

_HERE = Path(__file__).resolve().parent


def _git(*args: str) -> str:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    done = subprocess.run(["git", *args], cwd=_HERE, capture_output=True, text=True, timeout=5,
                          creationflags=flags, check=True)
    return done.stdout.strip()


@lru_cache(maxsize=1)
def revision() -> str:
    stamp = _HERE / "_revision.txt"
    try:
        if stamp.is_file():
            return stamp.read_text(encoding="utf-8").strip()[:60]
        if not (_HERE.parent / ".git").exists():
            return ""
        when = _git("log", "-1", "--format=%cd", "--date=format:%Y%m%d-%H%M")
        count = _git("rev-list", "--count", "HEAD")
        dirty = "+changes" if _git("status", "--porcelain", "--untracked-files=no") else ""
        return f"{when}_{count}{dirty}"
    except (OSError, subprocess.SubprocessError):
        return ""
