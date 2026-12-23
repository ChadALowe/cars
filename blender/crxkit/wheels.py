"""Six-spoke light alloy wheels, low tyres and big front discs."""
import math
import numpy as np
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt
from golfkit.mesher import grid_faces, inside, round_corners, spaced
from golfkit.surface import Curve
from golfkit.wheels import Wheels as Shared


class Wheels(Shared):
    def windows(self):
        """Outlines of the openings between the spokes, all with parallel spoke edges."""
        W = "wheel."
        n = self.c.i(W + "spokes")
        r0, r1, h0, h1, cr = (self.c.n(W + "window." + k) for k in ("inner", "outer", "spokeInner", "spokeOuter", "corner"))
        out = []
        for k in range(n):
            mid, half = 2 * math.pi * (k + 0.5) / n, math.pi / n
            edge = lambda r, h: half - math.asin(min(0.999, h / r))          # half angle of the opening at radius r
            a0, a1 = max(edge(r0, h0), 0.05), edge(r1, h1)
            arc = [(r1 * math.cos(t), r1 * math.sin(t)) for t in np.linspace(-a1, a1, 11)]
            low = [(r0 * math.cos(t), r0 * math.sin(t)) for t in np.linspace(a0, -a0, 4)]
            pts = [(*arc[0], cr)] + [(*p, 0) for p in arc[1:-1]] + [(*arc[-1], cr), (*low[0], cr * 0.6), (*low[-1], cr * 0.6)]
            p = spaced(round_corners(pts, 5), 9, True)
            c, s = math.cos(mid), math.sin(mid)
            out.append(p @ np.array([[c, s], [-s, c]]))
        return out

    def spokes(self, segs):
        """Dished face with the openings cut out, their inner walls, and the walls' depth."""
        prof = self.c.arr("wheel.disc")
        shape, R, deep = Curve(prof, 5, 0.5), prof[-1, 0], self.c.n("wheel.spokeDepth")
        a = np.linspace(0, 2 * math.pi, segs, endpoint=False)
        holes = self.windows()
        pts, edges, base = [np.c_[np.cos(a), np.sin(a)] * R], [(i, (i + 1) % segs) for i in range(segs)], segs
        for h in holes:
            edges += [(base + i, base + (i + 1) % len(h)) for i in range(len(h))]
            pts.append(h)
            base += len(h)
        for r, k in ((0.1, 1), (20, 12), (36, 18), (52, 24), (62, 36), (184, segs)):
            b = np.linspace(0, 2 * math.pi, k, endpoint=False)
            pts.append(np.c_[np.cos(b), np.sin(b)] * r)
        n = self.c.i("wheel.spokes")
        for k in range(n):
            t = 2 * math.pi * k / n
            pts.append(np.array([[math.cos(t), math.sin(t)]]) * np.arange(76, 176, 14.0)[:, None])
        co, _, faces, _, _, _ = delaunay_2d_cdt([Vector(p) for p in np.vstack(pts)], edges, [], 0, 1e-4, True)
        co = np.array([tuple(p) for p in co])
        mid = np.array([co[list(f)].mean(0) for f in faces])
        ok = np.ones(len(faces), bool)
        for h in holes:
            ok &= ~inside(h, mid)
        # the edge of every spoke is rolled over a little before the wall drops away
        z = shape(np.hypot(*co.T))
        for h in holes:
            d = np.sqrt(((co[:, None] - h[None]) ** 2).sum(-1)).min(1)
            z = np.where(d < 0.5, z - 3.0, z)
        face = np.c_[co[:, 0], z, co[:, 1]], [f for f, k in zip(faces, ok) if k]
        V, F, base = [], [], 0
        for h in holes:
            m, zh = len(h), shape(np.hypot(*h.T)) - 3.0
            c = h.mean(0)
            V += [np.c_[h[:, 0], zh, h[:, 1]], np.c_[h[:, 0] + (h[:, 0] - c[0]) * 0.03, zh - deep, h[:, 1] + (h[:, 1] - c[1]) * 0.03]]
            F += [(base + i, base + (i + 1) % m, base + m + (i + 1) % m, base + m + i) for i in range(m)]
            base += 2 * m
        return face, (np.vstack(V), F), holes

    def build(self):
        W, sc = "wheel.", self.sc
        segs = self.c.i("mesh.wheelSegments")
        meshes = []
        out = lambda c: np.array([c[0], 0, c[2]])

        def make(name, P, F, mat, look, angle):
            meshes.append(sc.sheet(name, np.asarray(P, float) + sc.origin, F, mat, "Wheels", lambda c: look(c - sc.origin), angle))

        def turned(name, prof, mat, look, angle, n=segs):
            V, F = self.turned(name, prof, mat, n)[:2]
            make(name, V, F, mat, look, angle)
        rim = self.c.arr(W + "rim")
        turned("Tyre", self.c.arr(W + "tyre"), "tyre", lambda c: out(c) * (1 if np.hypot(c[0], c[2]) > 225 else 0.3) + np.array([0, c[1] * 1.6, 0]), 28)
        turned("Rim", rim, "alloy", lambda c: np.array([0, 60.0, 0]) - out(c) * (0.6 if c[1] < 86 else 0.0) + out(c) * (0.6 if np.hypot(c[0], c[2]) > 201 else 0), 34)
        (P, F), (Q, G), holes = self.spokes(segs)
        make("Spokes", P, F, "alloy", lambda c: np.array([0, 1.0, 0]), 34)
        make("SpokeWalls", Q, G, "alloy", lambda c: self._to_hole(c, holes), 40)
        turned("Barrel", [(rim[-1, 0], rim[-1, 1]), (182, -20), (190, -60), (196, -84)], "steel", lambda c: -out(c), 60, segs)
        br = self.c.n(W + "brakeRadius")
        turned("Brake", [(0, 14), (66, 14), (70, 2), (br, 2), (br, -20), (70, -20)], "brake", lambda c: np.array([0, 40.0 if c[1] > -10 else -40.0, 0]) + out(c) * 0.2, 30, segs)
        turned("Backing", [(0, -50), (188, -50)], "gapDark", lambda c: np.array([0, 1.0, 0]), 30, segs // 2)
        cr, ci, cp = (self.c.n(W + "cap." + k) for k in ("radius", "inner", "proud"))
        z = float(Curve(self.c.pts(W + "disc"), 5, 0.5)(20))
        turned("Cap", [(0, z + cp), (ci, z + cp), (ci + 2, z + cp - 1), (cr - 1, z + cp - 3), (cr, z + cp - 6), (cr, z - 6)], "gloss", lambda c: np.array([0, 60.0, 0]) + out(c) * 0.8, 30, 32)
        n, ring, r, L = self.c.i(W + "nuts.count"), *(self.c.n(W + "nuts." + k) for k in ("circle", "radius", "length"))
        for i in range(n):
            t = 2 * math.pi * (i + 0.5) / n
            C = np.array([ring * math.cos(t), z, ring * math.sin(t)])
            a = np.linspace(0, 2 * math.pi, 6, endpoint=False)
            hexa = np.c_[np.cos(a) * r, np.zeros(6), np.sin(a) * r]
            V = np.vstack([hexa + C - [0, 2, 0], hexa + C + [0, L, 0]])
            make(f"Nut{i}", V, grid_faces(2, 6, wrap_cols=True) + [tuple(range(6, 12))], "steel", lambda c, C=C: c - C, 40)
        return meshes
