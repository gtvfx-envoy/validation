"""AnimSequence validation rules.

Rules:
    AnimSequenceFrameCountRule: Checks animation sequences for excessive frame counts.
    AnimSequenceDurationLimitRule: Validates animation duration doesn't exceed thresholds.

"""

from __future__ import annotations

import logging

from gt.runtime import HostType

from ..metadata_keys import ANIM_LENGTH, NUM_FRAMES
from ..registry import registry
from .base import AbstractRule, Severity, ValidationResult

logger = logging.getLogger(__name__)


@registry.register
class AnimSequenceFrameCountRule(AbstractRule):
    """Checks animation sequences for excessive frame counts.

    Excessive frame counts indicate unnecessarily long animations — this rule
    flags them for review to ensure they meet production requirements.

    Attributes:
        name: Rule identifier ``"anim_sequence_frame_count"``.
        category: Rule category ``"anim_sequence"``.
        severity: :attr:`Severity.WARNING`.
        context: Requires Unreal Engine host (HostType.UNREAL).

    """

    name = "anim_sequence_frame_count"
    category = "anim_sequence"
    severity = Severity.WARNING
    context = HostType.UNREAL

    def validate(self, asset_path: str) -> ValidationResult:
        """Validate the frame count of the given AnimSequence asset.

        Args:
            asset_path: Content-browser path of the asset to validate.

        Returns:
            A :class:`ValidationResult` indicating whether the frame count is within limits.

        """
        # Use the context abstraction to collect metadata instead of loading
        # the live Unreal object.
        try:
            meta = (
                self._validation_context.collect(asset_path)
                if self._validation_context is not None
                else None
            )
        except (AttributeError, TypeError):
            meta = None

        if meta is None:
            return self._makeSkipped(
                asset_path,
                "AnimSequence frame-count validation requires Unreal Engine host "
                "or filesystem access.",
            )

        try:
            max_frames = self.config.get("max_anim_sequence_frame_count", 1800)

            # Read frame count from the metadata; fall back to estimating from
            # animation length when the context did not provide it.
            num_frames = meta.get_int(NUM_FRAMES, 0)
            if num_frames <= 0:
                anim_length = meta.get_float(ANIM_LENGTH, 0.0)
                fps = 30.0  # Default FPS
                num_frames = max(1, int(round(anim_length * fps)))

            if num_frames > max_frames:
                return self._makeResult(
                    asset_path,
                    passed=False,
                    message=(
                        f"Animation sequence has {num_frames} frames — exceeds maximum of "
                        f"{max_frames}. This may indicate an unnecessarily long animation."
                    ),
                    asset_class="AnimSequence",
                    fix_hint=f"Trim the animation to reduce frame count to {max_frames} or fewer.",
                )
            return self._makeResult(
                asset_path,
                passed=True,
                message=(
                    f"Animation sequence has {num_frames} frames — within limit of {max_frames}."
                ),
                asset_class="AnimSequence",
            )
        except Exception as exc:  # noqa: BLE001 - Unreal bridge safety
            return self._makeSkipped(asset_path, f"Validation error: {exc}")


@registry.register
class AnimSequenceDurationLimitRule(AbstractRule):
    """Validates animation duration doesn't exceed thresholds.

    Animations exceeding 60 seconds may cause pipeline issues — this rule
    flags them for review to ensure they meet production requirements.

    Attributes:
        name: Rule identifier ``"anim_sequence_duration_limit"``.
        category: Rule category ``"anim_sequence"``.
        severity: :attr:`Severity.WARNING`.
        context: Requires Unreal Engine host (HostType.UNREAL).

    """

    name = "anim_sequence_duration_limit"
    category = "anim_sequence"
    severity = Severity.WARNING
    context = HostType.UNREAL

    def validate(self, asset_path: str) -> ValidationResult:
        """Validate the duration of the given AnimSequence asset.

        Args:
            asset_path: Content-browser path of the asset to validate.

        Returns:
            A :class:`ValidationResult` indicating whether the animation duration is within limits.

        """
        # Use the context abstraction to collect metadata instead of loading
        # the live Unreal object.
        try:
            meta = (
                self._validation_context.collect(asset_path)
                if self._validation_context is not None
                else None
            )
        except (AttributeError, TypeError):
            meta = None

        if meta is None:
            return self._makeSkipped(
                asset_path,
                "AnimSequence duration validation requires Unreal Engine host "
                "or filesystem access.",
            )

        try:
            max_duration = self.config.get("max_anim_sequence_duration_seconds", 60.0)

            # Read animation duration from the metadata; fall back to
            # estimating from frame count when not provided.
            anim_length = meta.get_float(ANIM_LENGTH, 0.0)
            if anim_length <= 0:
                num_frames = meta.get_int(NUM_FRAMES, 0)
                fps = 30.0  # Default FPS
                anim_length = max(0.1, num_frames / fps)

            if anim_length > max_duration:
                return self._makeResult(
                    asset_path,
                    passed=False,
                    message=(
                        f"Animation sequence has duration {anim_length:.1f}s — exceeds maximum of "
                        f"{max_duration}s. This may cause pipeline issues."
                    ),
                    asset_class="AnimSequence",
                    fix_hint=f"Trim or loop the animation to fit within {max_duration} seconds.",
                )
            return self._makeResult(
                asset_path,
                passed=True,
                message=(
                    f"Animation sequence has duration {anim_length:.1f}s — within limit of "
                    f"{max_duration}s."
                ),
                asset_class="AnimSequence",
            )
        except Exception as exc:  # noqa: BLE001 - Unreal bridge safety
            return self._makeSkipped(asset_path, f"Validation error: {exc}")
