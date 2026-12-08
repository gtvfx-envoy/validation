"""QSS theme and severity color palette for the validation UI.

Centralises all colors and widget styling so the UI has a consistent look
and can be re-themed by overriding :data:`PALETTE` or :data:`GLOBAL_QSS`.

Severity colors follow the framework's convention:
    ERROR   — red
    WARNING — amber
    INFO    — blue
    PASS    — green
    SKIP    — grey

"""

from __future__ import annotations

from Qt import QtGui

# ── Severity palette ─────────────────────────────────────────────────────── #
PALETTE: dict[str, str] = {
    "error": "#e5484d",
    "warning": "#f5a524",
    "info": "#3b82f6",
    "pass": "#46a758",
    "skip": "#8b8d98",
    "bg": "#1e1f22",
    "bg_alt": "#26272b",
    "surface": "#2a2b30",
    "border": "#3a3b40",
    "text": "#e6e6e6",
    "text_dim": "#9a9b9f",
    "accent": "#3b82f6",
}


def severityColor(severity: str) -> QtGui.QColor:
    """Return the :class:`QColor` for a severity name.

    Args:
        severity: One of ``"error"``, ``"warning"``, ``"info"``,
            ``"pass"``, ``"skip"`` (case-insensitive).

    Returns:
        A :class:`QColor` matching the palette entry.

    """
    return QtGui.QColor(PALETTE.get(severity.lower(), PALETTE["info"]))


def severityBadgeStyle(severity: str) -> str:
    """Return a QSS snippet for a severity badge label.

    Args:
        severity: Severity name (case-insensitive).

    Returns:
        A QSS string setting background, foreground, and padding.

    """
    color = PALETTE.get(severity.lower(), PALETTE["info"])
    return (
        f"background-color: {color}; color: #ffffff; "
        f"border-radius: 4px; padding: 2px 8px; font-weight: bold;"
    )


# ── Global stylesheet ────────────────────────────────────────────────────── #
GLOBAL_QSS = f"""
* {{
    font-family: "Segoe UI", "SF Pro Text", "Helvetica Neue", sans-serif;
    font-size: 13px;
}}

QMainWindow, QWidget {{
    background-color: {PALETTE["bg"]};
    color: {PALETTE["text"]};
}}

QGroupBox {{
    border: 1px solid {PALETTE["border"]};
    border-radius: 6px;
    margin-top: 12px;
    padding-top: 8px;
    font-weight: bold;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 4px;
    color: {PALETTE["text_dim"]};
}}

QTabWidget::pane {{
    border: 1px solid {PALETTE["border"]};
    border-radius: 4px;
}}
QTabBar::tab {{
    background: {PALETTE["bg_alt"]};
    padding: 8px 16px;
    margin-right: 2px;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
}}
QTabBar::tab:selected {{
    background: {PALETTE["surface"]};
    color: {PALETTE["text"]};
}}
QTabBar::tab:!selected {{
    color: {PALETTE["text_dim"]};
}}

QPushButton {{
    background-color: {PALETTE["surface"]};
    border: 1px solid {PALETTE["border"]};
    border-radius: 4px;
    padding: 6px 14px;
}}
QPushButton:hover {{
    background-color: {PALETTE["border"]};
}}
QPushButton:disabled {{
    color: {PALETTE["text_dim"]};
    background-color: {PALETTE["bg_alt"]};
}}
QPushButton#primaryButton {{
    background-color: {PALETTE["accent"]};
    border: none;
    color: #ffffff;
    font-weight: bold;
}}
QPushButton#primaryButton:hover {{
    background-color: #2563eb;
}}
QPushButton#dangerButton {{
    background-color: {PALETTE["error"]};
    border: none;
    color: #ffffff;
}}

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit {{
    background-color: {PALETTE["bg_alt"]};
    border: 1px solid {PALETTE["border"]};
    border-radius: 4px;
    padding: 4px 8px;
    selection-background-color: {PALETTE["accent"]};
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
    border: 1px solid {PALETTE["accent"]};
}}

QComboBox::drop-down {{
    border: none;
    width: 24px;
}}
QComboBox QAbstractItemView {{
    background-color: {PALETTE["surface"]};
    border: 1px solid {PALETTE["border"]};
    selection-background-color: {PALETTE["accent"]};
}}

QScrollBar:vertical {{
    background: {PALETTE["bg"]};
    width: 10px;
    margin: 0;
}}
QScrollBar::handle:vertical {{
    background: {PALETTE["border"]};
    border-radius: 5px;
    min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{
    background: {PALETTE["text_dim"]};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}

QScrollBar:horizontal {{
    background: {PALETTE["bg"]};
    height: 10px;
    margin: 0;
}}
QScrollBar::handle:horizontal {{
    background: {PALETTE["border"]};
    border-radius: 5px;
    min-width: 30px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0;
}}

QProgressBar {{
    background-color: {PALETTE["bg_alt"]};
    border: 1px solid {PALETTE["border"]};
    border-radius: 4px;
    text-align: center;
    color: {PALETTE["text"]};
}}
QProgressBar::chunk {{
    background-color: {PALETTE["accent"]};
    border-radius: 3px;
}}

QTreeWidget, QListView, QTableView {{
    background-color: {PALETTE["bg_alt"]};
    border: 1px solid {PALETTE["border"]};
    border-radius: 4px;
    alternate-background-color: {PALETTE["surface"]};
}}
QTreeWidget::item:selected, QListView::item:selected, QTableView::item:selected {{
    background-color: {PALETTE["accent"]};
    color: #ffffff;
}}
QHeaderView::section {{
    background-color: {PALETTE["surface"]};
    color: {PALETTE["text_dim"]};
    padding: 4px 8px;
    border: none;
    border-bottom: 1px solid {PALETTE["border"]};
}}

QToolTip {{
    background-color: {PALETTE["surface"]};
    color: {PALETTE["text"]};
    border: 1px solid {PALETTE["border"]};
    padding: 4px;
}}

QStatusBar {{
    background-color: {PALETTE["bg_alt"]};
    color: {PALETTE["text_dim"]};
    border-top: 1px solid {PALETTE["border"]};
}}
"""
