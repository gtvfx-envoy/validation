"""SideFX Houdini :class:`ValidationContext` implementation.

Collects asset metadata via the Houdini Python API (``hou``).
Only usable when running inside Houdini.

"""

from __future__ import annotations

import os

from .base import AssetKind, AssetMetadata, AssetRef, ValidationContext, asAssetRef


def _has_houdini() -> bool:
    """Return True if ``hou`` is importable."""
    try:
        import hou  # noqa: F401

        return True
    except ImportError:
        return False


class HoudiniContext(ValidationContext):
    """Validation context for SideFX Houdini environments.

    Collects asset metadata using ``hou`` calls and file-system inspection.
    Falls back to filesystem-only collection when the Houdini API is
    unavailable.

    Houdini scene nodes live at HIP-relative paths (e.g. ``/obj/geo1``),
    a different address space from filesystem paths, so they arrive as
    :attr:`AssetKind.NODE` references whose identifier is the node path
    within the open HIP file.

    Args:
        directory: Optional content directory prefix to scope enumeration.
            Defaults to ``""`` (all referenced assets).

    """

    def __init__(self, directory: str = "") -> None:
        """Initialize the Houdini context with an optional content directory prefix.

        Args:
            directory: Optional content directory prefix to scope enumeration.
                Defaults to ``""`` (all referenced assets).

        """
        self.directory = directory
        self._available = _has_houdini()

    # ── ValidationContext interface ─────────────────────────────────────── #

    def isAvailable(self) -> bool:
        """Return ``True`` only when running inside Houdini."""
        return self._available

    def collect(self, asset_path: str | AssetRef) -> AssetMetadata:
        """Collect metadata for a single Houdini asset.

        Args:
            asset_path: Filesystem path (legacy ``str`` contract) or an
                :class:`AssetRef`.  :attr:`AssetKind.FILE` references are
                inspected via ``os``; :attr:`AssetKind.NODE` and
                :attr:`AssetKind.MATERIAL` references are resolved by HIP
                node path via ``hou.node`` — Houdini materials are scene
                nodes at HIP paths (e.g. ``/mat/mat1``).

        Returns:
            A populated :class:`AssetMetadata` instance.

        Raises:
            ValueError: If *asset_path* is a kind this context cannot resolve.

        """
        ref = asAssetRef(asset_path)
        if ref.kind is AssetKind.FILE:
            return self._collectFile(ref.identifier)
        if ref.kind in (AssetKind.NODE, AssetKind.MATERIAL):
            return self._collectNode(ref.identifier)
        raise ValueError(
            f"HoudiniContext cannot resolve {ref.kind!r} assets yet; "
            "supported kinds: FILE, NODE, MATERIAL."
        )

    def _collectFile(self, asset_path: str) -> AssetMetadata:
        """Collect filesystem-level metadata for a file reference.

        Args:
            asset_path: Filesystem path of the asset.

        Returns:
            A populated :class:`AssetMetadata` instance.  ``asset_class`` is
            empty; Houdini nodes are addressed by HIP path, not file path.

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

    def _collectNode(self, node_path: str) -> AssetMetadata:
        """Collect metadata for a Houdini scene node.

        ``hou.node`` expects the node path **within the open HIP file**
        (e.g. ``"/obj/geo1"``) and returns ``None`` when no such node
        exists.  The old code passed a filesystem path here, which never
        resolved — a category error this split fixes.

        Args:
            node_path: HIP-relative node path (e.g. ``"/obj/geo1"``).

        Returns:
            A populated :class:`AssetMetadata` instance whose ``asset_class``
            is the node type name.

        Raises:
            ValueError: If running inside Houdini is unavailable or the node
                does not exist.

        """
        if not self._available:
            raise ValueError("HoudiniContext NODE collection requires running inside Houdini.")

        import hou  # type: ignore[import]

        node = hou.node(node_path)
        if node is None:
            raise ValueError(f"Houdini node '{node_path}' does not exist.")

        return AssetMetadata(
            path=node_path,
            name=node_path,
            extension="",
            size_bytes=0,
            asset_class=str(node.type().name()),
            properties={},
        )

    def __repr__(self) -> str:
        """Return a string representation of the Houdini context."""
        return f"HoudiniContext(available={self._available})"
