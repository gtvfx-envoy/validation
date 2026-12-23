"""Application-agnostic Qt UI layer for the GT Validation framework.

This package is the **only** place in the framework that imports Qt.
It requires the ``Qt`` compatibility shim (Qt.py), which the Envoy
environment provides; the core (:mod:`gtvfx.validator`) stays pure Python
so it remains usable in Unreal, CI, and headless environments.

Public API::

    from gtvfx.validator.ui import MainWindow, run

    # Programmatic:
    win = MainWindow()
    win.show()

    # One-shot (blocks until the window closes):
    run()

Widgets are re-exported from :mod:`gtvfx.validator.ui.widgets`.

"""

from __future__ import annotations

import sys

try:
    import Qt  # noqa: F401
except ImportError as _exc:
    raise ImportError(
        "gtvfx.validator.ui requires the 'Qt' compatibility shim (Qt.py). "
        "Inside the Envoy environment run via `envoy python`; otherwise "
        "install it with `pip install Qt.py`."
    ) from _exc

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
        config: Optional :class:`~gtvfx.validator.config.Config`. When ``None``,
            a default is created inside the window.

    Returns:
        The exit code from ``QApplication.exec()``.

    """
    from Qt import QtWidgets

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
    app.setStyleSheet(GLOBAL_QSS)

    win = MainWindow(config=config)
    win.show()
    return app.exec()
