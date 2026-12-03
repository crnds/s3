"""iMac (2021+)-style bent-blade stand with a tilting hinge (run inside Blender).

    p = "/Users/eunitembam2/s3/case/imac/make_stand.py"; exec(open(p).read(), {"__file__": p})

Runs make_case.py first (STAND = "tilt"), then builds and exports:

  stand.stl        foot + bent blade + hinge knuckles, one piece   print standing on the foot
  tilt_hub.stl     slim tongue, screws to the case back (4 x M3)    print plate down
  hinge_bolt.stl   10 x 2 printable bolt, round cap = left hinge end print cap down
  hinge_nut.stl    knurled round cap nut = right hinge end          print cap down
  thread_test_bolt.stl / thread_test_nut.stl                        print these first

The hinge reads as one cylinder (HINGE_D) across the top of the blade, like the iMac:
blade knuckle | case hub tongue | blade knuckle, with the bolt's cap and the nut's
cap closing the two ends. Turning the right cap squeezes the blade knuckles onto
the tongue: smooth friction at any angle. A hex key under the left cap stops the
bolt turning with it.

World frame: desk z = 0, viewer at -Y, tilt axis along X at (y = 0, z = AXIS_Z).
Tilt t = screen lean back from vertical.
"""
import importlib, math, os, sys
import bpy
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.path.expanduser("~/s3/case")
sys.path.insert(0, HERE)
import cadlib as L
importlib.reload(L)

CASE = {"__file__": os.path.join(HERE, "make_case.py"), "__name__": "__main__"}
exec(compile(open(CASE["__file__"]).read(), CASE["__file__"], "exec"), CASE)
assert CASE["STAND"] == "tilt", "set STAND = 'tilt' in make_case.py"
Z_BACK, HUB_Y, HUB_W, HUB_H, HUB_CY = CASE["Z_BACK"], CASE["HUB_Y"], CASE["HUB_W"], CASE["HUB_H"], CASE["HUB_CY"]
HUB_SCREWS, USB_C, CH = CASE["HUB_SCREWS"], CASE["USB_C"], CASE["H"]

# ---------------------------------------------------------------- parameters
TILT_SHOW = 8.0
AXIS_Z = 58.0             # hinge height above the desk
AXIS_BEHIND = 11.0        # hinge axis behind the case's back face (hinge radius + 2)

# blade (side profile = one bent strip, like the iMac's folded aluminium)
ALPHA = 15.0              # blade lean: top forward of the bend, degrees from vertical
T = 6.0                   # blade / bend thickness
BEND_R = 8.0              # bend radius at the strip's centreline
BLADE_W = 44.0
CABLE_SLOT = (9.0, 20.0)  # oval cable hole through the blade (w, length along the blade)

# foot
FOOT_W, FOOT_T = 60.0, 6.2       # thin plate, about the blade's width (strip sits 0.1 inside it)
FOOT_FRONT = -50.0        # y of the front edge (the screen's weight sits forward of the hinge)
FOOT_BACK = 30.0          # y of the rear edge: the foot runs on behind the bend, like the iMac's
FOOT_R = 6.0
BALLAST = dict(slots=3, w=14.0, rib=3.0, depth=4.0, y0=-45.0, y1=25.0)   # pockets under the foot

# hinge
HINGE_D = 18.0
TONGUE_HALF = 10.0        # case hub tongue spans |x| < this
GAP = 0.3                 # tongue to knuckle, each side: the friction squeeze
BOLT_D, PITCH = 10.0, 2.0
BORE_D = 10.6
CAP_T = 4.0               # bolt cap and nut cap length outside the knuckles
KEY_AF, KEY_T = 12.0, 2.5 # hex key under the bolt cap (anti-rotation)
NUT_STEM_D, NUT_STEM_L = 14.0, 6.0
NUT_CLEAR = 0.3
HUB_PLATE_T = 5.0
M3_PILOT_D = 2.6

COL_CASE = (0.38, 0.52, 0.80)   # iMac blue, darker for the display...
COL_STAND = (0.60, 0.71, 0.90)  # ...lighter for the stand
COL_CAP = (0.80, 0.82, 0.86)

L.GROUP = "stand"
L.clear("stand")
rbox, cyl, hull, boolean = L.rbox, L.cyl, L.hull, L.boolean

Z_AX = Z_BACK - AXIS_BEHIND
KX = BLADE_W / 2 - CAP_T                # knuckle ends; the caps finish the hinge flush with the blade sides
KR = HINGE_D / 2


def case_to_world(t_deg):
    th = math.radians(90.0 - t_deg)
    return (Matrix.Translation((0, 0, AXIS_Z)) @ Matrix.Rotation(th, 4, 'X')
            @ Matrix.Translation((0, -HUB_Y, -Z_AX)))


# ------------------------------------------------------------------ stand
a = math.radians(ALPHA)
zc = T / 2 + 0.1                                          # foot strip centreline (0.1 inside the foot plate)
y_s = -BEND_R * math.cos(a) + math.tan(a) * (AXIS_Z - zc - BEND_R - BEND_R * math.sin(a))
path = [(FOOT_FRONT + 15.0, zc), (y_s, zc)]
for k in range(1, 25):                                    # bend: direction 0 -> 90 + ALPHA degrees
    ph = math.radians((90 + ALPHA) * k / 24)
    path.append((y_s + BEND_R * math.sin(ph), zc + BEND_R - BEND_R * math.cos(ph)))
path.append((0.0, AXIS_Z))                                # blade up to the hinge axis
stand = L.extrude_x("Stand", L.offset_path(path, T / 2), -BLADE_W / 2, BLADE_W / 2)
y_rear = max(p[0] for p in path) + T / 2
boolean(stand, rbox("foot", 0, (FOOT_FRONT + FOOT_BACK) / 2, FOOT_W, FOOT_BACK - FOOT_FRONT, FOOT_R, 0.0, FOOT_T), 'UNION')
y_rear = max(y_rear, FOOT_BACK)
boolean(stand, L.cyl_x("knuckle", 0, AXIS_Z, KR, -KX, KX, seg=96), 'UNION')
for s in (-1, 1):   # cradles for the two end caps, so the hinge ends flush with the blade sides
    boolean(stand, L.cyl_x(f"cut_cap{s}", 0, AXIS_Z, KR + 0.4, min(s * KX, s * (BLADE_W / 2 + 1)),
                           max(s * KX, s * (BLADE_W / 2 + 1)), seg=96), 'DIFFERENCE')
# cable hole, centred on the straight part of the blade
bx, bz = path[-2]
mid = Vector(((bx + 0.0) / 2, (bz + AXIS_Z) / 2))
along = Vector((0.0 - bx, AXIS_Z - bz)).normalized()
sw, sl = CABLE_SLOT
slot_pts = []
for end in (-1, 1):
    c = mid + along * end * (sl / 2 - sw / 2)
    for i in range(24):
        th = 2 * math.pi * i / 24
        x = (sw / 2) * math.cos(th)
        d = (sw / 2) * math.sin(th)
        for depth in (-T, T):          # through the blade (normal direction)
            nrm = Vector((-along.y, along.x))
            p = c + along * d + nrm * depth
            slot_pts.append((x, p.x, p.y))
boolean(stand, hull("cut_cable", slot_pts), 'DIFFERENCE')
# ballast pockets under the foot (ribs keep every bridge <= 16 mm)
n, w, rib = BALLAST["slots"], BALLAST["w"], BALLAST["rib"]
span = n * w + (n - 1) * rib
for i in range(n):
    xc = -span / 2 + w / 2 + i * (w + rib)
    boolean(stand, rbox(f"cut_ballast{i}", xc, (BALLAST["y0"] + BALLAST["y1"]) / 2, w, BALLAST["y1"] - BALLAST["y0"],
                        2.0, -1.0, BALLAST["depth"]), 'DIFFERENCE')
# hinge: room for the tongue, bore, nut-stem counterbore (right), hex key recess (left)
boolean(stand, L.cyl_x("cut_tongue", 0, AXIS_Z, KR + 0.6, -TONGUE_HALF - GAP, TONGUE_HALF + GAP, seg=96), 'DIFFERENCE')
boolean(stand, L.cyl_x("cut_bore", 0, AXIS_Z, BORE_D / 2, -KX - 1, KX + 1, teardrop=(0, 1)), 'DIFFERENCE')
boolean(stand, L.cyl_x("cut_stem", 0, AXIS_Z, (NUT_STEM_D + 0.6) / 2, KX - NUT_STEM_L, KX + 1, teardrop=(0, 1)), 'DIFFERENCE')
Rk = (KEY_AF + 0.4) / math.sqrt(3)
key_yz = [(Rk * math.cos(math.radians(90 + 60 * i)), AXIS_Z + Rk * math.sin(math.radians(90 + 60 * i))) for i in range(6)]
boolean(stand, hull("cut_key", [(x, y, z) for x in (-KX - 1, -KX + KEY_T + 0.1) for y, z in key_yz]), 'DIFFERENCE')
L.clean(stand)

# ------------------------------------------------------------------ case hub (case-local coords)
hub_pts = (L.rrect_pts(0, HUB_CY, HUB_W, HUB_H, 4.0, Z_BACK - HUB_PLATE_T) + L.rrect_pts(0, HUB_CY, HUB_W, HUB_H, 4.0, Z_BACK)
           + L.circle_yz(HUB_Y, Z_AX, KR, -TONGUE_HALF, 96) + L.circle_yz(HUB_Y, Z_AX, KR, TONGUE_HALF, 96))
hub = hull("TiltHub", hub_pts)
boolean(hub, L.cyl_x("cut_hub_bore", HUB_Y, Z_AX, BORE_D / 2, -TONGUE_HALF - 1, TONGUE_HALF + 1, teardrop=(0, -1)), 'DIFFERENCE')
for i, (x, y) in enumerate(HUB_SCREWS):
    boolean(hub, cyl(f"cut_pilot{i}", x, y, Z_BACK - 7.0, Z_BACK + 1, M3_PILOT_D), 'DIFFERENCE')
L.clean(hub)

# ------------------------------------------------------------------ bolt + nut (own frames: axis = Z, z = 0 at the outer cap face)
x_of_bolt = lambda z: z - (KX + CAP_T)          # bolt-local z -> world x
z_thread0 = (TONGUE_HALF + GAP) + (KX + CAP_T)   # thread starts in the right knuckle
z_tip = (KX + CAP_T) * 2 - 1.4                   # stops 1.4 mm short of the nut's closed face


def round_cap(name, h, chamfer=0.6):
    return [(r * math.cos(2 * math.pi * i / 96), r * math.sin(2 * math.pi * i / 96), z)
            for r, z in ((KR - chamfer, 0.0), (KR, chamfer), (KR, h)) for i in range(96)]


def make_bolt(name, z_plain, z_end, cap_h=CAP_T):
    b = hull(name, round_cap(name, cap_h))
    boolean(b, hull(name + "_key", L.hex_pts(KEY_AF, cap_h - 0.2, vertex_up=True) + L.hex_pts(KEY_AF, cap_h + KEY_T, vertex_up=True)), 'UNION')
    boolean(b, L.thread(name + "_thr", BOLT_D, PITCH, cap_h - 0.5, z_end, plain_until=z_plain, tip_chamfer=True), 'UNION')
    L.clean(b)
    return b


def make_nut(name, cap_h, stem_l, knurl=True):
    nb = hull(name, round_cap(name, cap_h))
    stem = cyl(name + "_stem", 0, 0, cap_h - 0.2, cap_h + stem_l, NUT_STEM_D)
    boolean(nb, stem, 'UNION')
    blind = 1.4
    boolean(nb, L.thread(name + "_cut", BOLT_D, PITCH, blind, cap_h + stem_l + 1.0, clearance=NUT_CLEAR), 'DIFFERENCE')
    d0 = BOLT_D + 2 * NUT_CLEAR
    boolean(nb, cyl(name + "_ch", 0, 0, cap_h + stem_l - 1.0, cap_h + stem_l + 0.5, d0 - 0.5, d0 + 2.0), 'DIFFERENCE')
    if knurl:   # fine grip on the cap only, phase-offset from the 96-segment rim
        for i in range(36):
            ang = 2 * math.pi * i / 36 + math.radians(1.875)
            boolean(nb, cyl(f"{name}_k{i}", (KR + 0.35) * math.cos(ang), (KR + 0.35) * math.sin(ang), 0.9, cap_h - 0.6, 1.0), 'DIFFERENCE')
    L.clean(nb)
    return nb


bolt = make_bolt("HingeBolt", z_thread0, z_tip)
nut = make_nut("HingeNut", CAP_T, NUT_STEM_L)
tb = make_bolt("ThreadTestBolt", None, 14.0, cap_h=3.0)
tn = make_nut("ThreadTestNut", 3.0, 6.0, knurl=False)

# ------------------------------------------------------------------ export (print orientation)
X180 = Matrix.Rotation(math.pi, 4, 'X')
I4 = Matrix.Identity(4)
for f in ("base.stl", "base_plate.stl", "bolt.stl", "knob.stl", "washer.stl"):    # the dome design's files
    if os.path.exists(os.path.join(HERE, f)):
        os.remove(os.path.join(HERE, f))
for fn, ob, M in (("stand.stl", stand, I4), ("tilt_hub.stl", hub, X180), ("hinge_bolt.stl", bolt, I4),
                  ("hinge_nut.stl", nut, I4), ("thread_test_bolt.stl", tb, I4), ("thread_test_nut.stl", tn, I4)):
    L.write_stl(os.path.join(HERE, fn), ob, M)
    nm, vol = L.stats(ob)
    print(f"{fn:22s} non-manifold {nm:3d}  {vol:6.1f} cm3")
for ob in (tb, tn):
    ob.hide_set(True); ob.hide_render = True

# ------------------------------------------------------------------ assemble
case_ob = bpy.data.objects["Case"]
case_parts = [o for o in bpy.data.objects if o.get("s3case") == "case"] + [hub]
for o in case_parts:
    o.matrix_world = case_to_world(TILT_SHOW)
Ry = lambda s: Matrix.Rotation(s * math.pi / 2, 4, 'Y')
bolt.matrix_world = Matrix.Translation((-(KX + CAP_T), 0, AXIS_Z)) @ Ry(1)      # local z -> +x
L.paint(case_ob, "case_imac", COL_CASE, 0.35)
L.paint(hub, "case_imac", COL_CASE, 0.35)
L.paint(stand, "stand_imac", COL_STAND, 0.3)
for ob in (bolt, nut):
    L.paint(ob, "cap_silver", COL_CAP, 0.25)


def bvh(ob, M=None):
    M = ob.matrix_world if M is None else M
    me = ob.data
    return BVHTree.FromPolygons([M @ v.co for v in me.vertices], [p.vertices[:] for p in me.polygons])


# nut: local z -> -x; spin it so its thread phase meets the bolt's (preview only)
bolt_t = bvh(bolt)
best = None
for deg in range(0, 360, 6):
    M = Matrix.Translation((KX + CAP_T + 0.02, 0, AXIS_Z)) @ Ry(-1) @ Matrix.Rotation(math.radians(deg), 4, 'Z')
    hits = len(bvh(nut, M).overlap(bolt_t))
    if best is None or hits < best[0]:
        best = (hits, deg)
nut.matrix_world = Matrix.Translation((KX + CAP_T, 0, AXIS_Z)) @ Ry(-1) @ Matrix.Rotation(math.radians(best[1]), 4, 'Z')
bpy.context.view_layer.update()

# ------------------------------------------------------------------ checks
plug = rbox("tmp_plug", USB_C[0], USB_C[1], 7.0, 12.5, 2.0, Z_BACK - 32.0, Z_BACK)
static = [bvh(stand), bvh(bolt), bvh(nut)]
free = []
for t in range(-25, 41):
    M = case_to_world(t)
    movers = [("case", bvh(case_ob, M)), ("hub", bvh(hub, M)), ("usb plug", bvh(plug, M))]
    hit = [nm for nm, tr in movers if any(tr.overlap(s) for s in static)]
    if not hit:
        free.append(t)
bpy.data.objects.remove(plug, do_unlink=True)
runs, cur = [], []
for t in free:
    if cur and t != cur[-1] + 1:
        runs.append(cur); cur = []
    cur.append(t)
if cur:
    runs.append(cur)
print("free tilt range:", ", ".join(f"{r[0]:+d}..{r[-1]:+d} deg" for r in runs) or "none")
print(f"thread preview: nut phase {best[1]} deg, {best[0]} overlapping faces with the bolt (0 = clean mesh)")
print(f"stand footprint y {FOOT_FRONT:.0f}..{y_rear:+.1f}, x +-{FOOT_W / 2:.0f}; blade bend starts at y {y_s:+.1f}")

# tipping: centre of mass, and the push at the screen's top edge that would tip it backwards
PLA = 1.24 * 0.5
BALLAST_G = 100.0         # steel in the foot pockets (about 12 cm3 of space)
for t in (TILT_SHOW, free[0] if free else 0, free[-1] if free else 0):
    M = case_to_world(t)
    pts = [(sum((M @ v.co for v in case_ob.data.vertices), Vector()) / len(case_ob.data.vertices), L.stats(case_ob)[1] * PLA + 80.0 + L.stats(hub)[1] * PLA),
           (Vector((0, (FOOT_FRONT + FOOT_BACK) / 2, 5)), L.stats(stand)[1] * PLA),
           (Vector((0, (BALLAST["y0"] + BALLAST["y1"]) / 2, 2)), BALLAST_G)]
    m = sum(w for _, w in pts)
    c = sum((p * w for p, w in pts), Vector()) / m
    top = M @ Vector((0, CH / 2, 0))
    push_n = m / 1000 * 9.81 * (y_rear - c.y) / max(top.z, 1)
    print(f"tilt {t:+.0f}: {m:.0f} g, centre of mass y {c.y:+.1f} (foot {FOOT_FRONT:.0f}..{y_rear:+.0f}); "
          f"tips backwards at ~{push_n:.1f} N on the top edge (a firm tap is ~1 N)")
