"""Autodesk 3ds Max :class:`ValidationContext` implementation.

Probes for the 3ds Max Python API (``pymxs.runtime``) to report host
availability.  :meth:`MaxContext.collect` gathers filesystem-level metadata
for :class:`AssetKind.FILE` references and scene-node metadata for
:class:`AssetKind.NODE` references (nodes addressed by name, via
``mxs.getNodeByName``).  No API maps a filesystem path to a scene node —
the two are different address spaces (see :meth:`MaxContext.collect`).

"""

from __future__ import annotations

import os

from .base import AssetKind, AssetMetadata, AssetRef, ValidationContext, asAssetRef


def _has_max() -> bool:
    """Return True if ``pymxs.runtime`` is importable."""
    try:
        import pymxs  # noqa: F401
        import pymxs.runtime  # noqa: F401

        return True
    except ImportError:
        return False


class MaxContext(ValidationContext):
    """Validation context for Autodesk 3ds Max environments.

    Collects filesystem-level asset metadata and, when running inside
    3ds Max, scene-node metadata addressed by node name.  ``isAvailable()``
    reports whether the 3ds Max API (``pymxs.runtime``) is importable, i.e.
    whether the process is running inside 3ds Max.

    Args:
        directory: Optional content directory prefix to scope enumeration.
            Defaults to ``""`` (all referenced assets).

    """

    def __init__(self, directory: str = "") -> None:
        """Initialize the Max context with an optional content directory prefix.

        Args:
            directory: Optional content directory prefix to scope enumeration.
                Defaults to ``""`` (all referenced assets).

        """
        self.directory = directory
        self._available = _has_max()

    # ── ValidationContext interface ─────────────────────────────────────── #

    def isAvailable(self) -> bool:
        """Return ``True`` only when running inside 3ds Max."""
        return self._available

    def collect(self, asset_path: str | AssetRef) -> AssetMetadata:
        """Collect metadata for a single 3ds Max asset.

        3ds Max scene nodes are addressed by name
        (``mxs.getNodeByName``) or by per-session handles
        (``mxs.getHandleByAnim`` / ``mxs.getAnimByHandle``); handles are
        unique per session and are not persistent across sessions, so they
        cannot be used as stable identifiers.  There is no 3ds Max API that
        maps a filesystem path to a scene node — file paths and scene nodes
        are different address spaces, so they arrive as different
        :class:`AssetRef` kinds.

        :attr:`AssetKind.MATERIAL`, :attr:`AssetKind.ANIMATION`, and
        :attr:`AssetKind.TEXTURE` references are deliberately unresolved:
        3ds Max material libraries support name indexing in MAXScript, but
        which library (or whether scene materials) a name refers to is
        ambiguous, so MATERIAL is left unresolvable rather than guessed.
        TEXTURE semantics vary too widely across hosts to standardise yet.

        Args:
            asset_path: Filesystem path (legacy ``str`` contract) or an
                :class:`AssetRef`.  :attr:`AssetKind.FILE` references are
                inspected via ``os``; :attr:`AssetKind.NODE` references are
                resolved by node name via ``mxs.getNodeByName``.

        Returns:
            A populated :class:`AssetMetadata` instance.  ``asset_class`` is
            the MAXScript class name for NODE references, empty otherwise.

        Raises:
            ValueError: If *asset_path* is a kind this context cannot resolve.

        """
        ref = asAssetRef(asset_path)
        if ref.kind is AssetKind.FILE:
            return self._collectFile(ref.identifier)
        if ref.kind is AssetKind.NODE:
            return self._collectNode(ref.identifier)
        raise ValueError(
            f"MaxContext cannot resolve {ref.kind!r} assets yet; supported kinds: FILE, NODE."
        )

    def _collectFile(self, asset_path: str) -> AssetMetadata:
        """Collect filesystem-level metadata for a file reference.

        Args:
            asset_path: Filesystem path of the asset.

        Returns:
            A populated :class:`AssetMetadata` instance.  ``asset_class`` is
            empty; file paths are not 3ds Max scene-node identifiers.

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
        """Collect metadata for a 3ds Max scene node addressed by name.

        ``mxs.getNodeByName`` is queried with ``all=True`` and the matches
        are filtered to exact, case-sensitive name equality: MAXScript name
        lookups are case-insensitive and can return a *different* node with
        a near-miss or duplicated name, so the default single-match form is
        not safe for stable references.  The node's MAXScript class is read
        with ``mxs.classOf``.

        Args:
            node_name: 3ds Max scene node name (e.g. ``"Sphere001"``).

        Returns:
            A populated :class:`AssetMetadata` instance whose ``asset_class``
            is the node's MAXScript class name (best effort — the exact
            string form depends on pymxs marshalling).

        Raises:
            ValueError: If running outside 3ds Max, or unless exactly one
                node matches *node_name* exactly (missing or ambiguous).

        """
        if not self._available:
            raise ValueError("MaxContext NODE collection requires running inside 3ds Max.")

        import pymxs

        mxs = pymxs.runtime
        matches = [
            node
            for node in mxs.getNodeByName(node_name, all=True)
            if node is not None and str(node.name) == node_name
        ]
        if not matches:
            raise ValueError(f"3ds Max node '{node_name}' does not exist.")
        if len(matches) > 1:
            raise ValueError(
                f"3ds Max node name '{node_name}' is ambiguous "
                f"({len(matches)} matches); node names must be unique to "
                "resolve — rename one of the duplicates."
            )
        node = matches[0]

        try:
            asset_class = str(mxs.classOf(node))
        except Exception:  # noqa: BLE001 - best-effort class name
            asset_class = ""

        return AssetMetadata(
            path=node_name,
            name=node_name,
            extension="",
            size_bytes=0,
            asset_class=asset_class,
            properties={},
        )

    def __repr__(self) -> str:
        """Return a string representation of the Max context."""
        return f"MaxContext(available={self._available})"
