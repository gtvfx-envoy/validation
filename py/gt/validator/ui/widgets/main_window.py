"""MainWindow — the top-level application-agnostic validation UI.

Assembles the rule list, result panel, run controls, and progress bar into
a single window. Drives validation through the core :class:`ValidationRunner`
on a background :class:`QThread`, streaming progress via the
:class:`EventBridge`.

The window is host-agnostic: it works identically whether the underlying
rules target Unreal, Maya, Blender, or the filesystem. Host-specific
behavior lives entirely in the rules and contexts, not here.

Usage::

    from gt.validator.ui import MainWindow
    import sys
    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())

"""

from __future__ import annotations

import os

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ...config import Config
from ...events import EventBus
from ...registry import registry
from ...rules.base import AbstractRule, ValidationResult
from ...runner import ValidationRunner
from ..bridge import EventBridge
from .fix_dialog import FixDialog
from .result_panel import ResultPanel
from .rule_list import RuleListWidget


class _ValidationWorker(QThread):
    """Run a validation on a background thread.

    Signals:
        finished: Emitted when the run completes.
            Args: report (object), error (str or None)

    """

    finished = Signal(object, object)

    def __init__(
        self,
        runner: ValidationRunner,
        directory: str,
        parent=None,
    ) -> None:
        """Initialise the worker.

        Args:
            runner: The ValidationRunner to use.
            directory: The directory to validate.
            parent: Optional Qt parent.

        """
        super().__init__(parent)
        self._runner = runner
        self._directory = directory

    def run(self) -> None:
        """Execute the validation and emit the result."""
        try:
            report = self._runner.runAndReport(self._directory)
            self.finished.emit(report, None)
        except Exception as exc:
            self.finished.emit(None, str(exc))


class MainWindow(QMainWindow):
    """Top-level validation UI window.

    Signals:
        validationCompleted: Emitted when a run finishes.
            Args: report (object)

    """

    validationCompleted = Signal(object)

    def __init__(
        self,
        config: Config | None = None,
        parent: QWidget | None = None,
    ) -> None:
        """Build the main window.

        Args:
            config: Optional Config. When ``None``, a default is created.
            parent: Optional Qt parent.

        """
        super().__init__(parent)
        self._config = config or Config()
        self._event_bus = EventBus()
        self._bridge = EventBridge(self._event_bus, parent=self)
        self._worker: _ValidationWorker | None = None
        self._rules: list[AbstractRule] = []
        self._rules_by_name: dict[str, AbstractRule] = {}

        self.setWindowTitle("GT Validation")
        self.resize(900, 640)

        self._discoverRules()
        self._buildUi()
        self._connectSignals()

    # ── Rule discovery ───────────────────────────────────────────────────── #
    def _discoverRules(self) -> None:
        """Discover rules from the registry and instantiate them."""
        registry.discover()
        rule_classes = registry.getRules()
        self._rules = [R(self._config) for R in rule_classes]
        self._rules_by_name = {r.name: r for r in self._rules}

    # ── UI construction ──────────────────────────────────────────────────── #
    def _buildUi(self) -> None:
        """Assemble the window's widget tree."""
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        # Toolbar row
        root.addLayout(self._buildToolbar())

        # Progress bar
        self._progress = QProgressBar()
        self._progress.setRange(0, 1)
        self._progress.setValue(0)
        self._progress.setTextVisible(True)
        self._progress.setFormat("")
        root.addWidget(self._progress)

        # Tabs: Rules | Results
        self._tabs = QTabWidget()
        self._ruleList = RuleListWidget(self._rules, config=self._config)
        self._resultPanel = ResultPanel()
        self._tabs.addTab(self._ruleList, "Rules")
        self._tabs.addTab(self._resultPanel, "Results")
        root.addWidget(self._tabs, 1)

        # Status bar
        self.statusBar().showMessage("Ready")

    def _buildToolbar(self) -> QHBoxLayout:
        """Build the toolbar: directory picker + run/cancel buttons."""
        layout = QHBoxLayout()
        layout.setSpacing(8)

        label = QLabel("Directory:")
        layout.addWidget(label)

        self._dirEdit = QLineEdit()
        self._dirEdit.setPlaceholderText("Path to assets to validate…")
        layout.addWidget(self._dirEdit, 1)

        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browseDirectory)
        layout.addWidget(browse)

        self._runButton = QPushButton("Run validation")
        self._runButton.setObjectName("primaryButton")
        self._runButton.clicked.connect(self._startValidation)
        layout.addWidget(self._runButton)

        self._cancelButton = QPushButton("Cancel")
        self._cancelButton.setEnabled(False)
        self._cancelButton.clicked.connect(self._cancelValidation)
        layout.addWidget(self._cancelButton)

        return layout

    # ── Signal wiring ────────────────────────────────────────────────────── #
    def _connectSignals(self) -> None:
        """Connect bridge signals and widget signals to slots."""
        self._bridge.runStarted.connect(self._onRunStarted)
        self._bridge.assetCompleted.connect(self._onAssetCompleted)
        self._bridge.runCompleted.connect(self._onRunCompleted)
        self._bridge.runCancelled.connect(self._onRunCancelled)

        self._ruleList.fixRequested.connect(self._onFixRequested)
        self._resultPanel.fixRequested.connect(self._onResultFixRequested)
        self._ruleList.optionChanged.connect(self._onOptionChanged)

    # ── Slots ────────────────────────────────────────────────────────────── #
    def _browseDirectory(self) -> None:
        """Open a folder picker and set the directory field."""
        path = QFileDialog.getExistingDirectory(self, "Select asset directory")
        if path:
            self._dirEdit.setText(path)

    def _startValidation(self) -> None:
        """Kick off a validation run on a background thread."""
        directory = self._dirEdit.text().strip()
        if not directory:
            self.statusBar().showMessage("Please enter a directory to validate.")
            return
        if not os.path.isdir(directory):
            self.statusBar().showMessage(f"Directory not found: {directory}")
            return

        self._runButton.setEnabled(False)
        self._cancelButton.setEnabled(True)
        self._progress.setValue(0)
        self._progress.setFormat("Starting…")
        self.statusBar().showMessage(f"Validating {directory}…")

        runner = ValidationRunner(
            self._config,
            max_workers=1,  # serial — safe across all hosts
            event_bus=self._event_bus,
        )
        self._worker = _ValidationWorker(runner, directory, parent=self)
        self._worker.finished.connect(self._onWorkerFinished)
        self._worker.start()

    def _cancelValidation(self) -> None:
        """Request cancellation of the running validation."""
        self.statusBar().showMessage("Cancelling…")
        # The runner checks should_cancel between assets; we signal via the
        # worker's runner. For now, we just note the intent — a full
        # cancellation hook would be wired through the runner's
        # should_cancel callback.
        if self._worker is not None:
            self._worker.runner_cancel_requested = True

    def _onWorkerFinished(self, report, error) -> None:
        """Handle worker completion (runs on the GUI thread)."""
        self._runButton.setEnabled(True)
        self._cancelButton.setEnabled(False)

        if error is not None:
            self._progress.setFormat("Failed")
            self.statusBar().showMessage(f"Validation failed: {error}")
            return

        self._progress.setValue(1)
        self._progress.setFormat("Complete")
        self._populateResults(report)
        self._tabs.setCurrentWidget(self._resultPanel)
        self.statusBar().showMessage("Validation complete.")
        self.validationCompleted.emit(report)

    def _onRunStarted(self, directory: str, asset_count: int) -> None:
        """Update UI when a run starts."""
        self._progress.setRange(0, asset_count)
        self._progress.setValue(0)
        self._progress.setFormat(f"0 / {asset_count} assets")

    def _onAssetCompleted(self, asset_path: str, results: list) -> None:
        """Advance the progress bar per completed asset."""
        self._progress.setValue(self._progress.value() + 1)
        done = self._progress.value()
        total = self._progress.maximum()
        self._progress.setFormat(f"{done} / {total} assets")

    def _onRunCompleted(self, report) -> None:
        """Handle run completion from the bridge (redundant with worker)."""
        # The worker's finished signal is the primary path; this is a
        # fallback in case the worker signal is missed.
        pass

    def _onRunCancelled(self, processed: int, total: int) -> None:
        """Handle run cancellation."""
        self._runButton.setEnabled(True)
        self._cancelButton.setEnabled(False)
        self._progress.setFormat(f"Cancelled at {processed}/{total}")
        self.statusBar().showMessage(f"Cancelled at {processed}/{total} assets.")

    def _onFixRequested(self, rule: AbstractRule) -> None:
        """Handle a fix request from the rule list (no specific asset)."""
        self.statusBar().showMessage(
            "Auto-fix requires a failed asset. Run validation first, then "
            "use the fix button on a specific failure in the Results tab."
        )

    def _onResultFixRequested(
        self, rule: AbstractRule | None, result: ValidationResult
    ) -> None:
        """Handle a fix request from a specific failure in the results."""
        if rule is None:
            rule = self._rules_by_name.get(result.rule_name)
        if rule is None:
            self.statusBar().showMessage("Rule not found for this result.")
            return
        dialog = FixDialog(rule, result, parent=self)
        dialog.exec()
        if dialog.result() == QDialog.Accepted:
            self.statusBar().showMessage("Fix applied. Re-run validation to verify.")

    def _onOptionChanged(self, rule: AbstractRule, key: str, value) -> None:
        """Write an option change back to the shared config."""
        self._config.set(key, value)
        self.statusBar().showMessage(f"Option '{key}' set to {value!r}")

    # ── Results ──────────────────────────────────────────────────────────── #
    def _populateResults(self, report) -> None:
        """Push the report's results into the result panel.

        Args:
            report: The ValidationReport from the run.

        """
        self._resultPanel.setResults(report.results, self._rules_by_name)

    # ── Cleanup ──────────────────────────────────────────────────────────── #
    def closeEvent(self, event) -> None:  # noqa: N802
        """Clean up the worker thread and bridge on close."""
        if self._worker is not None and self._worker.isRunning():
            self._worker.wait(2000)
        self._bridge.disconnect()
        super().closeEvent(event)
