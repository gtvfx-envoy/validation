"""Asset Validation Framework for Unreal Engine 5.5.x.

Public API::

    from validator import ValidationRunner, Config, ValidationReport

    runner = ValidationRunner(Config())
    report = runner.runAndReport("/path/to/assets")
    print(report.summaryLine())

"""

from ._version import __version__
from .config import Config
from .events import EventBus
from .reporting.models import ValidationReport
from .rules.base import (
    AbstractRule,
    FailureItem,
    FixResult,
    RuleOption,
    Severity,
    ValidationResult,
)
from .runner import ValidationRunner

__author__ = "Technical Artist Course — ELVTR"
__all__ = [
    "ValidationRunner",
    "Config",
    "ValidationReport",
    "ValidationResult",
    "AbstractRule",
    "Severity",
    "FailureItem",
    "FixResult",
    "RuleOption",
    "EventBus",
    "__version__",
]
