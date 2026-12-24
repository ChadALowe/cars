"""The Countach's four smooth solids: the body up to its shoulders with wings, flanks and engine bay, the cabin on top of it, the chin
spoiler and the skirts. Points are arrays of (s, w, h) in millimetres; each solid is negative inside and positive outside.
All curves and sizes come from "surface" in config/countach.xml.
"""
import numpy as np
from golfkit.surface import Curve, Projection, normals, rounded, smoothstep


def soft_max(a, b, k):
    return np.maximum(a, b) + np.maximum(k - np.abs(a - b), 0) ** 2 / (4 * k)


def soft_min(a, b, k):
    return -soft_max(-a, -b, k)


def steep(f, x, y, e=2.0):
    """How much longer a step along the surface z = f(x, y) is than its picture on the plane."""
    return np.sqrt(1 + ((f(x + e, y) - f(x - e, y)) / (2 * e)) ** 2 + ((f(x, y + e) - f(x, y - e)) / (2 * e)) ** 2)


class Shape:
    def __init__(self, cfg):
        self.c = cfg
        self.curves = {}
        self.k = {}

    def __getitem__(self, key):
        """A curve "x,y ..." of the settings, evened out over its attribute "smooth"."""
        if key not in self.curves:
            el = self.c.node("surface." + key)
            if el.get("smooth") is None:
                raise KeyError(f"{self.c.path}: surface.{key} needs the attribute 'smooth'")
            pts = self.c.pts("surface." + key)
            self.curves[key] = Curve(pts, float(el.get("smooth")), min(2.0, abs(pts[-1][0] - pts[0][0]) / 400))
        return self.curves[key]

    def n(self, key):
        if key not in self.k:
            self.k[key] = self.c.n("surface." + key)
        return self.k[key]

    # the body below the windows ----------------------------------------------------
    def side(self, s, h):
        tuck = self["body.tuck"](s) * smoothstep((self.n("body.tuckFrom") - h) / self.n("body.tuckOver"))
        return self["body.plan"](s) + self["body.section"](h) - tuck

    def front_top(self, s, w):
        """Bonnet and wings, and further back the ledge under the windows."""
        seam, crest_at = self["body.seam"](s), self.n("body.crestAt")
        flat, crest = self["body.bonnet"](s), self["body.crest"](s)
        u = np.clip((w - seam) / (crest_at - seam), 0, 1)
        z = flat + self.n("body.bonnetCrown") * (1 - np.clip(w / seam, 0, 1) ** 2) * (w < seam) + (crest - flat) * self["body.dome"](u)
        return z - self.n("body.roll") * (np.maximum(w - crest_at, 0) / 100) ** 2

    def flank(self, s, w):
        """The slopes beside the engine, high at the inside."""
        w0, w1 = self.n("body.flankFrom"), self.n("body.flankTo")
        a, b = self["body.flankIn"](s), self["body.flankOut"](s)
        t = (w - w0) / (w1 - w0)
        return a + (b - a) * t + self.n("body.flankBulge") * 4 * np.clip(t, 0, 1) * (1 - np.clip(t, 0, 1))

    def top(self, s, w):
        at = smoothstep((s - self.n("body.flankStart")) / self.n("body.flankOver"))
        z = self.front_top(s, w) * (1 - at) + self.flank(s, w) * at
        rim, foot, deck = self["body.gutter"](s), self["body.deckEdge"](s), self["body.deck"](s)
        wall = deck + (w - foot) / (rim - foot) * (self.flank(s, rim) - deck)
        bay = soft_max(soft_min(z, wall, self.n("body.gutterSoft")), deck, self.n("body.gutterSoft"))
        return np.where(s > self.n("body.flankStart") + self.n("body.flankOver"), bay, z)

    def nose_s(self, w, h):
        return self["body.nose"](h) + self["body.noseBow"](w)

    def tail_s(self, w, h):
        return self["body.tail"](h) - self["body.tailBow"](w)

    def side_d(self, s, w, h):
        g = (self.side(s, h + 3) - self.side(s, h - 3)) / 6
        return (w - self.side(s, h)) / np.sqrt(1 + g * g)

    def top_d(self, s, w, h):
        return (h - self.top(s, w)) / steep(self.top, s, w)

    def nose_d(self, s, w, h):
        return (self.nose_s(w, h) - s) / steep(self.nose_s, w, h)

    def tail_d(self, s, w, h):
        return (s - self.tail_s(w, h)) / steep(self.tail_s, w, h)

    def body(self, P):
        s, w, h = P[:, 0], np.abs(P[:, 1]), P[:, 2]
        d = rounded(self.top_d(s, w, h), self.side_d(s, w, h), self["round.shoulder"](s))
        nose, tail = self.nose_d(s, w, h), self.tail_d(s, w, h)
        side = smoothstep((w - self.n("round.cornerFrom")) / self.n("round.cornerOver"))
        d = rounded(d, nose, self.n("round.nose") * (1 - side) + self.n("round.noseCorner") * side)
        return rounded(d, tail, self["round.tail"](w))

    # the cabin ---------------------------------------------------------------------
    def screen(self, s, w):
        return self["cabin.screen"](s) - self.n("cabin.screenCrown") * (w / 1000) ** 2

    def roof(self, s, w):
        return self["cabin.roof"](s) - self.n("cabin.roofCrown") * (w / 1000) ** 2

    def pane(self, s, h):
        """Half the cabin's width: the side windows lean far in and are slightly round."""
        return self["cabin.pane"](h) + self["cabin.paneAlong"](s)

    def screen_d(self, P):
        s, w, h = P[:, 0], np.abs(P[:, 1]), P[:, 2]
        return (h - self.screen(s, w)) / steep(self.screen, s, w)

    def roof_d(self, P):
        s, w, h = P[:, 0], np.abs(P[:, 1]), P[:, 2]
        return (h - self.roof(s, w)) / steep(self.roof, s, w)

    def pane_d(self, P):
        s, w, h = P[:, 0], np.abs(P[:, 1]), P[:, 2]
        return (w - self.pane(s, h)) / steep(self.pane, s, h)

    def cabin(self, P):
        d = rounded(self.screen_d(P), self.roof_d(P), self.n("round.screenToRoof"))
        d = rounded(d, self.pane_d(P), self.n("round.cabinEdge"))
        return rounded(d, P[:, 0] - self.n("cabin.back"), self.n("round.cabinBack"))

    # spoiler and skirts --------------------------------------------------------------
    def chin(self, P):
        s, w, h = P[:, 0], np.abs(P[:, 1]), P[:, 2]
        front = lambda w, h: self["chin.front"](h) + self["body.noseBow"](w)
        side = lambda s, h: self["body.plan"](s) + self["chin.section"](h) + self["chin.out"](s) * smoothstep((self.n("chin.outBelow") - h) / self.n("chin.outOver"))
        a = (front(w, h) - s) / steep(front, w, h)
        return rounded(a, (w - side(s, h)) / steep(side, s, h), self.n("round.chinCorner"))

    def skirt(self, P):
        s, w, h = P[:, 0], np.abs(P[:, 1]), P[:, 2]
        side = lambda s, h: self["body.plan"](s) + self["skirt.section"](h) + self["skirt.out"](s)
        return (w - side(s, h)) / steep(side, s, h)


# ------------------------------------------------------------------ the views panels are cut in
class Shoulder(Projection):
    """From the side over the shoulder to the top: level rays, a quarter turn about a line that runs along the car, then rays straight up.

    flat = (s, v), with v = 0 at the pivot's height.
    """

    def __init__(self, f, width, height, radius):
        super().__init__(f)
        self.a, self.b, self.radius, self.quarter = width, height, radius, radius * np.pi / 2

    def rays(self, uv):
        s, v = uv[:, 0], uv[:, 1]
        t = np.clip(v / self.radius, 0, np.pi / 2)
        return np.c_[s, self.a(s) - np.maximum(v - self.quarter, 0), self.b(s) + np.minimum(v, 0)], np.c_[0 * s, np.cos(t), np.sin(t)]

    def flat(self, P):
        lead, turn = P[:, 1] - self.a(P[:, 0]), P[:, 2] - self.b(P[:, 0])
        v = np.where(turn <= 0, turn, np.where(lead >= 0, self.radius * np.arctan2(turn, np.maximum(lead, 1e-9)), self.quarter - lead))
        return np.c_[P[:, 0], v]


class Above(Projection):
    """From above: rays straight up from a line inside the body whose height changes along the car."""

    def __init__(self, f, height):
        super().__init__(f)
        self.b = height

    def rays(self, uv):
        n = len(uv)
        return np.c_[uv, self.b(uv[:, 0])], np.tile([0.0, 0, 1], (n, 1))

    def flat(self, P):
        return P[:, [0, 1]]


class Cap(Projection):
    """An end of the car with its corners, as from inside: rays spread from a small picture at s0 to the full one at s1.

    flat = (x, y), which are w and h at s1. Up to the half width `straight` the rays do not spread sideways.
    """

    def __init__(self, f, s0, s1, h0, share, straight):
        super().__init__(f)
        self.s0, self.s1, self.h0, self.k, self.x0 = s0, s1, h0, share, straight

    def rays(self, uv):
        x, y, n = uv[:, 0], uv[:, 1], len(uv)
        near = np.clip(x, -self.x0, self.x0)
        O = np.c_[np.full(n, self.s0), near + self.k * (x - near), self.h0 + self.k * (y - self.h0)]
        D = np.c_[np.full(n, self.s1), x, y] - O
        return O, D / np.linalg.norm(D, axis=1, keepdims=True)

    def flat(self, P):
        c = self.k + (1 - self.k) * (P[:, 0] - self.s0) / (self.s1 - self.s0)
        near = np.clip(P[:, 1], -self.x0, self.x0)
        return np.c_[near + (P[:, 1] - near) / c, self.h0 + (P[:, 2] - self.h0) / c]


def trace(proj, D, a, b, level, steps=48):
    """Where D(points on the surface) passes `level` on the way from a to b, row by row (flat coordinates); nan where it does not."""
    t = np.linspace(0, 1, steps)
    Q = (a[:, None] + (b - a)[:, None] * t[None, :, None])
    v = D(proj.lift(Q.reshape(-1, 2))).reshape(len(a), steps) - level
    turn = np.sign(v[:, :-1]) != np.sign(v[:, 1:])
    out = np.full((len(a), 2), np.nan)
    for i in np.flatnonzero(turn.any(1)):
        j = int(np.argmax(turn[i]))
        out[i] = Q[i, j] + (Q[i, j + 1] - Q[i, j]) * v[i, j] / (v[i, j] - v[i, j + 1])
    return out


def pieces(q, leap):
    """A traced line without its gaps: runs of neighbouring points."""
    ok = np.isfinite(q).all(1)
    runs, now = [], []
    for p, good in zip(q, ok):
        if good and (not now or np.linalg.norm(p - now[-1]) < leap):
            now.append(p)
        else:
            if len(now) > 1:
                runs.append(np.array(now))
            now = [p] if good else []
    if len(now) > 1:
        runs.append(np.array(now))
    return runs


__all__ = ["Shape", "Above", "Shoulder", "Cap", "trace", "pieces", "normals"]
