"""Cabin: enough to look right through the glass and from the driver's seat."""
import math
import numpy as np
from .mesher import Geo, clean, grid_faces, round_corners, spaced
from .surface import normals
from .trim import FLIP, lathe


def pillow(L, W, T, n=5.0, nu=18, nv=10, crown=0.0):
    """Rounded cushion, centred, local x along L, y along W, z along T."""
    u = np.linspace(0, 2 * np.pi, nu * 2, endpoint=False)
    rows = []
    for v in np.linspace(-np.pi / 2, np.pi / 2, nv):
        cv, sv = np.cos(v), np.sin(v)
        k, z = np.abs(cv) ** (2 / n), np.sign(sv) * np.abs(sv) ** (2 / n)
        x = np.sign(np.cos(u)) * np.abs(np.cos(u)) ** (2 / n) * k
        y = np.sign(np.sin(u)) * np.abs(np.sin(u)) ** (2 / n) * k
        zz = np.full(len(u), z * T / 2) + crown * (z > 0) * z * (1 - 0) * (-(1 - y ** 2))
        rows.append(np.c_[x * L / 2, y * W / 2, zz])
    G = np.array(rows)
    m = G.shape[1]
    return G.reshape(-1, 3), grid_faces(nv, m, wrap_cols=True)


class Interior:
    spokes = (-8, 188, 235, 305)                              # four, as on the GTI wheel

    def __init__(self, cfg, mesher, scene, shell, trim):
        self.c, self.m, self.sc, self.sh, self.b, self.t = cfg, mesher, scene, shell, shell.b, trim
        self.k = lambda key: cfg.n("interior." + key)

    def part(self, name, V, F, mat, angle=45, **kw):
        return self.sc.hard(name, V, F, mat, "Interior", angle=angle, **kw)

    def box(self, name, centre, size, mat, r=14, lean=0.0, n=9.0):
        V, F = pillow(size[0], size[1], size[2], n, 14, 10)
        a = math.radians(lean)
        x = V[:, 0] * math.cos(a) + V[:, 2] * math.sin(a)
        z = -V[:, 0] * math.sin(a) + V[:, 2] * math.cos(a)
        return self.part(name, np.c_[x, V[:, 1], z] + np.asarray(centre, float), F, mat)

    def build(self):
        self.liner()
        self.floor()
        self.seats()
        self.dash()
        self.wheel()

    def liner(self):
        """Inside faces of the doors, quarters and roof."""
        m, sc, d = self.m, self.sc, self.k("liner")
        L = self.sh.loops
        for name, proj, loop, win in (("DoorLiner", self.sh.side, L["door"], L["door_window"]), ("QuarterLiner", self.sh.side, L["quarter"], L["rear_window"])):
            if name == "QuarterLiner":
                keep = loop[(loop[:, 1] > 300) & (loop[:, 0] < 2930) & (loop[:, 2] > 640)]
                a = keep[np.argsort(np.arctan2(keep[:, 2] - 980, keep[:, 0] - 2200))]
                loop = clean(a, 4)
            g = m.panel(proj, loop, [win], gap=6, flange=0, offset=-d, edge=130, rows=())
            for q in (g, g.mirrored()):
                q.N = [-n for n in q.N]
                sc.smooth(name + ("_L" if q is g else "_R"), q, "cabin", "Interior")
        g = m.panel(self.sh.top, L["roof"], [L["screen"]], gap=16, flange=0, offset=-d, edge=130, rows=())
        g.N = [-n for n in g.N]
        sc.smooth("Headliner", g, "headliner", "Interior")
        g = m.panel(self.sh.hatch_wrap, L["hatch"], [L["rear_screen"], L["recess"]], gap=16, flange=0, offset=-d, edge=130, rows=())
        g.N = [-n for n in g.N]
        sc.smooth("HatchLiner", g, "cabin", "Interior")
        # door cards stand proud of the liner below the glass
        s0, s1 = self.c.pts("outlines.doorFront")[3][0] + 40, self.c.pts("outlines.doorRear")[5][0] - 40
        s, h = np.linspace(s0, s1, 9), np.array([345.0, 520, 700, 860, 900])
        S, H = np.meshgrid(s, h, indexing="ij")
        w = self.b.side(S.ravel(), H.ravel()) - self.k("doorCard") - np.interp(H.ravel(), [345, 560, 620, 900], [0, 0, 18, 26])
        V = np.c_[S.ravel(), w, H.ravel()]
        for tag, q in (("_L", 1), ("_R", -1)):
            sc.sheet("DoorCard" + tag, V * [1, q, 1], grid_faces(9, 5), "cabin", "Interior", (0, -q, 0), 50)
            self.box("Armrest" + tag, (1120, q * float(w.min() - 14), 640), (420, 60, 60), "cabin")

    def floor(self):
        f = self.k("floor")
        # out to the sills in front and behind, in between the rear wheel housings beside the bench
        hc, R, narrow = self.c.n("wheelhouse.h"), self.c.n("wheelhouse.radius"), self.c.n("wheelhouse.rearInner")
        low, high, axle = f + 170, self.k("bootFloor"), self.c.n("dimensions.wheelbase")
        a, b = axle - math.sqrt(R ** 2 - (low - hc) ** 2), axle + math.sqrt(R ** 2 - (high - hc) ** 2)
        wide = lambda s, h: float(self.b.side(np.array([s], float), np.array([h], float))[0]) - self.k("floorInset")
        end = self.k("bootHalfWidth")
        prof = [(s, h, wide(s, h)) for s, h in ((430, 700), (520, 560), (640, f + 60), (760, f), (1950, f), (1990, low), (a, low))]
        prof += [(a + 1, low, narrow), (2420, low + 10, narrow), (2440, high, narrow), (b, high, narrow), (b + 1, high, end), (3010, high, end), (3040, 700, end)]
        V = np.array([(s, w * k, h) for s, h, w in prof for k in (-1, 1)])
        self.sc.sheet("CabinFloor", V, grid_faces(len(prof), 2), "cabin", "Interior", (0, 0, 1), 50)
        a, b, top, wd = self.k("console.from"), self.k("console.to"), self.k("console.top"), self.k("console.width")
        self.box("Console", ((a + b) / 2, 0, (f + top) / 2), (b - a, wd, top - f), "cabin")
        ks, kh, kr = (self.k("gearKnob." + q) for q in ("s", "h", "radius"))
        V, F = lathe([(0, kr), (kr * 0.7, kr * 0.7), (kr, 0), (kr * 0.7, -kr * 0.7), (7, -kr), (7, top - kh), (34, top - kh - 4)], 16)
        self.sc.sheet("GearLever", np.c_[V[:, 0] + ks, V[:, 1], V[:, 2] + kh], F, "rubber", "Interior", lambda c: c - [ks, 0, min(c[2], kh)], 60)
        s0, s1, w, h = self.k("shelf.from"), self.k("shelf.to"), self.k("shelf.halfWidth"), self.k("shelf.h")
        self.box("ParcelShelf", ((s0 + s1) / 2, 0, h), (s1 - s0, 2 * w, 26), "cabin", n=14)

    def seats(self):
        c = {q: self.k("seatCushion." + q) for q in ("s", "w", "h", "length", "width", "thickness")}
        b = {q: self.k("seatBack." + q) for q in ("s", "h", "height", "width", "thickness", "lean")}
        r = {q: self.k("headrest." + q) for q in ("s", "h", "width", "height", "thickness")}
        for tag, k in (("_L", 1), ("_R", -1)):
            w = c["w"] * k
            self.box("SeatCushion" + tag, (c["s"], w, c["h"]), (c["length"], c["width"], c["thickness"]), "seat", lean=-7, n=5)
            self.box("SeatBack" + tag, (b["s"], w, b["h"]), (b["thickness"], b["width"], b["height"]), "seat", lean=b["lean"], n=5)
            self.box("SeatInsert" + tag, (c["s"] - 10, w, c["h"] + 7), (c["length"] * 0.94, c["width"] * 0.52, c["thickness"]), "seatCheck", lean=-7, n=6)
            a = math.radians(b["lean"])
            self.box("BackInsert" + tag, (b["s"] - 8 * math.cos(a), w, b["h"] + 4), (b["thickness"], b["width"] * 0.52, b["height"] * 0.9), "seatCheck", lean=b["lean"], n=6)
            self.box("Headrest" + tag, (r["s"], w, r["h"]), (r["thickness"], r["width"], r["height"]), "seat", lean=b["lean"], n=5)
        q = {x: self.k("bench." + x) for x in ("s", "h", "length", "width", "thickness", "backHeight")}
        self.box("Bench", (q["s"], 0, q["h"]), (q["length"], q["width"], q["thickness"]), "seat", lean=-6, n=6)
        self.box("BenchBack", (q["s"] + 290, 0, q["h"] + 230), (140, q["width"], q["backHeight"]), "seat", lean=20, n=6)

    def dash(self):
        f, r, top, low, w = (self.k("dash." + q) for q in ("front", "rear", "top", "bottom", "halfWidth"))
        sec = [(f - 90, top - 8), (f + 60, top), (r - 40, top - 6), (r - 6, top - 22), (r, top - 60), (r - 30, top - 150), (r - 34, low + 40), (r - 70, low), (f - 90, low)]
        ws = np.linspace(-w, w, 9)
        G = np.array([[(s, x, h) for s, h in sec] for x in ws])
        n = len(sec)
        F = grid_faces(9, n, wrap_cols=True) + [tuple(range(n)), tuple(range(9 * n - n, 9 * n))]
        self.part("Dashboard", G.reshape(-1, 3), F, "cabin", 28)
        bw, width, height, depth = (self.k("binnacle." + q) for q in ("w", "width", "height", "depth"))
        self.box("Binnacle", (r - depth / 2 + 6, bw, top + height / 2 - 12), (depth, width, height), "cabin", n=7)
        self.dial_rims()
        # radio, heater controls and vents on the middle of the dash
        for i, (dw, dh, a, b, mat) in enumerate(((0, -62, 190, 46, "gauge"), (0, -122, 190, 40, "gauge"), (-400, -45, 130, 48, "gauge"), (560, -45, 110, 48, "gauge"), (-90, -14, 0, 0, None))):
            if mat:
                put = self.t.frame_at(np.array([r - 6 + min(0, (dh + 60) * 0.32), dw, top + dh]), np.array([1.0, 0, 0]), (0, -1, 0))
                self.t.slab(f"DashPanel{i}", (a, b, 6), put, mat, "Interior", 5, 1.5)
        self.fittings()

    def dial_rims(self):
        """Rings and faces of the two big dials; the game draws their scales and needles."""
        bw, height, gap, dial, out, drop = (self.k("binnacle." + q) for q in ("w", "height", "dialGap", "dialRadius", "dialOut", "dialDrop"))
        face = np.array([self.k("dash.rear") + out, bw, self.k("dash.top") + height / 2 - drop])
        for i, dx in enumerate((-gap, gap)):
            put = self.t.frame_at(face + [0, -dx, 0], np.array([1.0, 0, 0]), (0, -1, 0))
            V, F = lathe([(0, 1), (dial, 1), (dial + 2, 3), (dial + 4, 1), (dial + 4, -4)], 32)
            self.sc.sheet(f"Gauge{i}", put(V), F, "gauge", "Interior", (1, 0, 0), 30)

    def fittings(self):
        """The mirror inside and the pedals."""
        bw = self.k("binnacle.w")
        ms, mh, mw, mt = (self.k("mirrorInside." + q) for q in ("s", "h", "width", "height"))
        self.box("InsideMirror", (ms, 0, mh), (34, mw, mt), "rubber", n=5)
        put = self.t.frame_at(np.array([ms + 17.5, 0, mh]), np.array([1.0, 0, 0]), (0, -1, 0))
        self.t.slab("InsideMirrorGlass", (mw * 0.92, mt * 0.78, 1.5), put, "mirrorGlass", "Interior", 10, 0.5)
        ps, ph = self.k("pedals.s"), self.k("pedals.h")
        for i, dw in enumerate((70, -20, -110)):
            self.box(f"Pedal{i}", (ps, bw + dw, ph), (16, 54 if i < 2 else 44, 70 if i < 2 else 120), "rubber", lean=-30)

    def pad(self, hub):
        """The middle of the steering wheel, in the wheel's own directions: right, up and towards the driver."""
        V, F = pillow(hub * 2.2, hub * 3.0, 44, 5, 12, 8)
        return [(V[:, [1, 0, 2]] - [0, 6, 20], F, "cabin")]

    def spoke(self, hub, R):
        """A spoke of the steering wheel from its hub to its rim: distance from the middle, half its width, how far it lies back."""
        return (hub * 0.8, 21, -20), (R * 0.65, 15, -12), (R, 17, -2)

    def wheel(self):
        """Steering wheel, kept as one object that turns about its own axis."""
        s, w, h, R, g, tilt, hub = (self.k("steering." + q) for q in ("s", "w", "h", "radius", "grip", "tilt", "hub"))
        a = np.linspace(0, 2 * np.pi, 44, endpoint=False)
        b = np.linspace(0, 2 * np.pi, 10, endpoint=False)
        G = np.array([[((R + g * math.cos(q)) * math.cos(p), (R + g * math.cos(q)) * math.sin(p), g * math.sin(q)) for q in b] for p in a])
        parts = [(G.reshape(-1, 3), grid_faces(44, 10, True, True), "rubber")]
        parts += self.pad(hub)
        for ang in self.spokes:
            t = math.radians(ang)
            d, e = np.array([math.cos(t), math.sin(t)]), np.array([-math.sin(t), math.cos(t)])
            rows = []
            for r, half, z in self.spoke(hub, R):
                rows.append([(*(d * r + e * half), z - 6), (*(d * r + e * half), z + 6), (*(d * r - e * half), z + 6), (*(d * r - e * half), z - 6)])
            q, n = np.array(rows, float), 4 * len(rows)
            parts.append((q.reshape(-1, 3), grid_faces(len(rows), 4, wrap_cols=True) + [(0, 1, 2, 3), tuple(range(n - 4, n))], "rubber"))
        self.steering_axis = math.radians(tilt)
        objs = []
        for i, (V, F, mat) in enumerate(parts):
            # local x right (-w from the driver's seat), y up, z towards the driver
            objs.append(self.sc.hard(f"SteeringPart{i}", np.c_[V[:, 1], V[:, 0], V[:, 2]] + self.sc.origin, F, mat, "Interior", angle=40))
        t = self.steering_axis
        x, y = math.cos(t), math.sin(t)
        V, F = lathe([(26, -260), (26, -30), (0, -30)], 14)
        up, out = np.array([math.sin(t), 0, math.cos(t)]), np.array([math.cos(t), 0, math.sin(t)])
        col = np.array([s, w, h]) + V[:, :1] * np.array([0, 1.0, 0]) + V[:, 1:2] * np.array([-math.sin(t), 0, math.cos(t)]) + V[:, 2:3] * out
        self.part("SteeringColumn", col, F, "cabin", recalc=True)
        self.steering = objs
        self.steering_centre = (s, w, h)
