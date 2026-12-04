"""Dark-mode palette and stylesheets. Every colour and size used by the window
lives here (gui-coding-standards, rules 4, 7 and 9)."""

from __future__ import annotations

DARK_BG = "#2c3e50"
DARK_BG_ALT = "#34495e"
TEXT_PRIMARY = "#ecf0f1"
TEXT_SECONDARY = "#bdc3c7"
ACCENT_BLUE = "#3498db"
ACCENT_BLUE_HOVER = "#2980b9"
ACCENT_GREEN = "#27ae60"
ACCENT_RED = "#e74c3c"
ACCENT_ORANGE = "#f39c12"
BORDER_COLOR = "#1a252f"
DISABLED = "#7f8c8d"

VERDICT_COLOR = {"PASS": ACCENT_GREEN, "WARN": ACCENT_ORANGE, "FAIL": ACCENT_RED}

MARGIN = 14
SPACING = 10
SMALL_SPACING = 6
GROUP_BOX_SPACING = 22          # between the "what to check" tick boxes
BUTTON_HEIGHT = 34
CHECK_BUTTON_HEIGHT = 56
BANNER_MIN_HEIGHT = 84
DAYS_LIST_MIN_HEIGHT = 130
WINDOW_WIDTH = 1040
WINDOW_HEIGHT = 780
CARD_RADIUS = 6
CARD_BORDER = 6
TABLE_MIN_HEIGHT = 170
SETTINGS_FIELD_WIDTH = 140

APP_STYLE = f"""
QWidget {{ background-color: {DARK_BG}; color: {TEXT_PRIMARY}; font-family: "Segoe UI"; font-size: 11pt; }}
QTabWidget::pane {{ border: 1px solid {BORDER_COLOR}; }}
QTabBar::tab {{ background: {DARK_BG_ALT}; color: {TEXT_SECONDARY}; padding: 8px 22px; margin-right: 2px; }}
QTabBar::tab:selected {{ background: {ACCENT_BLUE}; color: white; }}
QLineEdit, QListWidget, QTableWidget, QScrollArea, QDoubleSpinBox, QSpinBox {{
    background-color: {DARK_BG_ALT}; border: 1px solid {BORDER_COLOR}; border-radius: 4px; padding: 4px; }}
QLineEdit:read-only {{ color: {TEXT_SECONDARY}; }}
QHeaderView::section {{ background-color: {BORDER_COLOR}; color: {TEXT_PRIMARY}; padding: 5px; border: none; }}
QTableWidget {{ gridline-color: {BORDER_COLOR}; }}
QPushButton {{ background-color: {DARK_BG_ALT}; color: {TEXT_PRIMARY}; border: 1px solid {BORDER_COLOR};
               border-radius: 4px; padding: 6px 14px; }}
QPushButton:hover {{ background-color: {ACCENT_BLUE_HOVER}; }}
QPushButton:disabled {{ color: {DISABLED}; }}
QProgressBar {{ border: 1px solid {BORDER_COLOR}; border-radius: 4px; background: {DARK_BG_ALT};
                text-align: center; }}
QProgressBar::chunk {{ background-color: {ACCENT_BLUE}; }}
QLabel#heading {{ font-size: 13pt; font-weight: 600; }}
QLabel#muted {{ color: {TEXT_SECONDARY}; }}
QLabel#status {{ color: {TEXT_SECONDARY}; }}
"""

BUTTON_PRIMARY = f"""
QPushButton {{ background-color: {ACCENT_BLUE}; color: white; border: none; border-radius: 6px;
               font-size: 15pt; font-weight: 700; }}
QPushButton:hover {{ background-color: {ACCENT_BLUE_HOVER}; }}
QPushButton:disabled {{ background-color: {DISABLED}; color: {DARK_BG}; }}
"""


def banner_style(verdict: str | None) -> str:
    color = VERDICT_COLOR.get(verdict or "", DARK_BG_ALT)
    return (f"QLabel {{ background-color: {color}; color: white; border-radius: {CARD_RADIUS}px; "
            f"font-size: 17pt; font-weight: 800; padding: 12px; }}")


def card_style(severity: str) -> str:
    color = VERDICT_COLOR.get(severity, BORDER_COLOR)
    return (f"QFrame#card {{ background-color: {DARK_BG_ALT}; border-left: {CARD_BORDER}px solid {color}; "
            f"border-radius: {CARD_RADIUS}px; }} "
            f"QFrame#card QLabel {{ background: transparent; }} "
            f"QLabel#chip {{ color: {color}; font-weight: 800; }} "
            f"QLabel#title {{ font-size: 12pt; font-weight: 700; }} "
            f"QLabel#what {{ color: {TEXT_SECONDARY}; }}")
