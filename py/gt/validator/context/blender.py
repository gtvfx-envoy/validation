"""Blender :class:`ValidationContext` implementation.

Collects asset metadata via the Blender Python API (``bpy``).
Only usable when running inside Blender.

"""

from __future__ import annotations

import os

from .base import AssetKind, AssetMetadata, AssetRef, ValidationContext, asAssetRef


def _has_blender() -> bool:
    """Return True if ``bpy`` is importable."""
    try:
        import bpy  # noqa: F401

        return True
    except ImportError:
        return False


class BlenderContext(ValidationContext):
    """Validation context for Blender environments.

    Collects asset metadata using ``bpy`` calls and file-system inspection.
    Falls back to filesystem-only collection when the Blender API is
    unavailable.

    Blender scene datablocks are addressed by name: objects via
    ``bpy.data.objects`` (:attr:`AssetKind.NODE`), materials via
    ``bpy.data.materials`` (:attr:`AssetKind.MATERIAL`), and animation
    actions via ``bpy.data.actions`` (:attr:`AssetKind.ANIMATION`).
    Names are unique within a blend file, so they are persistent
    identifiers.

    Args:
        directory: Optional content directory prefix to scope enumeration.
            Defaults to ``""`` (all referenced assets).

    """

    def __init__(self, directory: str = "") -> None:
        """Initialize the Blender context with an optional content directory prefix.

        Args:
            directory: Optional content directory prefix to scope enumeration.
                Defaults to ``""`` (all referenced assets).

        """
        self.directory = directory
        self._available = _has_blender()

    # ── ValidationContext interface ─────────────────────────────────────── #

    def isAvailable(self) -> bool:
        """Return ``True`` only when running inside Blender."""
        return self._available

    def collect(self, asset_path: str | AssetRef) -> AssetMetadata:
        """Collect metadata for a single Blender asset.

        Args:
            asset_path: Filesystem path (legacy ``str`` contract) or an
                :class:`AssetRef`.  :attr:`AssetKind.FILE` references are
                inspected via ``os``; scene-graph kinds are resolved by
                name: ``bpy.data.objects`` (NODE), ``bpy.data.materials``
                (MATERIAL), and ``bpy.data.actions`` (ANIMATION).

        Returns:
            A populated :class:`AssetMetadata` instance.

        Raises:
            ValueError: If *asset_path* is a kind this context cannot resolve.

        """
        ref = asAssetRef(asset_path)
        if ref.kind is AssetKind.FILE:
            return self._collectFile(ref.identifier)
        if ref.kind is AssetKind.NODE:
            return self._collectNode(ref.identifier)
        if ref.kind is AssetKind.MATERIAL:
            return self._collectMaterial(ref.identifier)
        if ref.kind is AssetKind.ANIMATION:
            return self._collectAnimation(ref.identifier)
        raise ValueError(
            f"BlenderContext cannot resolve {ref.kind!r} assets yet; "
            "supported kinds: FILE, NODE, MATERIAL, ANIMATION."
        )

    def _collectFile(self, asset_path: str) -> AssetMetadata:
        """Collect filesystem-level metadata for a file reference.

        Args:
            asset_path: Filesystem path of the asset.

        Returns:
            A populated :class:`AssetMetadata` instance.  ``asset_class`` is
            empty; Blender object names are not derived from file paths.

        """
        basename = os.path.basename(asset_path)
        stem, ext = os.path.splitext(basename)
        size = 0
        if os.path.isfile(asset_path):
            size = os.path.getsize(asset_path)

        return AssetMetadata(
            path=asset_path,
            name=stem,
            extension=ext.lower(),
            size_bytes=size,
            asset_class="",
            properties={},
        )

    def _collectNode(self, object_name: str) -> AssetMetadata:
        """Collect metadata for a Blender scene object addressed by name.

        Args:
            object_name: Blender object name (e.g. ``"Cube"``).

        Returns:
            A populated :class:`AssetMetadata` instance whose ``asset_class``
            is the object type (e.g. ``"MESH"``, ``"LIGHT"``).

        Raises:
            ValueError: If running inside Blender is unavailable or the
                object does not exist.

        """
        return self._collectDatablock(object_name, "objects", "object", type_attr="type")

    def _collectMaterial(self, material_name: str) -> AssetMetadata:
        """Collect metadata for a Blender material datablock.

        Args:
            material_name: Material name (a ``bpy.data.materials`` key).

        Returns:
            A populated :class:`AssetMetadata` instance.  ``asset_class`` is
            empty — material datablocks expose no single type string, so the
            :attr:`AssetKind.MATERIAL` kind carries the category.

        Raises:
            ValueError: If running inside Blender is unavailable or the
                material does not exist.

        """
        return self._collectDatablock(material_name, "materials", "material")

    def _collectAnimation(self, action_name: str) -> AssetMetadata:
        """Collect metadata for a Blender action datablock.

        Args:
            action_name: Action name (a ``bpy.data.actions`` key).

        Returns:
            A populated :class:`AssetMetadata` instance.  ``asset_class`` is
            empty — action datablocks expose no single type string, so the
            :attr:`AssetKind.ANIMATION` kind carries the category.

        Raises:
            ValueError: If running inside Blender is unavailable or the
                action does not exist.

        """
        return self._collectDatablock(action_name, "actions", "action")

    def _collectDatablock(
        self,
        datablock_name: str,
        collection_name: str,
        kind_label: str,
        type_attr: str = "",
    ) -> AssetMetadata:
        """Collect metadata for a named Blender datablock.

        ``bpy.data`` collections (``objects``, ``materials``, ``actions``,
        ...) are searched by datablock name; names are unique within an ID
        type and library, so they are persistent identifiers — unlike 3ds
        Max anim handles. Names duplicated across linked libraries are
        rejected with :exc:`ValueError` rather than resolved arbitrarily.

        Args:
            datablock_name: Name of the datablock (e.g. ``"Cube"``).
            collection_name: ``bpy.data`` attribute holding the datablock
                collection (e.g. ``"materials"``).
            kind_label: Human-readable kind label used in error messages
                (e.g. ``"object"``).
            type_attr: Optional datablock attribute whose value becomes
                ``asset_class`` (e.g. ``"type"`` for objects).  Datablocks
                without a type string (materials, actions) pass ``""``.

        Returns:
            A populated :class:`AssetMetadata` instance.

        Raises:
            ValueError: If running inside Blender is unavailable or the
                datablock does not exist.

        """
        if not self._available:
            raise ValueError(
                f"BlenderContext {kind_label} collection requires running inside Blender."
            )

        import bpy  # type: ignore[import]

        # Datablock names are unique within an ID type and library, not
        # across local and linked libraries — scan the collection and reject
        # ambiguous names instead of silently picking one.
        collection = getattr(bpy.data, collection_name)
        matches = [db for db in collection if db.name == datablock_name]
        if not matches:
            raise ValueError(f"Blender {kind_label} '{datablock_name}' does not exist.")
        if len(matches) > 1:
            raise ValueError(
                f"Blender {kind_label} name '{datablock_name}' is ambiguous "
                f"({len(matches)} matches across libraries); datablock names "
                "must be unique to resolve — rename or remove the duplicate."
            )
        datablock = matches[0]

        asset_class = ""
        if type_attr:
            asset_class = str(getattr(datablock, type_attr, ""))

        return AssetMetadata(
            path=datablock_name,
            name=datablock_name,
            extension="",
            size_bytes=0,
            asset_class=asset_class,
            properties={},
        )

    def __repr__(self) -> str:
        """Return a string representation of the Blender context."""
        return f"BlenderContext(available={self._available})"
