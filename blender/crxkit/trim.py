"""Everything bolted onto the CR-X: bumpers, lamps, badges, rear wing, mirrors and small parts."""
import math
import numpy as np
from golfkit.mesher import Geo, clean, grid_faces, round_corners, spaced
from golfkit.surface import Curve, Projection, normals, smoothstep
from golfkit.trim import FLIP, Trim as Shared, lathe


class Plan:
    """A bumper's outermost line seen from above. t runs along it from the middle, positive on the left."""

    def __init__(self, cfg, key, front):
        p = cfg.arr(f"bumpers.{key}.plan")
        full = np.vstack([p[:0:-1] * [1, -1], p])
        t = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(full, axis=0), axis=1))])
        t -= t[len(p) - 1]
        smooth = cfg.n(f"bumpers.{key}.smooth")
        self.S, self.W = Curve(np.c_[t, full[:, 0]], smooth), Curve(np.c_[t, full[:, 1]], smooth)
        self.sign, self.end = (1 if front else -1), t[-1]
        self.t = np.arange(-self.end, self.end, 3.0)
        self.table = np.c_[self.S(self.t), self.W(self.t)]

    def direction(self, t):
        d = np.stack([self.S.slope(t), self.W.slope(t)], -1)
        return d / np.linalg.norm(d, axis=-1, keepdims=True)

    def at(self, t, inset):
        """s, w of a point `inset` further in than the line."""
        d = self.direction(t)
        return self.S(t) + self.sign * d[..., 1] * inset, self.W(t) - self.sign * d[..., 0] * inset

    def near(self, P):
        """Place along the line and distance inwards of points anywhere near it."""
        q = P[:, :2]
        t = self.t[np.argmin(((q[:, None] - self.table[None]) ** 2).sum(-1), 1)]
        for _ in range(4):
            d = self.direction(t)
            t = np.clip(t + ((q - np.c_[self.S(t), self.W(t)]) * d).sum(1), -self.end, self.end)
        d, e = self.direction(t), q - np.c_[self.S(t), self.W(t)]
        return t, self.sign * (e[:, 0] * d[:, 1] - e[:, 1] * d[:, 0])

    def of_w(self, w):
        """t where the line is this far from the centre (as seen from the front or rear)."""
        half = self.t >= 0
        rise = np.maximum.accumulate(self.table[half, 1])
        return np.sign(w) * np.interp(np.abs(w), rise, self.t[half])

    def of_s(self, s):
        """t where the line passes this s on the left side."""
        half = self.t >= 0
        run = self.table[half, 0] * self.sign
        return np.interp(np.asarray(s) * self.sign, np.maximum.accumulate(run), self.t[half])


class Face(Projection):
    """A bumper's skin: flat coordinates are (t, h), and `profile` says how far in from the plan it is at each height."""

    def __init__(self, plan, profile):
        super().__init__(self.outside)
        self.plan, self.profile = plan, profile

    def lift(self, uv):
        uv = np.asarray(uv, float)
        s, w = self.plan.at(uv[:, 0], self.profile(uv[:, 1]))
        return np.c_[s, w, uv[:, 1]]

    def flat(self, P):
        return np.c_[self.plan.near(P)[0], P[:, 2]]

    def outside(self, P):
        i, k = self.profile(P[:, 2]), self.profile.slope(P[:, 2])
        return (i - self.plan.near(P)[1]) / np.sqrt(1 + k * k)


class Trim(Shared):
    def build(self):
        for part in (self.front_bumper, self.rear_bumper, self.head_lamps, self.light_band, self.strips, self.skirts, self.badges, self.plate,
                     self.wing, lambda: self.mirrors("paint"), self.handles, self.cowl, self.wipers, self.small_parts, self.exhaust,
                     lambda: self.fuel_flap(np.array([1, 1, 1])), self.tow_strap, self.underbody, self.wheelhouses):
            part()

    def two(self, name, geo, mat, col):
        self.sc.smooth(name + "_L", geo, mat, col)
        self.sc.smooth(name + "_R", geo.mirrored(), mat, col)

    # ---------------------------------------------------------------- bumpers
    def arch(self, key, behind):
        """s of a wheel opening's edge by height, on the side that faces the bumper."""
        p = self.sh.arch_line(key)
        top = int(np.argmax(p[:, 1]))
        q = p[top:] if behind else p[:top + 1]
        o = np.argsort(q[:, 1])
        return lambda h: np.interp(h, q[o, 1], q[o, 0])

    def reach(self, plan, f, t, h, most=230.0):
        """How far in from the plan the body's surface is."""
        lo, hi = np.full(len(t), -14.0), np.full(len(t), most)
        for _ in range(40):
            mid = (lo + hi) / 2
            s, w = plan.at(t, mid)
            out = f(np.c_[s, w, h]) > 0
            lo, hi = np.where(out, mid, lo), np.where(out, hi, mid)
        return (lo + hi) / 2

    def band(self, name, plan, prof, end, mat, flip_low=None, tuck=18.0, angle=34, step=34.0, shape=None):
        """A profile of (inset, h) run round the car from arch to arch; its ends turn in to give the edge thickness."""
        prof = np.asarray(prof, float)
        n = int(2 * plan.end / step)
        u = np.linspace(-1, 1, n)
        T = plan.of_s(end(prof[:, 1]))
        rows = []
        for q in u:
            h = prof[:, 1] if shape is None else shape(q * T, prof[:, 1])
            s, w = plan.at(q * T, prof[:, 0])
            rows.append(np.c_[s, w, h])
        G = np.array(rows)
        for i in (0, -1):
            side = np.sign(G[i, :, 1:2])
            G = np.insert(G, 0 if i == 0 else len(G), G[i] - np.c_[side * 0, side * tuck, side * 0], axis=0)
        mid = G.reshape(-1, 3)[:, 2].mean()
        c = np.array([plan.S(0) + plan.sign * 420.0, 0, mid])
        face = lambda p: np.array([p[0] - c[0], p[1] * 0.75, (p[2] - c[2]) * 6.0])
        return self.sc.sheet(name, G.reshape(-1, 3), grid_faces(*G.shape[:2]), mat, "Trim" if mat != "paint" else "Body", face, angle)

    def cover(self, key, plan, f, end_s):
        """The painted top of a bumper, from its black strip up and in to the body."""
        B = f"bumpers.{key}."
        inner, shape = self.c.arr(B + "coverTop"), self.c.arr(B + "coverShape")
        h0, proud = self.c.n(B + "strip.high"), self.c.n("bumpers.stripProud")
        a, b = self.c.nums(B + "coverBlend")
        T = float(plan.of_s(end_s))
        t = np.linspace(-T, T, int(2 * T / 30))
        s, w = plan.at(t, 0.0)
        h1 = np.interp(np.abs(w), inner[:, 0], inner[:, 1])
        far = self.reach(plan, f, t, h1)
        near = self.reach(plan, f, t, np.full(len(t), h0))
        k = smoothstep((s - a) / (b - a))                        # flush with the panel behind it at the joint, clear of the strip elsewhere
        near = near * k + proud * (1 - k)
        rows = []
        for x, y in shape:
            i = near + (far - near) * x
            p = plan.at(t, i)
            rows.append(np.c_[p[0], p[1], h0 + (h1 - h0) * y])
        p = plan.at(t, far + 14)
        rows.insert(0, np.c_[p[0], p[1], h1 - 10])               # rolls away under the lamps
        p = plan.at(t, near + 1)
        rows.append(np.c_[p[0], p[1], np.full(len(t), h0 - 6)])
        G = np.stack(rows, 1)
        sg = plan.sign
        self.sc.sheet(key.capitalize() + "Cover", G.reshape(-1, 3), grid_faces(*G.shape[:2]), "paint", "Body", lambda p: np.array([-sg * 0.6, np.sign(p[1]) * 0.3 * (abs(p[1]) > 650), 1.0]), 50)
        # the joints at its ends and a dark floor behind its inner edge
        for i, tag in ((0, "_R"), (-1, "_L")):
            e = G[i, 1:]
            q = np.stack([e - [0, np.sign(e[0, 1]) * -0.4, 0], e - [0, np.sign(e[0, 1]) * 12, 0]], 1) - [sg * 1.2, 0, 0]
            self.sc.sheet(key.capitalize() + "CoverJoint" + tag, q.reshape(-1, 3), grid_faces(len(e), 2), "gapDark", "Trim", (sg, 0, 0))
        m = plan.at(t, far + 30)
        q = np.stack([np.c_[m[0], m[1], h1 + 16], np.c_[m[0], m[1], h1 - 30]], 1)
        self.sc.sheet(key.capitalize() + "CoverBack", q.reshape(-1, 3), grid_faces(len(t), 2), "gapDark", "Trim", (-sg, 0, 0))

    def outline(self, plan, end, low, high, notch=()):
        """Flat outline of a face from arch to arch; notch points replace part of the lower edge."""
        hs = np.linspace(high, low, 5)
        T = plan.of_s(end(hs))
        right, left = np.c_[T, hs], np.c_[-T, hs][::-1]
        return spaced(np.vstack([[[-T[0], high]], right, *([notch] if len(notch) else []), left[:-1]]), 30, True)

    def opening(self, plan, pts):
        """w,h[,corner] seen from the front or rear -> flat (t, h) outline."""
        return spaced(round_corners([(float(plan.of_w(p[0])), *p[1:]) for p in pts], 6), 24, True)

    def pocket(self, name, face, loop, depth, mat="gapDark", back=True):
        """Side walls running in from an opening, and a floor."""
        P = face.lift(loop)
        N = normals(face.f, P)
        c = P.mean(0)
        flat = np.r_[1.0, 1.0, 0]
        inward = -N * flat / np.linalg.norm(N * flat, axis=1, keepdims=True)
        Q = P + inward * depth + (c - P) * [0, 0.02, 0.05]
        n = len(P)
        V = np.vstack([P - N * 1.5, Q])
        self.sc.sheet(name + "Wall", V, [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)], mat, "Trim", lambda p: c + inward.mean(0) * depth / 2 - p, 60)
        if back:
            g = self.m.panel(face, P, gap=0, flange=0, offset=-depth * 0.96, edge=140, rows=())
            self.sc.smooth(name + "Floor", g, mat, "Trim")

    def bars(self, name, plan, w, heights, inset, tall, deep, mat):
        """Level slats across an opening."""
        T = float(plan.of_w(w))
        t = np.linspace(-T, T, 21)
        V, F, base = [], [], 0
        for h in heights:
            rows = [np.c_[(*plan.at(t, i), np.full(len(t), h + d))] for i, d in ((inset, tall / 2), (inset - 2, 0), (inset, -tall / 2), (inset + deep, -tall / 2 + 3), (inset + deep, tall / 2 + 3))]
            G = np.stack(rows, 1)
            F += [tuple(i + base for i in f) for f in grid_faces(len(t), len(rows), wrap_cols=True)]
            V.append(G.reshape(-1, 3))
            base += len(V[-1])
        self.sc.hard(name, np.vstack(V), F, mat, "Trim", angle=30)

    def strip_profile(self, key):
        lo, hi, d = self.c.n(f"bumpers.{key}.strip.low"), self.c.n(f"bumpers.{key}.strip.high"), self.c.n("bumpers.stripProud")
        return [(d + 6, hi + 1), (d - 1, hi + 1), (3, hi - 1), (0.4, hi - 7), (0, (lo + hi) / 2), (0.4, lo + 6), (3, lo + 1), (d - 1, lo - 1), (d + 6, lo - 1)]

    def front_bumper(self):
        B = "bumpers.front."
        n, plan = (lambda k: self.c.n(B + k)), Plan(self.c, "front", True)
        end, depth = self.arch("frontArch", False), self.c.n("bumpers.openingDepth")
        self.front_plan = plan
        self.cover("front", plan, self.b.nose, self.c.n("outlines.frontJoint"))
        self.band("FrontStrip", plan, self.strip_profile("front"), end, "plastic")
        face = Face(plan, Curve([(h, i) for i, h in self.c.pts(B + "face")], 4))
        lamp, top = self.c.pts(B + "indicator"), self.c.pts(B + "intakeTop")
        holes = [self.opening(plan, top), self.opening(plan, lamp), self.opening(plan, [(-p[0], *p[1:]) for p in lamp])]
        outer = self.outline(plan, end, n("faceLow"), n("strip.low") + 1)
        self.sc.smooth("FrontFace", self.m.panel(face, face.lift(outer), [face.lift(h) for h in holes], edge=60), "paint", "Body")
        self.pocket("IntakeTop", face, holes[0], depth)
        for tag, h in (("_L", holes[1]), ("_R", holes[2])):
            self.pocket("Indicator" + tag, face, h, 16, "gapDark", back=False)
            g = self.m.panel(face, face.lift(h), gap=2, flange=8, offset=-7, edge=60, rows=(9,))
            self.sc.smooth("FrontIndicator" + tag, g, "frontAmber", "Lights")
        black = Face(plan, Curve([(h, i) for i, h in self.c.pts(B + "valance")], 4))
        low, duct = self.c.pts(B + "intakeLow"), self.c.pts(B + "duct")
        holes = [self.opening(plan, low), self.opening(plan, duct), self.opening(plan, [(-p[0], *p[1:]) for p in duct])]
        outer = self.outline(plan, end, n("valanceLow"), n("faceLow") - 1)
        self.sc.smooth("FrontValance", self.m.panel(black, black.lift(outer), [black.lift(h) for h in holes], edge=60), "plastic", "Trim")
        self.pocket("IntakeLow", black, holes[0], depth)
        for tag, h in (("_L", holes[1]), ("_R", holes[2])):
            self.pocket("Duct" + tag, black, h, depth * 0.7)
        k = self.c.i(B + "slats")
        h0, h1 = top[0][1], top[1][1]
        self.bars("IntakeTopSlats", plan, top[2][0] - 4, [h0 + (h1 - h0) * 0.36, h0 + (h1 - h0) * 0.7], 18, 7, 26, "plastic")
        h0, h1 = low[-1][1], low[1][1]
        self.bars("IntakeLowSlats", plan, low[4][0] + 40, np.linspace(h0, h1, k + 2)[1:-1], 32, 7, 20, "plastic")
        self.band("FrontLip", plan, self.c.arr(B + "lip"), end, "plastic")
        self.band("Splitter", plan, self.c.arr(B + "splitter"), end, "gloss")

    def rear_bumper(self):
        B = "bumpers.rear."
        n, plan = (lambda k: self.c.n(B + k)), Plan(self.c, "rear", False)
        end = self.arch("rearArch", True)
        self.rear_plan = plan
        self.cover("rear", plan, self.b.cabin, self.c.n("outlines.rearJoint"))
        self.band("RearStrip", plan, self.strip_profile("rear"), end, "plastic")
        half, floor, depth = n("recess.half"), n("recess.low"), n("recess.depth")
        hi, low, bottom = n("strip.low") + 1, n("faceLow"), n("valanceLow")
        T = float(plan.of_w(half))
        face = Face(plan, Curve([(h, i) for i, h in self.c.pts(B + "face")], 4))
        black = Face(plan, Curve([(h, i) for i, h in self.c.pts(B + "valance")], 4))

        def piece(a, b):
            hs = np.linspace(a, b, 5)
            return spaced(np.vstack([[[T, a]], np.c_[plan.of_s(end(hs)), hs], [[T, b]]]), 30, True)
        g = self.m.panel(face, face.lift(piece(hi, low)), edge=60)
        self.two("RearFace", g, "paint", "Body")
        # the valance runs across under the plate and rises round the tailpipe
        at, width, tall = (n("exhaustCut." + k) for k in ("at", "width", "height"))
        hs = np.linspace(low - 1, bottom, 5)
        E = plan.of_s(end(hs))
        cut = [(plan.of_w(w), bottom + tall * math.sqrt(max(0.0, 1 - ((w - at) / (width / 2)) ** 2))) for w in np.linspace(at + width / 2, at - width / 2, 15)]
        outer = np.vstack([[[T, low - 1]], np.c_[E, hs], cut, np.c_[-E, hs][::-1], [[-T, low - 1], [-T, floor], [T, floor]]])
        self.sc.smooth("RearValance", self.m.panel(black, black.lift(spaced(outer, 30, True)), edge=60), "plastic", "Trim")
        # black tub behind the number plate
        t = np.linspace(-T, T, 15)
        front, back = np.interp(hi, *self.c.arr(B + "face")[::-1, ::-1].T), depth
        rows = [plan.at(t, i) + (np.full(len(t), h),) for i, h in ((front + 2, hi + 4), (back, hi - 4), (back, floor + 14), (back - 14, floor + 1), (30, floor - 1))]
        G = np.stack([np.c_[r] for r in rows], 1)
        self.sc.sheet("PlateTub", G.reshape(-1, 3), grid_faces(*G.shape[:2]), "plastic", "Trim", (1, 0, 0), 40)
        for i, tag in ((0, "_R"), (-1, "_L")):
            e = G[i]
            q = np.vstack([e, [[e[0, 0], e[0, 1], e[-1, 2]]]])
            self.sc.sheet("PlateTubEnd" + tag, q, [tuple(range(len(q)))], "plastic", "Trim", (0, 1 if i == 0 else -1, 0))
        self.tub = float(G[len(t) // 2, 1, 0])

    # ---------------------------------------------------------------- lamps
    def fluted(self, name, proj, loop, depth, pitch, wave):
        """Reflector with upright flutes, a little smaller than the glass in front of it."""
        flat = self.sh.inset(proj.flat(loop), 5.0)
        u0, u1 = flat[:, 0].min() + 1, flat[:, 0].max() - 1
        k = max(2, int((u1 - u0) / pitch))
        V, F = [], []
        a, b = flat, np.roll(flat, -1, 0)
        for i, u in enumerate(np.linspace(u0, u1, k + 1)):
            hit = (a[:, 0] - u) * (b[:, 0] - u) <= 0
            h = a[hit, 1] + (b[hit, 1] - a[hit, 1]) * (u - a[hit, 0]) / np.where(np.abs(b[hit, 0] - a[hit, 0]) < 1e-6, 1, b[hit, 0] - a[hit, 0])
            hs = np.linspace(h.min(), h.max(), 4)
            P = proj.lift(np.c_[np.full(4, u), hs])
            V.append(P - normals(proj.f, P) * (depth * np.array([0.72, 1.0, 1.0, 0.72])[:, None] + (wave if i % 2 else -wave)))
        V = np.vstack(V)
        n = normals(proj.f, proj.lift(proj.flat(loop).mean(0)[None]))[0]
        self.sc.sheet(name, V, grid_faces(k + 1, 4), "headBowl", "Lights", n, 8)
        return n

    def head_lamps(self):
        depth, pitch, wave = (self.c.n("lamps." + k) for k in ("depth", "flutePitch", "fluteDepth"))
        _, head, corner = self.sh.lamp_lines()
        for name, proj, loop, deep in (("Head", self.sh.front, head, depth), ("Corner", self.sh.brow, corner, depth * 0.6)):
            g = self.m.panel(proj, loop, gap=2.2, flange=6, offset=0.6, edge=80, rows=(9,))
            self.two(name + "Glass", g, "headGlass", "Glass")
            before = len(self.sc.objects)
            n = self.fluted(name + "Bowl_L", proj, loop, deep, pitch, wave)
            P = proj.snap(clean(loop, 3))
            N = normals(proj.f, P)
            inner = proj.lift(spaced(self.sh.inset(proj.flat(loop), 4.0), 12, True))
            M = normals(proj.f, inner)
            Q, m = inner - M * deep * 0.8, len(inner)
            V = np.vstack([inner - M * 5, Q])
            c = Q.mean(0)
            self.sc.sheet(name + "Wall_L", V, [(i, (i + 1) % m, m + (i + 1) % m, m + i) for i in range(m)], "gapDark", "Trim", lambda p, c=c, n=n: c - p + n * ((p - c) @ n), 60)
            g = self.m.panel(proj, loop, gap=0, flange=0, offset=-deep - 8, edge=120, rows=())
            self.sc.smooth(name + "Back_L", g, "gapDark", "Trim")
            for o in list(self.sc.objects[before:]):
                self.mirror_copy(o)
        # round reflector and bulb in the main lamp
        w, h, r, bowl = (self.c.n("lamps.bulb." + k) for k in ("w", "h", "radius", "bowl"))
        C = self.sh.front.lift(np.array([[w, h]]))
        N = normals(self.b.nose, C)
        ahead = np.array([-1.0, 0.25, 0.1])
        ahead /= np.linalg.norm(ahead)
        put = self.frame_at(C[0] - N[0] * (depth + 4), ahead, (0, 1, 0))
        V, F = lathe([(bowl, 24), (bowl * 0.94, 14), (bowl * 0.76, 4), (bowl * 0.5, -5), (r, -10), (0, -10)], 28)
        for tag, k in (("_L", 1), ("_R", -1)):
            self.sc.sheet("LampRing" + tag, put(V) * [1, k, 1], F, "headBowl", "Lights", ahead * [1, k, 1], 40)
            B, G = lathe([(0, 26), (r * 0.7, 24), (r, 16), (r, -10)], 16)
            o = C[0] - N[0] * (depth + 4)
            self.sc.sheet("LampBulb" + tag, put(B) * [1, k, 1], G, "headBulb", "Lights", lambda p, k=k: p - o * [1, k, 1], 50)

    def mirror_copy(self, ob):
        """The same part on the other side of the car."""
        me = ob.data
        V = np.array([tuple(v.co) for v in me.vertices]) * [-1, 1, 1]
        P = np.c_[V[:, 1] * 1000 + self.sc.mid, V[:, 0] * 1000, V[:, 2] * 1000 + self.sc.drop]
        F = [tuple(p.vertices)[::-1] for p in me.polygons]
        col = ob.users_collection[0].name
        return self.sc.hard(ob.name.replace("_L", "_R"), P, F, me.materials[0].name, col, angle=8 if "Bowl" in ob.name else 60, recalc=False)

    @staticmethod
    def clip(poly, value, above):
        out = []
        for p, q in zip(poly, np.roll(poly, -1, 0)):
            ip, iq = ((p[0] >= value) == above), ((q[0] >= value) == above)
            if ip:
                out.append(p)
            if ip != iq:
                out.append(p + (q - p) * (value - p[0]) / (q[0] - p[0]))
        return np.array(out)

    def light_band(self):
        """Dark red band across the tail with the lenses standing just proud of it."""
        T, proj = "lamps.band.", self.sh.corner
        panel_end, r0, r1, amber, margin, gap, proud = (self.c.n(T + k) for k in ("panelEnd", "reverseFrom", "reverseTo", "amberFrom", "margin", "gap", "proud"))
        loop = self.sh.loops["band"]
        mid = lambda P: np.abs(P[:, 1]) < 0.5
        h = (self.c.n("outlines.lampBand.top") + self.c.n("outlines.lampBand.bottom")) / 2
        u = lambda w: float(proj.flat(self.sh.rear.lift(np.array([[w, h]])))[0, 0])
        flat = self.sh.inset(proj.flat(loop), margin)
        outer = self.clip(flat, u(panel_end), False)
        parts = (("TailLamp", self.clip(outer, u(amber) + gap / 2, True), "tailRed"), ("TailIndicator", self.clip(outer, u(amber) - gap / 2, False), "tailAmber"),
                 ("TailReverse", self.clip(self.clip(flat, u(r1), True), u(r0), False), "tailWhite"))
        lenses = [proj.lift(clean(spaced(round_corners([(*p, 0) for p in poly], 6), 24, True), 2)) for _, poly, _ in parts]
        self.two("TailBand", self.m.panel(proj, loop, lenses, open_edge=mid, edge=40, gap=1.0, flange=8, rows=(9,)), "tailPanel", "Lights")
        for (name, _, mat), lens in zip(parts, lenses):
            self.two(name, self.m.panel(proj, lens, gap=1.0, flange=8, offset=proud, edge=40, rows=(9,)), mat, "Lights")

    # ---------------------------------------------------------------- sides
    def run(self, name, a, b, low, high, out, mat, angle=30, twist=None):
        """A length of side trim between two s lines given by height, following the body."""
        prof = np.asarray(out, float)
        k = max(3, int(np.max(b(prof[:, 1]) - a(prof[:, 1])) / 60) + 1)
        G = []
        for t in np.linspace(0, 1, k):
            s = a(prof[:, 1]) * (1 - t) + b(prof[:, 1]) * t
            ref = np.clip(prof[:, 1], low, high)
            G.append(np.c_[s, self.b.side(s, ref) + prof[:, 0], prof[:, 1]])
        G = np.array(G)
        n = len(prof)
        F = grid_faces(*G.shape[:2]) + [tuple(range(n)), tuple(range(G.shape[0] * n - n, G.shape[0] * n))]
        return self.pair(name, G.reshape(-1, 3), F, mat, angle=angle)

    def lines(self):
        """s of the shut lines and wheel openings by height."""
        f, r = (self.c.arr("outlines." + k) for k in ("doorFront", "doorRear"))
        f, r = f[np.argsort(f[:, 1])], r[np.argsort(r[:, 1])]
        return (self.arch("frontArch", True), lambda h: np.interp(h, f[:, 1], f[:, 0]), lambda h: np.interp(h, r[:, 1], r[:, 0]), self.arch("rearArch", False))

    def strips(self):
        lo, hi, d, gap = (self.c.n("strip." + k) for k in ("low", "high", "depth", "gap"))
        prof = [(-4, lo), (d - 3, lo), (d, lo + 4), (d, hi - 5), (d - 4, hi), (-4, hi)]
        a, b, c, e = self.lines()
        shift = lambda f, x: (lambda h: f(h) + x)
        for name, p, q in (("StripWing", shift(a, 2), shift(b, -gap / 2)), ("StripDoor", shift(b, gap / 2), shift(c, -gap / 2)), ("StripQuarter", shift(c, gap / 2), shift(e, -2))):
            self.run(name, p, q, lo, hi, prof, "plastic")

    def skirts(self):
        prof, gap = self.c.arr("skirt.profile"), self.c.n("skirt.gap")
        a, _, _, e = self.lines()
        ref = self.c.n("outlines.sillLine")
        self.run("Skirt", lambda h: a(h) + 1, lambda h: e(h) - 1, ref, ref, prof, "plastic", 26)

    # ---------------------------------------------------------------- badges
    def honda(self, name, put):
        """Rounded frame, wider at the top, with an H in it."""
        top, bot, tall, rim, bar, relief = (self.c.n("badges.h." + k) for k in ("top", "bottom", "height", "rim", "stroke", "relief"))
        o = lambda d, r: round_corners([(-bot / 2 + d, -tall / 2 + d, r), (bot / 2 - d, -tall / 2 + d, r), (top / 2 - d, tall / 2 - d, r), (-top / 2 + d, tall / 2 - d, r)], 3)
        A, B = o(0, 11), o(rim, 7)
        n = min(len(A), len(B))
        A, B = A[:n], B[:n]
        z = np.full(n, relief)
        V = np.vstack([np.c_[A, z * 0 - 2], np.c_[A, z], np.c_[B, z], np.c_[B, z * 0 - 2]])
        F = [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i) for k in range(3) for i in range(n)]
        self.sc.hard(name + "Frame", put(V), F, "chrome", "Badges", angle=35)
        x = lambda y: (bot + (top - bot) * (y / tall + 0.5)) / 2 - rim                    # inner edge of the frame at height y
        lo, hi, V, F = -tall / 2 + rim - 0.5, tall / 2 - rim + 0.5, [], []
        shapes = []
        for k in (1, -1):
            shapes.append([(k * (x(lo) - 4.5), lo), (k * (x(lo) - 4.5 - bar), lo), (k * (x(hi) - 3 - bar), hi), (k * (x(hi) - 3), hi)])
        shapes.append([(-x(0) + 7, -bar * 0.4 - 1), (x(0) - 7, -bar * 0.4 - 1), (x(0) - 7, bar * 0.4 - 1), (-x(0) + 7, bar * 0.4 - 1)])
        for q in shapes:
            b = len(V)
            V += [(*p, -2) for p in q] + [(*p, relief * 0.9) for p in q]
            F += [(b, b + 1, b + 2, b + 3), (b + 4, b + 5, b + 6, b + 7)] + [(b + i, b + (i + 1) % 4, b + 4 + (i + 1) % 4, b + 4 + i) for i in range(4)]
        self.sc.hard(name + "H", put(np.array(V, float)), F, "chrome", "Badges", angle=35)

    def badges(self):
        P = self.sh.hood_wrap.lift(self.sh.hood_wrap.flat(self.sh.front.lift(np.array([[0.0, self.c.n("badges.frontAt")]]))))
        N = normals(self.b.nose, P)
        self.honda("FrontBadge", self.frame_at(P[0], N[0], (0, 1, 0)))
        P = self.sh.rear.lift(np.array([[0.0, self.c.n("badges.rearAt")]]))
        self.honda("RearBadge", self.frame_at(P[0], normals(self.b.cabin, P)[0], (0, -1, 0)))

        def text(key, mat, lift, f, name, k=1):
            B = f"badges.{key}."
            V, F = self.text_mesh(self.c.text(B + "text"), self.c.n(B + "width"), self.c.n(B + "height"), self.c.n(B + "relief"))
            V[:, 0] += V[:, 1] * self.c.n(B + "slant")
            P = lift(V)
            self.sc.hard(name, (P + normals(f, P) * V[:, 2:3]) * [1, k, 1], F, mat, "Badges", angle=30)
        for key in ("crx", "vtec", "maker"):
            w, h = self.c.n(f"badges.{key}.w"), self.c.n(f"badges.{key}.h")
            text(key, "badge", lambda V: self.sh.rear.lift(np.c_[w - V[:, 0], h + V[:, 1]]), self.b.cabin, "Rear" + key.upper())
        s, h = self.c.n("badges.side.s"), self.c.n("badges.side.h")
        for tag, k in (("_L", 1), ("_R", -1)):
            text("side", "badge", lambda V: self.sh.side.lift(np.c_[s + k * V[:, 0], h + V[:, 1]]), self.b.cabin, "SideText" + tag, k)
        w, h, r = (self.c.n("badges.lock." + k) for k in ("w", "h", "radius"))
        P = self.sh.rear.lift(np.array([[-w, h]]))
        V, F = lathe([(0, 1), (r * 0.45, 1), (r * 0.55, 3), (r * 0.9, 3), (r, 1), (r, -4)], 20)
        N = normals(self.b.cabin, P)[0]
        self.sc.sheet("HatchLock", self.frame_at(P[0], N, (0, -1, 0))(V), F, "badge", "Badges", N)

    def plate(self):
        p = "plate."
        W, H, h = (self.c.n(p + k) for k in ("width", "height", "h"))
        put = self.frame_at(np.array([self.tub, 0, h]), np.array([1.0, 0, 0]), (0, -1, 0))
        up = lambda z: (lambda V: put(V + [0, 0, z]))
        self.slab("PlateHolder", (W + 12, H + 12, 8), put, "plastic", "Trim", 10)
        self.slab("Plate", (W, H, 2.4), up(8), "plateWhite", "Trim", 8, 0.8)
        V, F = self.text_mesh(self.c.text(p + "text"), self.c.n(p + "textWidth"), self.c.n(p + "textHeight"), 1.2)
        self.sc.hard("PlateText", up(10.2)(V), F, "plateInk", "Trim", angle=20)

    # ---------------------------------------------------------------- wing, handles, small parts
    def wing(self):
        S = "wing."
        sec = self.c.arr(S + "section")
        half, start, drop, shift = (self.c.n(S + k) for k in ("halfWidth", "endFrom", "endDrop", "endShift"))
        crown = lambda w: self.b.roof_crown * (np.minimum(np.abs(w), start) / 1000) ** 2
        s0, s1 = sec[:, 0].min(), sec[:, 0].max()
        mid = sec[:, 1].mean()

        def at(w):
            t = max(0.0, (abs(w) - start) / (half - start))
            q = sec.copy()
            slim = 1 - 0.25 * t ** 3
            q[:, 0] = s0 + (q[:, 0] - s0) * (1 - 0.16 * t ** 2) + shift * t ** 2
            q[:, 1] = mid + (q[:, 1] - mid) * slim - crown(w) - drop * t ** 2.2
            return np.c_[q[:, 0], np.full(len(q), w), q[:, 1]]
        ws = np.concatenate([np.linspace(-half, -start, 14), np.linspace(-start, start, 12)[1:-1], np.linspace(start, half, 14)])
        G = np.array([at(w) for w in ws])
        n = len(sec)
        F = grid_faces(len(ws), n, wrap_cols=True) + [tuple(range(n)), tuple(range(len(ws) * n - n, len(ws) * n))]
        self.sc.hard("Wing", G.reshape(-1, 3), F, "paint", "Body", angle=32)
        a, b, thick = (self.c.n(S + "foot." + k) for k in ("from", "to", "thickness"))
        for i, w in enumerate([*self.c.nums(S + "feet"), -(half - 46), half - 46]):
            u = np.linspace(0, 2 * np.pi, 20, endpoint=False)
            x, y = np.cos(u), np.sin(u)
            low = np.c_[(a + b) / 2 + x * (b - a) / 2, w + y * thick / 2]
            P = self.sh.top.lift(low) - [0, 0, 5]
            under = at(w)
            k = int(np.argmax(under[:, 0]))
            lower = under[k:]
            o = np.argsort(lower[:, 0])
            top = np.interp(low[:, 0], lower[o, 0], lower[o, 2]) + 5
            Q = np.c_[low[:, 0] + 8, w + (low[:, 1] - w) * 0.8, np.maximum(top, P[:, 2] + 2)]
            self.sc.hard(f"WingFoot{i}", np.vstack([P, Q]), grid_faces(2, 20, wrap_cols=True), "gloss", "Trim", angle=50)
        W, lo, hi = (self.c.n(S + "light." + k) for k in ("width", "low", "high"))
        w = np.linspace(-W / 2, W / 2, 9)
        P = np.array([[(s1 + 0.6, x, h - crown(x)) for h in (lo, hi)] for x in w]).reshape(-1, 3)
        self.sc.sheet("WingLight", P, grid_faces(9, 2), "tailRed", "Lights", (1, 0, 0))

    def handles(self):
        H = "handle."
        s, h, L, T, r, proud, at, up = (self.c.n(H + k) for k in ("s", "h", "length", "height", "corner", "proud", "flapFrom", "flapProud"))
        rect = lambda a, b, c, d, r: self.sh.side.lift(spaced(round_corners([(a, c, r), (b, c, r), (b, d, r), (a, d, r)], 4), 22, True))
        a, b, c, d = s - L / 2, s + L / 2, h - T / 2, h + T / 2
        frame, inner = rect(a, b, c, d, r), rect(a + 9, b - 9, c + 9, d - 9, r * 0.6)
        flap = rect(a + 9 + (L - 18) * at, b - 10, c + 10, d - 10, r * 0.5)
        P = self.m.panel
        self.two("HandleFrame", P(self.sh.side, frame, [inner], gap=0, flange=8, offset=proud, edge=60, rows=()), "plastic", "Trim")
        self.two("HandleCup", P(self.sh.side, inner, gap=0, flange=0, offset=1.8, edge=40, rows=()), "gapDark", "Trim")
        self.two("HandleFlap", P(self.sh.side, flap, gap=0, flange=8, offset=up, edge=60, rows=()), "plastic", "Trim")

    def cowl(self):
        drop, tuck, under = (self.c.n("cowl." + k) for k in ("drop", "tuck", "underScreen"))
        front = np.vstack([self.c.arr("outlines.hoodRear"), self.c.arr("outlines.wingRear")[1:]])
        low = self.c.arr("outlines.screen")
        low = low[:int(np.argmax(low[:, 1])) + 1]
        end = float(front[-1, 1]) - 6
        half = np.concatenate([np.linspace(0, 660, 16), np.linspace(660, end, 6)[1:]])
        w = np.concatenate([-half[:0:-1], half])
        a = np.interp(np.abs(w), front[:, 1], front[:, 0])
        pillar = self.c.arr("outlines.pillar")[0]
        back = np.vstack([low, [pillar[0] + 6, pillar[1]], [front[-1, 0] + 4, end + 6]])
        b = np.maximum(np.interp(np.abs(w), back[:, 1], back[:, 0]), a + 6)
        top = lambda s, f: f.lift(np.c_[s, w])
        A, B = top(a, self.sh.top_nose), top(b, self.sh.top)
        rows = [A - np.c_[np.full(len(w), tuck), w * 0, np.full(len(w), drop + 2)], A - [0, 0, drop], (A * 0.45 + B * 0.55) - [0, 0, drop * 0.7], B + [6, 0, -under]]
        # at its ends it sinks below both the wing and the foot of the pillar
        k = smoothstep((np.abs(w) - 655) / 50)
        for q in rows:
            low = np.minimum(top(q[:, 0], self.sh.top_nose)[:, 2], np.maximum(top(q[:, 0], self.sh.top)[:, 2], 700)) - drop - 3
            q[:, 2] = q[:, 2] * (1 - k) + np.minimum(q[:, 2], low) * k
        G = np.stack(rows, 1)
        self.sc.sheet("Cowl", G.reshape(-1, 3), grid_faces(*G.shape[:2]), "plastic", "Trim", (0, 0, 1), 60)

    def wipers(self):
        self.wiper("WiperA", "front", self.sh.screen_view)
        self.wiper("WiperB", "front2", self.sh.screen_view)
        self.wiper("WiperRear", "rear", self.sh.top)

    def small_parts(self):
        s, w, r = (self.c.n("washers." + k) for k in ("s", "w", "radius"))
        for tag, k in (("_L", 1), ("_R", -1)):
            P = self.sh.top_nose.lift(np.array([[s, w * k]]))
            V, F = lathe([(0, 7), (r * 0.6, 6), (r, 2), (r, -3)], 12)
            self.sc.sheet("Washer" + tag, self.frame_at(P[0], normals(self.b.nose, P)[0], (0, 1, 0))(V), F, "rubber", "Trim", (0, 0, 1), 50)
        s, h, L, T, proud = (self.c.n("lamps.repeater." + k) for k in ("s", "h", "length", "height", "proud"))
        P = self.sh.side_nose.lift(np.array([[s, h]]))
        put = self.frame_at(P[0], normals(self.b.nose, P)[0], (1, 0, 0))
        for tag, k in (("_L", 1), ("_R", -1)):
            self.slab("Repeater" + tag, (L, T, proud), lambda V, k=k: put(V) * [1, k, 1], "frontAmber", "Lights", 5, 3)
        s, w, L, r, lean = (self.c.n("antenna." + k) for k in ("s", "w", "length", "radius", "lean"))
        A = self.sh.top.lift(np.array([[s, w]]))[0]
        d = np.array([math.sin(math.radians(lean)), 0, math.cos(math.radians(lean))])
        V, F = lathe([(15, -8), (14, 4), (8, 14), (r + 1.5, 26), (r, 34), (r * 0.8, L - 3), (0, L)], 12)
        self.sc.sheet("Antenna", self.frame_at(A, d, (0, 1, 0))(V), F, "rubber", "Trim", lambda c: c - A - d * ((c - A) @ d) + d * 0.2, 60)

    def tow_strap(self):
        w, width, thick = (self.c.n("towStrap." + k) for k in ("w", "width", "thickness"))
        line = self.c.arr("towStrap.loop")
        t = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
        q = np.linspace(0, t[-1], 26)
        line = np.c_[Curve(np.c_[t, line[:, 0]], 7)(q), Curve(np.c_[t, line[:, 1]], 7)(q)]
        d = np.gradient(line, axis=0)
        n = np.c_[-d[:, 1], d[:, 0]] / np.linalg.norm(d, axis=1, keepdims=True) * thick / 2
        G = np.array([[(p[0] + e * m[0], w + k * width / 2, p[1] + e * m[1]) for e, k in ((1, 1), (1, -1), (-1, -1), (-1, 1))] for p, m in zip(line, n)])
        self.sc.hard("TowStrap", G.reshape(-1, 3), grid_faces(len(q), 4, wrap_cols=True) + [(0, 1, 2, 3), tuple(range(100, 104))], "strap", "Trim", angle=50)

    def underbody(self):
        u = "underbody."
        h, hw, sw, a, b, s0, s1 = (self.c.n(u + k) for k in ("h", "halfWidth", "sillHalfWidth", "front", "rear", "sillFrom", "sillTo"))
        V, F = [(a, -hw, h), (b, -hw, h), (b, hw, h), (a, hw, h)], [(0, 1, 2, 3)]
        for k in (1, -1):
            n = len(V)
            V += [(s0, k * hw, h), (s1, k * hw, h), (s1, k * sw, h), (s0, k * sw, h)]
            F.append((n, n + 1, n + 2, n + 3))
        self.sc.sheet("Underbody", np.array(V, float), F, "gapDark", "Underside", (0, 0, -1))
