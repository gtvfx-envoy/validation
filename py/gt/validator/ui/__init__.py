"""Application-agnostic PySide6 UI layer for the GT Validation framework.

This package is the **only** place in the framework that imports PySide6.
The core (:mod:`gt.validator`) stays pure Python so it remains usable in
Unreal, CI, and headless environments.

Public API::

    from gt.validator.ui import MainWindow, run

    # Programmatic:
    win = MainWindow()
    win.show()

    # One-shot (blocks until the window closes):
    run()

Widgets are re-exported from :mod:`gt.validator.ui.widgets`.

"""

from __future__ import annotations

import sys

from .bridge import EventBridge
from .styles import GLOBAL_QSS, PALETTE, severityColor
from .widgets import (
    FailureCard,
    FixDialog,
    MainWindow,
    ResultPanel,
    RuleCard,
    RuleListWidget,
)

__all__ = [
    "MainWindow",
    "RuleCard",
    "RuleListWidget",
    "ResultPanel",
    "FailureCard",
    "FixDialog",
    "EventBridge",
    "run",
    "GLOBAL_QSS",
    "PALETTE",
    "severityColor",
]


def run(config=None) -> int:
    """Create a QApplication, show the MainWindow, and run the event loop.

    Convenience entry point for ``validate --ui`` and for scripts. Applies
    the global stylesheet before the window is shown.

    Args:
        config: Optional :class:`~gt.validator.config.Config`. When ``None``,
            a default is created inside the window.

    Returns:
        The exit code from ``QApplication.exec()``.

    """
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyleSheet(GLOBAL_QSS)

    win = MainWindow(config=config)
    win.show()
    return app.exec()
