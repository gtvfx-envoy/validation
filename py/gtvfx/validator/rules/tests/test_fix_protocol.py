"""Tests for the auto-fix protocol and structured failure items.

Covers:
    - FailureItem / FixResult / RuleOption dataclasses
    - AbstractRule.fix_available detection
    - ValidationResult.items and fix_available fields
    - PrefixConventionRule.fix() dry-run and apply behavior

Run via: en python -m pytest py/gtvfx/validator/rules/tests/test_fix_protocol.py
"""

import os
import tempfile
import unittest

from gtvfx.validator.config import Config
from gtvfx.validator.rules.base import (
    FailureItem,
    FixResult,
    RuleOption,
    Severity,
    ValidationResult,
)
from gtvfx.validator.rules.naming import NamingConventionRule, PrefixConventionRule


class TestFailureItem(unittest.TestCase):
    """FailureItem dataclass behavior."""

    def test_str_with_all_fields(self) -> None:
        item = FailureItem(label="File size", actual="72 MB", expected="<= 50 MB")
        s = str(item)
        self.assertIn("File size", s)
        self.assertIn("actual=72 MB", s)
        self.assertIn("expected=<= 50 MB", s)

    def test_str_minimal(self) -> None:
        item = FailureItem(label="Only label")
        self.assertEqual(str(item), "Only label")


class TestFixResult(unittest.TestCase):
    """FixResult dataclass behavior."""

    def test_defaults(self) -> None:
        fr = FixResult(success=True)
        self.assertTrue(fr.success)
        self.assertEqual(fr.mode, "apply")
        self.assertEqual(fr.changes, [])
        self.assertFalse(fr.reversible)

    def test_full(self) -> None:
        fr = FixResult(
            success=True,
            mode="dry-run",
            message="Would rename",
            changes=["Rename a to b"],
            reversible=True,
            undo_hint="Rename b to a",
        )
        self.assertEqual(fr.mode, "dry-run")
        self.assertEqual(len(fr.changes), 1)
        self.assertTrue(fr.reversible)


class TestRuleOption(unittest.TestCase):
    """RuleOption dataclass behavior."""

    def test_numeric_option(self) -> None:
        opt = RuleOption(
            key="max_size",
            label="Max size",
            type=int,
            default=50,
            min_value=0,
            max_value=100,
            step=5,
        )
        self.assertEqual(opt.key, "max_size")
        self.assertIs(opt.type, int)
        self.assertEqual(opt.default, 50)
        self.assertEqual(opt.min_value, 0)
        self.assertEqual(opt.max_value, 100)
        self.assertEqual(opt.step, 5)

    def test_choice_option(self) -> None:
        opt = RuleOption(
            key="mode",
            label="Mode",
            type=str,
            default="a",
            choices=["a", "b", "c"],
        )
        self.assertEqual(opt.choices, ["a", "b", "c"])


class TestFixAvailableDetection(unittest.TestCase):
    """AbstractRule.fix_available correctly detects overridden fix()."""

    def test_base_rule_not_fixable(self) -> None:
        rule = NamingConventionRule(Config())
        self.assertFalse(rule.fix_available)

    def test_prefix_rule_fixable(self) -> None:
        rule = PrefixConventionRule(Config())
        self.assertTrue(rule.fix_available)

    def test_base_fix_raises(self) -> None:
        rule = NamingConventionRule(Config())
        with self.assertRaises(NotImplementedError):
            rule.fix("/tmp/whatever")


class TestValidationResultFields(unittest.TestCase):
    """ValidationResult carries items and fix_available."""

    def test_defaults_empty(self) -> None:
        r = ValidationResult(
            asset_path="/x",
            rule_name="r",
            category="c",
            severity=Severity.ERROR,
            message="m",
            passed=False,
        )
        self.assertEqual(r.items, [])
        self.assertFalse(r.fix_available)

    def test_with_items(self) -> None:
        r = ValidationResult(
            asset_path="/x",
            rule_name="r",
            category="c",
            severity=Severity.ERROR,
            message="m",
            passed=False,
            items=[FailureItem(label="L", actual="a", expected="e")],
            fix_available=True,
        )
        self.assertEqual(len(r.items), 1)
        self.assertTrue(r.fix_available)


class TestPrefixConventionFix(unittest.TestCase):
    """PrefixConventionRule.fix() dry-run and apply behavior."""

    def setUp(self) -> None:
        self.config = Config()
        self.rule = PrefixConventionRule(self.config)
        self.tmpdir = tempfile.mkdtemp()

    def tearDown(self) -> None:
        for f in os.listdir(self.tmpdir):
            os.remove(os.path.join(self.tmpdir, f))
        os.rmdir(self.tmpdir)

    def _makeFile(self, name: str) -> str:
        path = os.path.join(self.tmpdir, name)
        with open(path, "w") as fh:
            fh.write("dummy")
        return path

    def test_dry_run_does_not_mutate(self) -> None:
        bad = self._makeFile("rock.fbx")
        preview = self.rule.fix(bad, dry_run=True)
        self.assertTrue(preview.success)
        self.assertEqual(preview.mode, "dry-run")
        self.assertTrue(preview.reversible)
        # Original still exists, target not created.
        self.assertTrue(os.path.exists(bad))
        self.assertFalse(os.path.exists(os.path.join(self.tmpdir, "SM_rock.fbx")))

    def test_apply_renames(self) -> None:
        bad = self._makeFile("rock.fbx")
        applied = self.rule.fix(bad, dry_run=False)
        self.assertTrue(applied.success)
        self.assertEqual(applied.mode, "apply")
        self.assertFalse(os.path.exists(bad))
        self.assertTrue(os.path.exists(os.path.join(self.tmpdir, "SM_rock.fbx")))

    def test_apply_then_validate_passes(self) -> None:
        bad = self._makeFile("rock.fbx")
        self.rule.fix(bad, dry_run=False)
        new_path = os.path.join(self.tmpdir, "SM_rock.fbx")
        result = self.rule.validate(new_path)
        self.assertTrue(result.passed)

    def test_missing_file(self) -> None:
        fr = self.rule.fix(os.path.join(self.tmpdir, "nope.fbx"), dry_run=True)
        self.assertFalse(fr.success)

    def test_dry_run_detects_destination_collision(self) -> None:
        # When the target name already exists, the dry-run preview must fail
        # instead of promising a rename that would immediately fail.
        bad = self._makeFile("rock.fbx")
        self._makeFile("SM_rock.fbx")
        preview = self.rule.fix(bad, dry_run=True)
        self.assertFalse(preview.success)
        self.assertIn("already exists", preview.message)

    def test_unreal_package_fix_rejected(self) -> None:
        # A raw filesystem rename of a .uasset breaks package references,
        # object names, and redirectors — fix() must refuse it.
        bad = self._makeFile("rock.uasset")
        for dry_run in (True, False):
            fr = self.rule.fix(bad, dry_run=dry_run)
            self.assertFalse(fr.success)
            self.assertIn("Unreal package", fr.message)
        # The file must be left untouched on disk.
        self.assertTrue(os.path.exists(bad))
        self.assertFalse(os.path.exists(os.path.join(self.tmpdir, "SM_rock.uasset")))

    def test_validate_produces_structured_item(self) -> None:
        bad = self._makeFile("rock.fbx")
        result = self.rule.validate(bad)
        self.assertFalse(result.passed)
        self.assertTrue(result.fix_available)
        self.assertEqual(len(result.items), 1)
        self.assertEqual(result.items[0].label, "Filename prefix")


if __name__ == "__main__":
    unittest.main()
