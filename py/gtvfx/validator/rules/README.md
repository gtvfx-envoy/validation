# Context-Aware Validation Rules

## Overview

The validation framework supports context-aware rules that automatically filter based on the current runtime environment (Unreal, Maya, Max, Houdini, Blender, Krita, or Standalone). Rules read all asset data through the **context abstraction** (`ValidationContext` / `AssetMetadata`) — they never import host SDKs directly.

`ValidationContext.collect()` accepts a filesystem path string (the legacy contract) or a general `AssetRef(kind, identifier)` for host-scene assets. Identifiers must be persistent across sessions — names and paths, never per-session handles (e.g. 3ds Max anim handles). Kinds a context cannot resolve raise `ValueError`.

Current per-host kind support:

| Context | FILE | NODE | MATERIAL | ANIMATION | TEXTURE |
|---|---|---|---|---|---|
| Max | ✓ | ✓ (`mxs.getNodeByName`) | — | — | — |
| Maya | ✓ | ✓ (`cmds.nodeType`) | ✓ (materials are scene nodes) | — | — |
| Houdini | ✓ | ✓ (`hou.node`) | ✓ (materials live at HIP paths) | — | — |
| Blender | ✓ | ✓ (`bpy.data.objects`) | ✓ (`bpy.data.materials`) | ✓ (`bpy.data.actions`) | — |
| Krita | ✓ | — | — | — | — |
| Unreal | ✓ | — | — | — | — |
| Filesystem | ✓ | — | — | — | — |

3ds Max deliberately leaves MATERIAL unresolved: MAXScript material libraries support name indexing, but which library (or whether scene materials) a name refers to is ambiguous. TEXTURE semantics vary too widely across hosts to standardise yet.

`AssetMetadata.name` is always the **stem** for FILE references (basename without extension, matching `rules/naming.py`) and the identifier itself for scene-graph references.

## Key Changes

### 1. Context-Aware Rules

Rules declare a `context` class attribute that specifies which host type(s) they support. The framework filters them at instantiation time via the shared host-filter implementation in `gtvfx.validator.host_filter`:

```python
from gtvfx.runtime import HostType
from .base import AbstractRule, Severity
from ..registry import registry


@registry.register
class MyRule(AbstractRule):
    name = "my_rule"
    category = "my_category"
    severity = Severity.ERROR
    context = HostType.UNREAL  # only runs inside Unreal; None = any host

    def validate(self, asset_path: str) -> ValidationResult:
        # Read asset data through the context abstraction — never
        # `import unreal` here.
        meta = (
            self._validation_context.collect(asset_path)
            if self._validation_context is not None
            else None
        )
        if meta is None:
            return self._makeSkipped(asset_path, "No metadata available")
        ...
```

`AbstractRule.__init__` has the signature `(config, validation_context=None)` — the runner injects both. Do **not** override `__init__` just to accept a context; the base class stores the validation context for you.

### 2. The Metadata-Key Contract

Contexts populate `AssetMetadata.properties` using the canonical keys in `gtvfx.validator.metadata_keys` (`WIDTH`, `HEIGHT`, `LOD_COUNT`, `BONE_COUNT`, `MIP_COUNT`, `BLEND_MODE`, `ANIM_LENGTH`, `NUM_FRAMES`, `EMITTER_COUNT`, ...). Rules must read these constants rather than raw strings so keys cannot drift between contexts:

```python
from ..metadata_keys import LOD_COUNT

lod_count = meta.get_int(LOD_COUNT, 0)
```

`AssetMetadata` provides typed convenience accessors (`meta.get_int(key, default)`, `meta.has(key)`) plus the raw `properties` dict and `asset_class`.

### 3. Registry Filtering

The registry automatically filters rules based on the current host:

```python
# Get all rules for the current host
rules = registry.getRulesWithContext()

# Get all rules (no host filter)
all_rules = registry.getRules()
```

### 4. Enabling / Disabling Rules

Each rule can be switched off through config using the `require_{name}` convention (e.g. `require_lod_count: false`). A rule may override the key via the `enabled_config_key` class attribute. `AbstractRule.isEnabled()` returns `False` when the config flag is off or the current host does not match the rule's declared `context`.

## HostType Enum

The `HostType` enum (from `gtvfx.runtime`) defines all supported host types:

- `HostType.STANDALONE` - Standalone Python
- `HostType.UNREAL` - Unreal Engine
- `HostType.MAYA` - Autodesk Maya
- `HostType.MAX` - Autodesk 3ds Max
- `HostType.HOUDINI` - SideFX Houdini
- `HostType.BLENDER` - Blender
- `HostType.KRITA` - Krita

## Writing a New Rule

1. Subclass `AbstractRule`, set `name`, `category`, `severity`, `context`, `description`.
2. Implement `validate(self, asset_path) -> ValidationResult`.
3. Read asset data only through `self._validation_context.collect(asset_path)` and the metadata-key constants — **never `import unreal` (or any host SDK) in a rule module**.
4. Return `self._makeResult(...)` / `self._makeSkipped(...)` so results are correctly structured.
5. Decorate with `@registry.register` (or let discovery find it).
6. Add options via the `options: list[RuleOption]` class attribute so the UI can render editors.

## Testing

Tests should populate a fake metadata context and patch the host:

```python
from unittest.mock import patch
from gtvfx.runtime import HostType


class TestMyRule(unittest.TestCase):
    def setUp(self) -> None:
        # Patch where the symbol lives, not where it is imported from.
        self._host_patcher = patch("gtvfx.runtime.getCurrentHost", return_value=HostType.UNREAL)
        self._host_patcher.start()

    def tearDown(self) -> None:
        self._host_patcher.stop()
```

Use `_FakeMetadataContext` (see existing rule tests) to feed populated metadata into rules and assert they **validate** rather than skip.

## Migration Checklist (legacy rules)

- [ ] Add the `context` class attribute
- [ ] Remove every `import unreal` / deferred host import from the rule module
- [ ] Replace direct engine API calls with `self._validation_context.collect(asset_path)` + metadata-key constants
- [ ] Return skipped results (not exceptions) when metadata is unavailable
- [ ] Update tests to patch `gtvfx.runtime.getCurrentHost` and assert real validation behaviour

## Troubleshooting

### Rule Not Running

1. Does the rule declare a `context` matching the current host? (`None` = any host.)
2. Is `require_{name}` set to `False` in config?
3. Is the rule's category filtered out (`--category`)?

### Rule Always Skips

The rule's metadata keys are missing from `AssetMetadata.properties` — check that the active context populates them (see `gtvfx.validator.metadata_keys`).