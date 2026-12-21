"""Canonical metadata property keys for cross-context agreement.

Context implementations (UnrealContext, FilesystemContext, etc.) populate
``AssetMetadata.properties`` using these keys so that rules can read them
without string drift.  All keys are strings; values are typed as documented.

Example::

    from gtvfx.validator.metadata_keys import WIDTH, HEIGHT

    width = meta.properties.get(WIDTH, 0)
    height = meta.properties.get(HEIGHT, 0)

"""

from __future__ import annotations

# ── Texture ────────────────────────────────────────────────────────────────
WIDTH: str = "width"
HEIGHT: str = "height"
MIP_COUNT: str = "mip_count"
COMPRESSION_SETTINGS: str = "compression_settings"
BLEND_MODE: str = "blend_mode"
LOD_SCREEN_SIZES: str = "lod_screen_sizes"

# ── Texture ────────────────────────────────────────────────────────────────
# (Width/Height/MipCount defined above under Texture section.)

# ── Mesh (StaticMesh, SkeletalMesh) ───────────────────────────────────────
LOD_COUNT: str = "lod_count"
BONE_COUNT: str = "bone_count"
MATERIAL_SLOT_COUNT: str = "material_slot_count"

# ── Material ─────────────────────────────────────────────────────────────────
# Number of material dependencies a Material asset references (Material-only).
MATERIAL_DEPENDENCY_COUNT: str = "material_dependency_count"

# ── Bounding Box / Spatial ─────────────────────────────────────────────────
BOUNDS_EXTENT_X: str = "bounds_extent_x"
BOUNDS_EXTENT_Y: str = "bounds_extent_y"
BOUNDS_EXTENT_Z: str = "bounds_extent_z"
ORIGIN_X: str = "origin_x"
ORIGIN_Y: str = "origin_y"
ORIGIN_Z: str = "origin_z"

# ── Collision ──────────────────────────────────────────────────────────────
COLLISION_PROFILE_COMPLEXITY: str = "collision_profile_complexity"
LOD_SCALES: str = "lod_scales"

# ── Animation ──────────────────────────────────────────────────────────────
ANIM_LENGTH: str = "anim_length"
NUM_FRAMES: str = "num_frames"

# ── Niagara ────────────────────────────────────────────────────────────────
EMITTER_COUNT: str = "emitter_count"
FIXED_BOUNDS: str = "fixed_bounds"
SPAWN_RATE: str = "spawn_rate"
USES_GPU_SIMULATION: str = "uses_gpu_simulation"

__all__ = [
    "WIDTH",
    "HEIGHT",
    "MIP_COUNT",
    "COMPRESSION_SETTINGS",
    "BLEND_MODE",
    "LOD_SCREEN_SIZES",
    "LOD_COUNT",
    "BONE_COUNT",
    "MATERIAL_SLOT_COUNT",
    "MATERIAL_DEPENDENCY_COUNT",
    "BOUNDS_EXTENT_X",
    "BOUNDS_EXTENT_Y",
    "BOUNDS_EXTENT_Z",
    "ORIGIN_X",
    "ORIGIN_Y",
    "ORIGIN_Z",
    "COLLISION_PROFILE_COMPLEXITY",
    "LOD_SCALES",
    "ANIM_LENGTH",
    "NUM_FRAMES",
    "EMITTER_COUNT",
    "FIXED_BOUNDS",
    "SPAWN_RATE",
    "USES_GPU_SIMULATION",
]
