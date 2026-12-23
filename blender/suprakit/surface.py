"""Smooth surfaces through lines traced in 3D, and the coordinates that run round the car.

Points are arrays of (s, w, h) in millimetres: s behind the front axle, w half width, h height.
"""
import math
import numpy as np
from golfkit.surface import Curve, End, Projection, Side, Top, Wrap


def weights(x):
    """The four cubic B-spline weights at x (0..1 inside a cell) and their slopes."""
    y = 1 - x
    w = np.stack([y ** 3, 3 * x ** 3 - 6 * x ** 2 + 4, 3 * y ** 3 - 6 * y ** 2 + 4, x ** 3], -1) / 6
    d = np.stack([-y ** 2, 3 * x ** 2 - 4 * x, -3 * y ** 2 + 4 * y, x ** 2], -1) / 2
    return w, d


class Sheet:
    """The fairest surface z(u, v) through scattered points: cubic B-splines fitted with a price on every change of curvature.

    `stiff` lists that price as (u, along u, along v), so that it can change along the sheet; `calm` is a small one on curvature itself,
    which keeps the surface sensible away from the points.
    `even` names the ends ("u0", "u1", "v0") where the surface is its own mirror image.
    """

    def __init__(self, lo, hi, cell, u, v, z, stiff, calm, pull=1.0, even=()):
        self.lo = np.asarray(lo, float)
        self.n = np.maximum(3, np.ceil((np.asarray(hi, float) - self.lo) / cell).astype(int))
        self.cell = (np.asarray(hi, float) - self.lo) / self.n
        nu, nv = self.n + 3
        i, j = np.meshgrid(np.arange(nu), np.arange(nv), indexing="ij")
        if "u0" in even:
            i = np.where(i < 1, 2 - i, i)
        if "u1" in even:
            i = np.where(i > nu - 2, 2 * (nu - 2) - i, i)
        if "v0" in even:
            j = np.where(j < 1, 2 - j, j)
        self.at = i * nv + j                                                # mirrored ends share their coefficients
        size = nu * nv
        idx, w = self._terms(np.asarray(u, float), np.asarray(v, float))[:2]
        pull = np.broadcast_to(np.asarray(pull, float), len(idx))
        rows, cols, val = [np.repeat(idx, 16, 1).ravel()], [np.tile(idx, (1, 16)).ravel()], [(np.repeat(w, 16, 1) * np.tile(w, (1, 16)) * pull[:, None]).ravel()]
        rhs = np.bincount(idx.ravel(), (w * (np.asarray(z, float) * pull)[:, None]).ravel(), size)
        d = self.cell / 100.0                                                # prices are counted per 100 mm
        steps = {0: (1,), 1: (-1, 1), 2: (1, -2, 1), 3: (-1, 3, -3, 1)}
        stiff = np.atleast_2d(np.asarray(stiff, float))
        here = lambda x, col: np.exp(np.interp(x, stiff[:, 0], np.log(stiff[:, col])))
        for order in (3, 2):
            for k in range(order + 1):
                p, q = np.array(steps[order - k], float), np.array(steps[k], float)
                c = np.outer(p, q).ravel()
                m, a, b = len(c), len(p), len(q)
                g = np.stack([self.at[x:nu - a + 1 + x, y:nv - b + 1 + y] for x in range(a) for y in range(b)], -1).reshape(-1, m)
                x = self.lo[0] + (np.arange(nu - a + 1) + a / 2 - 1.5) * self.cell[0]            # where each stencil sits
                price = here(x, 1) ** (1 - k / 3) * here(x, 2) ** (k / 3) if order == 3 else np.full(len(x), calm)
                cost = np.repeat(price, nv - b + 1) * math.comb(order, k) / (d[0] ** (2 * order - 2 * k) * d[1] ** (2 * k)) * d[0] * d[1]
                rows.append(np.repeat(g, m, 1).ravel()), cols.append(np.tile(g, (1, m)).ravel())
                val.append((np.outer(c, c).ravel()[None] * cost[:, None]).ravel())
        M = np.bincount(np.concatenate(rows) * size + np.concatenate(cols), np.concatenate(val), size * size).reshape(size, size)
        used = np.flatnonzero(np.bincount(self.at.ravel(), minlength=size))
        M = M[np.ix_(used, used)]
        M[np.diag_indices(len(used))] += 1e-9
        c = np.zeros(size)
        c[used] = np.linalg.solve(M, rhs[used])
        self.c = c[self.at]

    def _terms(self, u, v):
        x = np.stack([(u - self.lo[0]) / self.cell[0], (v - self.lo[1]) / self.cell[1]], -1)
        x = np.clip(x, 0, self.n - 1e-6)
        k = np.floor(x).astype(int)
        (a, da), (b, db) = weights(x[:, 0] - k[:, 0]), weights(x[:, 1] - k[:, 1])
        i = (k[:, 0, None] + np.arange(4))[:, :, None]
        j = (k[:, 1, None] + np.arange(4))[:, None, :]
        self._ij = i, j
        return self.at[i, j].reshape(-1, 16), (a[:, :, None] * b[:, None]).reshape(-1, 16), (da[:, :, None] * b[:, None]).reshape(-1, 16), (a[:, :, None] * db[:, None]).reshape(-1, 16)

    def __call__(self, u, v):
        """Value and slopes along u and v. Beyond its edges the surface goes on straight."""
        u, v = np.asarray(u, float), np.asarray(v, float)
        shape = np.broadcast(u, v).shape
        u, v = np.broadcast_to(u, shape).ravel(), np.broadcast_to(v, shape).ravel()
        _, w, wu, wv = self._terms(u, v)
        c = self.c[self._ij].reshape(-1, 16)
        z, zu, zv = (c * w).sum(1), (c * wu).sum(1) / self.cell[0], (c * wv).sum(1) / self.cell[1]
        hi = self.lo + self.cell * self.n
        z = z + zu * (u - np.clip(u, self.lo[0], hi[0])) + zv * (v - np.clip(v, self.lo[1], hi[1]))
        return z.reshape(shape), zu.reshape(shape), zv.reshape(shape)


class Relief:
    """A shape known on a fine grid, read back through cubic splines: value and slopes at any (u, v), nothing outside the grid."""

    def __init__(self, lo, hi, step, make):
        self.lo, self.step = np.asarray(lo, float), step
        self.n = np.ceil((np.asarray(hi, float) - self.lo) / step).astype(int)
        u, v = np.meshgrid(*(self.lo[i] + (np.arange(self.n[i] + 3) - 1) * step for i in (0, 1)), indexing="ij")
        self.z = make(u.ravel(), v.ravel()).reshape(u.shape)

    def __call__(self, u, v):
        x = np.stack([(u - self.lo[0]) / self.step, (v - self.lo[1]) / self.step], -1)
        ok = ((x >= 0) & (x < self.n)).all(-1)
        out = np.zeros((3, len(x)))
        if ok.any():
            x = x[ok]
            k = np.floor(x).astype(int)
            (a, da), (b, db) = weights(x[:, 0] - k[:, 0]), weights(x[:, 1] - k[:, 1])
            z = self.z[(k[:, 0, None] + np.arange(4))[:, :, None], (k[:, 1, None] + np.arange(4))[:, None, :]]
            for i, (p, q, d) in enumerate(((a, b, 1), (da, b, self.step), (a, db, self.step))):
                out[i, ok] = np.einsum("ni,nij,nj->n", p, z, q) / d
        return out


class Plan:
    """A line round the car, `reach` outside its inner "spine", from the middle of the nose past the left side to the middle of the tail."""

    def __init__(self, spine, smooth, reach):
        p = np.asarray(spine, float)[:, :2]
        full = np.vstack([p[:0:-1] * [1, -1], p, p[-2::-1] * [1, -1]])
        u = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(full, axis=0), axis=1))])
        u -= u[len(p) - 1]
        S, W = Curve(np.c_[u, full[:, 0]], smooth), Curve(np.c_[u, full[:, 1]], smooth)
        q = np.arange(-900.0, u[2 * len(p) - 2] + 900, 4.0)
        ds, dw = S.slope(q), W.slope(q)
        k = reach / np.hypot(ds, dw)
        line = np.c_[S(q) - dw * k, W(q) + ds * k]                              # stepped outwards along the spine's normals
        t = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
        nose, tail = (np.interp(0, sign * line[part, 1], t[part]) for part, sign in ((q < 300, 1), (q > q[-1] - 1200, -1)))
        t -= nose
        self.end = float(tail - nose)
        self.S, self.W = Curve(np.c_[t, line[:, 0]], 12), Curve(np.c_[t, line[:, 1]], 12)
        self.bend_s, self.bend_w = np.gradient(self.S.ms), np.gradient(self.W.ms)
        self.turn = self.W.ms * self.bend_s - self.S.ms * self.bend_w            # how sharply the line bends inwards
        # nearest place on the line for a coarse grid of points: where the search in near() starts
        self.step = 25.0
        g = np.arange(-60.0, self.end + 60, 12.5)
        c = np.c_[self.S(g), self.W(g)]
        self.s0, n = float(p[:, 0].min()) - reach - 200, int((np.ptp(p[:, 0]) + 2 * reach + 400) / self.step) + 2
        s, w = np.meshgrid(self.s0 + np.arange(n) * self.step, np.arange(int(1400 / self.step)) * self.step, indexing="ij")
        q = np.c_[s.ravel(), w.ravel()]
        self.first = np.concatenate([g[((part[:, None] - c[None]) ** 2).sum(-1).argmin(1)] for part in np.array_split(q, 24)]).reshape(s.shape)

    def direction(self, t):
        d = np.stack([self.S.slope(t), self.W.slope(t)], -1)
        return d / np.linalg.norm(d, axis=-1, keepdims=True)

    def spread(self, t, inset):
        """How much faster t grows than distance does for a point this far inside the line."""
        return 1 / np.maximum(1 - np.interp(t, self.S.xs, self.turn) * inset, 0.08)

    def at(self, t, inset):
        """s, w of points `inset` further in than the outline."""
        d = self.direction(t)
        return self.S(t) + d[..., 1] * inset, self.W(t) - d[..., 0] * inset

    def near(self, s, w):
        """Place along the outline and distance inwards of any points (w not negative)."""
        i = np.clip(np.round((s - self.s0) / self.step).astype(int), 0, self.first.shape[0] - 1)
        j = np.clip(np.round(w / self.step).astype(int), 0, self.first.shape[1] - 1)
        t = self.first[i, j]
        for _ in range(5):
            es, ew = s - self.S(t), w - self.W(t)
            a, b = self.S.slope(t), self.W.slope(t)
            curl = es * np.interp(t, self.S.xs, self.bend_s) + ew * np.interp(t, self.W.xs, self.bend_w)
            t = np.clip(t + np.clip((es * a + ew * b) / np.maximum(a * a + b * b - curl, 0.2), -60, 60), -400, self.end + 400)
        d = self.direction(t)
        return t, (s - self.S(t)) * d[:, 1] - (w - self.W(t)) * d[:, 0]


class Ring:
    """Coordinates round the car: t along its outline and v up its side.

    From a pivot that runs along inside the outline, lines of sight leave level up to the pivot's height and then swing upwards
    in a quarter circle and on. v is the height at first, then the pivot's height plus the arc turned at the pivot's inset.
    """

    def __init__(self, plan, inset, height):
        self.plan, self.a, self.b = plan, inset, height

    def chart(self, P):
        """t, v and the distance out from the pivot. The right side is folded onto the left."""
        t, d = self.plan.near(P[:, 0], np.abs(P[:, 1]))
        lead, turn = self.a - d, P[:, 2] - self.b
        up = turn > 0
        return t, np.where(up, self.b + self.a * np.arctan2(np.maximum(turn, 0), lead), P[:, 2]), np.where(up, np.hypot(lead, turn), lead)

    def ways(self, t, v):
        """Unit vectors at (t, v): out from the pivot, up along v, and along the outline, plus the pivot itself."""
        d = self.plan.direction(t)
        z = np.zeros(len(t))
        out, along = np.c_[-d[:, 1], d[:, 0], z], np.c_[d, z]
        a = np.maximum(v - self.b, 0) / self.a
        c, s = np.cos(a)[:, None], np.sin(a)[:, None]
        up = np.array([0.0, 0, 1])
        p, q = self.plan.at(t, self.a)
        return out * c + up * s, up * c - out * s, along, np.c_[p, q, np.minimum(v, self.b)]

    def point(self, t, v, r):
        out, _, _, pivot = self.ways(t, v)
        return pivot + out * np.asarray(r)[:, None]


def fillet(a, b, c, r):
    """Where two half spaces meet: their edge rolled off with radius r at any angle between them, bending in and out gradually.

    a, b: distances to the two faces; c: cosine of the angle between their normals.
    """
    c = np.clip(c, -0.94, 0.99999)
    u, v = a + r, b + r
    q = np.sqrt(np.maximum((u * u + v * v - 2 * u * v * c) / (1 - c * c), 1e-12))
    turn = np.arccos(c)
    x = np.arccos(np.clip(u / q, -1, 1)) / turn
    round_ = q / (1 + (turn / np.pi) ** 2 / 2 * np.sin(np.pi * np.clip(x, 0, 1)) ** 2) - r
    return np.where((u > v * c) & (v > u * c) & (u + v > 0), round_, np.maximum(a, b))


class Round(Projection):
    """Lines of sight of a Ring: one flat map (t, v) for bumpers, wings, doors and quarters alike.

    The right side of the car follows on past the middle of the nose (t < 0) or of the tail (t > end).
    """

    def __init__(self, body, part):
        super().__init__(getattr(body, part))
        self.body, self.part = body, part

    def lift(self, uv):
        uv, end = np.asarray(uv, float), self.body.plan.end
        t = np.where(uv[:, 0] > end, 2 * end - uv[:, 0], np.abs(uv[:, 0]))
        P = self.body.ring_lift(t, uv[:, 1], self.part)
        P[:, 1] = np.maximum(P[:, 1], 0) * np.where((uv[:, 0] < 0) | (uv[:, 0] > end), -1, 1)
        return P

    def flat(self, P):
        P = np.asarray(P, float)
        t, v, _ = self.body.ring.chart(P)
        far = np.where(t > self.body.plan.end / 2, 2 * self.body.plan.end - t, -t)
        return np.c_[np.where(P[:, 1] < 0, far, t), v]


class Quick:
    """The same lines of sight, followed only as far as a ten-thousandth of a millimetre."""

    def lift(self, uv):
        O, D = self.rays(np.asarray(uv, float))
        lo, hi = np.zeros(len(O)), np.full(len(O), self.reach)
        inside = self.f(O)
        if inside.max() > 0:
            raise ValueError(f"{type(self).__name__}: a line of sight starts outside the body at {O[int(np.argmax(inside))].round(1)}")
        for _ in range(24):
            mid = (lo + hi) / 2
            out = self.f(O + D * mid[:, None]) > 0
            hi, lo = np.where(out, mid, hi), np.where(out, lo, mid)
        return O + D * ((lo + hi) / 2)[:, None]


class Above(Quick, Top):
    pass


class Ahead(Quick, End):
    pass


class Over(Quick, Wrap):
    pass


class Flank(Quick, Side):
    """Seen from the side, with lines of sight that start this far from the middle of the car."""

    def __init__(self, f, start):
        super().__init__(f)
        self.start = start

    def rays(self, uv):
        O, D = super().rays(uv)
        O[:, 1] = self.start
        return O, D
