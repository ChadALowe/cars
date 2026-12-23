"""Cabin of the CR-X: bucket seats, three-spoke wheel, extra gauges and a half roll cage where the rear seat was."""
import math
import numpy as np
from golfkit.interior import Interior as Shared, pillow
from golfkit.mesher import grid_faces, sweep
from golfkit.surface import Curve, normals
from golfkit.trim import lathe


def tube(points, radius, bend=0.0, sides=10, step=60.0):
    """Round bar along a line of 3D points; `bend` rounds off its corners."""
    p = np.asarray(points, float)
    t = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
    q = np.linspace(0, t[-1], max(2, int(t[-1] / step) + 1)) if bend else t
    C = np.stack([Curve(np.c_[t, p[:, i]], bend)(q) for i in range(3)], 1) if bend else p
    d = np.gradient(C, axis=0)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    side = np.cross(d, [1.0, 0, 0.01])
    side /= np.linalg.norm(side, axis=1, keepdims=True)
    other = np.cross(d, side)
    a = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    G = C[:, None] + radius * (side[:, None] * np.cos(a)[None, :, None] + other[:, None] * np.sin(a)[None, :, None])
    return G.reshape(-1, 3), grid_faces(len(C), sides, wrap_cols=True) + [tuple(range(sides)), tuple(range(len(C) * sides - sides, len(C) * sides))]


class Interior(Shared):
    spokes = (0, 180, 270)
    floor_faces = (0.3, 0, 1)                                 # up, and backwards at the bulkhead
    FLOOR = "cabin"                                           # what covers the floor

    def build(self):
        self.liner()
        self.floor()
        self.seats()
        self.dash()
        self.gauges()
        self.wheel()
        self.cage()

    def box(self, name, centre, size, mat, r=14, lean=0.0, n=9.0):
        """As in the Golf, with fewer faces: most of this sits behind tinted glass."""
        V, F = pillow(size[0], size[1], size[2], n, 10, 8)
        a = math.radians(lean)
        x, z = V[:, 0] * math.cos(a) + V[:, 2] * math.sin(a), -V[:, 0] * math.sin(a) + V[:, 2] * math.cos(a)
        return self.part(name, np.c_[x, V[:, 1], z] + np.asarray(centre, float), F, mat)

    def within(self, P, depth):
        """The same points, moved in where they come closer than `depth` to the body's surface."""
        P = np.array(P, float)
        for _ in range(8):
            P -= normals(self.b.cabin, P) * np.maximum(self.b.cabin(P) + depth, 0)[:, None]
        return P

    def liner(self):
        """Inside faces of every panel and window frame."""
        m, sc, sh, d, L = self.m, self.sc, self.sh, self.k("liner"), self.sh.loops
        for name, proj, loop, holes, deep, mat, both in (
                ("Door", sh.side, L["door"], (), d, "cabin", True), ("Frame", sh.side, L["frame"], (L["door_window"],), 12, "cabin", True),
                ("Quarter", sh.corner, L["quarter"], (), d, "cabin", True), ("QuarterFrame", sh.side, L["quarter_opening"], (L["quarter_window"],), 9, "cabin", True),
                ("Rail", sh.rail, L["rail"], (), d * 0.8, "headliner", True), ("Roof", sh.top, L["roof"], (), d, "headliner", False),
                ("Screen", sh.top, L["surround"], (L["screen_view"],), 7, "cabin", False), ("Hatch", sh.top, L["hatch"], (L["hatch_view"],), 7, "cabin", False),
                ("HatchRail", sh.hatch_wrap, L["hatch_rail"], (), d * 0.7, "cabin", False), ("Tail", sh.rear, L["tail_glass"], (L["tail_view"],), 9, "cabin", False),
                ("TailCorner", sh.rear, L["tail_corner"], (), 12, "cabin", True), ("Band", sh.corner, L["band"], (), 34, "cabin", True)):
            g = m.panel(proj, loop, holes, gap=3, flange=0, offset=-deep, edge=130, rows=())
            for q in ((g, g.mirrored()) if both else (g,)):
                q.N = [-n for n in q.N]
                sc.smooth(name + "Liner" + (("_L" if q is g else "_R") if both else ""), q, mat, "Interior")
        s0, s1 = self.c.pts("outlines.doorFront")[-3][0] + 30, self.c.pts("outlines.doorRear")[0][0] - 20
        # door cards, rolled over the top edge so no paint shows below the glass
        s, h = np.linspace(s0, s1, 9), np.array([310.0, 480, 640, 790, 852, 872, 868])
        S, H = np.meshgrid(s, h, indexing="ij")
        deep = self.k("doorCard") + np.interp(H.ravel(), [310, 520, 600, 852], [0, 0, 16, 20])
        deep = np.where(H.ravel() == 872, 34.0, np.where(H.ravel() == 868, 9.0, deep))
        V = np.c_[S.ravel(), self.b.side(S.ravel(), H.ravel()) - deep, H.ravel()]
        w = V[:, 1]
        for tag, q in (("_L", 1), ("_R", -1)):
            sc.sheet("DoorCard" + tag, V * [1, q, 1], grid_faces(9, 7), "cabin", "Interior", (0, -q, 0.2), 50)
            self.box("Armrest" + tag, (1180, q * float(w.min() - 10), 590), (400, 56, 54), "cabin")

    def floor(self):
        line, inset = self.c.arr("interior.floorLine"), self.k("floorInset")
        hc, R, narrow = self.c.n("wheelhouse.h"), self.c.n("wheelhouse.radius"), self.c.n("wheelhouse.rearInner")
        axle = self.c.n("dimensions.wheelbase")
        rows = []
        for (s0, h0), (s1, h1) in zip(line[:-1], line[1:]):
            for t in np.linspace(0, 1, max(2, int(abs(s1 - s0) / 90)), endpoint=False):
                rows.append((s0 + (s1 - s0) * t, h0 + (h1 - h0) * t))
        rows = np.array(rows + [tuple(line[-1])])
        w = self.b.side(rows[:, 0], rows[:, 1]) - inset
        cabin = rows[:, 0] > 600                                                                      # ahead of this the wings are the outside
        lo, hi = np.zeros(len(rows)), w.copy()
        for _ in range(30):                                                                           # round the corners at the tail as well
            mid = (lo + hi) / 2
            out = cabin & (self.b.cabin(np.c_[rows[:, 0], mid, rows[:, 1]]) > -inset)
            lo, hi = np.where(out, lo, mid), np.where(out, mid, hi)
        w = np.minimum(w, lo)
        beside = np.hypot(rows[:, 0] - axle, np.maximum(rows[:, 1] - hc, 0)) < R + 14
        w = np.where(beside, np.minimum(w, narrow), w)
        V = np.array([(s, k * x, h) for (s, h), x in zip(rows, w) for k in (-1, 1)])
        self.sc.sheet("CabinFloor", V, grid_faces(len(rows), 2), self.FLOOR, "Interior", self.floor_faces, 50)
        a, b, top, wd = (self.k("console." + k) for k in ("from", "to", "top", "width"))
        f = rows[:, 1].min()
        self.box("Console", ((a + b) / 2, 0, (f + top) / 2), (b - a, wd, top - f), "cabin")
        self.gear_lever(top)

    def gear_lever(self, top):
        """A bright ball over a rubber boot that stands on the console."""
        ks, kh, kr = (self.k("gearKnob." + q) for q in ("s", "h", "radius"))
        look = lambda c: c - [ks, 0, min(c[2], kh)]
        ball = [(kr * math.sin(x), kr * math.cos(x)) for x in np.linspace(0.02, 2.75, 9)]
        V, F = lathe(ball, 16)
        self.sc.sheet("GearKnob", np.c_[V[:, 0] + ks, V[:, 1], V[:, 2] + kh], F, "chrome", "Interior", look, 60)
        V, F = lathe([(7, -kr * 0.9), (7, top - kh + 40), (40, top - kh - 4)], 14)
        self.sc.sheet("GearLever", np.c_[V[:, 0] + ks, V[:, 1], V[:, 2] + kh], F, "rubber", "Interior", look, 60)

    def seats(self):
        c = {q: self.k("seatCushion." + q) for q in ("s", "w", "h", "length", "width", "thickness", "lean")}
        b = {q: self.k("seatBack." + q) for q in ("s", "h", "height", "width", "thickness", "lean")}
        bw, rise, shoulder = (self.k("bolster." + q) for q in ("width", "rise", "shoulder"))
        hw, hh = self.k("headPiece.width"), self.k("headPiece.height")
        a = math.radians(b["lean"])
        up, fwd = np.array([math.sin(a), 0, math.cos(a)]), np.array([-math.cos(a), 0, math.sin(a)])      # along the back, and out of it towards the driver
        e = math.radians(c["lean"])
        base_up = np.array([-math.sin(e) * -1, 0, math.cos(e)])
        for tag, k in (("_L", 1), ("_R", -1)):
            C, B = np.array([c["s"], c["w"] * k, c["h"]]), np.array([b["s"], c["w"] * k, b["h"]])
            box = lambda name, at, size, mat, lean, n=5: self.box(name + tag, at, size, mat, lean=lean, n=n)
            box("SeatCushion", C, (c["length"], c["width"], c["thickness"]), "seat", c["lean"])
            box("SeatInsert", C + base_up * 7, (c["length"] * 0.92, c["width"] * 0.5, c["thickness"]), "seatCheck", c["lean"], 6)
            box("SeatBack", B - up * 40, (b["thickness"], b["width"], b["height"] - 80), "seat", b["lean"])
            box("BackInsert", B + fwd * 7 - up * 60, (b["thickness"], b["width"] * 0.5, b["height"] - 190), "seatCheck", b["lean"], 6)
            box("HeadPiece", B + up * (b["height"] / 2 - 80 + self.k("headPiece.out")) + fwd * 4, (b["thickness"] * 0.8, hw, hh), "seat", b["lean"], 4)
            for j, x in enumerate((1, -1)):
                side = np.array([0, x * (c["width"] / 2 - bw * 0.35), 0])
                self.box(f"CushionBolster{j}{tag}", C + side + base_up * rise * 0.42, (c["length"] * 0.86, bw, c["thickness"] * 0.9), "seat", lean=c["lean"] + 2, n=4)
                side = np.array([0, x * (b["width"] / 2 - bw * 0.3), 0])
                self.box(f"BackBolster{j}{tag}", B + side + fwd * rise * 0.5 - up * 90, (b["thickness"] * 1.05, bw, b["height"] * 0.62), "seat", lean=b["lean"], n=4)
                side = np.array([0, x * (shoulder / 2 - bw * 0.55), 0])
                self.box(f"ShoulderBolster{j}{tag}", B + side + fwd * rise * 0.36 + up * 130, (b["thickness"] * 0.9, bw * 1.15, 180), "seat", lean=b["lean"], n=4)

    def dash(self):
        first = len(self.sc.objects)
        super().dash()
        me = self.sc.objects[first].data
        V = np.array([tuple(v.co) for v in me.vertices]) * 1000
        P = self.within(np.c_[V[:, 1] + self.sc.mid, V[:, 0], V[:, 2] + self.sc.drop], 16.0)          # its front corners follow the windscreen
        me.vertices.foreach_set("co", self.sc.world(P).ravel())
        me.update()
        # two small gauges between the big ones, temperature and fuel; the game's display sits below them
        r, bw, top, height = self.k("dash.rear"), self.k("binnacle.w"), self.k("dash.top"), self.k("binnacle.height")
        small, up, side, out, drop = (self.k("binnacle." + q) for q in ("smallRadius", "smallUp", "smallSide", "dialOut", "dialDrop"))
        for i, dw in enumerate((side, -side)):
            put = self.t.frame_at(np.array([r + out, bw + dw, top + height / 2 - drop + up]), np.array([1.0, 0, 0]), (0, -1, 0))
            V, F = lathe([(0, 1), (small, 1), (small + 1.5, 2.5), (small + 3, 1), (small + 3, -4)], 22)
            self.sc.sheet(f"SmallGauge{i}", put(V), F, "gauge", "Interior", (1, 0, 0), 30)

    def gauges(self):
        """Three round extra gauges standing on the middle of the dashboard, turned to the driver."""
        w0, gap, r, depth, s, h = (self.k("pod." + q) for q in ("w", "gap", "radius", "depth", "s", "h"))
        eye = np.array([self.k("eye." + q) for q in ("s", "w", "h")])
        for i in range(3):
            C = np.array([s, w0 - i * gap, h])
            n = (eye - C) / np.linalg.norm(eye - C)
            n = n * [1, 0.7, 0.35]
            n /= np.linalg.norm(n)
            put = self.t.frame_at(C, n, (0, -1, 0))
            V, F = lathe([(0, -3), (r - 4, -3), (r - 3, 1), (r, 2), (r + 2, 0), (r + 2, -depth * 0.6), (r * 0.7, -depth), (0, -depth)], 24)
            self.sc.sheet(f"PodCase{i}", put(V), F, "cabin", "Interior", lambda c, C=C, n=n: c - C + n * (depth * 0.3 if np.dot(c - C, n) < -4 else 60), 30)
            V, F = lathe([(0, -2.4), (r - 4, -2.4)], 24)
            self.sc.sheet(f"PodFace{i}", put(V), F, "gauge", "Interior", n)
            q = np.array([[-1.2, -4, -1.8], [1.2, -4, -1.8], [1.2, r - 9, -1.8], [-1.2, r - 9, -1.8]])
            t = math.radians((60, 25, -40)[i])
            q[:, :2] = q[:, :2] @ np.array([[math.cos(t), -math.sin(t)], [math.sin(t), math.cos(t)]])
            self.sc.sheet(f"PodNeedle{i}", put(q), [(0, 1, 2, 3)], "strap", "Interior", n)

    def cage(self):
        r = self.k("cage.radius")
        P = lambda key: np.array([[float(v) for v in p.split(",")] for p in self.c.text("interior.cage." + key).split()])
        half = P("hoop")
        V, F = tube(np.vstack([half, half[-2::-1] * [1, -1, 1]]), r, bend=45.0)
        self.part("CageHoop", V, F, "cage", 50)
        for tag, k in (("_L", 1), ("_R", -1)):
            V, F = tube(P("stay") * [1, k, 1], r)
            self.part("CageStay" + tag, V, F, "cage", 50)
            foot = P("stay")[-1] * [1, k, 1]
            self.box("CageFoot" + tag, foot - [0, 0, 6], (120, 100, 16), "cage", n=12)
        V, F = tube(P("brace"), r)
        self.part("CageBrace", V, F, "cage", 50)
