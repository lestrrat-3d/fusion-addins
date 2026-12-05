"""Build the gallery centerline and sweep a circular wire section along it."""

import math

import adsk.core
import adsk.fusion

from ...lib import addinkit as futil


def require(value, step):
    if not value:
        raise RuntimeError(f"torsionspring: {step} failed")
    return value


def point(x, y, z):
    return adsk.core.Point3D.create(x, y, z)


def sample(edge):
    evaluator = edge.evaluator
    ok, low, high = evaluator.getParameterExtents()
    require(ok, "read helix parameter range")
    ok, a = evaluator.getPointAtParameter(low)
    require(ok, "read helix start")
    ok, b = evaluator.getPointAtParameter(high)
    require(ok, "read helix end")
    ok, da = evaluator.getFirstDerivative(low)
    require(ok, "read helix start tangent")
    ok, db = evaluator.getFirstDerivative(high)
    require(ok, "read helix end tangent")
    if a.z > b.z:
        a, b, da, db = b, a, db, da
    if da.z < 0:
        da.scaleBy(-1)
    if db.z < 0:
        db.scaleBy(-1)
    require(da.normalize(), "normalize start tangent")
    require(db.normalize(), "normalize end tangent")
    return a, b, da, db


def offset(p, v, distance):
    return point(p.x + distance * v.x, p.y + distance * v.y, p.z + distance * v.z)


def line_wire(manager, a, b):
    line = require(adsk.core.Line3D.create(a, b), "create leg line")
    body, edges = manager.createWireFromCurves([line])
    require(body and len(edges) == 1, "create leg wire")
    return body


def build(design, p):
    p.validate()
    if design.designType != adsk.fusion.DesignTypes.ParametricDesignType:
        raise RuntimeError("torsionspring: enable design history before building")
    manager = adsk.fusion.TemporaryBRepManager.get()
    helix = require(manager.createHelixWire(point(0, 0, 0), adsk.core.Vector3D.create(0, 0, 1),
                                           point(p.radius / 10, 0, 0), p.pitch / 10, p.turns, 0),
                    "create helix")
    require(helix.edges.count == 1, "read helix edge")
    start, end, tangent, _ = sample(helix.edges.item(0))
    # The reference does not define the helix winding sign. Read it and mirror if necessary.
    if (tangent.y < 0) != p.left_hand:
        matrix = adsk.core.Matrix3D.create()
        require(matrix.setCell(1, 1, -1), "set winding reflection")
        require(manager.transform(helix, matrix), "reflect helix winding")
        start, end, tangent, _ = sample(helix.edges.item(0))
    require((tangent.y < 0) == p.left_hand, "verify helix winding")
    start, end, t0, t1 = sample(helix.edges.item(0))
    lower_tip = offset(start, t0, -p.lower_leg_length / 10)
    upper_tip = offset(end, t1, p.upper_leg_length / 10)
    lower = line_wire(manager, lower_tip, start)
    upper = line_wire(manager, end, upper_tip)

    occurrence = require(design.rootComponent.occurrences.addNewComponent(adsk.core.Matrix3D.create()),
                         "create spring component")
    comp = occurrence.component
    comp.name = "Torsion spring"
    try:
        # Fusion uses a base feature to persist the generated path; see docs/torsionspring/deviations.md.
        base = require(comp.features.baseFeatures.add(), "create path base feature")
        require(base.startEdit(), "edit path base feature")
        try:
            for wire in (lower, helix, upper):
                require(comp.bRepBodies.add(wire, base), "persist centerline wire")
        finally:
            require(base.finishEdit(), "finish path base feature")
        # Source bodies returned while editing are replaced by result bodies after finishing the base feature.
        require(base.bodies.count == 3, "find persisted centerline wires")
        wires = [require(base.bodies.item(i), "read persisted centerline wire") for i in range(3)]
        edges = [require(wire.edges.item(0), "read centerline edge") for wire in wires]
        _, _, persisted_tangent, _ = sample(edges[1])
        require((persisted_tangent.y < 0) == p.left_hand, "verify persisted helix winding")
        curves = adsk.core.ObjectCollection.create()
        for edge in edges:
            require(curves.add(edge), "collect path edge")
        path = require(comp.features.createPath(curves, False), "create connected sweep path")

        # The section follows the path because Fusion needs the leg to define its normal plane; see deviations.md.
        # The lower wire's edge orientation is implementation-defined; select the tip end by position.
        ev = edges[0].evaluator
        ok, lo, hi = ev.getParameterExtents()
        require(ok, "read lower leg range")
        ok, first = ev.getPointAtParameter(lo)
        require(ok, "read lower leg start")
        fraction = 0 if first.distanceTo(lower_tip) < first.distanceTo(start) else 1
        plane_input = comp.constructionPlanes.createInput()
        require(plane_input.setByDistanceOnPath(edges[0], adsk.core.ValueInput.createByReal(fraction)),
                "define wire section plane")
        plane = require(comp.constructionPlanes.add(plane_input), "create wire section plane")
        sketch = require(comp.sketches.add(plane), "create wire section sketch")
        center = sketch.modelToSketchSpace(lower_tip)
        require(sketch.sketchCurves.sketchCircles.addByCenterRadius(center, p.wire_diameter / 20),
                "create wire section circle")
        require(sketch.profiles.count == 1, "find wire section profile")
        sweep = comp.features.sweepFeatures
        sweep_input = require(sweep.createInput(sketch.profiles.item(0), path,
                                               adsk.fusion.FeatureOperations.NewBodyFeatureOperation),
                              "define sweep")
        feature = require(sweep.add(sweep_input), "sweep spring wire")
        require(feature.bodies.count == 1, "find swept body")
        body = feature.bodies.item(0)
        require(body.isSolid, "verify spring is solid")
        require(body.lumps.count == 1 and body.lumps.item(0).shells.count == 1,
                "verify spring has one lump and shell")
        body.name = "Spring"
        for wire in wires:
            wire.isLightBulbOn = False
        sketch.isLightBulbOn = False
        plane.isLightBulbOn = False
        # Fusion has no Decad separation certificate; the sweep and solid checks are the closest available checks.
        # See docs/torsionspring/deviations.md in decad-converter.
        expected = math.pi * (p.wire_diameter / 20) ** 2 * (
            (p.lower_leg_length + p.upper_leg_length) / 10
            + p.turns * math.hypot(2 * math.pi * p.radius / 10, p.pitch / 10))
        volume = body.physicalProperties.volume
        require(abs(volume - expected) <= max(expected * 0.01, 1e-9), "verify spring volume")
        futil.log(f"torsionspring summary bodies=1 solid=1 volume_cm3={volume:.8g} "
                  f"expected_cm3={expected:.8g} left_hand={p.left_hand}", force_console=True)
    except Exception:
        occurrence.deleteMe()
        raise
