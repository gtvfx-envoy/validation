"""FixDialog — preview and apply an auto-fix for a single rule/asset.

Workflow:
1. The dialog calls ``rule.fix(asset_path, dry_run=True)`` to get a
   :class:`FixResult` preview without mutating anything.
2. The preview (message + list of changes + reversibility) is shown.
3. If the user confirms, the dialog calls ``rule.fix(asset_path,
   dry_run=False)`` to apply the fix and reports the outcome.

The dialog is modal and blocks until the user chooses Apply or Cancel.

"""

from __future__ import annotations

from Qt import QtCore, QtWidgets

from ...rules.base import AbstractRule, FixResult, ValidationResult
from ..styles import PALETTE


class FixDialog(QtWidgets.QDialog):
    """Modal dialog to preview and apply an auto-fix.

    Signals:
        fixApplied: Emitted after a successful apply.
            Args: result (FixResult)

    """

    fixApplied = QtCore.Signal(object)

    def __init__(
        self,
        rule: AbstractRule,
        result: ValidationResult,
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        """Initialise the dialog for *rule* + *result*.

        Args:
            rule: The rule providing the fix.
            result: The failed ValidationResult to fix.
            parent: Optional QtCore.Qt parent.

        """
        super().__init__(parent)
        self._rule = rule
        self._result = result
        self._fix_result: FixResult | None = None

        self.setWindowTitle(f"Auto-fix — {result.rule_name}")
        self.setMinimumWidth(480)
        self._buildLayout()
        self._runDryRun()

    def _buildLayout(self) -> None:
        """Assemble the dialog contents."""
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        # Header
        header = QtWidgets.QLabel(f"Fix for: {self._result.asset_path}")
        header.setStyleSheet("font-size: 14px; font-weight: bold;")
        root.addWidget(header)

        # Preview area
        self._preview = QtWidgets.QPlainTextEdit()
        self._preview.setReadOnly(True)
        self._preview.setMinimumHeight(160)
        self._preview.setPlaceholderText("Running dry-run preview…")
        root.addWidget(self._preview)

        # Reversibility note
        self._reversibility = QtWidgets.QLabel("")
        self._reversibility.setWordWrap(True)
        self._reversibility.setStyleSheet(f"color: {PALETTE['text_dim']};")
        root.addWidget(self._reversibility)

        # Buttons
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Apply | QtWidgets.QDialogButtonBox.Cancel
        )
        apply_button = buttons.button(QtWidgets.QDialogButtonBox.Apply)
        apply_button.setText("Apply fix")
        apply_button.setObjectName("primaryButton")
        # ApplyRole does not emit QDialogButtonBox.accepted — connect the
        # button's clicked signal directly so "Apply fix" invokes _applyFix.
        apply_button.clicked.connect(self._applyFix)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def _runDryRun(self) -> None:
        """Call rule.fix(dry_run=True) and render the preview."""
        try:
            self._fix_result = self._rule.fix(self._result.asset_path, dry_run=True)
        except NotImplementedError:
            self._preview.setPlainText(
                "This rule does not support auto-fix.\nNo preview is available."
            )
            return
        except Exception as exc:
            self._preview.setPlainText(f"Dry-run failed: {exc}")
            return

        self._renderPreview(self._fix_result)

    def _renderPreview(self, fix: FixResult) -> None:
        """Render a FixResult into the preview area.

        Args:
            fix: The FixResult to display.

        """
        lines = [fix.message or "(no message)"]
        if fix.changes:
            lines.append("")
            lines.append("Changes that will be made:")
            for change in fix.changes:
                lines.append(f"  • {change}")
        self._preview.setPlainText("\n".join(lines))

        if fix.reversible:
            self._reversibility.setText(
                f"↺ Reversible. To undo: {fix.undo_hint or 'see rule documentation'}"
            )
        else:
            self._reversibility.setText("⚠ This fix is NOT reversible.")
            self._reversibility.setStyleSheet(f"color: {PALETTE['warning']};")

    def _applyFix(self) -> None:
        """Call rule.fix(dry_run=False) and report the outcome."""
        try:
            applied = self._rule.fix(self._result.asset_path, dry_run=False)
        except Exception as exc:
            QtWidgets.QMessageBox.critical(
                self, "Fix failed", f"Applying the fix raised an error:\n{exc}"
            )
            return

        if applied.success:
            self.fixApplied.emit(applied)
            self.accept()
        else:
            QtWidgets.QMessageBox.warning(
                self,
                "Fix not applied",
                applied.message or "The fix reported failure.",
            )
