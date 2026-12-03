"""The build orchestration and the checks against a mocked Fusion: containers, names, order, check lines."""

import dataclasses
import types
import unittest

import _glue
from gen import bodies, expected, frames, placement
from gen.params import CORE_SPIDER, Frame, default_params, frame_axes, placement_frame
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
            ctx.comp.bodies.append(b)
            ctx.comp.refresh()
            return b

        pieces = self.build.parts_pieces
        for fn in ("build_tile", "build_corner", "build_edge", "build_center"):
            setattr(pieces, fn, lambda ctx, fn=fn: body_in(ctx, fn))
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
                                      "half False", "Key 1", "Key 2"])
        names = {c.name: [b.name for b in c.bodies] for c in top.children}
        self.assertEqual(names["Corners"], [bodies.corner_name(i) for i in range(8)])
        self.assertEqual(names["Edges"], [bodies.edge_name(i) for i in range(12)])
        self.assertEqual(names["Centers"], [bodies.center_name(i) for i in range(6)])
        # The canonical tile is filed first and named last: it is the 54th placement.
        self.assertEqual(sorted(names["Tiles"]), sorted(bodies.tile_name(i) for i in range(54)))
        self.assertEqual(names["Tiles"][0], bodies.tile_name(53))
        self.assertEqual(names["Sleeves"], [bodies.sleeve_name(i) for i in range(6)])
        joints = [bodies.joint_bolt_name(i) for i in range(2)]
        self.assertEqual(names["Bolts"], [bodies.bolt_name(i) for i in range(6)] + joints)
        self.assertEqual(names["Nuts"], [bodies.nut_name(i) for i in range(6)]
                         + [bodies.joint_nut_name(i) for i in range(2)])
        self.assertEqual(names["Core Halves"], [bodies.UPPER_HALF, bodies.LOWER_HALF])
        self.assertEqual(names["Keys"], [bodies.key_name(0), bodies.key_name(1)])
        summary = log.records[-1][1]
        self.assertEqual((summary["bodies"], summary["expected"], summary["fail"]), (106, 106, 0))
        self.assertEqual([r for r in log.records if r[1].get("result") == "FAIL"], [])
        # Every built body goes through the volume and box checks and every one of its probes.
        table = expected.part_table(default_params(), derive(default_params()))
        every = [n for c in top.children for n in (b.name for b in c.bodies)]
        self.assertEqual(sorted(self.checked), sorted(every))
        self.assertEqual(self.probed, {n: len(table[n].probes) for n in every if table[n].probes})

    def test_move_matrices(self):
        _, _, _, rec = self.run_build(default_params())
        moves = {c[1]: c[2] for c in rec.calls if c[0] == "move"}
        for name, rotations in ((bodies.corner_name, placement.CORNER_ROTATIONS),
                                (bodies.edge_name, placement.EDGE_ROTATIONS),
                                (bodies.center_name, placement.CENTER_ROTATIONS)):
            self.assertNotIn(f"{name(0)} move", moves)  # the canonical piece stays where it was built
            for i, r in enumerate(rotations[1:], 1):
                self.assertEqual(moves[f"{name(i)} move"], placement.rotation_axes(r), name(i))
        for i, r in enumerate(placement.CENTER_ROTATIONS):
            self.assertEqual(moves[f"{bodies.sleeve_name(i)} move"], placement.rotation_axes(r))
        frames_ = expected.tile_frames()
        for i in range(54):
            self.assertEqual(moves[f"{bodies.tile_name(i)} move"], frames_[i])
        copies = rec.steps("copy")
        self.assertEqual(len([c for c in copies if c.startswith("Tile")]), 53)
        self.assertNotIn(f"{bodies.tile_name(53)} copy", copies)
        self.assertEqual(len([c for c in copies if c.startswith(("Corner", "Edge", "Center"))]), 7 + 11 + 5)
        # One bolt and one nut are built; the other five of each are copies moved from the first one's pose.
        self.assertEqual(len([c for c in copies if c.startswith(("Bolt", "Nut"))]), 10)
        self.assertEqual(len([c for c in copies if c.startswith(("Joint Bolt", "Joint Nut"))]), 3)
        self.assertEqual(rec.steps("revolve").count(bodies.bolt_name(0)), 1)
        # The first joint bolt (M2 x 25) is built; the second is its copy. Both joint nuts copy the first nut.
        self.assertEqual(rec.steps("revolve").count(bodies.joint_bolt_name(0)), 1)
        self.assertIn(f"{bodies.joint_bolt_name(1)} copy", copies)
        self.assertIn(f"{bodies.joint_nut_name(0)} copy", copies)
        site0, site1 = derive(default_params()).center_sites[:2]
        from gen import frames
        sites = derive(default_params()).center_sites
        self.assertEqual(moves[f"{bodies.bolt_name(0)} move"], site0.bolt_axes())
        self.assertEqual(moves[f"{bodies.nut_name(0)} move"], site0.nut_axes())
        for i in range(1, 6):
            self.assertEqual(moves[f"{bodies.bolt_name(i)} move"],
                             frames.compose(sites[i].bolt_axes(), frames.inverse(site0.bolt_axes())))
            self.assertEqual(moves[f"{bodies.nut_name(i)} move"],
                             frames.compose(sites[i].nut_axes(), frames.inverse(site0.nut_axes())))
        joints = derive(default_params()).joint_sites
        self.assertEqual(moves[f"{bodies.joint_bolt_name(0)} move"], joints[0].bolt_axes())
        self.assertEqual(moves[f"{bodies.joint_bolt_name(1)} move"],
                         frames.compose(joints[1].bolt_axes(), frames.inverse(joints[0].bolt_axes())))
        for i in range(2):
            self.assertEqual(moves[f"{bodies.joint_nut_name(i)} move"],
                             frames.compose(joints[i].nut_axes(), frames.inverse(site0.nut_axes())))

    def test_placement_transform(self):
        made, _, _, _ = self.run_build(default_params())
        self.assertEqual(self.transforms[bodies.TOP_NAME], frames.IDENTITY)
        self.assertEqual(self.ctx.placement_axes, frames.IDENTITY)
        frame = placement_frame((1.0, 2.0, 3.0), (1.0, 0.0, 0.0))
        made, _, log, rec = self.run_build(dataclasses.replace(default_params(), placement=frame))
        # The whole puzzle moves and turns together: the top component's occurrence carries the placement, every
        # container sits at the identity inside it, and the moves stay in the cube's own frame.
        self.assertEqual(self.transforms[bodies.TOP_NAME], frame_axes(frame))
        self.assertEqual(self.ctx.placement_axes, frame_axes(frame))
        for name in bodies.containers(0):
            self.assertEqual(self.transforms[name], frames.IDENTITY, name)
        moves = {c[1]: c[2] for c in rec.calls if c[0] == "move"}
        self.assertEqual(moves[f"{bodies.corner_name(1)} move"], placement.rotation_axes(placement.CORNER_ROTATIONS[1]))
        summary = log.records[-1][1]
        self.assertEqual((summary["bodies"], summary["expected"], summary["fail"]), (106, 106, 0))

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
        self.assertEqual((summary["bodies"], summary["expected"], summary["fail"]), (99, 99, 0))
        names = {c.name: [b.name for b in c.bodies] for c in top.children}
        self.assertEqual(names["Core"], [bodies.SPIDER])
        self.assertEqual(len(names["Bolts"]) + len(names["Nuts"]), 12)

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
