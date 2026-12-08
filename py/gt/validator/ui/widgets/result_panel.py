"""ResultPanel — displays validation results, focused on failures.

Renders a summary bar (pass/fail/skip counts) followed by one card per
failed rule. Each failure card shows the rule name, severity, asset path,
the summary message, and a structured table of the individual items that
failed (from :class:`FailureItem`). A fix button is shown when the rule
provides an auto-fix.

"""

from __future__ import annotations

from Qt import QtCore, QtWidgets

from ...rules.base import (
    AbstractRule,
    Severity,
    ValidationResult,
)
from ..styles import PALETTE, severityBadgeStyle, severityColor


class FailureCard(QtWidgets.QFrame):
    """One failed rule rendered as a card with an items table.

    Signals:
        fixRequested: Emitted when the fix button is clicked.
            Args: rule (AbstractRule), result (ValidationResult)

    """

    fixRequested = QtCore.Signal(object, object)

    def __init__(
        self,
        result: ValidationResult,
        rule: AbstractRule | None = None,
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        """Build the card for *result*.

        Args:
            result: The failed ValidationResult to display.
            rule: Optional rule instance (for fix availability + name).
            parent: Optional QtCore.Qt parent.

        """
        super().__init__(parent)
        self._result = result
        self._rule = rule
        self.setObjectName("failureCard")
        self.setStyleSheet(
            f"QFrame#failureCard {{ background-color: {PALETTE['surface']}; "
            f"border: 1px solid {PALETTE['border']}; "
            f"border-left: 3px solid {self._sevColor().name()}; border-radius: 6px; }}"
        )
        self._buildLayout()

    def _sevColor(self):
        """Return the QtGui.QColor for this result's severity."""
        sev = self._result.severity
        name = sev.value if isinstance(sev, Severity) else str(sev)
        return severityColor(name.lower())

    def _buildLayout(self) -> None:
        """Assemble the card contents."""
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(8)

        # Header: rule name + severity badge + asset path
        header = QtWidgets.QHBoxLayout()
        header.setSpacing(8)

        rule_name = self._result.rule_name or (
            type(self._rule).__name__ if self._rule else "Unknown rule"
        )
        name_label = QtWidgets.QLabel(rule_name)
        name_label.setStyleSheet("font-size: 14px; font-weight: bold;")
        header.addWidget(name_label)

        sev = self._result.severity
        sev_name = sev.value if isinstance(sev, Severity) else str(sev)
        sev_badge = QtWidgets.QLabel(sev_name)
        sev_badge.setStyleSheet(severityBadgeStyle(sev_name.lower()))
        header.addWidget(sev_badge)

        header.addStretch(1)

        asset_label = QtWidgets.QLabel(self._result.asset_path)
        asset_label.setStyleSheet(f"color: {PALETTE['text_dim']}; font-size: 12px;")
        asset_label.setToolTip(self._result.asset_path)
        header.addWidget(asset_label)

        root.addLayout(header)

        # Message
        msg = QtWidgets.QLabel(self._result.message)
        msg.setWordWrap(True)
        root.addWidget(msg)

        # Fix hint
        if self._result.fix_hint:
            hint = QtWidgets.QLabel(f"Hint: {self._result.fix_hint}")
            hint.setWordWrap(True)
            hint.setStyleSheet(f"color: {PALETTE['text_dim']}; font-size: 12px;")
            root.addWidget(hint)

        # Items table (only if there are structured items)
        if self._result.items:
            root.addWidget(self._buildItemsTable())

        # Footer: fix button
        root.addLayout(self._buildFooter())

    def _buildItemsTable(self) -> QtWidgets.QTableWidget:
        """Build a table of the structured failure items.

        Returns:
            A QtWidgets.QTableWidget with columns: Check, Actual, Expected, Detail.

        """
        table = QtWidgets.QTableWidget(len(self._result.items), 4)
        table.setHorizontalHeaderLabels(["Check", "Actual", "Expected", "Detail"])
        table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Interactive)
        table.horizontalHeader().setStretchLastSection(True)
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QtWidgets.QTableWidget.NoEditTriggers)
        table.setSelectionBehavior(QtWidgets.QTableWidget.SelectRows)
        table.setAlternatingRowColors(True)
        table.setMaximumHeight(180)

        for row, item in enumerate(self._result.items):
            for col, value in enumerate(
                [item.label, item.actual, item.expected, item.detail]
            ):
                cell = QtWidgets.QTableWidgetItem(str(value))
                if col == 0:
                    cell.setFont(cell.font())
                table.setItem(row, col, cell)

        table.setColumnWidth(0, 160)
        table.setColumnWidth(1, 120)
        table.setColumnWidth(2, 120)
        return table

    def _buildFooter(self) -> QtWidgets.QHBoxLayout:
        """Build the footer with the fix button (if available)."""
        layout = QtWidgets.QHBoxLayout()
        layout.setSpacing(8)

        fix_available = self._result.fix_available or self._ruleFixAvailable()
        if fix_available:
            btn = QtWidgets.QPushButton("Auto-fix…")
            btn.setObjectName("primaryButton")
            btn.clicked.connect(
                lambda: self.fixRequested.emit(self._rule, self._result)
            )
            layout.addWidget(btn)
        else:
            note = QtWidgets.QLabel("No auto-fix available for this rule.")
            note.setStyleSheet(f"color: {PALETTE['text_dim']}; font-size: 11px;")
            layout.addWidget(note)

        layout.addStretch(1)
        return layout

    def _ruleFixAvailable(self) -> bool:
        """Return True if the associated rule provides a fix."""
        if self._rule is None:
            return False
        try:
            return bool(self._rule.fix_available)
        except Exception:
            return False


class ResultPanel(QtWidgets.QFrame):
    """Scrollable panel of failure cards with a summary bar.

    Signals:
        fixRequested: Forwarded from any child FailureCard.
            Args: rule (AbstractRule), result (ValidationResult)

    """

    fixRequested = QtCore.Signal(object, object)

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        """Initialise an empty result panel.

        Args:
            parent: Optional QtCore.Qt parent.

        """
        super().__init__(parent)
        self._buildLayout()
        self.setResults([])

    def _buildLayout(self) -> None:
        """Assemble the summary bar + scroll area."""
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        # Summary bar
        self._summary = QtWidgets.QLabel("No results yet.")
        self._summary.setStyleSheet(
            f"padding: 8px 12px; background-color: {PALETTE['bg_alt']}; "
            f"border-radius: 4px; font-weight: bold;"
        )
        root.addWidget(self._summary)

        # Scroll area for failure cards
        self._scroll = QtWidgets.QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QtWidgets.QFrame.NoFrame)

        self._container = QtWidgets.QWidget()
        self._containerLayout = QtWidgets.QVBoxLayout(self._container)
        self._containerLayout.setContentsMargins(4, 4, 4, 4)
        self._containerLayout.setSpacing(10)
        self._containerLayout.addStretch(1)

        self._scroll.setWidget(self._container)
        root.addWidget(self._scroll, 1)

    def setResults(
        self,
        results: list[ValidationResult],
        rules_by_name: dict[str, AbstractRule] | None = None,
    ) -> None:
        """Populate the panel with *results*.

        Only failed (non-passed, non-skipped) results are shown as cards.
        The summary bar reflects the full set.

        Args:
            results: All ValidationResult objects from the run.
            rules_by_name: Optional mapping of rule_name → rule instance,
                used to look up fix availability.

        """
        rules_by_name = rules_by_name or {}

        # Clear existing cards (keep the trailing stretch).
        while self._containerLayout.count() > 1:
            item = self._containerLayout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        # Summary
        total = len(results)
        passed = sum(1 for r in results if r.passed and not r.skipped)
        failed = sum(1 for r in results if not r.passed and not r.skipped)
        skipped = sum(1 for r in results if r.skipped)
        errors = sum(
            1
            for r in results
            if not r.passed and not r.skipped and r.severity == Severity.ERROR
        )
        warnings = sum(
            1
            for r in results
            if not r.passed and not r.skipped and r.severity == Severity.WARNING
        )

        if failed == 0:
            self._summary.setText(
                f"✓ All {total} checks passed "
                f"({passed} passed, {skipped} skipped)"
            )
            self._summary.setStyleSheet(
                f"padding: 8px 12px; background-color: {PALETTE['pass']}; "
                f"color: #ffffff; border-radius: 4px; font-weight: bold;"
            )
        else:
            self._summary.setText(
                f"✗ {failed} failures ({errors} errors, {warnings} warnings) "
                f"· {passed} passed · {skipped} skipped · {total} total"
            )
            self._summary.setStyleSheet(
                f"padding: 8px 12px; background-color: {PALETTE['error']}; "
                f"color: #ffffff; border-radius: 4px; font-weight: bold;"
            )

        # Failure cards
        failures = [r for r in results if not r.passed and not r.skipped]
        for result in failures:
            rule = rules_by_name.get(result.rule_name)
            card = FailureCard(result, rule=rule, parent=self._container)
            card.fixRequested.connect(self.fixRequested)
            self._containerLayout.insertWidget(
                self._containerLayout.count() - 1, card
            )

    def clear(self) -> None:
        """Clear all results and reset the summary."""
        self.setResults([])
