"""No-tilt case for the JC3248W535 (Guition 3.5", ESP32-S3): one plain printed part, no stand.

Forked from ../standard-tilt without the hinge, bolt, nut and kickstand. Build it with
    /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python make_case.py
(writes case.stl and s3_case.blend next to this file), or inside an open Blender:
    p = ".../make_case.py"; exec(open(p).read(), {"__file__": p})      (writes case.stl only)
1 Blender unit = 1 mm.

Print: flat on its back, screen opening up, exactly as case.stl loads. No supports, no brim,
0.2 mm layers. Every detail is shaped for that:
  - the back edge is a 45-degree chamfer (a round-over would start almost flat on the bed);
  - all openings go straight up through the floor;
  - each screw recess has a stepped roof (see the screw cups), so its hole is never printed in mid-air;
  - the floor, recesses and cups end on whole 0.2 mm layers.

How it mounts (the seller's "slot method", JC3248W535EN/3-Structure_Diagram): the module
drops into the pocket so the glass sits flush, and the four short screws from behind go
into the module's own corner bosses.

Board numbers and their sources: see ../standard-tilt/make_case.py.
Local frame: viewed from the FRONT, X right, Y up, Z out of the glass; z = 0 is the glass front.
"""
import importlib, math, os, sys
import bpy
from mathutils import Matrix

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.path.expanduser("~/s3/case/no-tilt")
sys.path.insert(0, HERE)
import cadlib as L
importlib.reload(L)

# ------------------------------------------------------------ board (seller)
BW, BH = 94.5, 62.0                  # module outline
BOARD_R = 4.0                        # pocket corner radius (smaller than the module's = always fits)
BOSSES = [(sx * 42.15, sy * 26.15) for sx in (-1, 1) for sy in (-1, 1)]
USB_C = (-35.2, 4.9)                 # faces straight back, long axis along Y
SPEAKER = (-22.0, -23.4)             # JST 1.25 2P, faces back
BTN_BOOT, BTN_RST = (32.7, -17.5), (36.2, -17.7)
BTN_BATT = (-31.1, 24.5)             # battery on/off
GLASS_TO_BOSS = 7.5                  # (measured) glass front -> back face of a corner boss
GLASS_TO_BACK = 11.0                 # (measured) glass front -> back face of the housing

# --------------------------------------------------------------------- case
LAYER = 0.2              # print layer height
CL = 0.75                # pocket clearance per side (from standard-tilt: 0.25 printed too tight)
WALL = 2.0
FLOOR = 2.0
BACK_GAP = 0.7           # housing back -> floor (0.7 puts the screw seat on a whole layer)
CORNER_R = 6.5           # outer corner
BACK_CHAMFER = 1.5       # 45 degrees, on the bed
FRONT_FILLET = 1.2       # round over the front outer edge
LIP_FILLET = 0.5         # round over the pocket's lip, round the glass

SCREW_CLEAR_D = 3.4
SCREW_HEAD_D = 8.0       # head recess (measured on the real screws)
SCREW_L = 3.0            # under the head to the tip (measured)
SCREW_WEB = 1.0          # plastic between the head and the boss; the screw bites SCREW_L - SCREW_WEB
CUP_D = SCREW_HEAD_D + 2 * 1.2
USB_CUT = (8.5, 13.0)    # X x Y, room for the plug's overmold
SPK_CUT = (9.0, 7.0)
PIN_D = 2.6              # BOOT / RST / battery switch, for a paper clip: ~3.4 inside, ~4.9 outside
VENT = (40.0, 2.0)       # slot size
VENT_Y = (-12.0, -6.0, 0.0, 6.0, 12.0)

# ------------------------------------------------------------------- derived
PX, PY = BW / 2 + CL, BH / 2 + CL
W, H = 2 * (PX + WALL), 2 * (PY + WALL)
Z_FRONT = 0.0
Z_FLOOR_IN = -GLASS_TO_BACK - BACK_GAP
Z_BACK = Z_FLOOR_IN - FLOOR
Z_HEAD = -GLASS_TO_BOSS - SCREW_WEB

L.GROUP = "case"
L.setup_scene()
L.clear("case")
boolean, rbox, cyl = L.boolean, L.rbox, L.cyl

# ----------------------------------------------------------------- the shell
c = BACK_CHAMFER
rings = [(W - 2 * c, H - 2 * c, CORNER_R - c, Z_BACK)]
rings += L.fillet_rings(W, H, CORNER_R, Z_BACK + c, Z_FRONT, 0.0, FRONT_FILLET, steps=12)
case = L.rrect_loft("Case", rings)

# the pocket for the module
pocket = [(2 * PX, 2 * PY, BOARD_R + CL, Z_FLOOR_IN)]
for k in range(9):       # quarter-round flare up to the front face
    a = math.pi / 2 * k / 8
    g = LIP_FILLET * (1 - math.cos(a))
    pocket.append((2 * (PX + g), 2 * (PY + g), BOARD_R + CL + g, Z_FRONT - LIP_FILLET * (1 - math.sin(a))))
g = LIP_FILLET + 1.0
pocket.append((2 * (PX + g), 2 * (PY + g), BOARD_R + CL + g, Z_FRONT + 1.0))
boolean(case, L.rrect_loft("cut_pocket", pocket), 'DIFFERENCE')

# screw cups up to the corner bosses, each run 1 mm into the two walls of its corner
for x, y in BOSSES:
    sx, sy = math.copysign(1, x), math.copysign(1, y)
    x0, x1 = abs(x) - CUP_D / 2, PX + 1.0
    y0, y1 = abs(y) - CUP_D / 2, PY + 1.0
    boolean(case, rbox("cup", sx * (x0 + x1) / 2, sy * (y0 + y1) / 2, x1 - x0, y1 - y0, CUP_D / 2,
                       Z_FLOOR_IN - 0.3, -GLASS_TO_BOSS), 'UNION')
for x, y in BOSSES:
    boolean(case, cyl("cut_screw", x, y, Z_BACK - 1, -GLASS_TO_BOSS + 1, SCREW_CLEAR_D), 'DIFFERENCE')
    boolean(case, cyl("cut_head", x, y, Z_BACK - 1, Z_HEAD, SCREW_HEAD_D), 'DIFFERENCE')
    # recess roof in two one-layer steps, a slot and then a square, before the round hole:
    # each layer bridges straight across the one below
    s = SCREW_CLEAR_D / 2
    slot = math.sqrt((SCREW_HEAD_D / 2) ** 2 - s ** 2) - 0.2   # half-length, clear of the recess rim
    for half, top in ((slot, LAYER), (s, 2 * LAYER)):
        boolean(case, L.hull("cut_step", [(x + i * s, y + j * half, z) for i in (-1, 1) for j in (-1, 1)
                                          for z in (Z_HEAD - 0.5, Z_HEAD + top)]), 'DIFFERENCE')

# openings, straight through the floor
def opening(name, x, y, w, h, r):
    boolean(case, rbox(name, x, y, w, h, r, Z_BACK - 1, Z_FLOOR_IN + 1), 'DIFFERENCE')

opening("cut_usb", *USB_C, *USB_CUT, 2.0)
opening("cut_spk", *SPEAKER, *SPK_CUT, 2.0)
for y in VENT_Y:
    opening("cut_vent", 0.0, y, *VENT, 1.0)
# paper-clip holes, wider outside. BOOT and RST are 3.5 mm apart, so they share one slot:
# two round holes would leave a sliver between them
for btns in ((BTN_BOOT, BTN_RST), (BTN_BATT,)):
    pts = []
    for x, y in btns:
        for d, z in ((PIN_D + 3.0, Z_BACK - 1), (PIN_D, Z_FLOOR_IN + 1)):
            pts += L.rrect_pts(x, y, d, d, d / 2, z, 16)
    boolean(case, L.hull("cut_pin", pts), 'DIFFERENCE')

if L.stats(case)[0]:      # only when needed: on a sound mesh the weld can itself pinch an edge
    L.clean(case)
L.paint(case, "case_body", (0.85, 0.45, 0.25), 0.6)

# ------------------------------------------------------------------- export
n = L.write_stl(os.path.join(HERE, "case.stl"), case, Matrix.Identity(4))
nm, vol = L.stats(case)
print(f"case {W:.1f} x {H:.1f} x {Z_FRONT - Z_BACK:.1f} mm, {n} tris, non-manifold {nm}, {vol:.1f} cm3; "
      f"screw {SCREW_L:.0f} mm: {SCREW_WEB:.1f} through the case, {SCREW_L - SCREW_WEB:.1f} into the module")
if bpy.app.background:
    for o in list(bpy.data.objects):     # the startup cube, camera and light
        if not o.get("s3case"):
            bpy.data.objects.remove(o, do_unlink=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "s3_case.blend"))
