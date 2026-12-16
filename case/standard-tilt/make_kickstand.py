"""Desk kickstand on a tilt hinge (run inside Blender).

    p = "/Users/eunitembam2/s3/case/standard-tilt/make_kickstand.py"; exec(open(p).read(), {"__file__": p})

Runs make_case.py first (STAND = "tilt"; the hinge's tongue is part of the case), then
builds and exports:

  kickstand.stl    hinge knuckles + one plain symmetric leg       print standing on the foot
  hinge_bolt.stl   10 x 2 printable bolt, round cap = left hinge end       print cap down
  hinge_nut.stl    fluted knob on a long stem = right hinge end           print knob down
  thread_test_bolt.stl / thread_test_nut.stl                              print these first

Like a photo frame: the case stands on its bottom edge and leans back onto the
leg. The hinge is knuckle | the case's tongue | knuckle on one 10 mm bolt: loosen
the knob, set the angle, tighten. The nut's stem runs right through the right
knuckle and presses the tongue onto the left one (bolt cap > left knuckle > tongue
< stem < knob), so nothing has to bend and any play up to MAX_PLAY closes. (The
first print squeezed the knuckles together instead: the bolt bottomed in the nut
first, and the knuckles are too stiff to close by hand anyway.) The leg ends in a round foot, so it meets the desk squarely at any angle.

World frame: desk z = 0, viewer at -Y, tilt axis along X. Tilt t = screen lean
back from vertical. Leg frame (the part's own): axis along X at the origin, leg
pointing -Z.
"""
import importlib, math, os, sys
import bpy, bmesh
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.path.expanduser("~/s3/case/standard-tilt")
sys.path.insert(0, HERE)
import cadlib as L
importlib.reload(L)

CASE = {"__file__": os.path.join(HERE, "make_case.py"), "__name__": "__main__"}
exec(compile(open(CASE["__file__"]).read(), CASE["__file__"], "exec"), CASE)
assert CASE["STAND"] == "tilt", "set STAND = 'tilt' in make_case.py"
Z_BACK, HUB_Y, USB_C, CH, SPK = CASE["Z_BACK"], CASE["HUB_Y"], CASE["USB_C"], CASE["H"], CASE["SPK"]
# the hinge geometry shared with the case's tongue
AXIS_BEHIND, HINGE_D, TONGUE_HALF, BORE_D = CASE["AXIS_BEHIND"], CASE["HINGE_D"], CASE["TONGUE_HALF"], CASE["BORE_D"]

# ---------------------------------------------------------------- parameters
TILT_SHOW = 22.0

# leg: one convex taper from the knuckle (HINGE_D) down to a round foot
LEG_L = 25.0              # hinge axis -> foot centre
FOOT_R = 4.0              # foot radius (the leg is 2 * FOOT_R thick at the foot)
LEG_W = 44.0              # = hinge length, cap face to cap face
FORK_D = 18.0             # the tongue's slot runs this far down the leg from the axis
EDGE_R = 1.0              # round-over on the cut edges (not on the hinge's fitted faces)
# plain leg: a straight, symmetric slab as wide as the hinge, tapering in thickness from
# the knuckle to a round foot
LEG_SEC_R = 3.5           # corner radius of the leg's sections
FOOT_FLAT = 0.6           # flat shaved off the foot's underside for the print bed (the desk
                          # touches the foot 54+ degrees round its curve, clear of the flat)

# hinge (HINGE_D, TONGUE_HALF, BORE_D come from make_case.py)
GAP_L, GAP_R = 0.05, 0.25 # tongue to knuckle: left is the clamped face, right is the sliding fit
BOLT_D, PITCH = 10.0, 2.0
CAP_T = 4.0               # bolt cap length outside the knuckle
KEY_AF, KEY_T = 12.0, 2.5 # hex key under the bolt cap (anti-rotation)
KEY_DEPTH = 3.0           # its recess: deeper than the key, so the cap always seats
NUT_STEM_D = 14.0
NUT_CLEAR = 0.3
MAX_PLAY = 2.8            # extra play in the print that the knob can still take up
KNOB_D, KNOB_L = 19.0, 10.0   # the axis is only AXIS_BEHIND (11) off the case's back: no room for a wider one
KNOB_OFF = 3.0            # knob to knuckle when the stem touches the tongue: the tightening travel (any more
                          # and the knob's end, x = 31, gets in the way of the BOOT pin hole at x = 32.7)
THREAD_X0 = 6.0           # the bolt's thread starts here (x from the hinge's middle), inside the tongue
TIP_X, NUT_FLOOR_X = 23.0, 27.0   # bolt tip, and the nut's closed end: the tip must never reach it
COIN_W, COIN_T = 2.2, 2.0 # coin slot in the knob's face

COL_CASE = (0.38, 0.52, 0.80)
COL_STAND = (0.60, 0.71, 0.90)
COL_CAP = (0.80, 0.82, 0.86)

L.GROUP = "stand"
L.clear("stand")
rbox, cyl, hull, boolean = L.rbox, L.cyl, L.hull, L.boolean

Z_AX = Z_BACK - AXIS_BEHIND
KX = LEG_W / 2 - CAP_T                    # knuckle ends; the bolt's cap seats on the left one
KR = HINGE_D / 2
SLOT_L, SLOT_R = -TONGUE_HALF - GAP_L, TONGUE_HALF + GAP_R    # the tongue's slot in the leg
NUT_STEM_L = KX + KNOB_OFF - TONGUE_HALF
KNOB_X = KX + KNOB_OFF + KNOB_L           # the knob's outer face
for _play in (0.0, MAX_PLAY):             # nothing may bottom out before the tongue is clamped
    _s = _play + GAP_L                    # how far the nut has moved in from the preview position
    assert NUT_FLOOR_X - _s - TIP_X >= 1.0, "the bolt would bottom in the nut"
    assert KNOB_OFF - _s >= 0.1, "the knob would land on the knuckle"
    assert TONGUE_HALF - _s >= THREAD_X0 + 1.0, "the nut would run onto the bolt's plain shank"

# ------------------------------------------------------------------ kickstand (leg frame)
N_Z = -(KR - FOOT_R) / LEG_L
N_Y = math.sqrt(1 - N_Z * N_Z)
Z_U, Z_L = KR * N_Z, -LEG_L + FOOT_R * N_Z      # where the flanks leave the knuckle / meet the foot


def half_t(z):
    """Half-thickness: the side profile is the hull of the knuckle and foot circles."""
    if z >= Z_U:
        return math.sqrt(max(KR * KR - z * z, 0.0))
    if z <= Z_L:
        return math.sqrt(max(FOOT_R ** 2 - (z + LEG_L) ** 2, 0.0))
    return (KR - N_Z * z) / N_Y


def half_w(z):
    if z >= -LEG_L:
        return KX - 0.05                         # just inside the knuckle's end faces
    dz = -LEG_L - z                              # foot: rounded in X as well
    return KX - 0.05 - FOOT_R + math.sqrt(max(FOOT_R ** 2 - dz * dz, 0.0))


def leg_ring(z):
    # near the knuckle the loft runs 0.4 inside the tangent flank, so it crosses the knuckle
    # cylinder at a clean angle instead of grazing it (a grazing union leaves slivers)
    a, b = half_w(z), half_t(z) - 0.4 * L.smoothstep(-12.0, -6.0, z)
    chord = math.sqrt(max(KR * KR - z * z, 0.0))   # the knuckle's end faces stay flat (caps seat there)
    r = min(LEG_SEC_R, 0.9 * b, 0.9 * a, max(b - chord, min(0.3, 0.9 * b)))
    return L.rrect_pts(0.0, 0.0, 2 * a, 2 * b, r, z, 8)


zs = [-0.6 * k for k in range(int(-Z_L / 0.6) + 1)]
a_l = math.degrees(math.asin((Z_L + LEG_L) / FOOT_R))
zs += [-LEG_L + FOOT_R * math.sin(math.radians(a_l - (88 + a_l) * k / 16)) for k in range(17)]
zs = sorted(set(round(z, 4) for z in zs), reverse=True)
leg = L.loft_rings("Kickstand", [leg_ring(z) for z in zs])
boolean(leg, L.cyl_x("knuckle", 0, 0, KR, -KX, KX, seg=96), 'UNION')   # exact knuckle + end faces
z_bed = -LEG_L - FOOT_R + FOOT_FLAT
boolean(leg, rbox("cut_flat", 0, 0, 4 * KX, 40, 1.0, z_bed - 10, z_bed), 'DIFFERENCE')
# the tongue's slot, bore, nut-stem hole (right), hex key recess (left)
boolean(leg, L.cyl_x("cut_tongue", 0, 0, KR + 0.6, SLOT_L, SLOT_R, seg=96), 'DIFFERENCE')
# ...run on down the leg as a fork, so the case's tongue can swing past the leg's flanks at steep tilts
boolean(leg, rbox("cut_fork", (SLOT_L + SLOT_R) / 2, 0, SLOT_R - SLOT_L, 2 * KR + 4, 1.0, -FORK_D, 0.0), 'DIFFERENCE')
boolean(leg, L.cyl_x("cut_bore", 0, 0, BORE_D / 2, -KX - 1, KX + 1, teardrop=(0, 1)), 'DIFFERENCE')
# stem hole, right through the right knuckle: a teardrop cut off flat STEM_ROOF below the
# knuckle's top, so the ring stays closed over a ~5.5 mm bridge
STEM_ROOF = 1.4
rs = (NUT_STEM_D + 0.6) / 2
z_flat = KR - STEM_ROOF
y_flat = rs * math.sqrt(2) - z_flat
stem_pts = [q for x in (SLOT_R - 1, KX + 1)
            for q in L.circle_yz(0, 0, rs, x, 96) + [(x, -y_flat, z_flat), (x, y_flat, z_flat)]]
boolean(leg, hull("cut_stem", stem_pts), 'DIFFERENCE')
Rk = (KEY_AF + 0.4) / math.sqrt(3)
key_yz = [(Rk * math.cos(math.radians(90 + 60 * i)), Rk * math.sin(math.radians(90 + 60 * i))) for i in range(6)]
boolean(leg, hull("cut_key", [(x, y, z) for x in (-KX - 1, -KX + KEY_DEPTH) for y, z in key_yz]), 'DIFFERENCE')
L.clean(leg)


def round_edges(ob, width, keep, min_angle=30.0, segments=4):
    """Round every edge sharper than min_angle, except those whose two vertices both
    satisfy keep(co) (fitted surfaces that must stay exact)."""
    bm = bmesh.new(); bm.from_mesh(ob.data)
    w = bm.edges.layers.float.get("bevel_weight_edge") or bm.edges.layers.float.new("bevel_weight_edge")
    for e in bm.edges:
        sharp = len(e.link_faces) == 2 and e.calc_face_angle(0) >= math.radians(min_angle)
        e[w] = 1.0 if sharp and not (keep(e.verts[0].co) and keep(e.verts[1].co)) else 0.0
    bm.to_mesh(ob.data); bm.free()
    mod = ob.modifiers.new("round", 'BEVEL')
    mod.limit_method = 'WEIGHT'
    mod.width, mod.segments = width, segments
    mod.use_clamp_overlap = True
    mod.miter_outer = 'MITER_ARC'
    ob.data.update()
    bpy.context.view_layer.update()        # else the depsgraph can hand back the stale, un-bevelled mesh
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    ob.modifiers.clear()
    old = ob.data; ob.data = me; bpy.data.meshes.remove(old)


# keep exact: everything inside the knuckles' radius beyond the tongue gap -- bore, stem
# hole, hex key recess and the end faces -- and the holes' rims in the slot (the clamped
# face needs its full area, and the right ring is too thin to round on both edges)
r_rim = math.hypot(y_flat, z_flat) + 0.05
round_edges(leg, EDGE_R, lambda co: math.hypot(co.y, co.z) < (KR + 0.01 if co.x < SLOT_L - 0.01 or co.x > SLOT_R + 0.01 else r_rim))
# (no L.clean after this: its 0.02 mm weld/dissolve folds the bevel's fine segments flat again)

# ------------------------------------------------------------------ bolt + nut (own frames: axis = Z, z = 0 at the outer cap face)
z_thread0 = THREAD_X0 + (KX + CAP_T)
z_tip = TIP_X + (KX + CAP_T)


def round_cap(name, h, chamfer=0.6):
    return [(r * math.cos(2 * math.pi * i / 96), r * math.sin(2 * math.pi * i / 96), z)
            for r, z in ((KR - chamfer, 0.0), (KR, chamfer), (KR, h)) for i in range(96)]


def make_bolt(name, z_plain, z_end, cap_h=CAP_T):
    b = hull(name, round_cap(name, cap_h))
    boolean(b, hull(name + "_key", L.hex_pts(KEY_AF, cap_h - 0.2, vertex_up=True) + L.hex_pts(KEY_AF, cap_h + KEY_T, vertex_up=True)), 'UNION')
    boolean(b, L.thread(name + "_thr", BOLT_D, PITCH, cap_h - 0.5, z_end, plain_until=z_plain, tip_chamfer=True), 'UNION')
    L.clean(b)
    return b


def nut_thread(nb, name, z_floor, z_mouth):
    """Cut the thread, closed at z_floor, with a lead-in at the mouth."""
    boolean(nb, L.thread(name + "_cut", BOLT_D, PITCH, z_floor, z_mouth + 1.0, clearance=NUT_CLEAR), 'DIFFERENCE')
    d0 = BOLT_D + 2 * NUT_CLEAR
    boolean(nb, cyl(name + "_ch", 0, 0, z_mouth - 1.0, z_mouth + 0.5, d0 - 0.5, d0 + 2.0), 'DIFFERENCE')
    L.clean(nb)
    return nb


def make_test_nut(name, cap_h, stem_l):
    nb = hull(name, round_cap(name, cap_h))
    boolean(nb, cyl(name + "_stem", 0, 0, cap_h - 0.2, cap_h + stem_l, NUT_STEM_D), 'UNION')
    return nut_thread(nb, name, 1.4, cap_h + stem_l)


def make_knob(name):
    R, c = KNOB_D / 2, 0.8
    nb = hull(name, [(q * math.cos(2 * math.pi * i / 96), q * math.sin(2 * math.pi * i / 96), z)
                     for q, z in ((R - c, 0.0), (R, c), (R, KNOB_L - c), (R - c, KNOB_L)) for i in range(96)])
    for i in range(8):        # finger flutes, 2 mm deep; they stay outside the stem
        ang = 2 * math.pi * i / 8 + math.radians(1.875)
        boolean(nb, cyl(f"{name}_f{i}", (R + 0.8) * math.cos(ang), (R + 0.8) * math.sin(ang), -1.0, KNOB_L + 1.0, 5.6), 'DIFFERENCE')
    boolean(nb, rbox(name + "_coin", 0, 0, KNOB_D + 4, COIN_W, 0.3, -1.0, COIN_T), 'DIFFERENCE')
    boolean(nb, cyl(name + "_stem", 0, 0, KNOB_L - 0.5, KNOB_L + NUT_STEM_L, NUT_STEM_D), 'UNION')
    return nut_thread(nb, name, KNOB_X - NUT_FLOOR_X, KNOB_L + NUT_STEM_L)


bolt = make_bolt("HingeBolt", z_thread0, z_tip)
nut = make_knob("HingeNut")
tb = make_bolt("ThreadTestBolt", None, 14.0, cap_h=3.0)
tn = make_test_nut("ThreadTestNut", 3.0, 6.0)

# ------------------------------------------------------------------ export (print orientation)
X180 = Matrix.Rotation(math.pi, 4, 'X')
I4 = Matrix.Identity(4)
for f in ("hinge_mount.stl", "tilt_hub.stl"):    # the wall plate's file; the hub is now part of the case
    if os.path.exists(os.path.join(HERE, f)):
        os.remove(os.path.join(HERE, f))
for fn, ob, M in (("kickstand.stl", leg, I4), ("hinge_bolt.stl", bolt, I4),
                  ("hinge_nut.stl", nut, I4), ("thread_test_bolt.stl", tb, I4), ("thread_test_nut.stl", tn, I4)):
    L.write_stl(os.path.join(HERE, fn), ob, M)
    nm, vol = L.stats(ob)
    print(f"{fn:22s} non-manifold {nm:3d}  {vol:6.1f} cm3")
for ob in (tb, tn):
    ob.hide_set(True); ob.hide_render = True

# ------------------------------------------------------------------ pose on the desk
case_ob = bpy.data.objects["Case"]
case_parts = [o for o in bpy.data.objects if o.get("s3case") == "case"]
Ry = lambda s: Matrix.Rotation(s * math.pi / 2, 4, 'Y')


def pose(t_deg):
    """Case leaning back t on its bottom edge, leg swung until its foot meets the desk.
    Returns (case matrix, leg matrix, leg angle from vertical) or None if the leg can't reach."""
    R = Matrix.Rotation(math.radians(90.0 - t_deg), 4, 'X') @ Matrix.Translation((0, -HUB_Y, -Z_AX))   # axis at origin
    h = -min((R @ v.co).z for v in case_ob.data.vertices)
    c = (h - FOOT_R) / LEG_L
    if not -1.0 < c < 1.0:
        return None
    beta = math.acos(c)
    return Matrix.Translation((0, 0, h)) @ R, Matrix.Translation((0, 0, h)) @ Matrix.Rotation(beta, 4, 'X'), math.degrees(beta)


def bvh(ob, M=None):
    M = ob.matrix_world if M is None else M
    me = ob.data
    return BVHTree.FromPolygons([M @ v.co for v in me.vertices], [p.vertices[:] for p in me.polygons])


# bolt + nut in the leg frame, the stem just touching the tongue; spin the nut so its thread phase meets the bolt's (preview only)
B_LOCAL = Matrix.Translation((-(KX + CAP_T), 0, 0)) @ Ry(1)      # bolt local z -> +x
bolt_t = bvh(bolt, B_LOCAL)
best = None
for deg in range(0, 360, 6):
    M = Matrix.Translation((KNOB_X + 0.02, 0, 0)) @ Ry(-1) @ Matrix.Rotation(math.radians(deg), 4, 'Z')
    hits = len(bvh(nut, M).overlap(bolt_t))
    if best is None or hits < best[0]:
        best = (hits, deg)
N_LOCAL = Matrix.Translation((KNOB_X + 0.02, 0, 0)) @ Ry(-1) @ Matrix.Rotation(math.radians(best[1]), 4, 'Z')


def place(t_deg):
    Mc, Ml, _ = pose(t_deg)
    for o in case_parts:
        o.matrix_world = Mc
    leg.matrix_world = Ml
    bolt.matrix_world = Ml @ B_LOCAL
    nut.matrix_world = Ml @ N_LOCAL
    bpy.context.view_layer.update()


L.paint(case_ob, "case_imac", COL_CASE, 0.35)
L.paint(leg, "stand_imac", COL_STAND, 0.3)
for ob in (bolt, nut):
    L.paint(ob, "cap_silver", COL_CAP, 0.25)

# ------------------------------------------------------------------ checks
PLA = 1.24 * 0.5           # g/cm3 at ~50 % infill
MODULE_G = 80.0
plug = rbox("tmp_plug", USB_C[0], USB_C[1], 7.0, 12.5, 2.0, Z_BACK - 32.0, Z_BACK)
spk = rbox("tmp_spk", SPK[0], SPK[1], 6.0, 5.0, 1.0, Z_BACK - 10.0, Z_BACK)   # JST 1.25 plug + the wire's bend
m_case = L.stats(case_ob)[1] * PLA + MODULE_G
m_leg = (L.stats(leg)[1] + L.stats(bolt)[1] + L.stats(nut)[1]) * PLA
case_c = sum((v.co for v in case_ob.data.vertices), Vector()) / len(case_ob.data.vertices)
ok = []
for t in range(5, 61):
    p = pose(t)
    if p is None:
        continue
    Mc, Ml, beta = p
    case_t = bvh(case_ob, Mc)
    hits = [f"case hits {nm}" for nm, o, M in (("leg", leg, Ml), ("bolt", bolt, Ml @ B_LOCAL), ("nut", nut, Ml @ N_LOCAL))
            if case_t.overlap(bvh(o, M))]
    low = min(min((Ml @ v.co).z for v in o.data.vertices) for o in (bolt, nut))    # caps above the desk?
    if low < 0.5:
        hits.append("caps on desk")
    plug_low = min((Mc @ v.co).z for v in plug.data.vertices)
    if bvh(spk, Mc).overlap(bvh(leg, Ml)):
        hits.append("speaker plug hits leg")
    if min((Mc @ v.co).z for v in spk.data.vertices) < 0.0:
        hits.append("speaker plug on desk")
    # support: the case's desk contact (front) to the foot (back); centre of mass must sit between
    front = min((Mc @ v.co).y for v in case_ob.data.vertices if (Mc @ v.co).z < 0.3)
    foot = (Ml @ Vector((0, 0, -LEG_L))).y
    com = ((Mc @ case_c) * m_case + (Ml @ Vector((0, 0, -LEG_L / 2))) * m_leg) / (m_case + m_leg)
    if com.y <= front:
        hits.append("stands upright on its own")
    if not hits:
        ok.append(t)
    if t % 5 == 0 or not hits and (t - 1 not in ok):
        print(f"tilt {t:2d}: leg {beta:4.1f} deg from vertical, hinge opened {beta + t:5.1f} deg; "
              f"forward margin {com.y - front:4.1f} mm, foot {foot - front:4.1f} mm behind the front contact; "
              f"USB plug end {plug_low:+.0f} mm{'; ' + ', '.join(hits) if hits else ''}")
for o in (plug, spk):
    bpy.data.objects.remove(o, do_unlink=True)
print(f"usable tilt: {ok[0]}..{ok[-1]} deg" if ok else "usable tilt: none")
print(f"weight ~{m_case + m_leg:.0f} g; thread preview: nut phase {best[1]} deg, {best[0]} overlapping faces (0 = clean)")
place(TILT_SHOW)
