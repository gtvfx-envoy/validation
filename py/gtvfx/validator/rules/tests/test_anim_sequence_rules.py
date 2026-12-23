"""Tests for anim_sequence.py validation rules.

AnimSequence rules read asset data exclusively through the
ValidationContext abstraction; outside Unreal they evaluate against
whatever metadata the context provides.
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
from gtvfx.validator.rules.anim_sequence import (  # type: ignore
    AnimSequenceDurationLimitRule,
    AnimSequenceFrameCountRule,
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


class TestAnimSequenceFrameCountRule(unittest.TestCase):
    """Test AnimSequenceFrameCountRule (metadata-driven)."""

    def setUp(self) -> None:
        self.config = Config()
        self.context = FilesystemContext()
        self._host_patcher = patch("gtvfx.runtime.getCurrentHost", return_value=HostType.UNREAL)
        self._host_patcher.start()

    def tearDown(self) -> None:
        self._host_patcher.stop()

    def test_no_metadata_skips(self) -> None:
        # Missing frame-count and length metadata must skip, not fabricate
        # a one-frame animation and certify success.
        rule = AnimSequenceFrameCountRule(self.config, validation_context=self.context)
        result = rule.validate("/Game/Anims/AS_Run.uasset")
        self.assertTrue(result.passed)
        self.assertTrue(result.skipped)

    def test_validates_with_metadata(self) -> None:
        meta = AssetMetadata(
            path="/Game/Anims/AS_Run.uasset",
            properties={"num_frames": 120, "anim_length": 4.0},
        )
        rule = AnimSequenceFrameCountRule(
            self.config, validation_context=_FakeMetadataContext(meta)
        )
        result = rule.validate("/Game/Anims/AS_Run.uasset")
        self.assertTrue(result.passed)
        self.assertFalse(result.skipped)

    def test_fails_on_excessive_frames(self) -> None:
        meta = AssetMetadata(path="/Game/Anims/AS_Run.uasset", properties={"num_frames": 5000})
        rule = AnimSequenceFrameCountRule(
            self.config, validation_context=_FakeMetadataContext(meta)
        )
        result = rule.validate("/Game/Anims/AS_Run.uasset")
        self.assertFalse(result.passed)

    def test_rule_metadata(self) -> None:
        self.assertEqual(AnimSequenceFrameCountRule.name, "anim_sequence_frame_count")
        self.assertEqual(AnimSequenceFrameCountRule.category, "anim_sequence")


class TestAnimSequenceDurationLimitRule(unittest.TestCase):
    """Test AnimSequenceDurationLimitRule (metadata-driven)."""

    def setUp(self) -> None:
        self.config = Config()
        self.context = FilesystemContext()
        self._host_patcher = patch("gtvfx.runtime.getCurrentHost", return_value=HostType.UNREAL)
        self._host_patcher.start()

    def tearDown(self) -> None:
        self._host_patcher.stop()

    def test_no_metadata_passes(self) -> None:
        rule = AnimSequenceDurationLimitRule(self.config, validation_context=self.context)
        result = rule.validate("/Game/Anims/AS_Run.uasset")
        self.assertTrue(result.passed)

    def test_validates_with_metadata(self) -> None:
        meta = AssetMetadata(
            path="/Game/Anims/AS_Run.uasset",
            properties={"num_frames": 90, "anim_length": 3.0},
        )
        rule = AnimSequenceDurationLimitRule(
            self.config, validation_context=_FakeMetadataContext(meta)
        )
        result = rule.validate("/Game/Anims/AS_Run.uasset")
        self.assertTrue(result.passed)
        self.assertFalse(result.skipped)

    def test_fails_on_excessive_duration(self) -> None:
        meta = AssetMetadata(
            path="/Game/Anims/AS_Run.uasset",
            properties={"num_frames": 3600, "anim_length": 120.0},
        )
        rule = AnimSequenceDurationLimitRule(
            self.config, validation_context=_FakeMetadataContext(meta)
        )
        result = rule.validate("/Game/Anims/AS_Run.uasset")
        self.assertFalse(result.passed)

    def test_rule_metadata(self) -> None:
        self.assertEqual(AnimSequenceDurationLimitRule.name, "anim_sequence_duration_limit")
        self.assertEqual(AnimSequenceDurationLimitRule.category, "anim_sequence")


if __name__ == "__main__":
    unittest.main()
