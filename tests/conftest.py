"""Shared fixtures. Real-data tests read the sample drive from QCDATA_SAMPLE_ROOT
(default: F:\\001_BuggyData\\001_RawData\\100_Signoff) and SKIP if it isn't there."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from qcdata.config.schema import default_config

DEFAULT_SAMPLE_ROOT = r"F:\001_BuggyData\001_RawData\100_Signoff"


@pytest.fixture(scope="session")
def cfg():
    return default_config()


@pytest.fixture(scope="session")
def sample_root() -> Path:
    root = Path(os.environ.get("QCDATA_SAMPLE_ROOT", DEFAULT_SAMPLE_ROOT))
    if ref_folder(root) is None:
        pytest.skip(f"sample data not found at {root}")
    return root


def ref_folder(root: Path) -> Path | None:
    """The reference signoff folder. It was renamed '17thAnd16th2' on the sample
    drive in Nov 2026; either name is accepted."""
    for name in ("17thAnd16th", "17thAnd16th2"):
        if (root / name).is_dir():
            return root / name
    return None


@pytest.fixture(scope="session")
def ref_manifest(sample_root, cfg):
    from qcdata.core.discovery import discover
    return discover(ref_folder(sample_root), cfg)


@pytest.fixture(scope="session")
def ref_days(ref_manifest, cfg):
    from qcdata.core.loader import load_days
    return load_days(ref_manifest, ["20261016", "20261017"], cfg)
