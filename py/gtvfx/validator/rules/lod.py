"""Level of Detail (LOD) validation rules.

Rules:
    LODCountRule: Validates the LOD count for StaticMesh and SkeletalMesh assets.
    LODScreenSizeRatioRule: Validates that LOD screen size thresholds decrease monotonically.

"""

from __future__ import annotations

from gtvfx.runtime import HostType

from ..metadata_keys import LOD_COUNT, LOD_SCREEN_SIZES
from ..registry import registry
from .base import AbstractRule, Severity, ValidationResult


@registry.register
class LODCountRule(AbstractRule):
    """Validates the LOD count for StaticMesh and SkeletalMesh assets.

    Attributes:
        name: Rule identifier ``"lod_count"``.
        category: Rule category ``"lod"``.
        severity: :attr:`Severity.ERROR`.
        context: Requires Unreal Engine (HostType.UNREAL).

    """

    name = "lod_count"
    category = "lod"
    severity = Severity.ERROR
    context = HostType.UNREAL

    def validate(self, asset_path: str) -> ValidationResult:
        """Validate the LOD count of the given mesh asset.

        Args:
            asset_path: Content-browser path of the asset to validate.

        Returns:
            A :class:`ValidationResult` indicating whether the LOD count is within
            the configured minimum and maximum bounds.

        """
        # Use the context abstraction to collect metadata instead of loading
        # the live Unreal object and doing isinstance checks.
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
                "LOD count validation requires Unreal Engine host or filesystem access.",
            )

        # Only mesh assets carry LOD data. Missing LOD metadata (failed
        # collection, unrelated asset class) must skip, not evaluate as zero.
        asset_class = meta.asset_class or ""
        if asset_class not in ("StaticMesh", "SkeletalMesh"):
            return self._makeSkipped(
                asset_path,
                "LOD count check only applies to StaticMesh/SkeletalMesh assets.",
            )
        if LOD_COUNT not in meta.properties:
            return self._makeSkipped(
                asset_path,
                "LOD count metadata is unavailable for this asset.",
            )

        try:
            lod_count = meta.get_int(LOD_COUNT, 0)
            min_lods: int = self.config.get("min_lod_count", 1)
            max_lods: int = self.config.get("max_lod_count", 8)

            if lod_count < min_lods:
                return self._makeResult(
                    asset_path,
                    passed=False,
                    message=f"{asset_class} has {lod_count} LOD(s) — minimum is {min_lods}.",
                    asset_class=asset_class,
                    fix_hint=f"Add at least {min_lods - lod_count} more LOD level(s).",
                )
            if lod_count > max_lods:
                return self._makeResult(
                    asset_path,
                    passed=False,
                    message=f"{asset_class} has {lod_count} LOD(s) — maximum is {max_lods}.",
                    asset_class=asset_class,
                    fix_hint=f"Remove {lod_count - max_lods} LOD level(s).",
                )
            return self._makeResult(
                asset_path,
                passed=True,
                message=f"{asset_class} has {lod_count} LOD(s) — within [{min_lods}, {max_lods}].",
                asset_class=asset_class,
            )
        except Exception as exc:  # noqa: BLE001 - Unreal bridge safety
            return self._makeSkipped(asset_path, f"Validation error: {exc}")


@registry.register
class LODScreenSizeRatioRule(AbstractRule):
    """Validates that LOD screen size thresholds decrease monotonically.

    Attributes:
        name: Rule identifier ``"lod_screen_size_ratio"``.
        category: Rule category ``"lod"``.
        severity: :attr:`Severity.WARNING`.
        context: Requires Unreal Engine (HostType.UNREAL).

    """

    name = "lod_screen_size_ratio"
    category = "lod"
    severity = Severity.WARNING
    context = HostType.UNREAL

    def validate(self, asset_path: str) -> ValidationResult:
        """Validate that LOD screen size thresholds decrease monotonically.

        Args:
            asset_path: Content-browser path of the asset to validate.

        Returns:
            A :class:`ValidationResult` indicating whether screen size values
            decrease correctly across all LOD levels.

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
                "LOD screen size validation requires Unreal Engine host or filesystem access.",
            )

        # Screen-size data only exists for StaticMesh with collected LOD
        # metadata; an empty properties dict must not report success.
        asset_class = meta.asset_class or ""
        if asset_class != "StaticMesh":
            return self._makeSkipped(
                asset_path,
                "LOD screen size check only applies to StaticMesh assets.",
            )
        if LOD_COUNT not in meta.properties:
            return self._makeSkipped(
                asset_path,
                "LOD count metadata is unavailable for this asset.",
            )

        try:
            lod_count = meta.get_int(LOD_COUNT, 0)
            if lod_count < 2:
                return self._makeResult(
                    asset_path,
                    passed=True,
                    message="Only one LOD — no screen size ratio to validate.",
                    asset_class="StaticMesh",
                )

            # The context must provide LOD screen sizes in the metadata.
            screen_sizes = meta.properties.get(LOD_SCREEN_SIZES, [])
            if not isinstance(screen_sizes, (list, tuple)):
                return self._makeSkipped(
                    asset_path,
                    "LOD screen size data not provided by the current context.",
                )
            if len(screen_sizes) < lod_count:
                return self._makeSkipped(
                    asset_path,
                    "Could not read LOD screen sizes for all LOD levels.",
                )
            screen_sizes = list(screen_sizes)[:lod_count]

            self.config.get("min_lod_screen_size_ratio", 0.5)
            violations = []
            for i in range(1, len(screen_sizes)):
                prev = screen_sizes[i - 1]
                curr = screen_sizes[i]
                if prev <= 0:
                    continue
                # Screen sizes should be strictly decreasing
                if curr >= prev:
                    violations.append(
                        f"LOD{i - 1}({prev:.3f}) -> LOD{i}({curr:.3f}): not decreasing"
                    )

            if violations:
                return self._makeResult(
                    asset_path,
                    passed=False,
                    message=(
                        f"LOD screen size thresholds not monotonically decreasing: {violations}."
                    ),
                    asset_class="StaticMesh",
                    fix_hint=(
                        "Adjust LOD screen size thresholds in the Static "
                        "Mesh Editor to decrease with each LOD."
                    ),
                )
            return self._makeResult(
                asset_path,
                passed=True,
                message=f"LOD screen size thresholds decrease correctly across {lod_count} LODs.",
                asset_class="StaticMesh",
            )
        except Exception as exc:  # noqa: BLE001 - Unreal bridge safety
            return self._makeSkipped(asset_path, f"Validation error: {exc}")
