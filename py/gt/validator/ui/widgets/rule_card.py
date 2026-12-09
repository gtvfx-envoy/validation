"""RuleCard — a single validation rule rendered as a self-contained widget.

Displays the rule's identity (name, category, severity, host context), its
description, an editor for each declared :class:`RuleOption`, an enable
toggle, and an auto-fix button (enabled only when the rule provides a
``fix()`` implementation).

The card is read-only with respect to the rule class — it renders metadata
and lets the user edit option values, which are written back to the shared
:class:`Config` on change. It does not mutate the rule itself.

"""

from __future__ import annotations

from Qt import QtCore, QtWidgets

from ...rules.base import AbstractRule, RuleOption, Severity
from ..styles import PALETTE, severityBadgeStyle


def _contextLabel(rule: AbstractRule) -> str:
    """Return a human-readable host-context label for a rule.

    Args:
        rule: The rule instance or class.

    Returns:
        A short label like ``"Unreal"``, ``"Standalone"``, ``"Any host"``,
        or a comma-joined list for multi-host rules.

    """
    ctx = getattr(rule, "context", None)
    if ctx is None:
        return "Any host"
    if isinstance(ctx, (tuple, list)):
        return ", ".join(_hostName(c) for c in ctx)
    return _hostName(ctx)


def _hostName(host) -> str:
    """Return a display name for a HostType value.

    Args:
        host: A HostType enum value (or any object with a ``.name``).

    Returns:
        The host name with the first letter lowercased.

    """
    name = getattr(host, "name", str(host))
    return name[0].lower() + name[1:] if name else str(host)


class RuleCard(QtWidgets.QFrame):
    """Render one validation rule with info, options, and a fix button.

    Signals:
        fixRequested: Emitted when the user clicks the fix button.
            Args: rule (AbstractRule)
        optionChanged: Emitted when an option value is edited.
            Args: rule (AbstractRule), key (str), value (object)
        enabledChanged: Emitted when the enable toggle changes.
            Args: rule (AbstractRule), enabled (bool)

    """

    fixRequested = QtCore.Signal(object)
    optionChanged = QtCore.Signal(object, str, object)
    enabledChanged = QtCore.Signal(object, bool)

    def __init__(
        self,
        rule: AbstractRule,
        config=None,
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        """Build the card for *rule*.

        Args:
            rule: An instantiated rule (or class) to render.
            config: Optional shared Config to read/write option values.
            parent: Optional QtCore.Qt parent.

        """
        super().__init__(parent)
        self._rule = rule
        self._config = config
        self.setObjectName("ruleCard")
        self.setStyleSheet(
            f"QFrame#ruleCard {{ background-color: {PALETTE['surface']}; "
            f"border: 1px solid {PALETTE['border']}; border-radius: 6px; }}"
        )

        self._buildLayout()

    # ── Layout construction ──────────────────────────────────────────────── #
    def _buildLayout(self) -> None:
        """Assemble the card's widget tree."""
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(8)

        root.addLayout(self._buildHeader())
        root.addLayout(self._buildDescription())
        root.addLayout(self._buildOptions())
        root.addLayout(self._buildFooter())

    def _buildHeader(self) -> QtWidgets.QHBoxLayout:
        """Build the header row: name + badges + enable toggle."""
        layout = QtWidgets.QHBoxLayout()
        layout.setSpacing(8)

        name_label = QtWidgets.QLabel(self._ruleName())
        name_label.setStyleSheet("font-size: 15px; font-weight: bold;")
        name_label.setSizePolicy(
            name_label.sizePolicy().horizontalPolicy(), name_label.sizePolicy().verticalPolicy()
        )
        layout.addWidget(name_label)

        layout.addLayout(self._buildBadges())
        layout.addStretch(1)

        self._enableCheck = QtWidgets.QCheckBox("Enabled")
        self._enableCheck.setChecked(self._initiallyEnabled())
        self._enableCheck.toggled.connect(self._onToggled)
        layout.addWidget(self._enableCheck)

        return layout

    def _initiallyEnabled(self) -> bool:
        """Return the rule's configured enablement for the toggle's initial state.

        Reads ``enabled_config_key`` or ``require_{name}`` from the shared
        config so config-disabled rules start unchecked.

        Returns:
            ``True`` when the rule is enabled in the current config.

        """
        if self._config is None:
            return True
        name = getattr(self._rule, "name", "")
        if not name:
            return True
        key = getattr(self._rule, "enabled_config_key", "") or f"require_{name}"
        try:
            return bool(self._config.get(key, True))
        except Exception:  # noqa: BLE001 - config access must never break the UI
            return True

    def _buildBadges(self) -> QtWidgets.QHBoxLayout:
        """Build the severity / category / context badge row."""
        layout = QtWidgets.QHBoxLayout()
        layout.setSpacing(6)

        sev = getattr(self._rule, "severity", Severity.ERROR)
        sev_name = sev.value if isinstance(sev, Severity) else str(sev)
        sev_badge = QtWidgets.QLabel(sev_name)
        sev_badge.setStyleSheet(severityBadgeStyle(sev_name.lower()))
        layout.addWidget(sev_badge)

        cat = getattr(self._rule, "category", "")
        if cat:
            cat_badge = QtWidgets.QLabel(cat)
            cat_badge.setStyleSheet(
                f"background-color: {PALETTE['bg_alt']}; color: {PALETTE['text_dim']}; "
                f"border-radius: 4px; padding: 2px 8px;"
            )
            layout.addWidget(cat_badge)

        ctx_label = _contextLabel(self._rule)
        ctx_badge = QtWidgets.QLabel(ctx_label)
        ctx_badge.setStyleSheet(
            f"background-color: transparent; color: {PALETTE['text_dim']}; "
            f"border: 1px solid {PALETTE['border']}; border-radius: 4px; padding: 2px 8px;"
        )
        layout.addWidget(ctx_badge)

        return layout

    def _buildDescription(self) -> QtWidgets.QVBoxLayout:
        """Build the description block."""
        layout = QtWidgets.QVBoxLayout()
        layout.setSpacing(2)

        desc = getattr(self._rule, "description", "") or ""
        if not desc:
            desc = "(no description provided)"
        label = QtWidgets.QLabel(desc)
        label.setWordWrap(True)
        label.setStyleSheet(f"color: {PALETTE['text_dim']};")
        layout.addWidget(label)

        doc_url = getattr(self._rule, "documentation_url", "")
        if doc_url:
            style = f'color:{PALETTE["accent"]}'
            link = QtWidgets.QLabel(f'<a href="{doc_url}" style="{style}">Documentation</a>')
            link.setOpenExternalLinks(True)
            layout.addWidget(link)

        return layout

    def _buildOptions(self) -> QtWidgets.QFormLayout:
        """Build the options editor (one row per RuleOption)."""
        form = QtWidgets.QFormLayout()
        form.setSpacing(6)
        form.setLabelAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)

        options: list[RuleOption] = getattr(self._rule, "options", []) or []
        if not options:
            note = QtWidgets.QLabel("No configurable options.")
            note.setStyleSheet(f"color: {PALETTE['text_dim']}; font-style: italic;")
            form.addRow(note)
            return form

        for opt in options:
            widget = self._buildOptionWidget(opt)
            label = QtWidgets.QLabel(opt.label)
            if opt.description:
                label.setToolTip(opt.description)
            form.addRow(label, widget)

        return form

    def _buildOptionWidget(self, opt: RuleOption):
        """Create the appropriate editor widget for *opt*.

        Args:
            opt: The RuleOption schema.

        Returns:
            A QtWidgets.QWidget (QtWidgets.QSpinBox, QDoubleSpinBox, QComboBox, or QCheckBox).

        """
        current = self._config.get(opt.key, opt.default) if self._config else opt.default

        if opt.type is bool:
            check = QtWidgets.QCheckBox()
            check.setChecked(bool(current))
            check.toggled.connect(lambda _c, o=opt: self.optionChanged.emit(self._rule, o.key, _c))
            return check

        if opt.choices is not None:
            combo = QtWidgets.QComboBox()
            combo.addItems(opt.choices)
            if str(current) in opt.choices:
                combo.setCurrentText(str(current))
            combo.currentTextChanged.connect(
                lambda text, o=opt: self.optionChanged.emit(self._rule, o.key, text)
            )
            return combo

        if opt.type is int:
            spin = QtWidgets.QSpinBox()
            spin.setRange(int(opt.min_value or 0), int(opt.max_value or 10**9))
            spin.setSingleStep(int(opt.step or 1))
            spin.setValue(int(current) if current is not None else int(opt.default or 0))
            spin.valueChanged.connect(
                lambda val, o=opt: self.optionChanged.emit(self._rule, o.key, val)
            )
            return spin

        if opt.type is float:
            spin = QtWidgets.QDoubleSpinBox()
            spin.setRange(float(opt.min_value or 0.0), float(opt.max_value or 1e9))
            spin.setSingleStep(float(opt.step or 0.1))
            spin.setDecimals(3)
            spin.setValue(float(current) if current is not None else float(opt.default or 0.0))
            spin.valueChanged.connect(
                lambda val, o=opt: self.optionChanged.emit(self._rule, o.key, val)
            )
            return spin

        # Fallback: read-only label showing the current value.
        label = QtWidgets.QLabel(str(current))
        label.setStyleSheet(f"color: {PALETTE['text_dim']};")
        return label

    def _buildFooter(self) -> QtWidgets.QHBoxLayout:
        """Build the footer row: fix button + fix availability note."""
        layout = QtWidgets.QHBoxLayout()
        layout.setSpacing(8)

        fix_available = self._fixAvailable()
        self._fixButton = QtWidgets.QPushButton("Auto-fix…")
        self._fixButton.setObjectName("primaryButton")
        self._fixButton.setEnabled(fix_available)
        if fix_available:
            self._fixButton.setToolTip("Preview and apply an auto-fix for this rule.")
            self._fixButton.clicked.connect(lambda: self.fixRequested.emit(self._rule))
        else:
            self._fixButton.setToolTip("This rule does not provide an auto-fix.")
        layout.addWidget(self._fixButton)

        if not fix_available:
            note = QtWidgets.QLabel("No auto-fix available")
            note.setStyleSheet(f"color: {PALETTE['text_dim']}; font-size: 11px;")
            layout.addWidget(note)

        layout.addStretch(1)
        return layout

    # ── Helpers ──────────────────────────────────────────────────────────── #
    def _ruleName(self) -> str:
        """Return the display name for this rule."""
        name = getattr(self._rule, "name", "") or type(self._rule).__name__
        # Convert snake_case to Title Case for display.
        return " ".join(w.capitalize() for w in name.split("_"))

    def _fixAvailable(self) -> bool:
        """Return True if the rule provides an auto-fix."""
        try:
            return bool(self._rule.fix_available)
        except Exception:
            return False

    def _onToggled(self, checked: bool) -> None:
        """Forward the enable toggle to the enabledChanged signal."""
        self.enabledChanged.emit(self._rule, checked)

    # ── Accessors ────────────────────────────────────────────────────────── #
    @property
    def rule(self) -> AbstractRule:
        """The rule this card renders."""
        return self._rule

    def setEnabledState(self, enabled: bool) -> None:
        """Set the enable toggle without emitting a signal.

        Args:
            enabled: Desired enabled state.

        """
        self._enableCheck.blockSignals(True)
        self._enableCheck.setChecked(enabled)
        self._enableCheck.blockSignals(False)
