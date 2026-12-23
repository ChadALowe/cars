"""Cabin of the Supra: a dashboard that wraps round the driver, bucket seats and two small seats behind them."""
import math
import numpy as np
from crxkit.interior import Interior as Shared, tube
from golfkit.mesher import grid_faces, round_corners, spaced
from golfkit.surface import Curve
from golfkit.trim import lathe


class Interior(Shared):
    spokes = (14, 166, 270)
    FACE, PANEL = "stack", "stack"                                                  # what the middle console's face and the panel behind the dials are made of
    SMALL = "gauge", "frontAmber"                                                   # and the small dials with their needles

    def floor_faces(self, c):
        """Up; backwards at the bulkhead and forwards at the tail."""
        return np.array([0.3 if c[0] < self.c.n("dimensions.wheelbase") / 2 else -0.3, 0, 1])

    def build(self):
        self.liner()
        self.door_cards()
        self.floor()
        self.seats()
        self.rear_seats()
        self.dash()
        self.stack()
        self.boost_gauge()
        self.fittings()
        self.wheel()

    def sills(self, d):
        """Panels only this car has: name, sheet, outline, holes, how far in, material, both sides."""
        L = self.sh.loops
        return (("Sill", self.sh.flank, L["sill"], (L["intake"],), d, "cabin", True),)

    def liner(self):
        """Inside faces of every panel and window frame."""
        m, sc, sh, d, L = self.m, self.sc, self.sh, self.k("liner"), self.sh.loops
        # the lining of pillars and roof lies over the edges of its neighbours, so that no paint shows between them
        pillars, roof = (proj.lift(sh.inset(proj.flat(L[k]), -self.k("linerOverlap"))) for proj, k in ((sh.flank, "side"), (sh.top, "roof")))
        for name, proj, loop, holes, deep, mat, both in (
                ("Door", sh.flank, L["door"], (), d, "cabin", True), ("Side", sh.flank, pillars, (), d + 2, "cabin", True), *self.sills(d), ("SideFrame", sh.flank, L["window"], (L["door_pane"], L["quarter_pane"]), 13, "cabin", True),
                ("Roof", sh.top, roof, (), d, "headliner", False), ("Hatch", sh.hatch, L["hatch"], (L["glass"],), d, "cabin", False),
                ("Screen", sh.top, L["screen"], (L["screen_pane"],), 8, "cabin", False), ("HatchGlass", sh.top, L["glass"], (L["hatch_pane"],), 8, "cabin", False)):
            g = m.panel(proj, loop, holes, gap=3, flange=0, offset=-deep, edge=130, rows=())
            for q in ((g, g.mirrored()) if both else (g,)):
                q.N = [-n for n in q.N]
                sc.smooth(name + "Liner" + (("_L" if q is g else "_R") if both else ""), q, mat, "Interior")

    def door_cards(self):
        """Stand proud of the doors' inside and roll over at the top, so that no paint shows below the glass."""
        belt = np.array(self.c.pts("outlines.belt"), float)
        shape = self.c.arr("interior.doorCard.shape")                                # height over the belt, distance in from the skin

        def card(name, ends, n):
            S, H = np.meshgrid(np.linspace(*ends, n), shape[:, 0], indexing="ij")
            H = H + np.interp(S, belt[:, 0], belt[:, 2])
            V = np.c_[S.ravel(), self.b.side(S.ravel(), H.ravel()) - np.tile(shape[:, 1], n), H.ravel()]
            for tag, q in (("_L", 1), ("_R", -1)):
                self.sc.sheet(name + tag, V * [1, q, 1], grid_faces(*S.shape), "cabin", "Interior", (0, -q, 0.2), 50)
            return S, V
        S, V = card("DoorCard", self.c.nums("interior.doorCard.ends"), 11)
        card("QuarterCard", self.c.nums("interior.doorCard.quarter"), 4)
        a, h, L, W, T = (self.k("armrest." + q) for q in ("s", "h", "length", "width", "height"))
        w = float(np.interp(a, S[:, 0], V[:, 1].reshape(S.shape).min(1)))
        for tag, q in (("_L", 1), ("_R", -1)):
            self.box("Armrest" + tag, (a, q * (w - W * 0.2), h), (L, W, T), "cabin")

    def rear_seats(self):
        c = {q: self.k("rearSeat." + q) for q in ("w", "width", "s", "h", "length", "thickness", "backS", "backH", "backHeight", "lean")}
        for tag, k in (("_L", 1), ("_R", -1)):
            self.box("RearCushion" + tag, (c["s"], c["w"] * k, c["h"]), (c["length"], c["width"], c["thickness"]), "seat", lean=-8, n=5)
            self.box("RearBack" + tag, (c["backS"], c["w"] * k, c["backH"]), (c["thickness"] * 0.7, c["width"], c["backHeight"]), "seat", lean=c["lean"], n=5)

    def dash(self):
        """The pad under the windscreen, and the hood round the driver's dials with its panel."""
        sec, w = self.c.arr("interior.dash.section"), np.linspace(-1, 1, 15) * self.k("dash.halfWidth")
        n = len(sec)
        # the section is that of the ends; in between the front edge follows the foot of the windscreen
        foot = self.sh.loops["screen"]
        foot = foot[np.argsort(np.abs(foot[:, 1]))][:, :2]
        low = lambda x: foot[np.abs(np.abs(foot[:, 1]) - abs(x)) < 30, 0].min()
        ahead = np.clip((sec[:, 0].max() - sec[:, 0]) / np.ptp(sec[:, 0]), 0, 1) ** 2
        G = np.array([[(s + (low(x) - low(w[0])) * k, x, h) for (s, h), k in zip(sec, ahead)] for x in w])
        P = self.within(G.reshape(-1, 3), self.k("dash.clear"))
        self.part("Dashboard", P, grid_faces(len(w), n, wrap_cols=True) + [tuple(range(n)), tuple(range(len(P) - n, len(P)))], "cabin", 30)
        # the hood: one outline "w,h" that opens towards the driver, its crown reaching furthest back
        rear = self.k("dash.rear")
        flat = np.array(spaced(round_corners(self.c.pts("interior.binnacle.outline"), 14, True), 34, True))
        c, reach, start, rim = flat.mean(0), self.k("binnacle.reach"), self.k("binnacle.from"), self.k("binnacle.rim")
        low, high = flat[:, 1].min(), flat[:, 1].max()
        out = rear + reach * np.clip((flat[:, 1] - low) / (high - low), 0, 1) ** 2
        shrink = lambda k: c + (flat - c) * k
        thin = lambda d: c + (flat - c) * (1 - d / np.linalg.norm(flat - c, axis=1, keepdims=True))
        rows = [np.c_[np.full(len(flat), start), shrink(0.86)], np.c_[start + (out - start) * 0.6, flat], np.c_[out - 6, flat], np.c_[out, thin(5)], np.c_[out - 3, thin(rim)], np.c_[np.full(len(flat), rear), thin(rim + 2)]]
        G = np.array(rows)
        mid = np.array([(start + rear) / 2, *c])
        self.part("Binnacle", G.reshape(-1, 3), grid_faces(len(G), len(flat), wrap_cols=True) + [tuple(range(len(flat)))], "cabin", 34)
        self.sc.sheet("DialPanel", G[-1], [tuple(range(len(flat)))], self.PANEL, "Interior", (1, 0, 0))
        self.dial_rims()
        self.ring("BigDial", [(self.k("binnacle.w") + x * self.k("binnacle.dialGap"), 0) for x in (1, -1)], self.k("binnacle.dialRadius"))
        small, bw, y = self.k("binnacle.smallRadius"), self.k("binnacle.w"), self.k("dash.top") + self.k("binnacle.height") / 2 - self.k("binnacle.dialDrop")
        for i, (dw, dh) in enumerate(self.c.pts("interior.binnacle.small")):
            put = self.t.frame_at(np.array([rear + 1, bw + dw, y + dh]), np.array([1.0, 0, 0]), (0, -1, 0))
            V, F = lathe([(0, 1), (small, 1), (small, -4)], 22)
            self.sc.sheet(f"SmallGauge{i}", put(V), F, self.SMALL[0], "Interior", (1, 0, 0), 30)
            t = math.radians(self.c.nums("interior.binnacle.needles")[i])
            q = np.array([[-1, -3, 1.8], [1, -3, 1.8], [0.5, small * 0.8, 1.8], [-0.5, small * 0.8, 1.8]])
            q[:, :2] = q[:, :2] @ np.array([[math.cos(t), -math.sin(t)], [math.sin(t), math.cos(t)]])
            self.sc.sheet(f"SmallNeedle{i}", put(q), [(0, 1, 2, 3)], self.SMALL[1], "Interior", (1, 0, 0))
        self.ring("SmallDial", [(bw + dw, dh) for dw, dh in self.c.pts("interior.binnacle.small")], small)
        for i, (s, a, b, h0, h1) in enumerate([[float(v) for v in el.text.split()] for el in self.c.children("interior.dash.panels")]):
            put = self.t.frame_at(np.array([s, (a + b) / 2, (h0 + h1) / 2]), np.array([1.0, 0, 0]), (0, -1, 0))
            self.t.slab(f"DashPanel{i}", (b - a, h1 - h0, 7), put, "gauge", "Interior", 9, 2)

    def ring(self, name, spots, r):
        """Bright rims round dials of radius r, at "spots": w, and height over the middle of the dials."""
        rear, y = self.k("dash.rear") + self.k("binnacle.dialOut"), self.k("dash.top") + self.k("binnacle.height") / 2 - self.k("binnacle.dialDrop")
        for i, (w, dh) in enumerate(spots):
            put = self.t.frame_at(np.array([rear, w, y + dh]), np.array([1.0, 0, 0]), (0, -1, 0))
            V, F = lathe([(r + 0.5, 0.5), (r + 1.8, 4), (r + 3.6, 4), (r + 5, 0), (r + 5, -4)], 36)
            self.sc.sheet(f"{name}Ring{i}", put(V), F, "chrome", "Interior", (1, 0, 0), 50)

    def pad(self, hub):
        """A broad pad, wide at the top between the upper spokes, with an oval badge."""
        p = np.array(spaced(round_corners(self.c.pts("interior.steering.pad"), 5, True), 16, True))
        c, n = p.mean(0), len(p)
        rows = [np.c_[c + (p - c) * k, np.full(n, z)] for k, z in ((0.8, -44), (0.96, -30), (1.0, -14), (0.965, -4), (0.86, 3), (0.45, 7))]
        V = np.vstack(rows)
        out = [(V, grid_faces(len(rows), n, wrap_cols=True) + [tuple(range(n)), tuple(range(len(V) - n, len(V)))], "cabin")]
        a, b = self.c.nums("interior.steering.badge")
        q = np.linspace(0, 2 * np.pi, 24, endpoint=False)
        at = lambda k, z: np.c_[c[0] + a * k * np.cos(q), c[1] + b * k * np.sin(q), np.full(24, z)]
        return out + [(np.vstack([at(1, 5), at(1, 9), at(0.8, 9.6)]), grid_faces(3, 24, wrap_cols=True) + [tuple(range(48, 72))], "steel")]

    def stack(self):
        """The middle console's face, turned to the driver, between the ridge on the passenger's side and the hood."""
        ridge, edge = (np.array(self.c.pts("interior.stack." + k), float) for k in ("ridge", "edge"))
        t = np.linspace(0, len(edge) - 1, 13)
        at = lambda p: np.stack([Curve(np.c_[np.arange(len(p)), p[:, i]], 0.5, 0.05)(t) for i in range(3)], 1)
        A, B = at(ridge), at(edge)
        G = A[:, None] * (1 - (u := np.linspace(0, 1, 5)[None, :, None])) + B[:, None] * u
        self.sc.sheet("Stack", G.reshape(-1, 3), grid_faces(13, 5), self.FACE, "Interior", (1, 0.2, 0.5), 40)
        V, F = tube(ridge, self.k("stack.radius"), bend=60.0, sides=12)
        self.part("StackRidge", V, F, "cabin", 60)

        def place(i, j):
            """A frame on the face: i of the way across from the passenger's side, j of the way down."""
            k = np.interp(j, np.linspace(0, 1, 13), np.arange(13))
            a, b = int(min(k, 11)), k - int(min(k, 11))
            p = [(q[a] * (1 - b) + q[a + 1] * b) for q in (A, B)]
            across, down = p[1] - p[0], (A[a + 1] + B[a + 1]) - (A[a] + B[a])
            n = np.cross(across, down)
            n *= np.sign(n[0]) / np.linalg.norm(n)
            return self.t.frame_at(p[0] * (1 - i) + p[1] * i, n, -across), n
        for i, el in enumerate(self.c.children("interior.stack.parts")):
            x, y, w, h, deep, corner = (float(v) for v in el.text.split())
            put, n = place(x, y)
            self.t.slab(f"StackPart{i}", (w, h, deep), put, el.get("material"), "Interior", corner, 1.5)
        a, b, r = self.c.pts("interior.handbrake.line")[0], self.c.pts("interior.handbrake.line")[1], self.k("handbrake.radius")
        V, F = tube([a, b], r, sides=12)
        self.part("Handbrake", V, F, "rubber", 60)

    def boost_gauge(self):
        """A round extra gauge at the foot of the windscreen pillar, turned to the driver; the game draws its scale and needle."""
        C, eye = (np.array([self.k(f"{g}.{q}") for q in ("s", "w", "h")]) for g in ("boostGauge", "eye"))
        r, depth = self.k("boostGauge.radius"), self.k("boostGauge.depth")
        n = (eye - C) / np.linalg.norm(eye - C)
        put = self.t.frame_at(C, n, (0, -1, 0))
        V, F = lathe([(0, 0), (r, 0), (r + 1, 4), (r + 4, 4), (r + 5, 1), (r + 5, -depth * 0.6), (r * 0.7, -depth), (0, -depth)], 26)
        self.sc.sheet("BoostGauge", put(V), F, "gauge", "Interior", lambda c: c - C + n * (depth * 0.3 if np.dot(c - C, n) < -3 else 60), 30)
