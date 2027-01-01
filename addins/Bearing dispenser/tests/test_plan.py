# Part of the decad-converter runtime. Do not edit in an add-in; change the converter and regenerate.
"""The plan equals what real decad did at each recorded size, and decad agrees with its probe points."""

import math
import unittest

from load import gen, records, validate_cases, plan_for

PLAN_LIMIT = 1e-9
FIELDS = ("kind", "inputs", "output", "frame", "drawing", "sketch", "regions", "axis", "extent", "start", "up", "down",
          "taper", "radius", "shank", "height", "size", "matrix", "count", "instance")


def _turned(edge, at):
    """The angle of at round the arc's centre from its start, in the plane of start, centre and at."""
    centre = edge["centre"]
    a = [p - c for p, c in zip(edge["a"], centre)]
    d = [p - c for p, c in zip(at, centre)]
    cross = math.sqrt(sum(v * v for v in (a[1] * d[2] - a[2] * d[1], a[2] * d[0] - a[0] * d[2],
                                          a[0] * d[1] - a[1] * d[0])))
    return math.atan2(cross, sum(x * y for x, y in zip(a, d)))


def _samples(edge):
    """Points along an edge, its ends left out."""
    a, b = edge["a"], edge["b"]
    fractions = (0.03, 0.21, 0.5, 0.79, 0.97)
    if edge.get("centre") is None:
        return [[p + (q - p) * f for p, q in zip(a, b)] for f in fractions]
    centre, radius = edge["centre"], edge["radius"]
    u = [p - c for p, c in zip(a, centre)]
    # A planned arc names its middle; decad's lies between its ends, unless they are a half turn apart.
    towards = [m - c for m, c in zip(edge.get("middle") or [(p + q) / 2 for p, q in zip(a, b)], centre)]
    share = sum(x * y for x, y in zip(towards, u)) / radius ** 2
    across = [x - share * y for x, y in zip(towards, u)]
    size = math.hypot(*across)
    if size < 1e-6:
        return [a, b]
    v = [x / size * radius for x in across]
    sweep = _turned(edge, b)
    return [[c + p * math.cos(sweep * f) + q * math.sin(sweep * f) for c, p, q in zip(centre, u, v)]
            for f in fractions]


def _on(at, edge, limit=1e-3):
    a, b = edge["a"], edge["b"]
    if edge.get("centre") is None:
        d = [q - p for p, q in zip(a, b)]
        t = sum((x - p) * q for x, p, q in zip(at, a, d)) / sum(q * q for q in d)
        t = max(0.0, min(1.0, t))
        return math.dist(at, [p + q * t for p, q in zip(a, d)]) <= limit
    if abs(math.dist(at, edge["centre"]) - edge["radius"]) > limit:
        return False
    # On the shorter arc between the ends, which is what every chamfered arc here is.
    return _turned(edge, at) <= _turned(edge, b) + limit / edge["radius"]


class PlanTest(unittest.TestCase):
    def same(self, planned, recorded, where):
        if isinstance(recorded, dict):
            self.assertEqual(sorted(planned), sorted(recorded), where)
            for key in recorded:
                # A sketch's own regions are in Go's order in the record and sorted in the plan.
                theirs = sorted(recorded[key]) if key == "regions" and where.endswith(".sketch") else recorded[key]
                self.same(planned[key], theirs, "%s.%s" % (where, key))
        elif isinstance(recorded, list):
            self.assertEqual(len(planned), len(recorded), where)
            for i, (a, b) in enumerate(zip(planned, recorded)):
                self.same(a, b, "%s[%d]" % (where, i))
        elif isinstance(recorded, str):
            self.assertEqual(planned, recorded, where)
        else:
            self.assertAlmostEqual(planned, recorded, delta=PLAN_LIMIT, msg=where)

    def test_records_exist(self):
        self.assertTrue(records())

    def test_plan_matches_every_record(self):
        for record in records():
            with self.subTest(size=record["params"]):
                plan, _ = plan_for(record["params"])
                self.assertEqual(len(plan["ops"]), len(record["ops"]))
                for i, (planned, recorded) in enumerate(zip(plan["ops"], record["ops"])):
                    self.same({k: planned[k] for k in FIELDS if k in planned},
                              {k: recorded[k] for k in FIELDS if k in recorded}, "op %d" % i)
                self.assertEqual(plan["bodies"], record["bodies"])

    def test_points_match_decad(self):
        structure = gen("structure")
        for record in records():
            with self.subTest(size=record["params"]):
                _, expected = plan_for(record["params"])
                planned = [(p["point"], "Inside" if p["inside"] else "Outside") for p in expected[0]["probes"]]
                self.assertEqual(len(planned), len(record["probes"]))
                undecided = 0
                for (point, answer), (at, found) in zip(planned, record["probes"]):
                    self.same(point, at, "probe")
                    # decad does not answer for some points; it must never give the other answer.
                    if found == "Undecided":
                        undecided += 1
                        continue
                    self.assertEqual(found, answer, at)
                self.assertLessEqual(undecided, len(planned) * structure.MAX_UNDECIDED, "decad left too many points undecided")

    def test_named_points_match_the_plan(self):
        for record in records():
            with self.subTest(size=record["params"]):
                plan, expected = plan_for(record["params"])
                checks = gen("rt.checks")
                made = checks.solids(plan)
                point = gen("rt.r3").Vec
                for body, wanted in zip(plan["bodies"], expected):
                    for feature in wanted["named"]:
                        for at in feature["points"]:
                            self.assertEqual(made[body["body"]].inside(point(*at)), feature["inside"],
                                             (feature["name"], at))

    def test_a_size_between_two_recorded_ones(self):
        """No record helps here: the plan has to be made, and hold the named points, from the typed values alone."""
        sizes = [r["params"] for r in records()]
        test_entry = gen("model").TEST_ENTRY
        if test_entry:
            sizes = [s for s in sizes if s[test_entry]]  # the shorter build
        if len(sizes) < 2 or any(isinstance(v, str) for v in sizes[0].values()):
            self.skipTest("no sizes to go between")
        values = {k: round(0.37 * sizes[0][k] + 0.63 * sizes[1][k], 2) for k in sizes[0]}
        if "lever_bump" in values:
            values["lever_bump"] = 1.3
        self.assertEqual(gen().validate(values), "")
        plan, expected = gen().plan(values)
        made, point = gen("rt.checks").solids(plan), gen("rt.r3").Vec
        for body, wanted in zip(plan["bodies"], expected):
            for feature in wanted["named"]:
                for at in feature["points"]:
                    self.assertEqual(made[body["body"]].inside(point(*at)), feature["inside"], (feature["name"], at))

    def test_named_features_match_decad(self):
        """For each named feature, the first clear answer decad gives is the expected one, on its finished body and on
        any part of that body asked about before a join."""
        for record in records():
            if "named" not in record:
                self.skipTest("no named points")
            with self.subTest(size=record["params"]):
                plan, expected = plan_for(record["params"])
                self.decided(expected[0]["named"], record["named"], "body 0")
                planned = gen("rt.checks").part_checks(plan, expected)
                for part, recorded in zip(planned, record.get("parts") or []):
                    self.decided(part["features"], recorded["named"], "part %d" % part["body"])

    def decided(self, features, answers, where):
        answers, unclear = iter(answers), []
        for feature in features:
            found = [next(answers, None) for _ in feature["points"]]
            for point, answer in zip(feature["points"], found):
                self.assertIsNotNone(answer, "%s: no record of %s" % (where, feature["name"]))
                self.same(point, answer[0], feature["name"])
            clear = [answer for _, answer in found if answer in ("Inside", "Outside")]
            if not clear:
                unclear.append(feature["name"])
                continue
            want = "Inside" if feature["inside"] else "Outside"
            self.assertEqual(set(clear), {want}, "%s: %s" % (where, feature["name"]))
        self.assertIsNone(next(answers, None), "%s: a recorded point no feature has" % where)
        print("%s: decad decided %d of %d named features" % (where, len(features) - len(unclear), len(features)))

    def test_parts_match_decad(self):
        """The same comparison as for the first body, for each other body asked about."""
        for record in records():
            if not record.get("parts"):
                self.skipTest("no parts")
            with self.subTest(size=record["params"]):
                plan, expected = plan_for(record["params"])
                planned = gen("rt.checks").part_checks(plan, expected)
                total = undecided = 0
                for part, recorded in zip(planned, record["parts"]):
                    self.assertEqual(part["body"], recorded["body"])
                    self.assertEqual(len(part["probes"]), len(recorded["probes"]))
                    for probe, (at, found) in zip(part["probes"], recorded["probes"]):
                        self.same(probe["point"], at, "probe")
                        total += 1
                        if found == "Undecided":
                            undecided += 1
                            continue
                        self.assertEqual(found, "Inside" if probe["inside"] else "Outside", at)
                    print("part %d: decad left %d of %d points undecided" % (
                        recorded["body"], sum(a == "Undecided" for _, a in recorded["probes"]), len(part["probes"])))
                self.assertLessEqual(undecided, total * gen("structure").MAX_UNDECIDED)
                print("parts together: decad left %d of %d points undecided" % (undecided, total))

    def test_broken_shapes_are_refused(self):
        features = gen("features")
        record = records()[0]
        plan, expected = plan_for(record["params"])
        broken = features.broken(plan)
        if not broken:
            self.skipTest("no broken shapes")
        for name, wrong in broken.items():
            with self.subTest(shape=name):
                made = gen("rt.checks").solids(wrong)
                point = gen("rt.r3").Vec
                failed = [f["name"] for body, wanted in zip(wrong["bodies"], expected) for f in wanted["named"]
                          if made[body["body"]].inside(point(*f["points"][0])) != f["inside"]]
                probes = [p for body, wanted in zip(wrong["bodies"], expected) for p in wanted["probes"]
                          if made[body["body"]].inside(point(*p["point"])) != p["inside"]]
                self.assertTrue(failed or probes, "no point notices " + name)

    def test_chamfer_edges_match_decad(self):
        """The planned edges and the edges decad chose cover each other."""
        rows = 0
        for record in records():
            with self.subTest(size=record["params"]):
                plan, _ = plan_for(record["params"])
                for planned, recorded in zip(plan["ops"], record["ops"]):
                    if planned["kind"] != "chamfer":
                        continue
                    rows += 1
                    for edge in recorded["edges"]:
                        for at in _samples(edge):
                            self.assertTrue(any(_on(at, other) for other in planned["edges"]),
                                            "decad chose an edge at %s that is not planned" % (at,))
                    for edge in planned["edges"]:
                        for at in _samples(edge):
                            self.assertTrue(any(_on(at, other) for other in recorded["edges"]),
                                            "the planned edge at %s is not one decad chose" % (at,))
                    print("chamfer at %g: %d planned pieces, %d decad edges" % (
                        planned["offset"], len(planned["edges"]), len(recorded["edges"])))
        if not rows:
            self.skipTest("no chamfer")

    def test_every_flat_face_is_listed(self):
        """A flat face the list leaves out would fail a correct build in Fusion. Here every plane is searched for faces
        the way a rim is, which finds any face however small."""
        checks, rim, point = gen("rt.checks"), gen("rt.rim"), gen("rt.r3").Vec
        record = records()[0]
        plan, expected = plan_for(record["params"])
        made = checks.solids(plan)
        for body, wanted in zip(plan["bodies"], expected):
            solid = made[body["body"]]
            listed = {checks.Surface("plane", point(*s["origin"]), point(*s["axis"])).key()
                      for s in wanted["surfaces"] if s["kind"] == "plane"}
            carriers = {s.key(): s for part in checks.leaves(solid) for s, _ in part.patches() if s.kind == "plane"}
            for key, surface in carriers.items():
                if key in listed:
                    continue
                for normal in (surface.axis, surface.axis.scale(-1)):
                    plane = rim.Plane2(normal, surface.origin.dot(normal))
                    with self.subTest(body=body["body"], plane=surface.data()):
                        self.assertEqual([p.middle() for p in rim.boundary(solid, plane)], [])

    def test_validate_matches_go(self):
        for case in validate_cases():
            with self.subTest(values=case["values"]):
                choices = {f["name"] for f in gen("model").FIELDS if "choices" in f}
                values = {k: v if k in choices else float(v) for k, v in case["values"].items()}
                self.assertEqual(gen().validate(values), case["error"])


if __name__ == "__main__":
    unittest.main()
