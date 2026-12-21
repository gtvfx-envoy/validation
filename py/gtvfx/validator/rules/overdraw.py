"""overdraw.py — Heuristic overdraw detection rule.

True overdraw measurement requires GPU profiling. This rule flags
materials using translucent or additive blend modes because they are
common overdraw risk indicators.
"""

from gtvfx.runtime import HostType

from ..metadata_keys import BLEND_MODE
from ..registry import registry
from .base import AbstractRule, Severity, ValidationResult


@registry.register
class OverdrawHeuristicRule(AbstractRule):
    """Flags materials likely to cause overdraw using blend mode heuristics.

    Heuristics checked (inside Unreal — full material inspection):

    1. Translucent or Additive blend mode.

    Attributes:
        name: Rule identifier ``"overdraw_heuristic"``.
        category: Rule category ``"overdraw"``.
        severity: :attr:`Severity.INFO`.
        context: Requires Unreal Engine (HostType.UNREAL).

    """

    name = "overdraw_heuristic"
    category = "overdraw"
    severity = Severity.INFO
    context = HostType.UNREAL

    def validate(self, asset_path: str) -> ValidationResult:
        """Check *asset_path* for heuristic overdraw risk indicators.

        Heuristics checked (inside Unreal — full material inspection):

        1. Translucent or Additive blend mode.

        Args:
            asset_path: Unreal content path of the Material asset to inspect.

        Returns:
            A :class:`ValidationResult` describing the check outcome.

        """
        if not self.isEnabled():
            return self._makeSkipped(asset_path, "Rule disabled via config.")

        # Read BLEND_MODE directly from the collected metadata. Loading the
        # live host object here would inspect arbitrary assets (UnrealContext
        # also loads textures and meshes) and breaks metadata-only contexts.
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
                "Blend-mode metadata not available — overdraw heuristics require "
                "a Material asset with collected metadata.",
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
