"""Single source of truth for host-context filtering.

A rule may declare, via its ``context`` class attribute, which host(s) it
supports:

- ``None`` — catch-all: the rule runs on every host.
- A single :class:`~gtvfx.runtime.HostType` — the rule runs only on that host.
- A ``tuple``/``list`` of ``HostType`` values — the rule runs on any of them.

This module owns the matching semantics so that the registry, the runner, and
``AbstractRule.isEnabled`` can never drift apart (they previously each carried
their own copy, which had already diverged on the ``None`` case).

Semantics of :func:`matches_host`:

- ``rule_context is None`` → matches every host (catch-all).
- ``current_host is None`` → matches every rule (defensive: the runtime
  detector was unavailable, so do not filter anything out).
- otherwise → the rule matches when the current host equals the declared
  context (or is one of the declared contexts).
"""

from __future__ import annotations

__all__ = ["matches_host", "normalize_contexts"]


def normalize_contexts(rule_context: object) -> tuple[object, ...]:
    """Return a rule's declared context as a tuple for uniform iteration.

    Args:
        rule_context: The value of a rule's ``context`` attribute — ``None``,
            a single :class:`~gtvfx.runtime.HostType`, or a tuple/list thereof.

    Returns:
        An empty tuple for the catch-all (``None``) case; otherwise a tuple
        containing the declared host value(s).

    """
    if rule_context is None:
        return ()
    if isinstance(rule_context, (tuple, list)):
        return tuple(rule_context)
    return (rule_context,)


def matches_host(rule_context: object, current_host: object) -> bool:
    """Return whether a rule declared for *rule_context* may run on *current_host*.

    Args:
        rule_context: The rule's declared ``context`` attribute (see module
            docstring for the accepted shapes).
        current_host: The detected :class:`~gtvfx.runtime.HostType` for this
            process, or ``None`` when host detection is unavailable.

    Returns:
        ``True`` when the rule should be allowed to run on the current host.

    """
    if rule_context is None:
        return True
    if current_host is None:
        return True
    return any(current_host == declared for declared in normalize_contexts(rule_context))
