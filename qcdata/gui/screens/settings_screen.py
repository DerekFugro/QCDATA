"""Settings screen: the limits the checks use, editable, saved to config.yaml."""

from __future__ import annotations

from dataclasses import asdict

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QScrollArea, QSpinBox, QVBoxLayout, QWidget)

from qcdata.config.locations import config_path
from qcdata.config.schema import DEFAULTS, ConfigError, default_config, load_config, save_settings
from qcdata.gui import styles

SPIN_MAX = 100000.0
SPIN_DECIMALS = 2

LABELS = {
    "c6_warn_m": "Photos stop this many metres before the end - needs a look",
    "c6_fail_m": "Photos stop this many metres before the end - problem",
    "c10_max_abs_diff": "Left and right laser files may differ by this many rows",
    "c10_max_pct_diff": "... or by this percent, whichever is larger",
    "laser_short_pulses": "Camera pulses with no laser data that are still normal",
    "min_pulse_gap_s": "A pulse this soon after the last one gets no photo (seconds)",
    "normal_end_short": "Photos short at the end that are still normal",
    "stop_s": "A pause this long counts as a stop (seconds)",
    "clock_drift_note_s": "PC clock drift in a day worth a note (seconds)",
    "frame_log_tolerance_s": "Photo-time self-check tolerance (seconds)",
    "c18_warn_m": "Metres with no laser data at the start or end - needs a look",
    "c18_fail_m": "Metres with no laser data at the start or end - problem",
    "c19_warn_m": "Metres with no photos at the start or end - needs a look",
    "c19_mid_warn_m": "Metres between two photos in a row - needs a look",
    "c19_fail_m": "Metres with no photos anywhere - problem",
    "sbg_zero_tail_kb": "Zeros at the end of an SBG file, this many KB - damaged",
    "sbg_cover_tolerance_s": "A session may start or end this long outside the SBG recording (seconds)",
}


class SettingsScreen(QWidget):
    settings_saved = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._create_widgets()
        self._create_layouts()
        self._connect_signals()
        self._apply_styles()
        self._load_initial_state()

    # --- Widget Construction ---
    def _create_widgets(self):
        self.intro_label = QLabel("These limits decide what QCDATA reports. Change them only if the office asks.")
        self.acs_version_label = QLabel("Expected ACS version")
        self.acs_version_input = QLineEdit()
        self.scroll_area = QScrollArea()
        self.form_container = QWidget()
        self.save_button = QPushButton("Save")
        self.reset_button = QPushButton("Reset to defaults")
        self.status_label = QLabel("")

    # --- Layout ---
    def _create_layouts(self):
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(styles.MARGIN, styles.MARGIN, styles.MARGIN, styles.MARGIN)
        self.main_layout.setSpacing(styles.SPACING)
        self.acs_layout = QHBoxLayout()
        self.acs_layout.addWidget(self.acs_version_label)
        self.acs_layout.addWidget(self.acs_version_input)
        self.acs_layout.addStretch(1)
        self.form_layout = QFormLayout(self.form_container)
        self.form_layout.setSpacing(styles.SPACING)
        self.button_layout = QHBoxLayout()
        self.button_layout.addWidget(self.save_button)
        self.button_layout.addWidget(self.reset_button)
        self.button_layout.addStretch(1)
        self.main_layout.addWidget(self.intro_label)
        self.main_layout.addLayout(self.acs_layout)
        self.main_layout.addWidget(self.scroll_area, 1)
        self.main_layout.addLayout(self.button_layout)
        self.main_layout.addWidget(self.status_label)

    # --- Signals & Slots ---
    def _connect_signals(self):
        self.save_button.clicked.connect(self._on_save_button_clicked)
        self.reset_button.clicked.connect(self._on_reset_button_clicked)

    # --- Styling ---
    def _apply_styles(self):
        self.intro_label.setObjectName("muted")
        self.status_label.setObjectName("status")
        self.status_label.setWordWrap(True)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setWidget(self.form_container)
        self.acs_version_input.setFixedWidth(styles.SETTINGS_FIELD_WIDTH)
        for button in (self.save_button, self.reset_button):
            button.setFixedHeight(styles.BUTTON_HEIGHT)

    # --- Initial State ---
    def _load_initial_state(self):
        self._fields: dict[str, QSpinBox | QDoubleSpinBox] = {}
        self._config_path = config_path()          # tests point this at a temp file
        self.reload()

    # --- Business Logic (slots and helpers below this line) ---
    def reload(self) -> None:
        try:
            cfg = load_config(self._config_path)
        except ConfigError as exc:
            cfg = default_config()
            self.status_label.setText(f"{exc} Showing the built-in settings.")
        self.acs_version_input.setText(cfg.expected_acs_version)
        self._populate_threshold_rows(asdict(cfg.thresholds))

    def _create_threshold_field_widget(self, name: str, value) -> QSpinBox | QDoubleSpinBox:
        """Factory - one number box for one limit (whole numbers stay whole)."""
        if isinstance(DEFAULTS["thresholds"][name], int):
            field = QSpinBox()
            field.setRange(0, int(SPIN_MAX))
            field.setValue(int(value))
        else:
            field = QDoubleSpinBox()
            field.setDecimals(SPIN_DECIMALS)
            field.setRange(0.0, SPIN_MAX)
            field.setValue(float(value))
        field.setObjectName(f"threshold_{name}")
        field.setFixedWidth(styles.SETTINGS_FIELD_WIDTH)
        return field

    def _populate_threshold_rows(self, values: dict) -> None:
        self._clear_threshold_rows()
        for name, value in values.items():
            field = self._create_threshold_field_widget(name, value)
            self._fields[name] = field
            self.form_layout.addRow(LABELS.get(name, name), field)

    def _clear_threshold_rows(self) -> None:
        self._fields.clear()
        while self.form_layout.rowCount():
            self.form_layout.removeRow(0)        # removeRow deletes the row's widgets

    def values(self) -> dict:
        out = {f"thresholds.{name}": field.value() for name, field in self._fields.items()}
        out["expected_acs_version"] = self.acs_version_input.text().strip()
        return out

    def _save(self, updates: dict, done: str) -> None:
        try:
            save_settings(self._config_path, updates)
        except ConfigError as exc:
            self.status_label.setText(f"Not saved: {exc}")
            return
        except OSError as exc:
            self.status_label.setText(f"Not saved: the settings file couldn't be written ({exc.strerror or exc}).")
            return
        self.reload()
        self.status_label.setText(done)
        self.settings_saved.emit()

    def _on_save_button_clicked(self):
        self._save(self.values(), "Saved. The next check uses these settings.")

    def _on_reset_button_clicked(self):
        updates = {f"thresholds.{k}": v for k, v in DEFAULTS["thresholds"].items()}
        updates["expected_acs_version"] = DEFAULTS["expected_acs_version"]
        self._save(updates, "Back to the built-in settings.")
