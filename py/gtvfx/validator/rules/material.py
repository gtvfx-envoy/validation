"""Material validation rules.

Rules:
    MaterialSlotCountRule: Validates material slot count limits.
    MaterialComplexityRule: Flags Translucent or Additive blend modes as overdraw risks.
    MaxTranslucentMaterialsRule: Checks translucent material count against config limit.

All rules read asset data exclusively through the :class:`ValidationContext`
abstraction — no module in this file imports ``unreal`` directly.

"""

from __future__ import annotations

import logging

from gtvfx.runtime import HostType

from ..metadata_keys import BLEND_MODE, MATERIAL_DEPENDENCY_COUNT
from ..registry import registry
from .base import AbstractRule, Severity, ValidationResult

logger = logging.getLogger(__name__)


@registry.register
class MaterialSlotCountRule(AbstractRule):
    """Validates that materials don't exceed configured slot count.

    Attributes:
        name: Rule identifier ``"material_slot_count"``.
        category: Rule category ``"material"``.
        severity: :attr:`Severity.WARNING`.

    """

    name = "material_slot_count"
    category = "material"
    severity = Severity.WARNING
    context = HostType.UNREAL  # Only runs in Unreal

    def validate(self, asset_path: str) -> ValidationResult:
        """Validate the material slot count for the given asset.

        Args:
            asset_path: Unreal content path of the Material asset to inspect.

        Returns:
            A :class:`ValidationResult` describing the check outcome.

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
                "Material slot validation requires Unreal Engine host or filesystem access.",
            )

        # Material-only scope: mesh slots are validated by the mesh rules, not
        # here. Anything that is not a Material asset is skipped.
        if getattr(meta, "asset_class", "") != "Material":
            return self._makeSkipped(
                asset_path,
                f"Material dependency check applies to Material assets only "
                f"(got '{getattr(meta, 'asset_class', 'unknown')}').",
            )

        # Skip rather than evaluate an unavailable measurement as zero.
        if not meta.has(MATERIAL_DEPENDENCY_COUNT):
            return self._makeSkipped(
                asset_path,
                "Material dependency count is unavailable in the current context.",
            )

        try:
            max_slots = self.config.get("max_material_slots", 4)
            actual_slots = meta.get_int(MATERIAL_DEPENDENCY_COUNT, 0)

            if actual_slots > max_slots:
                return self._makeResult(
                    asset_path,
                    passed=False,
                    message=(
                        f"Material uses {actual_slots} material dependencies - exceeds limit of "
                        f"{max_slots}."
                    ),
                    fix_hint=f"Reduce the number of material references to {max_slots} or fewer.",
                )
            return self._makeResult(
                asset_path,
                passed=True,
                message=(
                    f"Material uses {actual_slots} material dependencies - within limit of "
                    f"{max_slots}."
                ),
            )
        except Exception as exc:  # noqa: BLE001 - Unreal bridge safety
            return self._makeSkipped(asset_path, f"Validation error: {exc}")


@registry.register
class MaterialComplexityRule(AbstractRule):
    """Flags materials likely to cause overdraw using blend mode heuristics.

    Heuristics checked (inside Unreal - full material inspection):

    1. Translucent or Additive blend mode.

    Attributes:
        name: Rule identifier ``"material_complexity"``.
        category: Rule category ``"material"``.
        severity: :attr:`Severity.INFO`.

    """

    name = "material_complexity"
    category = "material"
    severity = Severity.INFO
    context = HostType.UNREAL  # Only runs in Unreal

    def validate(self, asset_path: str) -> ValidationResult:
        """Check *asset_path* for heuristic overdraw risk indicators.

        Heuristics checked (inside Unreal - full material inspection):

        1. Translucent or Additive blend mode.

        Args:
            asset_path: Unreal content path of the Material asset to inspect.

        Returns:
            A :class:`ValidationResult` describing the check outcome.

        """
        if not self.isEnabled():
            return self._makeSkipped(asset_path, "Rule disabled via config.")

        # Read the blend mode through the context abstraction. The context
        # exposes it via the canonical BLEND_MODE property key.
        blend_mode = ""
        if self._validation_context is not None:
            try:
                meta = self._validation_context.collect(asset_path)
                blend_mode = meta.get_str(BLEND_MODE, "")
            except Exception:  # noqa: BLE001 - context may not provide it
                pass

        if not blend_mode:
            return self._makeSkipped(
                asset_path,
                "Material complexity check requires blend-mode metadata from the current context.",
            )

        is_translucent = "TRANSLUCENT" in blend_mode
        is_additive = "ADDITIVE" in blend_mode

        indicators = []
        if is_translucent:
            indicators.append("Translucent blend mode")
        if is_additive:
            indicators.append("Additive blend mode")

        if indicators:
            return self._makeResult(
                asset_path,
                passed=False,
                message=f"Overdraw risk indicators: {'; '.join(indicators)}.",
                fix_hint=(
                    "Profile with r.ShowFlag.ShaderComplexity 1 in the editor "
                    "to verify actual overdraw."
                ),
                asset_class="Material",
            )

        return self._makeResult(
            asset_path,
            passed=True,
            message="No overdraw risk indicators detected.",
            asset_class="Material",
        )


@registry.register
class MaxTranslucentMaterialsRule(AbstractRule):
    """Checks total count of translucent materials in a level against config limit.

    This rule validates at the package/level scope - it iterates through all
    assets in the given Unreal package path and counts how many use
    Translucent or Additive blend modes.  If the total exceeds the configured
    maximum, the result fails with the excess count reported.

    Attributes:
        name: Rule identifier ``"max_translucent_materials"``.
        category: Rule category ``"material"``.
        severity: :attr:`Severity.WARNING`.

    """

    name = "max_translucent_materials"
    category = "material"
    severity = Severity.WARNING
    context = HostType.UNREAL  # Only runs in Unreal

    def validate(self, asset_path: str) -> ValidationResult:
        """Validate the total translucent material count for a level/package.

        Args:
            asset_path: Unreal content path of the package (e.g., ``"/Game/MyLevel"``).

        Returns:
            A :class:`ValidationResult` describing whether the level stays within
            the configured maximum number of translucent materials.

        """
        if not self.isEnabled():
            return self._makeSkipped(asset_path, "Rule disabled via config.")

        try:
            max_limit = self.config.get("max_translucent_materials", 2)
        except Exception as exc:  # noqa: BLE001 - Unreal bridge safety
            return self._makeSkipped(asset_path, f"Config error: {exc}")

        # The context must expose a package-level blend-mode inventory for
        # this rule. Contexts that cannot provide it yield a skipped result.
        package_blend_modes: list[str] = []
        if self._validation_context is not None:
            try:
                collect = getattr(self._validation_context, "collectPackageBlendModes", None)
                if callable(collect):
                    package_blend_modes = list(collect(asset_path))
            except Exception:  # noqa: BLE001 - context may not provide it
                package_blend_modes = []

        if not package_blend_modes:
            return self._makeSkipped(
                asset_path,
                "Translucent-material counting requires package-level blend-mode "
                "metadata from the current context.",
            )

        translucent_count = sum(
            1
            for blend_mode in package_blend_modes
            if "TRANSLUCENT" in blend_mode or "ADDITIVE" in blend_mode
        )

        if translucent_count > max_limit:
            return self._makeResult(
                asset_path,
                passed=False,
                message=(
                    f"{translucent_count} translucent materials found - exceeds limit of "
                    f"{max_limit}."
                ),
                fix_hint=(
                    f"Reduce the number of translucent/additive materials "
                    f"in this package to {max_limit} or fewer."
                ),
            )

        return self._makeResult(
            asset_path,
            passed=True,
            message=(
                f"{translucent_count} translucent materials found - within limit of {max_limit}."
            ),
        )
