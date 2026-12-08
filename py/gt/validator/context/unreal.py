"""Unreal Engine :class:`ValidationContext` implementation.

Collects asset metadata via the Unreal Python API.
Only usable when running inside Unreal Editor.

"""

from __future__ import annotations

import logging
import os
from typing import Any

from .. import metadata_keys as mk
from ..env import HAS_UNREAL
from .base import AssetMetadata, ValidationContext

logger = logging.getLogger(__name__)

if HAS_UNREAL:
    import unreal  # type: ignore[import]


class UnrealContext(ValidationContext):
    """ValidationContext backed by Unreal's EditorAssetLibrary.

    Enumerates all assets under *directory* and provides per-asset metadata
    collection via :meth:`collect`.

    Args:
        directory: Unreal content path prefix to scan (e.g. ``"/Game/"``).
            Defaults to ``"/Game/"`` (the entire project content).

    Raises:
        ImportError: If called outside the Unreal Editor
            (``HAS_UNREAL`` is ``False``).

    """

    def __init__(self, directory: str = "/Game/") -> None:
        """Initialise the Unreal context with the specified content directory.

        Args:
            directory: Unreal content path to enumerate (default: ``"/Game/"``).

        Raises:
            ImportError: If called outside the Unreal Editor
                (``HAS_UNREAL`` is ``False``).

        """
        if not HAS_UNREAL:
            raise ImportError(
                "UnrealContext requires the Unreal Editor to be running. "
                "Use FilesystemContext for standalone Python mode."
            )
        self.directory = directory

    # ── ValidationContext interface ─────────────────────────────────────── #

    def isAvailable(self) -> bool:
        """Return True — this context is only instantiated when Unreal is live."""
        return HAS_UNREAL

    def collect(self, asset_path: str) -> AssetMetadata:
        """Collect metadata for a single asset path.

        Populates ``properties`` with asset-class-specific data using the
        canonical keys from :mod:`gt.validator.metadata_keys` so that rules
        can read them without importing ``unreal`` directly.

        Args:
            asset_path: Content-browser path of the asset to inspect.

        Returns:
            A populated :class:`AssetMetadata` instance, or a default instance
            with only ``path`` set if loading fails.

        """
        meta = self._buildMetadata(asset_path)
        return meta if meta is not None else AssetMetadata(path=asset_path)

    def load(self, asset_path: str) -> Any:
        """Load the live Unreal object for *asset_path*.

        Rules that need deep engine inspection (e.g. overdraw heuristics,
        LOD screen sizes) call this instead of importing ``unreal`` directly.

        Args:
            asset_path: Content-browser path of the asset.

        Returns:
            The loaded ``unreal.Object``, or ``None`` if loading fails.

        """
        try:
            return unreal.EditorAssetLibrary.load_asset(asset_path)
        except Exception:  # noqa: BLE001 - Unreal C++ bridge raises undocumented exceptions
            return None

    # ── Directory enumeration ────────────────────────────────────────────── #

    def getAssets(self) -> list[AssetMetadata]:
        """Enumerate all assets under :attr:`directory` via EditorAssetLibrary.

        Returns:
            A list of :class:`AssetMetadata` objects; one per asset found.

        """
        asset_paths = unreal.EditorAssetLibrary.list_assets(self.directory, recursive=True)
        results: list[AssetMetadata] = []
        for ap in asset_paths:
            meta = self._buildMetadata(ap)
            if meta is not None:
                results.append(meta)
        return results

    # ── Private helpers ──────────────────────────────────────────────────── #

    def _buildMetadata(self, asset_path: str) -> AssetMetadata | None:
        """Build AssetMetadata by querying the asset registry for *asset_path*.

        Populates ``properties`` with asset-class-specific data using the
        canonical keys from :mod:`gt.validator.metadata_keys`.

        Args:
            asset_path: Unreal content path for the asset.

        Returns:
            A populated :class:`AssetMetadata`, or ``None`` if the asset data
            is invalid (e.g. a redirector or deleted-asset cache entry).

        """
        try:
            data = unreal.EditorAssetLibrary.find_asset_data(asset_path)
        except Exception as exc:
            logger.warning("find_asset_data failed for '%s': %s", asset_path, exc)
            return None

        if not data.is_valid():
            return None

        asset_class: str = str(data.asset_class_path.asset_name)
        asset_name: str = str(data.asset_name)

        # Populate properties using canonical keys so rules can read them
        # without importing `unreal` directly.
        properties: dict[str, Any] = {}

        # Texture-specific properties
        if asset_class == "Texture2D":
            try:
                texture = unreal.EditorAssetLibrary.load_asset(asset_path)
                if texture is not None:
                    size = texture.get_editor_property("blueprint_aspect_ratio")
                    if size is not None:
                        properties[mk.WIDTH] = int(getattr(size, "x", size) or 0)
                        properties[mk.HEIGHT] = int(getattr(size, "y", size) or 0)
                    mip_count = texture.get_editor_property("num_mip_planes")
                    if mip_count is not None:
                        properties[mk.MIP_COUNT] = int(mip_count)
            except Exception:  # noqa: BLE001 - Unreal bridge safety
                pass

        # Mesh-specific properties (StaticMesh, SkeletalMesh)
        elif asset_class in ("StaticMesh", "SkeletalMesh"):
            try:
                mesh = unreal.EditorAssetLibrary.load_asset(asset_path)
                if mesh is not None:
                    lod_count = mesh.get_num_lods()
                    properties[mk.LOD_COUNT] = int(lod_count)
                    properties[mk.LOD_SCREEN_SIZES] = list(
                        mesh.get_lod_screen_sizes() or []
                    )
                    if asset_class == "SkeletalMesh":
                        properties[mk.BONE_COUNT] = self._getBoneCount(mesh)
                    self._collectMaterialSlotCount(mesh, properties)
                    self._collectBounds(mesh, properties)
            except Exception:  # noqa: BLE001 - Unreal bridge safety
                pass

        # Material-specific properties
        elif asset_class == "Material":
            try:
                material = unreal.EditorAssetLibrary.load_asset(asset_path)
                if material is not None:
                    properties[mk.BLEND_MODE] = self._getBlendMode(material)
            except Exception:  # noqa: BLE001 - Unreal bridge safety
                pass

        # AnimSequence-specific properties
        elif asset_class == "AnimSequence":
            try:
                anim = unreal.EditorAssetLibrary.load_asset(asset_path)
                if anim is not None:
                    num_frames = anim.get_editor_property("num_frames")
                    if num_frames is not None:
                        properties[mk.NUM_FRAMES] = int(num_frames)
                    anim_length = anim.get_editor_property("anim_length")
                    if anim_length is not None:
                        properties[mk.ANIM_LENGTH] = float(anim_length)
            except Exception:  # noqa: BLE001 - Unreal bridge safety
                pass

        # Niagara system properties
        elif asset_class in ("NiagaraSystem", "NiagaraEmitter"):
            try:
                fx = unreal.EditorAssetLibrary.load_asset(asset_path)
                if fx is not None:
                    emitters = fx.get_editor_property("emitters")
                    if emitters is not None:
                        properties[mk.EMITTER_COUNT] = len(emitters)
                    fixed_bounds = fx.get_editor_property("fixed_bounds")
                    if fixed_bounds is not None:
                        properties[mk.FIXED_BOUNDS] = bool(fixed_bounds)
            except Exception:  # noqa: BLE001 - Unreal bridge safety
                pass

        return AssetMetadata(
            path=asset_path,
            name=asset_name,
            extension=".uasset",
            size_bytes=self._getFileSize(asset_path),
            asset_class=asset_class,
            properties=properties,
        )

    @staticmethod
    def _getFileSize(asset_path: str) -> int:
        """Return the on-disk size in bytes for an Unreal content path.

        Args:
            asset_path: Unreal content-browser path (e.g. ``/Game/Foo/Bar``).

        Returns:
            File size in bytes, or 0 if it cannot be determined.

        """
        try:
            import unreal  # noqa: PLC0415 - deferred Unreal import

            full_path = unreal.Paths.convert_unreal_path_to_full_file_path(asset_path)
            if full_path and os.path.isfile(str(full_path)):
                return int(os.path.getsize(str(full_path)))
        except Exception:  # noqa: BLE001 - Unreal bridge safety
            pass
        return 0

    def _getBoneCount(self, mesh: Any) -> int:
        """Return the bone count for a SkeletalMesh.

        Args:
            mesh: The loaded SkeletalMesh object.

        Returns:
            The bone count, or 0 if unavailable.

        """
        try:
            skeleton = mesh.get_editor_property("skeleton")
            if skeleton is not None:
                bone_count = skeleton.get_num_bones()
                return int(bone_count)
        except Exception:  # noqa: BLE001 - Unreal bridge safety
            pass
        return 0

    @staticmethod
    def _getBlendMode(material: Any) -> str:
        """Return the blend mode name for a Material.

        Args:
            material: The loaded Material object.

        Returns:
            The blend mode string (upper-cased), or ``""`` if unavailable.

        """
        try:
            return str(material.get_editor_property("blend_mode")).upper()
        except Exception:  # noqa: BLE001 - Unreal bridge safety
            try:
                return str(material.blend_mode).upper()
            except Exception:  # noqa: BLE001 - Unreal bridge safety
                return ""

    @staticmethod
    def _collectMaterialSlotCount(mesh: Any, properties: dict[str, Any]) -> None:
        """Populate the material slot count for a mesh asset.

        Args:
            mesh: The loaded mesh object.
            properties: Metadata properties dict to update in place.

        """
        try:
            static_mesh_description = mesh.get_editor_property("static_mesh_description")
            if static_mesh_description is None:
                return
            materials = static_mesh_description.get_editor_property("materials")
            if materials is not None:
                properties[mk.MATERIAL_SLOT_COUNT] = len(materials)
        except Exception:  # noqa: BLE001 - Unreal bridge safety
            pass

    @staticmethod
    def _collectBounds(mesh: Any, properties: dict[str, Any]) -> None:
        """Populate bounding-box extents for a mesh asset.

        Args:
            mesh: The loaded mesh object.
            properties: Metadata properties dict to update in place.

        """
        try:
            bounds = mesh.get_editor_property("bounds")
            if bounds is None:
                return
            box = bounds.get_box() if hasattr(bounds, "get_box") else bounds
            extent = box.get_editor_property("box_extent")
            origin = box.get_editor_property("box_origin")
            if extent is not None:
                properties[mk.BOUNDS_EXTENT_X] = float(extent.x)
                properties[mk.BOUNDS_EXTENT_Y] = float(extent.y)
                properties[mk.BOUNDS_EXTENT_Z] = float(extent.z)
            if origin is not None:
                properties[mk.ORIGIN_X] = float(origin.x)
                properties[mk.ORIGIN_Y] = float(origin.y)
                properties[mk.ORIGIN_Z] = float(origin.z)
        except Exception:  # noqa: BLE001 - Unreal bridge safety
            pass

    def collectPackageBlendModes(self, package_path: str) -> list[str]:
        """Return blend-mode names for every Material in an Unreal package.

        Used by rules that count translucent materials at package scope.

        Args:
            package_path: Unreal content path of the package/level directory.

        Returns:
            A list of blend-mode strings (may be empty if none are readable).

        """
        blend_modes: list[str] = []
        try:
            asset_paths = unreal.EditorAssetLibrary.list_assets(package_path, recursive=True)
        except Exception:  # noqa: BLE001 - Unreal bridge safety
            return blend_modes
        for ap in asset_paths:
            try:
                data = unreal.EditorAssetLibrary.find_asset_data(ap)
                if not data.is_valid():
                    continue
                if str(data.asset_class_path.asset_name) != "Material":
                    continue
                material = unreal.EditorAssetLibrary.load_asset(ap)
                if material is None:
                    continue
                blend_mode = self._getBlendMode(material)
                if blend_mode:
                    blend_modes.append(blend_mode)
            except Exception:  # noqa: BLE001 - Unreal bridge safety
                continue
        return blend_modes

    def __repr__(self) -> str:
        """Return a string representation of the Unreal context."""
        return f"UnrealContext(directory={self.directory!r})"
