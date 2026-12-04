"""Results screen: the section list first, then the detail."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QLabel, QPushButton,
                               QScrollArea, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from qcdata.gui import styles
from qcdata.gui import view_models as vm


class ResultsScreen(QWidget):

    def __init__(self, parent=None):
        super().__init__(parent)
        self._create_widgets()
        self._create_layouts()
        self._connect_signals()
        self._apply_styles()
        self._load_initial_state()

    # --- Widget Construction ---
    def _create_widgets(self):
        self.summary_label = QLabel("")
        self.scroll_area = QScrollArea()
        self.scroll_content = QWidget()
        self.sections_heading = QLabel("Sections")
        self.sections_list = QWidget()
        self.findings_heading = QLabel("Other things found (not tied to one section)")
        self.findings_list = QWidget()
        self.collected_heading = QLabel("Sessions collected (from the Daily)")
        self.collected_table = QTableWidget()
        self.sessions_heading = QLabel("For the office: every checked session")
        self.sessions_table = QTableWidget()
        self.no_section_heading = QLabel("Sessions with no section (not problems)")
        self.no_section_table = QTableWidget()
        self.open_inventory_button = QPushButton("Open the photo list (CSV)")
        self.open_report_button = QPushButton("Open the full report")

    # --- Layout ---
    def _create_layouts(self):
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(styles.MARGIN, styles.MARGIN, styles.MARGIN, styles.MARGIN)
        self.main_layout.setSpacing(styles.SPACING)
        self.content_layout = QVBoxLayout(self.scroll_content)
        self.content_layout.setSpacing(styles.SPACING)
        self.sections_layout = QVBoxLayout(self.sections_list)
        self.sections_layout.setContentsMargins(0, 0, 0, 0)
        self.sections_layout.setSpacing(styles.SMALL_SPACING)
        self.findings_layout = QVBoxLayout(self.findings_list)
        self.findings_layout.setContentsMargins(0, 0, 0, 0)
        self.findings_layout.setSpacing(styles.SMALL_SPACING)
        self.button_layout = QHBoxLayout()
        self.button_layout.addWidget(self.open_report_button)
        self.button_layout.addWidget(self.open_inventory_button)
        self.button_layout.addStretch(1)
        for widget in (self.sections_heading, self.sections_list, self.findings_heading, self.findings_list,
                       self.collected_heading, self.collected_table, self.no_section_heading,
                       self.no_section_table, self.sessions_heading, self.sessions_table):
            self.content_layout.addWidget(widget)
        self.content_layout.addStretch(1)
        self.main_layout.addWidget(self.summary_label)
        self.main_layout.addLayout(self.button_layout)
        self.main_layout.addWidget(self.scroll_area, 1)

    # --- Signals & Slots ---
    def _connect_signals(self):
        self.open_inventory_button.clicked.connect(self._on_open_inventory_button_clicked)
        self.open_report_button.clicked.connect(self._on_open_report_button_clicked)

    # --- Styling ---
    def _apply_styles(self):
        self.summary_label.setObjectName("heading")
        self.summary_label.setWordWrap(True)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_area.setWidget(self.scroll_content)
        for heading in (self.sections_heading, self.findings_heading, self.collected_heading,
                        self.sessions_heading, self.no_section_heading):
            heading.setObjectName("heading")
        for table in (self.collected_table, self.sessions_table, self.no_section_table):
            table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
            table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
            table.verticalHeader().setVisible(False)
            table.setMinimumHeight(styles.TABLE_MIN_HEIGHT)
            table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
            table.horizontalHeader().setStretchLastSection(True)
        for button in (self.open_inventory_button, self.open_report_button):
            button.setFixedHeight(styles.BUTTON_HEIGHT)

    # --- Initial State ---
    def _load_initial_state(self):
        self._html: Path | None = None
        self._csv: Path | None = None
        self.clear()

    # --- Business Logic (slots and helpers below this line) ---
    def clear(self) -> None:
        self.summary_label.setText("Nothing checked yet. Go to the Run tab and press Check.")
        self._clear_sections_list()
        self._clear_findings_list()
        for table in (self.collected_table, self.sessions_table, self.no_section_table):
            self._clear_table(table)
        for widget in (self.sections_heading, self.findings_heading, self.collected_heading, self.collected_table,
                       self.sessions_heading, self.sessions_table, self.no_section_heading, self.no_section_table,
                       self.open_inventory_button, self.open_report_button):
            widget.setVisible(False)

    def show_result(self, payload: dict) -> None:
        """Rebuild every list from one finished check."""
        data = payload["data"]
        self._html, self._csv = payload.get("html"), payload.get("csv")
        self.summary_label.setText(vm.summary_text(data))
        self.sections_heading.setVisible(True)
        self._populate_sections_list(vm.section_cards(data), data["section_totals"]["fine"])
        others = vm.other_cards(data)
        self.findings_heading.setVisible(bool(others))
        self._populate_findings_list(others)
        self._populate_table(self.collected_table, vm.COLLECTED_HEADERS, vm.collected_rows(data), self.collected_heading)
        self._populate_table(self.no_section_table, ("Session", "Why it has no section"), vm.no_section_rows(data),
                             self.no_section_heading)
        self._populate_table(self.sessions_table, vm.SESSION_HEADERS, vm.session_rows(data), self.sessions_heading)
        self.open_report_button.setVisible(self._html is not None)
        self.open_inventory_button.setVisible(self._csv is not None)

    def _create_section_card_widget(self, card: vm.SectionCard) -> QWidget:
        """Factory - one card for one section to re-collect or look at."""
        frame = QFrame()
        frame.setObjectName("card")
        frame.setStyleSheet(styles.card_style(card.severity))
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(styles.MARGIN, styles.SMALL_SPACING, styles.MARGIN, styles.SMALL_SPACING)
        layout.setSpacing(styles.SMALL_SPACING)
        chip = QLabel(card.chip)
        chip.setObjectName("chip")
        title = QLabel(card.title)
        title.setObjectName("title")
        where = QLabel(card.where)
        where.setObjectName("what")
        where.setWordWrap(True)
        head = QHBoxLayout()
        head.addWidget(chip)
        head.addWidget(title)
        head.addStretch(1)
        layout.addLayout(head)
        layout.addWidget(where)
        for reason in card.reasons:
            line = QLabel(reason)
            line.setWordWrap(True)
            line.setTextFormat(Qt.TextFormat.PlainText)
            layout.addWidget(line)
        return frame

    def _create_fine_card_widget(self, count: int) -> QWidget:
        """Factory - the one green line saying how many sections are fine."""
        frame = QFrame()
        frame.setObjectName("card")
        frame.setStyleSheet(styles.card_style("PASS"))
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(styles.MARGIN, styles.SMALL_SPACING, styles.MARGIN, styles.SMALL_SPACING)
        chip = QLabel("FINE")
        chip.setObjectName("chip")
        text = QLabel(f"{count} section(s) are fine.")
        layout.addWidget(chip)
        layout.addWidget(text, 1)
        return frame

    def _populate_sections_list(self, cards: list[vm.SectionCard], fine: int) -> None:
        self._clear_sections_list()
        for card in cards:
            self.sections_layout.addWidget(self._create_section_card_widget(card))
        self.sections_layout.addWidget(self._create_fine_card_widget(fine))

    def _clear_sections_list(self) -> None:
        self._clear_layout(self.sections_layout)

    def _create_finding_card_widget(self, card: vm.FindingCard) -> QWidget:
        """Factory - one card for one finding that isn't tied to a section."""
        frame = QFrame()
        frame.setObjectName("card")
        frame.setStyleSheet(styles.card_style(card.severity))
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(styles.MARGIN, styles.SMALL_SPACING, styles.MARGIN, styles.SMALL_SPACING)
        layout.setSpacing(styles.SMALL_SPACING)
        chip = QLabel(f"{card.chip}  -  {card.session}")
        chip.setObjectName("chip")
        message = QLabel(card.message)
        message.setWordWrap(True)
        message.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(chip)
        layout.addWidget(message)
        if card.what_to_do:
            what = QLabel(f"What to do: {card.what_to_do}")
            what.setObjectName("what")
            what.setWordWrap(True)
            what.setTextFormat(Qt.TextFormat.PlainText)
            layout.addWidget(what)
        return frame

    def _populate_findings_list(self, cards: list[vm.FindingCard]) -> None:
        self._clear_findings_list()
        for card in cards:
            self.findings_layout.addWidget(self._create_finding_card_widget(card))

    def _clear_findings_list(self) -> None:
        self._clear_layout(self.findings_layout)

    def _clear_layout(self, layout) -> None:
        while layout.count():
            child = layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

    def _populate_table(self, table: QTableWidget, headers, rows, heading: QLabel) -> None:
        self._clear_table(table)
        table.setColumnCount(len(headers))
        table.setHorizontalHeaderLabels(list(headers))
        table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, text in enumerate(row):
                table.setItem(r, c, QTableWidgetItem(str(text)))
        heading.setVisible(bool(rows))
        table.setVisible(bool(rows))

    def _clear_table(self, table: QTableWidget) -> None:
        table.clearContents()
        table.setRowCount(0)

    def _on_open_inventory_button_clicked(self):
        if self._csv is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._csv)))

    def _on_open_report_button_clicked(self):
        if self._html is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._html)))
