"""The outside of a finished car, found by sending rays at it. All points are (s, w, h) in millimetres."""
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

FAR = 5000.0


class Skin:
    def __init__(self, scene, objects, half="left", stray=0.0, bulge=0.0, reach=900.0):
        """`objects`: what counts as the car's outside; anything hidden behind it does no harm. With half="right" the car is looked at in a mirror.

        stray: a point this much deeper than its neighbours along an edge is a ray that slipped through a gap between two panels.
        bulge: strips stand off by up to this much where the car's surface comes out between two of their sections.
        """
        self.stray, self.bulge, self.reach = stray, bulge, reach
        way = {"left": 1, "right": -1}[half]
        P, F, base = [], [], 0
        for o in objects:
            V = np.empty(len(o.data.vertices) * 3, np.float32)
            o.data.vertices.foreach_get("co", V)
            M = np.array(o.matrix_world)
            V = (V.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]) * 1000
            P.append(np.c_[V[:, 1] + scene.mid, V[:, 0] * way, V[:, 2] + scene.drop])
            F += [tuple(base + i for i in p.vertices) for p in o.data.polygons]
            base += len(V)
        self.tree = BVHTree.FromPolygons([tuple(p) for p in np.vstack(P)], F)

    def hit(self, start, way):
        """The first point that a ray from `start` meets, or None."""
        p = self.tree.ray_cast(Vector(start), Vector(way).normalized(), 2 * FAR)[0]
        return None if p is None else np.array(p)

    def side(self, s, h):
        """Half the car's width there, seen from its left; nan where a ray passes the car."""
        p = self.hit((s, FAR, h), (0, -1, 0))
        return np.nan if p is None or p[1] < 0 else p[1]

    def top(self, s, w):
        p = self.hit((s, w, FAR), (0, 0, -1))
        return np.nan if p is None else p[2]

    def end(self, w, h, way):
        """The car's end at half width w and height h: way -1 from the front, 1 from behind."""
        p = self.hit((way * FAR, w, h), (-way, 0, 0))
        return np.nan if p is None else p[0]

    def toward(self, P, n, h):
        """How far the surface at height h is out from point P (s, w) along the level direction n."""
        at = np.array([*(np.asarray(P[:2]) + np.asarray(n) * self.reach), h])
        p = self.hit(at, (-n[0], -n[1], 0))
        return np.nan if p is None else float((p[:2] - P[:2]) @ n)


def filled(v, stray=0.0):
    """Replace nan, and what is more than `stray` below its neighbours, by what lies between or beside them."""
    v = np.array(v, float)
    ok = np.isfinite(v)
    if stray and ok.any():
        near = [v[max(0, i - 2):i + 3] for i in range(len(v))]
        ok &= np.where(ok, v, 0) >= np.array([np.nanmedian(few) if np.isfinite(few).any() else 0 for few in near]) - stray
    if not ok.any():
        raise ValueError("no ray met the car here: check the kit's places in the car's XML file")
    i = np.arange(len(v))
    v[~ok] = np.interp(i[~ok], i[ok], v[ok])
    return v


def even(t, v, soft, mirror=False):
    """Values v at places t, evened out over about `soft` millimetres. `mirror`: the line goes on symmetrically before its first point."""
    v = np.asarray(v, float)
    if soft <= 0:
        return v
    if mirror:
        t2, v2 = np.r_[2 * t[0] - t[:0:-1], t], np.concatenate([v[:0:-1], v])
        return even(t2, v2, soft)[len(t) - 1:]
    k = np.exp(-0.5 * ((t[:, None] - t[None]) / soft) ** 2)
    # lines through the neighbours, not their mean, so that slopes and ends stay where they are
    k0, k1, k2 = k.sum(1), (k * (t[None] - t[:, None])).sum(1), (k * (t[None] - t[:, None]) ** 2).sum(1)
    a, b, size = k @ v, (k * (t[None] - t[:, None])) @ v, k0 * k2 - k1 * k1
    alone = size < 1e-9                                                  # nothing near it to even it out with
    return np.where(alone, v, (k2 * a - k1 * b) / np.where(alone, 1, size))


class Edge:
    """The lower edge of a bumper from the car's middle round to a wheel arch, or of a sill from arch to arch.

    P    points (s, w) on the car's surface just above the edge
    n    level directions straight out from the car there
    low  height of the edge
    t    distance along the line from its first point
    """

    def __init__(self, skin, P, n, low, soft, mirror):
        t = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
        self.skin, self.t, self.soft, self.mirror = skin, t, soft, mirror
        self.P, self.n, self.low = P, n, low

    @property
    def share(self):
        return self.t / self.t[-1]

    def place(self, w):
        """The share of the line at which it first gets this far from the car's middle."""
        i = int(np.argmax(self.P[:, 1] >= w))
        if self.P[i, 1] < w:
            raise ValueError(f"the line never reaches half width {w}")
        if i == 0:
            return 0.0
        a, b = self.P[i - 1, 1], self.P[i, 1]
        return float(self.share[i - 1] + (self.share[i] - self.share[i - 1]) * (w - a) / (b - a))

    def out(self, height):
        """Distance of the car's surface from the line at each point's own height, and a little more next to where it bulges out in between."""
        height = np.asarray(height, float)
        v = even(self.t, filled([self.skin.toward(p, n, h) for p, n, h in zip(self.P, self.n, height)], self.skin.stray), self.soft, self.mirror)
        A, over = self.P + self.n * v[:, None], np.zeros(len(v) + 1)
        for i in range(len(v) - 1):
            for f in (0, 0.25, 0.5, 0.75, 1):
                p, n, h, a = (x[i] * (1 - f) + x[i + 1] * f for x in (self.P, self.n, height, A))
                n /= np.linalg.norm(n)
                far = self.skin.toward(p, n, h) - (a - p) @ n
                if over[i + 1] < far <= self.skin.bulge:
                    over[i + 1] = far
        return v + np.maximum(over[1:], over[:-1])

    def at(self, out, height):
        """Points this far out from the line."""
        return np.c_[self.P + self.n * np.asarray(out)[:, None], height]


def bridged(t, v, wide):
    """An edge's heights without the notches, narrower than `wide`, that are cut up into it."""
    near = np.abs(t[:, None] - t[None]) <= wide / 2
    low = np.where(near, v[None], np.inf).min(1)
    return np.where(near, low[None], -np.inf).max(1)


def _lowest(cast, high, low, step=3.0, jump=45.0):
    """Go down from `high` until the surface ends or falls back: the height of its lower edge."""
    last, h = cast(high), high
    while h - step >= low:
        now = cast(h - step)
        if not np.isfinite(now) or now < last - jump:
            break
        last, h = now, h - step
    return h


def round_bumper(skin, way, pivot, until, heights, grip, step, turn, soft, notch):
    """The lower edge of the front (way -1) or rear (1) bumper, from the middle to s = `until`.

    Rays aim at (pivot, 0); the edge is sought between two heights and the line runs `grip` above it. Its points are `step` apart,
    and closer in the corners, where no more than `turn` degrees lie between two of them.
    """
    P, low = [], []
    for a in np.radians(np.arange(0, 112, 0.75)):
        n = np.array([way * np.cos(a), np.sin(a)])
        cast = lambda h: skin.toward((pivot, 0), n, h)
        if not np.isfinite(cast(heights[1])):
            continue
        h = _lowest(cast, heights[1], heights[0])
        p = np.array([pivot, 0]) + n * cast(h + grip)
        if np.isfinite(p).all():
            P.append(p)
            low.append(h)
    P, low = np.array(P), np.array(low)
    past = np.flatnonzero((P[:, 0] - until) * way < 0)
    if len(past):                                                        # cut the line exactly there
        i = past[0]
        f = (until - P[i - 1, 0]) / (P[i, 0] - P[i - 1, 0])
        P = np.vstack([P[:i], P[i - 1] + f * (P[i] - P[i - 1])])
        low = np.r_[low[:i], low[i - 1] + f * (low[i] - low[i - 1])]
    leaps = np.linalg.norm(np.diff(P, axis=0), axis=1)
    if leaps.max() > 150:
        raise ValueError(f"the bumper's lower edge breaks off at {P[int(np.argmax(leaps))].round()}: check the kit's heights in the car's XML file")
    P[0, 1] = 0
    t = np.r_[0, np.cumsum(leaps)]
    P, low = np.c_[even(t, P[:, 0], soft, True), P[:, 1]], even(t, bridged(t, low, notch), soft, True)
    d = np.stack([np.gradient(P[:, i], t) for i in (0, 1)], 1)
    d[0] = [0, 1]
    n = np.stack([even(t, v, soft) for v in (d[:, 1] * way, -d[:, 0] * way)], 1)
    n[0] = [way, 0]
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    bend = np.unwrap(np.arctan2(n[:, 1], n[:, 0] * way))
    pace = t / step + np.r_[0, np.cumsum(np.abs(np.diff(bend)))] / np.radians(turn)
    q = np.interp(np.linspace(0, pace[-1], int(np.ceil(pace[-1])) + 1), pace, t)
    P, n, low = (np.stack([np.interp(q, t, v) for v in np.atleast_2d(a.T)], 1) for a in (P, n, low))
    return Edge(skin, P, n / np.linalg.norm(n, axis=1, keepdims=True), low[:, 0], soft, True)


def along_sill(skin, s0, s1, heights, grip, step, soft):
    """The lower edge of the left sill from s0 to s1."""
    s = np.linspace(s0, s1, int(round((s1 - s0) / step)) + 1)
    low = [_lowest(lambda h: skin.side(x, h), heights[1], heights[0]) for x in s]
    low = even(s, low, soft)
    w = even(s, filled([skin.side(x, h + grip) for x, h in zip(s, low)], skin.stray), soft)
    d = np.gradient(w, s)
    n = np.c_[-d, np.ones(len(s))]
    return Edge(skin, np.c_[s, w], n / np.linalg.norm(n, axis=1, keepdims=True), low, soft, False)
