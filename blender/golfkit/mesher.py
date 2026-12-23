"""Turn outlines into Blender meshes: panels cut from the body, trim swept along edges, turned parts."""
import math
import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt
from .surface import normals


# ------------------------------------------------------------------ flat outlines
def round_corners(pts, step=9.0, closed=True):
    """(a, b[, r]) points -> polyline with arcs of radius r at the marked corners."""
    out, n = [], len(pts)
    for i, p in enumerate(pts):
        r = p[2] if len(p) > 2 else 0
        c = np.array(p[:2], float)
        if r <= 0 or (not closed and i in (0, n - 1)):
            out.append(c)
            continue
        a, b = np.array(pts[i - 1][:2], float) - c, np.array(pts[(i + 1) % n][:2], float) - c
        la, lb = np.linalg.norm(a), np.linalg.norm(b)
        a, b = a / la, b / lb
        half = math.acos(np.clip(a @ b, -1, 1)) / 2
        cut = min(r / math.tan(half), la * 0.49, lb * 0.49)
        r = cut * math.tan(half)
        mid = c + (a + b) / np.linalg.norm(a + b) * (r / math.sin(half))
        p0, p1 = c + a * cut, c + b * cut
        t0, t1 = math.atan2(*(p0 - mid)[::-1]), math.atan2(*(p1 - mid)[::-1])
        d = (t1 - t0 + math.pi) % (2 * math.pi) - math.pi
        k = max(2, int(math.ceil(abs(d) * r / step)))
        out += [mid + r * np.array([math.cos(t0 + d * j / k), math.sin(t0 + d * j / k)]) for j in range(k + 1)]
    return np.array(out)


def spaced(P, step, closed=False):
    """Add points so no segment is longer than step. Original points are kept."""
    P = np.asarray(P, float)
    Q = np.vstack([P, P[:1]]) if closed else P
    out = []
    for a, b in zip(Q[:-1], Q[1:]):
        k = max(1, int(math.ceil(np.linalg.norm(b - a) / step)))
        out += [a + (b - a) * j / k for j in range(k)]
    if not closed:
        out.append(Q[-1])
    return np.array(out)


def clean(P, eps=1.5, closed=True):
    """Drop points that sit on top of their neighbour."""
    keep = [P[0]]
    for q in P[1:]:
        if np.linalg.norm(q - keep[-1]) > eps:
            keep.append(q)
    if closed and len(keep) > 2 and np.linalg.norm(keep[0] - keep[-1]) <= eps:
        keep.pop()
    return np.array(keep)


def area(uv):
    x, y = uv[:, 0], uv[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def outlines(P, faces, weld=1e-5, spike=12.0):
    """Outlines of a flat triangle mesh, filled side on the left. Spikes sharper than `spike` degrees are cut off."""
    ids, rims = {}, set()
    at = [ids.setdefault(tuple(q), len(ids)) for q in np.round(np.asarray(P, float) / weld).astype(int)]
    Q = np.array(list(ids), float) * weld
    for f in faces:
        f = [at[i] for i in f]
        size = area(Q[f])
        for a, b in zip(f, f[1:] + f[:1]) if size > 0 else zip(f[1:] + f[:1], f):
            if a == b or size == 0:
                continue
            if (b, a) in rims:
                rims.remove((b, a))
            else:
                rims.add((a, b))
    after = {}
    for a, b in sorted(rims):
        after.setdefault(a, []).append(b)
    loops = []
    while after:
        first = last = next(iter(after))
        loop = [first]
        while True:
            here, ways = loop[-1], after[loop[-1]]
            back = Q[last] - Q[here]
            turn = lambda b: (math.atan2(*back[::-1]) - math.atan2(*(Q[b] - Q[here])[::-1])) % (2 * math.pi)
            last, b = here, min(ways, key=turn) if len(ways) > 1 else ways[0]
            ways.remove(b)
            if not ways:
                del after[here]
            if b == first:
                break
            loop.append(b)
        loops.append(Q[loop])
    tidy = []
    for loop in loops:
        k = 0
        while len(loop) > 2 and k < len(loop):
            a, b = loop[k - 1] - loop[k], loop[(k + 1) % len(loop)] - loop[k]
            size = np.linalg.norm(a) * np.linalg.norm(b)
            open_by = math.degrees(math.acos(np.clip(a @ b / size, -1, 1))) if size > 0 else 0
            if min(np.linalg.norm(a), np.linalg.norm(b)) < 4e-3 or open_by < spike or open_by > 179.9:
                loop, k = np.delete(loop, k, 0), max(0, k - 2)
            else:
                k += 1
        if len(loop) > 2 and abs(area(loop)) > 1e-5:
            tidy.append(loop)
    return tidy


def inside(poly, q):
    x, y = q[:, 0], q[:, 1]
    hit = np.zeros(len(q), bool)
    for (x0, y0), (x1, y1) in zip(poly, np.roll(poly, -1, 0)):
        cross = (y0 > y) != (y1 > y)
        if cross.any():
            hit ^= cross & (x < (x1 - x0) * (y - y0) / ((y1 - y0) if y1 != y0 else 1e-12) + x0)
    return hit


def winding(poly, q):
    """How often a closed line goes round each point, anticlockwise."""
    x, y, n = q[:, 0], q[:, 1], np.zeros(len(q), int)
    for (x0, y0), (x1, y1) in zip(poly, np.roll(poly, -1, 0)):
        if y0 != y1:
            n[((y0 > y) != (y1 > y)) & (x < (x1 - x0) * (y - y0) / (y1 - y0) + x0)] += 1 if y1 > y0 else -1
    return n


def distance(poly, q, closed=True):
    A = poly if closed else poly[:-1]
    B = np.roll(poly, -1, 0) if closed else poly[1:]
    best = np.full(len(q), 1e9)
    for a, b in zip(A, B):
        d = b - a
        t = np.clip(((q - a) @ d) / max(d @ d, 1e-9), 0, 1)
        best = np.minimum(best, np.hypot(*(q - a - t[:, None] * d).T))
    return best


def nearest(cloud, q):
    """Distance from each q to the closest point of cloud."""
    if not len(cloud) or not len(q):
        return np.full(len(q), 1e9)
    return np.sqrt(((q[:, None] - cloud[None]) ** 2).sum(-1).min(1))


# ------------------------------------------------------------------ mesh container
class Geo:
    """Vertices in (s, w, h) mm with normals, plus triangles and quads."""

    def __init__(self):
        self.P, self.N, self.F, self.count = [], [], [], 0

    def add(self, P, N, F):
        self.P.append(np.asarray(P, float))
        self.N.append(np.asarray(N, float))
        self.F += [tuple(int(i) + self.count for i in f) for f in F]
        self.count += len(P)
        return self

    def merge(self, other):
        for P in [np.vstack(other.P)]:
            self.add(P, np.vstack(other.N), other.F)
        return self

    def mirrored(self):
        g = Geo()
        m = np.array([1, -1, 1.0])
        return g.add(np.vstack(self.P) * m, np.vstack(self.N) * m, self.F)

    def arrays(self):
        return np.vstack(self.P), np.vstack(self.N), self.F


def _miter(P, N, closed=True):
    """In-surface sideways direction at each point of a line, scaled so offsets stay parallel at corners."""
    prev, nxt = np.roll(P, 1, 0), np.roll(P, -1, 0)
    if not closed:
        prev[0], nxt[-1] = P[0] - (P[1] - P[0]), P[-1] + (P[-1] - P[-2])
    a, b = np.cross(N, P - prev), np.cross(N, nxt - P)
    a /= np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-9)
    b /= np.maximum(np.linalg.norm(b, axis=1, keepdims=True), 1e-9)
    return (a + b) / np.maximum(1 + np.sum(a * b, axis=1, keepdims=True), 0.45)


class Mesher:
    def __init__(self, cfg):
        m = "mesh."
        self.edge, self.border, self.corner = cfg.n(m + "panelEdge"), cfg.n(m + "borderEdge"), cfg.n(m + "cornerStep")
        self.gap, self.lip_w, self.lip_d = cfg.n(m + "gap"), cfg.n(m + "lipWidth"), cfg.n(m + "lipDrop")
        self.flange, self.backing = cfg.n(m + "flange"), cfg.n(m + "gapBacking")
        self.rows = cfg.nums(m + "borderRows")

    def panel(self, proj, outer, holes=(), lines=(), edge=None, gap=None, flange=None, open_edge=None, offset=0.0,
              rows=None):
        """Mesh the part of the body inside `outer` (points on the surface), leaving out `holes`.

        Edges get a small rolled lip and a return flange, so neighbours meet in a real shut line.
        open_edge(P) marks edge points that should stay plain (for example on the centre line).
        """
        f, edge = proj.f, edge or self.edge
        gap = self.gap if gap is None else gap
        flange = self.flange if flange is None else flange
        g, rings = Geo(), []
        for k, loop in enumerate([outer, *holes]):
            P = clean(spaced(clean(np.asarray(loop, float)), self.border, True))
            P = proj.snap(P)
            N = normals(f, P)
            M = _miter(P, N)
            size = abs(area(proj.flat(P)))
            if (abs(area(proj.flat(P + M * 1.0))) < size) != (k == 0):
                M = -M                                   # M always points into the sheet
            plain = np.zeros(len(P), bool) if open_edge is None else open_edge(P)
            ends = np.zeros(len(P), bool)
            for i in np.flatnonzero(plain):                  # where a plain edge ends, the gap goes on along it
                before, after = i - 1, (i + 1) % len(P)
                if plain[before] != plain[after]:
                    along = P[before if plain[before] else after] - P[i]
                    M[i], ends[i] = along / np.linalg.norm(along), True
            g0, l0 = np.where(plain & ~ends, 0, gap), np.where(plain & ~ends, 0, self.lip_w)
            A = proj.snap(P + M * (g0 + l0)[:, None])
            A[plain & ~ends] = P[plain & ~ends]
            middle = plain & (np.abs(P[:, 1]) < 0.5)
            for Q in (P, A):
                Q[middle, 1] = 0.0                           # exactly on the centre line, so that both halves meet
            rings.append((P, N, M, A, plain, g0))
        flats = [proj.flat(r[3]) for r in rings]
        lo, hi = flats[0].min(0), flats[0].max(0)
        nx, ny = (np.maximum(1, np.round((hi - lo) / edge))).astype(int)
        gx, gy = np.meshgrid(np.linspace(lo[0], hi[0], nx + 1), np.linspace(lo[1], hi[1], ny + 1))
        grid = np.c_[gx.ravel(), gy.ravel()]
        keep = inside(flats[0], grid) & (distance(flats[0], grid) > edge * 0.5)
        for h in flats[1:]:
            keep &= ~inside(h, grid) & (distance(h, grid) > edge * 0.5)
        depths, rows = self.rows if rows is None else rows, []
        for d in depths:
            for P, N, M, A, plain, g0 in rings:
                q = proj.flat(proj.snap(P + M * d))[~plain]
                far = inside(flats[0], q) & (distance(flats[0], q) > (d - gap - self.lip_w) * 0.75)
                for h in flats[1:]:
                    far &= ~inside(h, q) & (distance(h, q) > (d - gap - self.lip_w) * 0.75)
                if rows:
                    far &= nearest(np.vstack(rows), q) > 6
                rows.append(q[far])
        rows = np.vstack(rows) if rows else np.zeros((0, 2))
        keep &= nearest(rows, grid) > edge * 0.45
        extra, extra_edges, start = [], [], sum(len(a) for a in flats)
        for line in lines:
            q = spaced(np.asarray(line, float), edge * 0.8)
            ok = inside(flats[0], q) & (distance(flats[0], q) > 5)
            for h in flats[1:]:
                ok &= ~inside(h, q) & (distance(h, q) > 5)
            keep &= distance(q, grid, closed=False) > edge * 0.3
            if len(rows):
                rows = rows[distance(q, rows, closed=False) > 5]
            last = None
            for p, good in zip(q, ok):
                if good:
                    extra.append(p)
                    if last is not None:
                        extra_edges.append((last, start + len(extra) - 1))
                    last = start + len(extra) - 1
                else:
                    last = None
        verts, edges, base = [], [], 0
        for a in flats:
            verts.append(a)
            edges += [(base + i, base + (i + 1) % len(a)) for i in range(len(a))]
            base += len(a)
        if extra:
            verts.append(np.array(extra))
        verts += [rows, grid[keep]]
        uv = np.vstack(verts)
        co, _, faces, orig, _, _ = delaunay_2d_cdt([Vector(p) for p in uv], edges + extra_edges, [], 0, 1e-4, True)
        co = np.array([tuple(p) for p in co])
        mid = np.array([co[list(t)].mean(0) for t in faces])
        ok = inside(flats[0], mid)
        for h in flats[1:]:
            ok &= ~inside(h, mid)
        faces = [t for t, k in zip(faces, ok) if k]
        P3 = proj.lift(co)
        ring_pts = np.vstack([r[3] for r in rings])
        for i, o in enumerate(orig):
            for j in o:
                if j < len(ring_pts):
                    P3[i] = ring_pts[j]
        N3 = normals(f, P3)
        if offset:
            P3 = P3 + N3 * offset
        g.add(P3, N3, faces)
        if flange > 0:
            for P, N, M, A, plain, g0 in rings:
                NA, n = normals(f, A), len(P)
                Mn = M / np.linalg.norm(M, axis=1, keepdims=True)
                B = P + M * g0[:, None] - N * self.lip_d
                C = P + M * g0[:, None] - N * flange
                NB = N - Mn
                NB /= np.linalg.norm(NB, axis=1, keepdims=True)
                quads = []
                for i in range(n):
                    j = (i + 1) % n
                    if plain[i] and plain[j]:
                        continue
                    quads += [(i, j, n + j, n + i), (n + i, n + j, 2 * n + j, 2 * n + i)]
                off = N * offset
                g.add(np.vstack([A + NA * offset, B + off, C + off]), np.vstack([NA, NB, -Mn]), quads)
        return g

    def backing_strip(self, proj, outer, open_edge=None):
        """Dark ribbon under a shut line, so gaps read as shadow and not as holes."""
        P = proj.snap(clean(spaced(clean(np.asarray(outer, float)), self.border * 1.6, True)))
        N = normals(proj.f, P)
        M = _miter(P, N)
        M /= np.maximum(np.linalg.norm(M, axis=1, keepdims=True), 1)     # no spikes at sharp corners
        plain = np.zeros(len(P), bool) if open_edge is None else open_edge(P)
        g, n = Geo(), len(P)
        V = np.vstack([P - N * self.backing + M * 14, P - N * self.backing - M * 14])
        for _ in range(4):                                              # and never closer to the paint than this
            V -= normals(proj.f, V) * np.maximum(proj.f(V) + self.backing * 0.6, 0)[:, None]
        quads = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n) if not (plain[i] and plain[(i + 1) % n])]
        g.add(V, np.vstack([N, N]), quads)
        return g.add(V, -np.vstack([N, N]), [q[::-1] for q in quads])      # the back shows between the trims inside


def sweep(P, N, profile, closed=False, flip=False, caps=True, close_profile=True):
    """Run a (sideways, up) profile along a line on the body. N is the surface normal at each point."""
    P, N = np.asarray(P, float), np.asarray(N, float)
    M = _miter(P, N, closed) * (-1 if flip else 1)
    prof = np.asarray(profile, float)
    m, n = len(prof), len(P)
    V = (P[:, None] + M[:, None] * prof[None, :, :1] + N[:, None] * prof[None, :, 1:2]).reshape(-1, 3)
    faces, across = [], m if close_profile else m - 1
    for i in range(n if closed else n - 1):
        for j in range(across):
            a, b = i * m, ((i + 1) % n) * m
            faces.append((a + j, a + (j + 1) % m, b + (j + 1) % m, b + j))
    if caps and not closed and close_profile:
        faces += [tuple(range(m)), tuple(range((n - 1) * m, n * m))]
    return V, faces


def grid_faces(rows, cols, wrap_cols=False, wrap_rows=False):
    f = []
    for i in range(rows if wrap_rows else rows - 1):
        for j in range(cols if wrap_cols else cols - 1):
            a, b = i * cols, ((i + 1) % rows) * cols
            f.append((a + j, a + (j + 1) % cols, b + (j + 1) % cols, b + j))
    return f


# ------------------------------------------------------------------ Blender objects
class Scene:
    """Makes objects in metres with the front of the car facing -Y."""

    def __init__(self, cfg):
        self.mid = cfg.n("dimensions.wheelbase") / 2
        self.drop = cfg.n("dimensions.lowered")            # how far the body sits below its standard height
        self.origin = np.array([self.mid, 0, self.drop])   # add this to parts that are modelled about 0, 0, 0
        self.cfg = cfg
        self.mats, self.objects = {}, []
        self.add_materials(cfg)

    def add_materials(self, cfg):
        for el in cfg.children("materials"):
            self.mats[el.tag] = self._material(cfg, el.tag)

    @staticmethod
    def _material(c, name):
        k = "materials." + name
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]
        hexa = c.text(k + ".color").lstrip("#")
        rgb = [int(hexa[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        lin = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in rgb]
        b.inputs["Base Color"].default_value = (*lin, 1)
        b.inputs["Metallic"].default_value = c.n(k + ".metallic")
        b.inputs["Roughness"].default_value = c.n(k + ".roughness")
        el = c.node(k)
        if el.find("coat") is not None:
            b.inputs["Coat Weight"].default_value = c.n(k + ".coat")
            b.inputs["Coat Roughness"].default_value = 0.04
        if el.find("alpha") is not None:
            b.inputs["Alpha"].default_value = c.n(k + ".alpha")
            m.surface_render_method = "BLENDED"
        m.diffuse_color = (*lin, 1)
        return m

    def collection(self, name):
        col = bpy.data.collections.get(name)
        if col is None:
            col = bpy.data.collections.new(name)
            bpy.context.scene.collection.children.link(col)
        return col

    def world(self, P):
        P = np.asarray(P, float)
        return np.c_[P[:, 1], P[:, 0] - self.mid, P[:, 2] - self.drop] / 1000.0

    def _object(self, name, me, col, origin=None):
        ob = bpy.data.objects.new(name, me)
        self.collection(col).objects.link(ob)
        if origin is not None:
            o = self.world(np.array([origin], float))[0]
            me.transform(__import__("mathutils").Matrix.Translation(-Vector(o)))
            ob.location = o
        self.objects.append(ob)
        return ob

    def smooth(self, name, geo, mat, col, origin=None, quads=True):
        """Mesh whose normals come straight from the body surface."""
        P, N, F = geo.arrays()
        V = self.world(P)
        Nw = np.c_[N[:, 1], N[:, 0], N[:, 2]]
        faces = []
        for t in F:
            a, b, c = V[t[0]], V[t[1]], V[t[2]]
            g = np.cross(b - a, c - a)
            if len(t) == 4:
                g = g + np.cross(c - a, V[t[3]] - a)
            faces.append(t if g @ Nw[list(t)].sum(0) >= 0 else t[::-1])
        me = bpy.data.meshes.new(name)
        me.from_pydata(V.tolist(), [], faces)
        if quads:
            bm = bmesh.new()
            bm.from_mesh(me)
            tris = [f for f in bm.faces if len(f.verts) == 3]
            bmesh.ops.join_triangles(bm, faces=tris, angle_face_threshold=0.35, angle_shape_threshold=0.7)
            bm.to_mesh(me)
            bm.free()
        me.materials.append(self.mats[mat])
        me.shade_smooth()
        me.normals_split_custom_set_from_vertices(Nw.tolist())
        return self._object(name, me, col, origin)

    def hard(self, name, P, faces, mat, col, angle=32, origin=None, recalc=True, weld=0.0, solid=False):
        """Mesh with edges sharper than `angle` left crisp."""
        V = self.world(P)
        me = bpy.data.meshes.new(name)
        me.from_pydata(V.tolist(), [], [tuple(int(i) for i in f) for f in faces])
        bm = bmesh.new()
        bm.from_mesh(me)
        if weld:
            bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld / 1000)
        bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-6)
        if recalc:
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me)
        bm.free()
        me.materials.append(self.mats[mat])
        me.shade_smooth()
        me.set_sharp_from_angle(angle=math.radians(angle))
        return self._object(name, me, col, origin)

    def sheet(self, name, P, faces, mat, col, toward, angle=40, origin=None):
        """Open sheet, turned so its faces look along `toward` (a direction in s, w, h, or a function of points)."""
        P = np.asarray(P, float)
        out = []
        for f in faces:
            q = P[list(f)]
            g = np.cross(q[1] - q[0], q[2] - q[0])
            if len(f) > 3:
                g = g + np.cross(q[2] - q[0], q[3] - q[0])
            t = toward(q.mean(0)) if callable(toward) else np.asarray(toward, float)
            # (s, w, h) is left handed next to Blender's (x, y, z), hence the sign
            out.append(tuple(f) if g @ t < 0 else tuple(f)[::-1])
        return self.hard(name, P, out, mat, col, angle, origin, recalc=False)

    def both(self, make, name, *a, **k):
        """Run a maker for the left (+w) and right (-w) side."""
        return make(name + "_L", 1, *a, **k), make(name + "_R", -1, *a, **k)
