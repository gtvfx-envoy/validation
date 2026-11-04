"""Abstract base classes and core data types for all validation rules."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import TYPE_CHECKING, Any

from gt.runtime import HostType

if TYPE_CHECKING:
    from ..config import Config

logger = logging.getLogger(__name__)


class Severity(Enum):
    """Severity level for a validation failure.

    Attributes:
        ERROR: Pipeline should stop; asset is unusable.
        WARNING: Pipeline can continue; asset needs attention.
        INFO: Informational note; no action required.

    """

    ERROR = "ERROR"
    WARNING = "WARNING"
    INFO = "INFO"


@dataclass
class FailureItem:
    """A single structured failure detail within a :class:`ValidationResult`.

    Captures one specific check that failed, with the observed value and the
    expected value, so UIs can render per-item detail rather than a single
    opaque message string.

    Attributes:
        label: Short human-readable name of the check (e.g. ``"File size"``).
        actual: The observed value (e.g. ``"72.5 MB"``).
        expected: The expected/required value (e.g. ``"<= 50 MB"``).
        detail: Optional additional context (e.g. the config key used).

    """

    label: str
    actual: str = ""
    expected: str = ""
    detail: str = ""

    def __str__(self) -> str:
        """Return a one-line summary of this failure item."""
        parts = [self.label]
        if self.actual:
            parts.append(f"actual={self.actual}")
        if self.expected:
            parts.append(f"expected={self.expected}")
        return " ".join(parts)


@dataclass
class FixResult:
    """Outcome of an auto-fix attempt on a single asset.

    Attributes:
        success: ``True`` if the fix was applied (or would be applied in
            dry-run mode) without error.
        mode: ``"dry-run"`` or ``"apply"`` — which mode the fix ran in.
        message: Human-readable summary of what was done or would be done.
        changes: List of human-readable descriptions of individual changes.
        reversible: ``True`` if the fix can be undone.
        undo_hint: How to reverse the fix, if reversible.

    """

    success: bool
    mode: str = "apply"
    message: str = ""
    changes: list[str] = field(default_factory=list)
    reversible: bool = False
    undo_hint: str = ""


@dataclass
class RuleOption:
    """Schema for a single configurable option on a validation rule.

    Declared on a rule class so that UIs can render the appropriate editor
    widget (spinbox, slider, combobox, checkbox) without hard-coding rule
    knowledge.

    Attributes:
        key: Config key this option maps to (e.g. ``"max_file_size_mb"``).
        label: Human-readable display label (e.g. ``"Max file size (MB)"``).
        type: Expected Python type (``int``, ``float``, ``str``, ``bool``,
            ``list``).
        default: Default value when not overridden.
        description: Help text shown in tooltips.
        min_value: Minimum numeric value (for int/float options).
        max_value: Maximum numeric value (for int/float options).
        step: Increment for numeric spinboxes.
        choices: Allowed values (for enum/combobox options).

    """

    key: str
    label: str
    type: type
    default: Any
    description: str = ""
    min_value: float | None = None
    max_value: float | None = None
    step: float = 1
    choices: list[str] | None = None


@dataclass
class ValidationResult:
    """Immutable record of one rule applied to one asset.

    Attributes:
        asset_path: Full content-browser or filesystem path of the inspected asset.
        rule_name: Machine-readable snake_case identifier of the rule.
        category: Logical group this rule belongs to (e.g. ``"naming"``).
        severity: Severity of a failure; irrelevant when ``passed`` is ``True``.
        message: Human-readable explanation of the outcome.
        passed: ``True`` if the asset satisfies this rule.
        skipped: ``True`` if the rule was not applicable in this environment.
        timestamp: ISO-format datetime string of when this result was produced.
        duration_ms: Time taken to run this check, in milliseconds.
        asset_class: Unreal asset class name if known, e.g. ``"StaticMesh"``.
        fix_hint: Brief suggestion for how to resolve a failure.
        items: Structured per-item failure details (empty when the rule
            reports a single opaque message).
        fix_available: ``True`` when the rule provides an auto-fix for this
            result.

    """

    asset_path: str
    rule_name: str
    category: str
    severity: Severity
    message: str
    passed: bool
    skipped: bool = False
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    duration_ms: float = 0.0
    asset_class: str = ""
    fix_hint: str = ""
    items: list[FailureItem] = field(default_factory=list)
    fix_available: bool = False

    def __str__(self) -> str:
        """Return a human-readable string representation of the result."""
        if self.skipped:
            return (
                f"[SKIP] - [{self.severity.value:<7}] "
                f"{self.rule_name:<30} {self.asset_path}\n"
                f"         {self.message}"
            )
        status = "PASS" if self.passed else "FAIL"
        icon = "v" if self.passed else "x"
        hint = f"\n         Hint: {self.fix_hint}" if self.fix_hint and not self.passed else ""
        return (
            f"[{status}] {icon} [{self.severity.value:<7}] "
            f"{self.rule_name:<30} {self.asset_path}\n"
            f"         {self.message}{hint}"
        )


class AbstractRule(ABC):
    """Abstract base class for all validation rules.

    Subclasses must implement :meth:`validate`.  Helper methods
    :meth:`_makeResult` and :meth:`_makeSkipped` produce correctly
    structured :class:`ValidationResult` instances.

    Attributes:
        name: Unique snake_case identifier for the rule, e.g. ``"naming_convention"``.
        category: Rule category string used for grouping in reports.
        severity: Default :class:`Severity` for non-passing results.
        context: Required host type(s) for this rule. Can be a single :class:`HostType` value
            (e.g., ``HostType.UNREAL``) or a tuple/list of HostType values for multi-host rules.
        description: Human-readable summary of what the rule checks. Shown in
            UIs and ``--list-rules`` output.
        documentation_url: Optional link to detailed documentation for this rule.
        options: List of :class:`RuleOption` schemas describing the rule's
            configurable parameters. UIs render an editor widget per option.

    """

    name: str = ""
    category: str = ""
    severity: Severity = Severity.ERROR
    context: HostType | tuple[HostType, ...] | list[HostType] | None = (
        None  # Type: HostType or tuple/list of HostTypes
    )
    description: str = ""
    documentation_url: str = ""
    options: list[RuleOption] = []

    def __init__(self, config: Config, validation_context=None) -> None:
        """Initialise the rule with config and optional validation context.

        Args:
            config: Layered Config object.
            validation_context: A :class:`ValidationContext` instance (with ``.collect()``), or
                ``None`` to skip metadata checks. If ``None``, the rule will use fallback logic
                that doesn't require asset metadata.

        Note:
            The framework's :class:`ValidationRunner` handles context injection automatically —
            rules do not need to call this directly.

        """
        self.config = config
        # Store validation_context separately from the class-level `context` attribute
        # to avoid shadowing the HostType requirement declared in the subclass
        self._validation_context = (
            validation_context
            if (validation_context is not None and hasattr(validation_context, 'collect'))
            else None
        )

    def isEnabled(self) -> bool:
        """Return whether this rule is enabled in the current config and host.

        Reads ``config[f"require_{self.name}"]``, defaulting to ``True``.
        Any rule can be switched off via config without touching rule code.

        Returns:
            ``True`` if this rule should run; ``False`` to skip it.

        """
        if not self.config.get(f"require_{self.name}", True):
            return False

        from gt.runtime import getCurrentHost

        # Read the class-level context attribute (not instance)
        rule_ctx = getattr(type(self), 'context', None)

        if rule_ctx is None:
            # No host requirement — always enabled
            return True

        try:
            current_host = getCurrentHost()

            # Handle tuple/list of HostType values (multi-host rules)
            if isinstance(rule_ctx, (tuple, list)):
                if current_host not in rule_ctx:
                    logger.debug(
                        "[Rule] %s skipped — context mismatch "
                        "(rule requires one of %r, current host is %r).",
                        self.name,
                        rule_ctx,
                        current_host,
                    )
                    return False

            # Handle single HostType value
            elif isinstance(rule_ctx, HostType):
                if rule_ctx != current_host:
                    logger.debug(
                        "[Rule] %s skipped — context mismatch "
                        "(rule requires %r, current host is %r).",
                        self.name,
                        rule_ctx,
                        current_host,
                    )
                    return False

            # Unknown type — allow by default (defensive)
            else:
                logger.warning(
                    "[Rule] %s has unsupported context type %r; allowing execution.",
                    self.name,
                    type(rule_ctx),
                )
        except Exception:  # noqa: BLE001 - runtime may not be available
            pass

        return True

    @property
    def validation_context(self):
        """Return the ValidationContext instance if one was provided.

        Returns:
            A :class:`ValidationContext` instance with ``.collect()`` method, or None.

        """
        return self._validation_context

    @property
    def fix_available(self) -> bool:
        """Return ``True`` if this rule provides an auto-fix implementation.

        UIs use this to enable or grey out the fix button. The check
        compares the bound method against the base implementation, so a
        subclass that overrides :meth:`fix` reports ``True`` without needing
        a separate boolean flag.

        Returns:
            ``True`` when :meth:`fix` has been overridden, ``False`` otherwise.

        """
        return type(self).fix is not AbstractRule.fix

    def fix(self, asset_path: str, dry_run: bool = True) -> FixResult:
        """Apply (or preview) an auto-fix for the given asset.

        Override in subclasses that can self-repair a failure. The default
        implementation raises :class:`NotImplementedError`, which the runner
        and UIs treat as "fix not available".

        Args:
            asset_path: Filesystem or content-browser path of the asset to fix.
            dry_run: When ``True`` (default), report what would change without
                mutating anything. When ``False``, apply the fix.

        Returns:
            A :class:`FixResult` describing the outcome, the individual
            changes, and (when reversible) how to undo them.

        Raises:
            NotImplementedError: If this rule does not support auto-fix.

        """
        raise NotImplementedError(f"Rule '{self.name}' does not support auto-fix.")

    @abstractmethod
    def validate(self, asset_path: str) -> ValidationResult:
        """Apply this rule to the given asset.

        Args:
            asset_path: Content-browser or filesystem path of the asset to validate.

        Returns:
            A :class:`ValidationResult` with pass, fail, or skip status.

        """
        ...

    def _makeResult(
        self,
        asset_path: str,
        passed: bool,
        message: str,
        duration_ms: float = 0.0,
        asset_class: str = "",
        fix_hint: str = "",
        items: list[FailureItem] | None = None,
    ) -> ValidationResult:
        """Build a pass or fail :class:`ValidationResult`.

        Args:
            asset_path: Content-browser or filesystem path of the validated asset.
            passed: ``True`` if the asset passes this rule.
            message: Human-readable explanation of the result.
            duration_ms: Wall-clock time taken for this check, in milliseconds.
            asset_class: Unreal asset class name if known, e.g. ``"StaticMesh"``.
            fix_hint: Brief suggestion for resolving a failure.
            items: Optional structured per-item failure details.

        Returns:
            A fully populated :class:`ValidationResult`.

        """
        return ValidationResult(
            asset_path=asset_path,
            rule_name=self.name,
            category=self.category,
            severity=self.severity,
            message=message,
            passed=passed,
            skipped=False,
            timestamp=datetime.now().isoformat(),
            duration_ms=duration_ms,
            asset_class=asset_class,
            fix_hint=fix_hint,
            items=items or [],
            fix_available=(not passed) and self.fix_available,
        )

    def _makeSkipped(self, asset_path: str, reason: str) -> ValidationResult:
        """Build a skipped :class:`ValidationResult`.

        Args:
            asset_path: Content-browser or filesystem path of the asset.
            reason: Human-readable explanation of why the rule was skipped.

        Returns:
            A :class:`ValidationResult` with ``skipped=True`` and ``passed=True``.

        """
        return ValidationResult(
            asset_path=asset_path,
            rule_name=self.name,
            category=self.category,
            severity=self.severity,
            message=reason,
            passed=True,
            skipped=True,
            timestamp=datetime.now().isoformat(),
        )

    def _makeFailure(
        self,
        asset_path: str,
        message: str,
        duration_ms: float = 0.0,
        asset_class: str = "",
        fix_hint: str = "",
        items: list[FailureItem] | None = None,
    ) -> ValidationResult:
        """Build a failed :class:`ValidationResult` using the rule's declared severity.

        Convenience wrapper around :meth:`_makeResult` for the common case of
        reporting a failure — equivalent to
        ``self._makeResult(asset_path, passed=False, message=message, ...)``.

        Args:
            asset_path: Content-browser or filesystem path of the validated asset.
            message: Human-readable explanation of the failure.
            duration_ms: Wall-clock time taken for this check, in milliseconds.
            asset_class: Unreal asset class name if known, e.g. ``"StaticMesh"``.
            fix_hint: Brief suggestion for resolving the failure.
            items: Optional structured per-item failure details.

        Returns:
            A failed :class:`ValidationResult` (``passed=False``, ``skipped=False``).

        """
        return self._makeResult(
            asset_path,
            passed=False,
            message=message,
            duration_ms=duration_ms,
            asset_class=asset_class,
            fix_hint=fix_hint,
            items=items,
        )
