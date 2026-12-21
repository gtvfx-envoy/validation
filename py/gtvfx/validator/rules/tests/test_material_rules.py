"""Tests for material.py validation rules.

These rules read asset data exclusively through the ValidationContext
abstraction; outside Unreal they evaluate against whatever metadata the
context provides.

Also regression-proofs the ``__init__`` signature fix: these rule classes
previously overrode ``__init__`` with an incompatible ``context: HostType``
parameter that did not accept the ``validation_context=`` keyword
``ValidationRunner`` always passes, causing a ``TypeError`` that crashed
the entire runner under ``HostType.UNREAL``. Constructing each rule here
via ``validation_context=`` (as the runner does) guards against that
regression recurring.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent  # goes to V:\repo\gtvfx-contrib\gt\validation
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import unittest
from unittest.mock import patch

from gtvfx.runtime import HostType  # type: ignore

from gtvfx.validator.config import Config  # type: ignore
from gtvfx.validator.context.base import AssetMetadata, ValidationContext  # type: ignore
from gtvfx.validator.context.filesystem import FilesystemContext  # type: ignore
from gtvfx.validator.rules.material import (  # type: ignore
    MaterialComplexityRule,
    MaterialSlotCountRule,
    MaxTranslucentMaterialsRule,
)


class _FakeMetadataContext(ValidationContext):
    """Minimal ValidationContext stub returning one pre-built AssetMetadata."""

    def __init__(self, metadata: AssetMetadata) -> None:
        self._metadata = metadata

    def isAvailable(self) -> bool:
        """Return True; this stub is always usable in tests."""
        return True

    def collect(self, asset_path: str) -> AssetMetadata:
        """Return the pre-built metadata regardless of asset_path."""
        return self._metadata


class TestMaterialSlotCountRule(unittest.TestCase):
    """Test MaterialSlotCountRule (metadata-driven)."""

    def setUp(self) -> None:
        self.config = Config()
        self.context = FilesystemContext()
        self._host_patcher = patch("gtvfx.runtime.getCurrentHost", return_value=HostType.UNREAL)
        self._host_patcher.start()

    def tearDown(self) -> None:
        self._host_patcher.stop()

    def test_constructs_with_validation_context_keyword(self) -> None:
        """Regression: must accept validation_context= as ValidationRunner passes it."""
        rule = MaterialSlotCountRule(self.config, validation_context=self.context)
        self.assertIsInstance(rule, MaterialSlotCountRule)

    def test_class_level_context_not_shadowed(self) -> None:
        """Regression: __init__ must not shadow the class-level context attribute."""
        rule = MaterialSlotCountRule(self.config, validation_context=self.context)
        self.assertEqual(type(rule).context, rule.context)

    def test_no_metadata_passes(self) -> None:
        rule = MaterialSlotCountRule(self.config, validation_context=self.context)
        result = rule.validate("/Game/Materials/M_Hero.uasset")
        self.assertTrue(result.passed)

    def test_validates_with_metadata(self) -> None:
        meta = AssetMetadata(
            path="/Game/Materials/M_Hero.uasset",
            asset_class="Material",
            properties={"material_dependency_count": 2},
        )
        rule = MaterialSlotCountRule(self.config, validation_context=_FakeMetadataContext(meta))
        result = rule.validate("/Game/Materials/M_Hero.uasset")
        self.assertTrue(result.passed)
        self.assertFalse(result.skipped)

    def test_fails_on_excessive_slots(self) -> None:
        meta = AssetMetadata(
            path="/Game/Materials/M_Hero.uasset",
            asset_class="Material",
            properties={"material_dependency_count": 10},
        )
        rule = MaterialSlotCountRule(self.config, validation_context=_FakeMetadataContext(meta))
        result = rule.validate("/Game/Materials/M_Hero.uasset")
        self.assertFalse(result.passed)

    def test_skips_non_material_asset(self) -> None:
        # Mesh slots are validated by the mesh rules, not here.
        meta = AssetMetadata(
            path="/Game/Meshes/SM_Hero.uasset",
            asset_class="StaticMesh",
            properties={"material_slot_count": 10},
        )
        rule = MaterialSlotCountRule(self.config, validation_context=_FakeMetadataContext(meta))
        result = rule.validate("/Game/Meshes/SM_Hero.uasset")
        self.assertTrue(result.skipped)

    def test_skips_when_dependency_count_unavailable(self) -> None:
        meta = AssetMetadata(
            path="/Game/Materials/M_Hero.uasset",
            asset_class="Material",
            properties={},
        )
        rule = MaterialSlotCountRule(self.config, validation_context=_FakeMetadataContext(meta))
        result = rule.validate("/Game/Materials/M_Hero.uasset")
        self.assertTrue(result.skipped)


class TestMaterialComplexityRule(unittest.TestCase):
    """Test MaterialComplexityRule (metadata-driven)."""

    def setUp(self) -> None:
        self.config = Config()
        self.context = FilesystemContext()
        self._host_patcher = patch("gtvfx.runtime.getCurrentHost", return_value=HostType.UNREAL)
        self._host_patcher.start()

    def tearDown(self) -> None:
        self._host_patcher.stop()

    def test_constructs_with_validation_context_keyword(self) -> None:
        """Regression: must accept validation_context= as ValidationRunner passes it."""
        rule = MaterialComplexityRule(self.config, validation_context=self.context)
        self.assertIsInstance(rule, MaterialComplexityRule)

    def test_class_level_context_not_shadowed(self) -> None:
        """Regression: __init__ must not shadow the class-level context attribute."""
        rule = MaterialComplexityRule(self.config, validation_context=self.context)
        self.assertEqual(type(rule).context, rule.context)

    def test_no_metadata_skips(self) -> None:
        rule = MaterialComplexityRule(self.config, validation_context=self.context)
        result = rule.validate("/Game/Materials/M_Hero.uasset")
        self.assertTrue(result.passed)
        self.assertTrue(result.skipped)

    def test_validates_with_metadata(self) -> None:
        meta = AssetMetadata(
            path="/Game/Materials/M_Hero.uasset",
            properties={"blend_mode": "OPAQUE"},
        )
        rule = MaterialComplexityRule(self.config, validation_context=_FakeMetadataContext(meta))
        result = rule.validate("/Game/Materials/M_Hero.uasset")
        self.assertTrue(result.passed)
        self.assertFalse(result.skipped)

    def test_fails_on_translucent(self) -> None:
        meta = AssetMetadata(
            path="/Game/Materials/M_Hero.uasset",
            properties={"blend_mode": "TRANSLUCENT"},
        )
        rule = MaterialComplexityRule(self.config, validation_context=_FakeMetadataContext(meta))
        result = rule.validate("/Game/Materials/M_Hero.uasset")
        self.assertFalse(result.passed)


class _FakePackageBlendModeContext(ValidationContext):
    """Stub context exposing collectPackageBlendModes for package-scope tests."""

    def __init__(self, blend_modes: list[str]) -> None:
        self._blend_modes = blend_modes

    def isAvailable(self) -> bool:
        """Return True; this stub is always usable in tests."""
        return True

    def collect(self, asset_path: str) -> AssetMetadata:
        """Return empty metadata; package tests use collectPackageBlendModes."""
        return AssetMetadata(path=asset_path)

    def collectPackageBlendModes(self, package_path: str) -> list[str]:
        """Return the pre-built blend-mode list."""
        return self._blend_modes


class TestMaxTranslucentMaterialsRule(unittest.TestCase):
    """Test MaxTranslucentMaterialsRule (package-scope, metadata-driven)."""

    def setUp(self) -> None:
        self.config = Config()
        self.context = FilesystemContext()
        self._host_patcher = patch("gtvfx.runtime.getCurrentHost", return_value=HostType.UNREAL)
        self._host_patcher.start()

    def tearDown(self) -> None:
        self._host_patcher.stop()

    def test_constructs_with_validation_context_keyword(self) -> None:
        """Regression: must accept validation_context= as ValidationRunner passes it."""
        rule = MaxTranslucentMaterialsRule(self.config, validation_context=self.context)
        self.assertIsInstance(rule, MaxTranslucentMaterialsRule)

    def test_class_level_context_not_shadowed(self) -> None:
        """Regression: __init__ must not shadow the class-level context attribute."""
        rule = MaxTranslucentMaterialsRule(self.config, validation_context=self.context)
        self.assertEqual(type(rule).context, rule.context)

    def test_no_package_metadata_skips(self) -> None:
        rule = MaxTranslucentMaterialsRule(self.config, validation_context=self.context)
        result = rule.validate("/Game/Levels/L_Hangar")
        self.assertTrue(result.passed)
        self.assertTrue(result.skipped)

    def test_validates_with_package_metadata(self) -> None:
        ctx = _FakePackageBlendModeContext(["OPAQUE", "TRANSLUCENT"])
        rule = MaxTranslucentMaterialsRule(self.config, validation_context=ctx)
        result = rule.validate("/Game/Levels/L_Hangar")
        self.assertTrue(result.passed)
        self.assertFalse(result.skipped)

    def test_fails_when_limit_exceeded(self) -> None:
        # Default max_translucent_materials is 2; the check is strict (>).
        ctx = _FakePackageBlendModeContext(["TRANSLUCENT", "ADDITIVE", "TRANSLUCENT"])
        rule = MaxTranslucentMaterialsRule(self.config, validation_context=ctx)
        result = rule.validate("/Game/Levels/L_Hangar")
        self.assertFalse(result.passed)


if __name__ == "__main__":
    unittest.main()
