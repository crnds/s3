"""Low-poly hump-back case for the JC3248W535 (Guition 3.5", ESP32-S3): one printed part, its own stand.

Forked from ../hump-warp: the same lopsided hump, cut into flat polygons with sharp edges. Two of its
sides are feet, leaning in by 90 - SCREEN_DEG and running on to the front edge so the case can't
fall on its face:
  - the bottom, for standing in landscape;
  - the +X end (left, seen from behind), for standing in portrait with the USB socket at the top.
The rest is the convex hull of the body, the rear face (REAR) and a few points between them (PEAKS),
so every side is a flat facet. Move a point and the facets follow.

Build it with
    /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python make_case.py
(writes case.stl and s3_case.blend next to this file), or inside an open Blender:
    p = ".../make_case.py"; exec(open(p).read(), {"__file__": p})      (writes case.stl only)
1 Blender unit = 1 mm.

Print: flat on the hump's rear face, screen opening up, exactly as case.stl loads. No supports,
0.2 mm layers. The hump is open to the screen pocket, so it has no ceiling; no facet leans out more than about 48 degrees; the screw seats have
a stepped roof so their holes are never printed in mid-air.

How it mounts (the seller's "slot method", JC3248W535EN/3-Structure_Diagram): the module
drops into the pocket so the glass sits flush, and the four short screws from behind go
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
# the rear face's corners (x, y), anticlockwise from the front; None = on a foot
REAR = ((-23.5, None), (36.9, None), (None, -20.6), (None, 7.5), (15.5, 15.9), (-12.3, 14.3), (-24.4, 2.0))
# the corners between the rear face and the body: (x, y, depth behind the body)
PEAKS = ((32.3, 26.0, 18.6), (-11.5, 30.6, 18.6), (-36.0, 23.2, 11.4), (-47.1, -0.4, 11.7), (-40.5, -17.6, 17.6))
CL = 0.75                # pocket clearance per side (from standard-tilt: 0.25 printed too tight)
WALL = 2.0               # everywhere, the hump included
BACK_GAP = 0.7           # housing back -> the guide tubes and the top of the hump
CORNER_CUT = 4.5         # the outer corners are cut off flat, this far along each side
BED_CHAMFER = (0.4, 0.6) # inset and height along the feet's rear edges, against elephant's foot
FRONT_CUT = 1.2          # chamfer along the front outer edge
LIP_CUT = 0.5            # chamfer along the pocket's lip, round the glass

SCREW_CLEAR_D = 3.4
SCREW_HEAD_D = 8.0       # head recess (measured on the real screws)
SCREW_L = 3.0            # under the head to the tip (measured)
SCREW_WEB = 1.0          # plastic between the head and the boss; the screw bites SCREW_L - SCREW_WEB
CUP_D = SCREW_HEAD_D + 2 * 1.2
NOTCH_AT = (6.0, 3.0)    # how far behind the body the screw holes open out: through the feet, through the top

USB_WIN = ((-43.5, -2.5), (-39.5, -6.5), (-30.5, -6.5), (-27.5, -3.5), (-27.5, 13.5), (-31.5, 17.5), (-40.5, 17.5), (-43.5, 14.5))
PIN_D = 3.0              # guide tubes to BOOT / RST / battery switch, for a paper clip
TUBE_D = PIN_D + 4.0

# ------------------------------------------------------------------- derived
PX, PY = BW / 2 + CL, BH / 2 + CL
W, H = 2 * (PX + WALL), 2 * (PY + WALL)
Z_FRONT = 0.0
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
    """Corners of the body at depth z, d mm inside its sides. The bottom and ends lie in the foot planes."""
    s, c = z - Z_BACK, CORNER_CUT - d * (2 - math.sqrt(2))
    hx, y0, y1 = W / 2 + s * T - d, -H / 2 - s * T + d, H / 2 - d
    return [(-hx + c, y0, z), (hx - c, y0, z), (hx, y0 + c, z), (hx, y1 - c, z),
            (hx - c, y1, z), (-hx + c, y1, z), (-hx, y1 - c, z), (-hx, y0 + c, z)]

def rear(z, d=0.0):
    """Corners of the rear face, d mm in from the feet, or its feet's corners further up at z."""
    x1, y0 = W / 2 + (z - Z_BACK) * T - d, -H / 2 - (z - Z_BACK) * T + d
    return [(x1 if x is None else x, y0 if y is None else y, z) for x, y in REAR if z == Z_REAR or None in (x, y)]

peaks = [(x, y, Z_BACK - s) for x, y, s in PEAKS]
case = L.hull("Case", rear(Z_REAR, BED_CHAMFER[0]) + rear(Z_REAR + BED_CHAMFER[1]) + peaks + body(Z_BACK) +
              body(Z_FRONT - FRONT_CUT) + body(Z_FRONT, FRONT_CUT))

# the hump's hollow: every side of the outside moved in by WALL, and what those planes enclose
ob = L.hull("planes", rear(Z_REAR) + peaks + body(Z_BACK) + body(Z_FRONT))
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

# what stays standing in the hollow: screw columns up to the corner bosses, each run into the two
# walls of its corner, and the guide tubes. Both reach down to the rear face
for x, y in BOSSES:
    sx, sy = math.copysign(1, x), math.copysign(1, y)
    x0, x1 = abs(x) - CUP_D / 2, PX + 8.0
    y0, y1 = abs(y) - CUP_D / 2, PY + 8.0
    boolean(inside, rbox("column", sx * (x0 + x1) / 2, sy * (y0 + y1) / 2, x1 - x0, y1 - y0, CUP_D / 2,
                         Z_REAR, -GLASS_TO_BOSS), 'DIFFERENCE')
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
    foot, top = NOTCH_AT
    cuts = {(1, -1): ((foot, ((1, 0), (0, 1), (1, 1))),), (1, 1): ((foot, ((1, 0), (0, 1), (1, 1))), (top, ((0, 1),))),
            (-1, -1): ((foot, ((0, 1),)),), (-1, 1): ()}[sx, sy]
    for back, ways in cuts:
        pts = []
        for z, g in ((Z_BACK - back, 0.0), (Z_BACK - back - 12.0, 12.0), (Z_REAR - 1.0, 12.0)):
            for gx, gy in ((0, 0),) + ways:
                pts += L.rrect_pts(x + sx * gx * g, y + sy * gy * g, d, d, d / 2, z, 16)
        boolean(case, L.hull("cut_notch", pts), 'DIFFERENCE')

# openings, straight through the hump
boolean(case, L.hull("cut_usb", [(x, y, z) for x, y in USB_WIN for z in (Z_REAR - 1, Z_IN)]), 'DIFFERENCE')
# paper-clip holes. BOOT and RST are 3.5 mm apart, so they share one slot, with a funnel at the
# rear face; the battery switch's comes out on the top facet
for btns in TUBES:
    cuts = [(PIN_D, Z_REAR - 1, PIN_D, Z_IN + 1)]
    if len(btns) > 1:
        cuts.append((PIN_D + 3, Z_REAR - 1, PIN_D - 1, Z_REAR + 1.5))   # its tip ends inside the hole
    for (d0, z0, d1, z1), seg in zip(cuts, (16, 13)):      # unequal, so no edges of the two coincide
        pts = []
        for x, y in btns:
            pts += L.rrect_pts(x, y, d0, d0, d0 / 2, z0, seg) + L.rrect_pts(x, y, d1, d1, d1 / 2, z1, seg)
        boolean(case, L.hull("cut_pin", pts), 'DIFFERENCE')

if L.stats(case)[0]:      # only when needed: on a sound mesh the weld can itself pinch an edge
    L.clean(case)
L.paint(case, "case_body", (0.85, 0.45, 0.25), 0.6)

# ------------------------------------------------------------------- export
n = L.write_stl(os.path.join(HERE, "case.stl"), case, Matrix.Identity(4))
nm, vol = L.stats(case)
d = case.dimensions
print(f"case {d.x:.1f} x {d.y:.1f} x {d.z:.1f} mm, hump {HUMP_D:.1f}, {n} tris, non-manifold {nm}, {vol:.1f} cm3; "
      f"screw {SCREW_L:.0f} mm: {SCREW_WEB:.1f} through the case, {SCREW_L - SCREW_WEB:.1f} into the module")

# stand it up for a look: landscape, and a linked copy in portrait beside it (USB at the top)
def standing(side):
    """Local (Y up) -> world, with the foot that starts `side` / 2 below the centre on the desk."""
    M = Matrix(((1, 0, 0, 0), (0, S, -C, 0), (0, C, S, 0), (0, 0, 0, 1)))
    M.translation = -(M @ Vector((0, -side / 2, Z_BACK)))
    return M

if bpy.app.background:
    case.matrix_world = standing(H)
    portrait = bpy.data.objects.new("Case portrait", case.data)
    portrait["s3case"] = "case"
    bpy.context.scene.collection.objects.link(portrait)
    portrait.matrix_world = Matrix.Translation((110, 0, 0)) @ standing(W) @ Matrix.Rotation(-math.pi / 2, 4, 'Z')
    for o in list(bpy.data.objects):     # the startup cube, camera and light
        if not o.get("s3case"):
            bpy.data.objects.remove(o, do_unlink=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "s3_case.blend"))
