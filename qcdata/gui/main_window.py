"""The QCDATA window: three tabs over the engine. No check logic lives here."""

from __future__ import annotations

from PySide6.QtWidgets import QMainWindow, QTabWidget

from qcdata import __version__
from qcdata.gui import styles
from qcdata.gui.screens.results_screen import ResultsScreen
from qcdata.gui.screens.run_screen import RunScreen
from qcdata.gui.screens.settings_screen import SettingsScreen

RESULTS_TAB = 1


class MainWindow(QMainWindow):

    def __init__(self, parent=None):
        super().__init__(parent)
        self._create_widgets()
        self._create_layouts()
        self._connect_signals()
        self._apply_styles()
        self._load_initial_state()

    # --- Widget Construction ---
    def _create_widgets(self):
        self.tabs = QTabWidget()
        self.run_screen = RunScreen()
        self.results_screen = ResultsScreen()
        self.settings_screen = SettingsScreen()

    # --- Layout ---
    def _create_layouts(self):
        self.tabs.addTab(self.run_screen, "Run")
        self.tabs.addTab(self.results_screen, "Results")
        self.tabs.addTab(self.settings_screen, "Settings")
        self.setCentralWidget(self.tabs)

    # --- Signals & Slots ---
    def _connect_signals(self):
        self.run_screen.check_finished.connect(self._on_run_screen_check_finished)

    # --- Styling ---
    def _apply_styles(self):
        self.setStyleSheet(styles.APP_STYLE)
        self.resize(styles.WINDOW_WIDTH, styles.WINDOW_HEIGHT)

    # --- Initial State ---
    def _load_initial_state(self):
        self.setWindowTitle(f"QCDATA {__version__} - check the day's collection")

    # --- Business Logic (slots and helpers below this line) ---
    def _on_run_screen_check_finished(self, payload: dict):
        self.results_screen.show_result(payload)
        self.tabs.setCurrentIndex(RESULTS_TAB)

    def closeEvent(self, event):  # noqa: N802 - Qt name
        self.run_screen.wait_for_worker()
        super().closeEvent(event)
