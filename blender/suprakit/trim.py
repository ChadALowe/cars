"""Everything bolted onto the Supra: grilles, lip, skirts, lamps, badges, hoop wing, mirrors and small parts."""
import math
import numpy as np
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt
from golfkit.mesher import clean, grid_faces, inside, outlines, round_corners, spaced, sweep
from golfkit.surface import Curve, normals, smoothstep
from golfkit.trim import FLIP, Trim as Shared, lathe, strokes
from .surface import Ahead


def smooth_line(p, step, soft):
    """A list of points as an evened out line with a point every `step`."""
    p = np.asarray(p, float)
    t = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
    q = np.linspace(0, t[-1], max(2, int(round(t[-1] / step)) + 1))
    return np.stack([Curve(np.c_[t, p[:, i]], soft, min(1.0, step / 4))(q) for i in range(p.shape[1])], 1)


class Trim(Shared):
    STALK = "paint", "Body"                                                        # what the mirrors' stalks are made of

    def build(self):
        self.ahead = Ahead(self.b.nose, self.c.n("projections.noseFrom"), -1)
        for part in (self.mouth, self.ducts, self.lip, self.skirts, self.valance, self.diffuser, self.head_lamps, self.tail_lamps, self.high_light, self.intakes, self.badges, self.plate,
                     self.hoop, self.mirrors, self.handles, self.cowl, self.wipers, self.small_parts, self.exhaust, self.flap, self.underbody, self.wheelhouses):
            part()

    # helpers -----------------------------------------------------------------
    def get(self, prefix, *keys):
        """Several numbers of one section."""
        return tuple(self.c.n(f"{prefix}.{k}") for k in keys)

    def two(self, name, geo, mat, col):
        self.sc.smooth(name + "_L", geo, mat, col)
        self.sc.smooth(name + "_R", geo.mirrored(), mat, col)

    def both(self, name, V, F, mat, col, toward, angle=40):
        """An open sheet on the left and its mirror image on the right."""
        turn = (lambda p: np.asarray(toward(p * FLIP)) * FLIP) if callable(toward) else np.asarray(toward, float) * FLIP
        self.sc.sheet(name + "_L", V, F, mat, col, toward, angle)
        self.sc.sheet(name + "_R", V * FLIP, F, mat, col, turn, angle)

    def well(self, name, proj, loop, way, depths, mats, col="Trim", mirror=False):
        """Walls that run in from an opening along `way`, in rings of different materials, and a floor."""
        P = proj.snap(clean(np.asarray(loop, float), 3))
        way, n = np.asarray(way, float), len(P)
        way = way / np.linalg.norm(way)
        c = P.mean(0)
        inward = lambda p: (c - p) - way * ((c - p) @ way)
        put = self.both if mirror else self.sc.sheet
        rings = [P - normals(proj.f, P) * 1.5] + [P + way * d for d in depths]
        for i, mat in enumerate(mats):
            put(f"{name}Wall{i}", np.vstack(rings[i:i + 2]), [(j, (j + 1) % n, n + (j + 1) % n, n + j) for j in range(n)], mat, col, inward, 50)
        put(name + "Floor", rings[-1], [tuple(range(n))], mats[-1], col, -way)

    def box(self, name, s, w, h, mat, bevel=2.0, col="Trim"):
        """A block between two s, two w and two h with its front edges bevelled."""
        put = self.frame_at(np.array([max(s), sum(w) / 2, sum(h) / 2]), np.array([-1.0, 0, 0]), (0, 1, 0))
        return self.slab(name, (abs(w[1] - w[0]), abs(h[1] - h[0]), abs(s[1] - s[0])), put, mat, col, bevel, bevel)

    def profile(self, key, low, high):
        """A trim profile of the settings, "outwards,share", between two heights: share 0 is the lower, 1 the upper."""
        p = self.c.arr(key)
        return np.c_[p[:, 0], low + (high - low) * p[:, 1]]

    def ribbon(self, name, P, mat, toward, angle, mirror):
        """A sheet of rows of points, closed at both ends."""
        k, n = P.shape[:2]
        put = self.both if mirror else self.sc.sheet
        put(name, P.reshape(-1, 3), grid_faces(k, n), mat, "Trim", toward, angle)
        for i, inner in ((0, 1), (k - 1, k - 2)):
            put(f"{name}End{i}", P[i], [tuple(range(n))], mat, "Trim", P[i].mean(0) - P[inner].mean(0))

    def band(self, name, proj, ts, rows, mat, toward, angle=34, mirror=False):
        """A strip round the car: rows(t) gives its profile (outwards, h) at every place t."""
        prof = np.array([rows(t) for t in ts])
        P = np.stack([proj.lift(np.c_[ts, prof[:, j, 1]]) for j in range(prof.shape[1])], 1)
        N = np.stack([normals(proj.f, P[:, j]) for j in range(prof.shape[1])], 1) * [1.0, 1, 0]
        self.ribbon(name, P + N / np.linalg.norm(N, axis=-1, keepdims=True) * prof[:, :, :1], mat, toward, angle, mirror)

    # front and rear -----------------------------------------------------------
    def mouth(self):
        """The opening in the middle of the front bumper with the intercooler behind it."""
        painted, depth = self.get("mouth", "painted", "depth")
        self.well("Mouth", self.sh.chin, self.sh.loops["mouth"], (1, 0, 0), (painted, depth), ("paint", "gapDark"))
        s, half, low, high, tall, deep, tank, grow = self.get("intercooler", "s", "half", "low", "high", "barHeight", "barDepth", "tank", "tankProud")
        self.box("CoolerCore", (s + deep, s + deep * 2), (-half, half), (low, high), "gapDark")
        for i, h in enumerate(np.linspace(low + tall / 2, high - tall / 2, self.c.i("intercooler.bars"))):
            self.box(f"CoolerBar{i}", (s, s + deep * 1.2), (-half, half), (h - tall / 2, h + tall / 2), "steel", 1.6)
        for tag, m in (("_L", 1), ("_R", -1)):
            self.box("CoolerTank" + tag, (s - grow, s + deep * 2.4), tuple(sorted((m * half, m * (half + tank)))), (low - grow, high + grow), "steel", grow * 1.8)

    def ducts(self):
        """Air ducts beside the mouth, each with an indicator in its upper part."""
        depth, split, sink = self.get("ducts", "depth", "lampFrom", "lampSink")
        self.well("Duct", self.sh.chin, self.sh.loops["duct"], self.c.nums("ducts.way"), (depth,), ("gapDark",), mirror=True)
        flat, lamp, r = np.array([p[:2] for p in self.c.pts("openings.duct")], float), [], self.c.n("ducts.lampCorner")
        for p, q in zip(flat, np.roll(flat, -1, 0)):
            if p[1] >= split:
                lamp.append((*p, r))
            if (p[1] >= split) != (q[1] >= split):
                lamp.append((*(p + (q - p) * (split - p[1]) / (q[1] - p[1])), r))
        g = self.m.panel(self.sh.chin, self.sh.front.lift(self.sh.even(lamp, True)), gap=2, flange=20, offset=-sink, edge=40, rows=(9,))
        self.two("FrontIndicator", g, "frontAmber", "Lights")

    def lip(self):
        """The dark strip under the painted bumper and the splitter below it."""
        proj, arch = self.sh.chin, self.sh.line("frontArch")[:1]
        T = float(proj.flat(self.sh.side_nose.lift(arch))[0, 0]) - 2
        ts = np.linspace(-T, T, 71)
        (low, low_end), begin = self.c.nums("lip.low"), self.c.n("lip.dropFrom")
        high, high_end = self.sh.o("chinLow")[0][1], arch[0, 1]
        rows = lambda t: self.profile("lip.profile", low + (low_end - low) * smoothstep((abs(t) / T - begin) / (1 - begin)), high + (high_end - high) * abs(t) / T)
        self.band("FrontLip", proj, ts, rows, "plastic", lambda p: np.array([p[0] - self.c.n("projections.noseFrom"), p[1], 0]))
        blade, (a, b) = self.c.arr("lip.splitter"), self.c.nums("lip.splitterReach")
        middle = blade[:, 1].mean()
        rows = lambda t: np.c_[np.where(blade[:, 0] > 0, blade[:, 0] * (a + (b - a) * (abs(t) / T) ** 2), blade[:, 0]), blade[:, 1]]
        self.band("Splitter", proj, ts, rows, "carbon", lambda p: np.array([0, 0, p[2] - middle]), 40)

    def skirts(self):
        """Dark strips that carry the painted sills on down towards the ground."""
        edge = np.vstack([self.sh.line("wingLow"), self.sh.line("sillLow")[1:]])
        low = self.c.arr("skirt.low")
        a, b = low[0, 0], low[-1, 0]
        rows = []
        for s in np.concatenate([np.linspace(a, a + 100, 8)[:-1], np.linspace(a + 100, b, 30)]):
            p = self.profile("skirt.profile", np.interp(s, low[:, 0], low[:, 1]), np.interp(s, edge[:, 0], edge[:, 1]))
            rows.append(np.c_[np.full(len(p), s), self.b.side(s, p[:, 1]) + p[:, 0], p[:, 1]])
        self.ribbon("Skirt", np.array(rows), "plastic", (0.05, 1, 0.1), 34, True)

    def valance(self):
        """The dark strip under the quarters and the rear bumper, open round the tailpipe."""
        low, drop, end = self.c.arr("outlines.quarterLow"), self.c.n("valance.drop"), self.b.plan.end
        low = low[low[:, 0] >= self.c.n("valance.from")]
        s = np.linspace(low[0, 0], low[-1, 0] - 1, 14)
        h = np.interp(s, low[:, 0], low[:, 1])
        ts = self.sh.flank.flat(self.sh.side.lift(np.c_[s, h]))[:, 0]
        rows = lambda edge: (lambda t: self.profile("valance.profile", edge(t) - drop, edge(t)))
        self.band("QuarterStrip", self.sh.flank, ts, rows(lambda t: np.interp(t, ts, h)), "plastic", (0.1, 1, 0.1), mirror=True)
        hem, (w, gap) = self.sh.hem, (self.c.n("exhaust.w"), self.c.n("valance.gap"))
        cut = self.sh.rump.flat(self.sh.rear.lift(np.array([(x, hem[-1, 1]) for x in (w + gap / 2, w - gap / 2)])))[:, 0]
        edge = lambda t: np.interp(t if t < end else 2 * end - t, hem[:, 0], hem[:, 1])
        for tag, a, b in (("A", hem[0, 0] + 1, cut[0]), ("B", cut[1], 2 * end - hem[0, 0] - 1)):
            self.band("RearStrip" + tag, self.sh.rump, np.linspace(a, b, max(4, int((b - a) / 40))), rows(edge), "plastic", lambda p: np.array([p[0] - self.c.n("projections.bumperFrom"), p[1], 0]))

    def diffuser(self):
        """A plate that rises under the rear bumper, with upright fins."""
        half, thick, out = self.get("diffuser", "half", "finThickness", "finsWithin")
        line, fin = self.c.arr("diffuser.line"), self.c.arr("diffuser.fin")
        w, h = np.linspace(-half, half, 9), self.sh.hem[-1, 1] + 8
        shift = self.sh.rear.lift(np.c_[w, np.full(9, h)])[:, 0] - self.sh.rear.lift(np.array([[0, h]]))[0, 0]          # follows the bumper's curve
        G = np.array([[(p[0] + d, x, p[1]) for p in line] for x, d in zip(w, shift)])
        self.sc.sheet("Diffuser", G.reshape(-1, 3), grid_faces(9, len(line)), "carbon", "Trim", (0.5, 0, -1), 50)
        m = len(fin)
        for i, x in enumerate(np.linspace(-out, out, self.c.i("diffuser.fins"))):
            V = np.array([(p[0] + np.interp(x, w, shift), x + y, p[1]) for y in (-thick / 2, thick / 2) for p in fin])
            self.sc.hard(f"DiffuserFin{i}", V, [tuple(range(m)), tuple(range(2 * m - 1, m - 1, -1))] + [((j + 1) % m, j, m + j, m + (j + 1) % m) for j in range(m)], "carbon", "Trim")

    def intakes(self):
        """The openings ahead of the rear wheels."""
        self.well("Intake", self.sh.flank, self.sh.loops["intake"], self.c.nums("sideIntake.way"), (self.c.n("sideIntake.depth"),), ("gapDark",), mirror=True)

    # lamps ------------------------------------------------------------------
    def cover(self, name, proj, loop, depth):
        """A clear cover flush with the body and the dark walls behind its edge; returns the outline of what lies behind it."""
        self.two(name + "Glass", self.m.panel(proj, loop, gap=2.2, flange=8, offset=0.4, edge=60, rows=(9,)), "headGlass", "Glass")
        rim = proj.lift(spaced(self.sh.inset(proj.flat(loop), 3.0), 14, True))
        N, m, c = normals(proj.f, rim), len(rim), rim.mean(0)
        self.both(name + "Wall", np.vstack([rim - N * 4, rim - N * depth]), [(i, (i + 1) % m, m + (i + 1) % m, m + i) for i in range(m)], "gloss", "Trim", lambda p: c - p, 50)
        return rim

    def head_lamps(self):
        """Dark bezel behind the cover with round reflectors set back in tubes."""
        k, proj = "lamps.head", self.sh.nose
        depth, back = self.get(k, "bezelDepth", "setBack")
        rim, k = self.cover("Head", proj, self.sh.loops["lamp"], depth), k + ".units"
        a = np.linspace(0, 2 * np.pi, 32, endpoint=False)
        ring, holes = np.c_[np.cos(a), np.sin(a)], []
        for el in self.c.children(k):
            w, h, r, b = self.get(f"{k}.{el.tag}", "w", "h", "radius", "bulb")
            P = self.ahead.lift(np.array([w, h]) + ring * r)
            holes.append(proj.snap(P))
            Q = P - normals(self.b.nose, P) * depth
            C = np.array([Q[:, 0].max() + back, *Q[:, 1:].mean(0)])
            R = np.c_[np.full(32, C[0]), C[1:] + ring * r * 0.95]
            self.both(el.tag + "Tube", np.vstack([Q, R]), grid_faces(2, 32, wrap_cols=True), self.c.text(f"{k}.{el.tag}.tube"), "Lights", lambda p, C=C: (C - p) * [0, 1, 1], 40)
            put = self.frame_at(C, np.array([-1.0, 0, 0]), (0, -1, 0))
            V, F = lathe([(r * 0.95, 0), (r * 0.84, -9), (r * 0.62, -17), (b, -22)], 32)
            self.both(el.tag + "Bowl", put(V), F, "headBowl", "Lights", (-1, 0, 0), 60)
            V, F = lathe([(b, -22), (b, -10), (b * 0.86, -3), (b * 0.5, 2), (0, 4)], 20)
            self.both(el.tag + "Bulb", put(V), F, self.c.text(f"{k}.{el.tag}.material"), "Lights", lambda p, C=C: p - C - [12, 0, 0], 60)
        self.two("HeadBezel", self.m.panel(proj, rim, holes, gap=0, flange=0, offset=-depth, edge=60, rows=()), "gloss", "Trim")

    def tail_lamps(self):
        """Four round lamps on a dark panel behind one clear cover."""
        depth, r, dome, edge = self.get("lamps.tail", "depth", "radius", "dome", "rim")
        proj = self.sh.flank
        rim = self.cover("Tail", proj, self.sh.loops["tail_lamp"], depth)
        self.two("TailPanel", self.m.panel(proj, rim, gap=0, flange=0, offset=-depth, edge=50, rows=()), "gloss", "Trim")
        a = np.linspace(0, np.pi / 2, 6)
        cap = np.c_[(r - edge) * np.cos(a), 2 + dome * np.sin(a)]
        for i, ((w, h), mat) in enumerate(zip(self.c.pts("lamps.tail.at"), self.c.text("lamps.tail.colours").split())):
            P = self.sh.tail.lift(np.array([[w, h]]))
            N = normals(self.b.cabin, P)[0]
            base = P[0] - N * (depth - 1)
            put = self.frame_at(base, N, (0, -1, 0))
            V, F = lathe([(r - edge, 0), *cap], 32)
            self.both(f"TailLamp{i}", put(V), F, mat, "Lights", lambda p, o=base - N * 20: p - o, 60)
            V, F = lathe([(r + 1, -1), (r, 5), (r - edge * 0.4, 6), (r - edge, 2)], 32)
            self.both(f"TailRim{i}", put(V), F, "chrome", "Lights", N, 60)

    def high_light(self):
        """The third brake light in the tail's lip."""
        half, lo, hi = self.get("lamps.high", "half", "low", "high")
        r = (hi - lo) / 2
        loop = self.sh.tail.lift(self.sh.even([(-half, lo, r), (half, lo, r), (half, hi, r), (-half, hi, r)], True))
        self.sc.smooth("HighLight", self.m.panel(self.sh.tail, loop, gap=0.4, flange=6, offset=1.2, edge=40, rows=()), "tailRed", "Lights")

    # badges -----------------------------------------------------------------
    @staticmethod
    def solid(loops, relief):
        """Closed outlines (holes included) as a flat solid of this height."""
        Q, rims, start = np.vstack(loops), [], 0
        for loop in loops:
            rims += [(start + i, start + (i + 1) % len(loop)) for i in range(len(loop))]
            start += len(loop)
        co, _, tris, orig, _, _ = delaunay_2d_cdt([Vector(p) for p in Q], rims, [], 0, 1e-6, True)
        mid = np.array([np.mean([co[i] for i in t], 0) for t in tris])
        ink = np.zeros(len(tris), bool)
        for loop in loops:
            ink ^= inside(loop, mid)
        tris, n = [[orig[i][0] for i in t] for t, k in zip(tris, ink) if k], len(Q)
        F = [tuple(t) for t in tris] + [tuple(n + i for i in t[::-1]) for t in tris] + [(b, a, n + a, n + b) for a, b in rims]
        return np.vstack([np.c_[Q, np.full(n, relief)], np.c_[Q, np.zeros(n)]]), F

    def script(self):
        """The car's name in handwriting: pen strokes "x,y" (y downwards) with a width each, melted into one outline."""
        shapes = []
        for el in self.c.children("badges.lettering.strokes"):
            p = np.array([[float(v) for v in q.split(",")] for q in el.text.split()]) * [1, -1]
            line = smooth_line(p, 0.7, 0.9)
            shapes.append(strokes(line, float(el.get("width"))))
        Q, rims, start = np.vstack(shapes), [], 0
        for s in shapes:
            rims += [(start + i, start + (i + 1) % len(s)) for i in range(len(s))]
            start += len(s)
        co, _, tris, _, _, _ = delaunay_2d_cdt([Vector(p) for p in Q], rims, [], 0, 1e-5, True)
        co = np.array([tuple(p) for p in co])
        mid = np.array([co[list(t)].mean(0) for t in tris])
        ink = np.any([inside(s, mid) for s in shapes], 0)
        loops = [p for p in outlines(co, [tuple(t) for t, k in zip(tris, ink) if k]) if len(p) > 3]
        lo, hi = np.vstack(loops).min(0), np.vstack(loops).max(0)
        size = self.c.n("badges.lettering.width") / (hi - lo)[0]
        return self.solid([(p - (lo + hi) / 2) * size for p in loops], self.c.n("badges.lettering.relief"))

    def emblem(self, name, put):
        """Three ovals: a wide one, a flatter one in its upper half and an upright one across them."""
        relief, n = self.c.n("badges.emblem.relief"), 40
        a = np.linspace(0, 2 * np.pi, n, endpoint=False)
        for i, el in enumerate(self.c.children("badges.emblem.ovals")):
            x, y, rx, ry, thick = (float(v) for v in el.text.split())
            ring = lambda d, z: np.c_[x + (rx - d) * np.cos(a), y + (ry - d) * np.sin(a), np.full(n, z)]
            top = relief - 0.4 * i
            self.sc.hard(f"{name}Oval{i}", put(np.vstack([ring(0, -2.0), ring(0, top), ring(thick, top), ring(thick, -2.0)])), grid_faces(4, n, wrap_cols=True), "chrome", "Badges", angle=35)

    def badges(self):
        s = self.c.n("badges.frontAt")
        P = self.sh.chin.snap(np.array([[s, 0.0, float(self.b.skin_top(np.array([s]), np.array([0.0]))[0])]]))
        self.emblem("FrontBadge", self.frame_at(P[0], normals(self.b.noseBumper, P)[0], (0, 1, 0)))
        P = self.sh.tail.lift(np.array([[0.0, self.c.n("badges.rearAt")]]))
        self.emblem("RearBadge", self.frame_at(P[0], normals(self.b.cabin, P)[0], (0, -1, 0)))

        def place(V, key):
            w, h = self.get("badges." + key, "w", "h")
            P = self.sh.tail.lift(np.c_[w - V[:, 0], h + V[:, 1]])
            return P + normals(self.b.cabin, P) * V[:, 2:3]
        V, F = self.script()
        self.sc.hard("RearScript", place(V, "lettering"), F, "badge", "Badges", angle=30)
        V, F = self.text_mesh(self.c.text("badges.maker.text"), *self.get("badges.maker", "width", "height", "relief"))
        self.sc.hard("RearMaker", place(V, "maker"), F, "badge", "Badges", angle=30)

    def plate(self):
        """The painted recess of the rear bumper and the number plate in it."""
        proj, loop = self.sh.rump, self.sh.loops["plate"]
        W, H, h, depth = self.get("plate", "width", "height", "h", "recess")
        P = proj.snap(clean(loop, 3))
        N, n, c = normals(proj.f, P), len(P), P.mean(0)
        self.sc.sheet("PlateWall", np.vstack([P - N * 1.5, P - N * depth]), [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)], "paint", "Body", lambda q: (c - q) * [0, 1, 1], 50)
        self.sc.smooth("PlateFloor", self.m.panel(proj, P, gap=0, flange=0, offset=-depth, edge=70, rows=()), "paint", "Body")
        s = self.sh.rear.lift(np.array([[0, h]]))[0, 0] - depth + 5
        put = self.frame_at(np.array([s, 0, h]), np.array([1.0, 0, 0]), (0, -1, 0))
        up = lambda z: (lambda V: put(V + [0, 0, z]))
        self.slab("PlateHolder", (W + 12, H + 12, 7), put, "plastic", "Trim", 10)
        self.slab("Plate", (W, H, 2.4), up(7), "plateWhite", "Trim", 8, 0.8)
        V, F = self.text_mesh(self.c.text("plate.text"), *self.get("plate", "textWidth", "textHeight"), 1.2)
        self.sc.hard("PlateText", up(9.2)(V), F, "plateInk", "Trim", angle=20)

    # wing, mirrors, handles ---------------------------------------------------
    def hoop(self):
        """The tall wing in one sweep from foot to foot, between its leading and its trailing edge."""
        half = np.hstack([self.c.pts("wing.leading"), self.c.pts("wing.trailing")]).astype(float)
        whole = np.vstack([half, half[-2::-1] * [1, -1, 1, 1, -1, 1]])
        G = smooth_line(whole, self.c.n("wing.step"), self.c.n("wing.smooth"))
        G = (G + G[::-1] * [1, -1, 1, 1, -1, 1]) / 2                                # exactly the same on both sides
        lead, trail = G[:, :3], G[:, 3:]
        way, chord = np.gradient((lead + trail) / 2, axis=0), trail - lead
        out = np.cross(way, chord)                                                 # outwards on the uprights, up on the blade
        out /= np.linalg.norm(out, axis=1, keepdims=True)
        sec = self.c.arr("wing.section")
        P = lead[:, None] + chord[:, None] * sec[None, :, :1] + out[:, None] * sec[None, :, 1:]
        flare, clear = self.c.n("wing.footFlare"), self.c.n("wing.clear")
        for end, nxt in ((0, 1), (-1, -2)):                                         # the feet stand on the hatch frame
            c = P[end].mean(0)
            foot = c[:2] + (P[end][:, :2] - c[:2]) * [1, flare]
            P[end] = self.sh.top.lift(foot) + [0, 0, 1.0]
            P[nxt][:, 2] = np.maximum(P[nxt][:, 2], P[end][:, 2] + clear)
        self.sc.hard("Wing", P.reshape(-1, 3), grid_faces(*P.shape[:2], wrap_cols=True), "paint", "Body", angle=38)

    def mirrors(self):
        """Housings cut off flat at the glass, each on a stalk that grows out of the door."""
        table, sq, n = np.array([[float(v) for v in el.text.split()] for el in self.c.children("mirror.sections")]), self.c.n("mirror.squareness"), 28
        s0, w0, lean = self.get("mirror.glassPlane", "s", "w", "lean")
        back = lambda w: s0 + lean * (w - w0)
        a = np.linspace(0, 2 * np.pi, n, endpoint=False)
        x, y = (np.sign(f(a)) * np.abs(f(a)) ** (2 / sq) for f in (np.cos, np.sin))
        rows = []
        for w, front, low, high in table:
            r = (back(w) - front) * self.c.n("mirror.fullness")
            rows.append(np.c_[np.minimum(front + r + x * r, back(w)), np.full(n, w), (low + high) / 2 + y * (high - low) / 2])
        V = np.vstack(rows)
        self.pair("Mirror", V, grid_faces(len(rows), n, wrap_cols=True) + [tuple(range(n)), tuple(range(len(V) - n, len(V)))], "paint", "Body", angle=40)
        o = np.array(round_corners(self.c.pts("mirror.glass"), 6))
        self.both("MirrorGlass", np.c_[back(o[:, 0]) + 1.0, o], [tuple(range(len(o)))], "mirrorGlass", "Trim", (1, -lean, 0))
        s, h, L, H = self.get("mirror.foot", "s", "h", "length", "height")
        ts, tw, th, tL, tH = self.get("mirror.head", "s", "w", "h", "length", "height")
        b = np.linspace(0, 2 * np.pi, 20, endpoint=False)
        base = self.sh.side.lift(np.c_[s + np.cos(b) * L / 2, h + np.sin(b) * H / 2])
        N = normals(self.b.cabin, base)
        head = np.c_[ts + np.cos(b) * tL / 2, tw + np.sin(b) * tH / 2 * -0.6, th + np.sin(b) * tH / 2]
        low, mid = base * 0.86 + head * 0.14 + N * 7, base * 0.55 + head * 0.45 + N * 9
        self.pair("MirrorStalk", np.vstack([base + N * 0.6, low, mid, head]), grid_faces(4, 20, wrap_cols=True), *self.STALK, angle=60)

    def handles(self):
        """An oval recess with a painted bar across it."""
        s, h, L, T, proud, rim = self.get("handle", "s", "h", "length", "height", "proud", "rim")
        P, side = self.m.panel, self.sh.side

        def oval(a, b, c, d):
            r = (d - c) * 0.49
            return side.lift(self.sh.even([(a, c, r), (b, c, r), (b, d, r), (a, d, r)], True))
        outer = oval(s - L / 2, s + L / 2, h - T / 2, h + T / 2)
        grip = oval(s - L / 2 + rim, s + L / 2 - rim, h - T / 2 + rim, h + T / 2 - rim)
        slot = oval(*self.c.nums("handle.slot"))
        self.two("HandleRim", P(side, outer, [grip], gap=0, flange=4, offset=0.8, edge=60, rows=()), "gapDark", "Trim")
        self.two("HandleBar", P(side, grip, [slot], gap=1.0, flange=proud + 3, offset=proud, edge=40, rows=(6,)), "paint", "Body")
        self.two("HandleSlot", P(side, grip, gap=0, flange=0, offset=0.5, edge=60, rows=()), "gapDark", "Trim")

    # screen and small parts ---------------------------------------------------
    def cowl_edges(self, w):
        """s of the bonnet's rear edge and of the windscreen's lower edge."""
        front, back = self.sh.line("bonnetRear"), self.sh.line("screenLow")
        w = np.abs(w)
        return np.interp(w, front[:, 1], front[:, 0]), np.interp(w, back[:, 1], back[:, 0])

    def ground(self, q):
        """Points on the cowl or the glass at these s,w and which way the glass there faces."""
        s, w = np.asarray(q, float).T
        a, b = self.cowl_edges(w)
        t, glass = np.clip((s - a) / np.maximum(b - a, 1), 0, 1), self.sh.top.lift(np.c_[np.maximum(s, b + 3), w])
        h = self.b.hood(np.minimum(s, a), w)[0] * (1 - t) + glass[:, 2] * t - self.c.n("cowl.drop") * (1 - t)
        return np.c_[s, w, np.where(s < b + 3, h, glass[:, 2])], normals(self.b.cabin, glass)

    def cowl(self):
        """The dark tray with its slots between bonnet and windscreen."""
        drop, tuck, under, end = self.get("cowl", "drop", "tuck", "underScreen", "halfWidth")
        w = np.linspace(-end, end, 61)
        a, b = self.cowl_edges(w)
        A = np.c_[a, w, self.b.hood(a, w)[0]]
        B = self.sh.top.lift(np.c_[np.maximum(b, a + 8), w])
        lay, slots, step = [A - np.c_[np.full(len(w), tuck), w * 0, np.full(len(w), drop + 3)], A - [0, 0, drop]], self.c.i("cowl.slots"), self.c.n("cowl.slotDepth")
        for i in range(slots):
            for x, z in ((0.12, 0), (0.62, 0), (0.7, step), (0.98, step)):
                t = (i + x) / slots
                lay.append(A * (1 - t) + B * t - [0, 0, drop * (1 - t) + z])
        G = np.stack([*lay, B + [8, 0, -under]], 1)
        self.sc.sheet("Cowl", G.reshape(-1, 3), grid_faces(*G.shape[:2]), "plastic", "Trim", (0, 0, 1), 28)

    def wipers(self):
        for el in self.c.children("wipers.each"):
            self.wiper("Wiper" + el.tag.capitalize(), "wipers.each." + el.tag)

    def wiper(self, name, k):
        """A blade between two points and an arm from its pivot to the blade; s,w seen from above."""
        lift, hold = self.get("wipers", "lift", "hold")
        o, (a, b) = np.array(self.c.pts(k + ".pivot")[0], float), np.array(self.c.pts(k + ".blade"), float)
        u, n = np.linspace(0, 1, 12), 12
        P, N = self.ground(o + (a + (b - a) * hold - o) * u[:, None])
        N = np.array([Curve(np.c_[u, N[:, i]], 0.3, 0.02)(u) for i in range(3)]).T
        C = P + N * np.interp(u, [0, 0.12, 0.6, 1], [lift, lift * 1.5, lift * 1.3, lift * 0.95])[:, None]
        V, F = sweep(C, N, [(-6, -3), (-6, 2), (-3, 4), (3, 4), (6, 2), (6, -3)])
        wide = np.interp(u, [0, 0.1, 0.5, 1], [1.3, 1.0, 0.75, 0.55])
        self.sc.hard(name + "Arm", (C[:, None] + (V.reshape(n, 6, 3) - C[:, None]) * wide[:, None, None]).reshape(-1, 3), F, "plastic", "Trim", angle=50)
        Q, M = self.ground(a + (b - a) * np.linspace(0, 1, 15)[:, None])
        V, F = sweep(Q, M, [(-3, -2), (-5, 9), (0, 13), (5, 9), (3, -2)])
        self.sc.hard(name + "Blade", V, F, "rubber", "Trim", angle=50)
        V, F = lathe([(0, lift + 9), (9, lift + 8), (13, lift + 2), (14, -4)], 18)
        self.sc.sheet(name + "Pivot", self.frame_at(P[0], N[0], (0, 1, 0))(V), F, "plastic", "Trim", lambda c, o=P[0] - N[0] * 5: c - o, 50)

    def small_parts(self):
        s, w, r = self.get("washers", "s", "w", "radius")
        dome = lambda r: lathe([(0, 7), (r * 0.6, 6), (r, 2), (r, -3)], 12)
        P = self.sh.bonnet.lift(np.array([[s, w]]))
        V, F = dome(r)
        self.both("Washer", self.frame_at(P[0], normals(self.b.hood_d, P)[0], (0, 1, 0))(V), F, "rubber", "Trim", (0, 0, 1), 50)
        P = self.sh.top.lift(np.array([[self.c.n("washers.rear"), 0.0]]))
        self.sc.sheet("WasherRear", self.frame_at(P[0], normals(self.b.cabin, P)[0], (0, 1, 0))(V), F, "rubber", "Trim", (0, 0, 1), 50)
        s, h, L, T, proud = self.get("lamps.marker", "s", "h", "length", "height", "proud")
        P = self.sh.side_nose.lift(np.array([[s, h]]))
        put = self.frame_at(P[0], normals(self.b.nose, P)[0], (1, 0, 0))
        for tag, k in (("_L", 1), ("_R", -1)):
            self.slab("Marker" + tag, (L, T, proud), lambda V, k=k: put(V) * [1, k, 1], "frontAmber", "Lights", 7, 2)
        s, w, r, tall = self.get("antenna", "s", "w", "radius", "height")
        A, k = self.sh.flank.snap(self.sh.top.lift(np.array([[s, abs(w)]])))[0], np.array([1, np.sign(w), 1])
        V, F = lathe([(r * 1.7, -3), (r * 1.6, 3), (r, 5), (r, tall - 3), (r * 0.8, tall), (0, tall)], 14)
        self.sc.sheet("Antenna", self.frame_at(A, np.array([0, 0.18, 0.984]), (1, 0, 0))(V) * k, F, "chrome", "Trim", lambda p: p - A * k + [0, 0, 1], 50)

    def flap(self):
        """The joint of the fuel flap on the car's right."""
        P = self.sh.side.lift(self.sh.even(self.c.pts("fuelFlap"), True))
        V, F = sweep(P, normals(self.b.cabin, P), [(-1.4, 0.5), (1.4, 0.5)], closed=True, close_profile=False)
        self.sc.sheet("FuelFlap", V * FLIP, F, "gapDark", "Trim", (0, -1, 0))

    def underbody(self):
        h, hw, sw, a, b, s0, s1 = self.get("underbody", "h", "halfWidth", "sillHalfWidth", "front", "rear", "sillFrom", "sillTo")
        V, F = [(a, -hw, h), (b, -hw, h), (b, hw, h), (a, hw, h)], [(0, 1, 2, 3)]
        for k in (1, -1):
            n = len(V)
            V += [(s0, k * hw, h), (s1, k * hw, h), (s1, k * sw, h), (s0, k * sw, h)]
            F.append((n, n + 1, n + 2, n + 3))
        self.sc.sheet("Underbody", np.array(V, float), F, "gapDark", "Underside", (0, 0, -1))
