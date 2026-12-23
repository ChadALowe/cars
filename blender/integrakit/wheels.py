"""White wheels whose five pairs of spokes reach out to the rim, the maker's sign on their caps, and red brake calipers that stand still behind them."""
import math
import numpy as np
from golfkit.mesher import grid_faces, round_corners, spaced
from suprakit.trim import smooth_line
from suprakit.wheels import Wheels as Shared


class Wheels(Shared):
    RIM, CAP, NUT = "alloy", "alloy", "chrome"
    START, NUTS_AT = 90.0, 0.0                                                      # one pair points up, and the nuts sit on the pairs' middle lines

    def measure(self):
        """The openings inside the pairs and between them are given as "radius,half the angle in degrees"."""
        self.open = {k: np.array(self.c.pts("wheel.spokes." + k), float) for k in ("inside", "between")}
        half = lambda k, r: np.radians(np.interp(r, *self.open[k].T))
        self.apart = lambda r: r * np.sin((half("inside", r) + math.pi / self.pairs - half("between", r)) / 2)

    def outline(self, key):
        """One opening, symmetrical about the first direction: round at the hub, along the rim with rounded corners."""
        p, corner, soft = self.open[key], self.c.n("wheel.spokes.corner"), self.c.n("wheel.spokes.soft")
        a = np.radians(p[:, 1])
        q = np.c_[p[:, 0] * np.cos(a), p[:, 0] * np.sin(a)]
        line = smooth_line(np.vstack([q[::-1], q[1:] * [1, -1]]), 6, soft)
        line = (line + line[::-1] * [1, -1]) / 2
        far = lambda x: np.minimum(np.linalg.norm(x - line[0], axis=1), np.linalg.norm(x - line[-1], axis=1)) > corner * 1.4
        R, b = np.hypot(*line[0]), math.atan2(line[0, 1], line[0, 0])
        t = np.linspace(-b, b, 25)[1:-1]
        arc = np.c_[np.cos(t), np.sin(t)] * R
        pts = [(*line[0], corner), *[(*x, 0) for x in line[far(line)]], (*line[-1], corner), *[(*x, 0) for x in arc[far(arc)]]]
        return spaced(round_corners(pts, 5), self.c.n("wheel.spokes.step"), True)

    def windows(self):
        turn, out = math.pi / self.pairs, []
        between, inner = self.outline("between"), self.outline("inside")
        for k in range(self.pairs):
            for loop, t in ((between, (2 * k + 1) * turn + self.start), (inner, 2 * k * turn + self.start)):
                c, s = math.cos(t), math.sin(t)
                out.append(loop @ np.array([[c, s], [-s, c]]))
        return out

    def build(self):
        meshes = super().build()
        width, thick, at, relief = (self.c.n("wheel.sign." + k) for k in ("width", "frame", "at", "relief"))
        put = lambda V: np.c_[V[:, 0], at + V[:, 2], V[:, 1]] + self.sc.origin
        q = self.trim.emblem_outline(width)
        for name, loops in (("CapFrame", [q, self.trim.sh.inset(q, thick)]), ("CapLetter", [self.trim.letter(width * self.c.n("wheel.sign.letter"))])):
            V, F = self.trim.solid(loops, relief)
            meshes.append(self.sc.hard(name, put(V), F, "emblem", "Wheels", angle=30))
        return meshes

    def calipers(self):
        """By corner of the car, about the wheel's middle. They sit behind the axle on both sides."""
        out = {}
        for tag, key in (("F", "front"), ("R", "rear")):
            k = f"wheel.caliper.{key}."
            (a, b), bevel = self.c.nums(k + "width"), self.c.n(k + "bevel")
            q = np.array(round_corners(self.c.pts(k + "outline"), 5))
            face, n = self.trim.sh.inset(q, bevel), len(q)
            face = face[[int(np.argmin(np.linalg.norm(face - x, axis=1))) for x in q]]
            V = np.vstack([np.c_[x[:, 0], np.full(n, y), x[:, 1]] for x, y in ((q, a), (q, b - bevel), (face, b))])
            F = grid_faces(3, n, wrap_cols=True) + [tuple(range(n)), tuple(range(2 * n, 3 * n))]
            for side, m in (("L", 1), ("R", -1)):
                out[tag + side] = self.sc.hard("Caliper" + tag + side, V * [1, m, 1] + self.sc.origin, F, "caliper", "Wheels", angle=35)
        return out
