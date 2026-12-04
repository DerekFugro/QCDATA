"""Run the check off the UI thread so the window never freezes."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from qcdata.config.locations import config_path
from qcdata.config.schema import ConfigError, load_config
from qcdata.core import engine
from qcdata.core.discovery import NotASignoffFolder
from qcdata.core.paths import WriteGuard, WriteRefused
from qcdata.core.report import writer
from qcdata.core.report_data import build


class CheckWorker(QThread):
    progress = Signal(str)
    done = Signal(object)        # dict: data, html (Path|None), csv (Path|None), note (str)
    failed = Signal(str)

    def __init__(self, target: Path, days: list[str], log_folder: Path | None, parent=None,
                 skip_groups=()):
        super().__init__(parent)
        self._target = Path(target)
        self._days = list(days)
        self._log_folder = log_folder
        self._skip_groups = tuple(skip_groups)

    def run(self) -> None:  # noqa: D401 - QThread entry point
        try:
            cfg = load_config(config_path())
            result = engine.run(self._target, cfg, self._days, self._log_folder, progress=self.progress.emit,
                                skip_groups=self._skip_groups)
            if not result.days:
                self.failed.emit(f"{self._target} has no days to check.")
                return
            when = datetime.now()
            data = build(result, when)
            self.progress.emit("Saving the report")
            html = csv = None
            note = ""
            try:
                written = writer.write_reports(result, data, WriteGuard(self._target, None), when)
                html, csv = written.html, written.csv
            except WriteRefused as exc:
                note = str(exc)
            except OSError as exc:
                note = (f"The report couldn't be saved on {self._target} ({exc.strerror or exc}); the drive "
                        f"may be read-only. The result is shown here.")
            self.done.emit({"data": data, "html": html, "csv": csv, "note": note})
        except (NotASignoffFolder, ConfigError) as exc:
            self.failed.emit(str(exc))
        except OSError as exc:
            self.failed.emit(f"Couldn't read {self._target}: {exc.strerror or exc}")
        except Exception as exc:  # noqa: BLE001 - the window must always get an answer
            self.failed.emit(f"QCDATA hit an unexpected problem: {type(exc).__name__}: {exc}")
