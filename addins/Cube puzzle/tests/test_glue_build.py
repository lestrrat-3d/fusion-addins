"""The build orchestration and the checks against a mocked Fusion: containers, names, order, check lines."""

import dataclasses
import types
import unittest

import _glue
from gen import bodies, expected
from gen.params import CORE_SPIDER, default_params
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


class BuildTest(unittest.TestCase):
    def setUp(self):
        self.build = _glue.load("build")
        self.fusion = self.build.fusion

    def run_build(self, p):
        made = []

        def new_component(parent, name):
            c = Comp(name)
            parent.children.append(c)
            parent.refresh()
            made.append(name)
            return types.SimpleNamespace(component=c)

        self.fusion.new_component = new_component
        root = Comp()
        design = types.SimpleNamespace(designType=self.build.adsk.fusion.DesignTypes.ParametricDesignType,
                                       rootComponent=root)
        log = FakeLog()

        self.order = []
        self.moves = []

        def body_in(ctx, what):
            self.order.append(what)
            b = types.SimpleNamespace(name="", what=what, isSolid=True)
            ctx.comp.bodies.append(b)
            ctx.comp.refresh()
            return b

        def move(ctx, body, axes, what):
            self.moves.append((what, axes, ctx.comp.name))
            return body

        self.fusion.move = move

        pieces = self.build.parts_pieces
        for fn in ("build_tile", "build_corner", "build_edge", "build_center"):
            setattr(pieces, fn, lambda ctx, fn=fn: body_in(ctx, fn))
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
        self.build.build_cube(design, p, log)
        return made, root.children[0], log

    def test_containers_and_canonical_parts(self):
        made, top, log = self.run_build(default_params())
        self.assertEqual(made, [bodies.TOP_NAME] + list(bodies.containers(0)))
        names = {c.name: [b.name for b in c.bodies] for c in top.children}
        self.assertEqual(self.order, ["build_tile", "build_corner", "build_edge", "build_center"])
        self.assertEqual(names["Tiles"], ["Tile 54"])
        # The canonical tile is the 54th placement: it is moved into the last pocket, in the Tiles container.
        self.assertEqual(self.moves, [("Tile 54 move", expected.tile_frames()[-1], "Tiles")])
        self.assertEqual(names["Corners"], ["Corner 1"])
        self.assertEqual(names["Edges"], ["Edge 1"])
        # Each canonical body goes through the volume and box checks and every one of its probes.
        canon = ["Corner 1", "Edge 1", "Center -Z", "Tile 54"]
        self.assertEqual(self.checked, canon)
        table = expected.part_table(default_params(), derive(default_params()))
        self.assertEqual(self.probed, {n: len(table[n].probes) for n in canon})
        self.assertEqual(log.records[-1][1]["bodies"], 4)
        self.assertEqual(names["Centers"], ["Center -Z"])
        summary = log.records[-1]
        self.assertEqual(summary[0], "summary")
        self.assertEqual(summary[1]["expected"], 106)
        # Only the count and the container contents fail while the copies and the core are not built.
        fails = [r[0] for r in log.records if r[1].get("result") == "FAIL"]
        self.assertEqual(fails[0], "count")
        self.assertTrue(set(fails) <= {"count", "container"})

    def test_spider_containers(self):
        made, _, log = self.run_build(dataclasses.replace(default_params(), core=CORE_SPIDER))
        self.assertIn("Core", made)
        self.assertNotIn("Keys", made)
        self.assertEqual(log.records[-1][1]["expected"], 99)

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
