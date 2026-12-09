"""RuleListWidget — a scrollable, searchable list of rule cards.

Groups :class:`RuleCard` widgets by category, provides a search box that
filters by rule name, category, or description, and exposes the full list of
rules for the main window to drive validation.

"""

from __future__ import annotations

from Qt import QtCore, QtWidgets

from ...rules.base import AbstractRule
from ..styles import PALETTE
from .rule_card import RuleCard


class RuleListWidget(QtWidgets.QFrame):
    """Scrollable list of rule cards, grouped by category.

    Signals:
        fixRequested: Forwarded from any child RuleCard.
            Args: rule (AbstractRule)
        optionChanged: Forwarded from any child RuleCard.
            Args: rule (AbstractRule), key (str), value (object)
        enabledChanged: Forwarded from any child RuleCard.
            Args: rule (AbstractRule), enabled (bool)

    """

    fixRequested = QtCore.Signal(object)
    optionChanged = QtCore.Signal(object, str, object)
    enabledChanged = QtCore.Signal(object, bool)

    def __init__(
        self,
        rules: list[AbstractRule],
        config=None,
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        """Build the list for *rules*.

        Args:
            rules: Instantiated rules to display.
            config: Optional shared Config for option editors.
            parent: Optional QtCore.Qt parent.

        """
        super().__init__(parent)
        self._rules = rules
        self._config = config
        self._cards: list[RuleCard] = []

        self._buildLayout()
        self._populate()

    def _buildLayout(self) -> None:
        """Assemble the search box + scroll area."""
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        # Search row
        search_row = QtWidgets.QHBoxLayout()
        search_row.setSpacing(8)
        hint = QtWidgets.QLabel("Search rules…")
        hint.setStyleSheet(f"color: {PALETTE['text_dim']};")
        search_row.addWidget(hint)

        self._search = QtWidgets.QLineEdit()
        self._search.setPlaceholderText("Filter by name, category, or description…")
        self._search.setClearButtonEnabled(True)
        self._search.textChanged.connect(self._applyFilter)
        search_row.addWidget(self._search)
        root.addLayout(search_row)

        # Scroll area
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

    def _populate(self) -> None:
        """Create a RuleCard for each rule, grouped by category."""
        # Group by category, preserving first-seen order.
        groups: dict[str, list[AbstractRule]] = {}
        for rule in self._rules:
            cat = getattr(rule, "category", "") or "general"
            groups.setdefault(cat, []).append(rule)

        for cat in sorted(groups.keys()):
            # Category header
            header = QtWidgets.QLabel(cat.upper())
            header.setStyleSheet(
                f"color: {PALETTE['text_dim']}; font-size: 11px; "
                f"font-weight: bold; letter-spacing: 1px; padding-top: 6px;"
            )
            self._insertBeforeStretch(header)

            for rule in groups[cat]:
                card = RuleCard(rule, config=self._config, parent=self._container)
                card.fixRequested.connect(self.fixRequested)
                card.optionChanged.connect(self.optionChanged)
                card.enabledChanged.connect(self.enabledChanged)
                self._cards.append(card)
                self._insertBeforeStretch(card)

    def _insertBeforeStretch(self, widget: QtWidgets.QWidget) -> None:
        """Insert *widget* into the container before the trailing stretch."""
        layout = self._containerLayout
        stretch_index = layout.count() - 1
        layout.insertWidget(stretch_index, widget)

    def _applyFilter(self, text: str) -> None:
        """Show/hide cards based on the search text.

        Args:
            text: The current search box text.

        """
        needle = text.strip().lower()
        for card in self._cards:
            rule = card.rule
            haystack = " ".join(
                [
                    getattr(rule, "name", ""),
                    getattr(rule, "category", ""),
                    getattr(rule, "description", ""),
                ]
            ).lower()
            card.setVisible(not needle or needle in haystack)

    # ── Accessors ────────────────────────────────────────────────────────── #
    @property
    def rules(self) -> list[AbstractRule]:
        """All rules displayed in this list."""
        return self._rules

    def enabledRules(self) -> list[AbstractRule]:
        """Return the rules whose cards are currently enabled.

        Returns:
            A list of rules with their enable toggle checked.

        """
        result = []
        for card in self._cards:
            if card._enableCheck.isChecked():
                result.append(card.rule)
        return result

    def setAllEnabled(self, enabled: bool) -> None:
        """Set every card's enable toggle to *enabled*.

        Args:
            enabled: Desired state.

        """
        for card in self._cards:
            card.setEnabledState(enabled)
