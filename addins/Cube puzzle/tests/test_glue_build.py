"""The build orchestration and the checks against a mocked Fusion: containers, names, order, check lines."""

import dataclasses
import types
import unittest

import _glue
from gen import bodies, expected, frames, placement
from gen.params import CORE_SPHERE, CORE_SPIDER, Frame, default_params, frame_axes, placement_frame
from gen.validate import derive


class FakeLog:
    enabled = True

    def __init__(self):
        self.records = []

    def write(self, event, fields):
        self.records.append((event, dict(fields)))


class Comp:
    def __init__(self, name=""):
        self.name = name
        self.children = []
        self.bodies = []
        self.occurrences = types.SimpleNamespace(count=0, item=None)
        self.bRepBodies = types.SimpleNamespace(count=0, item=None)

    def refresh(self):
        self.occurrences = types.SimpleNamespace(count=len(self.children),
                                                 item=lambda i: types.SimpleNamespace(component=self.children[i]))
        self.bRepBodies = types.SimpleNamespace(count=len(self.bodies), item=lambda i: self.bodies[i])


class Recorder(_glue.RecordingFusion):
    """The recording stand-in, with each new body filed in the current component, as Fusion does."""

    def __init__(self):
        super().__init__()
        self.ctx = None

    def _file(self, body):
        self.ctx.comp.bodies.append(body)
        self.ctx.comp.refresh()
        return body

    def copy_body(self, ctx, body, what):
        return self._file(super().copy_body(ctx, body, what))

    def revolve(self, ctx, plane, loop, what):
        return self._file(super().revolve(ctx, plane, loop, what))

    def prism(self, ctx, loop, z, length, what, holes=()):
        return self._file(super().prism(ctx, loop, z, length, what, holes))


class BuildTest(unittest.TestCase):
    def setUp(self):
        self.build = _glue.load("build")
        self.fusion = self.build.fusion

    def run_build(self, p):
        made = []
        self.transforms = {}

        def new_component(parent, name, axes=frames.IDENTITY):
            c = Comp(name)
            parent.children.append(c)
            parent.refresh()
            made.append(name)
            self.transforms[name] = axes
            return types.SimpleNamespace(component=c)

        self.fusion.new_component = new_component
        rec = Recorder()
        rec.new_component = new_component
        self.build.fusion = rec
        self.build.parts_stacks.fusion = rec
        root = Comp()
        design = types.SimpleNamespace(designType=self.build.adsk.fusion.DesignTypes.ParametricDesignType,
                                       rootComponent=root)
        log = FakeLog()

        self.order = []

        def body_in(ctx, what):
            rec.ctx = ctx
            self.order.append(what)
            b = _glue.Body(what)
            b.shells = types.SimpleNamespace(count=1)
            ctx.comp.bodies.append(b)
            ctx.comp.refresh()
            return b

        pieces = self.build.parts_pieces
        for fn in ("build_tile", "build_corner", "build_edge", "build_center"):
            setattr(pieces, fn, lambda ctx, fn=fn: body_in(ctx, fn))
        self.build.parts_sliding.build_assembled_corner = lambda ctx: (
            body_in(ctx, "corner cap"), body_in(ctx, "corner carrier"))
        self.build.parts_sliding.build_assembled_edge = lambda ctx: (
            body_in(ctx, "edge cap"), body_in(ctx, "edge carrier"))
        core = self.build.parts_core
        core.build_half = lambda ctx, upper: body_in(ctx, f"half {upper}")
        core.build_key = lambda ctx, i, what: body_in(ctx, what)
        core.build_spider = lambda ctx: body_in(ctx, "spider")
        table = expected.part_table(p, derive(p))
        self.checked = []
        self.probed = {}

        def body_report(b):
            self.checked.append(b.name)
            exp = table[b.name]
            return True, exp.volume.value if exp.volume else 1.0, exp.box or (0,) * 6

        def inside(b, pt):
            self.probed[b.name] = self.probed.get(b.name, 0) + 1
            return "inside" if next(w for _, q, w in table[b.name].probes if q == pt) else "outside"

        self.fusion.body_report = body_report
        self.fusion.inside = inside
        self.fusion.count_bodies = lambda c: sum(len(k.bodies) for k in c.children) + len(c.bodies)
        self.fusion.component_tree = lambda c: (len(c.bodies), [
            bodies.Found(k.name, tuple(b.name for b in k.bodies), ()) for k in c.children])
        self.build.build_cube(design, p, log)
        self.ctx = rec.ctx
        return made, root.children[0], log, rec

    def test_containers_pieces_tiles_stacks(self):
        made, top, log, rec = self.run_build(default_params())
        self.assertEqual(made, [bodies.TOP_NAME] + list(bodies.containers(0)))
        self.assertEqual(self.order, ["build_tile", "build_corner", "build_edge", "build_center", "half True",
                                      "half False", "Key 1"])
        names = {c.name: [b.name for b in c.bodies] for c in top.children}
        self.assertEqual(names, {
            "Corners": ["Corner 1", "Corner 1 Pocket Support"],
            "Edges": ["Edge 1", "Edge 1 Pocket Support"],
            "Centers": ["Center -Z", "Center -Z Pocket Support"],
            "Tiles": ["Tile 49", "Tile 1", "Tile 2", "Tile 3", "Tile 25", "Tile 26"],
            "Sleeves": ["Sleeve -Z"],
            "Core Halves": ["Upper Half", "Lower Half"],
            "Keys": ["Key 1"],
            "Bolts": ["Bolt -Z", "Joint Bolt 1"],
            "Nuts": ["Nut -Z"],
        })
        summary = log.records[-1][1]
        self.assertEqual((summary["bodies"], summary["expected"], summary["fail"]), (19, 19, 0))
        self.assertEqual([r for r in log.records if r[1].get("result") == "FAIL"], [])
        # Every built body goes through the volume and box checks and every one of its probes.
        table = expected.part_table(default_params(), derive(default_params()))
        every = [n for c in top.children for n in (b.name for b in c.bodies)]
        self.assertEqual(sorted(self.checked), sorted(every))
        self.assertEqual(self.probed, {n: len(table[n].probes) for n in every if table[n].probes})

    def test_move_matrices(self):
        _, _, _, rec = self.run_build(default_params())
        moves = {c[1]: c[2] for c in rec.calls if c[0] == "move"}
        tile_poses = {
            "Tile 1": ((-26.5, -19.25, -19.25), (-1.0, 0.0, 0.0)),
            "Tile 2": ((-19.25, -26.5, -19.25), (0.0, -1.0, 0.0)),
            "Tile 3": ((-19.25, -19.25, -26.5), (0.0, 0.0, -1.0)),
            "Tile 25": ((0.0, -19.125, -26.5), (0.0, 0.0, -1.0)),
            "Tile 26": ((0.0, -26.5, -19.125), (0.0, -1.0, 0.0)),
            "Tile 49": ((0.0, 0.0, -26.5), (0.0, 0.0, -1.0)),
        }
        for name, pose in tile_poses.items():
            axes = moves.pop(f"{name} move")
            self.assertEqual((axes[0], axes[3]), pose, name)
        self.assertEqual(rec.steps("copy"), [f"{name} copy" for name in tile_poses if name != "Tile 49"])
        dm = derive(default_params())
        self.assertEqual(moves, {
            "Bolt -Z move": dm.center_sites[0].bolt_axes(),
            "Nut -Z move": dm.center_sites[0].nut_axes(),
            "Joint Bolt 1 move": dm.joint_sites[0].bolt_axes(),
        })
        self.assertEqual(rec.steps("revolve"), ["Sleeve -Z", "Bolt -Z", "Joint Bolt 1"])

    def test_sliding_kit_checks_both_cores_in_the_placed_cube(self):
        frame = placement_frame((1.0, 2.0, 3.0), (1.0, 0.0, 0.0))
        for core, expected_count in ((CORE_SPHERE, 19), (CORE_SPIDER, 16)):
            with self.subTest(core=core):
                p = dataclasses.replace(default_params(), core=core, placement=frame, sliding_joints=True,
                                        support_layer_height=0.1)
                _, top, log, rec = self.run_build(p)
                self.assertEqual(self.transforms[bodies.TOP_NAME], frame_axes(frame))
                self.assertEqual(self.ctx.placement_axes, frame_axes(frame))
                groups = {c.name: [b.name for b in c.bodies] for c in top.children}
                self.assertEqual(groups["Corners"], ["Corner Cap", "Corner Carrier"])
                self.assertEqual(groups["Edges"], ["Edge Cap", "Edge Carrier"])
                self.assertEqual(groups["Centers"], ["Center -Z", "Center -Z Pocket Support"])
                self.assertEqual(set(groups["Tiles"]), set(bodies.TILE_NAMES))
                self.assertEqual("Core" in groups, core == CORE_SPIDER)
                self.assertEqual("Core Halves" in groups, core == CORE_SPHERE)
                supports = [call[1:] for call in rec.calls
                            if call[0] == "prism" and call[1] in bodies.SUPPORT_NAMES]
                self.assertEqual(len(supports), 1)
                self.assertEqual(supports[0][0], bodies.CENTER_SUPPORT)
                self.assertAlmostEqual(supports[0][2], 1.95)
                checked = [row["name"] for event, row in log.records if event == "sliding_part"]
                self.assertEqual(tuple(checked), bodies.SLIDING_NAMES)
                summary = log.records[-1][1]
                self.assertEqual((summary["bodies"], summary["expected"], summary["fail"]),
                                 (expected_count, expected_count, 0))

    def test_placement_transform(self):
        made, _, _, _ = self.run_build(default_params())
        self.assertEqual(self.transforms[bodies.TOP_NAME], frames.IDENTITY)
        self.assertEqual(self.ctx.placement_axes, frames.IDENTITY)
        frame = placement_frame((1.0, 2.0, 3.0), (1.0, 0.0, 0.0))
        p = dataclasses.replace(default_params(), placement=frame, support_layer_height=0.1, support_side_gap=0.8)
        made, _, log, rec = self.run_build(p)
        # The whole puzzle moves and turns together: the top component's occurrence carries the placement, every
        # container sits at the identity inside it, and the moves stay in the cube's own frame.
        self.assertEqual(self.transforms[bodies.TOP_NAME], frame_axes(frame))
        self.assertEqual(self.ctx.placement_axes, frame_axes(frame))
        for name in bodies.containers(0):
            self.assertEqual(self.transforms[name], frames.IDENTITY, name)
        moves = {c[1]: c[2] for c in rec.calls if c[0] == "move"}
        self.assertEqual(moves["Tile 49 move"], expected.tile_frames()[-1])
        summary = log.records[-1][1]
        self.assertEqual((summary["bodies"], summary["expected"], summary["fail"]), (19, 19, 0))
        prisms = [call[1:] for call in rec.calls if call[0] == "prism" and call[1] in bodies.SUPPORT_NAMES]
        self.assertEqual([name for name, _, _, _ in prisms], list(bodies.SUPPORT_NAMES))
        for _, start, height, holes in prisms:
            self.assertEqual((start, holes), (-28.5, 0))
            self.assertAlmostEqual(height, 1.95)

    def test_invalid_placement_rejected_before_any_component(self):
        bad = Frame(u=(1.0, 0.0, 0.0), v=(2.0, 0.0, 0.0))
        with self.assertRaises(ValueError) as cm:
            self.run_build(dataclasses.replace(default_params(), placement=bad))
        self.assertEqual(str(cm.exception), "cubepuzzle: invalid placement frame")
        self.assertEqual(self.transforms, {})

    def test_copy_off_its_place_stops(self):
        class Drift(Recorder):
            def move(self, ctx, body, axes, what):
                super().move(ctx, body, axes, what)
                body.centre = frames_mod.add(body.centre, (0.0, 0.0, 0.02))
                return body

        from gen import frames as frames_mod
        build = self.build
        rec = Drift()
        rec.ctx = types.SimpleNamespace(comp=Comp())
        build.parts_stacks.fusion = rec
        src = _glue.Body("src", (1.0, 2.0, 3.0))
        with self.assertRaises(rec.BuildError):
            build.parts_stacks.copy_moved(rec.ctx, src, placement.rotation_axes(placement.EDGE_ROTATIONS[1]), "x")

    def test_spider_containers(self):
        made, top, log, _ = self.run_build(dataclasses.replace(default_params(), core=CORE_SPIDER))
        self.assertIn("Core", made)
        self.assertNotIn("Keys", made)
        summary = log.records[-1][1]
        self.assertEqual((summary["bodies"], summary["expected"], summary["fail"]), (16, 16, 0))
        names = {c.name: [b.name for b in c.bodies] for c in top.children}
        self.assertEqual(names["Core"], [bodies.SPIDER])
        self.assertEqual(names["Bolts"], ["Bolt -Z"])
        self.assertEqual(names["Nuts"], ["Nut -Z"])
        self.assertEqual(names["Corners"], ["Corner 1", "Corner 1 Pocket Support"])
        self.assertEqual(names["Edges"], ["Edge 1", "Edge 1 Pocket Support"])
        self.assertEqual(names["Centers"], ["Center -Z", "Center -Z Pocket Support"])

    def test_raw_block_failure_line(self):
        build = self.build
        ctx = types.SimpleNamespace(p=default_params(), dm=derive(default_params()), log=FakeLog(),
                                    raw=[("corner block", 1.0, expected.RAW_CORNER)], top=Comp("Cube puzzle"))
        build.checks.fusion.count_bodies = lambda c: 0
        build.checks.fusion.component_tree = lambda c: (0, [])
        build.checks.run_all(ctx, [], 1.0)
        self.assertEqual(ctx.log.records[0][0], "volume")
        self.assertEqual(ctx.log.records[0][1]["name"], "corner block")


if __name__ == "__main__":
    unittest.main()
