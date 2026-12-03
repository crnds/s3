"""Stone case for the JC3248W535 (Guition 3.5", ESP32-S3), one printed part.

Run inside Blender:  p = ".../make_stone.py"; exec(open(p).read(), {"__file__": p})
1 Blender unit = 1 mm. Writes case.stl next to this file, in print orientation
(flat base on the bed). The pocket's top wall needs support, as in the other cases.

The case is a rugged rock: an ellipsoid with lumpy noise and chiselled facets, sawn
flat on one side. The module drops into a pocket in the sawn face so the glass sits
flush, the sawn face reaching at least RIM_MIN past it all round;
the face leans back TILT_DEG from vertical.
The rock is hollow behind the module and open at the base (USB-C, speaker plug,
BOOT/RST/battery pins); the cable leaves through a notch at the back of the base.
Four screws from behind go into the module's corner bosses, as in make_case.py,
each reached through a 9 mm screwdriver tunnel along its axis: the upper two come
out as holes on the back of the rock, the lower two through the open base.

Two frames:
  module frame -- viewed from the FRONT, X right, Y up, Z out of the glass, z = 0 the
                  glass front (same numbers as standard-tilt/make_case.py)
  world        -- Z up, desk at z = 0, the viewer at -Y
Board numbers and their sources: see standard-tilt/make_case.py.
"""
import importlib, math, os, random, sys
import bpy, bmesh
from mathutils import Vector, Matrix, noise
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.path.expanduser("~/s3/case/stone")
sys.path.insert(0, HERE)
import cadlib as L
importlib.reload(L)

# ------------------------------------------------------------ board (seller)
BW, BH = 94.5, 62.0
BOARD_R = 4.0
BOSSES = [(sx * 42.15, sy * 26.15) for sx in (-1, 1) for sy in (-1, 1)]
BOSS_D = 6.1
HOUSING = (82.94, 58.36)
USB_C = (-35.2, 4.9)
PWR_JST = (-34.5, -4.9)
BTN_BOOT = (32.7, -17.5)
BTN_RST = (36.2, -17.7)
BTN_BATT = (-31.1, 24.5)
SPK = (-22.0, -23.4)
GLASS_TO_BOSS = 7.5
GLASS_TO_BACK = 11.0

# --------------------------------------------------------------- pocket/floor
CL = 0.25
FLOOR = 2.0
BACK_GAP = 0.6
SCREW_CLEAR_D = 3.4
SCREW_HEAD_D = 8.0
SCREW_HEAD_H = 1.6
STANDOFF_D = 6.0
USB_CUT = (8.5, 13.0)
SPK_CUT = (9.0, 7.0)
PIN_D = 3.0
LIP_FILLET = 0.5
VENT_Y = (9.0, 14.0, 19.0)

# --------------------------------------------------------------------- rock
TILT_DEG = 25.0          # glass leans back from vertical
SCREEN_Z = 47.0          # world height of the glass centre
SEED = 7
ROCK_C = (0.0, 22.0, 42.0)           # body centre (world)
ROCK_R = (72.0, 58.0, 56.0)          # body half-extents
ROCK_E = 3.0                         # superellipsoid exponent: 2 = ellipsoid, higher = boxier (holds the flat face)
LUMP_AMP, LUMP_FREQ = 7.0, 1.2       # big lumps (mm, cycles per radius)
GRIT_AMP, GRIT_FREQ = 1.2, 5.0       # small knobbles
N_CHISEL = 9                         # flat broken facets
CHISEL_K = (0.80, 0.92)              # facet plane at this fraction of the support distance
RIM_MIN = 6.0            # sawn face must reach at least this far past the pocket edge (check)
WALL_MIN = 2.5           # cavity to outer surface
CAV_INSET = 1.5          # cavity rect inside the pocket outline
CAV_DEPTH = 16.0         # cavity reaches this far behind the floor before its 45-deg roof
NOTCH_W, NOTCH_H = 14.0, 9.0         # cable notch through the back of the base
TUNNEL_D = 9.0           # screwdriver tunnel along each screw axis

# ------------------------------------------------------------------- derived
PX, PY = BW / 2 + CL, BH / 2 + CL
Z_FRONT = 0.0
Z_FLOOR_IN = -GLASS_TO_BACK - BACK_GAP
Z_BACK = Z_FLOOR_IN - FLOOR
M_MOD = Matrix.Translation((0.0, 0.0, SCREEN_Z)) @ Matrix.Rotation(math.radians(90.0 - TILT_DEG), 4, 'X')
UP_M = (M_MOD.to_3x3() @ Vector((0, 1, 0)))        # module +Y in world
OUT_M = (M_MOD.to_3x3() @ Vector((0, 0, 1)))       # out of the glass, world

L.GROUP = "stone"
L.setup_scene()
for o in list(bpy.data.objects):      # drop every earlier case part (box case, kickstand, bolt, nut)
    if "s3case" in o.keys():
        bpy.data.objects.remove(o, do_unlink=True)
for m in list(bpy.data.meshes):
    if m.users == 0:
        bpy.data.meshes.remove(m)
boolean, rbox, cyl, hull = L.boolean, L.rbox, L.cyl, L.hull


def to_world(ob):
    """Cutter built in module-frame coordinates -> world."""
    ob.data.transform(M_MOD)
    return ob


def W(p):
    return M_MOD @ Vector(p)


# ------------------------------------------------------------------ the rock
rng = random.Random(SEED)
off1 = Vector((rng.uniform(-50, 50) for _ in range(3)))
off2 = Vector((rng.uniform(-50, 50) for _ in range(3)))
C = Vector(ROCK_C)
bm = bmesh.new()
bmesh.ops.create_icosphere(bm, subdivisions=5, radius=1.0)
for v in bm.verts:
    d = v.co.normalized()
    lump = noise.fractal(d * LUMP_FREQ + off1, 0.5, 2.0, 3, noise_basis='PERLIN_ORIGINAL')
    grit = noise.noise(d * GRIT_FREQ + off2, noise_basis='VORONOI_F2F1')
    q = d / sum(abs(c) ** ROCK_E for c in d) ** (1.0 / ROCK_E)
    p = Vector((q.x * ROCK_R[0], q.y * ROCK_R[1], q.z * ROCK_R[2]))
    v.co = C + p + d * (LUMP_AMP * lump + GRIT_AMP * (grit - 0.3))


def chop(bm, co, no):
    """Keep the side behind `no`; close the cut with a flat face."""
    res = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
                                 plane_co=co, plane_no=no, clear_outer=True)
    edges = [e for e in res["geom_cut"] if isinstance(e, bmesh.types.BMEdge)]
    bmesh.ops.holes_fill(bm, edges=edges)


def support(u):
    """Distance from the centre to the body's tangent plane with normal u (sampled)."""
    return max(Vector(p).dot(u) for p in _body)


_body = [v.co - C for v in bm.verts]


n_cut, tries = 0, 0
while n_cut < N_CHISEL and tries < 200:
    tries += 1
    u = Vector((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1))).normalized()
    if u.dot(OUT_M) > -0.05 or u.z < -0.35:       # leave the sawn face and the base alone
        continue
    chop(bm, C + u * support(u) * rng.uniform(*CHISEL_K), u)
    n_cut += 1
chop(bm, W((0, 0, Z_FRONT)), OUT_M)              # the sawn face, flush with the glass
chop(bm, Vector((0, 0, 0)), Vector((0, 0, -1)))  # the flat base
bmesh.ops.triangulate(bm, faces=bm.faces[:])
rock = L.new_obj("Stone", bm)

# sawn face must hold the pocket + RIM_MIN all round
bvh_out = BVHTree.FromObject(rock, bpy.context.evaluated_depsgraph_get())
short = []
ring = L.rrect_pts(0, 0, 2 * (PX + RIM_MIN), 2 * (PY + RIM_MIN), BOARD_R + CL + RIM_MIN, 0.0, seg=10)
for x, y, _ in ring:
    hit = bvh_out.ray_cast(W((x, y, 1.0)), -OUT_M, 3.0)
    if hit[0] is None or abs(hit[3] - 1.0) > 0.05:
        short.append((round(x, 1), round(y, 1)))
print(f"rim check: {len(ring) - len(short)}/{len(ring)} ok" + (f", short at {short[:6]}" if short else ""))

# ---------------------------------------------------------------- the pocket
lip = [(2 * PX, 2 * PY, BOARD_R + CL, Z_FLOOR_IN)]
for k in range(8):   # stops short of z = 0: a ring lying in the sawn face breaks the exact boolean
    ps = math.pi / 2 * k / 8
    g = LIP_FILLET * (1 - math.cos(ps))
    lip.append((2 * PX + 2 * g, 2 * PY + 2 * g, BOARD_R + CL + g, Z_FRONT - LIP_FILLET + LIP_FILLET * math.sin(ps)))
g = LIP_FILLET + 1.0
lip.append((2 * PX + 2 * g, 2 * PY + 2 * g, BOARD_R + CL + g, Z_FRONT + 1.0))
pocket = to_world(L.rrect_loft("cut_pocket", lip, seg=24))
for i, (x, y) in enumerate(BOSSES):   # standoffs: left standing by carving them out of the cutter
    boolean(pocket, to_world(cyl(f"standoff{i}", x, y, Z_FLOOR_IN - 1.0, -GLASS_TO_BOSS, STANDOFF_D)), 'DIFFERENCE')
boolean(rock, pocket, 'DIFFERENCE')

# ---------------------------------------------------------------- the hollow
# floor rect at Z_BACK, swept straight down to the desk; the roof behind the floor's
# top edge falls at 45 deg so it prints without support
cx, cy = PX - CAV_INSET, PY - CAV_INSET
cav = []
for sx in (-1, 1):
    for sy in (-1, 1):
        p = W((sx * cx, sy * cy, Z_BACK))
        cav.append(p)
        cav.append(p + Vector((0, CAV_DEPTH, -CAV_DEPTH)))
for p in list(cav):
    cav.append(Vector((p.x, p.y, -1.0)))
cav_ob = hull("cut_cavity", [tuple(p) for p in cav])
wall = min(bvh_out.find_nearest(cav_ob.matrix_world @ v.co)[3] for v in cav_ob.data.vertices if v.co.z > 0.5)
print(f"thinnest wall round the cavity corners: {wall:.1f} mm (min {WALL_MIN})")
boolean(rock, cav_ob, 'DIFFERENCE')

# ------------------------------------------------- floor holes (module frame)
for i, (x, y) in enumerate(BOSSES):
    boolean(rock, to_world(cyl(f"cut_screw{i}", x, y, Z_BACK - 1, -GLASS_TO_BOSS + 1, SCREW_CLEAR_D)), 'DIFFERENCE')
    boolean(rock, to_world(cyl(f"cut_head{i}", x, y, Z_BACK - 1, Z_BACK + SCREW_HEAD_H, SCREW_HEAD_D)), 'DIFFERENCE')
boolean(rock, to_world(rbox("cut_usb", USB_C[0], USB_C[1], USB_CUT[0], USB_CUT[1], 2.0, Z_BACK - 1, Z_FLOOR_IN + 1)), 'DIFFERENCE')
boolean(rock, to_world(rbox("cut_spk", SPK[0], SPK[1], SPK_CUT[0], SPK_CUT[1], 2.0, Z_BACK - 1, Z_FLOOR_IN + 1)), 'DIFFERENCE')
for name, (x, y) in (("boot", BTN_BOOT), ("rst", BTN_RST), ("batt", BTN_BATT)):
    boolean(rock, to_world(cyl(f"cut_pin_{name}", x, y, Z_BACK - 0.5, Z_FLOOR_IN + 0.5, PIN_D + 2.5, PIN_D)), 'DIFFERENCE')
for i, yc in enumerate(VENT_Y):
    boolean(rock, to_world(rbox(f"cut_vent{i}", 4.0, yc, 40.0, 2.0, 1.0, Z_BACK - 1, Z_FLOOR_IN + 1)), 'DIFFERENCE')




# ------------------------------------------------- screwdriver tunnels, one per screw
def tunnel(name, p0, p1, r, seg=48):
    """Round tube p0 -> p1 with a 45-deg teardrop roof pointing world-up."""
    ax = (p1 - p0).normalized()
    up = (Vector((0, 0, 1)) - ax * ax.z).normalized()
    side = ax.cross(up)
    pts = []
    for p in (p0, p1):
        pts += [tuple(p + r * (math.cos(a) * side + math.sin(a) * up))
                for a in (2 * math.pi * i / seg for i in range(seg))]
        pts.append(tuple(p + up * r * math.sqrt(2)))
    return hull(name, pts)


for i, (x, y) in enumerate(BOSSES):   # the lower two leave through the open base, nicking its rim
    boolean(rock, tunnel(f"cut_tunnel{i}", W((x, y, Z_BACK + 0.5)), W((x, y, Z_BACK - 200)), TUNNEL_D / 2), 'DIFFERENCE')

# cable notch: out of the cavity through the back of the base
boolean(rock, rbox("cut_notch", USB_C[0], 60.0, NOTCH_W, 120.0, 3.0, -1.0, NOTCH_H), 'DIFFERENCE')
L.clean(rock)

# --------------------------------------------------------------- module preview
FLANGE_T = 4.5
module = [rbox("ModuleGlass", 0, 0, BW, BH, 4.5, -FLANGE_T, 0.0),
          rbox("ModuleHousing", 0, 0, HOUSING[0], HOUSING[1], 3.0, -GLASS_TO_BACK, -FLANGE_T + 0.1),
          rbox("ModuleUSB", USB_C[0], USB_C[1], 3.3, 8.9, 1.6, -GLASS_TO_BACK - 0.01, -GLASS_TO_BACK + 3)]
for i, (x, y) in enumerate(BOSSES):
    module.append(cyl(f"ModuleBoss{i}", x, y, -GLASS_TO_BOSS, -FLANGE_T + 0.1, BOSS_D - 0.2))
for ob in module:
    to_world(ob)
    L.paint(ob, "module_black", (0.02, 0.02, 0.025), 0.25)
L.paint(module[2], "module_usb", (0.7, 0.7, 0.72), 0.3)
L.paint(rock, "stone", (0.42, 0.40, 0.37), 0.85)
bpy.context.view_layer.update()

# ------------------------------------------------------------------- export
n = L.write_stl(os.path.join(HERE, "case.stl"), rock, Matrix.Identity(4))
nm, vol = L.stats(rock)
xs = [v.co.x for v in rock.data.vertices]; ys = [v.co.y for v in rock.data.vertices]; zs = [v.co.z for v in rock.data.vertices]
standoff_len = (-GLASS_TO_BOSS) - Z_FLOOR_IN
print(f"stone {max(xs) - min(xs):.1f} x {max(ys) - min(ys):.1f} x {max(zs) - min(zs):.1f} mm (W x D x H), "
      f"tilt {TILT_DEG:.0f} deg, {len(rock.data.polygons)} faces, non-manifold {nm}, {vol:.1f} cm3; "
      f"screw length ~{FLOOR - SCREW_HEAD_H + standoff_len + 4.0:.0f} mm")
