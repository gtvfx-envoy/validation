"""Offscreen tests for the Qt UI widgets.

Requires the ``Qt`` compatibility shim (Qt.py), provided by the Envoy
environment. Skips cleanly when Qt is absent. Sets QT_QPA_PLATFORM=offscreen
so no display is needed.
Covers:
    - MainWindow construction and rule discovery
    - RuleCard rendering (badges, options, fix button state)
    - ResultPanel with structured failures
    - EventBridge signal forwarding
    - FixDialog graceful handling of no-fix rules

Run via: en python -m pytest py/gtvfx/validator/rules/tests/test_ui.py
"""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from Qt import QtWidgets

    QApplication = QtWidgets.QApplication
except ImportError:  # pragma: no cover
    QApplication = None


@unittest.skipIf(QApplication is None, "Qt compatibility shim (Qt.py) not installed")
class TestUI(unittest.TestCase):
    """Offscreen UI widget tests."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        from gtvfx.validator.config import Config
        from gtvfx.validator.ui import MainWindow

        self.config = Config()
        self.win = MainWindow(config=self.config)

    def test_rules_discovered(self) -> None:
        self.assertGreater(len(self.win._rules), 0)

    def test_rule_cards_match_rules(self) -> None:
        self.assertEqual(len(self.win._ruleList._cards), len(self.win._rules))

    def test_two_tabs(self) -> None:
        self.assertEqual(self.win._tabs.count(), 2)

    def test_result_panel_with_structured_failure(self) -> None:
        from gtvfx.validator.rules.base import (
            FailureItem,
            Severity,
            ValidationResult,
        )

        fake = ValidationResult(
            asset_path="/Game/Test/SM_Rock",
            rule_name="prefix_convention",
            category="naming",
            severity=Severity.ERROR,
            message="File must start with prefix 'SM_'.",
            passed=False,
            items=[
                FailureItem(
                    label="Filename prefix",
                    actual="rock",
                    expected="starts with 'SM_'",
                )
            ],
            fix_available=True,
        )
        self.win._resultPanel.setResults([fake], self.win._rules_by_name)
        # The panel should now contain a failure card.
        self.assertGreaterEqual(self.win._resultPanel._containerLayout.count(), 1)

    def test_result_panel_all_pass(self) -> None:
        from gtvfx.validator.rules.base import Severity, ValidationResult

        ok = ValidationResult(
            asset_path="/Game/OK",
            rule_name="naming_convention",
            category="naming",
            severity=Severity.ERROR,
            message="Passes.",
            passed=True,
        )
        self.win._resultPanel.setResults([ok], self.win._rules_by_name)
        # Summary should indicate all passed.
        self.assertIn("passed", self.win._resultPanel._summary.text().lower())

    def test_event_bridge_forwarding(self) -> None:
        from gtvfx.validator.events import EventBus
        from gtvfx.validator.ui.bridge import EventBridge

        bus = EventBus()
        bridge = EventBridge(bus)
        received = []
        bridge.assetCompleted.connect(lambda p, r: received.append(p))
        bus.emit("asset_completed", asset_path="/Game/X", results=[])
        self.assertEqual(received, ["/Game/X"])
        bridge.disconnect()

    def test_fix_dialog_no_fix_rule(self) -> None:
        from gtvfx.validator.rules.base import Severity, ValidationResult
        from gtvfx.validator.ui.widgets.fix_dialog import FixDialog

        # Pick a rule without a fix.
        no_fix = next((r for r in self.win._rules if not r.fix_available), None)
        self.assertIsNotNone(no_fix)
        fake = ValidationResult(
            asset_path="/Game/X",
            rule_name=no_fix.name,
            category=no_fix.category,
            severity=Severity.ERROR,
            message="Failed.",
            passed=False,
        )
        dlg = FixDialog(no_fix, fake, parent=self.win)
        self.assertIsNotNone(dlg)

    def test_fix_dialog_fixable_rule(self) -> None:
        from gtvfx.validator.rules.base import Severity, ValidationResult
        from gtvfx.validator.rules.naming import PrefixConventionRule
        from gtvfx.validator.ui.widgets.fix_dialog import FixDialog

        rule = PrefixConventionRule(self.config)
        self.assertTrue(rule.fix_available)
        fake = ValidationResult(
            asset_path="/Game/X",
            rule_name="prefix_convention",
            category="naming",
            severity=Severity.ERROR,
            message="Failed.",
            passed=False,
        )
        dlg = FixDialog(rule, fake, parent=self.win)
        self.assertIsNotNone(dlg)


if __name__ == "__main__":
    unittest.main()
