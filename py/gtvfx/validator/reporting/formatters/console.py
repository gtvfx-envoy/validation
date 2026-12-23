"""ANSI-colored terminal formatter."""

import re
from datetime import datetime

from ...rules.base import Severity, ValidationResult
from ..models import ValidationReport
from ._common import _groupByAsset

_RESET = "\033[0m"
_BOLD = "\033[1m"
_DIM = "\033[2m"
_RED = "\033[31m"
_YELLOW = "\033[33m"
_GREEN = "\033[32m"
_CYAN = "\033[36m"
_WHITE = "\033[37m"

_ANSI_RE = re.compile(r'\033\[[0-9;]*m')

_SEV_COLOR: dict[Severity, str] = {
    Severity.ERROR: _RED,
    Severity.WARNING: _YELLOW,
    Severity.INFO: _CYAN,
}

_SEV_ICON: dict[Severity, str] = {
    Severity.ERROR: "✗",
    Severity.WARNING: "⚠",
    Severity.INFO: "ℹ",
}


class ConsoleFormatter:
    """ANSI-colored terminal report.

    Output structure::
        ━━━ HEADER (timestamp, counts, duration) ━━━
        Per-asset groups  (failures + skips by default; passes optional)
            Each result: icon  severity  rule_name  message  [fix_hint]
        ━━━ SUMMARY BAR ━━━

    Args:
        show_passing: Include passing results in output (default: ``False``).
        use_color: Emit ANSI color codes. Set to ``False`` when output does not
            support ANSI (e.g. Unreal Output Log). Defaults to ``True``.

    """

    def __init__(self, show_passing: bool = False, use_color: bool = True) -> None:
        """Initialise the terminal formatter.

        Args:
            show_passing: Include passing results in output (default: ``False``).
            use_color: Emit ANSI color codes. Defaults to ``True``.

        """
        self.show_passing = show_passing
        self._use_color = use_color

    def format(self, report: ValidationReport) -> str:
        """Format *report* as a terminal string, with or without ANSI color.

        Args:
            report: The ValidationReport to format.

        Returns:
            A multi-line string ready to pass to ``print()``.

        """
        text = self._renderColored(report)

        if not self._use_color:
            return _ANSI_RE.sub("", text)

        return text

    def _renderColored(self, report: ValidationReport) -> str:
        """Render *report* as an ANSI-colored terminal string.

        Args:
            report: The ValidationReport to render.

        Returns:
            A multi-line ANSI-colored string.

        """
        lines: list[str] = []
        w = 72

        # ── Header ──────────────────────────────────────────────────── #
        lines.append(_BOLD + "━" * w + _RESET)
        lines.append(_BOLD + "  ASSET VALIDATION REPORT" + _RESET)
        lines.append("━" * w)
        lines.append(f"  Run at     : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append(f"  Assets     : {report.asset_count}")
        lines.append(f"  Rules      : {report.rule_count}")
        lines.append(f"  Duration   : {report.duration_ms:.1f} ms")
        lines.append("─" * w)

        # ── Per-asset grouping ───────────────────────────────────────── #

        if not report.results:
            lines.append("  No results to display.")
        else:
            for asset_path, results in _groupByAsset(report.results).items():
                has_failures = any(not r.passed and not r.skipped for r in results)
                has_skips = any(r.skipped for r in results)

                if not self.show_passing and not has_failures and not has_skips:
                    continue

                lines.append(f"\n  {_BOLD}📁  {asset_path}{_RESET}")

                for r in results:
                    if not self.show_passing and r.passed and not r.skipped:
                        continue

                    lines.append(self._formatResult(r))

        # ── Summary bar ──────────────────────────────────────────────── #
        lines.append("\n" + "━" * w)
        lines.append(_BOLD + "  SUMMARY" + _RESET)
        lines.append("─" * w)

        p = report.passed
        f = report.failed
        s = report.skipped
        e = report.errors
        wn = report.warnings

        lines.append(
            f"  {_GREEN}✓ Passed{_RESET}  {p:>4}    "
            f"{_RED}✗ Failed{_RESET}  {f:>4}    "
            f"{_DIM}↷ Skipped{_RESET} {s:>4}"
        )

        if e:
            lines.append(f"  {_RED}{_BOLD}  Errors   : {e}{_RESET}")
        if wn:
            lines.append(f"  {_YELLOW}  Warnings : {wn}{_RESET}")

        if f == 0 and e == 0:
            lines.append(f"  {_GREEN}{_BOLD}  All assets passed every check! 🎉{_RESET}")

        lines.append("━" * w + "\n")
        return "\n".join(lines)

    def _formatResult(self, r: ValidationResult) -> str:
        """Format a single ValidationResult as a colored console line.

        Args:
            r: The ValidationResult to format.

        Returns:
            A single string (possibly multi-line if fix_hint is present).

        """
        if r.skipped:
            return f"    {_DIM}↷ [SKIP   ] {r.rule_name:<28} {r.message}{_RESET}"

        color = _SEV_COLOR.get(r.severity, _WHITE)
        icon = _SEV_ICON.get(r.severity, "?")

        if r.passed:
            return f"    {_GREEN}✓ [PASS   ] {r.rule_name:<28} {r.message}{_RESET}"

        line = f"    {color}{icon} [{r.severity.value:<7}] {r.rule_name:<28} {r.message}{_RESET}"

        if r.fix_hint:
            line += f"\n      {_DIM}💡 {r.fix_hint}{_RESET}"
        return line
