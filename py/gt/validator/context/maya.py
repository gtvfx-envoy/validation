"""Autodesk Maya :class:`ValidationContext` implementation.

Collects asset metadata via the Maya Python API (``maya.cmds``).
Only usable when running inside Maya.

"""

from __future__ import annotations

import os

from .base import AssetKind, AssetMetadata, AssetRef, ValidationContext, asAssetRef


def _has_maya() -> bool:
    """Return True if ``maya.cmds`` is importable."""
    try:
        import maya  # noqa: F401
        import maya.cmds  # noqa: F401

        return True
    except ImportError:
        return False


class MayaContext(ValidationContext):
    """Validation context for Autodesk Maya environments.

    Collects asset metadata using ``maya.cmds`` calls such as
    :func:`cmds.nodeType` and file-system inspection.  Falls back to
    filesystem-only collection when the Maya API is unavailable.

    Args:
        directory: Optional content directory prefix to scope enumeration.
            Defaults to ``""`` (all referenced assets).

    """

    def __init__(self, directory: str = "") -> None:
        """Initialize the Maya context with an optional content directory prefix.

        Args:
            directory: Optional content directory prefix to scope enumeration.
                Defaults to ``""`` (all referenced assets).

        """
        self.directory = directory
        self._available = _has_maya()

    # ── ValidationContext interface ─────────────────────────────────────── #

    def isAvailable(self) -> bool:
        """Return ``True`` only when running inside Maya."""
        return self._available

    def collect(self, asset_path: str | AssetRef) -> AssetMetadata:
        """Collect metadata for a single Maya asset.

        Args:
            asset_path: Filesystem path (legacy ``str`` contract) or an
                :class:`AssetRef`.  :attr:`AssetKind.FILE` references are
                inspected via ``os``; :attr:`AssetKind.NODE` and
                :attr:`AssetKind.MATERIAL` references are resolved by node
                name via ``cmds.nodeType`` — Maya materials are ordinary
                scene nodes, so the same resolution path applies.

        Returns:
            A populated :class:`AssetMetadata` instance.  ``asset_class`` is
            set to the Maya node type for NODE/MATERIAL references, otherwise
            empty.

        Raises:
            ValueError: If *asset_path* is a kind this context cannot resolve.

        """
        ref = asAssetRef(asset_path)
        if ref.kind is AssetKind.FILE:
            return self._collectFile(ref.identifier)
        if ref.kind in (AssetKind.NODE, AssetKind.MATERIAL):
            return self._collectNode(ref.identifier)
        raise ValueError(
            f"MayaContext cannot resolve {ref.kind!r} assets yet; "
            "supported kinds: FILE, NODE, MATERIAL."
        )

    def _collectFile(self, asset_path: str) -> AssetMetadata:
        """Collect filesystem-level metadata for a file reference.

        Args:
            asset_path: Filesystem path of the asset.

        Returns:
            A populated :class:`AssetMetadata` instance.  ``asset_class`` is
            empty; file paths are not Maya node identifiers.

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

    def _collectNode(self, node_name: str) -> AssetMetadata:
        """Collect metadata for a Maya scene node addressed by name.

        ``cmds.nodeType`` expects a node **name**, not a filesystem path.
        The old code passed the FILE path here, which always raised inside
        Maya (caught and swallowed) — a category error this split fixes.

        Args:
            node_name: Maya scene node name (e.g. ``"pCube1"``).

        Returns:
            A populated :class:`AssetMetadata` instance whose ``asset_class``
            is the node type string.

        Raises:
            ValueError: If the Maya API is unavailable or the node does not
                exist.

        """
        if not self._available:
            raise ValueError("MayaContext NODE collection requires running inside Maya.")

        import maya.cmds as cmds  # type: ignore[import]

        try:
            node_type = cmds.nodeType(node_name)
        except RuntimeError:
            # Real cmds.nodeType() raises RuntimeError for a missing node
            # rather than returning a falsy value; translate it so callers
            # see the documented ValueError contract.
            raise ValueError(f"Maya node '{node_name}' does not exist.") from None

        return AssetMetadata(
            path=node_name,
            name=node_name,
            extension="",
            size_bytes=0,
            asset_class=str(node_type),
            properties={},
        )

    def __repr__(self) -> str:
        """Return a string representation of the Maya context."""
        return f"MayaContext(available={self._available})"
