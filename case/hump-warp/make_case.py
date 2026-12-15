"""Warped hump-back case for the JC3248W535 (Guition 3.5", ESP32-S3): one printed part, its own stand.

Forked from ../hump, whose hump is symmetrical. Two sides of this one are flat feet, leaning in by
90 - SCREEN_DEG and running on to the front edge so the case can't fall on its face:
  - the bottom, for standing in landscape;
  - the +X end (left, seen from behind), for standing in portrait with the USB socket at the top.
The other two, the top and the USB end, are one warped surface. It sweeps from a curved crest on the
rear face out to the body's outline, twisting as it goes; a crease starts at the crest and fades out
towards the body. It falls away round the USB socket, which makes the plug easy to reach.

Build it with
    /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python make_case.py
(writes case.stl and s3_case.blend next to this file), or inside an open Blender:
    p = ".../make_case.py"; exec(open(p).read(), {"__file__": p})      (writes case.stl only)
1 Blender unit = 1 mm.

Print: flat on the hump's rear face, screen opening up, exactly as case.stl loads. No supports,
0.2 mm layers. The hump is open to the screen pocket, so it has no ceiling; the warp never overhangs more than about 50 degrees; the screw seats have
a stepped roof so their holes are never printed in mid-air.

How it mounts (the seller's "slot method", JC3248W535EN/3-Structure_Diagram): the module
drops into the pocket so the glass sits flush, and the four short screws from behind go
into the module's own corner bosses. The screws sit deep: use a thin magnetic screwdriver. A
speaker must be plugged in before the module goes in.

Board numbers and their sources: see ../standard-tilt/make_case.py.
Local frame: viewed from the FRONT, X right, Y up, Z out of the glass; z = 0 is the glass front.
"""
import importlib, math, os, sys
import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.path.expanduser("~/s3/case/hump-warp")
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
HUMP_FLAT = 0.60         # the rear face's share of the case's height, at its crest
# the rear face, seen from the front like everything here (from behind it is mirrored)
CREST = (16.0, None)     # the crest; its height comes from HUMP_FLAT
END_TOP = 8.0            # height (Y) of the rear face at the portrait foot
SWEEP = ((-6.0, 14.0), (-25.0, 12.0))   # the crest runs down to the USB end along this curve (Bezier handles)
SWEEP_X = -25.0          # where it meets the bottom
CREASE_TO = -12.0        # the crease heads for this X on the body's top edge: far from the crest = more twist
BULGE, HOLLOW = 0.15, 0.30   # how much the top swells by the portrait foot, and the USB end dips
CL = 0.75                # pocket clearance per side (from standard-tilt: 0.25 printed too tight)
WALL = 2.0               # everywhere, the hump included
BACK_GAP = 0.7           # housing back -> the guide tubes and the top of the hump
CORNER_R = 6.5           # outer corner
BED_CHAMFER = (0.4, 0.6) # inset and height along the feet's rear edges, against elephant's foot
FRONT_FILLET = 1.2       # round over the front outer edge
LIP_FILLET = 0.5         # round over the pocket's lip, round the glass

SCREW_CLEAR_D = 3.4
SCREW_HEAD_D = 8.0       # head recess (measured on the real screws)
SCREW_L = 3.0            # under the head to the tip (measured)
SCREW_WEB = 1.0          # plastic between the head and the boss; the screw bites SCREW_L - SCREW_WEB
CUP_D = SCREW_HEAD_D + 2 * 1.2
NOTCH_AT = (8.0, 3.0)    # how far behind the body the screw holes open out: through the feet, through the top

USB_WIN = (-43.5, -26.5, -6.5, 17.5)   # x0, x1, y0, y1: round the plug, clear of the rear face's edge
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
def along(pts, n, warp=0.0):
    """n points evenly spaced along a polyline, the end left out. warp > 0 hurries at the start."""
    at = [0.0]
    for a, b in zip(pts, pts[1:]):
        at.append(at[-1] + math.dist(a, b))
    out, k = [], 0
    for i in range(n):
        u = i / n
        d = at[-1] * (u + warp * u * (1 - u))
        while at[k + 1] < d:
            k += 1
        f = (d - at[k]) / (at[k + 1] - at[k])
        out.append(tuple(p + (q - p) * f for p, q in zip(pts[k], pts[k + 1])))
    return out

def arc(cx, cy, r, a0, a1, n=24):
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / n)))
            for i in range(n + 1)]

# every outline is N points, anticlockwise: bottom, corner, up the +X end and back along the top to the
# crease, on round the USB end, corner. The same index on two outlines is the same line down the hump
PARTS = (40, 14, 110, 150, 14)
N = sum(PARTS)

def outline(hx, y0, y1, r):
    """Rounded rectangle."""
    return (along([(-hx + r, y0), (hx - r, y0)], PARTS[0]) + along(arc(hx - r, y0 + r, r, -90, 0), PARTS[1]) +
            along([(hx, y0 + r)] + arc(hx - r, y1 - r, r, 0, 90) + [(CREASE_TO, y1)], PARTS[2]) +
            along([(CREASE_TO, y1)] + arc(-hx + r, y1 - r, r, 90, 180) + [(-hx, y0 + r)], PARTS[3]) +
            along(arc(-hx + r, y0 + r, r, 180, 270), PARTS[4]))

def body(z, d=0.0):
    """The body's outline at depth z; its bottom and ends lie in the foot planes."""
    s = z - Z_BACK
    return outline(W / 2 + s * T - d, -H / 2 - s * T + d, H / 2 - d, CORNER_R - d)

def rear():
    """The hump's flat rear face."""
    x1, y0, r = W / 2 - HUMP_D * T, -H / 2 + HUMP_D * T, 5.0
    crest = (CREST[0], y0 + HUMP_FLAT * H)
    # the corner between the portrait foot and the rise to the crest
    rise = math.degrees(math.atan2(crest[1] - END_TOP, crest[0] - x1))
    sweep = []
    p = (crest, *SWEEP, (SWEEP_X, y0 + r))
    for i in range(101):
        u = i / 100
        k = ((1 - u) ** 3, 3 * u * (1 - u) ** 2, 3 * u * u * (1 - u), u ** 3)
        sweep.append(tuple(sum(a * q[j] for a, q in zip(k, p)) for j in (0, 1)))
    return (along([(SWEEP_X + r, y0), (x1 - r, y0)], PARTS[0]) + along(arc(x1 - r, y0 + r, r, -90, 0), PARTS[1]) +
            along([(x1, y0 + r)] + arc(x1 - r, END_TOP - r, r, 0, rise - 90) + [crest], PARTS[2]) +
            along(sweep, PARTS[3], 0.5) + along(arc(SWEEP_X + r, y0 + r, r, 180, 270), PARTS[4]))

def bump(i, part, u0):
    """0 to 1 and back over the stretch u0..1 of one part of the outline."""
    u = ((i - sum(PARTS[:part])) / PARTS[part] - u0) / (1 - u0)
    return math.sin(math.pi * u) ** 2 if 0 < u < 1 else 0.0

FROM, TO = rear(), body(Z_BACK)
CURVE = [BULGE * bump(i, 2, 0.5) - HOLLOW * bump(i, 3, 0.55) for i in range(N)]

def hump(z, off=0.0):
    """The hump's outline at depth z, moved in so that the wall is `off` thick."""
    t = (z - Z_REAR) / HUMP_D
    pts = [tuple(a + (b - a) * (t + c * t * (1 - t)) for a, b in zip(p, q)) for p, q, c in zip(FROM, TO, CURVE)]
    out = []
    for i, (x, y) in enumerate(pts):
        (xa, ya), (xb, yb) = pts[i - 1], pts[(i + 1) % N]
        k = math.hypot(xb - xa, yb - ya)
        nx, ny = (yb - ya) / k, (xa - xb) / k          # outwards
        # how far the surface moves outwards per mm of depth: 1 = 45 degrees
        v = ((TO[i][0] - FROM[i][0]) * nx + (TO[i][1] - FROM[i][1]) * ny) * (1 + CURVE[i] * (1 - 2 * t)) / HUMP_D
        d = off * math.hypot(1, v)
        if off == 0 and z == Z_REAR:
            d = BED_CHAMFER[0] * min(max((0.6 - v) / 0.3, 0.0), 1.0)   # along the feet only
        out.append((x - nx * d, y - ny * d))
    return out

def at(z, pts):
    return [(x, y, z) for x, y in pts]

STEPS = 28
levels = [Z_REAR, Z_REAR + BED_CHAMFER[1]] + [Z_REAR + HUMP_D * k / STEPS for k in range(1, STEPS)]
rings = [at(z, hump(z)) for z in levels] + [at(Z_BACK, TO)]
for k in range(13):      # front round-over
    a = math.pi / 2 * k / 12
    z = Z_FRONT - FRONT_FILLET * (1 - math.sin(a))
    rings.append(at(z, body(z, FRONT_FILLET * (1 - math.cos(a)))))
case = L.loft_rings("Case", rings)

# the inside, one cutter: the hump's hollow, WALL inside the surface, then the module's pocket
R_IN = BOARD_R + CL
lo, hi = Z_REAR + WALL, Z_BACK - 1.0
inside = [at(z, hump(z, WALL)) for z in (lo + (hi - lo) * k / STEPS for k in range(STEPS + 1))]
inside.append(at(Z_IN, outline(PX, -PY, PY, R_IN)))
for k in range(9):       # quarter-round flare up to the front face
    a = math.pi / 2 * k / 8
    g = LIP_FILLET * (1 - math.cos(a))
    inside.append(at(Z_FRONT - LIP_FILLET * (1 - math.sin(a)), outline(PX + g, -PY - g, PY + g, R_IN + g)))
g = LIP_FILLET + 1.0
inside.append(at(Z_FRONT + 1.0, outline(PX + g, -PY - g, PY + g, R_IN + g)))
inside = L.loft_rings("cut_inside", inside)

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
x0, x1, y0, y1 = USB_WIN
boolean(case, rbox("cut_usb", (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0, 3.0, Z_REAR - 1, Z_IN), 'DIFFERENCE')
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
