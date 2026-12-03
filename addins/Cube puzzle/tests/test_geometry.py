import math
import unittest

import _support  # noqa: F401
from gen import curves, frames, junctions, placement, poses, profiles
from gen.params import default_params
from gen.validate import derive

P = default_params()
DM = derive(P)


def close(test, a, b, places=3):
    for x, y in zip(a, b):
        test.assertAlmostEqual(x, y, places=places)


class JunctionsTest(unittest.TestCase):
    def test_j1_at_defaults(self):
        loop = junctions.j1_loop(P.inner_round, DM.rout)
        self.assertEqual(len(loop), 6)
        close(self, loop[0][0], (-10.044835, -14.331915, -15.0), 5)
        for (_, end), (start, _) in zip(loop, loop[1:] + loop[:1]):
            self.assertEqual(end, start)  # a closed chain
        for a, b in loop:
            self.assertAlmostEqual(math.dist(a, (0, 0, 0)), DM.rout, places=9)

    def test_j1_closed_edge_at_max(self):
        self.assertIsNone(junctions.j1_loop(6.0, 22.90))

    def test_j2_at_defaults(self):
        ends = junctions.j2_ends(P.inner_round, DM.tongue_half_width)
        close(self, ends[0][0], (-4.55, -9.7590, -20.8880), 4)
        close(self, ends[1][1], (4.55, -20.8880, -9.7590), 4)
        for a, b in ends:
            self.assertAlmostEqual(math.dist(a, (0, 0, 0)), 23.5, places=9)

    def test_j3_at_defaults(self):
        # steps.md edge step 6: P(-w, l) to P(-e, -LayerInner) to P(e, -LayerInner) to P(w, l) on Rout, per neck.
        ends = junctions.j3_ends(P.inner_round, DM.tongue_half_width, DM.rout)
        self.assertEqual(len(ends), 6)
        close(self, ends[0][0], (-4.55, -9.7590, -20.3804), 4)
        close(self, ends[1][0], (-4.25, -9.75, -20.4494), 4)
        close(self, ends[2][1], (4.55, -9.7590, -20.3804), 4)
        close(self, ends[5][1], (4.55, -20.3804, -9.7590), 4)
        for chain in (ends[:3], ends[3:]):
            for (_, end), (start, _) in zip(chain, chain[1:]):
                self.assertEqual(end, start)  # one open chain per neck face
        for a, b in ends:
            for pt in (a, b):
                self.assertAlmostEqual(math.dist(pt, (0, 0, 0)), DM.rout, places=9)


class PlacementTest(unittest.TestCase):
    def test_tables_hit_their_targets(self):
        self.assertEqual(placement.check_rotations(), "")
        for rotations, targets in ((placement.CORNER_ROTATIONS, placement.CORNER_TARGETS),
                                   (placement.EDGE_ROTATIONS, placement.EDGE_TARGETS),
                                   (placement.CENTER_ROTATIONS, placement.CENTER_TARGETS)):
            self.assertEqual(len(rotations), len(targets))
            self.assertEqual(len(set(targets)), len(targets))

    def test_rotations_are_signed_permutations(self):
        for r in placement.CORNER_ROTATIONS + placement.EDGE_ROTATIONS + placement.CENTER_ROTATIONS:
            a = placement.rotation_axes(r)
            for col in a[1:]:
                self.assertEqual(sorted(abs(v) for v in col), [0.0, 0.0, 1.0])
            self.assertEqual(frames.cross(a[1], a[2]), a[3])  # proper rotations


class FramesTest(unittest.TestCase):
    def test_compose_inverse(self):
        a = frames.compose(frames.translation((1.0, 2.0, 3.0)), frames.rotation((1.0, 1.0, 0.0), 180.0))
        b = frames.compose(a, frames.inverse(a))
        close(self, frames.apply(b, (4.0, 5.0, 6.0)), (4.0, 5.0, 6.0), 9)

    def test_axis_frame(self):
        a = frames.axis_frame((0.0, 0.0, 0.0), (1.0, 1.0, 1.0))
        close(self, a[3], (1 / math.sqrt(3),) * 3, 12)
        close(self, frames.cross(a[1], a[2]), a[3], 12)


class PosesTest(unittest.TestCase):
    def test_tile_frame_puts_the_visible_face_on_the_face(self):
        for pose in poses.CORNER_POSES + poses.EDGE_POSES + poses.CENTER_POSES:
            f = poses.tile_frame(pose)
            close(self, frames.apply(f, (0.0, 0.0, 2.0)), pose.center, 12)
            close(self, frames.cross(f[1], f[2]), f[3], 12)

    def test_pocket_tool_runs_into_the_part(self):
        pose = poses.CORNER_POSES[0]
        f = poses.pocket_tool_frame(pose)
        close(self, frames.apply(f, (0.0, 0.0, 0.0)), (-29.5, -19.25, -19.25), 12)
        close(self, frames.apply(f, (0.0, 0.0, profiles.POCKET_LENGTH)), (-26.45, -19.25, -19.25), 12)
        close(self, frames.cross(f[1], f[2]), f[3], 12)

    def test_groove_plate_centred_on_the_bead_level(self):
        pose = poses.CENTER_POSES[0]
        h = profiles.groove_h(P)
        f = poses.groove_frame(pose, h)
        mid = frames.apply(f, (0.0, 0.0, h))
        close(self, mid, (0.0, 0.0, -28.5 + 2.0 - 0.6), 12)

    def test_turned_pose(self):
        pose = poses.CENTER_POSES[0].turned(placement.rotation_axes(placement.CENTER_ROTATIONS[1]))
        close(self, pose.center, (0.0, 0.0, 28.5), 12)
        close(self, pose.normal, (0.0, 0.0, 1.0), 12)


class ProfilesTest(unittest.TestCase):
    def _loops(self):
        return {
            "corner": profiles.corner_block(P).loop, "edge": profiles.edge_block(P).loop,
            "center": profiles.center_block(P).loop, "barrel": profiles.barrel_loop(),
            "cutter": profiles.center_cutter_loop(DM), "bores": profiles.center_bores_loop(DM),
            "sleeve": profiles.sleeve_loop(), "upper": profiles.hemisphere_loop(DM.rk, True),
            "lower": profiles.hemisphere_loop(DM.rk, False), "bore": profiles.bore_loop(DM),
            "joint up": profiles.joint_bore_loop(DM, True), "joint down": profiles.joint_bore_loop(DM, False),
            "frustum": profiles.frustum_loop(DM.rk, DM.blunt_radius), "ball": profiles.ball_loop(21.0),
            "roof": profiles.roof_loop(), "tile": profiles.tile_loop(), "pocket": profiles.pocket_loop(),
            "key": profiles.key_loop(), "key pocket": profiles.key_pocket_loop(), "spider": profiles.spider_loop(),
            "mirrored cutter": profiles.along_axis(profiles.center_cutter_loop(DM), -1),
        }

    def test_loops_are_closed(self):
        for name, loop in self._loops().items():
            with self.subTest(loop=name):
                self.assertTrue(curves.loop_is_closed(loop))
                for c in loop:
                    if isinstance(c, curves.Arc):
                        r0 = math.dist(c.start, c.center)
                        self.assertAlmostEqual(math.dist(c.end, c.center), r0, places=9)

    def test_barrel_numbers(self):
        n = profiles.barrel_numbers()
        self.assertAlmostEqual(n.x_a, 8.540, places=3)
        self.assertAlmostEqual(n.rho_e, 21.603, places=3)
        self.assertAlmostEqual(math.hypot(n.x_a, n.x_a + n.c), 23.5, places=9)

    def test_cutter_root_round(self):
        cp = profiles.cutter_points()
        close(self, cp.on_circle, (5.109, 22.938), 3)
        close(self, cp.fillet_center, (5.0, 22.450), 3)
        arc = profiles.center_cutter_loop(DM)[4]
        self.assertIsInstance(arc, curves.Arc)
        mid = curves.arc_mid(arc)
        self.assertLess(mid[0], 5.0)  # the short arc, toward the tube

    def test_block_selectors(self):
        b = profiles.corner_block(P)
        self.assertEqual(len(b.inner), 3)
        self.assertEqual(len(b.faces), 12)
        self.assertEqual(len(b.sharp_inner), 3)
        self.assertIn(profiles.arc_at((-10.0, -15.0, -10.0)), b.inner)
        e = profiles.edge_block(P)
        self.assertEqual((len(e.inner), len(e.faces), len(e.sharp_inner)), (5, 11, 5))
        self.assertEqual(profiles.center_block(P).faces_cap_z, -28.5)

    def test_block_areas(self):
        ri = P.inner_round
        self.assertAlmostEqual(abs(curves.polygon_area(curves.loop_polygon(profiles.corner_block(P).loop,
                                                                          math.radians(0.01)))),
                               18.5 ** 2 - ri * ri * (1 - math.pi / 4), places=3)

    def test_sleeve_volume(self):
        # Pappus by hand: the rings, the fillet's added corner, the head pocket.
        self.assertAlmostEqual(profiles.sleeve_volume(), 142.151, places=2)

    def test_roof_cap_areas(self):
        self.assertAlmostEqual(profiles.roof_cap_area({}), 46.7, places=9)
        right = profiles.roof_cap_area({2: profiles.ROOF_CAP_DISTANCE})
        flipped = profiles.roof_cap_area({2: profiles.ROOF_FACE_DISTANCE})
        self.assertGreater(right - flipped, 0.5)  # far apart next to the 1e-3 check

    def test_hemisphere_rim(self):
        loop = profiles.hemisphere_loop(DM.rk, True)
        rim = loop[1].end
        self.assertAlmostEqual(math.hypot(*rim), DM.rk, places=12)
        self.assertAlmostEqual(rim[1], DM.rk * math.sin(0.5 / DM.rk), places=12)

    def test_key_frames(self):
        f = profiles.key_pocket_frame(profiles.KEY_CENTERS[0], True)
        self.assertEqual(f[0], (7.5, -7.5, -1.0))
        close(self, frames.cross(f[1], f[2]), f[3], 12)
        g = profiles.key_pocket_frame(profiles.KEY_CENTERS[0], False)
        self.assertEqual((g[0][2], g[3]), (1.0, (0.0, 0.0, -1.0)))

    def test_roof_frame(self):
        f = profiles.roof_frame((1.0, 0.0, 0.0), (0.0, 0.0, 1.0))
        self.assertEqual(f[0], (15.8, 0.0, 0.0))
        close(self, frames.cross(f[1], f[2]), f[3], 12)

    def test_frustum_slant(self):
        loop = profiles.frustum_loop(DM.rk, DM.blunt_radius)
        (r0, t0), (r1, t1) = loop[1].start, loop[1].end
        self.assertAlmostEqual(r1 - r0, t1 - t0, places=9)  # 45 degrees


if __name__ == "__main__":
    unittest.main()
