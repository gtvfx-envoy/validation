"""SARIF v2.1.0 formatter."""

import json

from ...rules.base import Severity
from ..models import ValidationReport


class SARIFFormatter:
    """SARIF (Static Analysis Results Interchange Format) v2.1.0 report formatter.

    Produces an OASIS-standard SARIF JSON document suitable for ingestion by
    GitHub Code Scanning, Azure DevOps, and other SARIF-compatible consumers.

    Structure::
        {
          "$schema": "https://raw.githubusercontent.com/oasis-tcs/sarif-spec/master/SARIF-JSON/schema/v2.1.0/sarif-schema-2.1.0.json",
          "version": "2.1.0",
          "runs": [{
            "tool": { "driver": { "name": "GT Asset Validator", "version": "..." } },
            "results": [
              {
                "ruleId": "...",
                "level": "error|warning|none",
                "message": { "text": "..." },
                "locations": [{ "physicalLocation": { "artifactLocation": { "uri": "..." } } }]
              }
            ]
          }]
        }

    Args:
        show_passing: Include passing results in the output (default: ``False``).

    Note:
        SARIF maps ``Severity.ERROR`` to ``level: error``, ``Severity.WARNING``
        to ``level: warning``, and everything else (including passes) to
        ``level: none``.  Skipped results are omitted entirely.

    """

    _SARIF_SCHEMA = "https://raw.githubusercontent.com/oasis-tcs/sarif-spec/master/SARIF-JSON/schema/v2.1.0/sarif-schema-2.1.0.json"
    _TOOL_NAME = "GT Asset Validator"

    def __init__(self, show_passing: bool = False) -> None:
        """Initialise the SARIF formatter.

        Args:
            show_passing: Include passing results in the output
                (default: ``False``).

        """
        self.show_passing = show_passing

    def format(self, report: ValidationReport) -> str:
        """Format *report* as a SARIF v2.1.0 JSON string.

        Args:
            report: The ValidationReport to format.

        Returns:
            A UTF-8 JSON string conforming to the SARIF v2.1.0 schema.

        """
        sarif: dict = {
            "$schema": self._SARIF_SCHEMA,
            "version": "2.1.0",
            "runs": [self._build_run(report)],
        }
        return json.dumps(sarif, indent=2, ensure_ascii=False)

    def _build_run(self, report: ValidationReport) -> dict:
        """Build a single SARIF ``run`` object from *report*.

        Args:
            report: The ValidationReport to convert.

        Returns:
            A dict representing one SARIF run.

        """
        # Attempt host-type detection for the tool environment
        env_info: dict[str, str] = {}
        try:
            from gtvfx.runtime import RuntimeDetector as _RuntimeDetector

            host_type = _RuntimeDetector.getCurrentHost()
            if host_type is not None:
                env_info["host"] = host_type.value
        except ImportError:
            pass

        run: dict = {
            "tool": {
                "driver": {
                    "name": self._TOOL_NAME,
                    "version": report.tool_version or "unknown",
                    "informationUri": "https://github.com/gtvfx-contrib/gt-validation",
                    "rules": self._build_rules(report),
                }
            },
            "results": self._build_results(report),
        }
        if env_info:
            run["invocations"] = [
                {
                    "executionSuccessful": True,
                    "environment": {"variables": env_info},
                }
            ]
        return run

    def _build_rules(self, report: ValidationReport) -> list[dict]:
        """Build the ``tool.driver.rules`` array — one entry per unique rule.

        Args:
            report: The ValidationReport to scan for rule metadata.

        Returns:
            A list of SARIF rule objects with shortDescription only.

        """
        seen: set[str] = set()
        rules: list[dict] = []
        for r in report.results:
            if r.rule_name in seen or not r.category:
                continue
            seen.add(r.rule_name)
            rules.append(
                {
                    "id": r.rule_name,
                    "shortDescription": {"text": r.rule_name},
                    "defaultConfiguration": {
                        "level": self._severity_to_level(r.severity),
                    },
                }
            )
        return rules

    def _build_results(self, report: ValidationReport) -> list[dict]:
        """Build the ``results`` array from *report*.

        Args:
            report: The ValidationReport to convert.

        Returns:
            A list of SARIF result objects.

        """
        results: list[dict] = []
        for r in report.results:
            if r.skipped:
                continue
            if not self.show_passing and r.passed:
                continue
            level = "none" if r.passed else self._severity_to_level(r.severity)
            message_text = r.message or f"{r.rule_name} check completed."
            if r.fix_hint and not r.passed:
                message_text += f" Fix hint: {r.fix_hint}"

            result: dict = {
                "ruleId": r.rule_name,
                "level": level,
                "message": {"text": message_text},
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": self._sanitize_uri(r.asset_path)},
                        }
                    }
                ],
            }
            if r.duration_ms > 0:
                result["properties"] = {"durationMs": round(r.duration_ms, 2)}
            results.append(result)
        return results

    @staticmethod
    def _severity_to_level(severity: Severity) -> str:
        """Map a :class:`~gtvfx.validator.rules.base.Severity` to a SARIF ``level`` string.

        Args:
            severity: The severity to map.

        Returns:
            One of ``"error"``, ``"warning"``, or ``"none"``.

        """
        if severity == Severity.ERROR:
            return "error"
        if severity == Severity.WARNING:
            return "warning"
        return "none"

    @staticmethod
    def _sanitize_uri(path: str) -> str:
        """Sanitize a filesystem path for use as a SARIF ``artifactLocation.uri``.

        SARIF URIs should be forward-slashed and free of characters that break
        URI parsing.  On Windows we normalise backslashes to forward slashes.

        Args:
            path: The raw asset path.

        Returns:
            A forward-slashed, URI-safe path string.

        """
        return path.replace("\\", "/")
