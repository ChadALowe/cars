"""Everything bolted on: bumpers, arches, grille, lamps, badges, mirrors, wipers."""
import math
import bpy
import numpy as np
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt
from .body import offset_line
from .mesher import Geo, clean, grid_faces, inside, round_corners, spaced, sweep, winding, _miter
from .surface import Curve, normals

FLIP = np.array([1, -1, 1.0])


def lathe(profile, segments, start=0.0, turn=2 * math.pi):
    """(radius, z) profile turned round z. Returns local x, y, z points and faces."""
    pr = np.asarray(profile, float)
    full = abs(turn - 2 * math.pi) < 1e-6
    k = segments if full else segments + 1
    a = start + np.arange(k) * turn / segments
    V = np.stack([np.outer(np.cos(a), pr[:, 0]), np.outer(np.sin(a), pr[:, 0]), np.tile(pr[:, 1], (k, 1))], -1)
    return V.reshape(-1, 3), grid_faces(k, len(pr), wrap_rows=full)


def strokes(line, width):
    """Mitred outline of a stroked open line."""
    p = np.asarray(line, float)
    t = np.diff(p, axis=0)
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    n = np.c_[-t[:, 1], t[:, 0]]
    m = np.vstack([n[:1], (n[:-1] + n[1:]) / (1 + np.sum(n[:-1] * n[1:], 1, keepdims=True)), n[-1:]])
    return np.vstack([p + m * width / 2, (p - m * width / 2)[::-1]])


class Trim:
    def __init__(self, cfg, mesher, scene, shell):
        self.c, self.m, self.sc, self.sh, self.b = cfg, mesher, scene, shell, shell.b
        self.wb = cfg.n("dimensions.wheelbase")

    def pair(self, name, V, F, mat, col="Trim", **k):
        V = np.asarray(V, float)
        return self.sc.hard(name + "_L", V, F, mat, col, **k), self.sc.hard(name + "_R", V * FLIP, F, mat, col, **k)

    def build(self):
        for part in (self.gutters, self.arches, self.skirts, self.strips, self.front_bumper, self.rear_bumper, self.grille,
                     self.tail_lamps, self.plate, self.badges, self.mirrors, self.handles, self.vents, self.cowl, self.wipers,
                     self.roof_bits, self.exhaust, self.fuel_flap, self.underbody, self.wheelhouses):
            part()

    # ---------------------------------------------------------------- edges
    def gutters(self):
        P = self.sh.side.lift(self.sh.gutter_line)
        N = normals(self.b.cabin, P)
        V, F = sweep(P, N, [(-8, -5), (-8, 2), (-5, 6.5), (0, 8), (5, 6.5), (8, 2), (8, -5)])
        self.pair("Gutter", V, F, "plastic", angle=60)

    def _polar(self, key, cs, ch, ang):
        p = spaced(self.c.arr("outlines." + key), 8)
        a = np.arctan2(p[:, 1] - ch, -(p[:, 0] - cs))
        a = np.where(a < -math.pi / 2, a + 2 * math.pi, a)
        r = np.hypot(p[:, 0] - cs, p[:, 1] - ch)
        o = np.argsort(a)
        return np.interp(ang, a[o], r[o])

    def arches(self):
        A = "arches."
        ch = self.c.n("wheel.tyreRadius")
        lip = Curve(self.c.pts(A + "lipWidth"), 30)
        step, bulge, back, over = (self.c.n(A + k) for k in ("step", "bulge", "returnDepth", "overBumper"))
        for name, cs, front in (("FrontArch", 0.0, True), ("RearArch", self.wb, False)):
            ko, ki = name[0].lower() + name[1:] + "Outer", name[0].lower() + name[1:] + "Inner"
            # angle 0 points forward along the car, 90 up, 180 back
            ang = np.radians(np.arange(-15.5, 195.6, self.c.n(A + "angleStep")))
            ro, ri = self._polar(ko, cs, ch, ang), self._polar(ki, cs, ch, ang)
            rows = []
            for a, o, i in zip(ang, ro, ri):
                d = np.array([-math.cos(a), math.sin(a)])
                so, ho = cs + d[0] * o, ch + d[1] * o
                body = float(self.b.side(np.array([so]), np.array([ho]))[0])
                near_bumper = (d[0] < 0) == front and ho < (self.c.pts("outlines.fenderBottomFront")[0][1] + 8)
                w0 = max(body, over - step) if near_bumper else body
                hi = ch + d[1] * i
                w1 = max(float(lip(hi)), w0 + step + 2)
                ring = [(o, w0 - 6), (o, w0 + step * 0.6), (o - 2, w0 + step)]
                for t in np.linspace(0.12, 1, 8):
                    e = math.sin(t * math.pi / 2) ** bulge if t < 1 else 1.0
                    ring.append((o - 2 + (i + 5 - o + 2) * t, w0 + step + (w1 - w0 - step) * e))
                ring += [(i + 1.5, w1 - 1.5), (i, w1 - 5), (i + 1, w1 - 18), (i + 5, w1 - back)]
                rows.append([(cs + d[0] * r, w, ch + d[1] * r) for r, w in ring])
            G = np.array(rows)
            G[..., 2] = np.maximum(G[..., 2], self.c.n(A + "foot"))
            V, F = G.reshape(-1, 3), grid_faces(*G.shape[:2])
            out = lambda c, cs=cs: np.array([c[0] - cs, 0, c[2] - ch]) * 0.002 + np.array([0, 1.0, 0])
            for tag, k in (("_L", 1), ("_R", -1)):
                self.sc.sheet(name + tag, V * [1, k, 1], F, "plastic", "Trim",
                              lambda c, k=k, out=out: out(c) * [1, k, 1] if abs(c[1]) > 760 else np.array([cs - c[0], 0, ch - c[2]]), 38)
            # wheel well: a dark drum behind the arch
            R, w_in = self.c.n(A + "wellRadius"), self.c.n(A + "wellInner")
            a2 = np.radians(np.arange(-14, 195, 8.0))
            prof = [(R + 4, 790), (R + 2, 700), (R, w_in), (R * 0.5, w_in), (0, w_in)]
            G = np.array([[(cs - math.cos(a) * r, w, ch + math.sin(a) * r) for r, w in prof] for a in a2])
            low = self.c.n("underbody.h")
            G[..., 2] = np.maximum(G[..., 2], low)
            V, F = G.reshape(-1, 3), grid_faces(*G.shape[:2])
            n0 = len(V)
            V = np.vstack([V, [(cs - R, w_in, ch), (cs + R, w_in, ch), (cs + R, w_in, low), (cs - R, w_in, low)]])
            F.append((n0, n0 + 1, n0 + 2, n0 + 3))
            for tag, k in (("_L", 1), ("_R", -1)):
                self.sc.sheet(name.replace("Arch", "Well") + tag, V * [1, k, 1], F, "gapDark", "Underside",
                              lambda c, k=k: np.array([cs - c[0], 200.0 * k, ch - c[2]]), 60)

    def skirts(self):
        s = np.arange(self.c.n("skirt.from"), self.c.n("skirt.to") + 1, 40.0)
        ref = self.c.pts("outlines.doorRear")[0][1]
        w = self.b.side(s, np.full(len(s), ref))
        prof = self.c.arr("skirt.profile")
        G = np.array([[(a, b + o, h) for o, h in prof] for a, b in zip(s, w)])
        V, F = G.reshape(-1, 3), grid_faces(*G.shape[:2])
        F += [tuple(range(len(prof))), tuple(range(len(V) - len(prof), len(V)))]
        self.pair("Skirt", V, F, "plastic", angle=30)

    def _arch_s(self, key, heights, rear_side):
        p = spaced(self.c.arr("outlines." + key), 6)
        top = int(np.argmax(p[:, 1]))
        q = p[top:] if rear_side else p[:top + 1]
        o = np.argsort(q[:, 1])
        return np.interp(heights, q[o, 1], q[o, 0])

    def strips(self):
        lo, hi, depth, gap, red = (self.c.n("strip." + k) for k in ("low", "high", "depth", "endGap", "stripeHeight"))
        mid = (lo + hi) / 2
        section = [(lo, -2), (lo, depth - 3), (lo + 3, depth), (mid - red, depth), (mid - red + 1, depth - 2),
                   (mid + red - 1, depth - 2), (mid + red, depth), (hi - 3, depth), (hi, depth - 3), (hi, -2)]
        hs, off = np.array([p[0] for p in section]), np.array([p[1] for p in section])
        front_gap = np.interp(hs, *self.c.arr("outlines.doorFront")[::-1, ::-1].T)
        r = self.c.arr("outlines.doorRear")
        rear_gap = np.interp(hs, r[:, 1], r[:, 0])
        runs = {"StripWing": (self._arch_s("frontArchOuter", hs, True) + 3, front_gap - gap / 2),
                "StripDoor": (front_gap + gap / 2, rear_gap - gap / 2),
                "StripQuarter": (rear_gap + gap / 2, self._arch_s("rearArchOuter", hs, False) - 3)}
        for name, (a, b) in runs.items():
            k = max(3, int((b - a).max() / 60) + 1)
            G = []
            for t in np.linspace(0, 1, k):
                s = a + (b - a) * t
                G.append(np.c_[s, self.b.side(s, hs) + off, hs])
            G = np.array(G)
            V, F = G.reshape(-1, 3), grid_faces(*G.shape[:2])
            n = len(section)
            F += [tuple(range(n)), tuple(range(len(V) - n, len(V)))]
            self.pair(name, V, F, "plastic", angle=30)
            hr = np.array([mid - red / 2, mid + red / 2])
            R = []
            for t in np.linspace(0, 1, k):
                s = np.interp(hr, hs, a) * (1 - t) + np.interp(hr, hs, b) * t
                R.append(np.c_[s, self.b.side(s, hr) + depth - 0.6, hr])
            R = np.array(R).reshape(-1, 3)
            for tag, q in (("_L", 1), ("_R", -1)):
                self.sc.sheet(name + "Red" + tag, R * [1, q, 1], grid_faces(k, 2), "redStripe", "Trim", (0, q, 0))

    # ---------------------------------------------------------------- bumpers
    def _plan(self, key):
        """Smooth line round the car seen from above: t in mm from the centre, positive on the left."""
        p = self.c.arr(f"bumpers.{key}.plan")
        full = np.vstack([p[:0:-1] * [1, -1], p])
        t = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(full, axis=0), axis=1))])
        t -= t[len(p) - 1]
        sm = self.c.n(f"bumpers.{key}.smooth")
        S, W = Curve(np.c_[t, full[:, 0]], sm), Curve(np.c_[t, full[:, 1]], sm)

        def at(q, inset):
            q = np.asarray(q, float)
            ds, dw = S(q + 2) - S(q - 2), W(q + 2) - W(q - 2)
            L = np.hypot(ds, dw)
            sign = 1 if key == "front" else -1
            return S(q) + sign * dw / L * inset, W(q) - sign * ds / L * inset
        tuck = Curve(self.c.pts(f"bumpers.{key}.valanceTuck"), 0.08, 0.005)
        return at, t[-1], (lambda q: tuck(np.abs(q) / t[-1])), W

    def _band(self, key, prof, tuck=False, step=34.0, trim=0.0):
        at, end, tk, _ = self._plan(key)
        q = np.linspace(-end + trim, end - trim, int(2 * end / step))
        rows = []
        for t in q:
            k = float(tk(t)) if tuck else 1.0
            s, w = at(np.full(len(prof), t), prof[:, 0] * k)
            rows.append(np.c_[s, w, prof[:, 1]])
        return np.array(rows)

    def _patch(self, key, prof_key, h_rows, w_of_h, lift, name, mat, tuck, nu=9, toward=None):
        """Patch on a bumper face between two half widths at each height."""
        at, end, tk, W = self._plan(key)
        prof = self.c.arr(f"bumpers.{key}.{prof_key}")
        o = np.argsort(prof[:, 1], kind="stable")
        t_line = np.linspace(-end, end, 900)
        w_line = W(t_line)
        inc = np.maximum.accumulate(w_line)
        rows = []
        for h in h_rows:
            w0, w1 = w_of_h(h)
            t = np.interp(np.linspace(w0, w1, nu), inc, t_line)
            k = tk(t) if tuck else np.ones(nu)
            face = prof[o]
            keep = face[:, 0] < 150
            inset = np.interp(h, face[keep, 1], face[keep, 0])
            s, w = at(t, inset * k - lift)
            rows.append(np.c_[s, w, np.full(nu, h)])
        G = np.array(rows)
        d = (-1, 0, 0) if key == "front" else (1, 0, 0)
        return self.sc.sheet(name, G.reshape(-1, 3), grid_faces(*G.shape[:2]), mat, "Lights" if mat not in ("gapDark", "plastic") else "Trim", toward or d, 50)

    def _bumper(self, key):
        for part, prof_key, tuck in (("Bumper", "profile", False), ("Valance", "valance", True)):
            G = self._band(key, self.c.arr(f"bumpers.{key}.{prof_key}"), tuck)
            if key == "rear" and tuck:
                e = "bumpers.rear.exhaustCut."
                at, width, tall = (self.c.n(e + k) for k in ("at", "width", "height"))
                low = G[..., 2].min()
                d = np.clip(1 - ((G[..., 1] - at) / (width / 2)) ** 2, 0, 1)
                G[..., 2] = np.maximum(G[..., 2], low + tall * np.sqrt(d))
            V, F = G.reshape(-1, 3), grid_faces(*G.shape[:2])
            sg = -1 if key == "front" else 1
            mid = np.array([(-520.0 if key == "front" else 2960.0), 0, 0])
            face = lambda c, mid=mid: np.array([c[0] - mid[0], c[1] * 0.6, 0]) + np.array([0, 0, 260.0 if c[2] > 515 else (-160.0 if c[2] < 250 else 0)])
            self.sc.sheet(key.capitalize() + part, V, F, "plastic", "Trim", face, 34)
        h, hh = self.c.n(f"bumpers.{key}.stripeAt"), self.c.n("bumpers.stripeHeight")
        prof = self.c.arr(f"bumpers.{key}.profile")
        ins = np.interp([h - hh / 2, h + hh / 2], prof[::-1, 1], prof[::-1, 0]) - 1.2
        G = self._band(key, np.c_[ins, [h - hh / 2, h + hh / 2]], trim=40)
        self.sc.sheet(key.capitalize() + "BumperRed", G.reshape(-1, 3), grid_faces(*G.shape[:2]), "redStripe", "Trim",
                      lambda c: np.array([-1.0 if key == "front" else 1.0, c[1] * 0.004, 0]), 60)

    def front_bumper(self):
        self._bumper("front")
        B = "bumpers.front."
        (w0, h1, _), (w1, h0, _) = self.c.pts(B + "indicator")
        fog = self.c.arr(B + "fog")
        for tag, k in (("_L", 1), ("_R", -1)):
            span = lambda a, b, k=k: (a, b) if k > 0 else (-b, -a)
            self._patch("front", "profile", np.linspace(h0 - 5, h1 + 5, 6), lambda h: span(w0 - 6, w1 + 6), 1.0, "IndicatorFrame" + tag, "gapDark", False)
            self._patch("front", "profile", np.linspace(h0, h1, 6), lambda h: span(w0, w1), 3.0, "FrontIndicator" + tag, "frontAmber", False)
            f_in = lambda h: np.interp(h, [fog[3][1], fog[0][1]], [fog[3][0], fog[0][0]])
            f_out = lambda h: np.interp(h, [fog[2][1], fog[1][1]], [fog[2][0], fog[1][0]])
            hs = np.linspace(fog[3][1], fog[0][1], 6)
            self._patch("front", "valance", np.linspace(hs[0] - 7, hs[-1] + 7, 6), lambda h: span(f_in(h) - 8, f_out(h) + 8), 1.0, "FogFrame" + tag, "gapDark", True)
            self._patch("front", "valance", hs, lambda h: span(f_in(h), f_out(h)), 3.0, "FogLamp" + tag, "fogGlass", True)
        q = self.c.arr(B + "intake")
        half = lambda h: np.interp(h, [q[2][1], q[1][1]], [q[2][0], q[1][0]])
        hs = np.linspace(q[2][1], q[1][1], 5)
        self._patch("front", "valance", hs, lambda h: (-half(h), half(h)), 1.0, "Intake", "gapDark", True, nu=25)
        mid = (hs[0] + hs[-1]) / 2
        for i, (a, b) in enumerate(((mid - 4, mid + 4), (hs[0], hs[0] + 5), (hs[-1] - 5, hs[-1]))):
            self._patch("front", "valance", np.array([a, b]), lambda h: (-half(h), half(h)), 7.0, f"IntakeBar{i}", "plastic", True, nu=25)
        for i, w in enumerate(self.c.nums(B + "intakePosts")):
            self._patch("front", "valance", hs, lambda h, w=w: (w - 5, w + 5), 7.5, f"IntakePost{i}", "plastic", True, nu=2)

    def rear_bumper(self):
        self._bumper("rear")

    # ---------------------------------------------------------------- front face
    def face(self, w, h, inset=0.0):
        """Point and normal on the plain nose face (before the corners are rounded)."""
        w, h = np.broadcast_arrays(np.asarray(w, float), np.asarray(h, float))
        s = self.b.nose_s(w, h)
        sw = (self.b.nose_s(w + 2, h) - self.b.nose_s(w - 2, h)) / 4
        sh = (self.b.nose_s(w, h + 2) - self.b.nose_s(w, h - 2)) / 4
        N = np.stack([-np.ones_like(s), sw, sh], -1)
        N /= np.linalg.norm(N, axis=-1, keepdims=True)
        return np.stack([s, w, h], -1) - N * inset, N

    def frame_at(self, C, N, right):
        """Local x, y, z -> car space, with z along the normal and x along `right`."""
        r = np.asarray(right, float) - N * (np.asarray(right, float) @ N)
        r /= np.linalg.norm(r)
        up = np.array([0, 0, 1.0]) - N * N[2]
        up -= r * (up @ r)
        up /= np.linalg.norm(up)
        return lambda V: C + np.outer(V[:, 0], r) + np.outer(V[:, 1], up) + np.outer(V[:, 2], N)

    def grille(self):
        g = "grille."
        (w1, h1, r), (_, h0, _) = self.c.pts(g + "outer")
        frame, red, inset, back = (self.c.n(g + k) for k in ("frame", "stripe", "inset", "back"))
        flat = spaced(round_corners([(w1, h1, r), (w1, h0, r), (-w1, h0, r), (-w1, h1, r)], 7), 26, True)
        P, N = self.face(flat[:, 0], flat[:, 1])
        c = np.array([0, 0, (h0 + h1) / 2])

        def ring(name, prof, mat):
            V, F = sweep(P, N, prof, closed=True)
            if abs(V.reshape(len(P), -1, 3)[0, 2, 1]) > abs(P[0, 1]) and prof[2][0] > 0:
                V, F = sweep(P, N, prof, closed=True, flip=True)
            self.sc.hard(name, V, F, mat, "Trim", angle=40)
        ring("GrilleFrame", [(0, -34), (0, 3), (frame * 0.75, 6), (frame, 4), (frame, -34)], "plastic")
        ring("GrilleRed", [(frame, -6), (frame, 4.5), (frame + red, 4.5), (frame + red, -6)], "redStripe")
        ring("GrilleInner", [(frame + red, -30), (frame + red, 3), (frame + red + 5, 1), (frame + red + 5, -30)], "plastic")
        ww, hh = np.meshgrid(np.linspace(-w1, w1, 21), np.array([h0, h1]), indexing="ij")
        B, _ = self.face(ww.ravel(), hh.ravel(), back)
        self.sc.sheet("GrilleBack", B, grid_faces(21, 2), "gapDark", "Trim", (-1, 0, 0))
        # closed in all round as well, so no daylight shows over or under the back
        rim = [self.face(flat[:, 0], flat[:, 1], d)[0] for d in (self.c.n(g + "tray"), back)]
        self.sc.sheet("GrilleTray", np.stack(rim, 1).reshape(-1, 3), grid_faces(len(flat), 2, wrap_rows=True), "gapDark", "Trim",
                      lambda p: np.array([0, -p[1], c[2] - p[2]]))
        lw, lh, bez, lens, bowl, dome = (self.c.n(g + "lamp." + k) for k in ("w", "h", "bezel", "lens", "bowlDepth", "dome"))
        tall = self.c.n(g + "slatHeight")
        geo_v, geo_f, base = [], [], 0
        for h in np.linspace(self.c.n(g + "slatLow"), self.c.n(g + "slatHigh"), self.c.i(g + "slats")):
            reach = math.sqrt(max(bez ** 2 - (h - lh) ** 2, 0))
            inner = lw - reach - 2 if reach else w1 - frame
            for a, b in ((-inner, inner),):
                w = np.linspace(a, b, 23)
                rows = []
                for dz, dh in ((0, 0), (1, tall * 0.8), (7, tall), (34, tall * 0.7), (34, -1)):
                    q, _ = self.face(w, np.full(len(w), h - tall / 2 + dh), inset + dz)
                    rows.append(q)
                G = np.stack(rows, 1)
                f = grid_faces(len(w), 5, wrap_cols=True) + [tuple(range(5)), tuple(range(5 * len(w) - 5, 5 * len(w)))]
                geo_v.append(G.reshape(-1, 3))
                geo_f += [tuple(i + base for i in q) for q in f]
                base += len(w) * 5
        self.sc.hard("GrilleSlats", np.vstack(geo_v), geo_f, "plastic", "Trim", angle=30)
        n = 40
        for tag, k in (("_L", 1), ("_R", -1)):
            C, N1 = self.face(np.array([lw * k]), np.array([lh]))
            put = self.frame_at(C[0], N1[0], (0, 1, 0))
            for name, prof, mat, col in (
                ("LampBezel", [(lens - 1, -8), (lens - 1, 3), (lens + 3, 9), (bez - 2, 7), (bez + 2, 1), (bez + 2, -40)], "plastic", "Trim"),
                ("LampBowl", [(lens, -3), (lens - 4, -14), (lens * 0.82, -30), (lens * 0.6, -45), (lens * 0.36, -56), (18, -bowl), (0, -bowl)], "headBowl", "Lights"),
                ("LampBulb", [(0, -bowl + 34), (9, -bowl + 32), (13, -bowl + 24), (13, -bowl + 2)], "headBulb", "Lights"),
                ("LampGlass", [(lens, 0), (lens * 0.92, dome * 0.32), (lens * 0.75, dome * 0.62), (lens * 0.5, dome * 0.86), (lens * 0.25, dome * 0.97), (0, dome)], "headGlass", "Glass")):
                V, F = lathe(prof, n)
                Nk = N1[0]
                look = (lambda c, Nk=Nk: Nk) if name != "LampBulb" else (lambda c, C=C[0], Nk=Nk: c - (C - Nk * bowl))
                self.sc.sheet(name + tag, put(V), F, mat, col, look, 60 if name != "LampBezel" else 35)

    # ---------------------------------------------------------------- rear
    def tail_lamps(self):
        T = "tailLamp."
        loop, _ = self.sh.lamp_loop()
        uv = self.sh.corner.flat(loop)
        a, b = self.sh.corner.pivot
        to_u = lambda w: float(self.sh.corner.flat(self.sh.rear.lift(np.array([[w, 780.0]])))[0, 0])
        split, u_in, u_out = self.c.n(T + "split"), to_u(self.c.n(T + "reverseFrom")), to_u(self.c.n(T + "reverseTo"))

        def clip(poly, axis, value, keep_above):
            out = []
            for p, q in zip(poly, np.roll(poly, -1, 0)):
                ip, iq = ((p[axis] >= value) == keep_above), ((q[axis] >= value) == keep_above)
                if ip:
                    out.append(p)
                if ip != iq:
                    out.append(p + (q - p) * (value - p[axis]) / (q[axis] - p[axis]))
            return np.array(out)
        top, low = clip(uv, 1, split, True), clip(uv, 1, split, False)
        mid = clip(clip(low, 0, u_out, True), 0, u_in, False)
        parts = [("TailIndicatorOuter", clip(top, 0, u_out, False), "tailAmber"), ("TailIndicatorInner", clip(top, 0, u_out, True), "tailAmber"),
                 ("TailBrakeOuter", clip(low, 0, u_out, False), "tailRed"), ("TailReverse", mid, "tailWhite"), ("TailBrakeInner", clip(low, 0, u_in, True), "tailRed")]
        for name, poly, mat in parts:
            g = self.m.panel(self.sh.corner, self.sh.corner.lift(clean(poly, 2)), gap=self.c.n(T + "divider") / 2, offset=self.c.n(T + "proud"), flange=12, edge=60, rows=(11,))
            self.sc.smooth(name + "_L", g, mat, "Lights")
            self.sc.smooth(name + "_R", g.mirrored(), mat, "Lights")
        g = self.m.panel(self.sh.corner, loop, gap=0, flange=0, offset=-5, edge=80, rows=())
        self.sc.smooth("TailHousing_L", g, "plastic", "Trim")
        self.sc.smooth("TailHousing_R", g.mirrored(), "plastic", "Trim")

    def slab(self, name, size, put, mat, col, radius=6, bevel=2.0):
        """Rounded plate, local z from 0 to size[2]."""
        w, h, d = size
        o = round_corners([(-w / 2, -h / 2, radius), (w / 2, -h / 2, radius), (w / 2, h / 2, radius), (-w / 2, h / 2, radius)], 4)
        c = np.array([1 - 2 * bevel / w, 1 - 2 * bevel / h])
        n = len(o)
        V = np.vstack([np.c_[o, np.zeros(n)], np.c_[o, np.full(n, d - bevel)], np.c_[o * c, np.full(n, d)]])
        F = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)] + [(n + i, n + (i + 1) % n, 2 * n + (i + 1) % n, 2 * n + i) for i in range(n)]
        F += [tuple(range(n)), tuple(range(2 * n, 3 * n))]
        return self.sc.hard(name, put(V), F, mat, col, angle=35)

    def text_mesh(self, text, width, height, depth, bold=0.022):
        """Solid lettering centred on 0,0 and scaled to width x height."""
        cu = bpy.data.curves.new("t", "FONT")
        cu.body, cu.align_x, cu.align_y = text, "CENTER", "CENTER"
        cu.font = self.font
        cu.resolution_u, cu.fill_mode = 2, "NONE"
        ob = bpy.data.objects.new("t", cu)
        bpy.context.scene.collection.objects.link(ob)
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        P, ends = np.array([tuple(v.co)[:2] for v in me.vertices]), [sorted(e.vertices) for e in me.edges]
        bpy.data.objects.remove(ob)
        bpy.data.curves.remove(cu)
        bpy.data.meshes.remove(me)
        # some letters are made of pieces that overlap, like the bar of an A. Ink is always on the right of a piece's outline, so bold means moving it left
        loops, rims, start = [], [], 0
        for i, j in ends:
            if j - i > 1:                                      # the edge that closes an outline
                q = P[i:j + 1]
                q = q[np.linalg.norm(q - np.roll(q, 1, 0), axis=1) > 1e-6]
                d = np.roll(q, -1, 0) - q
                left = np.c_[-d[:, 1], d[:, 0]] / np.linalg.norm(d, axis=1, keepdims=True)
                both = left + np.roll(left, 1, 0)
                loops.append(q + bold * both / np.maximum((both * left).sum(1, keepdims=True), 0.5))
                rims += [(start + k, start + (k + 1) % len(q)) for k in range(len(q))]
                start += len(q)
        co, _, tris, _, _, _ = delaunay_2d_cdt([Vector(p) for p in np.vstack(loops)], rims, [], 0, 1e-6, True)
        co, tris = np.array([tuple(p) for p in co]), np.array(tris)
        tris = tris[sum(winding(q, co[tris].mean(1)) for q in loops) != 0]
        used, tris = np.unique(tris, return_inverse=True)
        co, tris, n = co[used], tris.reshape(-1, 3).tolist(), len(used)
        edges = {(a, b) for t in tris for a, b in zip(t, t[1:] + t[:1])}
        F = [tuple(t) for t in tris] + [tuple(n + i for i in t[::-1]) for t in tris] + [(b, a, n + a, n + b) for a, b in sorted(edges) if (b, a) not in edges]
        V = np.vstack([np.c_[co, np.ones(n)], np.c_[co, np.zeros(n)]])
        lo, hi = V.min(0), V.max(0)
        return (V - [*(lo + hi)[:2] / 2, 0]) * [width / (hi - lo)[0], height / (hi - lo)[1], depth], F

    @property
    def font(self):
        if not hasattr(self, "_font"):
            import glob
            import os
            roots = [bpy.utils.system_resource("DATAFILES", path="fonts")]
            hit = [f for r in roots for f in glob.glob(os.path.join(r, "Inter*"))]
            self._font = bpy.data.fonts.load(hit[0]) if hit else None
        return self._font

    def plate(self):
        p = "plate."
        depth = self.c.n(p + "recessDepth")
        loop = self.sh.loops["recess"]
        n = len(loop)
        N = normals(self.b.cabin, loop)
        c = loop.mean(0)
        A = loop - N * 1.0
        B = loop - [depth, 0, 0] + (c - loop) * [0, 0.03, 0.05]
        B[:, 0] = c[0] - depth - 6
        V = np.vstack([A, B, [[c[0] - depth - 6, 0, c[2]]]])
        F = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)] + [(n + i, n + (i + 1) % n, 2 * n) for i in range(n)]
        self.sc.sheet("PlateRecess", V, F, "paint", "Body", lambda q: np.array([60.0, 0, 0]) + (c - q) * [0, 1, 1], 40)
        W, H, h = (self.c.n(p + k) for k in ("width", "height", "h"))
        C = np.array([c[0] - depth - 5, 0, h])
        put = self.frame_at(C, np.array([1.0, 0, 0]), (0, -1, 0))
        self.slab("PlateHolder", (W + 12, H + 12, 5), put, "plastic", "Trim", 10)
        up = lambda z: (lambda V: put(V + [0, 0, z]))
        self.slab("Plate", (W, H, 2.4), up(5), "plateWhite", "Trim", 8, 0.8)
        V, F = self.text_mesh(self.c.text(p + "text"), self.c.n(p + "textWidth"), self.c.n(p + "textHeight"), 1.2)
        self.sc.hard("PlateText", up(7.2)(V), F, "plateInk", "Trim", angle=20)
        top = self.c.pts("outlines.plateRecess")[0]
        bar_h = top[1] - (h + H / 2) - 10
        bar = np.array([c[0] - depth + 6, 0, top[1] - bar_h / 2 - 3])
        self.slab("HatchHandle", (top[0] * 2 - 14, bar_h, 26), self.frame_at(bar, np.array([1.0, 0, 0]), (0, -1, 0)), "plastic", "Trim", 8, 5)
        lock = self.frame_at(bar + [26, 0, 0], np.array([1.0, 0, 0]), (0, -1, 0))
        V, F = lathe([(0, 3), (7, 3), (10, 1), (11, -2)], 20)
        self.sc.sheet("HatchLock", lock(V), F, "chrome", "Trim", (1, 0, 0))

    def roundel(self, name, put, R, relief, back):
        """Ring with V over W."""
        for part, prof in (("Ring", [(0.86, 0), (0.86, relief), (0.89, relief * 1.25), (0.97, relief * 1.25), (1.0, relief), (1.0, 0)]),):
            V, F = lathe([(r * R, z) for r, z in prof], 48)
            self.sc.sheet(name + part, put(V), F, "chrome", "Badges", self._out(put), 40)
        V, F = lathe([(0, 0.8), (0.87 * R, 0.8)], 48)
        self.sc.sheet(name + "Field", put(V), F, back, "Badges", self._out(put))
        t = 0.165
        for part, line in (("V", [(-0.43, 0.77), (0.0, -0.045), (0.43, 0.77)]),
                           ("W", [(-0.80, 0.34), (-0.40, -0.735), (0.0, 0.055), (0.40, -0.735), (0.80, 0.34)])):
            o = strokes(line, t)
            if part == "V":
                o[:, 1] = np.maximum(o[:, 1], 0.115)
            else:
                o[:, 1] = np.where(np.abs(o[:, 0]) < 0.2, np.minimum(o[:, 1], 0.05), o[:, 1])
            r = np.hypot(*o.T)
            o = o * np.minimum(1, 0.875 / np.maximum(r, 1e-6))[:, None]
            half = len(o) // 2
            quads = [(i, i + 1, 2 * half - 2 - i, 2 * half - 1 - i) for i in range(half - 1)]
            V = np.vstack([np.c_[o * R, np.zeros(len(o))], np.c_[o * R, np.full(len(o), relief)]])
            n = len(o)
            F = [tuple(i + n for i in q) for q in quads] + quads + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
            self.sc.hard(name + part, put(V), F, "chrome", "Badges", angle=30)

    @staticmethod
    def _out(put):
        z = put(np.array([[0, 0, 1.0]]))[0] - put(np.array([[0, 0, 0.0]]))[0]
        return z

    def badges(self):
        B = "badges."
        relief = self.c.n(B + "relief")
        C, N = self.face(np.array([0.0]), np.array([self.c.n(B + "front.h")]), -4)
        self.roundel("FrontBadge", self.frame_at(C[0], N[0], (0, 1, 0)), self.c.n(B + "front.radius"), relief, "plastic")
        P = self.sh.rear.lift(np.array([[0.0, self.c.n(B + "rear.h")]]))
        Nr = normals(self.b.cabin, P)
        self.roundel("RearBadge", self.frame_at(P[0], Nr[0], (0, -1, 0)), self.c.n(B + "rear.radius"), relief, "plastic")

        def letters(key, mat, name, place):
            k = B + key + "."
            V, F = self.text_mesh(self.c.text(k + "text"), self.c.n(k + "width"), self.c.n(k + "height"), relief)
            V[:, 0] += V[:, 1] * 0.16
            return place(V), F, mat, name
        gw, gh = self.c.n(B + "grilleText.w"), self.c.n(B + "grilleText.h")

        def on_grille(V):
            P, N = self.face(gw + V[:, 0], gh + V[:, 1], 4)
            return P + N * V[:, 2:3]
        V, F, *_ = letters("grilleText", "", "", on_grille)
        self.sc.hard("GrilleGTI", V, F, "redStripe", "Badges", angle=30)
        rw, rh = self.c.n(B + "rearText.w"), self.c.n(B + "rearText.h")

        def on_tail(V):
            P = self.sh.rear.lift(np.c_[rw - V[:, 0], rh + V[:, 1]])
            return P + normals(self.b.cabin, P) * V[:, 2:3]
        V, F, *_ = letters("rearText", "", "", on_tail)
        self.sc.hard("RearGolfGTI", V, F, "chrome", "Badges", angle=30)
        ss, sh = self.c.n(B + "sideText.s"), self.c.n(B + "sideText.h")
        for tag, k in (("_L", 1), ("_R", -1)):
            def on_wing(V, k=k):
                P = self.sh.side_nose.lift(np.c_[ss + k * V[:, 0], sh + V[:, 1]])
                return (P + normals(self.b.nose, P) * V[:, 2:3]) * [1, k, 1]
            V, F, *_ = letters("sideText", "", "", on_wing)
            self.sc.hard("SideGTI" + tag, V, F, "redStripe", "Badges", angle=30)

    # ---------------------------------------------------------------- small parts
    def mirrors(self, mat="plastic"):
        M = "mirror."
        s0, h0, reach, L, H, neck, lean, sq = (self.c.n(M + k) for k in ("s", "h", "reach", "length", "height", "neck", "sweep", "squareness"))
        root = float(self.b.side(np.array([s0]), np.array([h0]))[0]) - 6
        ts = [0, 0.05, 0.12, 0.2, 0.34, 0.55, 0.78, 0.9, 0.96, 0.99, 1.0]
        size = [neck, neck, neck * 1.25, 0.86, 0.96, 1.0, 1.0, 0.95, 0.84, 0.66, 0.4]
        n = 28
        rows = []
        for t, k in zip(ts, size):
            a = np.linspace(0, 2 * np.pi, n, endpoint=False)
            c, d = np.cos(a), np.sin(a)
            x = np.sign(c) * np.abs(c) ** (2 / sq) * L / 2 * k
            y = np.sign(d) * np.abs(d) ** (2 / sq) * H / 2 * k
            w = root + reach * t
            x = np.minimum(x, L / 2 * 0.86)                      # flat back for the glass
            rows.append(np.c_[s0 + lean * reach * t - 8 + x, np.full(n, w), h0 + y - (1 - k) * H * 0.18])
        G = np.array(rows)
        V, F = G.reshape(-1, 3), grid_faces(len(ts), n, wrap_cols=True) + [tuple(range(n)), tuple(range(len(rows) * n - n, len(rows) * n))]
        self.pair("Mirror", V, F, mat, angle=42)
        gw, gh = reach * 0.66, H * 0.8
        o = round_corners([(-gw / 2, -gh / 2, 16), (gw / 2, -gh / 2, 16), (gw / 2, gh / 2, 16), (-gw / 2, gh / 2, 16)], 6)
        wm = root + reach * 0.59
        back = lambda w: s0 + lean * (w - root) - 8 + L / 2 * 0.86 + 1.2
        V = np.array([(back(wm + x), wm + x, h0 + y) for x, y in o])
        for tag, k in (("_L", 1), ("_R", -1)):
            self.sc.sheet("MirrorGlass" + tag, V * [1, k, 1], [tuple(range(len(o)))], "mirrorGlass", "Trim", (1, 0, 0))
        g = self.m.panel(self.sh.side, self.sh.side.lift(spaced(round_corners(self.c.pts(M + "sail"), 5), 20, True)), gap=0, flange=8, offset=1.5, edge=90, rows=())
        self.sc.smooth("MirrorSail_L", g, "plastic", "Trim")
        self.sc.smooth("MirrorSail_R", g.mirrored(), "plastic", "Trim")

    def handles(self):
        H = "handle."
        s, h, L, T, proud = (self.c.n(H + k) for k in ("s", "h", "length", "height", "proud"))
        self.b.cup_depth, depth = 0, self.b.cup_depth                # the bar bridges the cup in the door
        line = np.c_[np.linspace(s - L / 2, s + L / 2, 13), np.full(13, h)]
        P = self.sh.side.lift(line)
        N = normals(self.b.cabin, P)
        prof = [(-T / 2, -2), (-T / 2, proud * 0.55), (-T / 2 + 6, proud), (T / 2 - 6, proud), (T / 2, proud * 0.55), (T / 2, -2)]
        ends = np.array([0.35, 0.8, 0.95] + [1.0] * 7 + [0.95, 0.8, 0.35])
        V, F = sweep(P, N, prof)
        V = V.reshape(13, 6, 3)
        V = P[:, None] + (V - P[:, None]) * np.stack([ends, ends, ends * 0 + 1], -1)[:, None]
        self.pair("Handle", V.reshape(-1, 3), F, "plastic", angle=40)
        C = self.sh.side.lift(np.array([[self.c.n(H + "lock"), h]]))
        N = normals(self.b.cabin, C)
        put = self.frame_at(C[0] + N[0] * proud, N[0], (1, 0, 0))
        V, F = lathe([(0, 1.4), (8, 1.4), (10, 0), (10, -3)], 16)
        for tag, k in (("_L", 1), ("_R", -1)):
            self.sc.sheet("DoorLock" + tag, put(V) * [1, k, 1], F, "chrome", "Trim", N[0] * [1, k, 1])
        self.b.cup_depth = depth

    def vents(self):
        v = "vents."
        a, b, w0, w1, slot = (self.c.n(v + k) for k in ("from", "to", "inner", "outer", "slot"))
        V, F, n = [], [], 0
        for k in (1, -1):
            for w in np.linspace(w0, w1, self.c.i(v + "count")):
                bow = 0.09 * (w / w1) ** 2 * (b - a) * 2
                q = np.array([(a + bow, w - slot / 2), (b + bow, w - slot / 2), (b + bow, w + slot / 2), (a + bow, w + slot / 2)])
                P = self.sh.top_nose.lift(q)
                V.append((P + normals(self.b.nose, P) * 0.9) * [1, k, 1])
                F.append((n, n + 1, n + 2, n + 3))
                n += 4
        self.sc.sheet("BonnetVents", np.vstack(V), F, "gapDark", "Trim", (0, 0, 1))

    def cowl(self):
        drop, tuck, under = (self.c.n("cowl." + k) for k in ("drop", "tuck", "underScreen"))
        w = np.linspace(-704, 704, 41)
        rear = self.c.arr("outlines.hoodRear")
        sh = np.interp(np.abs(w), rear[:, 1], rear[:, 0])
        sc = np.interp(np.abs(w), [p[0] for p in self.c.pts("outlines.screen")[::-1]][0:3], [p[1] for p in self.c.pts("outlines.screen")[::-1]][0:3])
        foot = lambda s: self.sh.b._slope(s, w, self.b.screen_foot, self.b.screen_head, self.b.screen_bow, self.b.screen_bulge)[0]
        rows = [np.c_[sh - tuck, w, self.b.hood(sh - tuck, w) - drop], np.c_[sh + 6, w, self.b.hood(sh, w) - drop],
                np.c_[(sh + sc) / 2 + 4, w, np.minimum(self.b.hood(sh, w), foot((sh + sc) / 2)) - drop * 0.6], np.c_[sc + 8, w, foot(sc + 8) - under]]
        for _ in range(4):                                     # its ends follow the pillars down instead of poking through
            rows[-1] -= normals(self.b.cabin, rows[-1]) * np.maximum(self.b.cabin(rows[-1]) + under, 0)[:, None]
        G = np.stack(rows, 1)
        self.sc.sheet("Cowl", G.reshape(-1, 3), grid_faces(*G.shape[:2]), "plastic", "Trim", (0, 0, 1), 60)
        # the small corner between wing, windscreen pillar and door, filled from just below
        grow, sink = self.c.n("cowl.cornerGrow"), self.c.n("cowl.cornerSink")
        P = np.vstack([self.sh.top_nose.lift(np.array([self.c.pts("outlines.wingRear")[1]], float)),
                       self.sh.screen_view.lift(np.array([self.c.pts("outlines.pillarFoot")[-1]], float)),
                       self.sh.side.lift(self.sh.gutter_line[:1])])
        n = np.cross(P[1] - P[0], P[2] - P[0])
        n *= np.sign(n[2]) / np.linalg.norm(n)
        P = P.mean(0) + (P - P.mean(0)) * grow - n * sink
        for tag, k in (("_L", 1), ("_R", -1)):
            self.sc.sheet("ScreenCorner" + tag, P * [1, k, 1], [(0, 1, 2)], "paint", "Body", (0, 0, 1))

    def wipers(self):
        for name, key, proj in (("WiperA", "front", self.sh.screen_view), ("WiperB", "front2", self.sh.screen_view), ("WiperRear", "rear", self.sh.rear)):
            self.wiper(name, key, proj)

    def wiper(self, name, key, proj):
        """Arm, blade and pivot between two points given in the flat coordinates of `proj`."""
        lift, blade = self.c.n("wipers.lift"), self.c.n("wipers.blade")
        a, b = np.array(self.c.pts(f"wipers.{key}.pivot")[0]), np.array(self.c.pts(f"wipers.{key}.tip")[0])
        P = proj.lift(a + (b - a) * np.linspace(0, 1, 15)[:, None])
        N = normals(self.b.cabin, P)
        up = np.interp(np.linspace(0, 1, 15), [0, 0.12, 0.6, 1], [lift, lift * 1.5, lift * 1.1, lift * 0.9])
        wide = np.interp(np.linspace(0, 1, 15), [0, 0.1, 0.5, 1], [1.3, 1.0, 0.75, 0.5])
        V, F = sweep(P[:12] + N[:12] * up[:12, None], N[:12], [(-6, -3), (-6, 2), (-3, 4), (3, 4), (6, 2), (6, -3)])
        V = V.reshape(12, 6, 3)
        c = (P[:12] + N[:12] * up[:12, None])[:, None]
        self.sc.hard(name + "Arm", (c + (V - c) * wide[:12, None, None]).reshape(-1, 3), F, "plastic", "Trim", angle=50)
        L = np.linalg.norm(b - a)
        lo = max(0.02, 1 - blade / L)
        Q = proj.lift(a + (b - a) * np.linspace(lo, 1.02, 13)[:, None] - np.array([0, 9.0]))
        M = normals(self.b.cabin, Q)
        V, F = sweep(Q, M, [(-3, -2), (-5, 9), (0, 13), (5, 9), (3, -2)])
        self.sc.hard(name + "Blade", V, F, "rubber", "Trim", angle=50)
        put = self.frame_at(P[0], N[0], (0, 1, 0))
        V, F = lathe([(0, lift + 9), (9, lift + 8), (13, lift + 2), (14, -4)], 18)
        self.sc.sheet(name + "Pivot", put(V), F, "plastic", "Trim", lambda c, o=P[0], N0=N[0]: c - o + N0 * 5, 50)

    def roof_bits(self):
        a, b = np.array([*self.c.pts("antenna.base")[0]]), np.array([*self.c.pts("antenna.tip")[0]])
        r = self.c.n("antenna.radius")
        A = self.sh.top.lift(np.array([[a[0], 0.0]]))[0]
        B = np.array([b[0], 0, b[1]])
        d = (B - A) / np.linalg.norm(B - A)
        put = self.frame_at(A, d, (0, 1, 0))
        L = np.linalg.norm(B - A)
        V, F = lathe([(17, -8), (16, 4), (9, 16), (r + 1.5, 30), (r, 40), (r * 0.6, L - 3), (0, L)], 12)
        self.sc.sheet("Antenna", put(V), F, "rubber", "Trim", lambda c: c - A - d * ((c - A) @ d) + d * 0.2, 60)
        S = "spoiler."
        sec, half, drop, shift, frm = self.c.arr(S + "section"), *(self.c.n(S + k) for k in ("halfWidth", "endDrop", "endShift", "endFrom"))
        s0, s1 = sec[:, 0].min(), sec[:, 0].max()
        rows = []
        for w in np.concatenate([np.linspace(-half, -frm, 14), np.linspace(-frm, frm, 14)[1:-1], np.linspace(frm, half, 14)]):
            t = max(0.0, (abs(w) - frm) / (half - frm))
            free = np.clip((sec[:, 0] - s0) / (s1 - s0), 0, 1) ** 1.5       # 0 on the roof, 1 at the trailing edge
            q = sec.copy()
            q[:, 0] += free * (shift * t - self.b.hatch_bow * (w / 1000) ** 2 * 0.6)
            q[:, 1] -= self.b.roof_crown * (w / 1000) ** 2 + free * drop * t * t
            rows.append(np.c_[q[:, 0], np.full(len(q), w), q[:, 1]])
        G = np.array(rows)
        n = G.shape[1]
        F = grid_faces(G.shape[0], n, wrap_cols=True) + [tuple(range(n)), tuple(range(len(rows) * n - n, len(rows) * n))]
        self.sc.hard("RoofLip", G.reshape(-1, 3), F, "plastic", "Trim", angle=34)

    def exhaust(self):
        e = "exhaust."
        w, h, r, s, L = (self.c.n(e + k) for k in ("w", "h", "radius", "s", "length"))
        put = self.frame_at(np.array([s, w, h]), np.array([1.0, 0, 0]), (0, -1, 0))
        V, F = lathe([(r * 0.9, -L), (r, -L + 5), (r, -3), (r - 1, 0), (r - 4, 0), (r - 5, -3), (r - 5, -60), (0, -60)], 28)
        self.sc.sheet("Exhaust", put(V), F, "steel", "Trim",
                      lambda c: (c - [c[0], w, h]) if np.hypot(c[1] - w, c[2] - h) > r - 2 else np.array([1.0, 0, 0]) * 40 - (c - [c[0], w, h]), 40)

    def fuel_flap(self, side=FLIP):
        f = "fuelFlap."
        s, h, z, r = (self.c.n(f + k) for k in ("s", "h", "size", "corner"))
        k = z / 2
        loop = spaced(round_corners([(s - k, h - k, r), (s + k, h - k, r), (s + k, h + k, r), (s - k, h + k, r)], 6), 18, True)
        P = self.sh.side.lift(loop)
        N = normals(self.b.cabin, P)
        V, F = sweep(P, N, [(-1.3, 0.5), (1.3, 0.5)], closed=True, close_profile=False)
        self.sc.sheet("FuelFlap", V * side, F, "gapDark", "Trim", side * [0, 1, 0])

    def wheelhouses(self):
        """Closed housing over each wheel: dark towards the wheel, trimmed towards the cabin at the back."""
        q = {k: self.c.n("wheelhouse." + k) for k in ("radius", "h", "low", "frontInner", "rearInner", "inset", "wall")}
        for name, cs, inner, sides in (("Front", 0.0, q["frontInner"], ((0, "gapDark", -1),)),
                                       ("Rear", self.c.n("dimensions.wheelbase"), q["rearInner"], ((0, "gapDark", -1), (q["wall"], "cabin", 1)))):
            for grow, mat, way in sides:
                R, a = q["radius"] + grow, np.linspace(0, np.pi, 17)
                line = np.vstack([[(cs - R, q["low"])], np.c_[cs - R * np.cos(a), q["h"] + R * np.sin(a)], [(cs + R, q["low"])]])
                n = len(line)
                out = self.b.side(line[:, 0], line[:, 1]) - q["inset"]
                roof = np.stack([np.c_[line[:, 0], w, line[:, 1]] for w in (np.full(n, inner - grow), out)], 1).reshape(-1, 3)
                wall = np.c_[line[:, 0], np.full(n, inner - grow), line[:, 1]]
                for tag, k in (("_L", 1), ("_R", -1)):
                    self.sc.sheet(f"Wheelhouse{name}{mat}{tag}", roof * [1, k, 1], grid_faces(n, 2), mat, "Underside",
                                  lambda c, cs=cs, way=way: way * np.array([c[0] - cs, 0, max(c[2] - q["h"], 0)]), 60)
                    self.sc.sheet(f"WheelhouseWall{name}{mat}{tag}", wall * [1, k, 1], [(i, i + 1, n - 2 - i, n - 1 - i) for i in range(n // 2 - 1)] + [(n // 2 - 1, n // 2, n // 2 + 1)], mat, "Underside",
                                  (0, -k * way, 0), 60)

    def underbody(self):
        u = "underbody."
        h, hw, sw, a, b = (self.c.n(u + k) for k in ("h", "halfWidth", "sillHalfWidth", "front", "rear"))
        s0, s1 = self.c.n("skirt.from"), self.c.n("skirt.to")
        V = [(a, -hw, h), (b, -hw, h), (b, hw, h), (a, hw, h)]
        F = [(0, 1, 2, 3)]
        for k in (1, -1):
            n = len(V)
            V += [(s0, k * hw, h), (s1, k * hw, h), (s1, k * sw, h), (s0, k * sw, h)]
            F.append((n, n + 1, n + 2, n + 3))
        self.sc.sheet("Underbody", np.array(V, float), F, "gapDark", "Underside", (0, 0, -1))
