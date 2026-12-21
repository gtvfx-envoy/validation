"""Krita :class:`ValidationContext` implementation.

Collects asset metadata via the Krita Python API (``krita``).
Only usable when running inside Krita.

"""

from __future__ import annotations

import os

from .base import AssetKind, AssetMetadata, AssetRef, ValidationContext, asAssetRef


def _has_krita() -> bool:
    """Return True if ``krita`` is importable."""
    try:
        import krita  # noqa: F401

        return True
    except ImportError:
        return False


class KritaContext(ValidationContext):
    """Validation context for Krita environments.

    Collects asset metadata using ``krita`` calls and file-system inspection.
    Falls back to filesystem-only collection when the Krita API is unavailable.

    Args:
        directory: Optional content directory prefix to scope enumeration.
            Defaults to ``""`` (all referenced assets).

    """

    def __init__(self, directory: str = "") -> None:
        """Initialize the Krita context with an optional content directory prefix.

        Args:
            directory: Optional content directory prefix to scope enumeration.
                Defaults to ``""`` (all referenced assets).

        """
        self.directory = directory
        self._available = _has_krita()

    # ── ValidationContext interface ─────────────────────────────────────── #

    def isAvailable(self) -> bool:
        """Return ``True`` only when running inside Krita."""
        return self._available

    def collect(self, asset_path: str | AssetRef) -> AssetMetadata:
        """Collect metadata for a single Krita asset.

        Args:
            asset_path: Filesystem path (legacy ``str`` contract) or an
                :class:`AssetRef`.  Only :attr:`AssetKind.FILE` references
                are resolvable; Krita document/layer-level kinds are future
                work.

        Returns:
            A populated :class:`AssetMetadata` instance.  ``asset_class`` is
            ``"Document"`` when the file is the active Krita document.

        Raises:
            ValueError: If *asset_path* is a non-FILE :class:`AssetRef`.

        """
        ref = asAssetRef(asset_path)
        if ref.kind is not AssetKind.FILE:
            raise ValueError(
                f"KritaContext cannot resolve {ref.kind!r} assets yet; "
                "only AssetKind.FILE is supported."
            )
        asset_path = ref.identifier
        basename = os.path.basename(asset_path)
        stem, ext = os.path.splitext(basename)
        size = 0
        if os.path.isfile(asset_path):
            size = os.path.getsize(asset_path)

        asset_class = ""
        if self._available:
            import krita  # type: ignore[import]

            doc = krita.Krita.instance().activeDocument()
            if doc is not None and doc.fileName() == asset_path:
                asset_class = "Document"

        return AssetMetadata(
            path=asset_path,
            name=stem,
            extension=ext.lower(),
            size_bytes=size,
            asset_class=asset_class,
            properties={},
        )

    def __repr__(self) -> str:
        """Return a string representation of the Krita context."""
        return f"KritaContext(available={self._available})"
