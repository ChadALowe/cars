"""The Countach's body: painted panels with real gaps between them, cut out of the smooth solids of surface.py along the lines of
config/countach.xml ("outlines"), its glass, and the solid pieces that stand on it.
"""
import bpy
import numpy as np
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt
from golfkit.mesher import Geo, Mesher, area, clean, distance, inside, nearest, round_corners, spaced, sweep
from golfkit.surface import Curve, End, Side, Top, normals
from .surface import Above, Cap, Shape, Shoulder, pieces, trace

FLIP = np.array([1, -1, 1.0])
LEFT = np.array([1, 1, 1.0])
# by view: the two axes it is flat in, the axis towards the eye, and which way of it is outwards
VIEWS = {"side": ((0, 2), 1, 1.0), "top": ((0, 1), 2, 1.0), "under": ((0, 1), 2, -1.0), "front": ((1, 2), 0, -1.0), "rear": ((1, 2), 0, 1.0)}


def points(text):
    """ "s,w,h s,w,h ..." as an array."""
    return np.array([[float(v) for v in p.split(",")] for p in text.split()], float)


def flat(outline, holes, lines, step):
    """Triangles filling a closed outline (2D): the outline's and the other lines' points as given, and a grid of points about `step` apart.

    Returns points, triangles (those inside the outline) and, for each point, which of the given ones it is (-1: one of the grid).
    """
    loops = [outline, *holes]
    given = [p for loop in loops for p in loop] + [p for line in lines for p in line]
    edges, at = [], 0
    for loop in loops:
        edges += [(at + i, at + (i + 1) % len(loop)) for i in range(len(loop))]
        at += len(loop)
    for line in lines:
        edges += [(at + i, at + i + 1) for i in range(len(line) - 1)]
        at += len(line)
    low, high = outline.min(0), outline.max(0)
    rise = step * 0.866
    grid = [np.c_[x + (step / 2 if j % 2 else 0), np.full(len(x), y)] for j, y in enumerate(np.arange(low[1] + rise / 2, high[1], rise))
            for x in [np.arange(low[0] + step / 3, high[0], step)]]
    grid = np.vstack(grid) if grid else np.zeros((0, 2))
    if len(grid):
        keep = inside(outline, grid)
        for i, loop in enumerate(loops):
            keep &= distance(loop, grid) > step * 0.45
        for line in lines:
            keep &= distance(line, grid, closed=False) > step * 0.45
        grid = grid[keep]
    co, _, faces, back, _, _ = delaunay_2d_cdt([Vector(p) for p in [*given, *grid]], edges, [], 0, 1e-5, True)
    co = np.array([tuple(p) for p in co])
    faces = [tuple(f) for f in faces]
    mid = np.array([co[list(f)].mean(0) for f in faces])
    faces = [f for f, k in zip(faces, inside(outline, mid)) if k]
    was = np.array([min([i for i in b if i < len(given)], default=-1) for b in back])
    return co, faces, was


def flow(p, step):
    """A soft curve through all the points, about `step` between two of its own."""
    p = np.asarray(p, float)
    t = np.r_[0, np.cumsum(np.sqrt(np.linalg.norm(np.diff(p, axis=0), axis=1)))]
    q = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    u = np.r_[t[0] - (t[1] - t[0]), t, t[-1] + (t[-1] - t[-2])]
    out = []
    for i in range(1, len(q) - 2):
        a, b, c, d = u[i - 1:i + 3]
        x = np.linspace(b, c, max(2, int(np.ceil(np.linalg.norm(q[i + 1] - q[i]) / step)) + 1))[:, None]
        a1 = ((b - x) * q[i - 1] + (x - a) * q[i]) / (b - a)
        a2 = ((c - x) * q[i] + (x - b) * q[i + 1]) / (c - b)
        a3 = ((d - x) * q[i + 1] + (x - c) * q[i + 2]) / (d - c)
        b1, b2 = ((c - x) * a1 + (x - a) * a2) / (c - a), ((d - x) * a2 + (x - b) * a3) / (d - b)
        out.append((((c - x) * b1 + (x - b) * b2) / (c - b))[0 if i == 1 else 1:])
    return np.vstack(out)


def meet(p, q):
    """Where two lines cross: the numbers of the pieces and the point."""
    for i, (a, b) in enumerate(zip(p[:-1], p[1:])):
        for j, (c, d) in enumerate(zip(q[:-1], q[1:])):
            u, v = b - a, d - c
            z = u[0] * v[1] - u[1] * v[0]
            if abs(z) < 1e-9:
                continue
            t, k = ((c - a)[0] * v[1] - (c - a)[1] * v[0]) / z, ((c - a)[0] * u[1] - (c - a)[1] * u[0]) / z
            if 0 <= t <= 1 and 0 <= k <= 1:
                return i, j, a + u * t
    raise ValueError(f"two outlines do not cross: {p[0].round()} ... {p[-1].round()} and {q[0].round()} ... {q[-1].round()}")


class Body:
    def __init__(self, cfg, scene):
        self.c, self.sc, self.b = cfg, scene, None                      # "b": what the other cars' shared parts look for
        self.sharp = cfg.n("mesh.sharp")
        self.m, self.f = Mesher(cfg), Shape(cfg)
        n = lambda k: cfg.n("projections." + k)
        f = self.f
        self.shoulder = Shoulder(f.body, f["body.pivotWidth"], f["body.pivotHeight"], n("shoulderRadius"))
        self.side, self.over = Side(f.body), Above(f.body, f["body.pivotHeight"])
        self.ahead, self.behind = End(f.body, n("noseFrom"), -1), End(f.body, n("tailFrom"), 1)
        cap = lambda solid, k: Cap(solid, *cfg.nums("projections." + k))
        self.nose, self.tail, self.chin = cap(f.body, "nose"), cap(f.body, "tail"), cap(f.chin, "nose")
        self.chin_side, self.chin_ahead, self.skirt = Side(f.chin), End(f.chin, n("noseFrom"), -1), Side(f.skirt)
        self.cabin, self.cabin_side = Top(f.cabin, n("cabinFrom")), Side(f.cabin)
        self.dark = Geo()

    # lines -----------------------------------------------------------------------
    def line(self, key):
        """An outline of the settings: soft through its points with flow="yes", else straight between them with the corners' radii."""
        el, step = self.c.node("outlines." + key), self.m.border
        if el.get("flow") == "yes":
            return flow(self.c.pts("outlines." + key), step)
        return spaced(round_corners(self.c.pts("outlines." + key), self.m.corner, False), step)

    def ring(self, text_or_key, step=None):
        pts = self.c.pts("outlines." + text_or_key)
        return spaced(round_corners(pts, self.m.corner, True), step or self.m.border, True)

    def arch(self, name):
        """The edge of a wheel's opening in the panels, hidden under the flare: between the flare's lip and its foot."""
        lip, foot = self.flare(name)
        return lip[:, [0, 2]] + (foot - lip[:, [0, 2]]) * self.c.n("outlines.archShare")

    def flare(self, name, step=None):
        """A flare's lip (s, w, h) and its foot on the body (s, h), point for point."""
        k = f"body.flares.{name}."
        lip = np.array([[float(v) for v in p.split(",")] for p in self.c.text(k + "lip").split()])
        foot = self.c.arr(k + "foot")
        if len(lip) != len(foot):
            raise ValueError(f"{k[:-1]}: lip and foot need the same number of points")
        both = flow(np.c_[lip, foot], step or self.m.border * 0.8)
        return both[:, :3], both[:, 3:]

    @staticmethod
    def chain(*lines):
        return clean(np.vstack(lines), 3)

    @staticmethod
    def whole(half):
        """A half outline that starts and ends in the car's middle, closed with its mirror image."""
        half = np.array(half)
        half[[0, -1], 1] = 0
        return clean(np.vstack([half, half[::-1] * FLIP]), 3)

    def crests(self, proj, D, a, b, levels, leap=90.0):
        """Mesh lines beside an edge between two surfaces, D being the difference of their distances."""
        out = []
        for level in levels:
            out += pieces(trace(proj, D, np.asarray(a, float), np.asarray(b, float), level), leap)
        return out

    def put(self, name, geo, mat="paint", col="Body", both=True):
        self.sc.smooth(name + ("_L" if both else ""), geo, mat, col)
        if both:
            self.sc.smooth(name + "_R", geo.mirrored(), mat, col)

    def back(self, proj, loop, plain=None, both=True):
        g = self.m.backing_strip(proj, loop, plain)
        self.dark.merge(g)
        if both:
            self.dark.merge(g.mirrored())

    # build -----------------------------------------------------------------------
    def build(self):
        self.seams()
        self.front()
        self.doors()
        self.rear()
        self.canopy()
        self.spoiler()
        self.skirts()
        self.sc.smooth("ShutLines", self.dark, "gapDark", "Body", quads=False)
        for el in self.c.children("body.solids"):
            self.solid(el)

    def seams(self):
        """The lines that two panels share."""
        side, over, L = self.side.lift, self.over.lift, self.line
        self.front_arch, self.rear_arch = self.arch("front"), self.arch("rear")
        self.sill = L("sill")
        low = L("wingLow")
        i, j, p = meet(low, self.front_arch)
        self.wing_low, rest = np.vstack([low[:i + 1], p]), self.front_arch[j + 1:]
        self.chin_arch = np.vstack([self.front_arch[:j + 1], p])
        i, j, p = meet(rest, self.sill)
        self.front_open, sill = np.vstack([rest[:i + 1], p]), np.vstack([p, self.sill[j + 1:]])
        self.skirt_front = np.vstack([p, rest[i + 1:]])
        i, j, p = meet(sill, self.rear_arch)
        self.skirt_rear = np.vstack([self.rear_arch[:j + 1], p])
        self.rear_open, sill = np.vstack([p, self.rear_arch[j + 1:]]), np.vstack([sill[:i + 1], p])
        front, back = L("doorFront"), L("doorRear")
        i, j, a = meet(sill, front)
        k, m, b = meet(sill, back)
        self.sill_cut = sill
        self.sill_wing, self.sill_door, self.sill_rear = np.vstack([sill[:i + 1], a]), np.vstack([a, sill[i + 1:k + 1], b]), np.vstack([b, sill[k + 1:]])
        self.door_front, self.door_rear = side(np.vstack([a, front[j + 1:]])), np.vstack([b, back[m + 1:]])
        self.under_screen = over(L("underScreen"))
        self.seam = over(L("bonnetSeam"))
        seam = self.shoulder.flat(self.chain(side(L("tailSeam")), over(L("tailSeamTop"))))
        self.tail_seam = self.shoulder.lift(spaced(seam, self.m.border * 0.6))                       # both panels follow the same points round the shoulder
        self.bay_edge = over(L("bayEdge"))

    def shoulder_lines(self, s0, s1):
        """Mesh lines along the shoulder between two places."""
        f, s = self.f, np.arange(s0, s1, self.m.edge * 0.8)
        D = lambda P: f.top_d(P[:, 0], np.abs(P[:, 1]), P[:, 2]) - f.side_d(P[:, 0], np.abs(P[:, 1]), P[:, 2])
        return self.crests(self.shoulder, D, np.c_[s, np.full(len(s), 0.0)], np.c_[s, np.full(len(s), self.shoulder.quarter + 200)], self.c.nums("mesh.shoulderLines"))

    def front(self):
        """Wings with their lamps, the lid in front with its frame, and the painted band across the nose."""
        m, L, flat = self.m, self.line, self.shoulder.flat
        end = self.side.lift(L("bandEnd"))
        top = self.ahead.lift(L("bandTop"))
        band_top = self.nose.lift(spaced(np.vstack([self.nose.flat(top), self.nose.flat(end[:1])]), m.border))
        i = int(np.argmin(np.abs(band_top[:, 1] - self.seam[0, 1])))
        wing = self.chain(band_top[i:], end, self.side.lift(self.wing_low), self.side.lift(self.front_open), self.side.lift(self.sill_wing), self.door_front,
                          self.under_screen, self.seam[::-1])
        lamp, lid = (self.over.lift(self.ring(k)) for k in ("lamp", "lampLid"))
        lines = self.shoulder_lines(self.c.n("mesh.frontFrom"), 300) + [flat(self.over.lift(L("bonnetSeam") + [0, d])) for d in self.c.nums("mesh.seamLines")]
        self.put("Fender", m.panel(self.shoulder, wing, [lamp, lid], lines=lines))
        self.put("LampLid", m.panel(self.over, lid))
        self.back(self.shoulder, wing)
        self.back(self.over, lid)
        self.lamp(lamp)
        # the lid, and the frame that is left of the panel around it
        front = band_top[:i + 1]
        cover = self.over.lift(L("lid"))
        i = int(np.argmin(np.abs(front[:, 1] - cover[0, 1])))
        lid = self.whole(self.chain(front[:i], cover))
        self.put("Bonnet", m.panel(self.over, lid), both=False)
        half = self.chain(front[i:], self.seam, self.over.lift(L("cowl")))
        frame = clean(np.vstack([half, half[::-1] * FLIP, (cover * FLIP), cover[::-1]]), 3)
        self.put("Cowl", m.panel(self.over, frame, rows=()), both=False)
        self.back(self.over, lid, both=False)
        low = self.ahead.lift(L("bandLow"))
        low = self.nose.lift(spaced(np.vstack([self.nose.flat(low), self.nose.flat(end[-1:])]), m.border))
        band = self.whole(self.chain(band_top, end, low[::-1]))
        D = lambda P: self.f.nose_d(P[:, 0], np.abs(P[:, 1]), P[:, 2]) - self.f.side_d(P[:, 0], np.abs(P[:, 1]), P[:, 2])
        h = np.linspace(*self.c.nums("mesh.bandHeights"), 5)
        corner = self.crests(self.nose, D, np.c_[np.full(5, 500.0), h], np.c_[np.full(5, 1200.0), h], self.c.nums("mesh.cornerLines"), 300)
        self.put("NoseBand", m.panel(self.nose, band, lines=corner + [q * [-1, 1] for q in corner], edge=self.c.n("mesh.bandEdge")), both=False)
        self.back(self.nose, band, both=False)

    def lamp(self, loop):
        """The lamp in the wing: a black frame, a bowl with its amber end, and a ribbed lens flush with the paint."""
        k = lambda q: self.c.n("body.lamp." + q)
        p = self.over.flat(loop)
        lens = self.inset(p, k("frame"))
        self.put("LampFrame", self.m.panel(self.over, loop, [self.over.lift(lens)], gap=1, flange=k("deep"), offset=-k("back"), edge=60, rows=()), "gloss", "Trim")
        deep = self.over.lift(self.inset(p, k("frame") * 0.5))
        self.put("LampBowl", self.m.panel(self.over, deep, gap=0, flange=0, offset=-k("deep"), edge=60, rows=()), "headBowl", "Trim")
        inner = self.over.lift(self.ring("lampAmber"))
        self.put("LampAmber", self.m.panel(self.over, inner, gap=0, flange=10, offset=-k("deep") * 0.6, edge=60, rows=()), "frontAmber", "Trim")
        for i, w in enumerate(np.arange(lens[:, 1].min() + k("rib"), lens[:, 1].max(), k("rib"))):
            s = lens[np.abs(lens[:, 1] - w) < k("rib") * 2, 0]
            bar = np.array([[s.min() + 3, w - 1.2], [s.max() - 3, w - 1.2], [s.max() - 3, w + 1.2], [s.min() + 3, w + 1.2]])
            self.put(f"LampRib{i}", self.m.panel(self.over, self.over.lift(bar), gap=0, flange=0, offset=-k("deep") * 0.5, edge=60, rows=()), "headGlass", "Glass")
        self.put("LampGlass", self.m.panel(self.over, self.over.lift(lens), gap=0, flange=0, offset=-k("back"), edge=60, rows=()), "headGlass", "Glass")

    def duct_parts(self):
        """The intake's outline cut where the door ends: its part in the door and the one behind it."""
        ring = self.ring("duct", self.m.border * 0.8)
        ring = np.roll(ring, -int(np.argmin(ring[:, 0])), 0)
        far = int(np.argmax(ring[:, 0]))
        one, two = ring[:far + 1], np.vstack([ring[far:], ring[:1]])[::-1]                                   # from the tip backwards along both edges
        upper, lower = (one, two) if one[:, 1].mean() > two[:, 1].mean() else (two, one)
        i, a, p = meet(self.door_rear, lower)
        j, b, q = meet(self.door_rear, upper)
        rear = self.door_rear
        return dict(low=rear[:i + 1], high=rear[j + 1:], p=p, q=q,
                    door=np.vstack([p, lower[:a + 1][::-1], upper[1:b + 1], q]), quarter=np.vstack([p, lower[a + 1:], upper[b + 1:][::-1], q]), ring=ring)

    def doors(self):
        lift = self.side.lift
        self.duct = d = self.duct_parts()
        loop = self.chain(self.door_front[::-1], lift(self.sill_door), lift(d["low"]), lift(d["door"]), lift(d["high"]), self.over.lift(self.line("doorTop")))
        self.put("Door", self.m.panel(self.shoulder, loop, lines=self.shoulder_lines(150, 1540)))
        self.back(self.shoulder, loop)
        # the intake: a ramp going deeper towards the back, and its walls
        ring = d["ring"]
        s0, s1 = ring[:, 0].min(), ring[:, 0].max()
        deep = lambda s: self.c.n("body.ductDepth") * np.clip((s - s0) / (s1 - s0), 0, 1)
        P = lift(ring)
        uv, faces, _ = flat(ring, [], [], 70)
        Q = lift(uv) - np.c_[0 * uv[:, 0], deep(uv[:, 0]) + 6, 0 * uv[:, 0]]
        n = len(ring)
        W = np.vstack([P - [0, 3, 0], P - np.c_[np.zeros(n), deep(P[:, 0]) + 6, np.zeros(n)]])
        c = P.mean(0)
        self.sheet("DuctFloor", Q, faces, "plastic", np.array([0, 1.0, 0]), "Trim")
        self.sheet("DuctWall", W, [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)], "gapDark", lambda q: (c - q) * [1, 0, 1], "Trim")

    def rear(self):
        """The flanks up to the engine bay, the bay's floor, and the whole tail in one piece."""
        lift, d, seam = self.side.lift, self.duct, self.tail_seam
        dense = spaced(seam, 4)
        plain = lambda P: nearest(dense, np.c_[P[:, 0], np.abs(P[:, 1]), P[:, 2]]) < 5
        hem = lift(self.line("quarterLow"))
        loop = self.chain(lift(d["low"]), lift(d["quarter"]), lift(d["high"]), self.over.lift(self.line("quarterFront")), self.bay_edge, seam[::-1], hem[::-1], lift(self.rear_open[::-1]), lift(self.sill_rear[::-1]))
        louvre = self.over.lift(self.ring("louvre"))
        flat = self.shoulder.flat
        rim = [np.c_[s, self.f["body.gutter"](s) + k] for s in [np.arange(1800, 3090, 60.0)] for k in self.c.nums("mesh.gutterLines")]
        lines = self.shoulder_lines(1540, 3120) + [flat(self.over.lift(q)) for q in rim]
        self.put("Quarter", self.m.panel(self.shoulder, loop, [louvre], lines=lines, open_edge=plain))
        self.back(self.shoulder, loop, plain)
        self.louvres(louvre)
        bay = self.chain(self.over.lift(self.line("bayFront")), self.bay_edge, self.over.lift(self.line("bayRear")))
        across = self.over.lift(self.line("bayRear"))
        dense_bay = spaced(across, 4)
        plain_bay = lambda P: nearest(dense_bay, np.c_[P[:, 0], np.abs(P[:, 1]), P[:, 2]]) < 5
        bay = self.whole(bay)
        self.put("EngineDeck", self.m.panel(self.over, bay, open_edge=plain_bay), both=False)
        self.back(self.over, bay, plain_bay, both=False)
        # the tail
        low = self.chain(hem[-1:], self.behind.lift(self.line("tailLow")))
        half = self.chain(across[::-1], seam[::-1], low)
        both = lambda P: plain(P) | plain_bay(P)
        f = self.f
        others = lambda P: np.maximum(f.top_d(P[:, 0], np.abs(P[:, 1]), P[:, 2]), f.side_d(P[:, 0], np.abs(P[:, 1]), P[:, 2]))
        D = lambda P: f.tail_d(P[:, 0], np.abs(P[:, 1]), P[:, 2]) - others(P)
        a = np.radians(np.arange(-35, 91, 4.0))
        mid = np.array([0, self.c.nums("projections.tail")[2]])
        out = np.c_[np.cos(a), np.sin(a)]
        edge = self.crests(self.tail, D, mid + out * 60, mid + out * np.minimum(1120, 540 / np.maximum(out[:, 1:], 0.1)), self.c.nums("mesh.tailLines"), 260)
        s = np.arange(self.tail_seam[-1, 0] + 4, self.c.nums("mesh.tailRows")[-1], 25)
        edge += [self.tail.flat(self.over.lift(np.c_[s, f["body.gutter"](s) + k])) for k in self.c.nums("mesh.gutterLines")]
        w = np.arange(f["body.gutter"](s[:1])[0] + 24, self.tail_seam[:, 1].max() - 80, 40)
        edge += [self.tail.flat(self.over.lift(np.c_[np.full(len(w), x), w])) for x in self.c.nums("mesh.tailRows")]
        self.put("Tail", self.m.panel(self.tail, self.whole(half), lines=edge + [q * [-1, 1] for q in edge], open_edge=both), both=False)

    def louvres(self, loop):
        """Black slats across the opening over the engine."""
        k = lambda q: self.c.n("body.louvres." + q)
        p = self.over.flat(loop)
        self.put("LouvreFloor", self.m.panel(self.over, loop, gap=0, flange=0, offset=-k("deep"), edge=120, rows=()), "gapDark", "Trim")
        n = int(k("count"))
        s0, s1 = p[:, 0].min(), p[:, 0].max()
        for i, s in enumerate(np.linspace(s0, s1, n + 1)[:-1]):
            at = lambda x: p[np.abs(p[:, 0] - x) < 40, 1]
            a, b = s + 6, s + (s1 - s0) / n * k("share")
            q = np.array([[x, w] for x in (a, b) for w in np.linspace(at((a + b) / 2).min() + 4, at((a + b) / 2).max() - 4, 5)])
            P = self.over.lift(q)
            N = normals(self.f.body, P)
            P += N * np.where(q[:, :1] == a, -k("low"), k("high"))
            under = P - N * k("thick")
            F = [(j, j + 1, j + 6, j + 5) for j in range(4)] + [(10 + j + 5, 10 + j + 6, 10 + j + 1, 10 + j) for j in range(4)] + [(5 + j, 6 + j, 16 + j, 15 + j) for j in range(4)] + [(j + 1, j, 10 + j, 11 + j) for j in range(4)]
            for tag, way in (("_L", LEFT), ("_R", FLIP)):
                self.sc.hard(f"Louvre{i}{tag}", np.vstack([P, under]) * way, F, "plastic", "Trim", angle=30)

    def canopy(self):
        """Roof, pillars and window frames in one painted piece, and its glass."""
        m, L, f = self.m, self.line, self.f
        lift, side = self.cabin.lift, self.cabin_side.lift
        windows = {k: side(self.ring(k)) for k in ("windowFront", "windowDoor", "windowRear")}
        half = self.chain(lift(L("roofBack")), lift(L("cabinFoot")), lift(L("screenEdge")[::-1]))
        holes = [P * k for k in (LEFT, FLIP) for P in windows.values()]
        D = lambda P: np.maximum(f.screen_d(P), f.roof_d(P)) - f.pane_d(P)
        s = np.arange(150.0, f.n("cabin.back") - 10, m.edge * 0.8)
        crest = self.crests(self.cabin, D, np.c_[s, np.full(len(s), 380.0)], np.c_[s, np.full(len(s), 900.0)], self.c.nums("mesh.cabinLines"))
        self.put("Canopy", m.panel(self.cabin, self.whole(half), holes, lines=crest + [q * [1, -1] for q in crest]), both=False)
        self.back(self.cabin, self.whole(half), both=False)
        for name, loop in windows.items():
            tag = name[6:]
            self.put("Glass" + tag, m.panel(self.cabin, loop, gap=2, flange=0, offset=-self.c.n("outlines.glassIn"), edge=110, rows=()), "glass", "Glass")
            self.seal("Seal" + tag, self.cabin, loop, self.c.n("outlines.windowSeal"))
        screen = self.whole(self.chain(lift(L("screenFoot")), lift(L("screenEdge")[::-1])))
        self.put("Windscreen", m.panel(self.cabin, screen, gap=2, flange=0, offset=-self.c.n("outlines.glassIn"), edge=110, rows=()), "glass", "Glass", both=False)
        self.seal("ScreenSeal", self.cabin, screen, self.c.n("outlines.screenSeal"), both=False)
        # the small upright window behind the seats
        s = f.n("cabin.back") - self.c.n("outlines.backWindowIn")
        q = self.c.arr("outlines.backWindow")
        q = np.vstack([q, q[::-1] * [-1, 1]])
        uv, faces, _ = flat(clean(spaced(q, 120, True)), [], [], 120)
        self.sheet("BackWindow", np.c_[np.full(len(uv), s), uv], faces, "gloss", np.array([1.0, 0, 0]), "Trim", both=False)

    def seal(self, name, proj, loop, width, both=True):
        P = proj.snap(clean(loop, 3))
        N = normals(proj.f, P)
        prof = [(-3, -3), (-2.2, 1.2), (1, 2.2), (width - 2, 1.0), (width, -1), (width, -9), (-3, -9)]
        V, F = sweep(P, N, prof, closed=True)
        G = V.reshape(len(P), len(prof), 3)
        c = P.mean(0)
        if np.linalg.norm(G[:, 4] - c, axis=1).mean() > np.linalg.norm(P - c, axis=1).mean():
            V, F = sweep(P, N, prof, closed=True, flip=True)
        for tag, k in (("_L", LEFT), ("_R", FLIP)) if both else (("", LEFT),):
            self.sc.hard(name + tag, V * k, F, "gloss", "Trim", angle=50)

    def spoiler(self):
        """The chin under the nose, round to the front wheels, with real openings in it."""
        lift, side = self.chin.lift, self.chin_side.lift
        up = np.vstack([self.chin.flat(self.chin_ahead.lift(self.line("chinTop"))), self.chin.flat(side(self.wing_low[self.wing_low[:, 0] > self.c.n("outlines.chinFrom")]))])
        low = np.vstack([self.chin.flat(self.chin_ahead.lift(self.line("chinLow"))), self.chin.flat(side(self.line("chinLowSide")))])
        arch = self.chin.flat(side(self.chin_arch))[::-1]
        soft = lambda q: spaced(q, self.m.border)
        half = lift(self.chain(soft(up), arch, soft(low)[::-1]))
        slots = {k: self.chin_ahead.lift(self.ring(k)) for k in ("slotOuter", "slotInner", "fog")}
        holes = [P * k for k in (LEFT, FLIP) for P in slots.values()]
        loop = self.whole(half)
        rows = [np.c_[np.linspace(-1300, 1300, 90), np.full(90, h)] for h in self.c.nums("mesh.chinRows")]
        self.put("Chin", self.m.panel(self.chin, loop, holes, lines=rows, edge=self.c.n("mesh.bandEdge"), flange=self.c.n("body.chinFlange")), both=False)
        for name, P in slots.items():
            if name != "fog":
                self.put("ChinHole" + name[4:], self.m.panel(self.chin, P, gap=0, flange=0, offset=-self.c.n("body.chinFlange") + 2, edge=90, rows=()), "gapDark", "Trim")
        P = slots["fog"]
        self.put("FogBowl", self.m.panel(self.chin, P, gap=0, flange=0, offset=-22, edge=60, rows=()), "headBowl", "Trim")
        self.put("FogGlass", self.m.panel(self.chin, P, gap=1, flange=0, offset=-3, edge=60, rows=()), "headGlass", "Glass")
        self.seal("FogFrame", self.chin, P, 7)

    def skirts(self):
        lift = self.skirt.lift
        loop = lift(self.chain(self.skirt_front, self.line("skirtLow"), self.skirt_rear, self.sill_cut[::-1]))
        slots = [lift(spaced(round_corners([tuple(float(v) for v in p.split(",")) for p in el.text.split()], 4, True), self.m.border, True)) for el in self.c.children("outlines.skirtSlots")]
        self.put("Skirt", self.m.panel(self.skirt, loop, slots, flange=self.c.n("body.skirtFlange")))
        for i, P in enumerate(slots):
            self.put(f"SkirtHole{i}", self.m.panel(self.skirt, P, gap=0, flange=0, offset=-self.c.n("body.skirtFlange") + 1, edge=90, rows=()), "gapDark", "Trim")

    # pieces ----------------------------------------------------------------------
    def sheet(self, name, P, faces, mat, toward, col, both=True):
        """An open sheet on the left and its mirror image on the right."""
        for tag, k in (("_L", LEFT), ("_R", FLIP)) if both else (("", LEFT),):
            turn = (lambda c, k=k: toward(c * k) * k) if callable(toward) else toward * k
            self.sc.sheet(name + tag, P * k, faces, mat, col, turn, self.sharp)

    def solid(self, el):
        """Rings of the same number of corners "s,w,h" and everything between them, its edges rounded by "bevel"."""
        rings = [points(r.text) for r in el]
        n = len(rings[0])
        if any(len(r) != n for r in rings):
            raise ValueError(f"body.solids {el.get('name')}: all rings need the same number of corners")
        F = [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i) for k in range(len(rings) - 1) for i in range(n)]
        F += [tuple(range(n)), tuple(range(len(rings) * n - 1, (len(rings) - 1) * n - 1, -1))]
        for tag, k in (("_L", LEFT), ("_R", FLIP)) if el.get("both") == "yes" else (("", LEFT),):
            self.rounded(el.get("name") + tag, np.vstack(rings) * k, F, el.get("material"), "Trim", float(el.get("bevel")), int(el.get("steps")), int(el.get("soft")))

    def rounded(self, name, V, F, mat, col, bevel, steps, soft):
        """A solid with rounded edges, or, with `soft`, melted into a smooth shape by so many rounds of subdivision."""
        ob = self.sc.hard(name, V, F, mat, col, angle=self.sharp)
        if soft:
            mod = ob.modifiers.new("Soft", "SUBSURF")
            mod.levels = mod.render_levels = soft
        if bevel > 0:
            mod = ob.modifiers.new("Round", "BEVEL")
            mod.width, mod.segments, mod.limit_method, mod.angle_limit, mod.harden_normals = bevel / 1000, steps, "ANGLE", np.radians(self.sharp), True
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        ob.modifiers.clear()
        ob.data = me
        if soft:
            me.shade_smooth()
        return ob

    @staticmethod
    def inset(flat_loop, d):
        """A closed flat outline drawn d further in."""
        p = spaced(flat_loop, max(2.0, d / 4), True)
        t = np.roll(p, -1, 0) - np.roll(p, 1, 0)
        n = np.c_[-t[:, 1], t[:, 0]] / np.linalg.norm(t, axis=1, keepdims=True) * np.sign(area(p))
        q = p + n * d
        return clean(q[distance(p, q) > d * 0.985], 3)
