"""Wheels that fit every car: one size here, scaled to a car's own rims in the game. Built about 0, 0, 0 with +w outboard, see "rims" in garage.xml."""
import math
import numpy as np
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt
from golfkit.mesher import Geo, distance, grid_faces, inside, round_corners, spaced
from golfkit.surface import Curve
from golfkit.trim import lathe


def polar(r, a):
    return np.stack([r * np.cos(a), r * np.sin(a)], -1)


def inset(poly, by):
    """A convex outline with all its edges moved inwards."""
    P = np.asarray(poly, float)
    u, v = P[1] - P[0], P[2] - P[1]
    if u[0] * v[1] - u[1] * v[0] < 0:
        P = P[::-1]
    out, n = [], len(P)
    for i in range(n):
        a, b, c = P[i - 1], P[i], P[(i + 1) % n]
        u, v = (b - a) / np.linalg.norm(b - a), (c - b) / np.linalg.norm(c - b)
        p, q = b + by * np.array([-u[1], u[0]]), b + by * np.array([-v[1], v[0]])
        t = np.linalg.solve(np.stack([u, -v], 1), q - p)
        out.append(p + u * t[0])
    return np.array(out)


class Rims:
    def __init__(self, cfg, scene):
        self.c, self.sc, self.segments = cfg, scene, cfg.i("rims.segments")

    # ------------------------------------------------------- openings
    def spokes(self, k):
        """Openings between straight spokes."""
        n, half = self.c.i(k + "count"), self.c.arr(k + "half")
        (r0, r1), (big, small) = self.c.nums(k + "between"), self.c.nums(k + "corners")
        side = lambda r: math.pi / n - np.arcsin(np.interp(r, *half.T) / r)          # half angle of an opening at radius r
        r = np.linspace(r1, r0, 9)
        a = side(r)
        arc = lambda q, f, t, m: [(*polar(q, x), 0) for x in np.linspace(f, t, m)[1:-1]]
        pts = [(*polar(r[0], -a[0]), big), *arc(r1, -a[0], a[0], 9), (*polar(r[0], a[0]), big), *[(*polar(q, x), 0) for q, x in zip(r[1:-1], a[1:-1])],
               (*polar(r[-1], a[-1]), small), *arc(r0, a[-1], -a[-1], 5), (*polar(r[-1], -a[-1]), small), *[(*polar(q, -x), 0) for q, x in zip(r[-2:0:-1], a[-2:0:-1])]]
        one = np.array(round_corners(pts, 5))
        r = np.arange(r0 + 4, r1 - 3, 11.0)
        wide = np.interp(r, *half.T)
        lines = [polar(r, f * wide / r) for f in ((0,) if half[:, 1].max() < 14 else (-0.45, 0.45))]
        turn = lambda shapes, off: [self.turned(q, 2 * math.pi * (i + off) / n + math.pi / 2) for i in range(n) for q in shapes]
        return turn([one], 0.5), turn(lines, 0), (r0, r1)

    def crossed(self, k):
        """Openings between arms that cross each other on their way from the hub to the rim."""
        n, (r0, r1) = self.c.i(k + "count"), self.c.nums(k + "between")
        thick, corner, step = self.c.n(k + "width") / 2, self.c.n(k + "corner"), 2 * math.pi / n
        P, Q = (lambda i: polar(r0, i * step)), (lambda i: polar(r1, i * step))
        a, b, c, d = P(0), Q(1), P(1), Q(0)
        t = np.linalg.solve(np.stack([b - a, c - d], 1), c - a)
        cross = a + (b - a) * t[0]                                          # where the arms 0 -> 1 and 1 -> 0 meet
        back = self.turned(cross[None], -step)[0]
        diamond, far = inset([P(0), cross, Q(0), back], thick), inset([cross, Q(0), Q(1)][::-1], thick)
        # the openings along the rim follow its curve
        i = int(np.argmin(np.hypot(*far.T)))
        ends = np.delete(far, i, 0)
        angles = np.sort(np.arctan2(ends[:, 1], ends[:, 0]))
        far = np.array([far[i], *polar(r1 - thick * 0.4, np.linspace(angles[0], angles[1], 5))])
        shapes = [np.array(round_corners([(*p, corner if len(q) < 5 or m in (0, 1, 5) else 0) for m, p in enumerate(q)], 4)) for q in (diamond, far)]
        u = np.arange(0.06, 0.97, 9.0 / np.linalg.norm(b - a))[:, None]
        turn = lambda shapes: [self.turned(q, i * step + math.pi / 2) for i in range(n) for q in shapes]
        return turn(shapes), turn([a + (b - a) * u, c + (d - c) * u]), (r0 + 4, r1 - 2)

    def slots(self, k):
        n = self.c.i(k + "count")
        pts = self.c.pts(k + "outline")
        one = np.array(round_corners([(*polar(r, math.radians(a)), c) for r, a, c in pts], 4))
        r = np.array(sorted({p[0] for p in pts}))
        mid = [np.mean([p[1] for p in pts if p[0] == x]) + 180 / n for x in r]
        q = np.linspace(r[0], r[-1], 7)
        line = polar(q, np.radians(np.interp(q, r, mid)))
        turn = lambda q: [self.turned(q, 2 * math.pi * i / n) for i in range(n)]
        return turn(one), turn(line), (r[0] - 4, r[-1] + 4)

    @staticmethod
    def turned(P, t):
        c, s = math.cos(t), math.sin(t)
        return P @ np.array([[c, s], [-s, c]])

    # ------------------------------------------------------- one wheel
    def disc(self, prof, holes, lines, between):
        """The dished face with its openings, and the openings' sides. The face's normals are those of its section, tilted along the openings."""
        c, k = self.c, "rims."
        shape, R, roll, deep = Curve(prof, 4, 0.5), prof[-1, 0], c.n(k + "roll"), c.n(k + "depth")
        ring = lambda r, m: polar(r, np.linspace(0, 2 * math.pi, m, endpoint=False))
        segs = self.segments
        pts, edges, base = [ring(R, segs)], [(i, (i + 1) % segs) for i in range(segs)], segs
        for h in holes:
            edges += [(base + i, base + (i + 1) % len(h)) for i in range(len(h))]
            pts.append(h)
            base += len(h)
        fill = [np.zeros((1, 2))]
        for r in np.unique(np.r_[prof[1:-1, 0], np.arange(20, R - 6, 20.0)]):
            if not between[0] <= r <= between[1]:                             # among the spokes, only their own lines
                fill.append(ring(r, max(8, int(round(2 * math.pi * r / 24)))))
        q = np.vstack(fill + lines)
        keep = distance(pts[0], q) > 4
        for h in holes:
            keep &= ~inside(h, q) & (distance(h, q) > 3)
        q = q[keep]
        apart = np.sqrt(((q[:, None] - q[None]) ** 2).sum(-1)) + np.triu(np.full((len(q), len(q)), 1e9))
        q = q[apart.min(1) > 3] if len(q) else q
        co, _, faces, _, _, _ = delaunay_2d_cdt([Vector(p) for p in np.vstack(pts + [q])], edges, [], 0, 1e-4, True)
        co = np.array([tuple(p) for p in co])
        mid = np.array([co[list(f)].mean(0) for f in faces])
        ok = ~np.any([inside(h, mid) for h in holes], 0)
        r = np.maximum(np.hypot(*co.T), 1e-6)
        z, slope = shape(r), shape.slope(r)
        N = np.c_[-co[:, 0] / r * slope, np.ones(len(r)), -co[:, 1] / r * slope]
        rim, middles = np.vstack(holes), np.vstack([np.repeat(h.mean(0)[None], len(h), 0) for h in holes])
        far = np.sqrt(((co[:, None] - rim[None]) ** 2).sum(-1))
        at, near = far.argmin(1), far.min(1) < 0.3
        z = np.where(near, z - roll, z)
        way = middles[at] - co
        way /= np.maximum(np.linalg.norm(way, axis=1, keepdims=True), 1e-9)
        N += np.where(near[:, None], np.c_[way[:, 0], np.zeros(len(r)), way[:, 1]] * c.n(k + "tilt"), 0)
        N /= np.linalg.norm(N, axis=1, keepdims=True)
        V, F, base = [], [], 0
        for h in holes:
            m, top, mid_h = len(h), shape(np.hypot(*h.T)) - roll, h.mean(0)
            q = h + (h - mid_h) * 0.04
            V += [np.c_[h[:, 0], top, h[:, 1]], np.c_[q[:, 0], top - deep, q[:, 1]]]
            F += [(base + i, base + (i + 1) % m, base + m + (i + 1) % m, base + m + i) for i in range(m)]
            base += 2 * m
        face = Geo().add(np.c_[co[:, 0], z, co[:, 1]] + self.sc.origin, N, [f for f, good in zip(faces, ok) if good])
        return face, (np.vstack(V), F)

    def build(self):
        """{name: [objects]} for every design, and the wheel nuts for four and five studs."""
        c, sc, out = self.c, self.sc, {}

        def make(name, P, F, mat, look, angle):
            ob = sc.sheet(name, np.asarray(P, float) + sc.origin, F, mat, "Rims", lambda q: look(q - sc.origin), angle)
            sc.objects.remove(ob)
            now.append(ob)

        def lathed(name, prof, mat, look, angle, segs):
            V, F = lathe(prof, segs)
            make(name, np.c_[V[:, 0], V[:, 2], V[:, 1]], F, mat, look, angle)
        radial = lambda q: np.array([q[0], 0, q[2]]) / max(math.hypot(q[0], q[2]), 1e-6)
        edge = c.arr("rims.edge")
        middle = edge.mean(0)
        for el in c.children("rims.designs"):
            now, k = out.setdefault("Rim_" + el.tag, []), f"rims.designs.{el.tag}."
            kind = next(x.tag for x in el if x.tag not in ("face", "polished"))
            holes, lines, between = getattr(self, kind)(f"{k}{kind}.")
            holes = [spaced(h, c.n("rims.step"), True) for h in holes]
            prof, shiny = c.arr(k + "face"), c.text(k + "polished") == "yes"
            split = float(max(np.hypot(*h.T).max() for h in holes)) + 6 if shiny else prof[-1, 0]        # a polished wheel's face ends at its lip
            inner = np.vstack([prof[prof[:, 0] < split - 1], [[split, float(np.interp(split, *prof.T))]]]) if shiny else prof
            face, (Q, G) = self.disc(inner, holes, lines, between)
            now.append(sc.smooth("Face", face, "rim", "Rims", quads=False))
            sc.objects.remove(now[-1])
            mids = np.array([h.mean(0) for h in holes])

            def to_hole(q):
                m = mids[np.argmin(np.hypot(*(mids - [q[0], q[2]]).T))]
                return np.array([m[0] - q[0], 0, m[1] - q[2]])
            make("Sides", Q, G, "rim", to_hole, 40)
            lip = "rimLip" if shiny else "rim"
            if shiny:
                r = np.unique(np.r_[split, prof[prof[:, 0] > split, 0]])
                lathed("Dish", np.c_[r, Curve(prof, 4, 0.5)(r)], lip, lambda q: np.array([0, 1.0, 0]) - radial(q), 40, self.segments)
            lathed("Edge", edge, lip, lambda q: radial(q) * (math.hypot(q[0], q[2]) - middle[0]) + np.array([0, q[1] - middle[1] + 3, 0]), 40, self.segments)
            back = np.vstack([[prof[-1, 0] - 1, prof[-1, 1] - 14], c.arr("rims.barrel")])
            lathed("Barrel", back, "rim", lambda q: -radial(q), 60, self.segments)
            lathed("Cap", c.arr("rims.cap"), "rimCap", lambda q: radial(q) * 0.6 + np.array([0, 1.0 if q[1] > 60 else 0.0, 0]), 30, 24)
        for studs in (4, 5):
            now = out.setdefault(f"Nuts_{studs}", [])
            ring, r, a, b = (c.n("rims.nut." + n) for n in (f"circle{studs}", "radius", "from", "to"))
            for i in range(studs):
                q, t = np.linspace(0, 2 * math.pi, 6, endpoint=False), 2 * math.pi * (i + 0.5) / studs + math.pi / 2
                C = np.array([ring * math.cos(t), 0, ring * math.sin(t)])
                V = np.vstack([np.c_[np.cos(q) * x, np.full(6, z), np.sin(q) * x] + C for x, z in ((r, a), (r, b - 2.5), (r * 0.72, b))])
                make(f"Nut{studs}{i}", V, grid_faces(3, 6, wrap_cols=True) + [tuple(range(12, 18))], "kitMetal", lambda p, C=C: p - C - [0, a, 0], 40)
        return out
