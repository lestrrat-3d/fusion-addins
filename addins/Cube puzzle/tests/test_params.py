import dataclasses
import math
import unittest
from unittest import mock

import _support  # noqa: F401
from gen import placement
from gen import validate as validate_mod
from gen import frames
from gen.params import CORE_SPHERE, CORE_SPIDER, Frame, Params, core_name, default_params, frame_axes, placement_frame
from gen.validate import ValidationError, derive, pocket_margin, validate

DEF = default_params()
CASES = {
    "DEF": DEF,
    "SPIDER": dataclasses.replace(DEF, core=CORE_SPIDER),
    "MIN": Params(CORE_SPHERE, 0.45, 0.45, 2.5, 5.0, 3.5, 0.25, 0.25, 0.0),
    "MAX": Params(CORE_SPHERE, 0.60, 0.60, 3.0, 6.0, 6.0, 0.40, 0.40, 0.20),
    "SIDE": dataclasses.replace(DEF, side_clearance=0.60),
    "RI55": dataclasses.replace(DEF, inner_round=5.5),
}
# instructions.md "Representative cases": Rout, RK, w, CenterBoreTop, CenterTubeEnd, CenterShoulder, JunctionMargin,
# JointTilt, BluntRadius.
TABLE = {
    "DEF": (23.05, 20.55, 4.55, 2.85, 15.25, 22.35, 0.30, 31.073440, 4.336107),
    "SPIDER": (23.05, 20.55, 4.55, 2.85, 15.25, 22.35, 0.30, 0.0, 0.0),
    "MIN": (23.05, 20.55, 4.55, 2.85, 15.25, 22.35, 0.30, 31.073440, 4.336107),
    "MAX": (22.90, 20.40, 4.40, 3.00, 15.40, 22.20, 1.15, 31.327654, 4.346160),
    "SIDE": (23.05, 20.55, 4.40, 2.85, 15.25, 22.35, 0.15, 31.073440, 4.336107),
    "RI55": (23.05, 20.55, 4.55, 2.85, 15.25, 22.35, 0.80, 31.073440, 4.336107),
}
# junctions.go: J1Rounded and LobeRound per case.
JUNCTIONS = {
    "DEF": (True, 0.5), "SPIDER": (True, 0.5), "MIN": (True, 0.5), "SIDE": (True, 0.5),
    "RI55": (False, 0.5), "MAX": (False, 0.55),
}


class DeriveTest(unittest.TestCase):
    def test_representative_cases(self):
        for name, p in CASES.items():
            with self.subTest(case=name):
                dm = derive(p)
                got = (dm.rout, dm.rk, dm.tongue_half_width, dm.center_bore_top, dm.center_tube_end,
                       dm.center_shoulder, dm.junction_margin, dm.joint_tilt, dm.blunt_radius)
                for g, w in zip(got, TABLE[name]):
                    self.assertAlmostEqual(g, w, places=6)
                self.assertEqual((dm.j1_rounded, dm.lobe_round), JUNCTIONS[name])
                self.assertAlmostEqual(dm.pocket_floor, 26.45)
                self.assertAlmostEqual(dm.tile_underside, 26.5)
                self.assertAlmostEqual(dm.head_to_tile_gap, 0.70)

    def test_sites(self):
        dm = derive(DEF)
        self.assertEqual(len(dm.center_sites), 6)
        self.assertEqual(len(dm.joint_sites), 2)
        s = dm.center_sites[0]  # -Z
        self.assertEqual((s.head, s.dir, s.corner, s.length), ((0.0, 0.0, -25.8), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0), 18.0))
        self.assertAlmostEqual(s.cavity, 12.8)
        j = dm.joint_sites[0]
        self.assertEqual((j.head, j.dir, j.length, j.cavity), ((7.5, 7.5, 13.5), (0.0, 0.0, -1.0), 25.0, 25.1))
        spider = derive(CASES["SPIDER"])
        self.assertEqual(spider.joint_sites, ())
        self.assertAlmostEqual(spider.center_sites[1].corner[0], 1 / math.sqrt(2))
        self.assertEqual(spider.center_sites[2].corner, (0.0, 0.0, 1.0))
        self.assertEqual(spider.center_sites[4].corner, (0.0, 0.0, 1.0))

    def test_pocket_margin(self):
        self.assertAlmostEqual(pocket_margin(DEF), 0.55)


class ValidateTest(unittest.TestCase):
    def _msg(self, **kw):
        with self.assertRaises(ValidationError) as cm:
            derive(dataclasses.replace(DEF, **kw))
        return str(cm.exception)

    def test_ranges(self):
        self.assertEqual(self._msg(core=2), "cubepuzzle: Core must be CoreSphere or CoreSpider, got 2")
        cases = [
            ("radial_clearance", 0.44, "RadialClearance must be from 0.45 to 0.6 mm, got 0.44"),
            ("side_clearance", 0.61, "SideClearance must be from 0.45 to 0.6 mm, got 0.61"),
            ("face_round", 2.4, "FaceRound must be from 2.5 to 3 mm, got 2.4"),
            ("inner_round", 6.1, "InnerRound must be from 5 to 6 mm, got 6.1"),
            ("center_inner_round", 3.9, "CenterInnerRound must be from 4 to 6 mm, got 3.9"),
            ("center_radial_gap", 0.41, "CenterRadialGap must be from 0.25 to 0.4 mm, got 0.41"),
            ("center_axial_gap", 0.2, "CenterAxialGap must be from 0.25 to 0.4 mm, got 0.2"),
            ("tile_bead", -0.1, "TileBead must be from 0 to 0.2 mm, got -0.1"),
            ("tile_bead", math.nan, "TileBead must be from 0 to 0.2 mm, got NaN"),
        ]
        for field, v, msg in cases:
            with self.subTest(field=field, v=v):
                self.assertEqual(self._msg(**{field: v}), "cubepuzzle: " + msg)

    def test_range_follows_face_round(self):
        self.assertEqual(self._msg(face_round=2.5, inner_round=5.6),
                         "cubepuzzle: InnerRound must be from 5 to 5.5 mm, got 5.6")

    def test_tolerance(self):
        validate(dataclasses.replace(DEF, radial_clearance=0.45 - 5e-10))

    def test_first_failing_field_wins(self):
        self.assertIn("RadialClearance", self._msg(radial_clearance=0.1, tile_bead=1.0))

    def test_junction_margin(self):
        # SideClearance 0.6 and InnerRound 5.0 give 0.15 (passes); only the range tolerance reaches below it.
        derive(dataclasses.replace(DEF, side_clearance=0.6))
        p = dataclasses.replace(DEF, side_clearance=0.6 + 9e-10, inner_round=5.0 - 9e-10)
        with self.assertRaises(ValidationError) as cm:
            derive(p)
        self.assertEqual(str(cm.exception),
                         "cubepuzzle: JunctionMargin must be at least 0.15 mm, got 0.1499999982000002")


class DeriveMessageTest(unittest.TestCase):
    """Each Derive check past the ranges, forced by patching what it reads; the message is the gallery's."""

    def _msg(self, p=DEF):
        with self.assertRaises(ValidationError) as cm:
            derive(p)
        return str(cm.exception)

    def test_j2_round(self):
        with mock.patch.object(validate_mod, "lobe_round", return_value=None):
            self.assertEqual(self._msg(), "cubepuzzle: the J2 round ends within 0.05 mm of the arm corner at 0.5 and "
                                          "at 0.55 mm")

    def test_center_bore_top(self):
        with mock.patch.object(validate_mod, "SLEEVE_FLANGE_RADIUS", 3.0):
            self.assertEqual(self._msg(), "cubepuzzle: CenterBoreTop must be at most 2.8 mm, got 2.85")

    def test_pocket_margin(self):
        with mock.patch.object(validate_mod, "pocket_margin", return_value=0.25):
            self.assertEqual(self._msg(), "cubepuzzle: pocket margin must be at least 0.5 mm, got 0.25")

    def test_rotations(self):
        bad = ((0.0, 0.0, 1.0), 90.0)
        with mock.patch.object(placement, "CENTER_ROTATIONS", (placement.CENTER_ROTATIONS[0], bad)
                               + placement.CENTER_ROTATIONS[2:]):
            self.assertEqual(self._msg(), "cubepuzzle: center rotation 1 maps the canonical direction to {0 0 -1}, "
                                          "want {0 0 1}")

    def test_center_site(self):
        site = dataclasses.replace(validate_mod.center_site(CORE_SPHERE, (0.0, 0.0, -1.0)), length=7.0)
        with mock.patch.object(validate_mod, "center_site", return_value=site):
            self.assertEqual(self._msg(), "cubepuzzle: center site 0: fastener site: length 7 is not a standard M2 "
                                          "length")

    def test_joint_site(self):
        a, b = validate_mod.joint_sites()
        with mock.patch.object(validate_mod, "joint_sites", return_value=(a, dataclasses.replace(b, cavity=1.0))):
            self.assertEqual(self._msg(), "cubepuzzle: joint site 1: fastener site: Cavity 1 must lie beyond the head "
                                          "pocket (2)")
            derive(dataclasses.replace(DEF, core=CORE_SPIDER))  # the spider core checks no joint sites

    def test_core_name(self):
        self.assertEqual((core_name(CORE_SPHERE), core_name(CORE_SPIDER), core_name(5)),
                         ("sphere", "spider", "CoreKind(5)"))



class PlacementTest(unittest.TestCase):
    """The placement frame from the dialog's two optional selections [the other add-ins' placement_frame]."""

    def test_default_has_no_placement(self):
        self.assertIsNone(DEF.placement)
        self.assertIsNone(placement_frame(None, None))

    def test_plus_z_at_the_origin_is_the_identity(self):
        self.assertEqual(frame_axes(placement_frame((0.0, 0.0, 0.0), (0.0, 0.0, 1.0))), frames.IDENTITY)
        self.assertEqual(frame_axes(placement_frame((0.0, 0.0, 0.0), None)), frames.IDENTITY)

    def test_origin_is_the_cube_center_and_axis_its_plus_z(self):
        for axis in ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, -3.0), (1.0, 2.0, 2.0)):
            w = frame_axes(placement_frame((5.0, -6.0, 7.0), axis))
            self.assertEqual(frames.apply(w, (0.0, 0.0, 0.0)), (5.0, -6.0, 7.0))
            n = frames.norm(axis)
            for got, want in zip(w[3], axis):
                self.assertAlmostEqual(got, want / n, places=12)
            # Right-handed and orthonormal.
            for got, want in zip(frames.cross(w[1], w[2]), w[3]):
                self.assertAlmostEqual(got, want, places=12)

    def test_axis_only_keeps_the_origin(self):
        w = frame_axes(placement_frame(None, (0.0, -1.0, 0.0)))
        self.assertEqual(w[0], (0.0, 0.0, 0.0))

    def test_bad_selections(self):
        with self.assertRaises(ValueError) as cm:
            placement_frame(None, (0.0, 0.0, 0.0))
        self.assertEqual(str(cm.exception), "placement axis must be a nonzero direction")
        with self.assertRaises(ValueError) as cm:
            placement_frame((math.inf, 0.0, 0.0), None)
        self.assertEqual(str(cm.exception), "placement origin must be a finite point")

    def test_placement_message(self):
        bad = Frame(u=(1.0, 0.0, 0.0), v=(2.0, 0.0, 0.0))
        with self.assertRaises(ValidationError) as cm:
            validate(dataclasses.replace(DEF, placement=bad))
        self.assertEqual(str(cm.exception), "cubepuzzle: invalid placement frame")
        # The gallery's inputs are checked first.
        with self.assertRaises(ValidationError) as cm:
            validate(dataclasses.replace(DEF, face_round=9.0, placement=bad))
        self.assertIn("FaceRound", str(cm.exception))

    def test_placement_does_not_change_the_dimensions(self):
        placed = dataclasses.replace(DEF, placement=placement_frame((1.0, 2.0, 3.0), (1.0, 1.0, 0.0)))
        self.assertEqual(derive(placed), derive(DEF))

    def test_conjugate_undoes_the_assembly_frame(self):
        # Fusion turns a transform G given for a body into W^-1 G W (knowledge/sketch-and-features.md "Move body");
        # conjugating first must give back the move, for every site move of the build.
        w = frame_axes(placement_frame((0.0, 0.0, 48.0), (1.0, 2.0, 2.0)))
        dm = derive(DEF)
        moves = [s.bolt_axes() for s in dm.center_sites + dm.joint_sites]
        moves += [placement.rotation_axes(r) for r in placement.CORNER_ROTATIONS]
        for move in moves:
            applied = frames.compose(frames.compose(frames.inverse(w), frames.conjugate(move, w)), w)
            for got, want in zip(applied, move):
                for g, x in zip(got, want):
                    self.assertAlmostEqual(g, x, places=9)

    def test_a_turned_move_is_displaced_without_the_conjugation(self):
        # knowledge/sketch-and-features.md: a move that turns the body comes out displaced by (R - I) times the
        # placement's translation (a body turned 180 degrees, placed at z = 48: 96 mm low).
        w = frame_axes(placement_frame((0.0, 0.0, 48.0), (0.0, 0.0, 1.0)))
        turn = frames.rotation((0.0, 1.0, 0.0), 180.0)
        naive = frames.compose(frames.compose(frames.inverse(w), turn), w)
        self.assertEqual(naive[0], (0.0, 0.0, -96.0))


if __name__ == "__main__":
    unittest.main()
