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
from typing import Any


@dataclass
class AssetMetadata:
    """Normalised metadata for one asset, collected by a :class:`ValidationContext`.

    All fields have safe defaults so rules can inspect without ``None`` guards.

    Attributes:
        path: Filesystem or content-browser path to the asset.
        name: Basename of the asset (no extension for Unreal assets).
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
            key: Property key (see :mod:`gt.validator.metadata_keys`).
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
            key: Property key (see :mod:`gt.validator.metadata_keys`).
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
            key: Property key (see :mod:`gt.validator.metadata_keys`).
            default: Value returned when the key is missing.

        Returns:
            The value as a string, or *default*.

        """
        value = self.properties.get(key)
        return str(value) if value is not None else default

    def get_bool(self, key: str, default: bool = False) -> bool:
        """Return a property as ``bool``, tolerating absences.

        Args:
            key: Property key (see :mod:`gt.validator.metadata_keys`).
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

    A context knows how to collect :class:`AssetMetadata` for a given path.
    Concrete implementations: :class:`FilesystemContext`, :class:`UnrealContext`.

    """

    @abstractmethod
    def collect(self, asset_path: str) -> AssetMetadata:
        """Collect metadata for the asset at the given path.

        Args:
            asset_path: Filesystem or content-browser path of the asset.

        Returns:
            A populated :class:`AssetMetadata` instance for the asset.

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
