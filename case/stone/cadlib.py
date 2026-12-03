"""Mesh helpers shared by make_case.py and make_stand.py (run inside Blender).

1 Blender unit = 1 mm. Every object made here is tagged ob["s3case"] = <group>
so a rebuild can delete just its own parts.
"""
import math, struct
import bpy, bmesh
from mathutils import Vector

GROUP = "case"   # set by the calling script before building


def setup_scene():
    sc = bpy.context.scene
    sc.unit_settings.system = 'METRIC'
    sc.unit_settings.scale_length = 0.001
    sc.unit_settings.length_unit = 'MILLIMETERS'


def clear(group):
    for o in list(bpy.data.objects):
        if o.get("s3case") in (group, True):
            bpy.data.objects.remove(o, do_unlink=True)
    for m in list(bpy.data.meshes):
        if m.users == 0:
            bpy.data.meshes.remove(m)


def new_obj(name, bm):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    ob["s3case"] = GROUP
    bpy.context.scene.collection.objects.link(ob)
    return ob


def hull(name, pts):
    bm = bmesh.new()
    for p in pts:
        bm.verts.new(p)
    bmesh.ops.convex_hull(bm, input=bm.verts[:])
    # convex_hull leaves interior points as loose verts
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    return new_obj(name, bm)


def rrect_pts(cx, cy, w, h, r, z, seg=10):
    r = min(r, w / 2, h / 2)
    out = []
    for qx, qy, a0 in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
        ox, oy = cx + qx * (w / 2 - r), cy + qy * (h / 2 - r)
        for i in range(seg + 1):
            a = math.radians(a0 + 90 * i / seg)
            out.append((ox + r * math.cos(a), oy + r * math.sin(a), z))
    return out


def rbox(name, cx, cy, w, h, r, z0, z1):
    """Rounded-rectangle prism along Z (convex)."""
    return hull(name, rrect_pts(cx, cy, w, h, r, z0) + rrect_pts(cx, cy, w, h, r, z1))


def rrect_loft(name, rings, cx=0.0, cy=0.0, seg=24):
    """Rounded-rectangle rings [(w, h, r, z), ...] (z increasing) joined into one
    closed solid. Unlike rbox/hull the profile may be concave, so this is how
    filleted edges are made: sample the fillet arc as rings."""
    bm = bmesh.new()
    loops = [[bm.verts.new(p) for p in rrect_pts(cx, cy, w, h, r, z, seg)] for w, h, r, z in rings]
    n = len(loops[0])
    for a, b in zip(loops, loops[1:]):
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((a[i], a[j], b[j], b[i]))
    bm.faces.new(loops[0][::-1])
    bm.faces.new(loops[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    return new_obj(name, bm)


def loft_rings(name, rings):
    """Closed solid through point rings [[(x, y, z), ...], ...] of equal length, in order.
    The two end rings are closed with a fan from their centroid (they must be star-shaped)."""
    bm = bmesh.new()
    loops = [[bm.verts.new(p) for p in r] for r in rings]
    n = len(loops[0])
    for a, b in zip(loops, loops[1:]):
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((a[i], a[j], b[j], b[i]))
    for loop in (loops[0], loops[-1]):
        c = bm.verts.new(sum((v.co for v in loop), Vector()) / n)
        for i in range(n):
            bm.faces.new((c, loop[i], loop[(i + 1) % n]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    return new_obj(name, bm)


def smoothstep(e0, e1, v):
    """0 at e0, 1 at e1 (either order), smooth in between."""
    u = min(max((v - e0) / (e1 - e0), 0.0), 1.0)
    return u * u * (3 - 2 * u)


def fillet_rings(w, h, r, z0, z1, r_back, r_front, steps=10):
    """Rings for a rounded-rect slab from z0 to z1 whose back (z0) and front (z1)
    edges are rounded over with radii r_back / r_front (0 = square edge)."""
    out = []
    def ring(d, z):
        out.append((w - 2 * d, h - 2 * d, r - d, z))
    for k in range(steps + 1):                  # back arc: inset r_back -> 0
        ph = math.pi / 2 * k / steps
        ring(r_back * (1 - math.sin(ph)), z0 + r_back * (1 - math.cos(ph)))
        if not r_back:
            break
    for k in range(steps, -1, -1):              # front arc: inset 0 -> r_front
        ph = math.pi / 2 * k / steps
        ring(r_front * (1 - math.sin(ph)), z1 - r_front * (1 - math.cos(ph)))
        if not r_front:
            break
    return out


def cyl(name, x, y, z0, z1, d, d_top=None):
    """Cylinder along Z, or a cone/frustum when d_top is given."""
    if d_top is None:
        return rbox(name, x, y, d, d, d / 2, z0, z1)
    return hull(name, rrect_pts(x, y, d, d, d / 2, z0, 16) + rrect_pts(x, y, d_top, d_top, d_top / 2, z1, 16))


def circle_yz(cy, cz, r, x, seg=64):
    return [(x, cy + r * math.cos(2 * math.pi * i / seg), cz + r * math.sin(2 * math.pi * i / seg)) for i in range(seg)]


def cyl_x(name, cy, cz, r, x0, x1, teardrop=None, seg=64):
    """Cylinder along X. teardrop = (dy, dz) unit direction of a 45-degree roof point,
    for holes printed with their axis horizontal."""
    pts = circle_yz(cy, cz, r, x0, seg) + circle_yz(cy, cz, r, x1, seg)
    if teardrop:
        k = r * math.sqrt(2)
        for x in (x0, x1):
            pts.append((x, cy + teardrop[0] * k, cz + teardrop[1] * k))
    return hull(name, pts)


def extrude_x(name, pts_yz, x0, x1):
    """Simple (non-self-intersecting) polygon in the YZ plane, extruded along X."""
    bm = bmesh.new()
    a = [bm.verts.new((x0, y, z)) for y, z in pts_yz]
    b = [bm.verts.new((x1, y, z)) for y, z in pts_yz]
    n = len(pts_yz)
    bm.faces.new(a[::-1])
    bm.faces.new(b)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    return new_obj(name, bm)


def offset_path(path, half):
    """Centreline [(y, z), ...] -> closed outline of a strip `2 * half` thick."""
    left, right = [], []
    for i, (y, z) in enumerate(path):
        y0, z0 = path[max(i - 1, 0)]
        y1, z1 = path[min(i + 1, len(path) - 1)]
        dy, dz = y1 - y0, z1 - z0
        k = math.hypot(dy, dz)
        ny, nz = -dz / k, dy / k
        left.append((y + half * ny, z + half * nz))
        right.append((y - half * ny, z - half * nz))
    return left + right[::-1]


def revolve(name, profile, seg=128):
    """Closed (r, z) polygon with r > 0 revolved about Z -> manifold ring solid."""
    bm = bmesh.new()
    rings = []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        ca, sa = math.cos(a), math.sin(a)
        rings.append([bm.verts.new((r * ca, r * sa, z)) for r, z in profile])
    n = len(profile)
    for i in range(seg):
        A, B = rings[i], rings[(i + 1) % seg]
        for k in range(n):
            bm.faces.new((A[k], A[(k + 1) % n], B[(k + 1) % n], B[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return new_obj(name, bm)


def boolean(target, cutter, op):
    mod = target.modifiers.new("b", 'BOOLEAN')
    mod.operation = op
    mod.object = cutter
    mod.solver = 'EXACT'
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(target.evaluated_get(dg))
    target.modifiers.clear()
    old = target.data
    target.data = me
    bpy.data.meshes.remove(old)
    bpy.data.objects.remove(cutter, do_unlink=True)


def clean(ob):
    """Weld boolean slivers (sub-0.02 mm) so the STL is watertight."""
    bm = bmesh.new(); bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.02)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges[:], dist=0.02)
    bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if e.is_boundary], sides=8)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    bmesh.ops.delete(bm, geom=[e for e in bm.edges if not e.link_faces], context='EDGES')
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_edges], context='VERTS')
    bm.to_mesh(ob.data); bm.free()


def stats(ob):
    bm = bmesh.new(); bm.from_mesh(ob.data)
    nm = sum(1 for e in bm.edges if not e.is_manifold)
    vol = bm.calc_volume() / 1000.0
    bm.free()
    return nm, vol


def mat(name, rgb, rough=0.5):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*rgb, 1)
    bsdf.inputs["Roughness"].default_value = rough
    m.diffuse_color = (*rgb, 1)
    return m


def paint(ob, name, rgb, rough=0.5):
    ob.data.materials.clear()
    ob.data.materials.append(mat(name, rgb, rough))


def write_stl(path, ob, M):
    """M maps the object's mesh coordinates to print orientation; the part is then
    centred on X/Y and dropped onto z = 0."""
    me = ob.data
    me.calc_loop_triangles()
    tris = [[M @ me.vertices[i].co for i in t.vertices] for t in me.loop_triangles]
    allp = [p for t in tris for p in t]
    off = Vector(((min(p.x for p in allp) + max(p.x for p in allp)) / -2,
                  (min(p.y for p in allp) + max(p.y for p in allp)) / -2, -min(p.z for p in allp)))
    with open(path, "wb") as f:
        f.write(b"s3 case".ljust(80, b" "))
        f.write(struct.pack("<I", len(tris)))
        for t in tris:
            a, b, c = (p + off for p in t)
            n = (b - a).cross(c - a).normalized()
            f.write(struct.pack("<12fH", *n, *a, *b, *c, 0))
    return len(tris)


# ------------------------------------------------------------------ threads
def thread_profile(u, crest=0.125, root=0.25):
    """0..1 radial height along one pitch: flat crest, 60-degree-ish flanks, flat root."""
    f = (1.0 - crest - root) / 2
    if u < crest:
        return 1.0
    if u < crest + f:
        return 1.0 - (u - crest) / f
    if u < crest + f + root:
        return 0.0
    return (u - crest - f - root) / f


def thread(name, d_major, pitch, z0, z1, clearance=0.0, plain_until=None, tip_chamfer=False, seg=96, rows_per_pitch=16):
    """Right-hand threaded rod along Z from z0 to z1, built as a cylindrical heightfield
    (manifold by construction). The same call with clearance > 0 is the cutter for the
    matching nut. Below plain_until the rod is a plain cylinder at the major diameter."""
    depth = 0.6134 * pitch                        # ISO external thread depth
    r_maj = d_major / 2 + clearance
    r_min = r_maj - depth
    zs = []
    if plain_until is not None and plain_until > z0:
        zs += [z0, plain_until]
        start = plain_until
    else:
        start = z0
    dz = pitch / rows_per_pitch
    n = max(1, int(math.ceil((z1 - start) / dz)))
    zs += [start + (z1 - start) * k / n for k in range(1 if zs else 0, n + 1)]
    bm = bmesh.new()
    rings = []
    for z in zs:
        ring = []
        for i in range(seg):
            th = 2 * math.pi * i / seg
            if plain_until is not None and z < plain_until - 1e-6:
                r = r_maj
            else:
                u = ((z - z0) / pitch - th / (2 * math.pi)) % 1.0
                r = r_min + depth * thread_profile(u)
                if tip_chamfer:
                    r = min(r, r_min + 0.3 + (z1 - z))   # 45-degree lead-in at the tip
            ring.append(bm.verts.new((r * math.cos(th), r * math.sin(th), z)))
        rings.append(ring)
    for a, b in zip(rings, rings[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            bm.faces.new((a[i], a[j], b[j], b[i]))
    bot = bm.verts.new((0, 0, zs[0]))
    top = bm.verts.new((0, 0, zs[-1]))
    for i in range(seg):
        j = (i + 1) % seg
        bm.faces.new((bot, rings[0][j], rings[0][i]))
        bm.faces.new((top, rings[-1][i], rings[-1][j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return new_obj(name, bm)


def hex_pts(af, z, x=0.0, y=0.0, vertex_up=False):
    R = af / math.sqrt(3)
    off = 0.0 if vertex_up else 30.0
    return [(x + R * math.cos(math.radians(off + 60 * i)), y + R * math.sin(math.radians(off + 60 * i)), z) for i in range(6)]
