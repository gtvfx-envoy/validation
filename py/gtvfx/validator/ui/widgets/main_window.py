"""MainWindow — the top-level application-agnostic validation UI.

Assembles the rule list, result panel, run controls, and progress bar into
a single window. Drives validation through the core :class:`ValidationRunner`
on a background :class:`QtCore.QThread`, streaming progress via the
:class:`EventBridge`.

The window is host-agnostic: it works identically whether the underlying
rules target Unreal, Maya, Blender, or the filesystem. Host-specific
behavior lives entirely in the rules and contexts, not here.

Usage::

    from gtvfx.validator.ui import MainWindow
    import sys
    from Qt import QtWidgets

    app = QtWidgets.QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())

"""

from __future__ import annotations

import os

from Qt import QtCore, QtWidgets

from ...config import Config
from ...context.unreal import UnrealContext
from ...env import HAS_UNREAL
from ...events import EventBus
from ...registry import registry
from ...reporting.models import ValidationReport
from ...rules.base import AbstractRule, ValidationResult
from ...runner import ValidationRunner
from ..bridge import EventBridge
from .fix_dialog import FixDialog
from .result_panel import ResultPanel
from .rule_list import RuleListWidget


class _ValidationWorker(QtCore.QThread):
    """Run a validation on a background thread.

    Signals:
        finished: Emitted when the run completes.
            Args: report (object), error (str or None)

    """

    finished = QtCore.Signal(object, object)

    def __init__(
        self,
        runner: ValidationRunner,
        directory: str,
        should_cancel=None,
        parent=None,
    ) -> None:
        """Initialise the worker.

        Args:
            runner: The ValidationRunner to use.
            directory: The directory to validate.
            should_cancel: Optional callback polled by the runner between
                assets; forwarding the UI's cancellation flag makes Cancel
                actually stop the run.
            parent: Optional QtCore.Qt parent.

        """
        super().__init__(parent)
        self._runner = runner
        self._directory = directory
        self._should_cancel = should_cancel

    def run(self) -> None:
        """Execute the validation and emit the result."""
        try:
            report = self._runner.runAndReport(self._directory, should_cancel=self._should_cancel)
            self.finished.emit(report, None)
        except Exception as exc:
            self.finished.emit(None, str(exc))


class MainWindow(QtWidgets.QMainWindow):
    """Top-level validation UI window.

    Signals:
        validationCompleted: Emitted when a run finishes.
            Args: report (object)

    """

    validationCompleted = QtCore.Signal(object)

    def __init__(
        self,
        config: Config | None = None,
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        """Build the main window.

        Args:
            config: Optional Config. When ``None``, a default is created.
            parent: Optional QtCore.Qt parent.

        """
        super().__init__(parent)
        self._config = config or Config()
        self._event_bus = EventBus()
        self._bridge = EventBridge(self._event_bus, parent=self)
        self._worker: _ValidationWorker | None = None
        self._rules: list[AbstractRule] = []
        self._rules_by_name: dict[str, AbstractRule] = {}
        self._cancel_requested = False
        self._run_was_cancelled = False
        self._close_deferred = False
        self._close_after_run = False
        # State for the chunked main-thread run used when the active context
        # requires the host main thread (Unreal SDK is not thread-safe).
        self._main_thread_runner: ValidationRunner | None = None
        self._main_thread_paths: list[str] = []
        self._main_thread_index = 0
        self._main_thread_results: list = []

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
        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        root = QtWidgets.QVBoxLayout(central)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        # Toolbar row
        root.addLayout(self._buildToolbar())

        # Progress bar
        self._progress = QtWidgets.QProgressBar()
        self._progress.setRange(0, 1)
        self._progress.setValue(0)
        self._progress.setTextVisible(True)
        self._progress.setFormat("")
        root.addWidget(self._progress)

        # Tabs: Rules | Results
        self._tabs = QtWidgets.QTabWidget()
        self._ruleList = RuleListWidget(self._rules, config=self._config)
        self._resultPanel = ResultPanel()
        self._tabs.addTab(self._ruleList, "Rules")
        self._tabs.addTab(self._resultPanel, "Results")
        root.addWidget(self._tabs, 1)

        # Status bar
        self.statusBar().showMessage("Ready")

    def _buildToolbar(self) -> QtWidgets.QHBoxLayout:
        """Build the toolbar: directory picker + run/cancel buttons."""
        layout = QtWidgets.QHBoxLayout()
        layout.setSpacing(8)

        label = QtWidgets.QLabel("Directory:")
        layout.addWidget(label)

        self._dirEdit = QtWidgets.QLineEdit()
        self._dirEdit.setPlaceholderText("Path to assets to validate…")
        layout.addWidget(self._dirEdit, 1)

        browse = QtWidgets.QPushButton("Browse…")
        browse.clicked.connect(self._browseDirectory)
        layout.addWidget(browse)

        self._runButton = QtWidgets.QPushButton("Run validation")
        self._runButton.setObjectName("primaryButton")
        self._runButton.clicked.connect(self._startValidation)
        layout.addWidget(self._runButton)

        self._cancelButton = QtWidgets.QPushButton("Cancel")
        self._cancelButton.setEnabled(False)
        self._cancelButton.clicked.connect(self._cancelValidation)
        layout.addWidget(self._cancelButton)

        return layout

    # ── QtCore.Signal wiring ────────────────────────────────────────────────────── #
    def _connectSignals(self) -> None:
        """Connect bridge signals and widget signals to slots."""
        self._bridge.runStarted.connect(self._onRunStarted)
        self._bridge.assetCompleted.connect(self._onAssetCompleted)
        self._bridge.runCompleted.connect(self._onRunCompleted)
        self._bridge.runCancelled.connect(self._onRunCancelled)

        self._ruleList.fixRequested.connect(self._onFixRequested)
        self._resultPanel.fixRequested.connect(self._onResultFixRequested)
        self._ruleList.optionChanged.connect(self._onOptionChanged)
        self._ruleList.enabledChanged.connect(self._onRuleEnabledChanged)

    # ── Slots ────────────────────────────────────────────────────────────── #
    def _browseDirectory(self) -> None:
        """Open a folder picker and set the directory field."""
        path = QtWidgets.QFileDialog.getExistingDirectory(self, "Select asset directory")
        if path:
            self._dirEdit.setText(path)

    @staticmethod
    def _isUnrealVirtualPath(directory: str) -> bool:
        """Return True when *directory* is an Unreal content-browser path.

        Mirrors the runner's directory dispatch: a path starting with ``/``
        that does not exist on disk is a virtual Unreal content path.

        Args:
            directory: The directory string entered by the user.

        Returns:
            ``True`` for virtual Unreal paths (e.g. ``/Game/Assets``).

        """
        return directory.startswith("/") and not os.path.isdir(directory)

    def _startValidation(self) -> None:
        """Kick off a validation run.

        Unreal SDK calls (``EditorAssetLibrary`` and friends) are not
        thread-safe and must execute on the host's main thread, so runs
        targeting virtual Unreal content paths execute inline on the GUI
        thread. Filesystem directories use a background :class:`QThread`,
        which is safe for thread-safe filesystem work.
        """
        directory = self._dirEdit.text().strip()
        if not directory:
            self.statusBar().showMessage("Please enter a directory to validate.")
            return
        # Virtual Unreal paths are handled by the runner's directory
        # dispatch when Unreal is available — do not reject them here.
        if not os.path.isdir(directory) and not (
            HAS_UNREAL and self._isUnrealVirtualPath(directory)
        ):
            self.statusBar().showMessage(f"Directory not found: {directory}")
            return

        self._cancel_requested = False
        self._run_was_cancelled = False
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

        # Execution mode follows context thread-safety, not the path shape:
        # inside Unreal the runner gets an UnrealContext whose rules call the
        # (non-thread-safe) SDK during collection, even for real filesystem
        # directories. Such runs stay on the GUI thread; filesystem-only
        # contexts use the background QThread worker.
        if HAS_UNREAL and isinstance(runner.context, UnrealContext):
            self._startMainThreadRun(runner, directory)
            return

        self._worker = _ValidationWorker(
            runner, directory, should_cancel=self._shouldCancelRequested, parent=self
        )
        self._worker.finished.connect(self._onWorkerFinished)
        self._worker.start()

    def _shouldCancelRequested(self) -> bool:
        """Return True once the user has requested cancellation.

        Passed to the runner as its ``should_cancel`` callback so Cancel
        actually stops processing between assets.

        Returns:
            ``True`` if cancellation was requested.

        """
        return self._cancel_requested

    def _startMainThreadRun(self, runner: ValidationRunner, directory: str) -> None:
        """Validate on the GUI thread in bounded event-loop chunks.

        The Unreal SDK is not thread-safe, so these runs cannot use the
        background QThread worker. Instead each bounded chunk is scheduled
        through :meth:`QtCore.QTimer.singleShot` so the event loop keeps
        servicing between chunks — progress updates, repaints, and Cancel
        clicks are all delivered while the run is in flight.

        Args:
            runner: The runner whose context requires the host main thread.
            directory: The directory (filesystem or virtual) being validated.

        """
        try:
            self._main_thread_paths = list(runner._iterAssets(directory))  # noqa: SLF001
        except Exception as exc:  # noqa: BLE001 - surface as a failed run
            self._main_thread_paths = []
            self._onWorkerFinished(None, str(exc))
            return

        self._main_thread_runner = runner
        self._main_thread_index = 0
        self._main_thread_results = []
        runner.event_bus.emit(
            "run_started", directory=directory, asset_count=len(self._main_thread_paths)
        )
        self._pumpMainThreadChunk()

    #: Number of assets validated per event-loop iteration during a
    #: main-thread (Unreal) run.
    _MAIN_THREAD_CHUNK_SIZE = 10

    def _pumpMainThreadChunk(self) -> None:
        """Validate one bounded chunk of assets, then yield to the event loop.

        Each chunk runs as its own event-loop iteration so queued progress
        signals are delivered and the Cancel click can be processed between
        chunks.
        """
        runner = self._main_thread_runner
        if runner is None:
            return

        paths = self._main_thread_paths
        start = self._main_thread_index
        end = min(start + self._MAIN_THREAD_CHUNK_SIZE, len(paths))
        while self._main_thread_index < end and not self._cancel_requested:
            asset_path = paths[self._main_thread_index]
            self._main_thread_results.extend(runner.validateAsset(asset_path))
            self._main_thread_index += 1

        if self._main_thread_index < len(paths) and not self._cancel_requested:
            QtCore.QTimer.singleShot(0, self._pumpMainThreadChunk)
        else:
            self._finishMainThreadRun()

    def _finishMainThreadRun(self) -> None:
        """Assemble the report for a completed (or cancelled) main-thread run."""
        runner = self._main_thread_runner
        self._main_thread_runner = None
        processed = self._main_thread_index
        total = len(self._main_thread_paths)

        if self._cancel_requested and not self._run_was_cancelled:
            self._run_was_cancelled = True
            runner.last_run_cancelled = True
            runner.event_bus.emit("run_cancelled", processed=processed, total=total)

        from gtvfx.validator import __version__

        report = ValidationReport(
            results=self._main_thread_results,
            asset_count=processed,
            rule_count=len(runner.rules),
            duration_ms=0.0,
            tool_version=__version__,
        )
        runner.event_bus.emit("run_completed", report=report)
        self._main_thread_results = []
        self._main_thread_paths = []
        self._onWorkerFinished(report, None)
        if self._close_after_run:
            self._close_after_run = False
            self.close()

    def _cancelValidation(self) -> None:
        """Request cancellation of the running validation."""
        self.statusBar().showMessage("Cancelling…")
        # The flag is read by the runner's should_cancel callback between
        # assets; forward it through every execution path (inline and
        # QThread-backed) via _shouldCancelRequested.
        self._cancel_requested = True

    def _onWorkerFinished(self, report, error) -> None:
        """Handle worker completion (runs on the GUI thread)."""
        self._runButton.setEnabled(True)
        self._cancelButton.setEnabled(False)

        if error is not None:
            self._progress.setFormat("Failed")
            self.statusBar().showMessage(f"Validation failed: {error}")
            return

        # A cancelled run must not be presented as a full success: preserve
        # the cancelled outcome and label the report as partial.
        cancelled = self._run_was_cancelled
        if cancelled:
            self._progress.setFormat("Cancelled — partial report")
        else:
            # A successful run ends with the progress bar fully advanced.
            self._progress.setValue(self._progress.maximum())
            self._progress.setFormat("Complete")
        self._populateResults(report)
        self._tabs.setCurrentWidget(self._resultPanel)
        if cancelled:
            self.statusBar().showMessage("Validation cancelled — showing partial report.")
        else:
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
        self._run_was_cancelled = True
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

    def _onResultFixRequested(self, rule: AbstractRule | None, result: ValidationResult) -> None:
        """Handle a fix request from a specific failure in the results."""
        if rule is None:
            rule = self._rules_by_name.get(result.rule_name)
        if rule is None:
            self.statusBar().showMessage("Rule not found for this result.")
            return
        dialog = FixDialog(rule, result, parent=self)
        dialog.exec()
        if dialog.result() == QtWidgets.QDialog.Accepted:
            self.statusBar().showMessage("Fix applied. Re-run validation to verify.")

    def _onOptionChanged(self, rule: AbstractRule, key: str, value) -> None:
        """Write an option change back to the shared config."""
        self._config.set(key, value)
        self.statusBar().showMessage(f"Option '{key}' set to {value!r}")

    def _onRuleEnabledChanged(self, rule: AbstractRule, enabled: bool) -> None:
        """Persist a rule enable-toggle change to the shared config.

        The runner constructs its rules from this config on every run, so
        writing ``enabled_config_key``/``require_{name}`` here makes the
        displayed selection control the actual validation run.

        Args:
            rule: The rule whose toggle changed.
            enabled: New enable state.

        """
        name = getattr(rule, "name", "")
        if not name:
            return
        key = getattr(rule, "enabled_config_key", "") or f"require_{name}"
        self._config.set(key, enabled)
        self.statusBar().showMessage(f"Rule '{name}' {'enabled' if enabled else 'disabled'}.")

    # ── Results ──────────────────────────────────────────────────────────── #
    def _populateResults(self, report) -> None:
        """Push the report's results into the result panel.

        Args:
            report: The ValidationReport from the run.

        """
        self._resultPanel.setResults(report.results, self._rules_by_name)

    # ── Cleanup ──────────────────────────────────────────────────────────── #
    def closeEvent(self, event) -> None:  # noqa: N802
        """Clean up the worker thread and bridge on close.

        Destroying a *running* QThread can abort the process, so if the
        worker cannot be stopped within the wait timeout, the close is
        deferred until the worker emits its finished signal.

        """
        if self._worker is not None and self._worker.isRunning():
            self._cancel_requested = True
            if not self._worker.wait(2000):
                if not self._close_deferred:
                    self._close_deferred = True
                    self.statusBar().showMessage(
                        "Validation still running — closing after it stops…"
                    )
                    self._worker.finished.connect(self._closeAfterWorker)
                event.ignore()
                return
        elif self._main_thread_runner is not None:
            # A chunked main-thread run is in flight; request cancellation
            # and let the remaining chunks unwind, then close automatically.
            self._cancel_requested = True
            self._close_after_run = True
            event.ignore()
            return
        self._close_deferred = False
        self._bridge.disconnect()
        super().closeEvent(event)

    def _closeAfterWorker(self, *_args) -> None:
        """Close the window once a deferred worker has stopped."""
        self._close_deferred = False
        self.close()
