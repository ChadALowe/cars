"""Light alloy wheels with spokes in pairs, a deep polished lip, low tyres and big brake discs."""
import math
import numpy as np
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt
from golfkit.mesher import grid_faces, inside, round_corners, spaced
from golfkit.surface import Curve
from golfkit.wheels import Wheels as Shared


class Wheels(Shared):
    RIM, CAP, NUT = "steel", "gloss", "steel"                                      # what these are made of
    START, NUTS_AT = 0.0, 0.5                                                       # degrees of the first pair of spokes, and where the nuts are between one pair and the next

    def __init__(self, cfg, scene, trim):
        super().__init__(cfg, scene, trim)
        n = lambda k: cfg.n("wheel.spokes." + k)
        self.pairs, self.r0, self.r1 = cfg.i("wheel.spokes.pairs"), n("inner"), n("outer")
        self.start = math.radians(self.START)
        self.measure()

    def measure(self):
        # by radius: how far a spoke's middle is from the middle of its pair, and half its width
        reach = [self.r0, self.r1]
        self.apart = lambda r: np.interp(r, reach, self.c.nums("wheel.spokes.apart"))
        self.half = lambda r: np.interp(r, reach, self.c.nums("wheel.spokes.half"))

    def windows(self):
        """Outlines of the openings between the pairs and inside each pair."""
        out, (big, small), turn = [], self.c.nums("wheel.spokes.corners"), math.pi / self.pairs
        a, b = self.c.nums("wheel.spokes.slot")
        r = np.linspace(self.r1, self.r0, 6)
        side = turn - np.arcsin((self.apart(r) + self.half(r)) / r)                 # half angle of the wide opening at each radius
        arc = lambda q, t0, t1, k: [(q * math.cos(t), q * math.sin(t), 0) for t in np.linspace(t0, t1, k)[1:-1]]
        at = lambda q, t, c=0: (q * math.cos(t), q * math.sin(t), c)
        wide = [at(r[0], -side[0], big), *arc(r[0], -side[0], side[0], 11), at(r[0], side[0], big), *[at(q, t) for q, t in zip(r[1:-1], side[1:-1])],
                at(r[-1], side[-1], small), *arc(r[-1], side[-1], -side[-1], 5), at(r[-1], -side[-1], small), *[at(q, -t) for q, t in zip(r[-2:0:-1], side[-2:0:-1])]]
        gap = lambda q: float(self.apart(q) - self.half(q))
        slot = [(a, -gap(a), gap(a) * 0.95), (b, -gap(b), gap(b) * 0.6), (b, gap(b), gap(b) * 0.6), (a, gap(a), gap(a) * 0.95)]
        for k in range(self.pairs):
            for pts, step, t in ((wide, 9, (2 * k + 1) * turn), (slot, 7, 2 * k * turn)):
                c, s = math.cos(t), math.sin(t)
                out.append(spaced(round_corners(pts, 4), step, True) @ np.array([[c, s], [-s, c]]))
        return out

    def spokes(self, segs):
        """The dished face with the openings cut out, and the openings' walls."""
        prof = self.c.arr("wheel.disc")
        shape, R, deep, roll = Curve(prof, 6, 0.5), prof[-1, 0], self.c.n("wheel.spokes.depth"), self.c.n("wheel.spokes.roll")
        circle = lambda r, k: np.c_[np.cos(q := np.linspace(0, 2 * math.pi, int(k), endpoint=False)), np.sin(q)] * r
        holes = self.windows()
        pts, edges, base = [circle(R, segs)], [(i, (i + 1) % segs) for i in range(segs)], segs
        for h in holes:
            edges += [(base + i, base + (i + 1) % len(h)) for i in range(len(h))]
            pts.append(h)
            base += len(h)
        pts += [circle(r, k) for r, k in self.c.pts("wheel.rings")]
        r = np.arange(self.r0 + 8, self.r1 - 4, 14.0)
        for k in range(self.pairs):                                                # points along the middle of every spoke
            t = 2 * math.pi * k / self.pairs + self.start
            u, v = np.array([math.cos(t), math.sin(t)]), np.array([-math.sin(t), math.cos(t)])
            pts += [np.sqrt(r ** 2 - self.apart(r) ** 2)[:, None] * u + (self.apart(r) * way)[:, None] * v for way in (1, -1)]
        co, _, faces, _, _, _ = delaunay_2d_cdt([Vector(p) for p in np.vstack(pts)], edges, [], 0, 1e-4, True)
        co = np.array([tuple(p) for p in co])
        mid = np.array([co[list(f)].mean(0) for f in faces])
        ok = ~np.any([inside(h, mid) for h in holes], 0)
        z = shape(np.hypot(*co.T))
        rim, near = np.vstack(holes), lambda q: np.hypot(*q.T) < self.r1 - 1
        z = np.where((np.sqrt(((co[:, None] - rim[None]) ** 2).sum(-1)).min(1) < 0.5) & near(co), z - roll, z)     # the spokes' edges are rolled over
        face = np.c_[co[:, 0], z, co[:, 1]], [f for f, k in zip(faces, ok) if k]
        V, F, base = [], [], 0
        for h in holes:
            m, top, c = len(h), shape(np.hypot(*h.T)) - roll * near(h), h.mean(0)
            q = h + (h - c) * 0.03
            V += [np.c_[h[:, 0], top, h[:, 1]], np.c_[q[:, 0], top - deep, q[:, 1]]]
            F += [(base + i, base + (i + 1) % m, base + m + (i + 1) % m, base + m + i) for i in range(m)]
            base += 2 * m
        return face, (np.vstack(V), F), holes

    def build(self):
        sc, segs, meshes = self.sc, self.c.i("mesh.wheelSegments"), []

        def make(name, P, F, mat, look, angle):
            meshes.append(sc.sheet(name, np.asarray(P, float) + sc.origin, F, mat, "Wheels", lambda c: look(c - sc.origin), angle))

        def away(r, o):
            """Faces look away from the ring at radius r and offset o."""
            def look(c):
                q = math.hypot(c[0], c[2])
                return np.array([c[0], 0, c[2]]) / max(q, 1e-6) * (q - r) + np.array([0, c[1] - o, 0])
            return look

        def turned(name, prof, mat, look, angle, n=segs):
            make(name, *self.turned(name, prof, mat, n)[:2], mat, look, angle)
        for part, mat, angle in (("tyre", "tyre", 28), ("rim", self.RIM, 34), ("barrel", self.RIM, 60), ("brake", "brake", 30), ("hat", "gloss", 30), ("backing", "gapDark", 30), ("cap", self.CAP, 30)):
            turned(part.capitalize(), self.c.pts(f"wheel.{part}.section"), mat, away(*self.c.nums(f"wheel.{part}.awayFrom")), angle)
        (P, F), (Q, G), holes = self.spokes(segs)
        make("Spokes", P, F, "alloy", lambda c: np.array([0, 1.0, 0]), 34)
        make("SpokeWalls", Q, G, "alloy", lambda c: self._to_hole(c, holes), 40)
        n, (ring, r, a, b) = self.c.i("wheel.nuts.count"), (self.c.n("wheel.nuts." + k) for k in ("circle", "radius", "from", "to"))
        for i in range(n):
            t = 2 * math.pi * (i + self.NUTS_AT) / n + self.start
            C = np.array([ring * math.cos(t), 0, ring * math.sin(t)])
            q = np.linspace(0, 2 * math.pi, 6, endpoint=False)
            V = np.vstack([np.c_[np.cos(q) * k, np.full(6, z), np.sin(q) * k] + C for k, z in ((r, a), (r, b - 2), (r * 0.75, b))])
            make(f"Nut{i}", V, grid_faces(3, 6, wrap_cols=True) + [tuple(range(12, 18))], self.NUT, lambda c, C=C: c - C - [0, a, 0], 40)
        return meshes
