"""overdraw.py — Heuristic overdraw detection rule.

True overdraw measurement requires GPU profiling. This rule flags
materials using translucent or additive blend modes because they are
common overdraw risk indicators.
"""

from gt.runtime import HostType

from ..metadata_keys import BLEND_MODE
from ..registry import registry
from .base import AbstractRule, Severity, ValidationResult


def _getMaterialBlendMode(asset) -> str:
    """Return a material blend mode name using supported Unreal access patterns."""
    try:
        return str(asset.get_editor_property("blend_mode")).upper()
    except Exception:  # noqa: BLE001 - Unreal bridge safety
        return str(asset.blend_mode).upper()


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

        # Use the context abstraction to load the live Unreal object instead
        # of importing `unreal` directly in the rule.
        asset = (
            self._validation_context.load(asset_path)
            if self._validation_context is not None
            else None
        )
        if asset is None:
            return self._makeSkipped(
                asset_path,
                "Overdraw heuristics require the Unreal Editor context.",
            )

        # Check blend mode via the metadata abstraction when available;
        # the live object is only a fallback for deep inspection.
        blend_mode = ""
        if self._validation_context is not None:
            try:
                meta = self._validation_context.collect(asset_path)
                blend_mode = meta.get_str(BLEND_MODE, "")
            except Exception:  # noqa: BLE001 - context may not provide it
                pass
        if not blend_mode:
            # Fallback: inspect the live object if the context could provide it.
            blend_mode = _getMaterialBlendMode(asset)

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
