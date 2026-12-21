"""Output formatters for :class:`~gtvfx.validator.reporting.models.ValidationReport`.

One interface — ``formatter.format(report)`` returns a string:

- :class:`ConsoleFormatter` — ANSI-colored terminal output with severity icons.
- :class:`JSONFormatter`    — Machine-readable JSON for CI systems and dashboards.
- :class:`HTMLFormatter`    — Self-contained single-file HTML report with
                              collapsible per-asset sections.
- :class:`SARIFFormatter`   — OASIS SARIF v2.1.0 JSON for code-scanning tools.
- :class:`JUnitXMLFormatter`— JUnit XML for CI test-result ingestion.

Usage::

    report = runner.runAndReport(directory)
    print(ConsoleFormatter().format(report))
    Path("report.json").write_text(JSONFormatter().format(report))
    Path("report.html").write_text(HTMLFormatter().format(report))

"""

from .console import ConsoleFormatter
from .html_fmt import HTMLFormatter
from .json_fmt import JSONFormatter
from .junit_fmt import JUnitXMLFormatter
from .sarif_fmt import SARIFFormatter

__all__ = [
    "ConsoleFormatter",
    "JSONFormatter",
    "HTMLFormatter",
    "SARIFFormatter",
    "JUnitXMLFormatter",
]
