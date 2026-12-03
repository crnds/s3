"""Case for the JC3248W535 (Guition 3.5", ESP32-S3), one printed part.

Run inside Blender:  p = ".../make_case.py"; exec(open(p).read(), {"__file__": p})
(make_stand.py runs this first, then builds the tilting base around it.)
1 Blender unit = 1 mm. Writes case.stl (print orientation) next to this file.

How it mounts (the seller's "slot method", JC3248W535EN/3-Structure_Diagram):
the module drops into a pocket in the front so the glass sits flush, and four
screws from behind go through standoffs into the module's own corner bosses.

STAND = "tilt"  : plain back with 4 countersunk M3 holes for make_stand.py's tilt hub;
                  prints floor-down (open front up), no supports.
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
CL = 0.25                # pocket clearance per side
WALL = 2.0
FLOOR = 2.0
BACK_GAP = 0.6           # housing back -> floor
CORNER_R = BOARD_R + WALL

SCREW_CLEAR_D = 2.4      # M2 (boss pilot looks ~1.8-2 mm in the photo: M2 self-tapping)
SCREW_HEAD_D = 4.2       # counterbore for an M2 pan/socket head
SCREW_HEAD_H = 1.6
STANDOFF_D = 6.0

USB_CUT = (8.5, 13.0)    # X x Y opening for the plug's overmold (receptacle is 3.3 x 8.9)
PWR_CUT = None           # e.g. (4.5, 7.5) to reach the 4P power connector
PIN_D = 3.0              # pin holes for BOOT / RST / battery switch (paper clip)
VENTS = True
VENT_Y = (16.0, 20.5, 25.0) if STAND == "tilt" else (9.0, 14.0, 19.0)

# tilt hub interface (make_stand.py builds the hub on these). The hub is a slim
# tongue that sits between the stand's hinge knuckles, so it stays inside |x| < 10.
# The plate and its screws sit ABOVE the axis: below it is the stand's blade.
HUB_Y = -8.0             # tilt axis height on the case (local Y): ~38 % up, like the iMac
HUB_W, HUB_H, HUB_CY = 20.0, 28.0, 0.0
HUB_SCREWS = [(sx * 5.0, y) for sx in (-1, 1) for y in (-1.0, 9.0)]
BACK_CHAMFER = 2.0       # 45-degree (2.0 keeps >= 1.4 mm of wall at the floor's inner corner) chamfer round the back edge (prints fine floor-down)
FRONT_CHAMFER = 0.6
M3_CLEAR_D, M3_CSK_D = 3.4, 6.6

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

L.GROUP = "case"
L.setup_scene()
L.clear("case")
boolean, rbox, cyl, hull = L.boolean, L.rbox, L.cyl, L.hull

# ----------------------------------------------------------------- the shell
bc, fc = BACK_CHAMFER, FRONT_CHAMFER
case = hull("Case", L.rrect_pts(0, 0, W - 2 * bc, H - 2 * bc, CORNER_R - bc, Z_BACK)
            + L.rrect_pts(0, 0, W, H, CORNER_R, Z_BACK + bc)
            + L.rrect_pts(0, 0, W, H, CORNER_R, Z_FRONT - fc)
            + L.rrect_pts(0, 0, W - 2 * fc, H - 2 * fc, CORNER_R - fc, Z_FRONT))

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
boolean(case, rbox("cut_pocket", 0, 0, 2 * PX, 2 * PY, BOARD_R + CL, Z_FLOOR_IN, Z_FRONT + 1), 'DIFFERENCE')

# standoffs onto the corner bosses, screws from the back
for i, (x, y) in enumerate(BOSSES):
    boolean(case, cyl(f"standoff{i}", x, y, Z_FLOOR_IN - 0.3, -GLASS_TO_BOSS, STANDOFF_D), 'UNION')
for i, (x, y) in enumerate(BOSSES):
    boolean(case, cyl(f"cut_screw{i}", x, y, Z_BACK - 1, -GLASS_TO_BOSS + 1, SCREW_CLEAR_D), 'DIFFERENCE')
    boolean(case, cyl(f"cut_head{i}", x, y, Z_BACK - 1, Z_BACK + SCREW_HEAD_H, SCREW_HEAD_D), 'DIFFERENCE')

# openings in the floor
boolean(case, rbox("cut_usb", USB_C[0], USB_C[1], USB_CUT[0], USB_CUT[1], 2.0, Z_BACK - 1, Z_FLOOR_IN + 1), 'DIFFERENCE')
if PWR_CUT:
    boolean(case, rbox("cut_pwr", PWR_JST[0], PWR_JST[1], PWR_CUT[0], PWR_CUT[1], 1.0, Z_BACK - 1, Z_FLOOR_IN + 1), 'DIFFERENCE')
for name, (x, y) in (("boot", BTN_BOOT), ("rst", BTN_RST), ("batt", BTN_BATT)):
    # one funnel through the floor, wide outside so a paper clip finds it
    boolean(case, cyl(f"cut_pin_{name}", x, y, Z_BACK - 0.5, Z_FLOOR_IN + 0.5, PIN_D + 2.5, PIN_D), 'DIFFERENCE')
if VENTS:
    for i, yc in enumerate(VENT_Y):
        boolean(case, rbox(f"cut_vent{i}", 4.0, yc, 40.0, 2.0, 1.0, Z_BACK - 1, Z_FLOOR_IN + 1), 'DIFFERENCE')
if STAND == "tilt":
    # M3 countersunk from the inside (flush with the floor), into the hub's pilots
    csk_depth = (M3_CSK_D - M3_CLEAR_D) / 2
    for i, (x, y) in enumerate(HUB_SCREWS):
        boolean(case, cyl(f"cut_hub_csk{i}", x, y, Z_FLOOR_IN - csk_depth, Z_FLOOR_IN + 0.5, M3_CLEAR_D, M3_CSK_D + 1.0), 'DIFFERENCE')
        boolean(case, cyl(f"cut_hub_hole{i}", x, y, Z_BACK - 1, Z_FLOOR_IN, M3_CLEAR_D), 'DIFFERENCE')

L.clean(case)

# --------------------------------------------------------------- module preview
FLANGE_T = 4.5   # preview only
module = [rbox("ModuleGlass", 0, 0, BW, BH, 4.5, -FLANGE_T, 0.0),
          rbox("ModuleHousing", 0, 0, HOUSING[0], HOUSING[1], 3.0, -GLASS_TO_BACK, -FLANGE_T + 0.1),
          rbox("ModuleUSB", USB_C[0], USB_C[1], 3.3, 8.9, 1.6, -GLASS_TO_BACK - 0.01, -GLASS_TO_BACK + 3)]
for i, (x, y) in enumerate(BOSSES):
    module.append(cyl(f"ModuleBoss{i}", x, y, -GLASS_TO_BOSS, -FLANGE_T + 0.1, BOSS_D - 0.2))
L.paint(case, "case_body", (0.85, 0.45, 0.25), 0.6)
for ob in module:
    L.paint(ob, "module_black", (0.02, 0.02, 0.025), 0.25)
L.paint(module[2], "module_usb", (0.7, 0.7, 0.72), 0.3)
if STAND == "wedge":
    for ob in [case] + module:
        ob.rotation_euler.x = TH
        ob.location.z = -D
bpy.context.view_layer.update()

# ------------------------------------------------------------------- export
for old in ("bezel.stl", "backshell.stl"):
    if os.path.exists(os.path.join(HERE, old)):
        os.remove(os.path.join(HERE, old))
M_print = Matrix.Rotation(TH, 4, 'X') if STAND == "wedge" else Matrix.Identity(4)   # tilt: floor on the bed
n = L.write_stl(os.path.join(HERE, "case.stl"), case, M_print)
nm, vol = L.stats(case)
standoff_len = (-GLASS_TO_BOSS) - Z_FLOOR_IN
print(f"case {W:.1f} x {H:.1f} x {Z_FRONT - Z_BACK:.1f} mm, stand={STAND}, {n} tris, "
      f"non-manifold {nm}, {vol:.1f} cm3; M2 screw ~{FLOOR - SCREW_HEAD_H + standoff_len + 4.0:.0f} mm")
