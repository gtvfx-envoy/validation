"""Shared helpers for the report formatters."""

from ...rules.base import ValidationResult


def _groupByAsset(results: list[ValidationResult]) -> dict[str, list[ValidationResult]]:
    """Group results by asset path, preserving insertion order.

    Args:
        results: Flat list of ValidationResult objects.

    Returns:
        Ordered dict mapping asset path → list of results for that asset.

    """
    grouped: dict[str, list[ValidationResult]] = {}

    for r in results:
        grouped.setdefault(r.asset_path, []).append(r)

    return grouped
