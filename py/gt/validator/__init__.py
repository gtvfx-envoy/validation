"""Asset Validation Framework for Unreal Engine 5.5.x.

Public API::

    from validator import ValidationRunner, Config, ValidationReport

    runner = ValidationRunner(Config())
    report = runner.runAndReport("/path/to/assets")
    print(report.summaryLine())

Runtime requirements
--------------------
This framework depends on ``gt.runtime`` (the ``HostType`` enum and
``RuntimeDetector``), which is **not** a PyPI package. It is provided by the
``gt.globals`` source Bundle of the Envoy workspace, so Python must be started
through the dispatcher::

    envoy python your_script.py     # or the short alias: en python your_script.py

Importing ``gt.validator`` outside that environment raises an actionable
``ModuleNotFoundError`` (see the guard below) instead of a confusing
ImportError from deep inside the rule machinery.

"""

try:
    import gt.runtime as _gt_runtime  # noqa: F401  (availability check)
except ModuleNotFoundError as _exc:
    raise ModuleNotFoundError(
        "gt.validator requires 'gt.runtime', which is provided by the "
        "gt.globals Envoy Bundle, not by pip. Start Python through the "
        "dispatcher ('envoy python ...') from a workspace that includes the "
        "gt.globals bundle, or add its 'py' directory to PYTHONPATH. "
        f"Original error: {_exc}"
    ) from _exc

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
