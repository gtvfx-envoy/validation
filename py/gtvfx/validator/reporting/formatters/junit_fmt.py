"""JUnit XML formatter."""

from ...rules.base import Severity, ValidationResult
from ..models import ValidationReport


class JUnitXMLFormatter:
    """JUnit XML report formatter.

    Produces a JUnit-compatible XML document suitable for CI systems such as
    Jenkins, GitHub Actions, Azure DevOps, and GitLab CI/CD.

    Structure::
        <?xml version="1.0" encoding="UTF-8"?>
        <testsuites>
          <testsuite name="asset_validation" tests="N" failures="F" errors="E" skipped="S" time="T">
            <testcase classname="category.rule_name" name="asset_path" time="T">
              <failure message="..." type="ERROR"/>  (optional)
            </testcase>
          </testsuite>
        </testsuites>

    Each validation result becomes a ``<testcase>`` element.  Failed results
    include a ``<failure>`` child; skipped results are recorded in the
    ``skipped`` attribute of the root element.

    Args:
        show_passing: Include passing test cases in the output (default:
            ``False``).

    """

    def __init__(self, show_passing: bool = False) -> None:
        """Initialise the JUnit XML formatter.

        Args:
            show_passing: Include passing test cases in the output
                (default: ``False``).

        """
        self.show_passing = show_passing

    def format(self, report: ValidationReport) -> str:
        """Format *report* as a JUnit XML string.

        Args:
            report: The ValidationReport to format.

        Returns:
            A UTF-8 XML string in JUnit format.

        """
        total = len(report.results)
        failures = report.failed
        errors = report.errors
        skipped = report.skipped
        total_time = round(report.duration_ms / 1000.0, 4)

        # Group results by category for test suite organization
        suites = self._build_suites(report)

        parts: list[str] = ['<?xml version="1.0" encoding="UTF-8"?>']
        parts.append(
            f'<testsuites tests="{total}" failures="{failures + errors}" '
            f'errors="{errors}" skipped="{skipped}" time="{total_time}">'
        )

        for suite_name, suite_results in suites.items():
            suite_failures = sum(1 for r in suite_results if not r.passed and not r.skipped)
            suite_errors = sum(
                1
                for r in suite_results
                if not r.passed and not r.skipped and r.severity == Severity.ERROR
            )
            suite_skipped = sum(1 for r in suite_results if r.skipped)
            suite_time = round(sum(r.duration_ms for r in suite_results) / 1000.0, 4)

            parts.append(
                f'  <testsuite name="{self._xml_escape(suite_name)}" '
                f'tests="{len(suite_results)}" failures="{suite_failures}" '
                f'errors="{suite_errors}" skipped="{suite_skipped}" time="{suite_time}">'
            )

            for r in suite_results:
                if not self.show_passing and r.passed and not r.skipped:
                    continue
                classname = f"{r.category}.{r.rule_name}" if r.category else r.rule_name
                name = self._xml_escape(r.asset_path)
                parts.append(
                    f'    <testcase classname="{self._xml_escape(classname)}" '
                    f'name="{name}" time="{round(r.duration_ms / 1000.0, 4)}">'
                )
                if r.skipped:
                    parts.append(f'      <skipped message="{self._xml_escape(r.message)}"/>')
                elif not r.passed and r.severity == Severity.ERROR:
                    parts.append(
                        f'      <failure message="{self._xml_escape(r.message)}" '
                        f'type="ERROR">{self._xml_escape(r.fix_hint or "")}</failure>'
                    )
                elif not r.passed:
                    parts.append(
                        f'      <failure message="{self._xml_escape(r.message)}" '
                        f'type="FAILURE">{self._xml_escape(r.fix_hint or "")}</failure>'
                    )
                parts.append("    </testcase>")

            parts.append("  </testsuite>")

        parts.append("</testsuites>")
        return "\n".join(parts)

    def _build_suites(self, report: ValidationReport) -> dict[str, list[ValidationResult]]:
        """Group results by category for JUnit test suite organization.

        Args:
            report: The ValidationReport to group.

        Returns:
            A dict mapping category name to list of results.

        """
        suites: dict[str, list[ValidationResult]] = {}
        for r in report.results:
            cat = r.category or "uncategorized"
            suites.setdefault(cat, []).append(r)
        return suites

    @staticmethod
    def _xml_escape(text: str) -> str:
        """Escape special XML characters in *text*.

        Args:
            text: The string to escape.

        Returns:
            The escaped string safe for inclusion in XML attributes.

        """
        return (
            text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
            .replace("'", "&apos;")
        )
