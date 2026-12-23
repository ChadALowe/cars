"""Everything bolted onto the Integra: grille and meshes, lamps, signs, show plates, the double wing on its stands, skirts, mirrors and small parts."""
import math
import numpy as np
from crxkit.interior import tube
from golfkit.mesher import clean, distance, grid_faces, inside, round_corners, spaced, sweep
from golfkit.surface import Curve, normals
from golfkit.trim import FLIP, lathe
from suprakit.trim import Trim as Shared, smooth_line


class Trim(Shared):
    STALK = "plastic", "Trim"

    def build(self):
        for part in (self.grille, self.meshes, self.head_lamps, self.tail_lamps, self.high_light, self.badges, self.plates, self.grip, self.wing, self.skirts, self.mirrors, self.mirror_base, self.pillar_gap, self.handles, self.mouldings,
                     self.cowl, self.wipers, self.small_parts, self.exhaust, self.silencer, self.flap, self.underbody, self.wheelhouses):
            part()

    # helpers -----------------------------------------------------------------
    def on(self, proj, key, closed=True):
        """An outline of the settings, "s,w,h", evened out and laid on a sheet."""
        P = np.array(self.c.pts(key), float)
        return proj.snap(clean(spaced(P, self.sh.step, closed), 2, closed))

    def patch(self, name, proj, loop, mat, col, out, edge=40, mirror=True, flange=4):
        """A piece of a sheet between its outline and `out` millimetres outside the sheet."""
        g = self.m.panel(proj, loop, gap=0, flange=flange, offset=out, edge=edge, rows=())
        if mirror:
            self.two(name, g, mat, col)
        else:
            self.sc.smooth(name, g, mat, col)

    def ribs(self, name, key, opening, way):
        """Thin upright or level ribs across an opening of the front bumper, in front of its floor."""
        gap, wide, back = self.get(key, "ribGap", "ribWidth", "ribDepth")
        q, (x, y) = np.array(round_corners(self.c.pts(opening), 6)), ((0, 1) if way == "upright" else (1, 0))
        lo, hi = q[:, x].min(), q[:, x].max()
        V, F = [], []
        for c in np.arange(lo + gap / 2, hi, gap):
            a, b = q, np.roll(q, -1, 0)
            cut = (a[:, x] > c) != (b[:, x] > c)
            y0, y1 = np.sort((a[:, y] + (b[:, y] - a[:, y]) * (c - a[:, x]) / np.where(cut, b[:, x] - a[:, x], 1))[cut])[[0, -1]]
            for u, v in ((c - wide / 2, y0), (c + wide / 2, y0), (c + wide / 2, y1), (c - wide / 2, y1)):
                V.append((u, v) if x == 0 else (v, u))
            F.append(tuple(range(len(V) - 4, len(V))))
        P = self.sh.front.lift(np.array(V)) + [back, 0, 0]
        return P, F

    # front -------------------------------------------------------------------
    def grille(self):
        """A painted frame that runs from the bumper's seam back to the opening, the mesh in it, and a bar that carries the maker's sign."""
        n, tuck = self.c.i("grille.steps"), self.c.n("grille.shelf")
        A, B = self.sh.stretch(self.sh.line("seam"), n), self.sh.stretch(smooth_line(self.c.pts("grille.opening"), 12, 14), n)
        frame, across = self.c.arr("grille.frame"), B - A
        N, wide = np.cross(np.gradient((A + B) / 2, axis=0), across), np.linalg.norm(across, axis=1)
        N[0, 1] = 0                                                                  # both halves meet in the middle
        N *= np.sign((N * [-1, 0, 1]).sum(1, keepdims=True)) / np.linalg.norm(N, axis=1, keepdims=True)
        N *= (wide / wide[0])[:, None]                                               # the steps get finer where the frame gets narrower
        lap, deep, near = self.c.nums("grille.under")
        U = A - across / wide[:, None] * lap                                         # under the bumper's edge, so that no gap shows
        rows = np.stack([U - N * deep, U - N * near, A - N * near] + [A + across * f + N * out for f, out in frame] + [B + N * frame[-1, 1] + [tuck, 0, 0]], 1)
        whole = lambda G: np.concatenate([G[:0:-1] * FLIP, G])
        G = whole(rows)
        self.sc.sheet("GrilleFrame", G.reshape(-1, 3), grid_faces(*G.shape[:2]), "paint", "Body", (-1, 0, 1), 34)

        # the mesh hangs behind the bonnet's edge, and a dark shelf runs from the frame to it
        edge, (behind, below) = self.sh.line("bonnetFront"), self.c.nums("grille.underBonnet")
        w = B[:, 1]
        s = np.interp(w, edge[:, 1], edge[:, 0])
        low, high = np.c_[s + behind, w, B[:, 2] - below], np.c_[s + behind, w, self.b.hood(s, w)[0] - below]
        G = whole(np.stack([rows[:, -1] - [2, 0, 1], low], 1))
        self.sc.sheet("GrilleShelf", G.reshape(-1, 3), grid_faces(*G.shape[:2]), "gapDark", "Trim", (0, 0, 1), 60)
        G = whole(low[:, None] + (high - low)[:, None] * np.linspace(0, 1, 4)[None, :, None])
        self.sc.sheet("GrilleMesh", G.reshape(-1, 3), grid_faces(*G.shape[:2]), "gapDark", "Trim", (-1, 0, 0), 60)
        gap, thick, lean, near = self.get("grille", "wireGap", "wireWidth", "wireLean", "wireStep")
        W, V, F = w.max(), [], []
        at = lambda x, h: np.array([np.interp(abs(x), w, low[:, i]) + (np.interp(abs(x), w, high[:, i]) - np.interp(abs(x), w, low[:, i])) * f for i, f in ((0, h), (2, h))])
        for way in (1, -1):
            for c in np.arange(-W - 200, W + 200, gap):
                x = np.arange(-W, W, near)
                y = low[:, 2].min() + (x * way - c) * lean
                lo, hi = np.interp(np.abs(x), w, low[:, 2]), np.interp(np.abs(x), w, high[:, 2])
                f = (y - lo) / np.maximum(hi - lo, 1)
                ok = (f > -0.04) & (f < 1.04)
                for i in np.flatnonzero(ok[:-1] & ok[1:]):
                    a, b = ((at(x[j], f[j]), x[j]) for j in (i, i + 1))
                    k = len(V)
                    V += [(p[0] - 1.5, q, p[1] + d) for (p, q), d in ((a, -thick), (b, -thick), (b, thick), (a, thick))]
                    F.append((k, k + 1, k + 2, k + 3))
        self.sc.sheet("GrilleWire", np.array(V), F, "plastic", "Trim", (-1, 0, 0), 80)

        # the bar tapers towards its ends
        p = np.array(self.c.pts("grille.bar"), float)
        (h0, h1), back, lean = self.c.nums("grille.barHeight"), self.c.n("grille.barDepth"), self.c.n("grille.barLean")
        w = np.linspace(-p[-1, 1], p[-1, 1], 25)
        s, h = (Curve(np.r_[np.c_[-p[:0:-1, 1], p[:0:-1, i]], np.c_[p[:, 1], p[:, i]]], 40)(w) for i in (0, 2))
        half = h1 + (h0 - h1) * (1 - np.abs(w / w[-1]) ** self.c.n("grille.barTaper"))
        sec = np.array([(back, 0.8), (4, 1), (0.8, 0.75), (0, 0.2), (0, -0.2), (0.8, -0.75), (4, -1), (back, -0.8)])
        V = np.array([[(a + d + c * e * lean, x, b + c * e) for d, e in sec] for a, x, b, c in zip(s, w, h, half)])
        self.sc.hard("GrilleBar", V.reshape(-1, 3), grid_faces(25, len(sec), wrap_cols=True) + [tuple(range(len(sec))), tuple(range(24 * len(sec), 25 * len(sec)))], "paint", "Body", angle=40)

        # the sign on its painted foot
        s, h, lean, foot, grow = self.get("badges.front", "s", "h", "lean", "foot", "footGrow")
        a = math.radians(lean)
        put = self.frame_at(np.array([s, 0, h]), np.array([-math.cos(a), 0, math.sin(a)]), (0, 1, 0))
        self.emblem("FrontBadge", put, self.c.n("badges.front.width"))
        q = self.emblem_outline(self.c.n("badges.front.width")) * grow
        c = np.array([0.96, 0.94])
        V = np.vstack([np.c_[q * c, np.full(len(q), -1.0)], np.c_[q, np.full(len(q), -5.0)], np.c_[q * 0.97, np.full(len(q), -foot)]])
        self.sc.hard("BadgeFoot", put(V), grid_faces(3, len(q), wrap_cols=True) + [tuple(range(len(q)))], "paint", "Body", angle=50)

    def meshes(self):
        """The lower opening and the round recesses beside it, dark inside, with ribs across."""
        chin, L = self.sh.chin, self.sh.loops
        self.well("Mouth", chin, L["mouth"], (1, 0, 0), (self.c.n("mouth.depth"),), ("gloss",))
        self.well("Fog", chin, L["fog"], self.c.nums("fog.way"), (self.c.n("fog.depth"),), ("gloss",), mirror=True)
        P, F = self.ribs("MouthRibs", "mouth", "openings.mouth", "upright")
        self.sc.sheet("MouthRibs", P, F, "plastic", "Trim", (-1, 0, 0))
        P, F = self.ribs("FogRibs", "fog", "openings.fog", "level")
        self.both("FogRibs", P, F, "plastic", "Trim", (-1, 0, 0))

    # lamps -------------------------------------------------------------------
    def head_lamps(self):
        """Two deep round lamps behind one clear cover, each in a tube that reaches forward to the glass; beside them an indicator, a side lamp and a bright piece."""
        k, proj, face, b, n = "lamps.head", self.sh.nose, self.sh.face, self.b.nose, 40
        depth, wall, clear, margin = self.get(k, "bezelDepth", "wallDepth", "clear", "margin")
        rim = self.cover("Head", proj, self.sh.loops["lamp"], wall)
        flat, a = rim[:, 1:], np.linspace(0, 2 * np.pi, n, endpoint=False)
        ring, holes = np.c_[np.cos(a), np.sin(a)], []
        behind = lambda P, d: P[:, 0] + d / np.abs(normals(b, P)[:, 0])                # s of what lies d behind the cover, seen straight from the front
        for el in self.c.children(k + ".units"):
            u = f"{k}.units.{el.tag}"
            w, h, r, s, out, up, floor, bulb = self.get(u, "w", "h", "radius", "s", "sweep", "lean", "bowl", "bulb")
            c, tube = np.array([w, h]), self.c.arr(u + ".tube")
            q = np.minimum(np.interp(np.degrees(a), *tube.T), self.reach(flat, c, ring, margin))
            P = face.lift(c + ring * q[:, None])
            holes.append(proj.snap(P))
            front = P - normals(b, P) * depth
            d = ring * np.minimum(r, q - 2)[:, None]
            s1 = np.maximum(s + d @ [out, up], behind(face.lift(c + d), depth + clear))
            edge = np.c_[s1, c + d]
            self.both(el.tag + "Tube", np.vstack([front, edge]), grid_faces(2, n, wrap_cols=True), "bezel", "Lights", lambda p, c=c: np.array([0, c[0] - p[1], c[1] - p[2]]), 40)
            C, rows = np.array([s + floor, *c]), []
            for f in (1.0, 0.93, 0.8, 0.62, 0.42, bulb / r):
                rows.append(np.c_[C[0] + (edge[:, 0] - C[0]) * f ** 2, c + d * f])
            self.both(el.tag + "Bowl", np.vstack(rows), grid_faces(len(rows), n, wrap_cols=True), "headBowl", "Lights", lambda p, C=C: C - [160, 0, 0] - p, 60)
            put = self.frame_at(C, np.array([-1.0, 0, 0]), (0, -1, 0))
            V, F = lathe([(bulb, -4), (bulb, 8), (bulb * 0.86, 16), (bulb * 0.5, 21), (0, 23)], 20)
            self.both(el.tag + "Bulb", put(V), F, "headBulb", "Lights", lambda p, C=C: p - C + [8, 0, 0], 60)
        self.two("HeadBezel", self.m.panel(proj, rim, holes, gap=0, flange=0, offset=-depth, edge=50, rows=()), "bezel", "Trim")
        for name in ("indicator", "side"):
            self.patch("Head" + name.capitalize(), proj, self.on(proj, f"{k}.{name}"), "frontAmber", "Lights", 2 - depth, 30)
        # a bright strip round the outer lamp's upper rear corner
        (a, b, r, margin), u = self.c.nums(k + ".strip"), f"{k}.units.{self.c.children(k + '.units')[0].tag}"
        c, a = np.array(self.get(u, "w", "h")), np.radians(np.linspace(a, b, 16))
        ring = np.c_[np.cos(a), np.sin(a)]
        q = np.vstack([c + ring * r, (c + ring * self.reach(flat, c, ring, margin)[:, None])[::-1]])
        self.patch("HeadStrip", proj, proj.snap(face.lift(q)), "headBowl", "Lights", 2 - depth, 30)

    @staticmethod
    def reach(outline, c, ways, margin):
        """How far one gets from c along each direction before coming nearer than `margin` to an outline round it."""
        x = np.arange(4.0, 300.0, 1.5)
        q = (c + ways[:, None] * x[None, :, None]).reshape(-1, 2)
        ok = (inside(outline, q) & (distance(outline, q) > margin)).reshape(len(ways), -1)
        return x[np.where(ok.all(1), len(x) - 1, np.maximum(np.argmin(ok, 1) - 1, 0))]

    def discs(self, name, proj, f, at, rows, mat, lid=True):
        """Round lamps that follow the body: rings "radius, distance outwards" about w,h, their width a share of their height, closed in the middle by a lid or left open."""
        lids = [tuple(range(36 * len(rows) - 36, 36 * len(rows)))] if lid else []
        a = np.linspace(0, 2 * np.pi, 36, endpoint=False)
        for i, c in enumerate(at):
            V = []
            for r, out in rows:
                P = proj.lift(np.array(c[:2]) + np.c_[np.cos(a) * c[2], np.sin(a)] * r)
                V.append(P + normals(f, P) * out)
            m = np.vstack(V).mean(0)
            n = normals(f, proj.lift(np.array([c[:2]])))[0]
            self.both(f"{name}{i}", np.vstack(V), grid_faces(len(rows), 36, wrap_cols=True) + lids, mat, "Lights", lambda p, m=m, n=n: (p - m) * 0.3 + n * 60, 50)

    def tail_lamps(self):
        """One red lens flush with the body; under it two round lamps, an amber one and a clear one."""
        k, sh = "lamps.tail", self.sh
        proud, (r, out) = self.c.n(k + ".proud"), self.c.nums(k + ".rounds.size")
        self.two("TailLens", self.m.panel(sh.flank, sh.loops["tail_lamp"], gap=2.2, flange=16, edge=30), "tailLens", "Lights")
        at = self.c.pts(k + ".rounds.at")
        ring, dome = self.c.arr(k + ".rounds.ring"), self.c.arr(k + ".rounds.dome")
        self.discs("TailRing", sh.tail, self.b.cabin, at, [(r * x, y) for x, y in ring], "tailRing", False)
        self.discs("TailLamp", sh.tail, self.b.cabin, at, [(r * x, y + out) for x, y in dome], "tailRed")
        for name, mat in (("amber", "tailAmber"), ("clear", "tailWhite")):
            self.patch("Tail" + name.capitalize(), sh.flank, self.on(sh.flank, f"{k}.{name}"), mat, "Lights", proud, 30)

    # signs -------------------------------------------------------------------
    def emblem_outline(self, width):
        """The maker's sign: a rounded frame, wider at the top."""
        top, foot, high, r = self.get("badges.emblem", "top", "foot", "height", "corner")
        q = round_corners([(-foot, -high, r), (foot, -high, r), (top, high, r), (-top, high, r)], 4)
        return np.array(q) * width / (2 * top)

    def letter(self, width):
        """The outline of the sign's letter for a sign of this width."""
        half = np.array(self.c.pts("badges.emblem.letter"), float) * width / 2 / self.c.n("badges.emblem.top")
        return np.vstack([half, half[::-1] * [-1, 1]])

    def emblem_parts(self, width):
        """Bright frame, red field and a bright letter about 0,0: right, up, outwards."""
        k = width / 2 / self.c.n("badges.emblem.top")
        thick, relief = (self.c.n("badges.emblem." + q) * k for q in ("frame", "relief"))
        q = self.emblem_outline(width)
        t = np.roll(q, -1, 0) - np.roll(q, 1, 0)
        n = np.c_[-t[:, 1], t[:, 0]] / np.linalg.norm(t, axis=1, keepdims=True)
        ring = lambda d, z: np.c_[q + n * d, np.full(len(q), z)]
        rows = [ring(0, -2.0), ring(0, relief * 0.7), ring(thick * 0.3, relief), ring(thick * 0.75, relief), ring(thick, relief * 0.3), ring(thick, -2.0)]
        return [(np.vstack(rows), grid_faces(len(rows), len(q), wrap_cols=True, wrap_rows=True), "chrome"), (*self.solid([q + n * thick * 0.9], relief * 0.35), "emblem"), (*self.solid([self.letter(width)], relief * 0.95), "chrome")]

    def emblem(self, name, put, width):
        for part, (V, F, mat) in zip(("Frame", "Field", "Letter"), self.emblem_parts(width)):
            self.sc.hard(name + part, put(V), F, mat, "Badges", angle=40)

    def words(self, name, place, inks, key="sign"):
        """The car's name in two lines and the big red letter with its border; `inks`: colours of the two words and of the border."""
        k, lean = f"{key}.words", self.c.n(key + ".lean")
        relief = self.c.n(key + ".relief")
        for el, ink in zip(self.c.children(k), inks):
            x, y, w, h = (float(v) for v in el.text.split())
            V, F = self.text_mesh(el.tag, w - lean * h, h, relief, self.c.n(key + ".bold"))
            V[:, 0] += V[:, 1] * lean
            self.sc.hard(name + el.tag, place(V + [x, y, 0]), F, ink, "Badges", angle=30)
        rim, hole = (np.array([p[:2] for p in self.c.pts(f"{key}.{q}")], float) for q in ("letter", "letterHole"))
        grow = self.sh.inset(rim, -self.c.n(key + ".border"))
        V, F = self.solid([grow], relief * 0.7)
        self.sc.hard(name + "Border", place(V), F, inks[2], "Badges", angle=30)
        V, F = self.solid([rim, hole], relief * 1.4)
        self.sc.hard(name + "Letter", place(V), F, "emblem", "Badges", angle=30)

    def badges(self):
        P = self.sh.tail.lift(np.array([[0.0, self.c.n("badges.rear.h")]]))
        self.emblem("RearBadge", self.frame_at(P[0], normals(self.b.cabin, P)[0], (0, -1, 0)), self.c.n("badges.rear.width"))

        def on_tail(key):
            w, h = self.get("badges." + key, "w", "h")

            def place(V):
                P = self.sh.tail.lift(np.c_[w - V[:, 0], h + V[:, 1]])
                return P + normals(self.b.cabin, P) * V[:, 2:3]
            return place
        lean = self.c.n("sign.lean")
        for key in ("name", "type", "letter"):
            width, high, relief = self.get("badges." + key, "width", "height", "relief")
            V, F = self.text_mesh(self.c.text(f"badges.{key}.text"), width - lean * high, high, relief, self.c.n("sign.bold"))
            V[:, 0] += V[:, 1] * lean
            self.sc.hard("Rear" + key.capitalize(), on_tail(key)(V), F, self.c.text(f"badges.{key}.material"), "Badges", angle=30)
        # the stickers ahead of the rear wheels read from left to right on both sides
        s, h, size = self.get("sign.side", "s", "h", "scale")
        for tag, k in (("L", 1), ("R", -1)):
            def place(V, k=k):
                P = self.sh.side.lift(np.c_[s + k * V[:, 0] * size, h + V[:, 1] * size])
                return (P + normals(self.b.cabin, P) * V[:, 2:3]) * [1, k, 1]
            self.words("Sticker" + tag, place, self.c.text("sign.side.inks").split())

    def plates(self):
        """Black show plates in place of number plates, the rear one in its painted recess."""
        r, thick = self.get("plate", "corner", "thickness")
        inks = self.c.text("plate.inks").split()

        def plate(name, key, C, way, right):
            W, H, size = self.get("plate." + key, "width", "height", "scale")
            put = self.frame_at(np.array(C, float), np.array(way, float), right)
            self.slab(name + "Holder", (W * 0.7, H * 0.6, 8), lambda V: put(V - [0, 0, 8]), "plastic", "Trim", 6)
            self.slab(name, (W, H, thick), put, "gloss", "Trim", r, 0.8)
            self.words(name + "Sign", lambda V: put(V * [size, size, 1] + [0, 0, thick]), inks)
        s, h = self.get("plate.front", "s", "h")
        plate("FrontPlate", "front", (s, 0, h), (-1, 0, 0), (0, 1, 0))
        proj, loop, depth = self.sh.rump, self.sh.loops["plate"], self.c.n("plate.rear.recess")
        P = proj.snap(clean(loop, 3))
        n, c, half = len(P), P.mean(0), np.ptp(P, axis=0) / 2
        Q = proj.snap(self.sh.rear.lift(((P - c) * (1 - np.r_[0, self.c.nums("plate.rear.draft")] / half) + c)[:, 1:]))     # the walls slope inwards
        self.sc.sheet("PlateWall", np.vstack([P - normals(proj.f, P) * 1.5, Q - normals(proj.f, Q) * depth]), [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)], "paint", "Body", lambda q: (c - q) * [0, 1, 1], 50)
        self.sc.smooth("PlateFloor", self.m.panel(proj, Q, gap=0, flange=0, offset=-depth, edge=70, rows=()), "paint", "Body")
        h = self.c.n("plate.rear.h")
        plate("RearPlate", "rear", (self.sh.rear.lift(np.array([[0, h]]))[0, 0] - depth + 12, 0, h), (1, 0, 0), (0, -1, 0))

    def grip(self):
        """The hollow under the hatch's edge that a hand fits in."""
        P, (back, up) = self.sh.grip, self.get("grip", "depth", "rise")
        P = np.vstack([P[:0:-1] * FLIP, P])
        N = normals(self.sh.rump.f, P)
        top = np.c_[P[:, 0] - back - 4, P[:, 1], np.full(len(P), P[:, 2].max() + up)]
        rows = [P - N * 1.3, P - N * back * 0.5 + [0, 0, up * 0.2], P - N * back + [0, 0, up * 0.6], np.where(top[:, 2:] > P[:, 2:] + up * 0.6, top, P - N * (back + 4) + [0, 0, up])]
        self.sc.sheet("HatchGrip", np.vstack(rows), grid_faces(len(rows), len(P)), "paint", "Body", (1, 0, 1), 50)

    # wing, skirts, mirrors, handles --------------------------------------------
    def wing(self):
        """Two blades between end plates, on two slim stands at the tail's edge."""
        sec, W = self.c.arr("wing.section"), self.c.n("wing.halfWidth")
        for el in self.c.children("wing.blades"):
            (a, b), k = np.array([[float(v) for v in p.split(",")] for p in el.text.split()]), len(sec)
            chord = b - a
            up = np.array([-chord[1], chord[0]])
            p = a + chord * sec[:, :1] + up * sec[:, 1:]
            w = np.linspace(-W, W, 9)
            V = np.array([[(s, x, h) for s, h in p] for x in w])
            self.sc.hard("Wing" + el.tag.capitalize(), V.reshape(-1, 3), grid_faces(9, k, wrap_cols=True) + [tuple(range(k)), tuple(range(8 * k, 9 * k))], self.c.text("wing.material"), "Body", angle=30)

        def board(name, key, w, thick, mat, col, holes=()):
            """An upright board: its outline "s,h,radius" and how thick it is."""
            q = np.array(round_corners(self.c.pts(key), 8))
            V, F = self.solid([q, *holes], thick)
            for tag, k in (("_L", 1), ("_R", -1)):
                self.sc.hard(name + tag, np.c_[V[:, 0], k * (w - thick / 2 + V[:, 2]), V[:, 1]], F, mat, col, angle=30)
        thick, w, deep = self.get("wing", "endThickness", "standAt", "standThickness")
        board("WingEnd", "wing.end", W + thick / 2, thick, self.c.text("wing.endMaterial"), "Body")
        board("WingStand", "wing.stand", w, deep, "gloss", "Trim", [np.array(round_corners(self.c.pts("wing.standHole"), 5))])
        a, b, half, high = self.c.nums("wing.foot")
        s = np.linspace(a, b, 8)
        for tag, k in (("_L", 1), ("_R", -1)):
            G = np.stack([self.sh.top.lift(np.c_[s, np.full(8, w + x)]) + [0, 0, z] for x, z in ((-half, -1), (-half, high * 0.6), (-half + 3, high), (half - 3, high), (half, high * 0.6), (half, -1))], 1)
            self.sc.hard("WingFoot" + tag, G.reshape(-1, 3) * [1, k, 1], grid_faces(8, 6) + [tuple(range(6)), tuple(range(42, 48))], "gloss", "Trim", angle=40)

    def skirts(self):
        """The painted strip under the doors: a blade that stands out at the front and draws in towards the rear wheel."""
        low, shape, top = np.array(self.c.pts("skirt.low"), float), np.array(self.c.pts("skirt.profile"), float), self.c.pts("outlines.doorLow")[0][1] - self.m.gap
        rows = []
        for s in np.linspace(low[0, 0], low[-1, 0], self.c.i("skirt.steps")):
            h, out = (float(Curve(low[:, [0, i]], self.c.n("skirt.smooth"))(s)) for i in (1, 2))
            w = float(self.b.side(np.array([s]), np.array([self.c.pts("outlines.doorLow")[0][1]]))[0])
            rows.append(np.c_[np.full(len(shape), s), w + shape[:, 1] * out + shape[:, 2], top + (h - top) * shape[:, 0]])
        P, toward = np.array(rows), lambda p: np.array([0, 1, -0.4])
        n, m = P.shape[:2]
        self.both("Skirt", P.reshape(-1, 3), grid_faces(n, m), "paint", "Body", toward, 34)
        for i, way in ((0, (-1, 0, 0)), (n - 1, (1, 0, 0))):
            self.both(f"SkirtEnd{i}", P[i], [tuple(range(m))], "paint", "Body", way)

    def mirror_base(self):
        """The black corner of the side window that carries the mirror."""
        side = self.sh.side
        loop = self.sh.flank.snap(side.lift(self.sh.even(self.c.pts("mirror.corner"), True)))
        self.patch("MirrorCorner", self.sh.flank, loop, "plastic", "Trim", self.c.n("mirror.cornerProud"), 60, flange=6)

    def pillar_gap(self):
        """The dark gap between the door and the black panel behind it."""
        line = spaced(np.array([p[:2] for p in self.c.pts("outlines.pillarGap.line")], float), 40.0)
        half, out = self.get("outlines.pillarGap", "width", "proud")
        q = np.vstack([line - [half / 2, 0], line[::-1] + [half / 2, 0]])
        self.patch("PillarGap", self.sh.flank, self.sh.flank.snap(self.sh.side.lift(q)), "gapDark", "Trim", out, 60, flange=1)

    def handles(self):
        """A flush plate with a hollow in it, the pull over the hollow's upper part, and the lock."""
        side, sh, depth, split = self.sh.side, self.sh, self.c.n("handle.depth"), self.c.n("handle.pullLow")
        inner = np.array([p[:2] for p in round_corners(self.c.pts("handle.inner"), 6)], float)
        hole = side.lift(self.sh.even([(*p, 0) for p in inner], True))
        self.two("HandlePlate", self.m.panel(side, sh.loops["handle"], [hole], gap=1.1, flange=5, offset=self.c.n("handle.proud"), edge=60, rows=(6,)), "paint", "Body")
        self.well("Handle", side, hole, (0, -1, 0), (depth,), ("paint",), col="Body", mirror=True)
        keep = []
        for p, q in zip(inner, np.roll(inner, -1, 0)):
            if p[1] >= split:
                keep.append(p)
            if (p[1] >= split) != (q[1] >= split):
                keep.append(p + (q - p) * (split - p[1]) / (q[1] - p[1]))
        pull = side.lift(self.sh.even([(*p, 0) for p in keep], True))
        self.two("HandlePull", self.m.panel(side, pull, gap=0.8, flange=9, offset=0, edge=40, rows=(5,)), "paint", "Body")
        s, h, r = self.get("handle.lock", "s", "h", "radius")
        P = side.lift(np.array([[s, h]]))
        V, F = lathe([(0, 1.2), (r * 0.7, 1.2), (r, 0.6), (r * 1.15, -2)], 18)
        self.both("Lock", self.frame_at(P[0], normals(self.b.cabin, P)[0], (1, 0, 0))(V), F, "steel", "Trim", (0, 1, 0), 40)

    def mouldings(self):
        """Black strips along the roof."""
        P = self.sh.top.lift(smooth_line(self.c.pts("moulding.line"), 40, 30))
        V, F = sweep(P, normals(self.b.cabin, P), self.c.pts("moulding.profile"))
        self.pair("RoofMoulding", V, F, "plastic", angle=50)

    # small parts ---------------------------------------------------------------
    def small_parts(self):
        s, w, r = self.get("washers", "s", "w", "radius")
        P = self.sh.bonnet.lift(np.array([[s, w]]))
        V, F = lathe([(0, 7), (r * 0.6, 6), (r, 2), (r, -3)], 12)
        self.both("Washer", self.frame_at(P[0], normals(self.b.hood_d, P)[0], (0, 1, 0))(V), F, "rubber", "Trim", (0, 0, 1), 50)
        loop = self.sh.nose.snap(self.sh.side_nose.lift(self.sh.even(self.c.pts("lamps.marker"), True)))
        self.patch("Marker", self.sh.nose, loop, "frontAmber", "Lights", self.c.n("lamps.markerProud"), 40)

    def silencer(self):
        """The muffler across the car under the tail, and its pipe."""
        r, mat = self.c.n("silencer.radius"), "brake"
        V, F = tube(self.c.pts("silencer.box"), r, sides=20)
        self.sc.hard("Silencer", V, F, mat, "Underside", angle=50)
        V, F = tube(self.c.pts("silencer.pipe"), self.c.n("silencer.pipeRadius"), bend=60.0, sides=12)
        self.sc.hard("SilencerPipe", V, F, mat, "Underside", angle=60)

    def flap(self):
        """The joint of the fuel flap on the car's left."""
        P = self.sh.side.lift(self.sh.even(self.c.pts("fuelFlap"), True))
        V, F = sweep(P, normals(self.b.cabin, P), [(-1.4, 0.5), (1.4, 0.5)], closed=True, close_profile=False)
        self.sc.sheet("FuelFlap", V, F, "gapDark", "Trim", (0, 1, 0))
