"""Dialog input table. Not geometry, but stdlib-only so it stays unit-testable."""

from __future__ import annotations

import dataclasses

from .params import CORE_SPHERE, CORE_SPIDER, DEFAULT_SUPPORT_LAYER_HEIGHT, DEFAULT_SUPPORT_SIDE_GAP, Params


@dataclasses.dataclass(frozen=True)
class InputSpec:
    id: str
    label: str
    field: str  # the Params field it sets
    default: float  # mm


# The core drop-down: (label, CoreKind), the default first.
CORE_INPUT_ID = "core"
CORE_LABEL = "Core"
CORE_CHOICES: tuple[tuple[str, int], ...] = (("Sphere (K)", CORE_SPHERE), ("Spider (S)", CORE_SPIDER))

# The gallery's length inputs in its order [params.go DefaultParams], then the support inputs.
INPUT_SPECS: tuple[InputSpec, ...] = (
    InputSpec("radial_clearance", "Radial clearance", "radial_clearance", 0.45),
    InputSpec("side_clearance", "Side clearance", "side_clearance", 0.45),
    InputSpec("face_round", "Face round", "face_round", 3.0),
    InputSpec("inner_round", "Inner round", "inner_round", 5.0),
    InputSpec("center_inner_round", "Center inner round", "center_inner_round", 6.0),
    InputSpec("center_radial_gap", "Center radial gap", "center_radial_gap", 0.25),
    InputSpec("center_axial_gap", "Center axial gap", "center_axial_gap", 0.25),
    InputSpec("tile_bead", "Tile bead", "tile_bead", 0.12),
    # Deviation: the gallery has no support inputs (docs/cubepuzzle/deviations.md in decad-converter).
    InputSpec("support_layer_height","Support layer height", "support_layer_height", DEFAULT_SUPPORT_LAYER_HEIGHT),
    InputSpec("support_side_gap", "Support side gap", "support_side_gap", DEFAULT_SUPPORT_SIDE_GAP),
)


def core_from_label(label: str) -> int:
    """The CoreKind of a drop-down label. Raises KeyError for an unknown label."""
    return dict(CORE_CHOICES)[label]


def params_from_values(core: int, values: dict[str, float]) -> Params:
    """Build Params from the drop-down's CoreKind and the dialog's lengths in mm.

    # Deviation: a length read back from Fusion (centimeters times ten) is rounded to 1e-9 mm, so the dialog's own
    default never fails a range check by one ulp (Crank Handle precedent)."""
    kwargs: dict[str, float] = {spec.field: round(float(values[spec.id]), 9) for spec in INPUT_SPECS}
    return Params(core=core, **kwargs)  # pyright: ignore[reportArgumentType]
