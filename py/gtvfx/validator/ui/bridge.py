"""Bridge between the core :class:`EventBus` and Qt signals.

The core framework emits events through a plain-Python :class:`EventBus`.
Qt widgets live on the GUI thread and must only be touched from that thread.
:class:`EventBridge` subscribes to the core bus and re-emits the same events
as Qt signals, marshalling cross-thread delivery through the Qt event loop.

This is the only place in the UI layer that knows about both the core event
names and Qt's signal/slot mechanism. Widgets connect to the bridge's
signals and stay completely decoupled from the core.

Usage::

    from gtvfx.validator.ui.bridge import EventBridge

    bridge = EventBridge(event_bus)
    bridge.assetCompleted.connect(onAssetCompleted)
    bridge.runCompleted.connect(onRunCompleted)

"""

from __future__ import annotations

from Qt import QtCore

from ..events import EventBus


class EventBridge(QtCore.QObject):
    """Re-emit core :class:`EventBus` events as Qt signals.

    Signals:
        runStarted: Emitted when a validation run begins.
            Args: directory (str), asset_count (int)
        assetStarted: Emitted when a single asset begins validation.
            Args: asset_path (str)
        assetCompleted: Emitted when a single asset finishes.
            Args: asset_path (str), results (list)
        runCompleted: Emitted when the full run finishes.
            Args: report (object)
        runCancelled: Emitted when the run is cancelled.
            Args: processed (int), total (int)
        logMessage: Emitted for runner log messages.
            Args: level (str), message (str)

    """

    runStarted = QtCore.Signal(str, int)
    assetStarted = QtCore.Signal(str)
    assetCompleted = QtCore.Signal(str, object)
    runCompleted = QtCore.Signal(object)
    runCancelled = QtCore.Signal(int, int)
    logMessage = QtCore.Signal(str, str)

    def __init__(self, event_bus: EventBus, parent: QtCore.QObject | None = None) -> None:
        """Subscribe to *event_bus* and wire up signal forwarding.

        Args:
            event_bus: The core event bus to listen on.
            parent: Optional Qt parent object.

        """
        super().__init__(parent)
        self._bus = event_bus
        self._connect()

    def _connect(self) -> None:
        """Subscribe core-bus callbacks to the Qt signals."""
        self._bus.subscribe("run_started", self._onRunStarted)
        self._bus.subscribe("asset_started", self._onAssetStarted)
        self._bus.subscribe("asset_completed", self._onAssetCompleted)
        self._bus.subscribe("run_completed", self._onRunCompleted)
        self._bus.subscribe("run_cancelled", self._onRunCancelled)
        self._bus.subscribe("log", self._onLog)

    def _onRunStarted(self, directory: str, asset_count: int) -> None:
        """Forward run_started to the Qt signal."""
        self.runStarted.emit(directory, asset_count)

    def _onAssetStarted(self, asset_path: str) -> None:
        """Forward asset_started to the Qt signal."""
        self.assetStarted.emit(asset_path)

    def _onAssetCompleted(self, asset_path: str, results: list) -> None:
        """Forward asset_completed to the Qt signal."""
        self.assetCompleted.emit(asset_path, results)

    def _onRunCompleted(self, report: object) -> None:
        """Forward run_completed to the Qt signal."""
        self.runCompleted.emit(report)

    def _onRunCancelled(self, processed: int, total: int) -> None:
        """Forward run_cancelled to the Qt signal."""
        self.runCancelled.emit(processed, total)

    def _onLog(self, level: str, message: str) -> None:
        """Forward log to the Qt signal."""
        self.logMessage.emit(level, message)

    def disconnect(self) -> None:
        """Unsubscribe all core-bus callbacks (call on shutdown)."""
        self._bus.unsubscribe("run_started", self._onRunStarted)
        self._bus.unsubscribe("asset_started", self._onAssetStarted)
        self._bus.unsubscribe("asset_completed", self._onAssetCompleted)
        self._bus.unsubscribe("run_completed", self._onRunCompleted)
        self._bus.unsubscribe("run_cancelled", self._onRunCancelled)
        self._bus.unsubscribe("log", self._onLog)
