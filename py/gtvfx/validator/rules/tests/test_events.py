"""Tests for the host-agnostic EventBus.

Covers subscribe/emit/unsubscribe, payload delivery, subscriber exception
isolation, and clear().

Run via: en python -m pytest py/gtvfx/validator/rules/tests/test_events.py
"""

import unittest

from gtvfx.validator.events import EventBus


class TestEventBus(unittest.TestCase):
    """EventBus subscribe/emit/unsubscribe behavior."""

    def setUp(self) -> None:
        self.bus = EventBus()
        self.received: list[dict] = []

    def _cb(self, **kwargs) -> None:
        self.received.append(kwargs)

    def test_subscribe_and_emit(self) -> None:
        self.bus.subscribe("asset_completed", self._cb)
        self.bus.emit("asset_completed", asset_path="/Game/X", results=[])
        self.assertEqual(len(self.received), 1)
        self.assertEqual(self.received[0]["asset_path"], "/Game/X")
        self.assertEqual(self.received[0]["results"], [])

    def test_multiple_subscribers(self) -> None:
        calls = []
        self.bus.subscribe("run_started", lambda **kw: calls.append("a"))
        self.bus.subscribe("run_started", lambda **kw: calls.append("b"))
        self.bus.emit("run_started", directory="/d", asset_count=3)
        self.assertEqual(calls, ["a", "b"])

    def test_unsubscribe(self) -> None:
        self.bus.subscribe("log", self._cb)
        self.bus.unsubscribe("log", self._cb)
        self.bus.emit("log", level="INFO", message="hi")
        self.assertEqual(self.received, [])

    def test_unsubscribe_idempotent(self) -> None:
        # Unsubscribing a callback that was never subscribed must not raise.
        self.bus.unsubscribe("log", self._cb)
        self.bus.unsubscribe("log", self._cb)

    def test_subscriber_exception_isolated(self) -> None:
        good = []

        def bad(**_kw) -> None:
            raise RuntimeError("subscriber boom")

        self.bus.subscribe("asset_completed", bad)
        self.bus.subscribe("asset_completed", lambda **kw: good.append(kw))
        # Must not raise despite the bad subscriber.
        self.bus.emit("asset_completed", asset_path="/x", results=[])
        self.assertEqual(len(good), 1)

    def test_emit_unknown_event_noop(self) -> None:
        # Emitting an event with no subscribers must not raise.
        self.bus.emit("nonexistent_event", foo=1)

    def test_duplicate_subscribe_ignored(self) -> None:
        self.bus.subscribe("log", self._cb)
        self.bus.subscribe("log", self._cb)  # duplicate
        self.bus.emit("log", level="INFO", message="hi")
        self.assertEqual(len(self.received), 1)

    def test_clear(self) -> None:
        self.bus.subscribe("log", self._cb)
        self.bus.clear()
        self.bus.emit("log", level="INFO", message="hi")
        self.assertEqual(self.received, [])

    def test_repr(self) -> None:
        self.bus.subscribe("log", self._cb)
        r = repr(self.bus)
        self.assertIn("EventBus", r)
        self.assertIn("log", r)


if __name__ == "__main__":
    unittest.main()
