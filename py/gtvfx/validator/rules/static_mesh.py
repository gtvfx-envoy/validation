"""StaticMesh validation rules.

Rules:
    StaticMeshLODCountRule: Validates the LOD count is within the configured range.
    StaticMeshMaterialSlotRule: Validates the material slot count is within the limit.
    StaticMeshBoundsRule: Validates the bounding box extent is within the limit.

"""

from __future__ import annotations

from gtvfx.runtime import HostType

from ..metadata_keys import (
    BOUNDS_EXTENT_X,
    BOUNDS_EXTENT_Y,
    BOUNDS_EXTENT_Z,
    LOD_COUNT,
    MATERIAL_SLOT_COUNT,
)
from ..registry import registry
from .base import AbstractRule, Severity, ValidationResult


@registry.register
class StaticMeshLODCountRule(AbstractRule):
    """Validates that a StaticMesh has the required number of LODs.

    Attributes:
        name: Rule identifier ``"static_mesh_lod_count"``.
        category: Rule category ``"static_mesh"``.
        severity: :attr:`Severity.ERROR`.
        context: Requires Unreal Engine (HostType.UNREAL).

    """

    name = "static_mesh_lod_count"
    category = "static_mesh"
    severity = Severity.ERROR
    context = HostType.UNREAL

    def validate(self, asset_path: str) -> ValidationResult:
        """Validate the LOD count of the given StaticMesh asset.

        Args:
            asset_path: Content-browser path of the asset to validate.

        Returns:
            A :class:`ValidationResult` indicating whether the LOD count is within
            the configured minimum and maximum bounds.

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
                "StaticMesh LOD validation requires Unreal Engine host or filesystem access.",
            )

        # Only StaticMesh assets are in scope, and missing LOD metadata
        # (failed collection or unrelated asset class) must skip rather
        # than evaluate as a measured zero.
        if (meta.asset_class or "") != "StaticMesh":
            return self._makeSkipped(
                asset_path,
                "StaticMesh LOD check only applies to StaticMesh assets.",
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
                    message=f"StaticMesh has {lod_count} LOD(s) — minimum required is {min_lods}.",
                    asset_class="StaticMesh",
                    fix_hint=(
                        f"Add at least {min_lods - lod_count} more LOD "
                        "level(s) in the Static Mesh Editor."
                    ),
                )
            if lod_count > max_lods:
                return self._makeResult(
                    asset_path,
                    passed=False,
                    message=f"StaticMesh has {lod_count} LOD(s) — maximum allowed is {max_lods}.",
                    asset_class="StaticMesh",
                    fix_hint=f"Remove {lod_count - max_lods} LOD level(s) to reduce to {max_lods}.",
                )
            return self._makeResult(
                asset_path,
                passed=True,
                message=f"StaticMesh has {lod_count} LOD(s) — within [{min_lods}, {max_lods}].",
                asset_class="StaticMesh",
            )
        except Exception as exc:  # noqa: BLE001 - Unreal bridge safety
            return self._makeSkipped(asset_path, f"Validation error: {exc}")


@registry.register
class StaticMeshMaterialSlotRule(AbstractRule):
    """Validates the number of material slots on a StaticMesh.

    Attributes:
        name: Rule identifier ``"static_mesh_material_slots"``.
        category: Rule category ``"static_mesh"``.
        severity: :attr:`Severity.WARNING`.
        context: Requires Unreal Engine (HostType.UNREAL).

    """

    name = "static_mesh_material_slots"
    category = "static_mesh"
    severity = Severity.WARNING
    context = HostType.UNREAL

    def validate(self, asset_path: str) -> ValidationResult:
        """Validate the material slot count of the given StaticMesh asset.

        Args:
            asset_path: Content-browser path of the asset to validate.

        Returns:
            A :class:`ValidationResult` indicating whether the number of material
            slots is within the configured limit.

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
                "StaticMesh material-slot validation requires Unreal Engine host "
                "or filesystem access.",
            )

        # This rule only applies to StaticMesh assets, and an absent
        # MATERIAL_SLOT_COUNT is unknown data, not a measured zero —
        # skip instead of certifying a pass.
        if (meta.asset_class or "") != "StaticMesh":
            return self._makeSkipped(
                asset_path,
                "Material-slot check only applies to StaticMesh assets.",
            )
        if MATERIAL_SLOT_COUNT not in meta.properties:
            return self._makeSkipped(
                asset_path,
                "Material slot count metadata is unavailable for this asset.",
            )

        try:
            slot_count = meta.get_int(MATERIAL_SLOT_COUNT, 0)
            max_slots: int = self.config.get("max_material_slots", 4)

            if slot_count > max_slots:
                return self._makeResult(
                    asset_path,
                    passed=False,
                    message=f"StaticMesh has {slot_count} material slots — maximum is {max_slots}.",
                    asset_class="StaticMesh",
                    fix_hint="Merge materials in your DCC tool to reduce the material slot count.",
                )
            return self._makeResult(
                asset_path,
                passed=True,
                message=(
                    f"StaticMesh has {slot_count} material slot(s) — within limit of {max_slots}."
                ),
                asset_class="StaticMesh",
            )
        except Exception as exc:  # noqa: BLE001 - Unreal bridge safety
            return self._makeSkipped(asset_path, f"Validation error: {exc}")


@registry.register
class StaticMeshBoundsRule(AbstractRule):
    """Validates the bounding box extent of a StaticMesh.

    Attributes:
        name: Rule identifier ``"static_mesh_bounds"``.
        category: Rule category ``"static_mesh"``.
        severity: :attr:`Severity.WARNING`.
        context: Requires Unreal Engine (HostType.UNREAL).

    """

    name = "static_mesh_bounds"
    category = "static_mesh"
    severity = Severity.WARNING
    context = HostType.UNREAL

    def validate(self, asset_path: str) -> ValidationResult:
        """Validate the bounding box extent of the given StaticMesh asset.

        Args:
            asset_path: Content-browser path of the asset to validate.

        Returns:
            A :class:`ValidationResult` indicating whether the bounding box extent
            is within the configured limit.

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
                "StaticMesh bounds validation requires Unreal Engine host or filesystem access.",
            )

        # StaticMesh-only scope: UnrealContext also populates bounds for
        # SkeletalMesh, whose extents are validated elsewhere.
        if getattr(meta, "asset_class", "") != "StaticMesh":
            return self._makeSkipped(
                asset_path,
                f"StaticMesh bounds check applies to StaticMesh assets only "
                f"(got '{getattr(meta, 'asset_class', 'unknown')}').",
            )

        # Unavailable bounds must not silently evaluate as a zero-size mesh —
        # require all three extents before checking the limit.
        if (
            BOUNDS_EXTENT_X not in meta.properties
            or BOUNDS_EXTENT_Y not in meta.properties
            or BOUNDS_EXTENT_Z not in meta.properties
        ):
            return self._makeSkipped(
                asset_path,
                "Bounds extent metadata is unavailable for this asset.",
            )

        try:
            extent_x = meta.get_float(BOUNDS_EXTENT_X, 0.0)
            extent_y = meta.get_float(BOUNDS_EXTENT_Y, 0.0)
            extent_z = meta.get_float(BOUNDS_EXTENT_Z, 0.0)
            max_component = max(extent_x, extent_y, extent_z)
            max_uu: float = self.config.get("max_bounds_extent_uu", 500.0)

            if max_component > max_uu:
                return self._makeResult(
                    asset_path,
                    passed=False,
                    message=(
                        f"Bounds extent {max_component:.1f} UU exceeds limit {max_uu} UU "
                        f"(X={extent_x:.1f}, Y={extent_y:.1f}, Z={extent_z:.1f})."
                    ),
                    asset_class="StaticMesh",
                    fix_hint=(
                        "Check the mesh scale — it may have been imported with incorrect units."
                    ),
                )
            return self._makeResult(
                asset_path,
                passed=True,
                message=(f"Bounds extent {max_component:.1f} UU — within limit of {max_uu} UU."),
                asset_class="StaticMesh",
            )
        except Exception as exc:  # noqa: BLE001 - Unreal bridge safety
            return self._makeSkipped(asset_path, f"Validation error: {exc}")
