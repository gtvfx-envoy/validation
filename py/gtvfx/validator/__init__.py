"""Asset Validation Framework for Unreal Engine 5.5.x.

Public API::

    from gtvfx.validator import ValidationRunner, Config, ValidationReport

    runner = ValidationRunner(Config())
    report = runner.runAndReport("/path/to/assets")
    print(report.summaryLine())

Runtime requirements
--------------------
This framework depends on ``gtvfx.runtime`` (the ``HostType`` enum and
``RuntimeDetector``), which is **not** a PyPI package. It is provided by the
``gtvfx.globals`` source Bundle of the Envoy workspace, so Python must be started
through the dispatcher::

    envoy python your_script.py     # or the short alias: en python your_script.py

Importing ``gtvfx.validator`` outside that environment raises an actionable
``ModuleNotFoundError`` (see the guard below) instead of a confusing
ImportError from deep inside the rule machinery.

"""

try:
    import gtvfx.runtime as _gt_runtime  # noqa: F401  (availability check)
except ModuleNotFoundError as _exc:
    raise ModuleNotFoundError(
        "gtvfx.validator requires 'gtvfx.runtime', which is provided by the "
        "gtvfx.globals Envoy Bundle, not by pip. Start Python through the "
        "dispatcher ('envoy python ...') from a workspace that includes the "
        "gtvfx.globals bundle, or add its 'py' directory to PYTHONPATH. "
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

__author__ = "gtvfx"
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
