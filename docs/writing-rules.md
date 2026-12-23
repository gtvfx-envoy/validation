# Writing Validation Rules

This guide walks through creating a new validation rule for the GT Asset Validation framework. By the end, you will have a working rule that integrates with the registry, runs via the ``ValidationRunner``, and produces structured ``ValidationResult`` output.

## Prerequisites

- Familiarity with Python 3.10+
- Understanding of the [context-aware rules](context-aware-rules.md) system
- Access to the `gtvfx.runtime` package (available when running via `en python`)

## Rule Anatomy

Every validation rule is a subclass of ``AbstractRule`` that:

1. Is decorated with ``@registry.register`` for auto-discovery.
2. Declares class-level metadata: ``name``, ``category``, ``severity``, and optionally ``context``.
3. Implements ``validate(asset_path) -> ValidationResult``.

```python
from gtvfx.runtime import HostType
from .base import AbstractRule, Severity, ValidationResult
from ..registry import registry


@registry.register
class MyNewRule(AbstractRule):
    """One-line summary shown in --list-rules output.

    Longer description if needed.  Keep docstrings concise — they are
    displayed in CLI help and HTML reports.

    """

    name = "my_new_rule"
    category = "my_category"
    severity = Severity.ERROR
    context = HostType.UNREAL  # Omit for cross-host rules

    def validate(self, asset_path: str) -> ValidationResult:
        ...
```

## Step 1: Declare Rule Metadata

| Attribute | Type | Required | Description |
|---|---|---|---|
| ``name`` | ``str`` | Yes | Unique snake_case identifier (e.g. ``"texture_dimension"``). Must match across your module and any config references. |
| ``category`` | ``str`` | Yes | Logical grouping (e.g. ``"texture"``, ``"naming"``, ``"filesystem"``). Used for filtering and report organization. |
| ``severity`` | ``Severity`` | Yes | ``Severity.ERROR``, ``Severity.WARNING``, or ``Severity.INFO``. Determines pass/fail behavior and reporting color. |
| ``context`` | ``HostType \| tuple[HostType, ...] \| None`` | No | Host(s) this rule applies to. Omit for cross-host rules. Use a tuple for multi-host support (e.g. ``(HostType.UNREAL, HostType.KRITA)``). |
| ``description`` | ``str`` | No | Human-readable summary shown in the UI and reports. |
| ``documentation_url`` | ``str`` | No | Link to detailed docs; rendered as a clickable link in the UI. |
| ``options`` | ``list[RuleOption]`` | No | Configurable parameters; the UI renders an editor per option. |
| ``fix()`` | method | No | Override to provide an auto-fix. See [Step 4b](#step-4b-provide-an-auto-fix-optional). |

## Step 2: Implement the validate() Method

The ``validate()`` method receives an asset path and must return a ``ValidationResult``.

### Basic Pattern

```python
def validate(self, asset_path: str) -> ValidationResult:
    """Validate that textures use BC7 compression.

    Args:
        asset_path: Filesystem or content-browser path of the asset.

    Returns:
        A ValidationResult indicating pass/fail/skip.

    """
    meta = self._validation_context.collect(asset_path)
    if meta is None:
        return self._makeSkipped(
            asset_path, "Texture metadata unavailable"
        )

    compression = meta.properties.get("compression")
    if compression == "BC7":
        return ValidationResult(
            asset_path=asset_path,
            rule_name=self.name,
            category=self.category,
            severity=self.severity,
            message=f"Texture uses {compression} compression.",
            passed=True,
        )

    return self._makeFailure(
        asset_path=asset_path,
        message=f"Texture uses '{compression}' compression; BC7 required.",
        fix_hint="Re-export the texture with BC7 compression in your DCC tool.",
    )
```

### Using Helper Methods

``AbstractRule`` provides two convenience methods:

- ``_makeSkipped(asset_path, reason)`` — returns a skipped result.
- ``_makeFailure(asset_path, message, fix_hint="")`` — returns a failed result with the rule's declared severity.

For passing results, construct ``ValidationResult`` directly (there is no helper since passes are straightforward).

### Accessing Asset Metadata

Rules access host-specific asset metadata through ``self._validation_context.collect(asset_path)``. The context returns an ``AssetMetadata`` object (or ``None`` if the metadata is unavailable):

```python
meta = self._validation_context.collect(asset_path)
if meta is None:
    return self._makeSkipped(asset_path, "No metadata available")

# Access properties via the .properties dict
width = meta.properties.get("width")
height = meta.properties.get("height")
asset_class = meta.properties.get("asset_class", "")
```

The ``AssetMetadata`` object provides:

| Attribute | Type | Description |
|---|---|---|
| ``name`` | ``str`` | Asset name without extension (e.g. ``"SM_Player"``) |
| ``extension`` | ``str`` | File extension including the dot (e.g. ``".uasset"``) |
| ``properties`` | ``dict[str, Any]`` | Host-specific key-value metadata |

## Step 3: Handle Edge Cases

### Graceful Degradation

Always check for ``None`` metadata and skip gracefully. Never let a rule crash the entire validation run:

```python
meta = self._validation_context.collect(asset_path)
if meta is None:
    return self._makeSkipped(asset_path, "Metadata unavailable")
```

### Exception Safety

The runner wraps each rule's ``validate()`` in a try/except. If your rule raises an unexpected exception, the runner catches it and produces a failure result with the traceback logged. However, you should still handle known error conditions explicitly:

```python
try:
    # Host-specific API call that might fail
    asset = load_asset(asset_path)
except FileNotFoundError:
    return self._makeSkipped(asset_path, "Asset file not found")
except PermissionError:
    return self._makeFailure(
        asset_path, "Permission denied reading asset",
        fix_hint="Check file permissions and try again.",
    )
```

## Step 4: Add Configuration Support (Optional)

If your rule needs tunable parameters, add them to ``config.py``:

1. Add the key to ``DEFAULTS`` with a sensible default.
2. Add the key to ``CONFIG_SCHEMA`` with its expected type.
3. Access via ``self.config.get("my_key")`` in your rule.

```python
# In config.py
DEFAULTS = {
    ...
    "max_texture_dimensions": [4096, 4096],
}

CONFIG_SCHEMA = {
    ...
    "max_texture_dimensions": list,
}

# In your rule
def validate(self, asset_path: str) -> ValidationResult:
    max_dims = self.config.get("max_texture_dimensions", [4096, 4096])
    if width > max_dims[0] or height > max_dims[1]:
        return self._makeFailure(...)
```

### Enabling / Disabling a Rule

Every rule can be switched off through config using the ``require_{name}``
convention — e.g. setting ``"require_my_rule": false`` in the JSON config file
disables the rule named ``my_rule`` without touching rule code. A rule may
override the default key by setting the ``enabled_config_key`` class attribute.
``AbstractRule.isEnabled()`` combines this flag with the host-context match.

## Step 4b: Provide an Auto-Fix (Optional)

If your rule can self-repair a failure, override ``fix()``. The UI and CLI
use this to offer a one-click fix with a dry-run preview before applying.

```python
from .base import FixResult

@registry.register
class MyFixableRule(AbstractRule):
    name = "my_fixable_rule"
    category = "naming"
    severity = Severity.ERROR
    context = HostType.STANDALONE
    description = "Checks X. Auto-fix renames the asset to satisfy X."

    def validate(self, asset_path: str) -> ValidationResult:
        ...  # return self._makeFailure(..., items=[FailureItem(...)])

    def fix(self, asset_path: str, dry_run: bool = True) -> FixResult:
        """Preview (dry_run=True) or apply (dry_run=False) the fix.

        Args:
            asset_path: Path of the asset to fix.
            dry_run: When True, report changes without mutating.

        Returns:
            A FixResult describing the outcome and reversibility.

        """
        if dry_run:
            return FixResult(
                success=True,
                mode="dry-run",
                message="Would rename 'a' to 'b'.",
                changes=["Rename a to b"],
                reversible=True,
                undo_hint="Rename 'b' back to 'a'.",
            )
        # ... perform the mutation ...
        return FixResult(
            success=True,
            mode="apply",
            message="Renamed 'a' to 'b'.",
            changes=["Rename a to b"],
            reversible=True,
            undo_hint="Rename 'b' back to 'a'.",
        )
```

Rules that do **not** override ``fix()`` automatically report
``fix_available == False`` and the UI greys out the fix button. No extra
bookkeeping is required.

### Structured Failure Items

Instead of a single opaque message, report the specific checks that failed
using :class:`FailureItem`. The UI renders these as a table (Check / Actual /
Expected / Detail):

```python
from .base import FailureItem

return self._makeFailure(
    asset_path,
    message="File 'rock.fbx' must start with prefix 'SM_'.",
    fix_hint="Rename to 'SM_rock.fbx'.",
    items=[
        FailureItem(
            label="Filename prefix",
            actual="rock",
            expected="starts with 'SM_'",
            detail="extension '.fbx' requires prefix 'SM_'",
        )
    ],
)
```

### Declaring Options

Declare the rule's configurable parameters as :class:`RuleOption` so the UI
can render the correct editor widget (spinbox, combobox, checkbox) per
option:

```python
from .base import RuleOption

options = [
    RuleOption(
        key="max_file_size_mb",
        label="Max file size (MB)",
        type=int,
        default=50,
        min_value=1,
        max_value=1024,
        step=1,
        description="Assets larger than this fail the rule.",
    ),
]
```

## Step 5: Write Tests

Place tests in ``py/gtvfx/validator/rules/tests/`` alongside existing test files. Use ``_FakeMetadataContext`` for unit tests that don't require a real host:

```python
import unittest
from unittest.mock import patch
from gtvfx.runtime import HostType
from gtvfx.validator.config import Config
from .base import ValidationResult


class _FakeMetadataContext:
    """Minimal context mock for unit tests."""
    
    def collect(self, path):
        return None  # Override in individual tests as needed


class TestMyNewRule(unittest.TestCase):
    def setUp(self) -> None:
        self.config = Config()
        self.context = _FakeMetadataContext()

    @patch("gtvfx.runtime.RuntimeDetector.getCurrentHost", return_value=HostType.UNREAL)
    def test_skips_without_metadata(self, mock_host):
        from .my_module import MyNewRule
        rule = MyNewRule(self.config, validation_context=self.context)
        result = rule.validate("/Game/MyAsset.uasset")
        self.assertTrue(result.skipped)

    @patch("gtvfx.runtime.RuntimeDetector.getCurrentHost", return_value=HostType.UNREAL)
    def test_passes_valid_asset(self, mock_host):
        from .my_module import MyNewRule
        
        class _GoodContext(_FakeMetadataContext):
            def collect(self, path):
                meta = AssetMetadata(name="SM_Test", extension=".uasset")
                meta.properties["compression"] = "BC7"
                return meta
        
        rule = MyNewRule(self.config, validation_context=_GoodContext())
        result = rule.validate("/Game/SM_Test.uasset")
        self.assertTrue(result.passed)
```

## Step 6: Verify Your Rule

### List Rules

Confirm your rule appears in the registry:

```bash
en validate --list-rules | grep my_new_rule
```

### Run Against Sample Assets

```bash
en validate --directory /Game/ --format console
```

### Run Tests

```bash
en python -m pytest py/gtvfx/validator/rules/tests/test_my_module.py -v
```

> **Important**: Always run Python via ``en python`` (envoy dispatch). This ensures the correct environment is concatenated, providing access to ``gtvfx.runtime``, ``gtvfx.krita``, and other bundle dependencies. Running bare ``python`` will fail with import errors.

## Common Pitfalls

### Forgetting the Registry Decorator

Rules must be decorated with ``@registry.register``. Without it, auto-discovery won't find them:

```python
# BAD — rule won't be discovered
class MyRule(AbstractRule):
    ...

# GOOD — registered for auto-discovery
@registry.register
class MyRule(AbstractRule):
    ...
```

### Shadowing the Context Attribute

Never assign to ``self.context`` in ``__init__``. The runner injects the ``ValidationContext`` into ``self._validation_context``. Assigning to ``self.context`` would shadow the class-level ``HostType`` attribute and break context filtering:

```python
# BAD — shadows class attribute, breaks isEnabled()
def __init__(self, config, validation_context=None):
    super().__init__(config)
    self.context = validation_context  # WRONG!

# GOOD — uses underscore-prefixed instance attribute
def __init__(self, config, validation_context=None):
    super().__init__(config)
    self._validation_context = validation_context or FilesystemContext()
```

### Using Bare Python Instead of Envoy

Always dispatch through envoy:

```bash
# GOOD
en python -m pytest py/gtvfx/validator/rules/tests/

# BAD — will fail with import errors
python -m pytest py/gtvfx/validator/rules/tests/
```

## Example: Complete Rule

Here is a complete, production-ready rule:

```python
"""Texture dimension validation rules."""

from __future__ import annotations

from typing import TYPE_CHECKING

from gtvfx.runtime import HostType
from .base import AbstractRule, Severity, ValidationResult
from ..registry import registry

if TYPE_CHECKING:
    from ..config import Config


@registry.register
class TextureDimensionRule(AbstractRule):
    """Check that texture dimensions do not exceed configured maximums.

    Reads ``width`` and ``height`` from the validation context metadata.
    Skips gracefully when metadata is unavailable (e.g. outside Unreal).

    """

    name = "texture_dimension"
    category = "texture"
    severity = Severity.ERROR
    context = HostType.UNREAL

    def __init__(self, config: "Config", validation_context=None) -> None:
        super().__init__(config)
        self._validation_context = validation_context or FilesystemContext()

    def validate(self, asset_path: str) -> ValidationResult:
        """Validate texture dimensions against configured maximums.

        Args:
            asset_path: Path of the texture asset to check.

        Returns:
            A ValidationResult indicating pass, fail, or skip.

        """
        meta = self._validation_context.collect(asset_path)
        if meta is None:
            return self._makeSkipped(
                asset_path,
                "Texture dimension validation requires width/height metadata "
                "not provided by the current context.",
            )

        max_dim = self.config.get("max_texture_dimension", 4096)
        width = meta.properties.get("width", 0)
        height = meta.properties.get("height", 0)

        if width <= max_dim and height <= max_dim:
            return ValidationResult(
                asset_path=asset_path,
                rule_name=self.name,
                category=self.category,
                severity=self.severity,
                message=f"Texture dimensions {width}x{height} are within limit of {max_dim}.",
                passed=True,
            )

        return self._makeFailure(
            asset_path=asset_path,
            message=(
                f"Texture dimension {width}x{height} exceeds maximum of "
                f"{max_dim}x{max_dim}."
            ),
            fix_hint=f"Resize texture to {max_dim}x{max_dim} or increase "
                     f"max_texture_dimension in config.",
        )
```

## Next Steps

- Review the [context-aware rules](context-aware-rules.md) documentation for details on host filtering.
- Explore existing rules in ``py/gtvfx/validator/rules/`` for reference implementations.
- Check the [reporting formatters](https://gtvfx-contrib.github.io/gt-validation/reference/gtvfx.validator.reporting/) documentation to understand how your rule's output appears in reports.
