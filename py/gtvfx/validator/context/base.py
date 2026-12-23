"""Abstract base classes for ValidationContext and AssetMetadata.

The context abstraction decouples rules from where they get asset data.
Rules call context methods; the context determines whether to use the
Unreal Python API or the local filesystem.

The same rule implementation can run in:

- Unreal Editor (:class:`UnrealContext`)
- CI/standalone mode (:class:`FilesystemContext`)
- Unit tests (mock context)

"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class AssetKind(Enum):
    """Cross-host vocabulary for what an :class:`AssetRef` points to.

    Each host context interprets the kinds it supports; kinds a host cannot
    resolve raise :exc:`ValueError` from :meth:`ValidationContext.collect`.
    The common resolvable kind is :attr:`FILE`; scene-graph kinds
    (:attr:`NODE`, :attr:`MATERIAL`, :attr:`ANIMATION`, :attr:`TEXTURE`)
    are filled in per host as host-specific collection logic is added.

    """

    FILE = "file"
    NODE = "node"
    MATERIAL = "material"
    ANIMATION = "animation"
    TEXTURE = "texture"


@dataclass(frozen=True)
class AssetRef:
    """General reference to an asset that a :class:`ValidationContext` interprets.

    More general than a bare filesystem path: *kind* says what the reference
    points to and *identifier* is the host-native way of addressing it — a
    filesystem path for :attr:`AssetKind.FILE`, a node name for
    :attr:`AssetKind.NODE`, and so on.

    Identifiers must be persistent across sessions (names, paths).  Do not
    use volatile host handles as identifiers — e.g. 3ds Max anim handles
    (``mxs.getHandleByAnim``) are unique per session and die with the scene.

    Attributes:
        kind: What the reference points to.
        identifier: Host-native addressing string (path, node name, ...).

    """

    kind: AssetKind
    identifier: str


def asAssetRef(asset: str | AssetRef) -> AssetRef:
    """Normalise a legacy filesystem-path string into an :class:`AssetRef`.

    Args:
        asset: A bare filesystem/content path (legacy contract) or an
            already-built :class:`AssetRef`.

    Returns:
        The :class:`AssetRef` for *asset*; bare strings become
        ``AssetRef(AssetKind.FILE, asset)``.

    """
    if isinstance(asset, AssetRef):
        return asset
    return AssetRef(AssetKind.FILE, asset)


@dataclass
class AssetMetadata:
    """Normalised metadata for one asset, collected by a :class:`ValidationContext`.

    All fields have safe defaults so rules can inspect without ``None`` guards.

    Attributes:
        path: Filesystem or content-browser path to the asset.
        name: Asset name — the file stem (basename without extension) for
            FILE references; the reference identifier itself for scene-graph
            references (node names, HIP paths, datablock names).
        extension: Lowercase file extension including the dot (e.g. ``".uasset"``).
        size_bytes: File size in bytes; ``0`` when unavailable.
        asset_class: Unreal asset class name (e.g. ``"StaticMesh"``); empty
            when unknown.
        properties: Arbitrary key/value metadata returned by the context.

    """

    path: str = ""
    name: str = ""
    extension: str = ""
    size_bytes: int = 0
    asset_class: str = ""
    properties: dict[str, Any] = field(default_factory=dict)

    @property
    def sizeMb(self) -> float:
        """Asset file size in megabytes."""
        return self.size_bytes / (1024 * 1024)

    def get_int(self, key: str, default: int = 0) -> int:
        """Return a property as ``int``, tolerating float values and absences.

        Args:
            key: Property key (see :mod:`gtvfx.validator.metadata_keys`).
            default: Value returned when the key is missing or not numeric.

        Returns:
            The coerced integer value, or *default*.

        """
        try:
            return int(self.properties[key])
        except (KeyError, TypeError, ValueError):
            return default

    def get_float(self, key: str, default: float = 0.0) -> float:
        """Return a property as ``float``, tolerating absences.

        Args:
            key: Property key (see :mod:`gtvfx.validator.metadata_keys`).
            default: Value returned when the key is missing or not numeric.

        Returns:
            The coerced float value, or *default*.

        """
        try:
            return float(self.properties[key])
        except (KeyError, TypeError, ValueError):
            return default

    def get_str(self, key: str, default: str = "") -> str:
        """Return a property as ``str``, tolerating absences.

        Args:
            key: Property key (see :mod:`gtvfx.validator.metadata_keys`).
            default: Value returned when the key is missing.

        Returns:
            The value as a string, or *default*.

        """
        value = self.properties.get(key)
        return str(value) if value is not None else default

    def get_bool(self, key: str, default: bool = False) -> bool:
        """Return a property as ``bool``, tolerating absences.

        Args:
            key: Property key (see :mod:`gtvfx.validator.metadata_keys`).
            default: Value returned when the key is missing.

        Returns:
            The truthiness of the value, or *default*.

        """
        value = self.properties.get(key)
        return bool(value) if value is not None else default

    def has(self, key: str) -> bool:
        """Return whether the property *key* is present in this metadata."""
        return key in self.properties


class ValidationContext(ABC):
    """Abstract base for context adapters.

    A context knows how to collect :class:`AssetMetadata` for a given asset.
    Concrete implementations: :class:`FilesystemContext`, :class:`UnrealContext`,
    and the DCC contexts (:mod:`gtvfx.validator.context.maya`, etc.).

    """

    @abstractmethod
    def collect(self, asset_path: str | AssetRef) -> AssetMetadata:
        """Collect metadata for the referenced asset.

        Accepts the legacy filesystem/content-browser path string (treated as
        ``AssetRef(AssetKind.FILE, path)``) or a general :class:`AssetRef`.
        Host-specific kinds (scene nodes, materials, ...) are resolved with
        host-specific logic; kinds a host cannot resolve raise
        :exc:`ValueError`.

        Args:
            asset_path: Filesystem/content-browser path, or a general
                :class:`AssetRef`.

        Returns:
            A populated :class:`AssetMetadata` instance for the asset.

        Raises:
            ValueError: If the context cannot resolve *asset_path*'s kind.

        """
        ...

    @abstractmethod
    def isAvailable(self) -> bool:
        """Return ``True`` if this context can operate in the current environment."""
        ...

    def load(self, asset_path: str) -> Any:
        """Load the live host object for *asset_path*, when the host supports it.

        Rules that need deep host-specific inspection (beyond the normalised
        :class:`AssetMetadata`) call this instead of importing the host API
        directly.  Contexts that cannot provide live objects return ``None``,
        and rules then fall back to metadata-only checks or a skipped result.

        Args:
            asset_path: Filesystem or content-browser path of the asset.

        Returns:
            The loaded host object (e.g. an ``unreal.Object``), or ``None``
            when live loading is unavailable for this context/host.

        """
        return None

    def invalidate(self, asset_path: str | None = None) -> None:
        """Invalidate any cached metadata for *asset_path* after a mutation.

        Contexts that cache collected metadata override this so that fixes
        (renames, reimports) don't leave stale entries behind. Contexts that
        collect fresh metadata on every call can ignore this hook.

        Args:
            asset_path: Path whose cached metadata should be dropped, or
                ``None`` to clear the entire cache.

        """

    def __repr__(self) -> str:
        """Return a string representation of the validation context."""
        return f"{type(self).__name__}(available={self.isAvailable()})"
