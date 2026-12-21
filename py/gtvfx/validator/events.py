"""Host-agnostic event bus for validation progress and results.

The core framework emits events through this bus. UI layers (e.g. the
PySide6 UI in :mod:`gtvfx.validator.ui`) subscribe via plain callbacks and
bridge them to their own signal mechanisms. The core never imports Qt, so
this module stays usable in Unreal, CI, and headless environments.

Event names and payloads
------------------------
- ``run_started``      — ``directory`` (str), ``asset_count`` (int)
- ``asset_started``    — ``asset_path`` (str)
- ``asset_completed``  — ``asset_path`` (str), ``results`` (list[ValidationResult])
- ``run_completed``    — ``report`` (ValidationReport)
- ``run_cancelled``    — ``processed`` (int), ``total`` (int)
- ``log``              — ``level`` (str), ``message`` (str)

Usage::

    from gtvfx.validator.events import EventBus

    bus = EventBus()
    bus.subscribe("asset_completed", lambda asset_path, results: print(asset_path))
    # ... run validation with event_bus=bus ...
    bus.unsubscribe("asset_completed", callback)

"""

from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Callable
from typing import Any

logger = logging.getLogger(__name__)


class EventBus:
    """Simple synchronous observer/event bus.

    Events are dispatched synchronously on the emitting thread. Subscribers
    receive the event payload as keyword arguments. One bad subscriber must
    not break the validation run — subscriber exceptions are caught and
    logged.

    """

    def __init__(self) -> None:
        """Initialise an empty event bus."""
        self._subscribers: dict[str, list[Callable[..., None]]] = defaultdict(list)

    def subscribe(self, event: str, callback: Callable[..., None]) -> None:
        """Register *callback* for *event*.

        Args:
            event: Event name (e.g. ``"asset_completed"``).
            callback: Callable invoked with the event payload as kwargs.

        """
        if callback not in self._subscribers[event]:
            self._subscribers[event].append(callback)

    def unsubscribe(self, event: str, callback: Callable[..., None]) -> None:
        """Remove *callback* from *event*.

        Args:
            event: Event name.
            callback: Previously registered callback.

        """
        try:
            self._subscribers[event].remove(callback)
        except ValueError:
            pass

    def emit(self, event: str, **payload: Any) -> None:
        """Emit *event* with *payload* to all subscribers.

        Subscriber exceptions are caught and logged — one bad subscriber
        must not break the validation run.

        Args:
            event: Event name.
            **payload: Keyword arguments passed to each subscriber.

        """
        for callback in list(self._subscribers.get(event, [])):
            try:
                callback(**payload)
            except Exception:
                logger.exception("[EventBus] Subscriber for '%s' raised.", event)

    def clear(self) -> None:
        """Remove all subscribers (useful in tests)."""
        self._subscribers.clear()

    def __repr__(self) -> str:
        """Return a string representation of the bus."""
        counts = {k: len(v) for k, v in self._subscribers.items() if v}
        return f"EventBus(subscriptions={counts})"
