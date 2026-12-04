"""Run screen: pick the drive, tick the day, press Check."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QProgressBar, QPushButton, QVBoxLayout, QWidget)

from qcdata.config.locations import config_path
from qcdata.config.schema import ConfigError, default_config, load_config
from qcdata.core import engine, groups
from qcdata.core.discovery import NotASignoffFolder, discover
from qcdata.core.report_data import plain_day
from qcdata.gui import state as state_mod
from qcdata.gui import styles
from qcdata.gui.view_models import banner
from qcdata.gui.worker import CheckWorker

BUSY, IDLE_MAX = 0, 1


class RunScreen(QWidget):
    check_finished = Signal(object)      # the worker's payload dict

    def __init__(self, parent=None):
        super().__init__(parent)
        self._create_widgets()
        self._create_layouts()
        self._connect_signals()
        self._apply_styles()
        self._load_initial_state()

    # --- Widget Construction ---
    def _create_widgets(self):
        self.folder_label = QLabel("Drive or folder to check")
        self.folder_path_input = QLineEdit()
        self.folder_path_input.setReadOnly(True)
        self.folder_path_input.setPlaceholderText("Choose the data drive (for example F:\\)")
        self.browse_button = QPushButton("Choose drive...")
        self.log_folder_label = QLabel("Log folder (only if the logs were copied somewhere else)")
        self.log_folder_input = QLineEdit()
        self.log_folder_input.setReadOnly(True)
        self.log_folder_input.setPlaceholderText("Not needed most days")
        self.log_folder_button = QPushButton("Choose log folder...")
        self.log_folder_clear_button = QPushButton("Clear")
        self.days_label = QLabel("Days to check")
        self.days_list = QListWidget()
        self.select_all_button = QPushButton("Select all")
        self.select_none_button = QPushButton("None")
        self.groups_label = QLabel("What to check")
        self.group_boxes = {g.key: self._create_group_box(g) for g in groups.GROUPS}
        self.check_button = QPushButton("Check")
        self.progress_bar = QProgressBar()
        self.status_label = QLabel("")
        self.verdict_banner = QLabel("")
        self.open_report_button = QPushButton("Open the report")

    # --- Layout ---
    def _create_layouts(self):
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(styles.MARGIN, styles.MARGIN, styles.MARGIN, styles.MARGIN)
        self.main_layout.setSpacing(styles.SPACING)
        self.folder_layout = QHBoxLayout()
        self.folder_layout.addWidget(self.folder_path_input, 1)
        self.folder_layout.addWidget(self.browse_button)
        self.log_layout = QHBoxLayout()
        self.log_layout.addWidget(self.log_folder_input, 1)
        self.log_layout.addWidget(self.log_folder_button)
        self.log_layout.addWidget(self.log_folder_clear_button)
        self.days_button_layout = QHBoxLayout()
        self.days_button_layout.addWidget(self.days_label)
        self.days_button_layout.addStretch(1)
        self.days_button_layout.addWidget(self.select_all_button)
        self.days_button_layout.addWidget(self.select_none_button)
        self.main_layout.addWidget(self.folder_label)
        self.main_layout.addLayout(self.folder_layout)
        self.main_layout.addWidget(self.log_folder_label)
        self.main_layout.addLayout(self.log_layout)
        self.main_layout.addLayout(self.days_button_layout)
        self.main_layout.addWidget(self.days_list, 1)
        self.groups_layout = QHBoxLayout()
        self.groups_layout.setSpacing(styles.GROUP_BOX_SPACING)
        for box in self.group_boxes.values():
            self.groups_layout.addWidget(box)
        self.groups_layout.addStretch(1)
        self.main_layout.addWidget(self.groups_label)
        self.main_layout.addLayout(self.groups_layout)
        self.main_layout.addWidget(self.check_button)
        self.main_layout.addWidget(self.progress_bar)
        self.main_layout.addWidget(self.status_label)
        self.main_layout.addWidget(self.verdict_banner)
        self.main_layout.addWidget(self.open_report_button)

    # --- Signals & Slots ---
    def _connect_signals(self):
        self.browse_button.clicked.connect(self._on_browse_button_clicked)
        self.log_folder_button.clicked.connect(self._on_log_folder_button_clicked)
        self.log_folder_clear_button.clicked.connect(self._on_log_folder_clear_button_clicked)
        self.select_all_button.clicked.connect(self._on_select_all_button_clicked)
        self.select_none_button.clicked.connect(self._on_select_none_button_clicked)
        self.days_list.itemChanged.connect(self._on_days_list_item_changed)
        for box in self.group_boxes.values():
            box.toggled.connect(self._on_group_box_toggled)
        self.check_button.clicked.connect(self._on_check_button_clicked)
        self.open_report_button.clicked.connect(self._on_open_report_button_clicked)

    # --- Styling ---
    def _apply_styles(self):
        self.folder_label.setObjectName("heading")
        self.days_label.setObjectName("heading")
        self.groups_label.setObjectName("heading")
        self.log_folder_label.setObjectName("muted")
        self.status_label.setObjectName("status")
        self.status_label.setWordWrap(True)
        self.days_list.setMinimumHeight(styles.DAYS_LIST_MIN_HEIGHT)
        self.check_button.setFixedHeight(styles.CHECK_BUTTON_HEIGHT)
        self.check_button.setStyleSheet(styles.BUTTON_PRIMARY)
        self.verdict_banner.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.verdict_banner.setWordWrap(True)
        self.verdict_banner.setMinimumHeight(styles.BANNER_MIN_HEIGHT)
        self.verdict_banner.setStyleSheet(styles.banner_style(None))
        for button in (self.browse_button, self.log_folder_button, self.log_folder_clear_button,
                       self.select_all_button, self.select_none_button, self.open_report_button):
            button.setFixedHeight(styles.BUTTON_HEIGHT)

    # --- Initial State ---
    def _load_initial_state(self):
        self._worker: CheckWorker | None = None
        self._report_path: Path | None = None
        self._state_path: Path | None = None        # tests point this at a temp file
        self.progress_bar.setRange(0, IDLE_MAX)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.verdict_banner.setVisible(False)
        self.open_report_button.setVisible(False)
        self.check_button.setEnabled(False)
        self.restore_state(state_mod.load_state())

    # --- Business Logic (slots and helpers below this line) ---
    def _config(self):
        try:
            return load_config(config_path())
        except ConfigError as exc:
            self.status_label.setText(f"{exc} Using the built-in settings for now.")
            return default_config()

    def restore_state(self, st: state_mod.State) -> None:
        """Fill in the remembered folders, looking on the other data drives if needed."""
        cfg = self._config()
        folder, message = state_mod.resolve_remembered(st.folder, cfg.data_drives)
        log_folder, _ = state_mod.resolve_remembered(st.log_folder, cfg.data_drives)
        self.log_folder_input.setText(log_folder)
        self.set_skip_groups(st.skip_groups)
        if folder:
            self.set_folder(folder)
        if message:
            self.status_label.setText(message)

    def set_folder(self, folder: str) -> bool:
        """Show a folder and list its days. False (with a plain message) if it isn't a data drive."""
        try:
            manifest = discover(Path(folder), self._config(), self._log_folder())
        except (NotASignoffFolder, OSError) as exc:
            self.folder_path_input.setText("")
            self._clear_days_list()
            self.status_label.setText(str(exc))
            self._update_check_button()
            return False
        self.folder_path_input.setText(folder)
        self._populate_days_list(engine.available_days(manifest))
        self.status_label.setText("Tick the day to check, then press Check.")
        self._update_check_button()
        return True

    def _create_group_box(self, group: groups.Group) -> QCheckBox:
        """Factory - one tick box for one kind of data. Ticked means it is checked."""
        box = QCheckBox(group.label)
        box.setToolTip(group.hint)
        box.setChecked(True)
        return box

    def skip_groups(self) -> tuple[str, ...]:
        """The kinds of data left unticked."""
        return tuple(key for key, box in self.group_boxes.items() if not box.isChecked())

    def set_skip_groups(self, skip) -> None:
        skip = set(groups.clean(skip))
        for key, box in self.group_boxes.items():
            box.setChecked(key not in skip)

    def _log_folder(self) -> Path | None:
        text = self.log_folder_input.text().strip()
        return Path(text) if text else None

    def _create_day_item(self, day: str, ticked: bool) -> QListWidgetItem:
        """Factory - one checkable row for one day."""
        item = QListWidgetItem(f"{plain_day(day)}   ({day})")
        item.setData(Qt.ItemDataRole.UserRole, day)
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        item.setCheckState(Qt.CheckState.Checked if ticked else Qt.CheckState.Unchecked)
        return item

    def _populate_days_list(self, days: list[str]) -> None:
        """Newest day first, and only the newest ticked."""
        self._clear_days_list()
        self.days_list.blockSignals(True)
        for i, day in enumerate(sorted(days, reverse=True)):
            self.days_list.addItem(self._create_day_item(day, ticked=(i == 0)))
        self.days_list.blockSignals(False)

    def _clear_days_list(self) -> None:
        self.days_list.clear()

    def selected_days(self) -> list[str]:
        out = []
        for i in range(self.days_list.count()):
            item = self.days_list.item(i)
            if item.checkState() == Qt.CheckState.Checked:
                out.append(item.data(Qt.ItemDataRole.UserRole))
        return sorted(out)

    def _set_all_days(self, ticked: bool) -> None:
        for i in range(self.days_list.count()):
            self.days_list.item(i).setCheckState(Qt.CheckState.Checked if ticked else Qt.CheckState.Unchecked)

    def _update_check_button(self) -> None:
        busy = self._worker is not None
        something = len(self.skip_groups()) < len(self.group_boxes)
        self.check_button.setEnabled(bool(self.folder_path_input.text()) and bool(self.selected_days())
                                     and something and not busy)

    def _on_browse_button_clicked(self):
        cfg = self._config()
        start = self.folder_path_input.text() or state_mod.first_data_drive(cfg.data_drives)
        folder = QFileDialog.getExistingDirectory(self, "Choose the data drive or folder", start)
        if folder:
            self.set_folder(str(Path(folder)))

    def _on_log_folder_button_clicked(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose the log folder", self.log_folder_input.text())
        if folder:
            self.log_folder_input.setText(str(Path(folder)))
            if self.folder_path_input.text():
                self.set_folder(self.folder_path_input.text())

    def _on_log_folder_clear_button_clicked(self):
        self.log_folder_input.setText("")

    def _on_select_all_button_clicked(self):
        self._set_all_days(True)

    def _on_select_none_button_clicked(self):
        self._set_all_days(False)

    def _on_days_list_item_changed(self, _item):
        self._update_check_button()

    def _on_group_box_toggled(self, _ticked: bool):
        if len(self.skip_groups()) == len(self.group_boxes):
            self.status_label.setText("Tick at least one kind of data to check.")
        self._update_check_button()

    def _on_check_button_clicked(self):
        self.start_check()

    def start_check(self) -> None:
        if self._worker is not None or not self.folder_path_input.text() or not self.selected_days():
            return
        if len(self.skip_groups()) == len(self.group_boxes):
            return
        self._report_path = None
        self.verdict_banner.setVisible(False)
        self.open_report_button.setVisible(False)
        self.progress_bar.setRange(0, BUSY)             # moving bar: the check is running
        self.status_label.setText("Starting the check...")
        self._worker = CheckWorker(Path(self.folder_path_input.text()), self.selected_days(), self._log_folder(), self,
                                   skip_groups=self.skip_groups())
        self._worker.progress.connect(self._on_worker_progress)
        self._worker.done.connect(self._on_worker_done)
        self._worker.failed.connect(self._on_worker_failed)
        self._worker.finished.connect(self._on_worker_finished)
        self._update_check_button()
        self._worker.start()

    def _on_worker_progress(self, message: str):
        self.status_label.setText(message)

    def _on_worker_done(self, payload: dict):
        self.show_result(payload)
        state_mod.save_state(state_mod.State(self.folder_path_input.text(), self.log_folder_input.text(),
                                             self.skip_groups()),
                             self._state_path)
        self.check_finished.emit(payload)

    def show_result(self, payload: dict) -> None:
        data = payload["data"]
        b = banner(data)
        self.verdict_banner.setText(b.text)
        self.verdict_banner.setStyleSheet(styles.banner_style(b.verdict))
        self.verdict_banner.setVisible(True)
        self._report_path = payload.get("html")
        self.open_report_button.setVisible(self._report_path is not None)
        took = f"Checked in {data['timing']['seconds']:.0f} s."
        self.status_label.setText(f"{took} {payload.get('note') or 'The section list is on the Results tab.'}")

    def _on_worker_failed(self, message: str):
        self.verdict_banner.setVisible(False)
        self.status_label.setText(message)

    def _on_worker_finished(self):
        self.progress_bar.setRange(0, IDLE_MAX)
        self.progress_bar.setValue(0 if self.verdict_banner.isHidden() else IDLE_MAX)
        if self._worker is not None:
            self._worker.deleteLater()
        self._worker = None
        self._update_check_button()

    def _on_open_report_button_clicked(self):
        if self._report_path is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._report_path)))

    def is_busy(self) -> bool:
        return self._worker is not None

    def wait_for_worker(self, ms: int = 30000) -> None:
        if self._worker is not None:
            self._worker.wait(ms)
