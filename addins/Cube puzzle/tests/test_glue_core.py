"""The K core builders against a recording stand-in for the fusion module: the cut order of core.go, the tool
frames, and the teardrop chamfer side check."""

import dataclasses
import types
import unittest

import _glue
from gen import frames, placement, profiles
from gen.params import CORE_SPIDER, default_params
from gen.validate import derive


class FakeLog:
    enabled = True

    def __init__(self):
        self.records = []

    def write(self, event, fields):
        self.records.append((event, dict(fields)))


def _areas(n_roofs=4, flip_first=False):
    """cap_area answers for n_roofs roof prisms: the expected area after each roof edge, optionally the flipped area
    first."""
    one = profiles.roof_cap_area({2: profiles.ROOF_CAP_DISTANCE})
    two = profiles.roof_cap_area({2: profiles.ROOF_CAP_DISTANCE, 4: profiles.ROOF_CAP_DISTANCE})
    first = [profiles.roof_cap_area({2: profiles.ROOF_FACE_DISTANCE}), one] if flip_first else [one]
    return first + [two] + [one, two] * (n_roofs - 1)


class CoreTest(unittest.TestCase):
    def setUp(self):
        self.core = _glue.load("parts_core")
        self.rec = _glue.RecordingFusion()
        self.core.fusion = self.rec
        self.core.parts_stacks.fusion = self.rec
        p = default_params()
        self.ctx = types.SimpleNamespace(p=p, dm=derive(p), log=FakeLog(), shared={})

    def half(self, upper=True, areas=None):
        self.rec.areas = _areas() if areas is None else areas
        self.core.build_half(self.ctx, upper)
        return [c[1] for c in self.rec.calls if c[0] in ("cut", "cut_revolve")]

    def test_cut_order(self):
        cuts = self.half(upper=True)
        n = "upper core half"
        self.assertEqual(cuts, [f"{n} own bore"] + [f"{n} seam bore {i}" for i in range(1, 5)]
                         + [f"{n} own bolt hole 1"] + [f"{n} seam bolt hole {j}" for j in range(2, 6)]
                         + [f"{n} joint bolt hole {j}" for j in (6, 7)]
                         + [f"{n} own nut cavity 1"] + [f"{n} seam nut cavity {j}" for j in range(2, 6)]
                         + [f"{n} joint counterbore {j}" for j in (1, 2)]
                         + [f"{n} joint head pocket {j}" for j in (1, 2)]
                         + [f"{n} rim blunting {j}" for j in (1, 2)]
                         + [f"{n} key pocket {j}" for j in (1, 2)])

    def test_lower_half_takes_nut_pockets(self):
        cuts = self.half(upper=False)
        self.assertIn("lower core half joint nut pocket 1", cuts)
        self.assertNotIn("lower core half joint head pocket 1", cuts)
        own = [c for c in self.rec.calls if c[1] == "lower core half own bore"][0]
        self.assertTrue(all(pt[1] <= 0 for c in own[3] for pt in (c.start, c.end)))  # along -Z

    def test_tool_frames(self):
        self.half(upper=True)
        moves = {c[1]: c[2] for c in self.rec.calls if c[0] == "move"}
        n, dm = "upper core half", self.ctx.dm
        self.assertEqual(moves[f"{n} seam bore 1 move"], placement.rotation_axes(placement.CENTER_ROTATIONS[2]))
        self.assertEqual(moves[f"{n} seam bore 1 roof move"], profiles.roof_frame(dm.center_axes[2], (0, 0, 1)))
        self.assertEqual(moves[f"{n} own bolt hole 1 move"], dm.center_sites[1].axes())
        self.assertEqual(moves[f"{n} own nut cavity 1 move"], dm.center_sites[1].axes(dm.center_sites[1].cavity))
        site = dm.joint_sites[0]
        self.assertEqual(moves[f"{n} joint counterbore 1 move"], frames.translation((site.head[0], site.head[1], 0)))
        nrm = profiles.joint_normal(dm, site.head[0], site.head[1], True)
        self.assertEqual(moves[f"{n} rim blunting 1 move"][3], nrm)
        self.assertEqual(moves[f"{n} key pocket 2 move"], profiles.key_pocket_frame(profiles.KEY_CENTERS[1], True))

    def test_lower_tool_frames(self):
        self.half(upper=False)
        moves = {c[1]: c[2] for c in self.rec.calls if c[0] == "move"}
        n, dm = "lower core half", self.ctx.dm
        self.assertEqual(moves[f"{n} seam bore 1 roof move"], profiles.roof_frame(dm.center_axes[2], (0, 0, -1)))
        bore = [c for c in self.rec.calls if c[0] == "revolve" and c[1] == f"{n} joint counterbore 1"][0]
        self.assertEqual(bore[3], profiles.joint_bore_loop(dm, False))
        site = dm.joint_sites[0]
        nrm = profiles.joint_normal(dm, site.head[0], site.head[1], False)
        self.assertEqual(moves[f"{n} rim blunting 1 move"][3], nrm)
        self.assertEqual(moves[f"{n} key pocket 2 move"], profiles.key_pocket_frame(profiles.KEY_CENTERS[1], False))

    def test_rounded_and_chamfered_caps(self):
        from gen import constants as k, fasteners
        self.half(upper=False)
        caps = {}
        for c in self.rec.calls:
            if c[0] == "cap":
                caps.setdefault(c[1], []).append(c[2])
        n = "lower core half"
        self.assertEqual(caps[f"{n} own nut cavity 1"], [0.0, fasteners.NUT_CAVITY_HEIGHT])  # both caps
        self.assertEqual(caps[f"{n} joint nut pocket 1"], [0.0])  # the closed end only
        self.assertEqual(caps[f"{n} key pocket 1"], [profiles.KEY_POCKET_LENGTH])  # the closed end only
        self.rec.calls.clear()
        self.core.build_key(self.ctx, 0, "Key 1")
        self.assertEqual([c[2] for c in self.rec.calls if c[0] == "cap"], [0.0, k.KEY_HEIGHT])

    def test_roof_chamfer_kept_on_match(self):
        self.half()
        self.assertEqual(self.rec.steps("delete"), [])
        flips = [c[2] for c in self.rec.calls if c[0] == "chamfer_two"]
        self.assertEqual(flips, [False] * 8)

    def test_roof_chamfer_redone_flipped(self):
        self.half(areas=_areas(flip_first=True))
        self.assertEqual(self.rec.steps("delete"), ["upper core half seam bore 1 roof roof edge 2"])
        flips = [c[2] for c in self.rec.calls if c[0] == "chamfer_two"]
        self.assertEqual(flips[:3], [False, True, False])

    def test_roof_chamfer_stops_on_neither_area(self):
        with self.assertRaisesRegex(self.rec.BuildError, "roof edge 2: cap area"):
            self.half(areas=[1.0])

    def test_roof_chamfer_stops_when_flip_misses(self):
        other = profiles.roof_cap_area({2: profiles.ROOF_FACE_DISTANCE})
        with self.assertRaisesRegex(self.rec.BuildError, "flipped chamfer"):
            self.half(areas=[other, other])

    def test_key(self):
        self.core.build_key(self.ctx, 0, "Key 1")
        self.assertEqual(self.rec.steps(), ["Key 1", "Key 1", "Key 1", "Key 1 chamfer", "Key 1 move"])
        self.assertEqual(self.rec.calls[-1][2], profiles.key_body_frame(profiles.KEY_CENTERS[0]))


class SpiderTest(unittest.TestCase):
    def setUp(self):
        self.core = _glue.load("parts_core")
        self.rec = _glue.RecordingFusion()
        self.core.fusion = self.rec
        p = dataclasses.replace(default_params(), core=CORE_SPIDER)
        self.ctx = types.SimpleNamespace(p=p, dm=derive(p), log=FakeLog(), shared={})

    def test_cut_order_and_frames(self):
        self.core.build_spider(self.ctx)
        cuts = [c[1] for c in self.rec.calls if c[0] in ("cut", "cut_extrude")]
        self.assertEqual(cuts, [f"spider side cut {i}" for i in range(1, 5)]
                         + [f"spider bolt hole {i}" for i in range(1, 7)]
                         + [f"spider keyhole {i}" for i in range(1, 7)])
        boxes = [c for c in self.rec.calls if c[0] == "cut_extrude"]
        self.assertEqual([(c[2], c[3]) for c in boxes], [(-17.0, 34.0)] * 4)
        moves = {c[1]: c[2] for c in self.rec.calls if c[0] == "move"}
        site = self.ctx.dm.center_sites[3]
        self.assertEqual(moves["spider keyhole 4 move"], site.axes(site.cavity))
        self.assertEqual(moves["spider bolt hole 4 move"], site.axes())
        self.assertEqual([c[2] for c in self.rec.calls if c[0] == "fillet"], [0.5] * 6)

    def test_profiles(self):
        self.core.build_spider(self.ctx)
        rev = [c for c in self.rec.calls if c[0] == "revolve" and c[1] == "spider"]
        self.assertEqual([(c[1], c[2], c[3]) for c in rev], [("spider", "xz", profiles.spider_loop())])
        boxes = [c[4] for c in self.rec.calls if c[0] == "cut_extrude"]
        self.assertEqual(boxes, [profiles.box_loop(b) for b in profiles.spider_boxes()])
        caps = [c[2] for c in self.rec.calls if c[0] == "cap" and c[1].startswith("spider keyhole")]
        from gen import fasteners
        self.assertEqual(caps, [0.0, fasteners.NUT_CAVITY_HEIGHT] * 6)


if __name__ == "__main__":
    unittest.main()
