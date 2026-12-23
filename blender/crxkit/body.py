"""The CR-X's body as one rounded solid, and the panels and glass cut from it."""
import numpy as np
from golfkit.mesher import Geo, area, clean, distance, round_corners, spaced
from golfkit.surface import Curve, End, Fore, Side, Top, Wrap, rounded, smoothstep


def eased(a, b, r, p):
    """Intersection of two half spaces whose edge bends in and out gradually, so reflections run over it without a kink.

    p = 2 is a plain circular edge of radius r; the higher p, the later and softer the bend begins.
    """
    u, v = np.maximum(a + r, 0), np.maximum(b + r, 0)
    big = np.maximum(np.maximum(u, v), 1e-9)
    return np.minimum(np.maximum(a, b), -r) + big * ((u / big) ** p + (v / big) ** p) ** (1 / p)


class Body:
    """Signed-distance-like functions of points (s, w, h): negative inside, positive outside."""

    def __init__(self, cfg):
        c, S = cfg, "surface."
        self.section = Curve(c.pts(S + "side.section"), c.n(S + "side.sectionSmooth"))
        self.low, self.high = (Curve(c.pts(S + "side." + k), c.n(S + "side.taperSmooth")) for k in ("taperLow", "taperHigh"))
        self.blend_from, self.blend_to = c.nums(S + "side.taperBlend")
        self.hood_c, self.hood_crown = Curve(c.pts(S + "hood.centre"), c.n(S + "hood.smooth")), c.n(S + "hood.crownAt1m")
        self.ridge_in, self.ridge_out, self.ridge_depth = (Curve(c.pts(S + "hood.ridge." + k), 40) for k in ("inner", "outer", "depth"))
        self.nose_c, self.nose_bow = Curve(c.pts(S + "nose.centre"), c.n(S + "nose.smooth")), c.nums(S + "nose.bow")
        self.screen_foot, self.screen_head = c.pts(S + "screen.foot")[0], c.pts(S + "screen.head")[0]
        self.screen_bow, self.screen_bulge = c.nums(S + "screen.bow"), c.n(S + "screen.bulge")
        self.roof_c, self.roof_crown = Curve(c.pts(S + "roof.centre"), c.n(S + "roof.smooth")), c.n(S + "roof.crownAt1m")
        self.tail_c, self.tail_bow = Curve(c.pts(S + "tail.centre"), c.n(S + "tail.smooth")), c.n(S + "tail.bowAt1m")
        R = S + "rounding."
        self.r = {k: c.n(R + k) for k in ("hoodToNose", "noseToSide", "screenToRoof", "roofToTail", "blend", "ease")}
        self.r_edge, self.r_wing, self.r_tail = (Curve(c.pts(R + k), 40) for k in ("cabinEdge", "hoodToSide", "tailToSide"))

    # --- the individual faces -------------------------------------------------
    def side(self, s, h):
        k = smoothstep((h - self.blend_from) / (self.blend_to - self.blend_from))
        return self.section(h) - self.low(s) * (1 - k) - self.high(s) * k

    def _side_d(self, s, w, h):
        k = smoothstep((h - self.blend_from) / (self.blend_to - self.blend_from))
        up = (self.side(s, h + 4) - self.side(s, h - 4)) / 8
        along = self.low.slope(s) * (1 - k) + self.high.slope(s) * k
        return (w - self.side(s, h)) / np.sqrt(1 + up * up + along * along)

    def hood(self, s, w):
        a, b = self.ridge_in(s), self.ridge_out(s)
        return self.hood_c(s) - self.hood_crown * (w / 1000) ** 2 - self.ridge_depth(s) * smoothstep((np.abs(w) - a) / (b - a))

    def nose_s(self, w, h):
        a, b = self.nose_bow
        q = (np.asarray(w, float) / 1000) ** 2
        return self.nose_c(h) + a * q + b * q * q

    def screen(self, s, w):
        """Height of the windscreen's surface and the factor that turns heights above it into distances."""
        (s0, h0), (s1, h1), (a, b) = self.screen_foot, self.screen_head, self.screen_bow
        m, x = (h1 - h0) / (s1 - s0), w / 1000
        q = s - s0 - a * x ** 2 - b * x ** 4
        t = np.clip(q / (s1 - s0), -0.4, 1.4)
        turn = m * (2 * a * x + 4 * b * x ** 3) / 1000
        return h0 + m * q + self.screen_bulge * (1 - (2 * t - 1) ** 2), 1 / np.sqrt(1 + m * m + turn * turn)

    def _slope(self, s, w, *_):
        return self.screen(s, np.abs(w))

    def roof(self, s, w):
        return self.roof_c(s) - self.roof_crown * (w / 1000) ** 2

    # --- whole shapes ----------------------------------------------------------
    def _corner(self, top, end, top_r, end_r):
        """Radius of a side edge: that of the top edge near the top face, that of the end corner near the end face."""
        k = smoothstep(0.5 + (end - top) / self.r["blend"])
        return top_r * (1 - k) + end_r * k

    def cabin(self, P):
        """Doors, quarters, roof, glass and tail."""
        s, w, h = P[:, 0], np.abs(P[:, 1]), P[:, 2]
        glass, k = self.screen(s, w)
        x = w / 1000
        roof = (h - self.roof(s, w)) / np.sqrt(1 + self.roof_c.slope(s) ** 2 + (2 * self.roof_crown * x / 1000) ** 2)
        top = rounded((h - glass) * k, roof, self.r["screenToRoof"])
        tail = (s - self.tail_c(h) + self.tail_bow * x ** 2) / np.sqrt(1 + self.tail_c.slope(h) ** 2 + (2 * self.tail_bow * x / 1000) ** 2)
        d = rounded(top, tail, self.r["roofToTail"])
        return eased(d, self._side_d(s, w, h), self._corner(top, tail, self.r_edge(s), self.r_tail(h)), self.r["ease"])

    def nose(self, P):
        """Bonnet, front wings and the face with the lamps."""
        s, w, h = P[:, 0], np.abs(P[:, 1]), P[:, 2]
        x, (a, b) = w / 1000, self.nose_bow
        top = (h - self.hood(s, w)) / np.sqrt(1 + self.hood_c.slope(s) ** 2 + (2 * self.hood_crown * x / 1000) ** 2)
        face = (self.nose_s(w, h) - s) / np.sqrt(1 + self.nose_c.slope(h) ** 2 + ((2 * a * x + 4 * b * x ** 3) / 1000) ** 2)
        d = rounded(top, face, self.r["hoodToNose"])
        return eased(d, self._side_d(s, w, h), self._corner(top, face, self.r_wing(s), self.r["noseToSide"]), self.r["ease"])


def between(line, low, high):
    """The part of an (s, h) line that rises from `low`, over its top, and falls to `high`, cut exactly at those heights."""
    p = np.asarray(line, float)
    top = int(np.argmax(p[:, 1]))

    def cut(i, j, h):
        t = (h - p[i, 1]) / (p[j, 1] - p[i, 1])
        return p[i] + (p[j] - p[i]) * t
    i = next(i for i in range(top, 0, -1) if p[i - 1, 1] < low)
    j = next(j for j in range(top, len(p) - 1) if p[j + 1, 1] < high)
    return np.vstack([cut(i - 1, i, low), p[i:j + 1], cut(j, j + 1, high)])


class Shell:
    def __init__(self, cfg, mesher, scene):
        self.c, self.m, self.sc = cfg, mesher, scene
        self.b = b = Body(cfg)
        n, v = (lambda k: cfg.n("projections." + k)), (lambda k: cfg.nums("projections." + k))
        turn = lambda kind, f, name, cls=Wrap: cls(f, kind, tuple(v(name)[:2]), v(name)[2])
        self.side, self.side_nose = Side(b.cabin), Side(b.nose)
        self.top, self.top_nose = Top(b.cabin, n("roofFrom")), Top(b.nose, n("bonnetFrom"))
        self.rear, self.front = End(b.cabin, n("tailFrom"), 1), End(b.nose, n("noseFrom"), -1)
        self.screen_view = End(b.cabin, n("screenFrom"), -1)
        self.wing, self.rail = turn("shoulder", b.nose, "wing"), turn("shoulder", b.cabin, "rail")
        self.corner, self.hatch_wrap = turn("corner", b.cabin, "quarter"), turn("hatch", b.cabin, "hatch")
        self.brow, self.hood_wrap = turn("corner", b.nose, "brow", Fore), turn("hatch", b.nose, "bonnet", Fore)
        self.step = mesher.border
        self.o = lambda k: cfg.pts("outlines." + k)
        self.n = lambda k: cfg.n("outlines." + k)
        self.loops = {}

    # helpers -----------------------------------------------------------------
    def arc(self, key, closed=False):
        return self.even(self.o(key), closed)

    def arch_line(self, key):
        """A wheel opening's edge as one smooth curve."""
        p = np.array([q[:2] for q in self.o(key)], float)
        t = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
        q = np.arange(0, t[-1], self.m.corner)
        soft = self.n("archSmooth")
        return np.c_[Curve(np.c_[t, p[:, 0]], soft)(q), Curve(np.c_[t, p[:, 1]], soft)(q)]

    def shoulder(self, proj, side, s0, s1):
        """Lines that run along the car, so the mesh follows the bend under the windows and highlights stay clean."""
        out = []
        for h in self.c.nums("mesh.shoulderLines"):
            s = np.arange(s0, s1, 40.0)
            s = s[side.f(np.c_[s, np.full(len(s), 400.0), np.full(len(s), h)]) < 0]      # only where the body is this tall
            if len(s) > 1:
                out.append(proj.flat(side.lift(np.c_[s, np.full(len(s), h)])))
        return out

    def even(self, pts, closed=False):
        return spaced(round_corners(pts, self.m.corner, closed), self.step, closed)

    @staticmethod
    def mirror_loop(P):
        """Close a half outline that starts and ends on the centre line."""
        return clean(np.vstack([P, P[::-1] * np.array([1, -1, 1.0])]))

    def belt(self, a, b):
        p = self.arc("belt")
        p = p[(p[:, 0] > a) & (p[:, 0] < b)]
        ends = np.interp([a, b], *np.array(self.o("belt")).T)
        return np.vstack([[a, ends[0]], p, [b, ends[1]]])

    # outlines ----------------------------------------------------------------
    def lamp_lines(self):
        """Edges of the lamps on the nose: (split, headlamp loop, corner lamp loop)."""
        p = self.o("headLamp")
        split = self.front.lift(self.even([p[2], p[3]]))
        head = self.front.lift(self.even(p, True))
        flat = self.brow.flat
        a, b = flat(split[:1])[0], flat(split[-1:])[0]
        (s0, h0, r0), (s1, h1, r1) = self.o("cornerLampRear")
        back = flat(self.side_nose.lift(np.array([(s0, h0), (s1, h1)], float)))
        corner = self.brow.lift(self.even([tuple(a), (*back[0], r0), (*back[1], r1), tuple(b)], True))
        return split, head, corner

    def hood_loop(self):
        P = [self.front.lift(self.arc("hoodFront")), self.top_nose.lift(self.arc("hoodSide")), self.top_nose.lift(self.arc("hoodRear")[::-1])]
        return self.mirror_loop(clean(np.vstack(P), 4))

    def wing_loop(self):
        arch = between(self.arch_line("frontArch"), self.n("stripLine"), self.n("sillLine"))
        joint, low = self.n("frontJoint"), self.n("stripLine")
        corner = self.lamp_lines()[2]
        # the corner lamp's top and rear edges, from the headlamp's corner round to the joint above the bumper
        top = self.front.lift(np.array([self.o("headLamp")[2][:2]], float))[0]
        k = int(np.argmin(np.linalg.norm(corner - top, axis=1)))
        ring = np.roll(corner, -k, 0)
        end = next(i for i in range(5, len(ring)) if ring[i, 0] < joint and ring[i, 2] < 620)
        edge = np.vstack([ring[:end], self.side_nose.lift(np.array([[joint, ring[end - 1, 2]]]))])
        P = [self.top_nose.lift(self.arc("hoodSide")), self.top_nose.lift(self.arc("wingRear")), self.side_nose.lift(self.arc("doorFront")),
             self.side_nose.lift(arch[::-1]), self.side_nose.lift(self.even([(arch[0, 0], low), (joint, low)])), edge[::-1]]
        return clean(np.vstack(P), 4)

    def door_loop(self):
        front, rear = self.arc("doorFront"), self.arc("doorRear")
        front = front[front[:, 1] < np.interp(front[:, 0], *np.array(self.o("belt")).T)]
        rear = rear[rear[:, 1] < self.o("belt")[-1][1] - 4]
        a, b = self.o("belt")[0][0], self.o("belt")[-1][0]
        flat = np.vstack([front, self.even([tuple(front[-1]), tuple(rear[0])]), rear, self.belt(a, b)[::-1]])
        return self.side.lift(clean(flat, 4))

    def frame_loop(self):
        """The black door frame above the belt."""
        a, b = self.o("frameTop")[0][0], self.o("belt")[-1][0]
        flat = np.vstack([self.arc("frameTop"), self.arc("frameRear")[1:], self.belt(a - 8, b)[::-1]])
        return self.side.lift(clean(flat, 4))

    def seam(self):
        """The unseen joint from the quarter window's point to the top of the tail."""
        h = self.n("railSeam")
        a = self.corner.flat(self.side.lift(np.array([self.o("quarterTop")[0]], float)))[0]
        b = self.corner.flat(self.rear.lift(np.array([self.o("tailCorner")[0]], float)))[0]
        return self.corner.lift(self.even([(a[0], h), (b[0], h)]))

    def on_seam(self, P):
        return (np.abs(P[:, 2] - self.n("railSeam")) < 0.4) & (P[:, 0] > self.o("quarterTop")[0][0] - 1)

    def rail_loop(self):
        """Pillar, roof edge and the strip over the quarter window, back to the hatch's rear corner."""
        end = self.hatch_corner()
        up = self.rear.lift(self.even([self.o("tailCorner")[0], tuple(end[1:])]))
        P = [self.side.lift(self.arc("frameTop")), self.side.lift(self.arc("quarterTop")[::-1]), self.seam(), up,
             self.top.lift(self.joint_line()[::-1]), self.top.lift(self.arc("pillar")[::-1])]
        return clean(np.vstack(P), 4)

    def joint_line(self):
        """s, w of the joint between roof and side, on to the hatch's rear corner."""
        end = self.hatch_corner()
        return np.vstack([self.arc("roofJoint"), [[end[0] - 6, end[1]]]])

    def hatch_corner(self):
        """Where the painted rail under the wing turns down onto the tail."""
        w = self.o("tailCorner")[0][0] - 8
        return self.rear.lift(np.array([[w, self.n("hatchRailEnd")]]))[0]

    def quarter_loop(self):
        rear = self.arc("doorRear")
        arch = between(self.arch_line("rearArch"), self.n("sillLine"), self.n("rearStripLine"))
        joint, low, shelf = self.n("rearJoint"), self.n("rearStripLine"), self.n("rearShelf")
        flat = self.corner.flat
        t, d = self.n("lampBand.top"), self.n("lampBand.bottom")
        inner = flat(self.rear.lift(np.array([self.o("tailCorner")[-1]], float)))[0]
        centre = flat(self.rear.lift(np.array([(0.0, d), (0.0, shelf)])))
        lamp = self.even([(inner[0], t), *self.lamp_end(), self.band_turn(d), (centre[0, 0], d)])
        under = self.even([(centre[1, 0], shelf), tuple(flat(self.side.lift(np.array([[joint, shelf]])))[0])])
        P = [self.side.lift(rear), self.side.lift(self.arc("quarterLow")), self.seam(), self.rear.lift(self.arc("tailCorner")),
             self.corner.lift(lamp), self.corner.lift(under), self.side.lift(self.even([(joint, shelf), (joint, low), (arch[-1, 0], low)])),
             self.side.lift(arch[::-1]), self.side.lift(self.even([(arch[0, 0], arch[0, 1]), tuple(rear[0])]))]
        return clean(np.vstack(P), 4)

    def band_loop(self):
        """The light band across the tail and round one corner, from the centre line."""
        flat = self.corner.flat
        t, d = self.n("lampBand.top"), self.n("lampBand.bottom")
        c = flat(self.rear.lift(np.array([(0.0, t), (0.0, d)])))
        return self.corner.lift(self.even([tuple(c[0]), self.band_turn(t), *self.lamp_end(), self.band_turn(d), tuple(c[1])], True))

    def band_turn(self, h):
        """Where the light band's level edge at height h starts to go round the corner."""
        return tuple(self.corner.flat(self.rear.lift(np.array([(self.o("tailCorner")[-1][0], h)])))[0])

    def lamp_end(self):
        """The light band's edge on the side of the car, in the flat coordinates of the corner."""
        p = self.o("lampEnd")
        q = self.corner.flat(self.side.lift(np.array([a[:2] for a in p], float)))
        return [(*b, a[2]) for a, b in zip(p, q)]

    def roof_loop(self):
        front, back = self.arc("roofFront"), self.arc("hatchFront")
        j = self.arc("roofJoint")
        j = j[(j[:, 0] > front[-1, 0] + 6) & (j[:, 0] < back[-1, 0] - 6)]
        return self.mirror_loop(clean(self.top.lift(np.vstack([front, j, back[::-1]])), 4))

    def hatch_glass_loop(self):
        front, end = self.arc("hatchFront"), self.n("hatchGlassRear")
        j = self.arc("roofJoint")
        j = j[(j[:, 0] > front[-1, 0] + 6) & (j[:, 0] < end - 6)]
        corner = np.interp(end, *np.array(self.o("roofJoint")).T)
        return self.mirror_loop(clean(self.top.lift(np.vstack([front, j, self.even([(end, corner), (end, 0.0)])])), 4))

    def hatch_rail_loop(self):
        """The painted bar between the long glass and the tail, where the wing stands."""
        start, c = self.n("hatchGlassRear"), self.hatch_corner()
        j = self.joint_line()
        j = j[(j[:, 0] > start + 6)]
        corner = np.interp(start, *np.array(self.o("roofJoint")).T)
        end = self.rear.lift(self.even([(c[1], c[2]), (0.0, c[2])]))
        return self.mirror_loop(clean(np.vstack([self.top.lift(self.even([(start, 0.0), (start, corner)])), self.top.lift(j), end]), 4))

    # build -------------------------------------------------------------------
    def ridge_lines(self):
        s = np.arange(-600.0, 380, 30)
        return [np.c_[s, k * (self.b.ridge_in(s) + (self.b.ridge_out(s) - self.b.ridge_in(s)) * t)] for k in (1, -1) for t in (0, 0.33, 0.67, 1)]

    def build(self):
        m, sc = self.m, self.sc
        centre = lambda P: np.abs(P[:, 1]) < 0.5
        L = self.loops = dict(wing=self.wing_loop(), door=self.door_loop(), frame=self.frame_loop(), quarter=self.quarter_loop(), rail=self.rail_loop(),
                              hood=self.hood_loop(), roof=self.roof_loop(), hatch=self.hatch_glass_loop(), hatch_rail=self.hatch_rail_loop(),
                              band=self.band_loop(), door_window=self.side.lift(self.arc("doorWindow", True)), quarter_window=self.side.lift(self.arc("quarterWindow", True)),
                              screen=self.top.lift(self.mirrored_flat("screen")))
        sides = (("Wing", self.wing, L["wing"], None, self.shoulder(self.wing, self.side_nose, -330.0, 480.0)),
                 ("Door", self.side, L["door"], None, self.shoulder(self.side, self.side, 470.0, 1780.0)),
                 ("Quarter", self.corner, L["quarter"], lambda P: centre(P) | self.on_seam(P), self.shoulder(self.corner, self.side, 1760.0, 2840.0)),
                 ("RoofRail", self.rail, L["rail"], self.on_seam, ()))
        for name, proj, loop, plain, lines in sides:
            g = m.panel(proj, loop, open_edge=plain, lines=lines)
            sc.smooth(name + "_L", g, "paint", "Body")
            sc.smooth(name + "_R", g.mirrored(), "paint", "Body")
        ridge = [np.c_[l[:, 1], self.hood_wrap.flat(self.top_nose.lift(l))[:, 1]] for l in self.ridge_lines()]
        sc.smooth("Bonnet", m.panel(self.hood_wrap, L["hood"], lines=ridge), "bonnet", "Body")
        L["sunroof"] = self.top.lift(self.mirrored_flat("sunroof"))
        sc.smooth("Roof", m.panel(self.top, L["roof"], [L["sunroof"]]), "paint", "Body")
        sc.smooth("Sunroof", m.panel(self.top, L["sunroof"]), "paint", "Body")
        sc.smooth("HatchRail", m.panel(self.hatch_wrap, L["hatch_rail"]), "paint", "Body")
        dark = Geo()
        for proj, loop, plain in ((self.wing, L["wing"], None), (self.side, L["door"], None), (self.corner, L["quarter"], sides[2][3]), (self.rail, L["rail"], self.on_seam)):
            g = m.backing_strip(proj, loop, plain)
            dark.merge(g).merge(g.mirrored())
        for proj, loop in ((self.hood_wrap, L["hood"]), (self.top, L["roof"]), (self.top, L["sunroof"]), (self.hatch_wrap, L["hatch_rail"])):
            dark.merge(m.backing_strip(proj, loop))
        sc.smooth("ShutLines", dark, "gapDark", "Body", quads=False)
        self.glass()

    def mirrored_flat(self, key):
        """A window drawn from the centre line outwards, as one closed flat outline."""
        p = self.o(key)
        full = p + [(q[0], -q[1], *q[2:]) for q in p[::-1] if q[1] != 0]
        return self.even(full, True)

    # glass -------------------------------------------------------------------
    @staticmethod
    def inset(flat, d):
        """A closed flat outline drawn d further in; what would cross over itself at the corners is left out."""
        p = spaced(flat, max(2.0, d / 4), True)
        t = np.roll(p, -1, 0) - np.roll(p, 1, 0)
        n = np.c_[-t[:, 1], t[:, 0]] / np.linalg.norm(t, axis=1, keepdims=True) * np.sign(area(p))
        q = p + n * d
        return clean(q[distance(p, q) > d * 0.985], 3)

    def smaller(self, proj, loop, d):
        return proj.lift(self.even(self.inset(proj.flat(loop), d), True))

    def surround_loop(self):
        """Everything between the pillars, the roof and the scuttle: the windscreen with its black edge."""
        low = self.arc("screen")
        low = low[:int(np.argmax(low[:, 1])) + 1] - [16.0, 0]
        front = self.arc("roofFront")
        top = front[front[:, 1] < self.o("pillar")[-1][1] - 14] + [0.0, 0]
        return self.mirror_loop(clean(self.top.lift(np.vstack([low, self.arc("pillar"), top[::-1]])), 4))

    def quarter_opening(self):
        return self.side.lift(clean(np.vstack([self.arc("quarterLow"), self.arc("quarterTop")]), 4))

    def tail_glass_loop(self):
        n = lambda k: self.n("tailGlass." + k)
        w, t, d, r = n("half"), n("top"), n("bottom"), n("corner")
        return self.rear.lift(self.even([(-w, d, r), (w, d, r), (w, t, r), (-w, t, r)], True))

    def tail_corner_loop(self):
        """The fixed black panel beside the tail glass."""
        w = self.n("tailGlass.half") + 5
        edge = self.arc("tailCorner")
        return self.rear.lift(clean(np.vstack([edge, self.even([tuple(edge[-1]), (w, edge[-1, 1]), (w, edge[0, 1])])[1:]]), 3))

    def glass(self):
        m, sc, L = self.m, self.sc, self.loops
        L.update(surround=self.surround_loop(), quarter_opening=self.quarter_opening(), tail_glass=self.tail_glass_loop(), tail_corner=self.tail_corner_loop())
        L["screen_view"] = self.smaller(self.top, L["screen"], self.n("screenBorder"))
        L["hatch_view"] = self.smaller(self.top, L["hatch"], self.n("frit"))
        L["tail_view"] = self.smaller(self.rear, L["tail_glass"], self.n("tailBorder"))
        for name, proj, outer, inner, mat, sink, both in (
                ("DoorFrame", self.side, L["frame"], L["door_window"], "plastic", 5.0, True), ("QuarterFrame", self.side, L["quarter_opening"], L["quarter_window"], "gloss", 1.0, True),
                ("ScreenEdge", self.top, L["surround"], L["screen_view"], "gloss", 0.5, False), ("HatchEdge", self.top, L["hatch"], L["hatch_view"], "gloss", 0.5, False),
                ("TailEdge", self.rear, L["tail_glass"], L["tail_view"], "gloss", 0.5, False)):
            frame = m.panel(proj, outer, [inner], edge=90, rows=(), flange=8)
            pane = m.panel(proj, inner, gap=0.6, flange=0, offset=-sink, edge=150, rows=())
            for g, tag, kind, col in ((frame, "", mat, "Trim"), (pane, "Glass", "glass", "Glass")):
                sc.smooth(name + tag + ("_L" if both else ""), g, kind, col)
                if both:
                    sc.smooth(name + tag + "_R", g.mirrored(), kind, col)
        g = m.panel(self.rear, L["tail_corner"], edge=90, rows=())
        sc.smooth("TailCorner_L", g, "gloss", "Trim")
        sc.smooth("TailCorner_R", g.mirrored(), "gloss", "Trim")
        dark = Geo()
        for proj, loop, both in ((self.side, L["frame"], True), (self.side, L["quarter_opening"], True), (self.top, L["hatch"], False), (self.rear, L["tail_glass"], False), (self.rear, L["tail_corner"], True)):
            g = m.backing_strip(proj, loop)
            dark.merge(g)
            if both:
                dark.merge(g.mirrored())
        sc.smooth("GlassGaps", dark, "gapDark", "Body", quads=False)
