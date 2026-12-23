"""Tests for ContextFactory host lookup.

``HostType`` values are lowercase strings (e.g. ``"unreal"``) while
callers register with uppercase keys (e.g. ``"UNREAL"``); the factory
must normalize so the lookup never misses.
"""

from __future__ import annotations

import sys
import types
import unittest

from gtvfx.validator.context.filesystem import FilesystemContext
from gtvfx.validator.context_factory import ContextFactory


class FakeHostContext:
    """Stand-in for a host-specific context; instantiation never fails."""


class TestHostLookupNormalization(unittest.TestCase):
    """Registered keys and detected HostType values must match case-insensitively."""

    def setUp(self) -> None:
        """Reset the factory singleton before each test."""
        self._saved = dict(ContextFactory._contexts)
        ContextFactory.reset()
        ContextFactory._contexts.clear()
        self.addCleanup(self._restore)

    def _restore(self) -> None:
        """Restore the factory's previous state."""
        ContextFactory._contexts.clear()
        ContextFactory._contexts.update(self._saved)
        ContextFactory.reset()

    def _injectHost(self, value: str) -> None:
        """Inject a fake gtvfx.runtime reporting the given host value."""
        fake_runtime = types.ModuleType("gtvfx.runtime")
        fake_runtime.getCurrentHost = (  # type: ignore[attr-defined]
            lambda: types.SimpleNamespace(value=value)
        )
        sys.modules["gtvfx.runtime"] = fake_runtime
        self.addCleanup(lambda: sys.modules.pop("gtvfx.runtime", None))

    def testUppercaseRegistrationMatchesLowercaseHost(self) -> None:
        """A context registered with an uppercase key is selected for a lowercase HostType."""
        ContextFactory().register("UNREAL", FakeHostContext)
        self._injectHost("unreal")
        self.assertIsInstance(ContextFactory().get_context(), FakeHostContext)

    def testLowercaseRegistrationMatchesUppercaseHost(self) -> None:
        """The reverse casing mismatch resolves too."""
        ContextFactory().register("unreal", FakeHostContext)
        self._injectHost("UNREAL")
        self.assertIsInstance(ContextFactory().get_context(), FakeHostContext)

    def testUnknownHostFallsBackToFilesystem(self) -> None:
        """An unregistered host falls back to FilesystemContext."""
        self._injectHost("some_new_host")
        self.assertIsInstance(ContextFactory().get_context(), FilesystemContext)


if __name__ == "__main__":
    unittest.main()
