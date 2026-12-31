# Part of the decad-converter runtime. Do not edit in an add-in; change the converter and regenerate.
"""Stands for the gallery's internal/edgefinish, which walks a finished body's faces and edges. A plan has no body to
walk, so the edges are computed here and looked for again in Fusion. See docs/bearingdispenser/deviations.md."""

from . import GoError, checks, rim

MIN_CHAMFER = 0.5
LARGE_FACE_AREA = 400.0
LONG_EDGE_RUN = 20.0
ERR_NO_EDGE = GoError("no edge to chamfer")


def all_loops(loop, edges):
    """edgefinish.All."""
    return True


def long(keep):
    """edgefinish.Long: of the loops keep keeps, those of LONG_EDGE_RUN or more. It is the only filter supported."""
    if keep is not all_loops:
        raise GoError("edge finish: only Long(All) is supported")
    return "long"


def chamfer(ctx, body, normal, offsets, keep, size):
    """(the chamfered body, the number of edges, an error)."""
    if keep != "long":
        return None, 0, GoError("edge finish: only Long(All) is supported")
    if len(offsets) != 1:
        return None, 0, GoError("edge finish: only one plane per call is supported")
    if body.used:
        return None, 0, GoError("decad: a body that was used up")
    document = body.document
    normal = normal.unit()
    solid = checks.solids({"ops": document.ops})[body.number]
    plane, taken = rim.chosen(solid, normal, offsets[0], LARGE_FACE_AREA, LONG_EDGE_RUN)
    edges = rim.edges(solid, plane, taken)
    if not edges:
        # No step is made, but the add-in still looks in that plane and expects to find nothing to take.
        document.empty.append({"after": len(document.ops), "body": body.number, "normal": normal.list(),
                               "offset": offsets[0], "min_area": LARGE_FACE_AREA, "min_length": LONG_EDGE_RUN})
        return None, 0, GoError("edge finish: no edge to chamfer in the plane at %g" % offsets[0], ERR_NO_EDGE)
    body.used = True
    out = document.add("chamfer", "edgefinish.Chamfer", inputs=[body.number], normal=normal.list(),
                       offset=offsets[0], size=size, min_area=LARGE_FACE_AREA, min_length=LONG_EDGE_RUN, edges=edges)
    return out, len(edges), None
