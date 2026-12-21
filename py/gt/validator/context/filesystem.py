"""Filesystem-based :class:`ValidationContext` implementation.

Collects asset metadata using only the local filesystem.  Works in any
Python environment — no Unreal dependency.

"""

from __future__ import annotations

import os
import struct

from .base import AssetKind, AssetMetadata, AssetRef, ValidationContext, asAssetRef


class FilesystemContext(ValidationContext):
    """Collects asset metadata using ``os.path`` and filesystem inspection.

    Available in all environments (standalone, CI, Unreal).  Resolves only
    :attr:`AssetKind.FILE` references; host-scene kinds raise
    :exc:`ValueError` because there is no scene graph to inspect.

    """

    def isAvailable(self) -> bool:
        """Return ``True``; the filesystem context is always available."""
        return True

    def collect(self, asset_path: str | AssetRef) -> AssetMetadata:
        """Collect file-level metadata for the asset.

        Args:
            asset_path: Filesystem path of the asset (legacy ``str`` contract) or
                an :class:`AssetRef`.  Only :attr:`AssetKind.FILE` references
                are resolvable here.

        Returns:
            A :class:`AssetMetadata` instance populated from ``os.path``
            calls.  ``size_bytes`` is ``0`` for paths that are not regular
            files.

        Raises:
            ValueError: If *asset_path* is a non-FILE :class:`AssetRef`.

        """
        ref = asAssetRef(asset_path)
        if ref.kind is not AssetKind.FILE:
            raise ValueError(
                f"FilesystemContext cannot resolve {ref.kind!r} assets; "
                "only AssetKind.FILE is supported."
            )
        asset_path = ref.identifier
        basename = os.path.basename(asset_path)
        # `name` is the stem (no extension), matching UnrealContext's
        # contract where `asset_name` never includes an extension. Rules
        # such as NamingConventionRule rely on `meta.name` already being a
        # stem (e.g. for regex matching); keeping the extension here would
        # make every naming-pattern check on real files fail on the dot.
        stem, ext = os.path.splitext(basename)
        size = 0
        properties: dict[str, object] = {}

        if os.path.isfile(asset_path):
            size = os.path.getsize(asset_path)

            # Populate texture-specific properties for image files.
            if ext.lower() in (".png", ".tga", ".jpg", ".jpeg"):
                self._tryReadImageDimensions(asset_path, properties)

        return AssetMetadata(
            path=asset_path,
            name=stem,
            extension=ext.lower(),
            size_bytes=size,
            asset_class="",
            properties=properties,
        )

    def _tryReadImageDimensions(self, path: str, properties: dict[str, object]) -> None:
        """Attempt to read image dimensions from common formats.

        Best-effort: only reads PNG headers (no external dependencies);
        other formats are left to the caller to populate if needed.

        Args:
            path: Filesystem path to the image.
            properties: The properties dict to populate in-place.

        """
        try:
            with open(path, "rb") as fh:
                header = fh.read(24)
                if len(header) < 24:
                    return

                # PNG: bytes 16–23 are width (4 bytes, big-endian) and
                # height (4 bytes, big-endian) after the IHDR chunk.
                if header[:8] == b"\x89PNG\r\n\x1a\n":
                    width, height = struct.unpack(">II", header[16:24])
                    properties["width"] = int(width)
                    properties["height"] = int(height)
        except Exception:  # noqa: BLE001 - best-effort only
            pass
