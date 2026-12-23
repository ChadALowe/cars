"""Tyre, pressed steel rim with twelve slots, centre cap and brake disc."""
import math
import numpy as np
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt
from .mesher import grid_faces, inside, round_corners
from .surface import Curve
from .trim import lathe

FRONT_OF_CAR = ("FL", "FR")


class Wheels:
    """All wheels share one set of meshes, built about 0,0,0 with +w outboard."""

    def __init__(self, cfg, scene, trim):
        self.c, self.sc, self.trim = cfg, scene, trim

    def turned(self, name, prof, mat, segs, angle=35, look=None):
        V, F = lathe(prof, segs)
        P = np.c_[V[:, 0], V[:, 2], V[:, 1]]             # spin axis along w
        look = look or (lambda c: np.array([c[0], 0, c[2]]))
        return P, F, mat, name, angle, look

    def disc(self, segs):
        """Pressed disc with real holes, meshed flat and then given its dished section."""
        W = "wheel."
        prof = self.c.arr(W + "disc")
        shape = Curve(prof, 4, 0.5)
        R = prof[-1, 0]
        n, rs, L, H, cr = self.c.i(W + "slots"), *(self.c.n(W + k) for k in ("slotRadius", "slotLength", "slotHeight", "slotCorner"))
        a = np.linspace(0, 2 * math.pi, segs, endpoint=False)
        rings = [np.c_[np.cos(a), np.sin(a)] * R]
        holes = []
        slot = round_corners([(-L / 2, -H / 2 + 3, cr), (L / 2, -H / 2 + 3, cr), (L / 2 - 4, H / 2, cr + 1), (-L / 2 + 4, H / 2, cr + 1)], 7)
        for k in range(n):
            t = 2 * math.pi * k / n
            u, v = np.array([math.cos(t), math.sin(t)]), np.array([-math.sin(t), math.cos(t)])
            holes.append(u * (rs + slot[:, 1:2]) + v * slot[:, :1])
        pts, edges, base = [rings[0]], [(i, (i + 1) % segs) for i in range(segs)], segs
        for h in holes:
            edges += [(base + i, base + (i + 1) % len(h)) for i in range(len(h))]
            pts.append(h)
            base += len(h)
        fill = [np.zeros((1, 2))]
        for r in (22, 42, 62, 70, 78, 87, 96, 107, 118, 126, 172, 180):
            k = segs // 2 if r < 60 else segs
            b = np.linspace(0, 2 * math.pi, k, endpoint=False)
            fill.append(np.c_[np.cos(b), np.sin(b)] * r)
        for k in range(n):
            t = 2 * math.pi * (k + 0.5) / n
            fill += [np.array([[math.cos(t + d), math.sin(t + d)]]) * r for r in (136, 146, 156, 165) for d in (-0.05, 0.05)]
        co, _, faces, _, _, _ = delaunay_2d_cdt([Vector(p) for p in np.vstack(pts + fill)], edges, [], 0, 1e-4, True)
        co = np.array([tuple(p) for p in co])
        mid = np.array([co[list(f)].mean(0) for f in faces])
        ok = np.ones(len(faces), bool)
        for h in holes:
            ok &= ~inside(h, mid)
        F = [f for f, k in zip(faces, ok) if k]
        P = np.c_[co[:, 0], shape(np.hypot(*co.T)), co[:, 1]]
        out, lipF = [P], []
        nv = len(P)
        for h in holes:                                   # turned-in lips round each hole
            z = shape(np.hypot(*h.T))
            m = len(h)
            out.append(np.vstack([np.c_[h[:, 0], z, h[:, 1]], np.c_[h[:, 0], z - 13, h[:, 1]]]))
            lipF += [(nv + i, nv + (i + 1) % m, nv + m + (i + 1) % m, nv + m + i) for i in range(m)]
            nv += 2 * m
        return np.vstack(out), F, lipF, holes

    def build(self):
        W, sc = "wheel.", self.sc
        segs = self.c.i("mesh.wheelSegments")
        tyre, rim = self.c.arr(W + "tyre"), self.c.arr(W + "rim")
        meshes = []

        def make(name, P, F, mat, look, angle):
            P = np.asarray(P, float)
            ob = sc.sheet(name, P + [sc.mid, 0, 0], F, mat, "Wheels", lambda c: look(c - np.array([sc.mid, 0, 0])), angle)
            meshes.append(ob)
        out = lambda c: np.array([c[0], 0, c[2]])
        P, F, mat, name, ang, look = self.turned("Tyre", tyre, "tyre", segs, 28, None)
        make("Tyre", P, F, "tyre", lambda c: out(c) * (1 if np.hypot(c[0], c[2]) > 225 else 0.3) + np.array([0, c[1] * 1.6, 0]), 28)
        P, F, *_ = self.turned("Rim", rim, "steel", segs)
        make("Rim", P, F, "steel", lambda c: np.array([0, 60.0, 0]) - out(c) * (0.25 if c[1] > 24 else 0.0) + out(c) * (0.6 if np.hypot(c[0], c[2]) > 208 else 0), 32)
        P, F, lip, holes = self.disc(segs)
        make("Disc", P, F, "steel", lambda c: np.array([0, 1.0, 0]), 40)
        make("DiscSlots", P, lip, "steel", lambda c: self._to_hole(c, holes), 40)
        barrel = [(rim[-1, 0], rim[-1, 1]), (190, 0), (196, -40), (207, -70), (209, -74)]
        P, F, *_ = self.turned("Barrel", barrel, "gapDark", segs // 2)
        make("Barrel", P, F, "gapDark", lambda c: -out(c), 60)
        br = self.c.n(W + "brakeRadius")
        P, F, *_ = self.turned("Brake", [(0, -8), (52, -8), (54, -14), (br, -14), (br, -26), (54, -26)], "brake", segs // 2)
        make("Brake", P, F, "brake", lambda c: np.array([0, 40.0 if c[1] > -18 else -40.0, 0]) + out(c) * 0.2, 30)
        P, F, *_ = self.turned("Backing", [(0, -44), (206, -44)], "gapDark", segs // 2)
        make("Backing", P, F, "gapDark", lambda c: np.array([0, 1.0, 0]), 30)
        cr, ci, cp = (self.c.n(W + "cap." + k) for k in ("radius", "inner", "proud"))
        z = float(Curve(self.c.pts(W + "disc"), 4, 0.5)(20))
        P, F, *_ = self.turned("Cap", [(0, z + cp), (ci, z + cp), (ci + 2, z + cp + 1.5), (cr - 6, z + cp - 1), (cr, z + cp - 8), (cr, z - 14)], "plastic", 40)
        make("Cap", P, F, "plastic", lambda c: np.array([0, 60.0, 0]) + out(c) * 0.5, 30)
        # badge on the cap, drawn in the wheel's own space
        C = np.array([sc.mid, z + cp, 0.0])
        before = len(sc.objects)
        put = lambda V: C + np.c_[V[:, 0], V[:, 2], V[:, 1]]
        self.trim.roundel("CapBadge", put, ci * 0.92, 2.2, "plastic")
        meshes += sc.objects[before:]
        return meshes

    @staticmethod
    def _to_hole(c, holes):
        mids = np.array([h.mean(0) for h in holes])
        q = mids[np.argmin(np.hypot(*(mids - [c[0], c[2]]).T))]
        return np.array([q[0] - c[0], 0, q[1] - c[2]])
