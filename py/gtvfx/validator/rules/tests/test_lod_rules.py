"""Tests for lod.py validation rules.

LOD rules read asset data exclusively through the ValidationContext
abstraction; outside Unreal they evaluate against whatever metadata the
context provides (e.g. a FilesystemContext yields empty properties, so
rules pass trivially rather than crashing).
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
from gtvfx.validator.rules.lod import LODCountRule, LODScreenSizeRatioRule  # type: ignore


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


class TestLODCountRule(unittest.TestCase):
    """Test LODCountRule (metadata-driven)."""

    def setUp(self) -> None:
        self.config = Config()
        self.context = FilesystemContext()
        self._host_patcher = patch("gtvfx.runtime.getCurrentHost", return_value=HostType.UNREAL)
        self._host_patcher.start()

    def tearDown(self) -> None:
        self._host_patcher.stop()

    def test_no_metadata_skips(self) -> None:
        # Missing LOD metadata (failed collection or unrelated asset class)
        # must skip rather than evaluate as a measured zero.
        rule = LODCountRule(self.config, validation_context=self.context)
        result = rule.validate("/Game/Meshes/SM_Rock.uasset")
        self.assertTrue(result.passed)
        self.assertTrue(result.skipped)

    def test_unrelated_asset_class_skips(self) -> None:
        meta = AssetMetadata(
            path="/Game/Tex/T_Rock.uasset",
            asset_class="Texture2D",
            properties={"lod_count": 0},
        )
        rule = LODCountRule(self.config, validation_context=_FakeMetadataContext(meta))
        result = rule.validate("/Game/Tex/T_Rock.uasset")
        self.assertTrue(result.skipped)

    def test_validates_with_metadata(self) -> None:
        meta = AssetMetadata(
            path="/Game/Meshes/SM_Rock.uasset",
            asset_class="StaticMesh",
            properties={"lod_count": 3},
        )
        rule = LODCountRule(self.config, validation_context=_FakeMetadataContext(meta))
        result = rule.validate("/Game/Meshes/SM_Rock.uasset")
        self.assertTrue(result.passed)
        self.assertFalse(result.skipped)

    def test_fails_on_too_many_lods(self) -> None:
        meta = AssetMetadata(
            path="/Game/Meshes/SM_Rock.uasset",
            asset_class="StaticMesh",
            properties={"lod_count": 20},
        )
        rule = LODCountRule(self.config, validation_context=_FakeMetadataContext(meta))
        result = rule.validate("/Game/Meshes/SM_Rock.uasset")
        self.assertFalse(result.passed)

    def test_rule_metadata(self) -> None:
        self.assertEqual(LODCountRule.name, "lod_count")
        self.assertEqual(LODCountRule.category, "lod")


class TestLODScreenSizeRatioRule(unittest.TestCase):
    """Test LODScreenSizeRatioRule (metadata-driven)."""

    def setUp(self) -> None:
        self.config = Config()
        self.context = FilesystemContext()
        self._host_patcher = patch("gtvfx.runtime.getCurrentHost", return_value=HostType.UNREAL)
        self._host_patcher.start()

    def tearDown(self) -> None:
        self._host_patcher.stop()

    def test_no_metadata_skips(self) -> None:
        # A metadata object without LOD data must not certify success.
        rule = LODScreenSizeRatioRule(self.config, validation_context=self.context)
        result = rule.validate("/Game/Meshes/SM_Rock.uasset")
        self.assertTrue(result.skipped)

    def test_unrelated_asset_class_skips(self) -> None:
        meta = AssetMetadata(
            path="/Game/Anims/AS_Run.uasset",
            asset_class="AnimSequence",
            properties={"lod_count": 1},
        )
        rule = LODScreenSizeRatioRule(self.config, validation_context=_FakeMetadataContext(meta))
        result = rule.validate("/Game/Anims/AS_Run.uasset")
        self.assertTrue(result.skipped)

    def test_validates_with_metadata(self) -> None:
        meta = AssetMetadata(
            path="/Game/Meshes/SM_Rock.uasset",
            asset_class="StaticMesh",
            properties={"lod_count": 3, "lod_screen_sizes": [4.0, 2.0, 1.0]},
        )
        rule = LODScreenSizeRatioRule(self.config, validation_context=_FakeMetadataContext(meta))
        result = rule.validate("/Game/Meshes/SM_Rock.uasset")
        self.assertTrue(result.passed)
        self.assertFalse(result.skipped)

    def test_fails_on_increasing_screen_sizes(self) -> None:
        meta = AssetMetadata(
            path="/Game/Meshes/SM_Rock.uasset",
            asset_class="StaticMesh",
            properties={"lod_count": 3, "lod_screen_sizes": [1.0, 2.0, 4.0]},
        )
        rule = LODScreenSizeRatioRule(self.config, validation_context=_FakeMetadataContext(meta))
        result = rule.validate("/Game/Meshes/SM_Rock.uasset")
        self.assertFalse(result.passed)

    def test_rule_metadata(self) -> None:
        self.assertEqual(LODScreenSizeRatioRule.name, "lod_screen_size_ratio")
        self.assertEqual(LODScreenSizeRatioRule.category, "lod")


if __name__ == "__main__":
    unittest.main()
