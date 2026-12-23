"""Tests for the general asset-reference abstraction (:class:`AssetRef`).

Covers the cross-host collection contract: legacy ``str`` paths still
work, :attr:`AssetKind.FILE` references resolve through every context
(and normalise ``meta.name`` to the file *stem*), scene-graph kinds
resolve with host-specific logic (:attr:`AssetKind.NODE` everywhere with
a host API, :attr:`AssetKind.MATERIAL` for Maya/Houdini/Blender,
:attr:`AssetKind.ANIMATION` for Blender) via fake host modules injected
into ``sys.modules``, and unresolvable kinds fail loudly with
:exc:`ValueError`.
"""

from __future__ import annotations

import sys
import types
import unittest

from gtvfx.validator.context.base import AssetKind, AssetRef, asAssetRef
from gtvfx.validator.context.blender import BlenderContext
from gtvfx.validator.context.filesystem import FilesystemContext
from gtvfx.validator.context.houdini import HoudiniContext
from gtvfx.validator.context.krita import KritaContext
from gtvfx.validator.context.max import MaxContext
from gtvfx.validator.context.maya import MayaContext


class TestAsAssetRef(unittest.TestCase):
    """Normalisation of legacy string paths into AssetRef."""

    def testStringBecomesFileRef(self) -> None:
        """A bare filesystem path string normalises to a FILE reference."""
        ref = asAssetRef("/assets/hero.ma")
        self.assertEqual(ref, AssetRef(AssetKind.FILE, "/assets/hero.ma"))

    def testAssetRefPassesThrough(self) -> None:
        """An AssetRef is returned unchanged."""
        ref = AssetRef(AssetKind.NODE, "pCube1")
        self.assertIs(asAssetRef(ref), ref)

    def testAssetRefIsFrozen(self) -> None:
        """AssetRef is immutable, so it is safe as a dict key."""
        ref = AssetRef(AssetKind.NODE, "pCube1")
        with self.assertRaises(AttributeError):
            ref.kind = AssetKind.FILE  # type: ignore[misc]


class TestFileKind(unittest.TestCase):
    """FILE references keep the legacy behaviour on every context."""

    def testFilesystemContextCollectsStrPath(self) -> None:
        """Legacy str paths still collect filesystem metadata."""
        meta = FilesystemContext().collect("/tmp/hero.ma")
        self.assertEqual(meta.path, "/tmp/hero.ma")
        self.assertEqual(meta.name, "hero")
        self.assertEqual(meta.extension, ".ma")

    def testFilesystemContextRejectsNodeRef(self) -> None:
        """There is no scene graph to inspect, so NODE refs fail loudly."""
        with self.assertRaises(ValueError):
            FilesystemContext().collect(AssetRef(AssetKind.NODE, "hero"))


class _FakeNode:
    """Stand-in for a host scene node (Houdini-style ``type().name()``)."""

    def __init__(self, type_name: str) -> None:
        """Store the type name the fake host reports."""
        self._type_name = type_name

    def type(self) -> _FakeNode:
        """Return self so ``node.type().name()`` chains work."""
        return self

    def name(self) -> str:
        """Return the fake node's type name."""
        return self._type_name


class _FakeMaxNode:
    """Stand-in for a pymxs node: ``name`` is a plain string property."""

    def __init__(self, node_name: str) -> None:
        """Store the scene node name, like the real ``name`` property."""
        self.name = node_name


class _FakeMaxRuntime:
    """Stand-in for ``pymxs.runtime``."""

    def __init__(self) -> None:
        """Seed the fake scene with one named node."""
        self.nodes = [_FakeMaxNode("Sphere001")]

    def getNodeByName(self, name: str, all: bool = False):  # noqa: A002, N802 - pymxs API
        """Mimic MAXScript's case-insensitive name lookup.

        With ``all=True`` returns every match (an empty list when none);
        the default single-match form returns the first, like the real API.
        """
        matches = [n for n in self.nodes if n.name.upper() == name.upper()]
        if all:
            return matches
        return matches[0] if matches else None

    def classOf(self, node: object) -> str:
        """Return a stringified class name, like the real marshalling."""
        return "<GeometryClass<Teapot>>"


class TestMaxNodeCollection(unittest.TestCase):
    """MaxContext NODE references resolve via mxs.getNodeByName."""

    def setUp(self) -> None:
        """Inject fake pymxs modules."""
        self.runtime = _FakeMaxRuntime()
        fake_pymxs = types.ModuleType("pymxs")
        fake_pymxs.runtime = self.runtime  # type: ignore[attr-defined]
        sys.modules["pymxs"] = fake_pymxs
        sys.modules["pymxs.runtime"] = self.runtime
        self.addCleanup(self._restore)

    def _restore(self) -> None:
        """Remove the fake pymxs modules after the test."""
        sys.modules.pop("pymxs", None)
        sys.modules.pop("pymxs.runtime", None)

    def testNodeRefCollectsClass(self) -> None:
        """A NODE ref resolves the node and reports its MAXScript class."""
        ctx = MaxContext()
        self.assertTrue(ctx.isAvailable())
        meta = ctx.collect(AssetRef(AssetKind.NODE, "Sphere001"))
        self.assertEqual(meta.name, "Sphere001")
        self.assertEqual(meta.asset_class, "<GeometryClass<Teapot>>")

    def testMissingNodeRaises(self) -> None:
        """A NODE ref for an unknown node fails loudly."""
        ctx = MaxContext()
        with self.assertRaises(ValueError):
            ctx.collect(AssetRef(AssetKind.NODE, "NoSuchNode"))

    def testUnsupportedKindRaises(self) -> None:
        """Kinds Max cannot resolve raise ValueError."""
        ctx = MaxContext()
        with self.assertRaises(ValueError):
            ctx.collect(AssetRef(AssetKind.MATERIAL, "foo"))


class TestMaxNodeNameAmbiguity(unittest.TestCase):
    """Duplicate or case-variant node names are rejected, not guessed."""

    def setUp(self) -> None:
        """Inject a fake pymxs runtime with a duplicated node name."""
        self.runtime = _FakeMaxRuntime()
        self.runtime.nodes = [_FakeMaxNode("Sphere001"), _FakeMaxNode("Sphere001")]
        fake_pymxs = types.ModuleType("pymxs")
        fake_pymxs.runtime = self.runtime  # type: ignore[attr-defined]
        sys.modules["pymxs"] = fake_pymxs
        sys.modules["pymxs.runtime"] = self.runtime
        self.addCleanup(self._restore)

    def _restore(self) -> None:
        """Remove the fake pymxs modules after the test."""
        sys.modules.pop("pymxs", None)
        sys.modules.pop("pymxs.runtime", None)

    def testDuplicateNamesRaise(self) -> None:
        """A name matching several nodes fails loudly."""
        ctx = MaxContext()
        with self.assertRaises(ValueError) as raised:
            ctx.collect(AssetRef(AssetKind.NODE, "Sphere001"))
        self.assertIn("ambiguous", str(raised.exception))

    def testCaseVariantNameRaises(self) -> None:
        """MAXScript's case-insensitive lookup must not resolve near-miss names."""
        ctx = MaxContext()
        with self.assertRaises(ValueError):
            ctx.collect(AssetRef(AssetKind.NODE, "sphere001"))


class TestMayaNodeCollection(unittest.TestCase):
    """MayaContext NODE references resolve via maya.cmds.nodeType."""

    def setUp(self) -> None:
        """Inject fake maya modules."""
        # Maya materials are ordinary scene nodes, so the same nodeType
        # lookup resolves MATERIAL references.
        self.node_types = {"pCube1": "transform", "lambert2": "lambert"}
        fake_maya = types.ModuleType("maya")
        fake_cmds = types.ModuleType("maya.cmds")
        fake_cmds.nodeType = self._fake_node_type  # type: ignore[attr-defined]
        fake_maya.cmds = fake_cmds  # type: ignore[attr-defined]
        sys.modules["maya"] = fake_maya
        sys.modules["maya.cmds"] = fake_cmds
        self.addCleanup(self._restore)

    def _fake_node_type(self, node_name: str, fully_qualified_name: bool = False) -> str:
        """Return the fake node type, like real cmds.nodeType."""
        if node_name not in self.node_types:
            # Real cmds.nodeType() raises RuntimeError for missing nodes.
            raise RuntimeError(f"No object matching '{node_name}' found.")
        return self.node_types[node_name]

    def _restore(self) -> None:
        """Remove the fake maya modules after the test."""
        sys.modules.pop("maya", None)
        sys.modules.pop("maya.cmds", None)

    def testNodeRefCollectsType(self) -> None:
        """A NODE ref resolves the node type by name."""
        ctx = MayaContext()
        meta = ctx.collect(AssetRef(AssetKind.NODE, "pCube1"))
        self.assertEqual(meta.asset_class, "transform")

    def testMissingNodeRaises(self) -> None:
        """A NODE ref for an unknown node fails loudly."""
        ctx = MayaContext()
        with self.assertRaises(ValueError):
            ctx.collect(AssetRef(AssetKind.NODE, "nope"))

    def testMaterialRefResolvesViaNodeType(self) -> None:
        """A MATERIAL ref resolves through the same node lookup."""
        ctx = MayaContext()
        meta = ctx.collect(AssetRef(AssetKind.MATERIAL, "lambert2"))
        self.assertEqual(meta.name, "lambert2")
        self.assertEqual(meta.asset_class, "lambert")


class TestHoudiniNodeCollection(unittest.TestCase):
    """HoudiniContext NODE references resolve via hou.node."""

    def setUp(self) -> None:
        """Inject a fake hou module."""
        # Houdini materials are scene nodes at HIP paths (e.g. "/mat"),
        # so hou.node resolves MATERIAL references like NODE references.
        self.nodes = {"/obj/geo1": _FakeNode("geo"), "/mat/mat1": _FakeNode("mat")}
        fake_hou = types.ModuleType("hou")
        fake_hou.node = self._fake_node  # type: ignore[attr-defined]
        sys.modules["hou"] = fake_hou
        self.addCleanup(self._restore)

    def _fake_node(self, path: str):
        """Return the fake node for a HIP path, or ``None``."""
        return self.nodes.get(path)

    def _restore(self) -> None:
        """Remove the fake hou module after the test."""
        sys.modules.pop("hou", None)

    def testNodeRefCollectsType(self) -> None:
        """A NODE ref resolves the node type by HIP path."""
        ctx = HoudiniContext()
        meta = ctx.collect(AssetRef(AssetKind.NODE, "/obj/geo1"))
        self.assertEqual(meta.asset_class, "geo")

    def testMissingNodeRaises(self) -> None:
        """A NODE ref for an unknown HIP path fails loudly."""
        ctx = HoudiniContext()
        with self.assertRaises(ValueError):
            ctx.collect(AssetRef(AssetKind.NODE, "/obj/nope"))

    def testMaterialRefResolvesViaHipPath(self) -> None:
        """A MATERIAL ref resolves through the same hou.node lookup."""
        ctx = HoudiniContext()
        meta = ctx.collect(AssetRef(AssetKind.MATERIAL, "/mat/mat1"))
        self.assertEqual(meta.name, "/mat/mat1")
        self.assertEqual(meta.asset_class, "mat")


class TestBlenderNodeCollection(unittest.TestCase):
    """BlenderContext scene-graph kinds resolve via bpy.data collections."""

    def setUp(self) -> None:
        """Inject a fake bpy module."""
        fake_bpy = types.ModuleType("bpy")
        # Blender objects expose ``type`` as a string attribute (e.g. "MESH"),
        # unlike Houdini nodes where ``type()`` is a callable. bpy.data
        # collections are searched by iterating datablocks and comparing
        # ``name`` — mirror that shape in the fakes.
        fake_objects = [types.SimpleNamespace(name="Cube", type="MESH")]
        # Material and action datablocks expose no single type string.
        fake_materials = [types.SimpleNamespace(name="mat1")]
        fake_actions = [types.SimpleNamespace(name="action1")]
        fake_bpy.data = types.SimpleNamespace(
            objects=fake_objects, materials=fake_materials, actions=fake_actions
        )  # type: ignore[attr-defined]
        sys.modules["bpy"] = fake_bpy
        self.addCleanup(self._restore)

    def _restore(self) -> None:
        """Remove the fake bpy module after the test."""
        sys.modules.pop("bpy", None)

    def testNodeRefCollectsType(self) -> None:
        """A NODE ref resolves the object type by name."""
        ctx = BlenderContext()
        meta = ctx.collect(AssetRef(AssetKind.NODE, "Cube"))
        self.assertEqual(meta.asset_class, "MESH")

    def testMissingObjectRaises(self) -> None:
        """A NODE ref for an unknown object fails loudly."""
        ctx = BlenderContext()
        with self.assertRaises(ValueError):
            ctx.collect(AssetRef(AssetKind.NODE, "Nope"))

    def testMaterialRefResolves(self) -> None:
        """A MATERIAL ref resolves through bpy.data.materials."""
        ctx = BlenderContext()
        meta = ctx.collect(AssetRef(AssetKind.MATERIAL, "mat1"))
        self.assertEqual(meta.name, "mat1")
        self.assertEqual(meta.asset_class, "")

    def testAnimationRefResolves(self) -> None:
        """An ANIMATION ref resolves through bpy.data.actions."""
        ctx = BlenderContext()
        meta = ctx.collect(AssetRef(AssetKind.ANIMATION, "action1"))
        self.assertEqual(meta.name, "action1")
        self.assertEqual(meta.asset_class, "")

    def testMissingMaterialRaises(self) -> None:
        """A MATERIAL ref for an unknown datablock fails loudly."""
        ctx = BlenderContext()
        with self.assertRaises(ValueError):
            ctx.collect(AssetRef(AssetKind.MATERIAL, "nope"))

    def testTextureKindRaises(self) -> None:
        """TEXTURE refs are unresolvable in Blender, so they fail loudly."""
        ctx = BlenderContext()
        with self.assertRaises(ValueError):
            ctx.collect(AssetRef(AssetKind.TEXTURE, "tex1"))


class TestBlenderAmbiguousDatablock(unittest.TestCase):
    """Datablock names duplicated across linked libraries are rejected."""

    def setUp(self) -> None:
        """Inject a fake bpy module with a duplicated name."""
        fake_bpy = types.ModuleType("bpy")
        fake_objects = [
            types.SimpleNamespace(name="Cube", type="MESH"),
            types.SimpleNamespace(name="Cube", type="MESH"),
        ]
        fake_bpy.data = types.SimpleNamespace(objects=fake_objects)  # type: ignore[attr-defined]
        sys.modules["bpy"] = fake_bpy
        self.addCleanup(lambda: sys.modules.pop("bpy", None))

    def testAmbiguousNameRaises(self) -> None:
        """A name matching multiple datablocks fails loudly."""
        ctx = BlenderContext()
        with self.assertRaises(ValueError) as raised:
            ctx.collect(AssetRef(AssetKind.NODE, "Cube"))
        self.assertIn("ambiguous", str(raised.exception))


class TestLegacyKeywordContract(unittest.TestCase):
    """Legacy ``collect(asset_path=...)`` keyword calls still work."""

    def testKeywordCallAcceptedByAllContexts(self) -> None:
        """The abstract contract keeps ``asset_path`` as the parameter name."""
        contexts = (
            FilesystemContext(),
            MaxContext(),
            MayaContext(),
            HoudiniContext(),
            BlenderContext(),
            KritaContext(),
        )
        for ctx in contexts:
            with self.subTest(context=type(ctx).__name__):
                meta = ctx.collect(asset_path="/assets/hero.ma")
                self.assertEqual(meta.path, "/assets/hero.ma")


class TestFileStemConsistency(unittest.TestCase):
    """FILE references normalise ``meta.name`` to the file stem everywhere.

    ``rules/naming.py`` treats ``meta.name`` as a stem (no extension), so
    every context must honour that contract — not the full basename.

    """

    def testAllContextsReportStemNames(self) -> None:
        """All contexts agree on the stem contract for FILE references."""
        contexts = (
            FilesystemContext(),
            MaxContext(),
            MayaContext(),
            HoudiniContext(),
            BlenderContext(),
            KritaContext(),
        )
        for ctx in contexts:
            with self.subTest(context=type(ctx).__name__):
                meta = ctx.collect(AssetRef(AssetKind.FILE, "/assets/hero.ma"))
                self.assertEqual(meta.name, "hero")
                self.assertEqual(meta.extension, ".ma")


if __name__ == "__main__":
    unittest.main()
