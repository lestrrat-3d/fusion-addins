"""Check the stock-to-split and seating moves without a Fusion session."""

import math
from types import SimpleNamespace
import unittest
from unittest import mock

import _glue
from gen import frames
from gen.params import default_params


class SlidingFramesTest(unittest.TestCase):
    def test_edge_and_corner_return_both_bodies_to_their_stock_frames(self):
        split = _glue.load("parts_sliding")
        ctx = SimpleNamespace(p=default_params())
        pairs = (
            (split.build_assembled_edge, "build_edge", 25.50, (0, -1, -1), (1, 0, 0), (12, 19, 20, 11)),
            (split.build_assembled_corner, "build_corner", 28.85, (-1, -1, -1), (2, -1, -1), (25, 26, 24, 15)),
        )
        for build, stock_name, plane, normal, slide, dims in pairs:
            with self.subTest(stock=stock_name):
                stock, cap, carrier = object(), object(), object()
                with (mock.patch.object(split.parts_pieces, stock_name, return_value=stock) as stock_builder,
                      mock.patch.object(split, "_split", return_value=(cap, carrier)) as make_pair,
                      mock.patch.object(split.fusion, "move", side_effect=lambda ctx, b, f, name: b) as move):
                    self.assertEqual(build(ctx), (cap, carrier))
                stock_builder.assert_called_once_with(ctx)
                frame = make_pair.call_args.args[2]
                self.assertEqual(make_pair.call_args.args, (ctx, stock, frame, *dims))
                self.assertAlmostEqual(frames.norm(frame[0]), plane)
                self.assertTrue(all(math.isclose(a, b) for a, b in zip(frame[1], frames.unit(slide))))
                self.assertTrue(all(math.isclose(a, b) for a, b in zip(frame[3], frames.unit(normal))))
                self.assertAlmostEqual(frames.dot(frames.cross(frame[1], frame[2]), frame[3]), 1.0)
                self.assertEqual([c.args[1:3] for c in move.call_args_list], [(cap, frame), (carrier, frame)])

    def test_shared_rail_and_track_extend_to_the_corner_end(self):
        split = _glue.load("parts_sliding")
        ctx = object()
        with (mock.patch.object(split, "_prism_in_frame", return_value=object()) as prism,
              mock.patch.object(split, "_box", return_value=object()) as box,
              mock.patch.object(split.fusion, "join"), mock.patch.object(split.fusion, "intersect")):
            split._rail(ctx, 15)
            split._track(ctx, 15)
        self.assertAlmostEqual(prism.call_args_list[0].args[2], 22.25)
        self.assertAlmostEqual(prism.call_args_list[-1].args[2], 21.65)
        self.assertEqual(box.call_args.args[1:3], (6.62, 15))
