"""The Integra's body: smooth sheets through traced lines like the Supra's, with this car's own creases, bumpers and panels."""
from functools import cached_property
import numpy as np
from golfkit.mesher import Geo, area, clean, distance, grid_faces, inside, nearest, spaced
from golfkit.surface import Curve, normals, smoothstep
from suprakit import body as supra
from suprakit.surface import Ahead, Flank, Relief, fillet


class Body(supra.Body):
    RIM = ("bonnetLamp", "bonnetSide")

    def lip(self):
        """The tail's edge is not raised."""

    def beside_hatch(self):
        """The rear pillar keeps an edge along the glass."""

    def canopy(self, s, w):
        return self.calm(s, w)

    def _cabin(self, t, v, rho, P, sight=None):
        (a, na), (b, nb) = self._skin_d("cabin", t, v, rho, sight), self._canopy_d(P)
        return fillet(a, b, (na * nb).sum(1), self.edge(P[:, 0]))

    def pressings(self):
        return Pressings(self.c, self)

    @cached_property
    def turn(self):
        return Curve(self.c.pts("surface.bonnet.fold.share"), 40)

    def fold(self, s, w):
        """A ridge at the front that turns into a hollow line towards the windscreen."""
        z, zs, zw = super().fold(s, w)
        return z * self.turn(s), zs, zw * self.turn(s)

    @cached_property
    def foot(self):
        """Where the wing runs up into the windscreen pillar: a line (t,v) from the bonnet's rear corner to the top of the door's front edge."""
        corner = np.array(self.c.pts("outlines.bonnetSide")[-1:], float)
        door = Flank(self.cabin, self.c.n("projections.sideFrom")).lift(np.array(self.c.pts("outlines.doorFront")[:1], float))
        ends = np.stack(self.ring.chart(np.vstack([np.c_[corner, self.canopy(*corner.T)[0]], door]))[:2], 1)
        return ends[0] + (ends[1] - ends[0]) * np.linspace(0, 1, 24)[:, None]

    def joined(self):
        """The wing also has to run into the pillar's foot."""
        d = self.foot[-1] - self.foot[0]
        across = np.array([-d[1], d[0]]) / np.linalg.norm(d)
        q = np.vstack([self.foot + across * x for x in self.c.nums("surface.front.footBeside")])
        return np.vstack([super().joined(), np.stack(self.ring.chart(self.ring_lift(*q.T, "cabin")), 1)])


class Step:
    """The upper edge of a bumper's lip: a groove above it, then the lip standing out."""

    def __init__(self, cfg, key, body):
        n = lambda k: cfg.n(f"pressings.{key}.{k}")
        self.body, self.out, self.rise = body, n("out"), n("rise")
        self.groove, self.above, self.soft = n("groove"), n("above"), n("soft")
        self.line = self.even(np.stack(body.ring.chart(np.array(cfg.pts(f"pressings.{key}.line"), float))[:2], 1), n("smooth"))
        middle = 0 if self.line[0, 0] < 1000 else -1                                  # which end lies in the car's middle
        self.line[middle, 0] = mid = 0 if middle == 0 else body.plan.end
        other = self.line[::-1] * [-1, 1] + [2 * mid, 0]
        self.whole = np.vstack([other, self.line[1:]] if middle == 0 else [self.line, other[1:]])
        deep = [[self.whole[-1, 0], -2000.0], [self.whole[0, 0], -2000.0]]
        self.under = np.vstack([self.whole, deep])
        self.begin = body.ring.chart(np.array(cfg.pts(f"pressings.{key}.grooveFrom"), float))[0]

    @staticmethod
    def even(q, smooth):
        """A line that may bend sharply: evenly spaced points, softened along its length, running on straight at its ends."""
        ends = [q[:1] + (q[:1] - q[1:2]) * 0.001, q, q[-1:] + (q[-1:] - q[-2:-1]) * 0.001]
        q = np.vstack(ends)
        u = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
        x, y = (np.interp(np.arange(0, u[-1] + 1, 1.0), u, k) for k in q.T)
        pick = np.linspace(0, len(x) - 1, int(len(x) / 5) + 1)
        return np.stack([Curve(np.c_[np.arange(len(k)), k], smooth)(pick) for k in (x, y)], 1)

    def __call__(self, t, v):
        q = np.c_[t, v]
        below = distance(self.whole, q, closed=False) * np.where(inside(self.under, q), 1, -1)
        cut = self.groove * smoothstep((t - self.begin[0]) / (self.begin[1] - self.begin[0]))
        return (cut + self.out) * smoothstep(below / self.rise + 0.5) - cut * smoothstep((below + self.above) / self.soft)

    def beside(self, d):
        """Its line (t,v) on both sides of the car, drawn d higher."""
        g = np.gradient(self.whole, axis=0)
        q = self.whole + np.c_[-g[:, 1], g[:, 0]] / np.linalg.norm(g, axis=1, keepdims=True) * d
        half = len(q) // 2
        keep = distance(self.whole, q, closed=False) > abs(d) * 0.985
        return np.vstack([q[:half][keep[:half]][::-3][::-1], q[half:half + 1], q[half + 1:][keep[half + 1:]][2::3]])


class Pressings:
    """The crease along the foot of the doors, the hollow in the front bumper, and the lips of both bumpers: distances outwards over (t, v)."""

    def __init__(self, cfg, body):
        c, k = cfg, "pressings."
        self.b, self.end = body, body.plan.end
        self.sill, self.sill_in, self.sill_rise = Curve(c.pts(k + "sill.line"), 40), c.n(k + "sill.in"), c.n(k + "sill.rise")
        self.sill_back, self.sill_low = c.n(k + "sill.back"), c.n(k + "sill.low")
        self.front, self.rear = Step(c, "frontLip", body), Step(c, "rearLip", body)
        self.depth = c.n(k + "hollow.depth")
        sight = Ahead(body.noseBumper, c.n("projections.noseFrom"), -1)
        self.rim, self.floor = (self.ring(sight, c.pts(k + "hollow." + q)) for q in ("rim", "floor"))
        self.edge_out, self.edge_in = c.nums(k + "hollow.edge")
        self.edge_low, self.edge_high = c.nums(k + "hollow.edgeHeights")
        step, (low, high) = c.n(k + "grid"), c.nums(k + "heights")
        a, b = body.along(*c.nums(k + "sill.ends"))
        side = Relief((a, low), (b, high), step, self.side)
        nose = Relief((-20, low), (body.along(c.n(k + "noseTo"))[0], high), step, self.nose)
        tail = Relief((body.along(c.n(k + "tailFrom"))[0], low), (self.end + 20, high), step, self.tail)
        self.reliefs = {"nose": side, "cabin": side, "noseBumper": nose, "tailBumper": tail}

    def ring(self, sight, half):
        """An outline "w,h" from above to below the centre of the hollow, laid on the bumper: t,v of its left half."""
        P = np.stack(self.b.ring.chart(sight.lift(spaced(np.array([p[:2] for p in half], float), 18)))[:2], 1)
        q = np.c_[Curve(np.c_[np.arange(len(P)), P[:, 0]], 1.5, 0.1)(np.arange(len(P))), Curve(np.c_[np.arange(len(P)), P[:, 1]], 1.5, 0.1)(np.arange(len(P)))]
        q[0], q[-1] = (0, P[0, 1]), (0, P[-1, 1])
        return q

    @staticmethod
    def closed(half):
        return clean(np.vstack([half, half[::-1] * [-1, 1]]))

    def beside_rim(self, more=0):
        """The line where bumper and hollow meet: outside the hollow's rim above, where it is sharp, and inside below, where it is round.

        `more`: this much further out above, where the two do not touch. Also says for which points that holds.
        """
        d = np.gradient(self.rim, axis=0)
        n = np.c_[-d[:, 1], d[:, 0]] / np.linalg.norm(d, axis=1, keepdims=True)
        up = smoothstep((self.rim[:, 1] - self.edge_low) / (self.edge_high - self.edge_low))
        apart = smoothstep((self.rim[:, 1] - self.edge_low) / 20 + 1)
        q = self.rim + n * (-self.edge_in + (self.edge_out + self.edge_in) * up + more * apart)[:, None]
        q[[0, -1], 0] = 0
        return q, apart

    def of(self, part):
        return self.reliefs.get(part)

    def side(self, t, v):
        """Below the crease the doors' foot steps inwards and comes back towards the skirt."""
        s = self.b.ring.point(t, v, self.b.skin["side"](t, v)[0])[:, 0]
        below = self.sill(s) - v
        back = np.clip((below - self.sill_rise) / (self.sill(s) - self.sill_rise - self.sill_low), 0, 1)
        return -self.sill_in * smoothstep(below / self.sill_rise + 0.5) * (1 - self.sill_back * back)

    def nose(self, t, v):
        q = np.c_[np.abs(t), v]
        rim, floor = self.closed(self.rim), self.closed(self.floor)
        a, b = distance(rim, q), distance(floor, q)
        x = np.where(inside(floor, q), 1, a / np.maximum(a + b, 1e-6))
        return self.front(t, v) - np.where(inside(rim, q), self.depth * (1 - (1 - x) ** 2), 0)

    def tail(self, t, v):
        """The lip of the rear bumper. Its line is counted from the tail's middle, so that the groove fades in as at the front."""
        return self.rear(np.minimum(t, 2 * self.end - t), v)


class Shell(supra.Shell):
    BODY = Body

    def __init__(self, cfg, mesher, scene):
        super().__init__(cfg, mesher, scene)
        self.face = Ahead(self.b.nose, cfg.n("projections.noseFrom"), -1)

    # outlines ----------------------------------------------------------------
    def lamp_low(self):
        """The lamp's lower edge with its two scallops, from the wheel to the grille."""
        return self.face.lift(self.line("lampLow"))

    def lamp_loop(self):
        return self.nose.snap(self.chain(self.bonnet.lift(self.line("bonnetLamp")), self.line("lampRear"), self.lamp_low(), self.line("lampInner")[::-1]))

    def bonnet_loop(self):
        return self.mirror_loop(self.chain(*(self.bonnet.lift(self.line(k)) for k in ("bonnetFront", "bonnetLamp", "bonnetSide")), self.bonnet.lift(self.line("bonnetRear")[::-1])))

    def split(self, arch, joint):
        """A wheel arch cut in two where a joint, whose first point lies on it, meets it."""
        a = self.line(arch)
        i = int(np.argmin(np.hypot(*(a - np.array(self.o(joint)[0], float)[[0, -1]]).T)))
        return a[:i + 1], a[i:]

    def foot(self):
        """The unseen joint of wing and windscreen pillar."""
        return self.flank.lift(self.b.foot)

    def on_foot(self, P):
        return distance(self.b.foot, self.flank.flat(P), closed=False) < 1

    def wing_loop(self):
        lift = self.side_nose.lift
        return self.chain(self.nose.snap(self.line("lampRear"))[::-1], self.wing_edge("bonnetSide"), self.foot(), lift(self.line("doorFront")), lift(self.line("wingLow")), lift(self.split("frontArch", "joint")[1][::-1]), self.nose.snap(self.line("joint")))

    def chin_loop(self):
        """The painted front bumper: the grille's seam, the bonnet's edge beside it, the lamp, the wheel arch and the lip."""
        edge = self.line("bonnetFront")
        edge = self.bonnet.lift(edge[edge[:, 1] > self.o("seam")[-1][1] + 4])
        arch = Flank(self.b.noseBumper, self.side.start).lift(self.split("frontArch", "joint")[0][::-1])
        t = np.linspace(0, self.chin.flat(arch[-1:])[0, 0], 70)
        self.front_hem = self.chin.lift(np.c_[t, Curve(self.chin.flat(np.array(self.o("noseLow"), float)), 20)(t)])
        return self.mirror_loop(self.chin.snap(self.chain(self.line("seam"), edge, self.line("lampInner"), self.lamp_low()[::-1], self.line("joint")[::-1], arch, self.front_hem[::-1])))

    def deck_edge(self):
        """The hatch's shut line behind the glass: along the deck, round its corner and down to the lamp."""
        deck, down = self.flank.snap(self.line("hatchDeck")), self.tail_line("hatchLine", self.tail)
        return self.chain(deck[deck[:, 0] < down[0, 0] - self.m.corner], down)

    def side_loop(self):
        """Pillars, roof side and quarter in one piece."""
        lift, snap, belt, rear = self.side.lift, self.flank.snap, self.o("belt"), self.line("doorRear")
        return self.chain(self.foot(), snap(self.line("windowTop")), snap(self.belt(rear[0, 0], belt[-1][0])[::-1]), lift(rear), lift(self.line("quarterLow")),
                          lift(self.split("rearArch", "seamRear")[0]), lift(self.line("seamRear")), lift(self.line("tailLampFront")), self.deck_edge()[::-1],
                          self.top.lift(self.line("hatchSide")[::-1]), self.seam()[::-1], self.top.lift(self.line("screenSide")[::-1]))

    def door_loop(self):
        front, rear = self.line("doorFront"), self.line("doorRear")[::-1]
        return self.chain(self.side.lift(front), self.side.lift(self.line("doorLow")), self.side.lift(rear), self.flank.snap(self.belt(front[0, 0], rear[-1, 0])[::-1]))

    def side_panes(self):
        """The rear side window has a broader black border than the door's, and rounder corners."""
        door, quarter = super().side_panes()[0], super().side_panes("quarterFrame")[1]
        p, r = self.flank.flat(quarter), self.c.n("outlines.quarterCorner")
        c = spaced(self.inset(p, r), 1.0, True)
        c = c[((p[:, None] - c[None]) ** 2).sum(-1).argmin(1)]                                       # what a circle of this radius cannot reach is cut off
        d = np.linalg.norm(p - c, axis=1, keepdims=True)
        return [door, self.flank.lift(clean(c + (p - c) * np.minimum(1, r / d)))]

    def within(self, proj, loop, d):
        """The border's width counts along the glass, not in the flat picture of it: the glass leans in and bends."""
        p = spaced(proj.flat(loop), d / 4, True)
        t = np.roll(p, -1, 0) - np.roll(p, 1, 0)
        n = np.c_[-t[:, 1], t[:, 0]] * np.sign(area(p))
        P = proj.lift(p)
        x, y = (proj.lift(p + e) - P for e in ([1.0, 0], [0, 1.0]))                                  # how far one unit of the flat picture goes on the body
        xx, xy, yy = (x * x).sum(1), (x * y).sum(1), (y * y).sum(1)
        m = np.c_[yy * n[:, 0] - xy * n[:, 1], xx * n[:, 1] - xy * n[:, 0]]
        q = p + m * (d / np.sqrt(xx * m[:, 0] ** 2 + 2 * xy * m[:, 0] * m[:, 1] + yy * m[:, 1] ** 2))[:, None]
        Q = proj.lift(q)
        far = np.array([np.linalg.norm(P - c, axis=1).min() for c in Q])
        return clean(q[far > d * 0.97], 3)

    def glass_loop(self):
        """The rear window reaches to the roof and to the pillars."""
        return self.mirror_loop(self.chain(*(self.top.lift(self.line(k)) for k in ("hatchFront", "hatchSide", "glassRear"))))

    def hatch_loop(self):
        """What is painted of the hatch: the deck behind the glass and the panel between the lamps."""
        up = self.top.lift
        return self.mirror_loop(self.chain(up(self.line("glassRear")[::-1]), self.deck_edge(), self.tail_line("tailLampTop", self.tail), self.tail_line("hatchLow", self.tail)))

    def tail_lamp_low(self):
        """The tail lamp's lower edge with its two scallops, from the hatch to the tip on the side."""
        return self.chain(self.tail_line("tailLampLow", self.tail), self.side.lift(self.line("tailLampBack")))

    def tail_lamp_loop(self):
        return self.chain(self.side.lift(self.line("tailLampFront")), self.tail_line("tailLampTop", self.tail), self.tail_lamp_low())

    def rump_loop(self):
        """The painted rear bumper, with a cut round the tailpipe on the car's right."""
        side = Flank(self.b.tailBumper, self.side.start).lift
        arch = side(self.split("rearArch", "seamRear")[1])
        end, hem = self.b.plan.end, self.rump.flat(np.array(self.o("tailLow"), float))
        t = np.linspace(self.rump.flat(arch[-1:])[0, 0], end, 61)
        self.hem = np.c_[t, Curve(hem, 20)(t)]                                       # t,h of the lower edge without the cut
        cut = self.rump.flat(self.rear.lift(self.even(self.c.pts("openings.exhaust"))))
        cut = np.c_[2 * end - cut[:, 0], cut[:, 1]]                                  # drawn on the right, laid over to the left
        cut[[0, -1], 1] = np.interp(cut[[0, -1], 0], *self.hem.T)
        grip, edge = self.line("grip")[::-1], self.line("hatchLow")[::-1]
        self.grip = self.rump.snap(self.tail.lift(grip))                             # the hollow for a hand under the hatch
        half = self.rump.snap(self.chain(self.grip, self.tail.lift(edge[edge[:, 0] > grip[-1, 0] + 4]), self.tail_lamp_low(), side(self.line("seamRear")[::-1]), arch))
        plain, gap = self.rump.lift(self.hem), self.rump.lift(np.vstack([self.hem[t < cut[0, 0]], cut, self.hem[t > cut[-1, 0]]]))
        self.rear_hem = np.vstack([plain, gap])
        flip = np.array([1.0, -1, 1])
        return clean(np.vstack([half, plain, gap[::-1] * flip, half[::-1] * flip]), 3)

    def free(self, P):
        """Edges with no neighbour, which need no dark strip behind them: wheel arches, everything's lower edge, and the bonnet's edge over the grille."""
        side = np.vstack([self.line(k) for k in ("frontArch", "wingLow", "doorLow", "quarterLow", "rearArch")])
        edge = self.line("bonnetFront")
        grille = (P[:, 2] > self.o("seam")[0][2]) & (nearest(edge[edge[:, 1] < self.o("seam")[-1][1]], np.c_[P[:, 0], np.abs(P[:, 1])]) < self.m.corner * 0.6)
        return grille | (nearest(side, P[:, [0, 2]]) < self.m.corner * 0.6) | (nearest(np.vstack([self.front_hem, self.rear_hem]), np.c_[P[:, 0], np.abs(P[:, 1]), P[:, 2]]) < self.m.corner)

    # build -------------------------------------------------------------------
    def build(self):
        super().build()
        self.tub()

    def tub(self):
        """The hollow of the front bumper: its walls as a grid between rim and floor, and the floor with the openings."""
        press, proj, rows = self.b.pressed, self.chin, self.c.nums("mesh.hollowRows")
        a, apart = press.beside_rim(self.m.gap)
        b = self.stretch(press.floor, len(a))
        P = proj.lift(np.vstack([a + (b - a) * x for x in rows]))
        N = normals(proj.f, P)
        P[:len(a)] -= N[:len(a)] * (self.c.n("mesh.hollowTuck") * apart)[:, None]            # just behind the bumper's rolled edge
        g = Geo().add(P, N, grid_faces(len(rows), len(a)))
        floor = proj.lift(self.even(press.closed(press.floor), True))
        base = self.m.panel(proj, floor, (self.loops["mouth"], self.loops["fog"], self.loops["fog"] * [1, -1, 1]), rows=(), gap=0, open_edge=lambda P: nearest(floor, P) < 1)
        for part in (g, g.mirrored(), base):
            self.sc.smooth("BumperHollow", part, "paint", "Body")

    @staticmethod
    def stretch(line, n):
        """The same line with n evenly spaced points."""
        d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
        q = np.linspace(0, d[-1], n)
        return np.stack([np.interp(q, d, x) for x in line.T], 1)

    def along_step(self, step, t0, t1):
        """Lines beside the upper edge of a bumper's lip, across the car between two places on its sides."""
        return [q[(q[:, 0] > t0) & (q[:, 0] < t1)] for q in (step.beside(d) for d in self.c.nums("mesh.stepLines"))]

    def sill_lines(self, proj, s0, s1):
        s = np.arange(s0, s1, 40.0)
        side = self.side_nose if proj is self.nose else self.side
        return [proj.flat(side.lift(np.c_[s, self.b.pressed.sill(s) + d])) for d in self.c.nums("mesh.sillLines")]

    def crest_lines(self, t0, t1):
        """Lines (t,v) along the edge where the sides meet roof, glass and deck."""
        b, t = self.b, np.arange(t0, t1, 30.0)
        lo, hi = np.full(len(t), b.ring.b + 60.0), np.full(len(t), b.high)
        for _ in range(30):
            v = (lo + hi) / 2
            P = b.ring.point(t, v, b.skin_r("cabin", t, v)[0])
            over = P[:, 2] > b.canopy(P[:, 0], np.abs(P[:, 1]))[0]
            lo, hi = np.where(over, lo, v), np.where(over, v, hi)
        return [np.c_[t, lo + d] for d in self.c.nums("mesh.crestLines")]

    def round_rim(self, P):
        """The lower part of the front hollow's rim, where the bumper runs on into it."""
        return (P[:, 2] < self.b.pressed.edge_low) & (distance(self.b.pressed.closed(self.b.pressed.beside_rim()[0]), self.chin.flat(P)) < 1.5)

    def panels(self):
        L = self.loops = dict(bonnet=self.bonnet_loop(), lamp=self.lamp_loop(), wing=self.wing_loop(), chin=self.chin_loop(), door=self.door_loop(), window=self.window_loop(), side=self.side_loop(),
                              roof=self.roof_loop(), glass=self.glass_loop(), hatch=self.hatch_loop(), tail_lamp=self.tail_lamp_loop(), rump=self.rump_loop(), screen=self.screen_loop())
        L["mouth"], L["fog"], L["plate"] = self.opening("mouth", self.front), self.opening("fog", self.front), self.opening("plate", self.rear)
        L["handle"] = self.side.lift(self.even(self.c.pts("handle.outer"), True))
        press, end, flip = self.b.pressed, self.b.plan.end, np.array([1.0, -1, 1])
        door, arch = self.o("doorFront"), self.o("rearArch")[0][0]
        t0, t1 = self.b.along(self.o("frontArch")[0][0], self.o("rearArch")[-1][0])
        pairs = (("Wing", self.nose, L["wing"], (), self.on_foot, self.level(self.nose, 500, 2000) + self.sill_lines(self.nose, self.o("frontArch")[-1][0], door[-1][0])),
                 ("Door", self.flank, L["door"], (L["handle"],), None, self.level(self.flank, 1700, 3400) + self.sill_lines(self.flank, door[-1][0], self.o("doorRear")[0][0])),
                 ("Side", self.flank, L["side"], (), lambda P: self.on_seam(P) | self.on_foot(P), self.level(self.flank, 1900, end) + self.sill_lines(self.flank, self.o("quarterLow")[0][0], arch) + self.crest_lines(self.b.along(self.o("bonnetSide")[-1][0])[0], end)))
        deck = [self.flank.lift(q) for q in self.crest_lines(self.b.along(self.o("hatchDeck")[0][0])[0], end)]
        deck = [self.hatch.flat(np.vstack([P, P[::-1] * flip])) for P in deck]
        single = (("BumperFront", self.chin, L["chin"], (self.chin.lift(press.closed(press.beside_rim()[0])),), self.round_rim, self.along_step(press.front, -t0, t0)),
                  ("BumperRear", self.rump, L["rump"], (L["plate"],), None, self.along_step(press.rear, t1, 2 * end - t1)),
                  ("Bonnet", self.bonnet, L["bonnet"], (), None, ()), ("Roof", self.top, L["roof"], (), self.on_seam, ()), ("Hatch", self.hatch, L["hatch"], (), None, deck))
        return pairs, single
