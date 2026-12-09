"""Widgets for the GT Validation PySide6 UI.

Public widgets:
    - :class:`RuleCard` — a single rule rendered with info, options, fix.
    - :class:`RuleListWidget` — scrollable, searchable list of rule cards.
    - :class:`ResultPanel` — failure cards with per-item detail.
    - :class:`FailureCard` — one failed rule with an items table.
    - :class:`FixDialog` — preview and apply an auto-fix.
    - :class:`MainWindow` — the top-level application window.

"""

from .fix_dialog import FixDialog
from .main_window import MainWindow
from .result_panel import FailureCard, ResultPanel
from .rule_card import RuleCard
from .rule_list import RuleListWidget

__all__ = [
    "MainWindow",
    "RuleCard",
    "RuleListWidget",
    "ResultPanel",
    "FailureCard",
    "FixDialog",
]
