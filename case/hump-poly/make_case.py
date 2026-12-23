"""Low-poly hump-back case for the JC3248W535 (Guition 3.5", ESP32-S3): one printed part, its own stand.

Forked from ../hump-warp: the same lopsided hump, cut into flat polygons with sharp edges. Three of its
sides are feet, leaning in by 90 - SCREEN_DEG and starting just behind the front (FOOT_AT) so the
case can't fall on its face:
  - the bottom, for standing in landscape;
  - the top, for landscape upside down (turn the picture with Settings > Rotation);
  - the -X end (right, seen from behind), for standing in portrait with the USB socket at the bottom.
The rest is the convex hull of the body, the rear face (REAR) and a few points between them (PEAKS),
so every side is a flat facet. Move a point and the facets follow. The USB socket faces straight back,
just above the portrait foot, so a slot (SLOT) runs through that foot and out of the rear face: the way
in for the plug, and for the cable out along the desk.

Build it with
    /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python make_case.py
(writes case.stl and s3_case.blend next to this file), or inside an open Blender:
    p = ".../make_case.py"; exec(open(p).read(), {"__file__": p})      (writes case.stl only)
1 Blender unit = 1 mm.

Print: flat on the hump's rear face, screen opening up, exactly as case.stl loads. No supports,
0.2 mm layers. The hump is open to the screen pocket, so it has no ceiling; no facet leans
out more than about 45 degrees; the screw seats have a stepped roof so their holes are never printed in mid-air.

How it mounts (the seller's "slot method", JC3248W535EN/3-Structure_Diagram): the module
drops into the pocket until the glass sits RIM_H below the rim, and the four short screws from behind go
into the module's own corner bosses. The screws sit deep: use a thin magnetic screwdriver. A
speaker must be plugged in before the module goes in.

Board numbers and their sources: see ../standard-tilt/make_case.py.
Local frame: viewed from the FRONT, X right, Y up, Z out of the glass; z = 0 is the glass front.
"""
import importlib, itertools, math, os, sys
import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.path.expanduser("~/s3/case/hump-poly")
sys.path.insert(0, HERE)
import cadlib as L
importlib.reload(L)

# ------------------------------------------------------------ board (seller)
BW, BH = 94.5, 62.0                  # module outline
BOARD_R = 4.0                        # pocket corner radius (smaller than the module's = always fits)
BOSSES = [(sx * 42.15, sy * 26.15) for sx in (-1, 1) for sy in (-1, 1)]
USB_C = (-35.2, 4.9)                 # faces straight back, long axis along Y
BTN_BOOT, BTN_RST = (32.7, -17.5), (36.2, -17.7)
BTN_BATT = (-31.1, 24.5)             # battery on/off
GLASS_TO_BOSS = 7.5                  # (measured) glass front -> back face of a corner boss
GLASS_TO_BACK = 11.0                 # (measured) glass front -> back face of the housing

# --------------------------------------------------------------------- case
LAYER = 0.2              # print layer height
SCREEN_DEG = 75.0        # screen to desk, both ways up
HUMP_D = 34.0            # depth behind the body, whole layers. This is how far back the feet reach: more = steadier
# the rear face's corners (x, y), anticlockwise from the front; None = on the bottom or
# the -X foot, TOP = on the top one. The -X foot is wide at the back, so that it reaches it on both sides of the slot
TOP = math.inf
REAR = ((-33.0, None), (20.9, None), (34.0, -14.0), (23.0, 15.1), (5.0, TOP), (-33.0, TOP), (None, 19.5), (None, -19.5))
# the corners between the rear face and the body: (x, y, depth behind the body)
PEAKS = ((19.5, 21.5, 26.0), (28.5, 26.4, 13.0))
# the big facet at the +X end: two of the rear face's corners, then two further up, the first with its
# depth; the last one's depth follows, so that the four lie in one plane
SHARD = ((34.0, -14.0), (23.0, 15.1), (49.3, 21.7, 5.6), (44.0, -6.2))
# the slot for the USB plug, seen from the front: y0, y1, how far in from the foot it reaches on the rear
# face (room for a finger behind the plug), and how far behind the glass it starts, with a 45 degree roof
SLOT = (-5.4, 15.2, -19.0, 25.0)
CL = 1.25                # pocket clearance per side (0.75 printed too close to the board)
WALL = 2.0               # the hump
RIM = 3.0                # the frame: edge of the glass -> outer edge of the case, on all four sides (1.75 of it is wall)
RIM_H = 0.9              # the rim stands this far above the glass, to protect its edge (whole layers)
FOOT_AT = 2.8            # how far behind the glass the feet start. Nearer = steadier, but they cut in closer to the module
FOOT_WALL = 1.25         # between the module's pocket and the feet
BACK_GAP = 0.7           # housing back -> the guide tubes and the top of the hump
CORNER_CUT = 3.0         # the outer corners are cut off flat, this far along each side
BED_CHAMFER = (0.4, 0.6) # inset and height along the feet's rear edges, against elephant's foot
FRONT_CUT = 0.6          # chamfer along the front outer edge
LIP_CUT = 0.4            # chamfer along the pocket's lip, round the glass

SCREW_CLEAR_D = 3.4
SCREW_HEAD_D = 8.0       # head recess (measured on the real screws)
SCREW_L = 3.0            # under the head to the tip (measured)
SCREW_WEB = 1.0          # plastic between the head and the boss; the screw bites SCREW_L - SCREW_WEB
CUP_D = SCREW_HEAD_D + 2 * 1.2       # the screw columns, up to just behind the module
BASE_D = 9.1             # their tops, beside the module's housing: the seller's own tab size (Slot method 1 .dxf, r 4.55)
BASE_LEAD = 0.8          # chamfer on the top edge: guides the housing down past the base. Keep
                         # BASE_D / 2 + CL - BASE_LEAD < 5.5, the housing's scoop radius
BASE_TIE = 2.0           # how far inward of the boss centre its tie to the walls starts
NOTCH_AT = -1.8          # how far behind the body the screw holes open out through the feet

PIN_D = 3.0              # guide tubes to BOOT / RST / battery switch, for a paper clip
TUBE_D = PIN_D + 4.0

# ------------------------------------------------------------------- derived
PX, PY = BW / 2 + CL, BH / 2 + CL
W, H = BW + 2 * RIM, BH + 2 * RIM
Z_FRONT = RIM_H
Z_IN = -GLASS_TO_BACK - BACK_GAP      # just behind the module
Z_BACK = Z_IN - WALL                  # where the body ends and the hump starts
T = math.tan(math.radians(90.0 - SCREEN_DEG))
S, C = math.sin(math.atan(T)), math.cos(math.atan(T))
Z_REAR = Z_BACK - HUMP_D
Z_HEAD = -GLASS_TO_BOSS - SCREW_WEB

L.GROUP = "case"
L.setup_scene()
L.clear("case")
boolean, rbox, cyl = L.boolean, L.rbox, L.cyl

# ----------------------------------------------------------------- the shell
def body(z, d=0.0):
    """Corners of the body at depth z, d mm inside its sides. From FOOT_AT back, the bottom, the top
    and the -X end lie in the foot planes."""
    s, c = min(z + FOOT_AT, 0.0), CORNER_CUT - d * (2 - math.sqrt(2))
    x0, x1, y0, y1 = -W / 2 - s * T + d, W / 2 - d, -H / 2 - s * T + d, H / 2 + s * T - d
    return [(x0 + c, y0, z), (x1 - c, y0, z), (x1, y0 + c, z), (x1, y1 - c, z),
            (x1 - c, y1, z), (x0 + c, y1, z), (x0, y1 - c, z), (x0, y0 + c, z)]

def rear(z, d=0.0):
    """Corners of the rear face, d mm in from the feet, or its feet's corners further up at z."""
    x0, y0 = -W / 2 - (z + FOOT_AT) * T + d, -H / 2 - (z + FOOT_AT) * T + d
    return [(x0 if x is None else x, y0 if y is None else -y0 if y == TOP else y, z) for x, y in REAR
            if z == Z_REAR or None in (x, y) or y == TOP]

s1, s2, s3 = (Vector((*p[:2], Z_BACK - (p[2] if len(p) > 2 else HUMP_D))) for p in SHARD[:3])
shard_n = (s2 - s1).cross(s3 - s1).normalized()
shard_n *= -math.copysign(1, shard_n.z)                # out of the case, so towards the rear
x, y = SHARD[3]
shard = [s1, s2, s3, Vector((x, y, s1.z - (shard_n.x * (x - s1.x) + shard_n.y * (y - s1.y)) / shard_n.z))]
peaks = [(x, y, Z_BACK - s) for x, y, s in PEAKS] + shard
case = L.hull("Case", rear(Z_REAR, BED_CHAMFER[0]) + rear(Z_REAR + BED_CHAMFER[1]) + peaks + body(Z_BACK) + body(-FOOT_AT) +
              body(Z_FRONT - FRONT_CUT) + body(Z_FRONT, FRONT_CUT))

# the hump's hollow: every side of the outside moved in by WALL, and what those planes enclose
ob = L.hull("planes", rear(Z_REAR) + peaks + body(Z_BACK) + body(-FOOT_AT) + body(Z_FRONT - FRONT_CUT))
planes = []              # (normal, distance): inside is normal . p <= distance
for f in ob.data.polygons:
    n, k = f.normal.copy(), f.normal.dot(f.center) - WALL
    if n.z < 0.9 and not any((n - m).length < 1e-3 and abs(k - j) < 1e-2 for m, j in planes):
        planes.append((n, k))
bpy.data.objects.remove(ob, do_unlink=True)
for n, k in (((1, 0, 0), PX), ((-1, 0, 0), PX), ((0, 1, 0), PY), ((0, -1, 0), PY)):
    planes.append((Vector(n), k - 0.05))               # within the pocket's walls, but not on them
planes.append((Vector((0, 0, 1)), Z_IN + 0.5))
hollow = []
for (n1, k1), (n2, k2), (n3, k3) in itertools.combinations(planes, 3):
    det = n1.dot(n2.cross(n3))
    if abs(det) > 1e-4:
        p = (n2.cross(n3) * k1 + n3.cross(n1) * k2 + n1.cross(n2) * k3) / det
        if all(n.dot(p) <= k + 1e-4 for n, k in planes) and not any((p - q).length < 1e-3 for q in hollow):
            hollow.append(p)
inside = L.hull("cut_inside", hollow)

# the module's pocket; its corners stay round, like the module's
R_IN, g = BOARD_R + CL, LIP_CUT + 1.0
boolean(inside, L.rrect_loft("pocket", [(2 * PX, 2 * PY, R_IN, Z_IN), (2 * PX, 2 * PY, R_IN, Z_FRONT - LIP_CUT),
                                       (2 * (PX + g), 2 * (PY + g), R_IN + g, Z_FRONT + 1.0)]), 'UNION')

# behind the glass the feet cut in under the module: keep FOOT_WALL there
boolean(inside, L.hull("footwall", body(Z_REAR - 5.0, FOOT_WALL) + body(-FOOT_AT, FOOT_WALL) + body(Z_FRONT + 2.0, FOOT_WALL)), 'INTERSECT')

# what stays standing in the hollow: screw columns up to the corner bosses, each run into the two
# walls of its corner, and the guide tubes. Both reach down to the rear face.
# The housing's corners are scooped out round each boss (r ~5.5), and a column that catches the
# scoop's edge holds the whole board up by 3.5 mm (the first no-tilt print). So beside the housing
# each one is round and slimmer, with a chamfer that guides the board down from any offset the
# pocket allows, and its tie to the walls starts only BASE_TIE inward of the boss centre
for x, y in BOSSES:
    sx, sy = math.copysign(1, x), math.copysign(1, y)
    x0, x1 = abs(x) - CUP_D / 2, PX + 8.0
    y0, y1 = abs(y) - CUP_D / 2, PY + 8.0
    boolean(inside, rbox("column", sx * (x0 + x1) / 2, sy * (y0 + y1) / 2, x1 - x0, y1 - y0, CUP_D / 2,
                         Z_REAR, Z_IN - LAYER), 'DIFFERENCE')      # a layer below the pocket's floor: level with it leaves slivers
    z0, z1, k = Z_IN - LAYER - 0.3, -GLASS_TO_BOSS, BASE_LEAD
    boolean(inside, L.hull("base", [p for d, z in ((BASE_D, z0), (BASE_D, z1 - k), (BASE_D - 2 * k, z1))
                                    for p in L.rrect_pts(x, y, d, d, d / 2, z, 18)]), 'DIFFERENCE')   # 18: with 16, a corner meets the hump's edge and leaves a sliver
    tie = [(x1, y1), (abs(x) - BASE_TIE, y1), (abs(x) - BASE_TIE, abs(y)), (abs(x), abs(y) - BASE_TIE), (x1, abs(y) - BASE_TIE)]
    boolean(inside, L.hull("base_tie", [(sx * u, sy * v, z) for u, v in tie for z in (z0, z1)]), 'DIFFERENCE')
TUBES = ((BTN_BOOT, BTN_RST), (BTN_BATT,))
for btns in TUBES:
    pts = []
    for x, y in btns + (((39.5, -21.5),) if len(btns) > 1 else ()):   # BOOT/RST: grown into the screw column beside it
        for z in (Z_REAR, Z_IN):
            pts += L.rrect_pts(x, y, TUBE_D, TUBE_D, TUBE_D / 2, z, 16)
    boolean(inside, L.hull("tube", pts), 'DIFFERENCE')
boolean(case, inside, 'DIFFERENCE')

# screw holes
for x, y in BOSSES:
    boolean(case, cyl("cut_screw", x, y, Z_REAR - 1, -GLASS_TO_BOSS + 1, SCREW_CLEAR_D), 'DIFFERENCE')
    boolean(case, cyl("cut_head", x, y, Z_REAR - 1, Z_HEAD, SCREW_HEAD_D), 'DIFFERENCE')
    # recess roof in two one-layer steps, a slot and then a square, before the round hole:
    # each layer bridges straight across the one below
    s = SCREW_CLEAR_D / 2
    slot = math.sqrt((SCREW_HEAD_D / 2) ** 2 - s ** 2) - 0.2   # half-length, clear of the recess rim
    for half, top in ((slot, LAYER), (s, 2 * LAYER)):
        boolean(case, L.hull("cut_step", [(x + i * s, y + j * half, z) for i in (-1, 1) for j in (-1, 1)
                                          for z in (Z_HEAD - 0.5, Z_HEAD + top)]), 'DIFFERENCE')

    # further back the hole runs out through the sides. Where a side is steep, open it up there,
    # spreading at 45 degrees, or it would leave walls that thin out to nothing
    sx, sy, d = math.copysign(1, x), math.copysign(1, y), SCREW_HEAD_D
    ways = ((1, 0), (0, 1), (1, 1)) if sx < 0 else ((0, 1),)      # the +X end is not a foot
    pts = []
    for z, g in ((Z_BACK - NOTCH_AT, 0.0), (Z_BACK - NOTCH_AT - 12.0, 12.0), (Z_REAR - 1.0, 12.0)):
        for gx, gy in ((0, 0),) + ways:
            pts += L.rrect_pts(x + sx * gx * g, y + sy * gy * g, d, d, d / 2, z, 16)
    boolean(case, L.hull("cut_notch", pts), 'DIFFERENCE')

# openings
# the USB slot: through the foot (flat roof only 6 mm wide, the rest at 45 degrees), then out of the rear face
y0, y1, x1, z1 = SLOT
k = (y1 - y0) / 2 - 3.0
boolean(case, L.hull("cut_usb", [(x, y, z) for x in (-W, USB_C[0] + 4.0) for y, z in (
    (y0, Z_REAR - 1), (y1, Z_REAR - 1), (y1, -z1), (y1 - k, k - z1), (y0 + k, k - z1), (y0, -z1))]), 'DIFFERENCE')
boolean(case, L.hull("cut_usb_rear", [(x, y, z) for z in (Z_REAR - 1, Z_REAR + 3 * WALL) for x, y in (
    (-W, y0), (-W, y1), (x1 - 6.0, y1), (x1, y1 - 6.0), (x1, y0 + 6.0), (x1 - 6.0, y0))]), 'DIFFERENCE')
# paper-clip holes, coming out on the sloping facets. BOOT and RST are 3.5 mm apart, so they share one slot
for btns in TUBES:
    pts = []
    for x, y in btns:
        for z in (Z_REAR - 1, Z_IN + 1):
            pts += L.rrect_pts(x, y, PIN_D, PIN_D, PIN_D / 2, z, 16)
    boolean(case, L.hull("cut_pin", pts), 'DIFFERENCE')
    if len(btns) == 1:      # the battery switch's comes out through the top foot at a shallow angle: open it up like the screw holes
        x, y = btns[0]
        boolean(case, L.hull("cut_pin_notch", [p for z, g in ((-24.0, 0.0), (-36.0, 12.0), (Z_REAR - 1, 12.0)) for h in (0.0, g)
                                               for p in L.rrect_pts(x, y + h, PIN_D, PIN_D, PIN_D / 2, z, 16)]), 'DIFFERENCE')

if L.stats(case)[0]:      # only when needed: on a sound mesh the weld can itself pinch an edge
    L.clean(case)
L.paint(case, "case_body", (0.85, 0.45, 0.25), 0.6)

# ------------------------------------------------------------------- export
n = L.write_stl(os.path.join(HERE, "case.stl"), case, Matrix.Identity(4))
nm, vol = L.stats(case)
d = case.dimensions
print(f"case {d.x:.1f} x {d.y:.1f} x {d.z:.1f} mm, hump {HUMP_D:.1f}, {n} tris, non-manifold {nm}, {vol:.1f} cm3; "
      f"screw {SCREW_L:.0f} mm: {SCREW_WEB:.1f} through the case, {SCREW_L - SCREW_WEB:.1f} into the module")

# stand it up for a look: landscape, and a linked copy in portrait beside it (USB at the bottom)
def standing(side):
    """Local (Y up) -> world, with the foot that starts `side` / 2 below the centre on the desk."""
    M = Matrix(((1, 0, 0, 0), (0, S, -C, 0), (0, C, S, 0), (0, 0, 0, 1)))
    M.translation = -(M @ Vector((0, -side / 2, -FOOT_AT)))
    return M

if bpy.app.background:
    case.matrix_world = standing(H)
    portrait = bpy.data.objects.new("Case portrait", case.data)
    portrait["s3case"] = "case"
    bpy.context.scene.collection.objects.link(portrait)
    portrait.matrix_world = Matrix.Translation((110, 0, 0)) @ standing(W) @ Matrix.Rotation(math.pi / 2, 4, 'Z')
    for o in list(bpy.data.objects):     # the startup cube, camera and light
        if not o.get("s3case"):
            bpy.data.objects.remove(o, do_unlink=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "s3_case.blend"))
