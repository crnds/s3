"""Case for the JC3248W535 (Guition 3.5", ESP32-S3), one printed part.

Run inside Blender:  p = ".../make_case.py"; exec(open(p).read(), {"__file__": p})
(make_kickstand.py runs this first, then builds the kickstand that clamps onto the hub.)
1 Blender unit = 1 mm. Writes case.stl (print orientation) next to this file.

How it mounts (the seller's "slot method", JC3248W535EN/3-Structure_Diagram):
the module drops into a pocket in the front so the glass sits flush, and four
screws from behind go into the module's own corner bosses. The screws are short
(SCREW_L), so each head sinks into a cup that ends SCREW_WEB below its boss.

STAND = "tilt"  : the hinge's tilt hub (a tongue with the 10 mm bolt's bore) is part of the
                  case, blended into the back with a fillet. Prints standing on its bottom
                  edge; the pocket's top wall needs support (from the bottom wall, inside).
STAND = "wedge" : the earlier fixed 25-degree wedge foot, printed standing on it.

Sources for every X/Y number below:
  - outline 94.5 x 62.0 mm: 2-Specification/JC3248W535 Specifications-EN.pdf p.4
  - corner bosses (+-42.15, +-26.15), dia 6.1; back housing 82.94 x 58.36:
    3-Structure_Diagram/Slot method 1/2 .dxf (drawn portrait; rotated here)
  - connector / button centres: measured off 3-Structure_Diagram/主图07.jpg
    (seller's labelled back view), mirrored in X since that picture shows the back.
Local frame: viewed from the FRONT, X right, Y up, Z out of the glass; z = 0 is
the glass front.
"""
import importlib, math, os, sys
import bpy
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.path.expanduser("~/s3/case")
sys.path.insert(0, HERE)
import cadlib as L
importlib.reload(L)

STAND = "tilt"

# ------------------------------------------------------------ board (seller)
BW, BH = 94.5, 62.0                  # module outline
BOARD_R = 4.0                        # pocket corner radius (module corners look ~4.5-5; smaller = always fits)
BOSSES = [(sx * 42.15, sy * 26.15) for sx in (-1, 1) for sy in (-1, 1)]
BOSS_D = 6.1
HOUSING = (82.94, 58.36)             # back housing behind the flange (preview only)

# connector / button centres, front-view mm (photo scale ~18.7 px/mm, good to about +-0.5 mm)
USB_C = (-35.2, 4.9)                 # vertical receptacle, faces straight back, long axis along Y
PWR_JST = (-34.5, -4.9)              # JST1.25 4P power/UART, faces back
BTN_BOOT = (32.7, -17.5)
BTN_RST = (36.2, -17.7)
BTN_BATT = (-31.1, 24.5)             # battery on/off
BAT_JST = (-22.6, 23.5)
BOTTOM_ROW = {"HC1.0 4P": (29.2, -24.0), "JST1.25 4P": (17.9, -23.4),
              "JST1.25 8P IO": (-4.2, -23.4), "Speak": (-22.0, -23.4)}

# ------------------------------------------------------------------ depths
GLASS_TO_BOSS = 7.5      # (measured) glass front -> back face of a corner boss
GLASS_TO_BACK = 11.0     # (measured) glass front -> back face of the housing (USB-C face)
GLASS_PROUD = 0.0        # how far the glass stands out of the case front (0 = flush)

# --------------------------------------------------------------------- case
CL = 0.75                # pocket clearance per side (0.25 printed super tight on all 4 sides)
RIB_H = 0.0              # optional centring ribs on the pocket walls, two per side (0 = none; 0.4 leaves 0.35 to the board there)
RIB_X, RIB_Y = 28.0, 14.0   # where: +-x on the long walls, +-y on the short ones (clear of the screw cups)
RIB_HALF_W = 0.6         # half-width of the crest; the sides slope at 45 degrees
RIB_Z = (-0.5, -2.0)     # the lead-in ramp: hidden in the wall at the first depth, full height at the second
WALL = 2.0               # the outside is 2 * (CL + WALL) bigger than the board: 100.0 x 67.5
FLOOR = 2.0
BACK_GAP = 0.6           # housing back -> floor
CORNER_R = 6.5           # outer corner

SCREW_CLEAR_D = 3.4      # passes M2, M2.5 or M3: the seller gives no size; the boss hole measures ~2.3-2.5 mm
                         # in 3-Structure_Diagram/主图07.jpg, which points to M3 self-tapping (M2 would be ~1.7)
SCREW_HEAD_D = 8.0       # head recess (measured on the real screws)
SCREW_L = 3.0            # under the head to the tip (measured on the real screws)
SCREW_WEB = 1.0          # plastic between the head and the boss; the screw bites SCREW_L - SCREW_WEB
CUP_WALL = 1.2           # round the head recess
CUP_D = SCREW_HEAD_D + 2 * CUP_WALL   # needs CUP_D / 2 free round each boss centre (5.5 measured on the module)

USB_CUT = (8.5, 13.0)    # X x Y opening for the plug's overmold (receptacle is 3.3 x 8.9)
PWR_CUT = None           # e.g. (4.5, 7.5) to reach the 4P power connector
SPK_CUT = (9.0, 7.0)     # X x Y opening round the "Speak" JST 1.25 2P socket (top entry, faces back;
                         # socket ~5.6 x 4.2 in the photo): room for the plug and a fingertip, +-0.5 mm photo error
PIN_D = 3.0              # pin holes for BOOT / RST / battery switch (paper clip)
VENTS = True
VENT_Y = (18.0, 22.5, 27.0) if STAND == "tilt" else (9.0, 14.0, 19.0)   # tilt: clear of the fin

# tilt hub, moulded onto the back: a slim tongue between the kickstand's hinge knuckles,
# so it stays inside |x| < TONGUE_HALF. Its base sits mostly ABOVE the axis.
HUB_Y = -8.0             # tilt axis height on the case (local Y): ~38 % up, like the iMac
HUB_W, HUB_H, HUB_CY = 20.0, 28.0, 0.0
HUB_PLATE_T = 5.0        # straight base before the tongue tapers to the axis
# the hub is a fluid fin: it leaves the back at FIN_Y_BOT, wraps the hinge disc and melts
# back into the back at FIN_Y_TOP. Its lower line is ~50 deg, printable without support.
FIN_Y_BOT, FIN_R_BOT = -29.0, 2.5    # lower tip on the back, and the fillet where it lifts off
FIN_Y_TOP, FIN_R_TOP = 12.0, 8.0     # upper tip (long, soft blend)
FIN_TIP_HALF = 6.0                   # half-width at the tips (TONGUE_HALF round the disc)
FIN_FLARE = 4.0                      # concave flare into the back (less near the knuckles)
FIN_EDGE_R = 3.0                     # round-over on the fin's crest (1.0 on the tongue)
FIN_BASE = -1.5                      # the fin starts inside the 2 mm floor
AXIS_BEHIND = 11.0       # hinge axis behind the back face (hinge radius + 2)
HINGE_D = 18.0
TONGUE_HALF = 10.0
BORE_D = 10.6            # for the 10 mm printed bolt
BACK_FILLET = 3.0        # round over the back edge (3.0 keeps ~1.6 mm of wall at the floor's inner corner; prints fine floor-down)
FRONT_FILLET = 1.2       # round over the front outer edge
LIP_FILLET = 0.5         # round over the pocket's front lip, round the glass (2 mm rim - 1.2 - 0.5 = 0.3 mm flat)

# wedge stand (STAND = "wedge")
TILT_DEG = 25.0
LEG_FRAC = 0.40
TAIL = 18.0
LEG_HALF_W = 28.0
BASE = 2.0

# ------------------------------------------------------------------- derived
PX, PY = BW / 2 + CL, BH / 2 + CL
W, H = 2 * PX + 2 * WALL, 2 * PY + 2 * WALL
Z_FRONT = -GLASS_PROUD
Z_FLOOR_IN = -GLASS_TO_BACK - BACK_GAP
Z_BACK = Z_FLOOR_IN - FLOOR
Z_HEAD = -GLASS_TO_BOSS - SCREW_WEB   # where the screw heads seat

L.GROUP = "case"
L.setup_scene()
L.clear("case")
boolean, rbox, cyl, hull = L.boolean, L.rbox, L.cyl, L.hull

# ----------------------------------------------------------------- the shell
case = L.rrect_loft("Case", L.fillet_rings(W, H, CORNER_R, Z_BACK, Z_FRONT, BACK_FILLET, FRONT_FILLET, steps=12), seg=24)

if STAND == "wedge":
    TH = math.radians(90.0 - TILT_DEG)
    S, C = math.sin(TH), math.cos(TH)
    zw = lambda p: p[1] * S + p[2] * C
    D = zw((0, -H / 2, Z_BACK)) - BASE

    def proj(p):  # drop straight down to 1 mm below the desk (the desk cut then trims cleanly)
        t = zw(p) - D + 1.0
        return (p[0], p[1] - t * S, p[2] - t * C)

    fx = W / 2 - CORNER_R
    y_leg = -H / 2 + LEG_FRAC * H
    chin = [(sx * fx, -H / 2 + 0.3, z) for sx in (-1, 1) for z in (Z_BACK + 0.3, Z_FRONT - 0.3)]
    boolean(case, hull("foot_chin", chin + [proj(p) for p in chin]), 'UNION')
    leg = ([(sx * LEG_HALF_W, y, Z_BACK + 0.6) for sx in (-1, 1) for y in (-H / 2 + 0.7, y_leg)] +
           [(sx * LEG_HALF_W, -H / 2 + 0.7, Z_BACK - TAIL) for sx in (-1, 1)])
    boolean(case, hull("foot_leg", leg + [proj(p) for p in leg]), 'UNION')
    nrm, u, v = Vector((0, S, C)), Vector((1, 0, 0)), Vector((0, C, -S))
    slab = [tuple(nrm * D + u * a + v * b + nrm * d) for a in (-300, 300) for b in (-300, 300) for d in (0, -300)]
    boolean(case, hull("cut_desk", slab), 'DIFFERENCE')

# pocket for the module, front to floor
lip = [(2 * PX, 2 * PY, BOARD_R + CL, Z_FLOOR_IN)]
for k in range(9):   # quarter-round flare from Z_FRONT - LIP_FILLET to the front face
    ps = math.pi / 2 * k / 8
    g = LIP_FILLET * (1 - math.cos(ps))
    lip.append((2 * PX + 2 * g, 2 * PY + 2 * g, BOARD_R + CL + g, Z_FRONT - LIP_FILLET + LIP_FILLET * math.sin(ps)))
g = LIP_FILLET + 1.0
lip.append((2 * PX + 2 * g, 2 * PY + 2 * g, BOARD_R + CL + g, Z_FRONT + 1.0))
boolean(case, L.rrect_loft("cut_pocket", lip, seg=24), 'DIFFERENCE')

# screw cups up to the corner bosses, screws from the back. Each cup runs 1 mm into the two
# walls of its corner: a round one would leave a 0.15 mm slit beside the side wall
for i, (x, y) in enumerate(BOSSES):
    sx, sy = math.copysign(1, x), math.copysign(1, y)
    x0, x1 = abs(x) - CUP_D / 2, PX + 1.0
    y0, y1 = abs(y) - CUP_D / 2, PY + 1.0
    boolean(case, rbox(f"cup{i}", sx * (x0 + x1) / 2, sy * (y0 + y1) / 2, x1 - x0, y1 - y0, CUP_D / 2,
                       Z_FLOOR_IN - 0.3, -GLASS_TO_BOSS), 'UNION')
for i, (x, y) in enumerate(BOSSES):
    boolean(case, cyl(f"cut_screw{i}", x, y, Z_BACK - 1, -GLASS_TO_BOSS + 1, SCREW_CLEAR_D), 'DIFFERENCE')
    boolean(case, cyl(f"cut_head{i}", x, y, Z_BACK - 1, Z_HEAD, SCREW_HEAD_D), 'DIFFERENCE')

# centring ribs, floor to just below the front lip
if RIB_H > 0:
    e = 0.5   # root, inside the wall
    ribs = [((sx, 0), sy * RIB_Y) for sx in (-1, 1) for sy in (-1, 1)] + [((0, sy), sx * RIB_X) for sx in (-1, 1) for sy in (-1, 1)]
    for i, ((nx, ny), t) in enumerate(ribs):
        pts = []
        for d, hw, z1 in ((e, RIB_HALF_W + RIB_H + e, RIB_Z[0]), (-RIB_H, RIB_HALF_W, RIB_Z[1])):
            for v in (t - hw, t + hw):
                for z in (Z_FLOOR_IN - 0.3, z1):
                    pts.append((nx * (PX + d), v, z) if nx else (v, ny * (PY + d), z))
        boolean(case, hull(f"rib{i}", pts), 'UNION')

# openings in the floor
boolean(case, rbox("cut_usb", USB_C[0], USB_C[1], USB_CUT[0], USB_CUT[1], 2.0, Z_BACK - 1, Z_FLOOR_IN + 1), 'DIFFERENCE')
SPK = BOTTOM_ROW["Speak"]
boolean(case, rbox("cut_spk", SPK[0], SPK[1], SPK_CUT[0], SPK_CUT[1], 2.0, Z_BACK - 1, Z_FLOOR_IN + 1), 'DIFFERENCE')
if PWR_CUT:
    boolean(case, rbox("cut_pwr", PWR_JST[0], PWR_JST[1], PWR_CUT[0], PWR_CUT[1], 1.0, Z_BACK - 1, Z_FLOOR_IN + 1), 'DIFFERENCE')
for name, (x, y) in (("boot", BTN_BOOT), ("rst", BTN_RST), ("batt", BTN_BATT)):
    # one funnel through the floor, wide outside so a paper clip finds it
    boolean(case, cyl(f"cut_pin_{name}", x, y, Z_BACK - 0.5, Z_FLOOR_IN + 0.5, PIN_D + 2.5, PIN_D), 'DIFFERENCE')
if VENTS:
    for i, yc in enumerate(VENT_Y):
        boolean(case, rbox(f"cut_vent{i}", 4.0, yc, 40.0, 2.0, 1.0, Z_BACK - 1, Z_FLOOR_IN + 1), 'DIFFERENCE')
L.clean(case)

if STAND == "tilt":
    # ------------------------------------------------------------ the fin (tilt hub)
    # depth = distance behind the back face; slices across X at each Y
    KR = HINGE_D / 2
    Z_AX = Z_BACK - AXIS_BEHIND

    def fin_tip(yp, r_f):
        """Line from the back-plane point (yp, 0) tangent to the hinge disc's far side,
        with a concave fillet of radius r_f where it leaves the back."""
        dy = HUB_Y - yp
        sg = 1.0 if dy > 0 else -1.0
        ln = math.hypot(dy, AXIS_BEHIND)
        th = math.atan2(AXIS_BEHIND, abs(dy)) + math.asin(KR / ln)
        tf = r_f * math.tan(th / 2)
        return dict(yp=yp, s=sg, th=th, ty=yp + sg * math.sqrt(ln * ln - KR * KR) * math.cos(th),
                    y0=yp - sg * tf, y1=yp + sg * tf * math.cos(th), rf=r_f)

    lo, hi = fin_tip(FIN_Y_BOT, FIN_R_BOT), fin_tip(FIN_Y_TOP, FIN_R_TOP)

    def fin_depth(y):
        for t in (lo, hi):
            if (y - t["ty"]) * t["s"] < 0:            # between this tip and its tangent point
                if (y - t["y0"]) * t["s"] <= 0:
                    return 0.0
                if (y - t["y1"]) * t["s"] < 0:        # the fillet
                    v = y - t["y0"]
                    return t["rf"] - math.sqrt(max(t["rf"] ** 2 - v * v, 0.0))
                return (y - t["yp"]) * t["s"] * math.tan(t["th"])
        return AXIS_BEHIND + math.sqrt(max(KR * KR - (y - HUB_Y) ** 2, 0.0))   # the disc

    def fin_ring(y):
        D = fin_depth(y)
        dy = abs(y - HUB_Y)
        reach = (HUB_Y - lo["y0"]) if y < HUB_Y else (hi["y0"] - HUB_Y)
        a = TONGUE_HALF - (TONGUE_HALF - FIN_TIP_HALF) * L.smoothstep(KR, reach, dy)
        # flare: stay 0.5 clear of the kickstand's knuckles, which pass 2 mm from the back
        lim = AXIS_BEHIND - math.sqrt(KR * KR - dy * dy) - 0.5 if dy < KR else FIN_FLARE
        f = min(FIN_FLARE, lim, 0.45 * D)
        r = 1.0 + (FIN_EDGE_R - 1.0) * L.smoothstep(KR, KR + 4.0, dy)
        r = min(r, 0.45 * (D - f), 0.9 * a)
        q = [k * math.pi / 12 for k in range(7)]      # quarter arcs, 6 segments
        prof = [(-(a + f), FIN_BASE)]
        prof += [(-(a + f) + f * math.sin(t), f - f * math.cos(t)) for t in q]
        prof += [(-a + r - r * math.cos(t), D - r + r * math.sin(t)) for t in q]
        prof += [(a - r + r * math.sin(t), D - r + r * math.cos(t)) for t in q]
        prof += [(a + f - f * math.cos(t), f - f * math.sin(t)) for t in q]
        prof.append((a + f, FIN_BASE))
        return [(x, y, Z_BACK - d) for x, d in prof]

    n_sl = int((hi["y0"] - lo["y0"]) / 0.35)
    ys = [lo["y0"] + (hi["y0"] - lo["y0"]) * k / n_sl for k in range(n_sl + 1)]
    ys = [y for y in ys if fin_depth(y) >= 0.08]
    boolean(case, L.loft_rings("fin", [fin_ring(y) for y in ys]), 'UNION')
    # bolt bore; teardrop roof points +Y, which is up when the case prints on its bottom edge
    boolean(case, L.cyl_x("cut_hub_bore", HUB_Y, Z_AX, BORE_D / 2, -TONGUE_HALF - 1, TONGUE_HALF + 1, teardrop=(1, 0)), 'DIFFERENCE')
    L.clean(case)   # again: joining the fin can drop a sliver face on a screw recess's rim

# --------------------------------------------------------------- module preview
SHOW_MODULE = False   # True: draw the screen module in the pocket
FLANGE_T = 4.5   # preview only
module = []
if SHOW_MODULE:
    module = [rbox("ModuleGlass", 0, 0, BW, BH, 4.5, -FLANGE_T, 0.0),
              rbox("ModuleHousing", 0, 0, HOUSING[0], HOUSING[1], 3.0, -GLASS_TO_BACK, -FLANGE_T + 0.1),
              rbox("ModuleUSB", USB_C[0], USB_C[1], 3.3, 8.9, 1.6, -GLASS_TO_BACK - 0.01, -GLASS_TO_BACK + 3)]
    for i, (x, y) in enumerate(BOSSES):
        module.append(cyl(f"ModuleBoss{i}", x, y, -GLASS_TO_BOSS, -FLANGE_T + 0.1, BOSS_D - 0.2))
L.paint(case, "case_body", (0.85, 0.45, 0.25), 0.6)
for ob in module:
    if ob.name.startswith("ModuleUSB"):
        L.paint(ob, "module_usb", (0.7, 0.7, 0.72), 0.3)
    else:
        L.paint(ob, "module_black", (0.02, 0.02, 0.025), 0.25)
if STAND == "wedge":
    for ob in [case] + module:
        ob.rotation_euler.x = TH
        ob.location.z = -D
bpy.context.view_layer.update()

# ------------------------------------------------------------------- export
for old in ("bezel.stl", "backshell.stl"):
    if os.path.exists(os.path.join(HERE, old)):
        os.remove(os.path.join(HERE, old))
# tilt: standing on its bottom edge (local +Y up) -- the hub keeps the back off the bed
M_print = Matrix.Rotation(TH, 4, 'X') if STAND == "wedge" else Matrix.Rotation(math.pi / 2, 4, 'X')
n = L.write_stl(os.path.join(HERE, "case.stl"), case, M_print)
nm, vol = L.stats(case)
print(f"case {W:.1f} x {H:.1f} x {Z_FRONT - Z_BACK:.1f} mm, stand={STAND}, {n} tris, "
      f"non-manifold {nm}, {vol:.1f} cm3; screw {SCREW_L:.0f} mm: {SCREW_WEB:.1f} through the case, {SCREW_L - SCREW_WEB:.1f} into the module")
