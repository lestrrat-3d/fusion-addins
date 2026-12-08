"""Fixed dimensions of the cube puzzle, in mm.

Own copy of the constants of decad-gallery models/cubepuzzle: params.go (exported and unexported), pieces.go, core.go
and stack.go. Names follow the Go code in upper snake case.
"""

from __future__ import annotations

# params.go, exported
PITCH = 19.0  # layer pitch
HALF_SIZE = 28.5  # cube half-width
CORNER_INNER = 10.0  # corner block inner faces
EDGE_HALF_LENGTH = 9.25  # edge and center blocks span +-9.25 across their layer
LAYER_INNER = 9.75  # edge and center block inner faces
RIN = 21.0  # inner face of feet and tongues
RU = 23.5  # underside of every block
FOOT_PLANE = 5.0  # corner foot boundary planes
FOOT_ROUND = 2.0  # round of the foot octant's three meeting edges
TONGUE_TIP = 5.0  # tongue tip plane distance from the face axis
CENTER_TUBE_RADIUS = 4.5  # center tube outer radius
CENTER_CUT = 22.0  # center block kept only at a >= 22.0
SEAT = 15.0  # axial position of each core seat face
K_BORE_RADIUS = 4.95  # K bore radius
SLEEVE_JOURNAL_RADIUS = 2.2  # sleeve journal radius
SLEEVE_FLANGE_RADIUS = 3.2  # sleeve flange radius
SLEEVE_FLANGE_START = 22.6  # flange underside, axial
SLEEVE_TOP = 25.8  # flange top and bolt head top, axial
TILE_THICKNESS = 2.0  # tile thickness
TILE_HALF = 5.65  # tile half-width
TILE_CORNER_RADIUS = 2.4  # tile plan corner radius
TILE_TOP_CHAMFER = 0.3  # chamfer of the tile's visible-face loop
POCKET_HALF = 5.70  # pocket half-width
POCKET_CORNER_RADIUS = 2.45  # pocket corner radius
POCKET_DEPTH = 2.05  # pocket depth
BEAD_LEVEL = 0.6  # bead and groove center height
COUNTERBORE_RADIUS = 3.65  # center counterbore radius
CHAIN_TOLERANCE = 0.01  # document chain tolerance (not used: no Fusion counterpart)
CENTER_BOLT_LENGTH = 18.0  # M2 x 18
JOINT_BOLT_LENGTH = 25.0  # M2 x 25, K core only
CORNER_ROOT_ROUND = 0.5  # J1 blend radius: corner column root on Rout
J1_MAX_INNER_ROUND = 5.08  # J1 round box: largest InnerRound; above it J1 stays sharp
J1_MAX_RADIAL_CLEARANCE = 0.54  # J1 round box: largest RadialClearance; above it J1 stays sharp
LOBE_ROOT_ROUND = 0.5  # J2 blend radius: edge slab face to the Ru lobe underside
LOBE_ROOT_ROUND_WIDE = 0.55  # J2 blend radius where LOBE_ROOT_ROUND would end at the arm corner (MAX)
ARM_ROOT_ROUND = 0.8  # J3 blend radius: edge neck face to the Rout arm top

# Add-in only: limits of the printed pocket supports
MIN_SUPPORT_SIZE = 0.1  # smallest support width and height the dialog accepts
MIN_SUPPORT_RADIUS = 0.01  # a smaller support corner radius is drawn sharp

# params.go, unexported
LOBE_TIE_MARGIN = 0.05  # least distance the J2 round ends past the arm corner
RANGE_TOLERANCE = 1e-9  # permissive tolerance of every inequality
MIN_JUNCTION_MARGIN = 0.15  # smallest JunctionMargin
MIN_POCKET_MARGIN = 0.5  # smallest margin of a pocket inside the flat region
CENTER_CAVITY_OFFSET = 13.0  # SleeveTop less this is a center site's Cavity
JOINT_CAVITY = 25.1  # joint site Cavity
JOINT_HEAD_HEIGHT = 13.5  # joint head top z
JOINT_OFFSET = 7.5  # joint axis x and y
BORE_TOP_LEG = 0.4  # CenterBoreTop less CenterBoreRadius
DIRECTION_TOLERANCE = 1e-12  # rotation check

# junctions.go
JUNCTION_MATCH = 0.05  # how far a held edge end may lie from its closed-form point

# blocks.go / steps.md section 3: block sizes in the local frame
BLOCK_CORNER = 18.5  # corner block [0, 18.5]^3
BLOCK_HEIGHT = 18.75  # edge and center block height
FOOT_FAR = 40.0  # FootOct and SlabBox far faces at -40

# pieces.go
BARREL_HALF_WIDTH = 9.75  # BarrelX planes lie 0.5 outside the block's +-9.25 faces
BARREL_OVERRUN = 1.0  # each cone line extends this far past the circle
CUTTER_FLOOR = 9.0  # CenterCutter bottom, 0.75 below the block's inner face
CUTTER_RADIUS = 14.0  # CenterCutter outer cylinder, outside the block's plan corners
BORES_FLOOR = 14.0  # Bores start, 1.25 below the tube end
ROOT_ROUND = 0.5  # center root round
TIP_ROUND = 0.75  # tongue tip side rounds
CHAMFER_LEG = 0.6  # tube-end outer chamfer leg
TUBE_END_INNER = 3.9  # rho of the tube-end chamfer's lower end
POCKET_BORE_CLEAR = 0.5  # Bores top lies this far inside the pocket tool
ARM_BOX_NEAR = -4.0  # ArmBlob box faces at y, z = -4
ARM_BOX_FAR = -24.0  # ArmBlob box faces at y, z = -24

# core.go
SEAM_ROOF_START = 15.8  # the teardrop roof prism starts here along the seam axis
BORE_FLOOR_ROUND = 0.5  # R0.5 floor round of every bore and counterbore
BORE_REACH = 1.0  # a bore revolve ends this far past RK
ROOF_REACH = 1.5  # a roof prism ends this far past RK
JOINT_BORE_RADIUS = 3.2  # joint counterbore radius
JOINT_UPPER_FLOOR = 13.5  # upper counterbore floor z
JOINT_LOWER_FLOOR = -13.6  # lower counterbore floor z
SEAM_CHAMFER = 0.5  # seam rim chamfer and teardrop chamfers
NUT_CAVITY_ROUND = 0.5  # R0.5 round of a nut cavity tool's cap loops
JOINT_NUT_DEPTH = 3.0  # depth of the joint nut pocket
FRUSTUM_TRUNCATION = 1.32  # the blunting cone is cut off at this radius
KEY_POCKET_LONG = 6.2
KEY_POCKET_SHORT = 3.2
KEY_POCKET_ROUND = 1.05
KEY_POCKET_REACH = 1.0  # key pocket starts this far past the seam
KEY_POCKET_DEPTH = 2.2  # key pocket depth into the half
KEY_LONG = 6.0
KEY_SHORT = 3.0
KEY_ROUND = 0.95
KEY_HEIGHT = 4.2
KEY_CHAMFER = 0.55
SPIDER_SLOT = 17.0  # keyhole slot reaches this far from the axis
SPIDER_EDGE = 15.0  # spider flats lie at +-15
SPIDER_BOX_REACH = 17.0  # cutting boxes reach this far
# The roof polygon in (across, height), head to tail [core.go drawRoof].
ROOF_POLYGON: tuple[tuple[float, float], ...] = (
    (-3.6, -1.0), (3.6, -1.0), (3.6, 3.825), (1.0, 6.425), (-1.0, 6.425), (-3.6, 3.825),
)
# The spider blank's profile in (rho, z) [core.go drawSpider].
SPIDER_PROFILE: tuple[tuple[float, float], ...] = (
    (0.0, -15.0), (6.0, -15.0), (16.0, -5.0), (16.0, 5.0), (6.0, 15.0), (0.0, 15.0),
)

# stack.go
SLEEVE_BORE_RADIUS = 1.3  # sleeve bore: M2 clearance 2.6 across
SLEEVE_ROUND = 0.5  # journal and flange round
SLEEVE_POCKET_DEEP = 2.0  # head pocket depth
