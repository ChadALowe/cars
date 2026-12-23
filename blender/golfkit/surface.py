"""The body as one smooth rounded solid, plus the projections used to cut panels out of it.

Points are arrays of (s, w, h) in millimetres: s behind the front axle, w half width, h height.
A body function returns a signed distance-like value: negative inside, positive outside.
"""
import numpy as np


def smoothstep(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


def _pchip_slopes(x, y):
    h, d = np.diff(x), np.diff(y) / np.diff(x)
    m = np.empty_like(y)
    if len(x) == 2:
        m[:] = d[0]
        return m
    w1, w2 = 2 * h[1:] + h[:-1], h[1:] + 2 * h[:-1]
    same = d[:-1] * d[1:] > 0
    with np.errstate(divide="ignore", invalid="ignore"):
        m[1:-1] = np.where(same, (w1 + w2) / (w1 / d[:-1] + w2 / d[1:]), 0.0)
    m[0], m[-1] = d[0], d[-1]
    return m


class Curve:
    """Traced points -> shape-preserving cubic -> Gaussian smoothing -> dense lookup table."""

    def __init__(self, pts, smooth=0.0, step=1.0):
        p = np.asarray([q[:2] for q in pts], float)
        p = p[np.argsort(p[:, 0])]
        x, y = p[:, 0], p[:, 1]
        m = _pchip_slopes(x, y)
        xs = np.arange(x[0], x[-1] + step, step)
        i = np.clip(np.searchsorted(x, xs, side="right") - 1, 0, len(x) - 2)
        h = x[i + 1] - x[i]
        t = (xs - x[i]) / h
        ys = ((1 + 2 * t) * (1 - t) ** 2 * y[i] + t * (1 - t) ** 2 * h * m[i]
              + t * t * (3 - 2 * t) * y[i + 1] + t * t * (t - 1) * h * m[i + 1])
        if smooth > 0:
            pad = int(4 * smooth / step)
            reach = np.arange(1, pad + 1) * step
            ext = np.concatenate([ys[0] - m[0] * reach[::-1], ys, ys[-1] + m[-1] * reach])
            k = np.exp(-0.5 * (np.arange(-pad, pad + 1) * step / smooth) ** 2)
            ys = np.convolve(ext, k / k.sum(), "valid")
        self.x0, self.x1, self.xs, self.ys = xs[0], xs[-1], xs, ys
        self.m0, self.m1 = (ys[1] - ys[0]) / step, (ys[-1] - ys[-2]) / step
        self.ms = np.gradient(ys, step)

    def slope(self, q):
        return np.interp(np.asarray(q, float), self.xs, self.ms, left=self.m0, right=self.m1)

    def __call__(self, q):
        q = np.asarray(q, float)
        v = np.interp(q, self.xs, self.ys)
        return v + np.minimum(q - self.x0, 0) * self.m0 + np.maximum(q - self.x1, 0) * self.m1


def rounded(a, b, r):
    """Intersection of two half spaces with a rounded edge of radius r."""
    u, v = np.maximum(a + r, 0), np.maximum(b + r, 0)
    return np.minimum(np.maximum(a, b), -r) + np.hypot(u, v)


class Body:
    def __init__(self, cfg):
        c, S = cfg, "surface."
        self.section = Curve(c.pts(S + "side.section"), c.n(S + "side.sectionSmooth"))
        self.plan = Curve(c.pts(S + "side.plan"), c.n(S + "side.planSmooth"))
        self.plan_max = self.plan.ys.max()
        self.fade = Curve(c.pts(S + "side.taperByHeight"))
        self.fade_from, self.fade_to = self.fade.x0, self.fade.x1
        self.crease = Curve(c.pts(S + "side.crease.line"), 60)
        self.crease_ref = c.n(S + "side.crease.reference")
        self.crease_depth = c.n(S + "side.crease.depth")
        self.crease_drop = c.n(S + "side.crease.drop")
        self.crease_recover = c.n(S + "side.crease.recover")
        self.crease_follow = c.n(S + "side.crease.followFade")
        self.hood_c = Curve(c.pts(S + "hood.centre"), c.n(S + "hood.smooth"))
        self.hood_crown = c.n(S + "hood.crownAt1m")
        self.ridge = [c.n(S + "hood.ridge." + k) for k in ("at", "depth", "blend")]
        self.nose_c = Curve(c.pts(S + "nose.centre"), c.n(S + "nose.smooth"))
        self.nose_bow = c.n(S + "nose.bowAt1m")
        self.screen_foot, self.screen_head = c.pts(S + "screen.foot")[0], c.pts(S + "screen.head")[0]
        self.screen_bow, self.screen_bulge = c.n(S + "screen.bowAt1m"), c.n(S + "screen.bulge")
        self.roof_c = Curve(c.pts(S + "roof.centre"), c.n(S + "roof.smooth"))
        self.roof_crown = c.n(S + "roof.crownAt1m")
        self.hatch_top, self.hatch_bot = c.pts(S + "hatch.top")[0], c.pts(S + "hatch.bottom")[0]
        self.hatch_bow, self.hatch_bulge = c.n(S + "hatch.bowAt1m"), c.n(S + "hatch.bulge")
        self.tail_c = Curve(c.pts(S + "tail.centre"), c.n(S + "tail.smooth"))
        self.tail_bow = c.n(S + "tail.bowAt1m")
        R = S + "rounding."
        self.r = {k: c.n(R + k) for k in ("hoodToNose", "noseToSide", "screenToRoof",
                                          "roofToHatch", "hatchToTail", "tailToSide")}
        self.r_edge = Curve(c.pts(R + "cabinEdge"), 40)
        self.r_wing = Curve(c.pts(R + "hoodToSide"), 40)
        self.cup = {k: c.n("handle." + k) for k in ("s", "h", "cupBack", "cupLength", "cupHeight", "cupDepth", "cupWall", "cupCorner")}
        self.cup_depth = self.cup["cupDepth"]

    def cup_edge(self, s, h):
        """Distance to the edge of the pressed cup behind the door handle, negative inside."""
        k, r = self.cup, self.cup["cupCorner"]
        x = np.abs(s - k["s"] + k["cupBack"]) - k["cupLength"] / 2 + r
        y = np.abs(h - k["h"]) - k["cupHeight"] / 2 + r
        return np.hypot(np.maximum(x, 0), np.maximum(y, 0)) + np.minimum(np.maximum(x, y), 0) - r

    # --- the individual faces -------------------------------------------------
    def side(self, s, h):
        lift = (self.crease_ref - self.crease(s)) * (1 - smoothstep(np.abs(h - self.crease_ref) / self.crease_follow))
        he = h + lift
        fade = self.fade(np.clip(h, self.fade_from, self.fade_to))
        w = self.section(he) - (self.plan_max - self.plan(s)) * fade
        below = self.crease_ref - he
        notch = smoothstep(below / self.crease_drop) * (1 - smoothstep((below - self.crease_drop) / self.crease_recover))
        return w - self.crease_depth * notch - self.cup_depth * smoothstep(-self.cup_edge(s, h) / self.cup["cupWall"])

    def hood(self, s, w):
        at, depth, blend = self.ridge
        return self.hood_c(s) - self.hood_crown * (w / 1000) ** 2 - depth * smoothstep((np.abs(w) - at + blend / 2) / blend)

    def nose_s(self, w, h):
        return self.nose_c(h) + self.nose_bow * (w / 1000) ** 2

    def _slope(self, s, w, a, b, bow, bulge):
        m = (b[1] - a[1]) / (b[0] - a[0])
        q = s - a[0] - bow * (w / 1000) ** 2
        t = q / (b[0] - a[0])
        return a[1] + m * q + bulge * (1 - (2 * np.clip(t, -0.4, 1.4) - 1) ** 2), 1 / np.sqrt(1 + m * m)

    # --- whole shapes ----------------------------------------------------------
    def _side_d(self, s, w, h):
        S = self.side(s, h)
        g = (self.side(s, h + 4) - self.side(s, h - 4)) / 8
        return (w - S) / np.sqrt(1 + g * g)

    def cabin(self, P):
        """Doors, quarters, roof, screens and tail."""
        s, w, h = P[:, 0], np.abs(P[:, 1]), P[:, 2]
        scr, ks = self._slope(s, w, self.screen_foot, self.screen_head, self.screen_bow, self.screen_bulge)
        hat, kh = self._slope(s, w, self.hatch_top, self.hatch_bot, -self.hatch_bow, self.hatch_bulge)
        roof = self.roof_c(s) - self.roof_crown * (w / 1000) ** 2
        d = rounded((h - scr) * ks, h - roof, self.r["screenToRoof"])
        d = rounded(d, (h - hat) * kh, self.r["roofToHatch"])
        d = rounded(d, s - (self.tail_c(h) - self.tail_bow * (w / 1000) ** 2), self.r["hatchToTail"])
        k = smoothstep((h - 860) / 150)
        r = self.r["tailToSide"] * (1 - k) + self.r_edge(s) * k
        return rounded(d, self._side_d(s, w, h), r)

    def nose(self, P):
        """Bonnet, front wings and grille panel."""
        s, w, h = P[:, 0], np.abs(P[:, 1]), P[:, 2]
        d = rounded(h - self.hood(s, w), self.nose_s(w, h) - s, self.r["hoodToNose"])
        k = smoothstep((h - 740) / 120)
        r = self.r["noseToSide"] * (1 - k) + self.r_wing(s) * k
        return rounded(d, self._side_d(s, w, h), r)


def normals(f, P, e=1.2):
    g = np.empty_like(P)
    for i in range(3):
        q = np.zeros(3)
        q[i] = e
        g[:, i] = f(P + q) - f(P - q)
    return g / np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-9)


class Projection:
    """Maps flat outline coordinates to rays that leave the inside of the body."""
    reach = 1500.0

    def __init__(self, f):
        self.f = f

    def lift(self, uv):
        O, D = self.rays(np.asarray(uv, float))
        lo, hi = np.zeros(len(O)), np.full(len(O), self.reach)
        inside = self.f(O)
        if inside.max() > 0:
            bad = int(np.argmax(inside))
            raise ValueError(f"{type(self).__name__}: ray starts outside the body at {O[bad].round(1)}")
        for _ in range(42):
            mid = (lo + hi) / 2
            out = self.f(O + D * mid[:, None]) > 0
            hi, lo = np.where(out, mid, hi), np.where(out, lo, mid)
        return O + D * ((lo + hi) / 2)[:, None]

    def snap(self, P):
        return self.lift(self.flat(P))


class Side(Projection):
    def rays(self, uv):
        n = len(uv)
        return np.c_[uv[:, 0], np.zeros(n), uv[:, 1]], np.tile([0.0, 1, 0], (n, 1))

    def flat(self, P):
        return P[:, [0, 2]]


class Top(Projection):
    def __init__(self, f, start):
        super().__init__(f)
        self.start = start

    def rays(self, uv):
        n = len(uv)
        return np.c_[uv, np.full(n, self.start)], np.tile([0.0, 0, 1], (n, 1))

    def flat(self, P):
        return P[:, [0, 1]]


class End(Projection):
    """Seen from the front (direction -1) or the rear (+1): u = w, v = h."""

    def __init__(self, f, start, direction):
        super().__init__(f)
        self.start, self.direction = start, direction

    def rays(self, uv):
        n = len(uv)
        return np.c_[np.full(n, self.start), uv], np.tile([float(self.direction), 0, 0], (n, 1))

    def flat(self, P):
        return P[:, [1, 2]]


class Wrap(Projection):
    """Rays run level along one face, turn a quarter circle round a pivot, then run along the next face.

    kind "shoulder": side -> top      flat = (s, v)
    kind "corner":   side -> tail     flat = (u, h)
    kind "hatch":    tail -> hatch    flat = (w, v)
    """

    def __init__(self, f, kind, pivot, radius):
        super().__init__(f)
        self.kind, self.pivot, self.radius = kind, pivot, radius
        self.quarter = radius * np.pi / 2

    def rays(self, uv):
        run = uv[:, 0] if self.kind == "corner" else uv[:, 1]
        a, b = self.pivot
        first = a if self.kind == "corner" else b
        t = run - first
        ang = np.clip(t / self.radius, 0, np.pi / 2)
        before, after = np.minimum(t, 0), np.maximum(t - self.quarter, 0)
        z = np.zeros(len(uv))
        c, s = np.cos(ang), np.sin(ang)
        if self.kind == "shoulder":
            return np.c_[uv[:, 0], a - after, b + before], np.c_[z, c, s]
        if self.kind == "corner":
            return np.c_[a + before, b - after, uv[:, 1]], np.c_[s, c, z]
        return np.c_[a - after, uv[:, 0], b + before], np.c_[c, z, s]

    def flat(self, P):
        a, b = self.pivot
        if self.kind == "shoulder":
            lead, turn, other, first = P[:, 1] - a, P[:, 2] - b, P[:, 0], b
        elif self.kind == "corner":
            lead, turn, other, first = P[:, 1] - b, P[:, 0] - a, P[:, 2], a
        else:
            lead, turn, other, first = P[:, 0] - a, P[:, 2] - b, P[:, 1], b
        run = np.where(turn <= 0, turn, np.where(lead >= 0, self.radius * np.arctan2(turn, np.maximum(lead, 1e-9)),
                                                 self.quarter - lead)) + first
        return np.c_[run, other] if self.kind == "corner" else np.c_[other, run]


class Fore(Wrap):
    """The same turns at the front of the car, where s runs the other way.

    kind "corner":   side -> nose      flat = (-s round to the front, h)
    kind "hatch":    nose -> bonnet    flat = (w, v)
    """

    MIRROR = np.array([-1.0, 1, 1])

    def __init__(self, f, kind, pivot, radius):
        super().__init__(f, kind, (-pivot[0], pivot[1]), radius)

    def rays(self, uv):
        O, D = super().rays(uv)
        return O * self.MIRROR, D * self.MIRROR

    def flat(self, P):
        return super().flat(P * self.MIRROR)
