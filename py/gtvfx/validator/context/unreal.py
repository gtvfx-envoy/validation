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
from .base import AssetKind, AssetMetadata, AssetRef, ValidationContext, asAssetRef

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
        # Per-pass metadata cache: each rule calls collect() for the same
        # asset, and every collect() would otherwise repeat the expensive
        # main-thread SDK queries. The runner invalidates an asset before each
        # validation pass; fixes should also invalidate after mutating one.
        self._collect_cache: dict[str, AssetMetadata] = {}

    # ── ValidationContext interface ─────────────────────────────────────── #

    def isAvailable(self) -> bool:
        """Return True — this context is only instantiated when Unreal is live."""
        return HAS_UNREAL

    def collect(self, asset_path: str | AssetRef) -> AssetMetadata:
        """Collect metadata for a single asset.

        Populates ``properties`` with asset-class-specific data using the
        canonical keys from :mod:`gtvfx.validator.metadata_keys` so that rules
        can read them without importing ``unreal`` directly.

        Args:
            asset_path: Content-browser path of the asset to inspect (legacy
                ``str`` contract) or an :class:`AssetRef`.  Only
                :attr:`AssetKind.FILE` references are resolvable; Unreal
                content is addressed by content-browser path, not by the
                DCC scene kinds.

        Returns:
            A populated :class:`AssetMetadata` instance, or a default instance
            with only ``path`` set if loading fails.

        Raises:
            ValueError: If *asset_path* is a non-FILE :class:`AssetRef`.

        """
        ref = asAssetRef(asset_path)
        if ref.kind is not AssetKind.FILE:
            raise ValueError(
                f"UnrealContext cannot resolve {ref.kind!r} assets; "
                "only AssetKind.FILE is supported."
            )
        asset_path = ref.identifier
        cached = self._collect_cache.get(asset_path)
        if cached is not None:
            return cached
        meta = self._buildMetadata(asset_path)
        if meta is None:
            meta = AssetMetadata(path=asset_path)
        self._collect_cache[asset_path] = meta
        return meta

    def invalidate(self, asset_path: str | None = None) -> None:
        """Invalidate cached metadata after an asset is mutated or renamed.

        Args:
            asset_path: Content-browser path whose cached metadata should be
                dropped. When ``None``, the entire cache is cleared.

        """
        if asset_path is None:
            self._collect_cache.clear()
        else:
            self._collect_cache.pop(asset_path, None)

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
                self._collect_cache[ap] = meta
                results.append(meta)
        return results

    # ── Private helpers ──────────────────────────────────────────────────── #

    def _safeLoad(self, asset_path: str) -> Any:
        """Load an asset, returning ``None`` on any bridge failure.

        Args:
            asset_path: Unreal content path of the asset.

        Returns:
            The loaded ``unreal.Object``, or ``None`` if loading failed.

        """
        try:
            return unreal.EditorAssetLibrary.load_asset(asset_path)
        except Exception:  # noqa: BLE001 - Unreal C++ bridge raises undocumented exceptions
            return None

    @staticmethod
    def _collectTextureSize(texture: Any, properties: dict[str, Any]) -> None:
        """Populate width/height for a Texture2D using the size getters.

        Texture2D exposes pixel dimensions through
        ``blueprint_get_size_x()``/``blueprint_get_size_y()`` — there is no
        ``blueprint_aspect_ratio`` editor property.

        Args:
            texture: The loaded Texture2D object.
            properties: Metadata properties dict to update in place.

        """
        try:
            width = int(texture.blueprint_get_size_x())
            height = int(texture.blueprint_get_size_y())
            if width > 0 and height > 0:
                properties[mk.WIDTH] = width
                properties[mk.HEIGHT] = height
        except Exception:  # noqa: BLE001 - Unreal bridge safety
            pass

    @staticmethod
    def _collectMipCount(texture: Any, properties: dict[str, Any]) -> None:
        """Populate the MIP count for a Texture2D when it can be read.

        Missing MIP data is left absent so rules can distinguish "unknown"
        from a measured zero.

        Args:
            texture: The loaded Texture2D object.
            properties: Metadata properties dict to update in place.

        """
        try:
            mip_count = texture.get_editor_property("num_mip_planes")
            if mip_count is not None:
                properties[mk.MIP_COUNT] = int(mip_count)
        except Exception:  # noqa: BLE001 - Unreal bridge safety
            pass

    @staticmethod
    def _getMeshLodCount(mesh: Any, asset_class: str) -> int | None:
        """Return the LOD count for a mesh using class-specific APIs.

        StaticMesh exposes ``get_num_lods()`` directly, while SkeletalMesh
        requires the supported skeletal LOD-count subsystem/library APIs.

        Args:
            mesh: The loaded mesh object.
            asset_class: The asset class name (``StaticMesh``/``SkeletalMesh``).

        Returns:
            The LOD count, or ``None`` when it could not be determined.

        """
        if asset_class == "StaticMesh":
            try:
                return int(mesh.get_num_lods())
            except Exception:  # noqa: BLE001 - Unreal bridge safety
                return None

        # SkeletalMesh: subsystem → library → lod_info property fallback.
        try:
            import unreal as _ue  # noqa: PLC0415 - deferred Unreal import

            if hasattr(_ue, "SkeletalMeshEditorSubsystem"):
                try:
                    skeletal_mesh_editor = _ue.get_editor_subsystem(_ue.SkeletalMeshEditorSubsystem)
                    if skeletal_mesh_editor is not None:
                        return int(skeletal_mesh_editor.get_lod_count(mesh))
                except Exception:  # noqa: BLE001 - Unreal bridge safety
                    pass

            if hasattr(_ue, "EditorSkeletalMeshLibrary"):
                try:
                    return int(_ue.EditorSkeletalMeshLibrary.get_lod_count(mesh))
                except Exception:  # noqa: BLE001 - Unreal bridge safety
                    pass

            lod_info = mesh.get_editor_property("lod_info")
            if lod_info is not None:
                return len(lod_info)
        except Exception:  # noqa: BLE001 - Unreal bridge safety
            pass
        return None

    @staticmethod
    def _getStaticMeshScreenSizes(mesh: Any) -> list[float]:
        """Return LOD screen sizes for a StaticMesh via subsystem APIs.

        Screen sizes are provided by ``StaticMeshEditorSubsystem`` or the
        legacy ``EditorStaticMeshLibrary``; the mesh object itself does not
        expose a screen-size getter.

        Args:
            mesh: The loaded StaticMesh object.

        Returns:
            A list of screen-size floats (empty when unavailable).

        """
        try:
            import unreal as _ue  # noqa: PLC0415 - deferred Unreal import

            if hasattr(_ue, "StaticMeshEditorSubsystem"):
                try:
                    mesh_editor = _ue.get_editor_subsystem(_ue.StaticMeshEditorSubsystem)
                    if mesh_editor is not None:
                        sizes = mesh_editor.get_lod_screen_sizes(mesh)
                        if sizes is not None:
                            return [float(size) for size in sizes]
                except Exception:  # noqa: BLE001 - Unreal bridge safety
                    pass

            if hasattr(_ue, "EditorStaticMeshLibrary"):
                try:
                    sizes = _ue.EditorStaticMeshLibrary.get_lod_screen_sizes(mesh)
                    if sizes is not None:
                        return [float(size) for size in sizes]
                except Exception:  # noqa: BLE001 - Unreal bridge safety
                    pass
        except Exception:  # noqa: BLE001 - Unreal bridge safety
            pass
        return []

    @staticmethod
    def _getAnimFrameCount(anim: Any) -> int | None:
        """Return the sampled frame count for an AnimSequence.

        UAnimSequence exposes its sampled frame count via the
        ``number_of_sampled_frames`` editor property; legacy/derived names
        (``num_frames``, ``frame_count``) are tried as fallbacks.

        Args:
            anim: The loaded AnimSequence object.

        Returns:
            The frame count, or ``None`` when unavailable.

        """
        for prop in ("number_of_sampled_frames", "num_frames", "frame_count"):
            try:
                value = anim.get_editor_property(prop)
                if value is not None:
                    return int(value)
            except Exception:  # noqa: BLE001 - Unreal bridge safety
                continue
        return None

    @staticmethod
    def _getAnimLengthSeconds(anim: Any) -> float | None:
        """Return the playback length (seconds) for an AnimSequence.

        UAnimSequence exposes its playback length via the ``sequence_length``
        editor property; ``play_length``/``anim_length`` are tried as
        fallbacks for older engine versions.

        Args:
            anim: The loaded AnimSequence object.

        Returns:
            The playback length in seconds, or ``None`` when unavailable.

        """
        for prop in ("sequence_length", "play_length", "anim_length"):
            try:
                value = anim.get_editor_property(prop)
                if value is not None:
                    return float(value)
            except Exception:  # noqa: BLE001 - Unreal bridge safety
                continue
        return None

    def _buildMetadata(self, asset_path: str) -> AssetMetadata | None:
        """Build AssetMetadata by querying the asset registry for *asset_path*.

        Populates ``properties`` with asset-class-specific data using the
        canonical keys from :mod:`gtvfx.validator.metadata_keys`.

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
            texture = self._safeLoad(asset_path)
            if texture is not None:
                self._collectTextureSize(texture, properties)
                self._collectMipCount(texture, properties)

        # Mesh-specific properties (StaticMesh, SkeletalMesh)
        elif asset_class in ("StaticMesh", "SkeletalMesh"):
            mesh = self._safeLoad(asset_path)
            if mesh is not None:
                # Each measurement is collected independently so a failure in
                # one query cannot suppress the remaining measurements.
                lod_count = self._getMeshLodCount(mesh, asset_class)
                if lod_count is not None:
                    properties[mk.LOD_COUNT] = lod_count
                if asset_class == "StaticMesh":
                    screen_sizes = self._getStaticMeshScreenSizes(mesh)
                    if screen_sizes:
                        properties[mk.LOD_SCREEN_SIZES] = screen_sizes
                if asset_class == "SkeletalMesh":
                    bone_count = self._getBoneCount(mesh)
                    if bone_count is not None:
                        properties[mk.BONE_COUNT] = bone_count
                self._collectMaterialSlotCount(mesh, asset_class, properties)
                self._collectBounds(mesh, properties)

        # Material-specific properties
        elif asset_class == "Material":
            material = self._safeLoad(asset_path)
            if material is not None:
                properties[mk.BLEND_MODE] = self._getBlendMode(material)
                dep_count = self._getMaterialDependencyCount(material)
                if dep_count is not None:
                    properties[mk.MATERIAL_DEPENDENCY_COUNT] = dep_count

        # AnimSequence-specific properties
        elif asset_class == "AnimSequence":
            anim = self._safeLoad(asset_path)
            if anim is not None:
                # Sampled-frame data and playback length are collected
                # independently so a failure of one does not hide the other.
                num_frames = self._getAnimFrameCount(anim)
                if num_frames is not None:
                    properties[mk.NUM_FRAMES] = num_frames
                anim_length = self._getAnimLengthSeconds(anim)
                if anim_length is not None:
                    properties[mk.ANIM_LENGTH] = anim_length

        # Niagara system properties
        elif asset_class in ("NiagaraSystem", "NiagaraEmitter"):
            try:
                fx = unreal.EditorAssetLibrary.load_asset(asset_path)
                if fx is not None:
                    self._collectNiagaraProperties(fx, properties)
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
    def _collectNiagaraProperties(fx: Any, properties: dict[str, Any]) -> None:
        """Populate Niagara measurements, each collected independently.

        Emitters live on ``UNiagaraSystem`` (``emitters``); spawn rate and
        GPU simulation live on the emitter/scalar-transport parameters. Each
        measurement is attempted separately so a failure of one does not
        suppress the others, and unavailable measurements are left absent so
        consuming rules can skip instead of certifying defaults.

        Args:
            fx: The loaded Niagara system (or emitter) object.
            properties: Metadata properties dict to update in place.

        """
        emitters = None
        try:
            emitters = fx.get_editor_property("emitters")
        except Exception:  # noqa: BLE001 - Unreal bridge safety
            emitters = None
        if emitters is not None:
            try:
                properties[mk.EMITTER_COUNT] = len(emitters)
            except Exception:  # noqa: BLE001 - Unreal bridge safety
                pass

        try:
            fixed_bounds = fx.get_editor_property("fixed_bounds")
            if fixed_bounds is not None:
                properties[mk.FIXED_BOUNDS] = bool(fixed_bounds)
        except Exception:  # noqa: BLE001 - Unreal bridge safety
            pass

        # Spawn rate / GPU simulation are per-emitter parameters. Sum spawn
        # rates across emitters and flag GPU simulation when any emitter uses
        # it; leave the keys absent when no emitter can be inspected.
        targets: list[Any] = []
        if emitters:
            targets = list(emitters)
        else:
            targets = [fx]

        spawn_rates: list[float] = []
        uses_gpu_simulation: bool | None = None
        for target in targets:
            try:
                spawn_rate = target.get_editor_property("spawn_rate")
                if spawn_rate is not None:
                    spawn_rates.append(float(spawn_rate))
            except Exception:  # noqa: BLE001 - Unreal bridge safety
                pass
            try:
                sim_target = target
                gpu_flag = sim_target.get_editor_property("uses_gpu_simulation")
                if gpu_flag is not None:
                    uses_gpu_simulation = bool(uses_gpu_simulation or bool(gpu_flag))
            except Exception:  # noqa: BLE001 - Unreal bridge safety
                pass

        if spawn_rates:
            properties[mk.SPAWN_RATE] = sum(spawn_rates)
        if uses_gpu_simulation is not None:
            properties[mk.USES_GPU_SIMULATION] = uses_gpu_simulation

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

    def _getBoneCount(self, mesh: Any) -> int | None:
        """Return the bone count for a SkeletalMesh.

        Args:
            mesh: The loaded SkeletalMesh object.

        Returns:
            The bone count, or ``None`` if unavailable.

        """
        try:
            skeleton = mesh.get_editor_property("skeleton")
            if skeleton is not None:
                bone_count = skeleton.get_num_bones()
                return int(bone_count)
        except Exception:  # noqa: BLE001 - Unreal bridge safety
            pass
        return None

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
    def _getMaterialDependencyCount(material: Any) -> int | None:
        """Return the number of material dependencies a Material references.

        Args:
            material: The loaded Material object.

        Returns:
            The dependency count, or ``None`` when unavailable.

        """
        try:
            deps = getattr(material, "material_dependencies", None)
            if deps is None:
                deps = material.get_editor_property("material_dependencies")
            if deps is not None:
                return len(deps)
        except Exception:  # noqa: BLE001 - Unreal bridge safety
            pass
        return None

    @staticmethod
    def _collectMaterialSlotCount(mesh: Any, asset_class: str, properties: dict[str, Any]) -> None:
        """Populate the material slot count for a mesh asset.

        StaticMesh exposes its material slots as ``static_materials`` while
        SkeletalMesh exposes ``materials`` — neither uses a description
        wrapper, so the corresponding array is read directly.

        Args:
            mesh: The loaded mesh object.
            asset_class: The asset class name (``StaticMesh``/``SkeletalMesh``).
            properties: Metadata properties dict to update in place.

        """
        prop = "materials" if asset_class == "SkeletalMesh" else "static_materials"
        try:
            materials = mesh.get_editor_property(prop)
            if materials is not None:
                properties[mk.MATERIAL_SLOT_COUNT] = len(materials)
        except Exception:  # noqa: BLE001 - Unreal bridge safety
            pass

    @staticmethod
    def _collectBounds(mesh: Any, properties: dict[str, Any]) -> None:
        """Populate bounding-box extents for a mesh asset.

        Reads the mesh's bounds through ``get_bounds()`` and normalizes the
        ``BoxSphereBounds`` fields (``box_extent``/``origin``); there is no
        ``box_origin`` property and ``Box`` uses ``min``/``max`` instead.

        Args:
            mesh: The loaded mesh object.
            properties: Metadata properties dict to update in place.

        """
        bounds = None
        try:
            bounds = mesh.get_bounds()
        except Exception:  # noqa: BLE001 - Unreal bridge safety
            bounds = None
        if bounds is None:
            try:
                bounds = mesh.get_editor_property("bounds")
            except Exception:  # noqa: BLE001 - Unreal bridge safety
                bounds = None
        if bounds is None:
            return
        try:
            extent = bounds.box_extent
            properties[mk.BOUNDS_EXTENT_X] = float(extent.x)
            properties[mk.BOUNDS_EXTENT_Y] = float(extent.y)
            properties[mk.BOUNDS_EXTENT_Z] = float(extent.z)
        except Exception:  # noqa: BLE001 - Unreal bridge safety
            pass
        try:
            origin = bounds.origin
            properties[mk.ORIGIN_X] = float(origin.x)
            properties[mk.ORIGIN_Y] = float(origin.y)
            properties[mk.ORIGIN_Z] = float(origin.z)
        except Exception:  # noqa: BLE001 - Unreal bridge safety
            pass

    def collectPackageBlendModes(self, package_path: str) -> list[str]:
        """Return blend-mode names for every Material in a package scope.

        Used by rules that count translucent materials at package scope. The
        aggregate limit must be evaluated against a real inventory, so an
        individual Material/asset path is resolved to its owning directory
        scope — never treated as the full inventory on its own.

        Args:
            package_path: Unreal content path of a package, object path, or
                directory.

        Returns:
            A list of blend-mode strings (may be empty if none are readable).

        """
        blend_modes: list[str] = []
        # Resolve the input to a directory scope: object paths ("X.Y") lose
        # their object name, and individual asset paths fall back to their
        # parent directory so the aggregate check sees the whole inventory.
        package_dir = package_path.split(".", 1)[0]
        try:
            asset_paths = unreal.EditorAssetLibrary.list_assets(package_dir, recursive=True)
        except Exception:  # noqa: BLE001 - Unreal bridge safety
            asset_paths = []
        if not asset_paths:
            # A single-asset path that is not itself a directory: validate the
            # owning directory scope so the package-level limit stays honest.
            parent_dir = package_dir.rsplit("/", 1)[0] if "/" in package_dir else ""
            try:
                asset_paths = unreal.EditorAssetLibrary.list_assets(parent_dir, recursive=True)
            except Exception:  # noqa: BLE001 - Unreal bridge safety
                asset_paths = []
        if not asset_paths:
            # Last resort: the input may be a single Material itself.
            asset_paths = [package_path]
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
