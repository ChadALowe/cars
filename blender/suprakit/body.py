"""The Supra's body: smooth sheets drawn through traced lines, and the panels and glass cut from them."""
import numpy as np
from golfkit.mesher import Geo, area, clean, distance, inside, nearest, round_corners, spaced
from golfkit.surface import Curve, smoothstep
from .surface import Above, Ahead, Flank, Over, Plan, Relief, Ring, Round, Sheet, fillet


class Body:
    """Signed-distance-like functions of points (s, w, h): negative inside, positive outside."""

    def __init__(self, cfg):
        c, S = cfg, "surface."
        self.c, self.pressed, self.high = c, None, c.n(S + "high")
        self.plan = Plan(c.pts(S + "spine"), c.n(S + "spineSmooth"), c.n(S + "reach"))
        self.ring = Ring(self.plan, c.n(S + "reach"), c.n(S + "pivot"))
        self.edge = Curve(c.pts(S + "edge"), 40)
        F = S + "bonnet.fold."
        self.fold_line, self.fold_slope, self.fold_soft, self.fold_fade = Curve(c.pts(F + "line"), 40), c.n(F + "slope"), c.n(F + "soft"), c.nums(F + "fade")
        self.calm = self._canopy()
        self.lip()
        self.skin = {"side": self._skin("side", ("u1",), self.beside_hatch())}
        self.skin["front"] = self._skin("front", ("u0",), self.joined())
        self.skin["noseBumper"], self.skin["tailBumper"] = self._skin("noseBumper", ("u0",)), self._skin("tailBumper", ("u1",))
        self.bonnet = self._bonnet()
        self.pressed = self.pressings()

    def pressings(self):
        return Pressings(self.c, self)

    def along(self, *s):
        """Places round the car, in millimetres from the middle of the nose, of these s on its side."""
        return self.plan.near(np.array(s, float), np.full(len(s), self.c.n("dimensions.width") / 2))[0]

    def lines(self, key):
        """All 3D lines of a sheet as closely spaced points, and the pull of each point."""
        P, pull, step = [], [], self.c.n("surface.spacing")
        for name, k in zip(("exact", "close", "loose"), self.c.nums(f"surface.{key}.pull")):
            for el in self.c.children(f"surface.{key}.{name}"):
                p = np.array([[float(v) for v in q.split(",")] for q in el.text.split()])
                d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
                n = max(2, int(round(d[-1] / step)) + 1)
                q = np.linspace(0, d[-1], n)
                P.append(np.c_[tuple(Curve(np.c_[d, p[:, i]], step)(q) for i in range(3))])
                pull.append(np.full(n, k * d[-1] / (n - 1) / 50))                # counted per 50 mm of line
        return np.vstack(P), np.concatenate(pull)

    def _sheet(self, key, lo, hi, u, v, z, pull, even):
        k = f"surface.{key}."
        return Sheet(lo, hi, np.array(self.c.nums(k + "cell")), u, v, z, self.c.pts(k + "stiffness"), self.c.n(k + "calm"), pull, even)

    def _skin(self, key, even, more=None):
        """A sheet that goes round the car. `more` are extra points in its own coordinates, t, v and distance, which it has to keep to."""
        P, pull = self.lines(key)
        x = np.stack(self.ring.chart(P), 1)
        if more is not None:
            x, pull = np.vstack([x, more]), np.concatenate([pull, np.full(len(more), pull.max())])
        a, b = self.c.nums(f"surface.{key}.range")
        return self._sheet(key, (a, self.c.n("surface.low")), (b, self.c.n("surface.high")), *x.T, pull, even)

    def beside_hatch(self):
        """Points of the canopy just inside the hatch's shut line, where the side has to run into it."""
        self.hatch = Curve(self.c.pts("outlines.hatchSide"), 20)
        self.smooth_from, self.smooth_to, self.smooth_ease, self.smooth_blend = (self.c.n("surface.side.hatch." + k) for k in ("from", "to", "ease", "blend"))
        s = np.arange(self.smooth_from, self.smooth_to + 1, 25.0)
        P = np.vstack([np.c_[s, self.hatch(s) - x] for x in self.c.nums("surface.side.hatch.inside")])
        return np.stack(self.ring.chart(np.c_[P, self.canopy(P[:, 0], P[:, 1])[0]]), 1)

    def joined(self):
        """Points of the side round the door's front edge, where the front has to run into it."""
        s0, s1, top = self.c.nums("surface.front.join")
        t0, t1 = self.along(s0, s1)
        t, v = (q.ravel() for q in np.meshgrid(np.arange(t0, t1, 25.0), np.arange(self.c.n("surface.low"), self.c.n("surface.front.joinHigh"), 25.0)))
        r = self.skin["side"](t, v)[0]
        low = self.ring.point(t, v, r)[:, 2] < top
        return np.c_[t, v, r][low]

    def _canopy(self):
        P, pull = self.lines("canopy")
        a, b, half = (self.c.n("surface.canopy." + k) for k in ("from", "to", "halfWidth"))
        return self._sheet("canopy", (a, 0), (b, half), P[:, 0], P[:, 1], P[:, 2], pull, ("v0",))

    def lip(self):
        """The raised edge of the tail: where its crest runs, how high it stands over the calm canopy, and its section."""
        L = "surface.canopy.lip."
        crest = np.array(self.c.pts(L + "crest"))
        w = np.arange(0.0, 800, 4)
        full = np.vstack([crest[:0:-1] * [1, -1, 1], crest])
        self.lip_s, top = (Curve(full[:, [1, i]], self.c.n(L + "smooth")) for i in (0, 2))
        over = np.c_[w, top(w) - self.calm(self.lip_s(w), w)[0]]
        self.lip_over = Curve(np.vstack([over[:0:-1] * [-1, 1], over]), 30)
        self.lip_clear = self.c.n(L + "clear")
        self.lip_shape = Curve(self.c.pts(L + "section"), self.c.n(L + "sectionSmooth"))

    def canopy(self, s, w):
        """Height of windscreen, roof, rear glass and tail, and its slopes along s and w."""
        z, zs, zw = self.calm(s, w)
        x = s - self.lip_s(w)
        k, dk = np.maximum(self.lip_shape(x), 0), self.lip_shape.slope(x)
        dk = np.where(k > 0, dk, 0)
        over = self.lip_over(w)
        return z + k * over, zs + dk * over, zw - dk * self.lip_s.slope(w) * over + k * self.lip_over.slope(w)

    RIM = ("bonnetFront", "bonnetLamp", "bonnetSide")                         # where the bonnet meets the skin

    def _bonnet(self):
        """Fitted to its own lines and, round the shut line, to the skin, so that the two run into each other."""
        P, pull = self.lines("bonnet")
        a, b, half, lap = (self.c.n("surface.bonnet." + k) for k in ("from", "to", "halfWidth", "overlap"))
        rim = spaced(np.vstack([np.array(self.c.pts("outlines." + k), float)[:, :2] for k in self.RIM]), 25)
        d = np.gradient(rim, axis=0)
        n = np.c_[-d[:, 1], d[:, 0]] / np.linalg.norm(d, axis=1, keepdims=True)
        Q = np.vstack([rim + n * x for x in (-lap, -lap / 2, 0, lap / 2, lap)])
        Q = Q[(Q[:, 1] > -30) & (Q[:, 0] < rim[-1, 0])]
        Q = np.c_[Q, self.skin_top(Q[:, 0], np.abs(Q[:, 1]))]
        Q = Q[np.isfinite(Q[:, 2])]
        P, pull = np.vstack([P, Q]), np.concatenate([pull, np.full(len(Q), self.c.nums("surface.bonnet.pull")[0])])
        return self._sheet("bonnet", (a, 0), (b, half), P[:, 0], P[:, 1], P[:, 2] - self.fold(P[:, 0], P[:, 1])[0], pull, ("v0",))

    # --- the sheets as solids -------------------------------------------------
    PARTS = {"nose": "front", "noseBumper": "noseBumper", "tailBumper": "tailBumper", "cabin": "side"}

    def skin_r(self, part, t, v):
        """How far out from its pivot a sheet is, with what is pressed into it, and the slopes of that along t and v."""
        r, rt, rv = self.skin[self.PARTS[part]](t, v)
        press = self.pressed and self.pressed.of(part)
        if not press:
            return r, rt, rv
        d, dt, dv = press(t, v)
        return r + d, rt + dt, rv + dv

    def skin_top(self, s, w):
        """Height of the wings and of what lies between them over (s, w)."""
        t, inset = self.plan.near(s, w)
        lead = self.ring.a - inset
        lo, hi = np.zeros(len(s)), np.full(len(s), 2.0)
        for _ in range(40):
            mid = (lo + hi) / 2
            out = self.skin_r("nose", t, self.ring.b + self.ring.a * mid)[0] * np.cos(mid) < lead
            lo, hi = np.where(out, lo, mid), np.where(out, mid, hi)
        r = self.skin_r("nose", t, self.ring.b + self.ring.a * lo)[0]
        return np.where(np.abs(r * np.cos(lo) - lead) < 1, self.ring.b + r * np.sin(lo), np.nan)

    def _sight(self, part, t, v):
        """What stays the same along the lines of sight (t, v): the skin's distance and slopes, the ways out and the pivots."""
        return (*self.skin_r(part, t, v), *self.ring.ways(t, v), np.maximum(v - self.ring.b, 0) / self.ring.a)

    def _skin_d(self, part, t, v, rho, sight=None):
        r, rt, rv, out, up, along, _, turn = sight or self._sight(part, t, v)
        n = out - (rt * self.plan.spread(t, self.ring.a - rho * np.cos(turn)))[:, None] * along - (rv * np.where(turn > 0, self.ring.a / np.maximum(rho, 1), 1))[:, None] * up
        k = np.linalg.norm(n, axis=1)
        return (rho - r) / k, n / k[:, None]

    def _canopy_d(self, P):
        z, zs, zw = self.canopy(P[:, 0], np.abs(P[:, 1]))
        k = np.sqrt(1 + zs * zs + zw * zw)
        return (P[:, 2] - z) / k, np.c_[-zs, -zw, np.ones(len(P))] / k[:, None]

    def _cabin(self, t, v, rho, P, sight=None):
        (a, na), (b, nb) = self._skin_d("cabin", t, v, rho, sight), self._canopy_d(P)
        d = fillet(a, b, (na * nb).sum(1), self.edge(P[:, 0]))
        s, w, soft, ease = P[:, 0], np.abs(P[:, 1]), self.smooth_blend, self.smooth_ease
        x = w - self.hatch(s)                                                # how far outside the hatch's shut line
        begun = smoothstep((s - self.smooth_from + ease) / ease)
        d = d + (a - d) * begun * (1 - smoothstep((s - self.smooth_to) / ease)) * smoothstep(x / soft + 0.5)
        return d + (b - d) * begun * smoothstep(-x / soft - 1) * smoothstep((self.lip_s(w) - s) / self.lip_clear - 1)      # glass and frame: the canopy alone

    def cabin(self, P):
        """Doors, quarters, roof, glass and tail."""
        return self._cabin(*self.ring.chart(P), P)

    def nose(self, P):
        """Lamps and wings."""
        return self._skin_d("nose", *self.ring.chart(P))[0]

    def noseBumper(self, P):
        return self._skin_d("noseBumper", *self.ring.chart(P))[0]

    def tailBumper(self, P):
        return self._skin_d("tailBumper", *self.ring.chart(P))[0]

    def side(self, s, h):
        """w of the body's side at (s, h)."""
        s, h = np.broadcast_arrays(np.asarray(s, float), np.asarray(h, float))
        q, split = np.c_[s.ravel(), h.ravel()], self.c.nums("surface.front.join")[0]
        out = np.empty(len(q))
        for f, part in ((self.nose, q[:, 0] < split), (self.cabin, q[:, 0] >= split)):
            if part.any():
                out[part] = Flank(f, self.c.n("projections.sideFrom")).lift(q[part])[:, 1]
        return out.reshape(s.shape)

    def fold(self, s, w):
        """The bonnet's soft fold: extra height and its slopes along s and w."""
        k, soft = self.fold_slope * smoothstep((s - self.fold_fade[0]) / (self.fold_fade[1] - self.fold_fade[0])) * (1 - smoothstep((s - self.fold_fade[2]) / (self.fold_fade[3] - self.fold_fade[2]))), self.fold_soft
        x = (np.abs(w) - self.fold_line(s)) / soft
        return -k * soft * np.logaddexp(0, x), 0 * x, -k / (1 + np.exp(-x))

    def hood(self, s, w):
        return tuple(a + b for a, b in zip(self.bonnet(s, np.abs(w)), self.fold(s, w)))

    def hood_d(self, P):
        z, zs, zw = self.hood(P[:, 0], P[:, 1])
        return (P[:, 2] - z) / np.sqrt(1 + zs * zs + zw * zw)

    def ring_lift(self, t, v, part):
        """Where the line of sight (t, v) leaves the body."""
        sight = self._sight(part, t, v)
        far, out, pivot = sight[0], sight[3], sight[6]
        if part != "cabin":
            return pivot + out * far[:, None]
        lo, hi = np.zeros(len(t)), far + 4
        for _ in range(26):
            mid = (lo + hi) / 2
            outside = self._cabin(t, v, mid, pivot + out * mid[:, None], sight) > 0
            lo, hi = np.where(outside, lo, mid), np.where(outside, mid, hi)
        return pivot + out * lo[:, None]


class Pressings:
    """Shapes pressed into the sheets or raised from them: distances outwards over (t, v)."""

    def __init__(self, cfg, body):
        c, k = cfg, "pressings."
        self.b = body
        self.ledge_line, self.ledge_out, self.ledge_rise = Curve(c.pts(k + "ledge.line"), 40), c.n(k + "ledge.out"), c.n(k + "ledge.rise")
        self.ledge_ends = c.nums(k + "ledge.ends")
        self.crease, self.depth = Curve(c.pts(k + "scallop.crease"), 40), Curve(c.pts(k + "scallop.depth"), 40)
        self.soft_top, self.wall = c.n(k + "scallop.soft"), c.n(k + "scallop.wall")
        ear = np.array(c.pts(k + "scallop.ear"), float)
        u = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(ear, axis=0), axis=1))])
        q = np.arange(0, u[-1], 8.0)
        self.ear = np.c_[Curve(np.c_[u, ear[:, 0]], 12)(q), Curve(np.c_[u, ear[:, 1]], 12)(q)]
        self.hollow_depth, self.hollow_wall = c.n(k + "hollow.depth"), c.n(k + "hollow.wall")
        flat = round_corners([(*p[:2], self.hollow_wall) for p in c.pts(k + "hollow.outline")], 14)
        P = Ahead(body.noseBumper, c.n("projections.noseFrom"), -1).lift(flat)
        self.outline = np.stack(body.ring.chart(P)[:2], 1)
        step, wide = c.n(k + "grid"), 4 * c.n(k + "grid")
        s, h = [self.ledge_ends[0], self.ledge_ends[3]], c.nums(k + "heights")
        t = body.along(s[0], max(s[1], self.ear[:, 0].max()))
        side = Relief((t[0] - wide, h[0]), (t[1] + wide, h[1]), step, self.side)
        front = Relief(self.outline.min(0) - wide, self.outline.max(0) + wide, step, self.hollow)
        self.reliefs = {"nose": side, "cabin": side, "noseBumper": front}

    def of(self, part):
        return self.reliefs.get(part)

    def side(self, t, v):
        """The sill's ledge and the door's hollow with the ear round the air intake."""
        s = self.b.ring.point(t, v, self.b.skin["side"](t, v)[0])[:, 0]
        a, b, c, d = self.ledge_ends
        out = self.ledge_out * smoothstep((self.ledge_line(s) + self.ledge_rise / 2 - v) / self.ledge_rise) * smoothstep((s - a) / (b - a)) * (1 - smoothstep((s - c) / (d - c)))
        q = np.c_[s, v]
        over = inside(np.vstack([self.ear, [[self.ear[-1, 0], self.b.high], [self.ear[0, 0], self.b.high]]]), q)          # above the sill, ahead of the ear
        return out - np.where(over, self.depth(s) * smoothstep((self.crease(s) - v) / self.soft_top) * smoothstep(distance(self.ear, q, closed=False) / self.wall), 0)

    def hollow(self, t, v):
        q = np.c_[t, v]
        return np.where(inside(self.outline, q), -self.hollow_depth * smoothstep(distance(self.outline, q) / self.hollow_wall), 0)


class Shell:
    """Every painted panel and pane, cut from the body along the outlines of the settings."""
    BODY = Body

    def __init__(self, cfg, mesher, scene):
        self.c, self.m, self.sc = cfg, mesher, scene
        self.b = b = self.BODY(cfg)
        n = lambda k: cfg.n("projections." + k)
        self.nose, self.chin, self.flank, self.rump = (Round(b, k) for k in ("nose", "noseBumper", "cabin", "tailBumper"))
        self.side, self.side_nose = Flank(b.cabin, n("sideFrom")), Flank(b.nose, n("sideFrom"))
        self.top, self.bonnet = Above(b.cabin, n("roofFrom")), Above(b.hood_d, n("bonnetFrom"))
        self.front, self.rear, self.tail = Ahead(b.noseBumper, n("noseFrom"), -1), Ahead(b.tailBumper, n("bumperFrom"), 1), Ahead(b.cabin, n("tailFrom"), 1)
        s, h, r = cfg.nums("projections.hatch")
        self.hatch = Over(b.cabin, "hatch", (s, h), r)
        self.step, self.loops = mesher.border, {}
        self.o = lambda k: cfg.pts("outlines." + k)

    # helpers -----------------------------------------------------------------
    def line(self, key):
        """A traced line, evened out, as closely spaced points that keep its two ends."""
        p = np.array(self.o(key), float)
        t = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
        soft = self.c.n("outlines.archSoft" if key.endswith("Arch") else "outlines.soft")
        q = np.linspace(0, t[-1], max(2, int(round(t[-1] / self.m.corner))) + 1)
        P = np.stack([Curve(np.c_[t, p[:, i]], soft)(q) for i in range(p.shape[1])], 1)
        P[0], P[-1] = p[0], p[-1]
        return P

    def even(self, pts, closed=False):
        return spaced(round_corners(pts, self.m.corner, closed), self.step, closed)

    def opening(self, key, proj):
        return proj.lift(self.even(self.c.pts("openings." + key), True))

    @staticmethod
    def chain(*parts):
        """Lines laid end to end."""
        return clean(np.vstack(parts), 4)

    @staticmethod
    def mirror_loop(P):
        """Close a half outline that starts and ends on the centre line."""
        return clean(np.vstack([P, P[::-1] * np.array([1, -1, 1.0])]))

    def wing_edge(self, key):
        """A line seen from above, on the wings."""
        p = self.line(key)
        return np.c_[p, self.b.skin_top(p[:, 0], p[:, 1])]

    def belt(self, a, b):
        """The lower edge of the side windows between two s."""
        p = self.line("belt")
        ends = [[x, *(np.interp(x, p[:, 0], p[:, i]) for i in (1, 2))] for x in (a, b)]
        return np.vstack([ends[:1], p[(p[:, 0] > a + 3) & (p[:, 0] < b - 3)], ends[1:]])

    def tail_line(self, key, proj):
        return proj.lift(self.line(key))

    def seam(self):
        """The unseen joint between roof and sides."""
        return self.top.lift(self.line("roofJoint"))

    def on_seam(self, P):
        p = np.array(self.o("roofJoint"))
        return (np.abs(np.abs(P[:, 1]) - np.interp(P[:, 0], p[:, 0], p[:, 1])) < 0.5) & (P[:, 0] > p[0, 0] - 1) & (P[:, 0] < p[-1, 0] + 1)

    # outlines ----------------------------------------------------------------
    def bonnet_loop(self):
        return self.mirror_loop(self.chain(*(self.bonnet.lift(p) for p in (self.line("bonnetFront"), self.line("bonnetLamp"), self.line("bonnetSide"), self.line("bonnetRear")[::-1]))))

    def lamp_loop(self):
        top = self.bonnet.lift(self.line("bonnetLamp"))
        return self.nose.snap(self.chain(top, self.line("lampRear"), self.line("lampLow"), self.line("lampInner")[::-1]))

    def wing_loop(self):
        arch, lift = self.line("frontArch"), self.side_nose.lift
        top = float(self.o("bumperJoint")[-1][2])
        arch = arch[~((arch[:, 0] < 0) & (arch[:, 1] < top))]
        door = self.line("doorFront")
        return self.chain(self.nose.snap(self.line("lampRear"))[::-1], self.wing_edge("bonnetSide"), lift(door), lift(self.even([tuple(door[-1]), tuple(self.o("sillLow")[0])])), lift(self.line("wingLow")[::-1]), lift(arch[::-1]), self.nose.snap(self.line("bumperJoint"))[::-1])

    def chin_loop(self):
        """The painted front bumper."""
        arch, top, low = self.line("frontArch"), float(self.o("bumperJoint")[-1][2]), self.o("frontArch")[0][1]
        arch = arch[(arch[:, 0] < 0) & (arch[:, 1] < top)]
        front = self.bonnet.lift(self.line("bonnetFront"))
        t = self.chin.flat(Flank(self.b.noseBumper, self.side.start).lift(arch[:1]))[0, 0]
        hem = self.chin.lift(np.c_[np.linspace(t, 0, 60), np.interp(np.linspace(t, 0, 60), [0, t], [self.o("chinLow")[0][1], low])])
        return self.mirror_loop(self.chin.snap(self.chain(front, self.line("lampInner"), self.line("lampLow")[::-1], self.line("bumperJoint"),
                                                          Flank(self.b.noseBumper, self.side.start).lift(arch[::-1]), hem)))

    def door_loop(self):
        front, rear = self.line("doorFront"), self.line("doorRear")
        return self.chain(self.side.lift(front), self.side.lift(self.line("doorLow")), self.side.lift(rear), self.flank.snap(self.belt(front[0, 0], rear[-1, 0])[::-1]))

    def window_loop(self):
        return self.flank.snap(self.chain(self.line("windowTop"), self.line("belt")[::-1]))

    def side_joint(self):
        """The joint from the door's rear edge to the wheel arch: s,h, and where it cuts those two lines."""
        p, door, arch = self.line("sideJoint"), self.line("doorRear"), self.line("rearArch")
        i = int(np.argmin(np.abs(door[:, 1] - p[0, 1])))
        arch = arch[arch[:, 0] < self.c.n("dimensions.wheelbase")]
        j = int(np.argmin(np.abs(arch[:, 1] - p[-1, 1])))
        return p, i, j

    def side_loop(self):
        """Pillar, roof side and haunch in one piece."""
        lift, snap = self.side.lift, self.flank.snap
        door, rear, belt = self.line("doorFront"), self.line("doorRear"), self.o("belt")
        joint, i, j = self.side_joint()
        foot = self.wing_edge("bonnetSide")[-1:]
        return self.chain(foot, lift(door[:1]), snap(self.line("windowTop")), snap(self.belt(rear[-1, 0], belt[-1][0])[::-1]), lift(rear[i:][::-1]), lift(joint), lift(self.line("rearArch")[j:]), lift(self.line("quarterLow")), snap(self.line("tailJoint")[::-1]),
                          self.tail_line("lampOuter", self.tail)[::-1], self.hatch_edge()[::-1], self.seam()[::-1], self.top.lift(self.line("screenSide")[::-1]))

    def sill_loop(self):
        """Sill and the piece ahead of the rear wheel, with the ear round the air intake."""
        joint, i, j = self.side_joint()
        return self.side.lift(self.chain(self.line("doorLow"), self.line("doorRear")[:i + 1], joint, self.line("rearArch")[:j + 1][::-1], self.line("sillLow")[::-1]))

    def ear_lines(self):
        """Mesh lines round the ear and along the sill's ledge."""
        out = []
        for d in self.c.nums("mesh.earLines"):
            p = self.b.pressed.ear
            t = np.gradient(p, axis=0)
            q = p + np.c_[-t[:, 1], t[:, 0]] / np.linalg.norm(t, axis=1, keepdims=True) * d
            out.append(self.flank.flat(self.side.lift(clean(q[distance(p, q, closed=False) > abs(d) * 0.98], 6, False))))
        return out

    def ledge_lines(self):
        """Mesh lines on the wing where the sill's ledge begins."""
        s = np.arange(self.b.pressed.ledge_ends[0], self.o("sillLow")[0][0], 30.0)
        return [self.nose.flat(self.side_nose.lift(np.c_[s, self.b.pressed.ledge_line(s) + d])) for d in self.c.nums("mesh.ledgeLines")]

    def free(self, P):
        """Edges with no neighbour, which need no dark strip behind them: wheel arches and everything's lower edge."""
        side = np.vstack([self.line(k) for k in ("frontArch", "wingLow", "sillLow", "rearArch", "quarterLow")])
        low = np.where(P[:, 0] < 0, self.o("frontArch")[0][1], self.o("tailJoint")[-1][2])
        bumper = ((P[:, 0] < self.o("frontArch")[0][0] + 1) | (P[:, 0] > self.o("tailJoint")[-1][0] - 1)) & (P[:, 2] < low + 3)
        return (nearest(side, P[:, [0, 2]]) < self.m.corner * 0.6) | bumper

    def hatch_edge(self):
        """The hatch's shut line on the left, from the roof to the tail lamp."""
        side = self.flank.snap(self.top.lift(self.line("hatchSide")))
        return self.chain(side, self.tail_line("hatchCorner", self.tail))

    def roof_loop(self):
        return self.mirror_loop(self.chain(self.top.lift(self.line("screenTop")), self.seam(), self.top.lift(self.line("hatchFront")[::-1])))

    def hatch_loop(self):
        return self.mirror_loop(self.chain(self.top.lift(self.line("hatchFront")), self.hatch_edge(), self.tail_line("lampTop", self.tail)[::-1], self.tail_line("bumperTop", self.tail)[::-1]))

    def tail_lamp_loop(self):
        return self.chain(*(self.tail_line(k, self.tail) for k in ("lampTop", "lampOuter", "tailLampLow")))

    def rump_loop(self):
        """The painted rear bumper, with a cut round the tailpipe on the car's left."""
        joint = self.rump.snap(self.line("tailJoint"))
        end, low = self.b.plan.end, np.array(self.o("tailLow"), float)
        t0 = self.rump.flat(joint[-1:])[0, 0]
        t = np.r_[t0, self.rump.flat(self.rear.lift(low[:-1]))[:, 0], end]
        h = np.r_[joint[-1, 2], low[:, 1]]
        q = np.linspace(t0, end, 61)
        self.hem = np.c_[q, np.interp(q, t, h)]                                    # t,h of the lower edge without the cut
        cut = self.rump.flat(self.rear.lift(self.even(self.c.pts("openings.exhaust"))))
        plain, cut = self.hem, np.vstack([self.hem[q < cut[0, 0]], cut, self.hem[q > cut[-1, 0]]])
        half = self.chain(self.rump.snap(self.chain(self.tail_line("bumperTop", self.rear), self.tail_line("tailLampLow", self.rear)[::-1])), joint)
        return clean(np.vstack([half, self.rump.lift(cut), self.rump.lift(plain)[::-1] * [1, -1, 1], half[::-1] * [1, -1, 1]]), 3)

    def screen_loop(self):
        return self.mirror_loop(self.chain(*(self.top.lift(self.line(k)) for k in ("screenLow", "screenSide")), self.top.lift(self.line("screenTop")[::-1])))

    # build -------------------------------------------------------------------
    @staticmethod
    def inset(flat, d):
        """A closed flat outline drawn d further in (out if negative); what would cross over itself at the corners is left out."""
        p = spaced(flat, max(2.0, abs(d) / 4), True)
        t = np.roll(p, -1, 0) - np.roll(p, 1, 0)
        n = np.c_[-t[:, 1], t[:, 0]] / np.linalg.norm(t, axis=1, keepdims=True) * np.sign(area(p))
        q = p + n * d
        return clean(q[distance(p, q) > abs(d) * 0.985], 3)

    def smaller(self, proj, loop, d):
        return proj.lift(self.even(self.inset(proj.flat(loop), d), True))

    def within(self, proj, loop, d):
        """What a border of this width leaves open inside an outline on the body, flat."""
        return self.inset(proj.flat(loop), d)

    def level(self, proj, t0, t1):
        """Lines along the car at the heights of the settings, so that the mesh follows the body's bends and highlights stay clean."""
        t = np.arange(t0, t1, 45.0)
        return [np.c_[t, np.full(len(t), v)] for v in self.c.nums("mesh.sideLines")]

    def hollow_lines(self):
        """The walls of the hollows round the air ducts, on both sides."""
        rim, out = self.b.pressed.outline, []
        for d in self.c.nums("mesh.wallLines"):
            q = self.inset(rim, d) if d else spaced(rim, 12, True)
            q = np.vstack([q, q[:1]])
            out += [q, q * [-1, 1]]
        return out

    def panels(self):
        """The outlines of all panels, then what is made of them: name, projection, outline, holes, plain edges, mesh lines. First those that come in pairs."""
        L = self.loops = dict(bonnet=self.bonnet_loop(), lamp=self.lamp_loop(), wing=self.wing_loop(), chin=self.chin_loop(), door=self.door_loop(), window=self.window_loop(), side=self.side_loop(), sill=self.sill_loop(),
                              roof=self.roof_loop(), hatch=self.hatch_loop(), tail_lamp=self.tail_lamp_loop(), rump=self.rump_loop(), screen=self.screen_loop())
        flip = np.array([1.0, -1, 1])
        L["glass"] = self.mirror_loop(self.top.lift(self.line("hatchGlass")))
        L["mouth"], L["duct"] = self.opening("mouth", self.front), self.opening("duct", self.front)
        L["intake"], L["plate"] = self.opening("intake", self.side), self.opening("plate", self.rear)
        end = self.b.plan.end
        pairs = (("Wing", self.nose, L["wing"], (), None, self.level(self.nose, 600, 2300) + self.ledge_lines()), ("Door", self.flank, L["door"], (), None, self.level(self.flank, 2000, 3500)),
                 ("Side", self.flank, L["side"], (), self.on_seam, self.level(self.flank, 2100, end)), ("Sill", self.flank, L["sill"], (L["intake"],), None, self.ear_lines()))
        single = (("BumperFront", self.chin, L["chin"], (L["mouth"], L["duct"], L["duct"] * flip), None, self.hollow_lines()), ("BumperRear", self.rump, L["rump"], (L["plate"],), None, ()),
                  ("Bonnet", self.bonnet, L["bonnet"], (), None, ()), ("Roof", self.top, L["roof"], (), self.on_seam, ()), ("Hatch", self.hatch, L["hatch"], (L["glass"],), None, ()))
        return pairs, single

    def build(self):
        m, sc, dark = self.m, self.sc, Geo()
        for both, group in zip((True, False), self.panels()):
            for name, proj, loop, holes, plain, lines in group:
                fine = self.c.n("mesh.fineEdge") if name == "Sill" else self.c.n("mesh.bumperEdge") if name.startswith("Bumper") else None
                g, back = m.panel(proj, loop, holes, open_edge=plain, lines=lines, edge=fine), m.backing_strip(proj, loop, lambda P: self.free(P) | (plain(P) if plain else False))
                sc.smooth(name + ("_L" if both else ""), g, "paint", "Body")
                dark.merge(back)
                if both:
                    sc.smooth(name + "_R", g.mirrored(), "paint", "Body")
                    dark.merge(back.mirrored())
        sc.smooth("ShutLines", dark, "gapDark", "Body", quads=False)
        self.glazing()

    def side_panes(self, frame="sideFrame"):
        """The door's window and the quarter window: what the black frame leaves open, split by the pillar behind the door."""
        whole = self.within(self.flank, self.loops["window"], self.c.n("outlines." + frame))
        at, (low, high), lean = (self.c.nums("outlines.pillarB." + q) for q in ("at", "heights", "lean"))
        cut = [self.flank.flat(self.side.lift(np.array([(s, low), (s + x, high)]))) for s, x in zip(at, lean * 2)]
        out = []
        for (p, q), sign in zip(cut, (-1, 1)):
            n = np.array([-(q - p)[1], (q - p)[0]]) * -sign                       # points to the side of the line that stays
            d = (whole - p) @ n
            keep = []
            for i in range(len(whole)):
                j = (i + 1) % len(whole)
                if d[i] >= 0:
                    keep.append((*whole[i], 0))
                if (d[i] >= 0) != (d[j] >= 0):
                    keep.append((*(whole[i] + (whole[j] - whole[i]) * d[i] / (d[i] - d[j])), self.c.n("outlines.windowCorner")))
            out.append(self.flank.lift(self.even(keep, True)))
        return out

    def glazing(self):
        m, sc, L = self.m, self.sc, self.loops
        n = lambda k: self.c.n("outlines." + k)
        L["door_pane"], L["quarter_pane"] = self.side_panes()
        L["screen_pane"], L["hatch_pane"] = self.smaller(self.top, L["screen"], n("screenBorder")), self.smaller(self.top, L["glass"], n("hatchBorder"))
        sink, dark = n("paneSink"), Geo()
        for name, proj, outer, panes, mat, depth, both in (("SideFrame", self.flank, L["window"], ("door_pane", "quarter_pane"), "plastic", sink, True), ("Screen", self.top, L["screen"], ("screen_pane",), "gloss", 0.5, False),
                                                           ("HatchGlass", self.top, L["glass"], ("hatch_pane",), "gloss", 0.5, False)):
            parts = [(name, m.panel(proj, outer, [L[k] for k in panes], edge=90, rows=(), flange=10), mat, "Trim")]
            parts += [(name + "Pane" + str(i + 1), m.panel(proj, L[k], gap=0.6, flange=0, offset=-depth, edge=150, rows=()), "glass", "Glass") for i, k in enumerate(panes)]
            dark.merge(m.backing_strip(proj, outer))
            for tag, g, kind, col in parts:
                sc.smooth(tag + ("_L" if both else ""), g, kind, col)
                if both:
                    sc.smooth(tag + "_R", g.mirrored(), kind, col)
            if both:
                dark.merge(m.backing_strip(proj, outer).mirrored())
        sc.smooth("GlassGaps", dark, "gapDark", "Body", quads=False)
