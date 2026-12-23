"""Painted panels and glass, cut from the body surface along the traced outlines."""
import numpy as np
from .mesher import Geo, clean, round_corners, spaced, sweep
from .surface import Body, Curve, End, Side, Top, Wrap, normals


def offset_line(pts, d):
    """Shift an open 2D line sideways by d (to the right of its direction)."""
    p = np.asarray(pts, float)
    t = np.gradient(p, axis=0)
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    return p + np.c_[t[:, 1], -t[:, 0]] * d


class Shell:
    def __init__(self, cfg, mesher, scene):
        self.c, self.m, self.sc = cfg, mesher, scene
        self.b = b = Body(cfg)
        self.side, self.side_nose = Side(b.cabin), Side(b.nose)
        self.top, self.top_nose = Top(b.cabin, 750), Top(b.nose, 450)
        self.rear, self.front = End(b.cabin, 2300, 1), End(b.nose, -100, -1)
        self.screen_view = End(b.cabin, 1400, -1)
        self.wing = Wrap(b.nose, "shoulder", (560, 700), 170)
        self.corner = Wrap(b.cabin, "corner", (2900, 470), 250)
        self.hatch_wrap = Wrap(b.cabin, "hatch", (2720, 860), 260)
        self.step = mesher.border
        O = "outlines."
        self.o = lambda k: cfg.pts(O + k)
        self.gutter = Curve(self.o("gutter"), 14)
        s = np.arange(self.gutter.x0, self.gutter.x1 + 1, 16)
        self.gutter_line = np.c_[s, self.gutter(s)]
        self.door_top = offset_line(self.gutter_line, cfg.n(O + "gutterToDoor"))

    # helpers -----------------------------------------------------------------
    def arc(self, key, corner=None, closed=False):
        return spaced(round_corners(self.o(key), corner or self.m.corner, closed), self.step, closed)

    def arch_cut(self, key, centre_s, low_front, low_rear):
        """Wheel arch opening: the flare's outer line pulled in under the flare."""
        p = spaced(self.o(key), 12)
        c = np.array([centre_s, self.c.n("wheel.tyreRadius")])
        d = c - p
        q = p + d / np.linalg.norm(d, axis=1, keepdims=True) * self.c.n("outlines.archOverlap")
        top = int(np.argmax(q[:, 1]))
        i0 = next(i for i in range(top, -1, -1) if q[i, 1] < low_front or i == 0)
        i1 = next(i for i in range(top, len(q)) if q[i, 1] < low_rear or i == len(q) - 1)

        def cut(a, b, h):
            t = (h - a[1]) / (b[1] - a[1])
            return a + (b - a) * t
        return np.vstack([cut(q[i0], q[i0 + 1], low_front), q[i0 + 1:i1], cut(q[i1 - 1], q[i1], low_rear)])

    def crease_lines(self, s0, s1):
        s = np.arange(s0, s1 + 1, 30.0)
        drop = self.b.crease_drop
        return [np.c_[s, self.b.crease(s) + d] for d in (7, 0, -drop * 0.5, -drop, -drop - 16)]

    def mirror_loop(self, P):
        """Close a half outline that starts and ends on the centre line."""
        Q = P[::-1] * np.array([1, -1, 1.0])
        return clean(np.vstack([P, Q]))

    # outlines ----------------------------------------------------------------
    def door_loop(self):
        front = spaced(self.o("doorFront"), self.step)
        rear = spaced(self.o("doorRear"), self.step)
        k = self.door_top
        k = k[(k[:, 0] > front[0, 0] + 6) & (k[:, 0] < rear[-1, 0] - 4)]
        rear = rear[rear[:, 1] < np.interp(rear[:, 0], self.door_top[:, 0], self.door_top[:, 1])]
        tip = np.array([[self.o("doorRear")[-1][0], np.interp(self.o("doorRear")[-1][0], *self.door_top.T)]])
        flat = clean(np.vstack([front, rear, tip, k[::-1]]), 4)
        return self.side.lift(flat)

    def wing_loop(self):
        P = [self.front.lift(self.arc("fenderFront")), self.top_nose.lift(self.arc("hoodSide")),
             self.top_nose.lift(self.arc("wingRear")), self.side_nose.lift(self.arc("doorFront"))]
        sill = self.o("doorFront")[-1][1]
        bump = self.o("fenderBottomFront")[0][1]
        arch = self.arch_cut("frontArchOuter", 0.0, bump, sill)
        P += [self.side_nose.lift(arch[::-1]), self.side_nose.lift(self.arc("fenderBottomFront"))]
        return clean(np.vstack(P), 4)

    def quarter_loop(self):
        door = spaced(self.o("doorRear"), self.step)[::-1]
        top = np.interp(door[:, 0], *self.door_top.T)
        door = door[door[:, 1] < top]
        sill, bump = self.o("doorRear")[0][1], self.o("quarterBottomRear")[0][1]
        wb = self.c.n("dimensions.wheelbase")
        arch = self.arch_cut("rearArchOuter", wb, sill, bump)
        k = self.door_top
        k = k[(k[:, 0] > door[0, 0] + 6) & (k[:, 0] < self.o("hatchSide")[-1][0] - 14)]
        flat = [door, arch, self.arc("quarterBottomRear")]
        P = [self.side.lift(np.vstack(flat)), self.rear.lift(self.arc("rearPanelBottom")[::-1]),
             self.rear.lift(self.arc("hatchBottom")), self.rear.lift(self.arc("lampBottomRear")),
             self.side.lift(self.arc("lampSide")[::-1]), self.side.lift(self.arc("hatchSide")),
             self.side.lift(k[::-1])]
        return clean(np.vstack(P), 4)

    def lamp_loop(self):
        P = [self.rear.lift(self.arc("lampBottomRear")), self.side.lift(self.arc("lampSide")[::-1])]
        inner = self.rear.lift(self.arc("lampInner")[1:])
        a, b = P[1][-1], inner[-1]
        fa, fb = self.corner.flat(np.array([a, b]))
        k = 14
        top = self.corner.lift(np.array([fa + (fb - fa) * i / k for i in range(1, k)]))
        return clean(np.vstack(P + [top, inner[::-1]]), 4), top

    def hatch_loop(self):
        lamp, top = self.lamp_loop()
        P = [self.rear.lift(self.arc("hatchBottom")), self.rear.lift(self.arc("lampInner")[1:]), top[::-1],
             self.side.lift(self.arc("hatchSide")), self.top.lift(self.arc("hatchTop"))]
        return clean(self.mirror_loop(clean(np.vstack(P), 4)), 4)

    def hood_loop(self):
        P = [self.front.lift(self.arc("hoodFront")), self.top_nose.lift(self.arc("hoodSide")),
             self.top_nose.lift(self.arc("hoodRear")[::-1])]
        return self.mirror_loop(clean(np.vstack(P), 4))

    def roof_loop(self):
        k = self.gutter_line[self.gutter_line[:, 0] < self.o("hatchTop")[0][0] - 8]
        P = [self.screen_view.lift(self.arc("pillarFoot")), self.side.lift(k), self.top.lift(self.arc("hatchTop"))]
        return self.mirror_loop(clean(np.vstack(P), 4))

    def half_window(self, key, view):
        """Window drawn from the centre line outwards and mirrored."""
        p = [q for q in self.o(key)]
        full = [(-q[0], *q[1:]) for q in p[:0:-1]] + p
        full = full[:-1] if p[-1][0] == 0 else full
        full = [q for i, q in enumerate(full) if i == 0 or q[:2] != full[i - 1][:2]]
        flat = spaced(round_corners(full, self.m.corner), self.step, True)
        return view.lift(flat[:, ::-1] if isinstance(view, Top) else flat)

    def side_window(self, key):
        return self.side.lift(self.arc(key, closed=True))

    def cup_lines(self):
        """Rings that follow the wall of the cup behind the door handle, so the mesh can bend there."""
        k, out = self.b.cup, []
        for into in (0, 0.33, 0.67, 1):
            d = into * k["cupWall"]
            a, b, r = k["cupLength"] / 2 - d, k["cupHeight"] / 2 - d, max(k["cupCorner"] - d, 4)
            s, h = k["s"] - k["cupBack"], k["h"]
            ring = spaced(round_corners([(s - a, h - b, r), (s + a, h - b, r), (s + a, h + b, r), (s - a, h + b, r)], self.m.corner, True), 14, True)
            out.append(np.vstack([ring, ring[:1]]))
        return out

    # build -------------------------------------------------------------------
    def build(self):
        m, sc, paint = self.m, self.sc, "paint"
        centre = lambda P: np.abs(P[:, 1]) < 0.5
        wing, door, quarter = self.wing_loop(), self.door_loop(), self.quarter_loop()
        win_d, win_q = self.side_window("doorWindow"), self.side_window("rearWindow")
        lines_n = [np.c_[l[:, 0], l[:, 1]] for l in self.crease_lines(-640, 520)]
        lines_c = self.crease_lines(480, 3140)
        self.loops = dict(door=door, wing=wing, quarter=quarter, door_window=win_d, rear_window=win_q)
        parts = {
            "Wing": m.panel(self.wing, wing, lines=lines_n),
            "Door": m.panel(self.side, door, [win_d], lines=lines_c + self.cup_lines()),
            "Quarter": m.panel(self.corner, quarter, [win_q], lines=lines_c, open_edge=centre),
        }
        hinge = {"Door": (505.0, 780.0, 640.0)}
        for name, g in parts.items():
            for tag, geo, k in (("_L", g, 1), ("_R", g.mirrored(), -1)):
                o = hinge.get(name)
                sc.smooth(name + tag, geo, paint, "Body", origin=o and (o[0], o[1] * k, o[2]))
        hood, roof, hatch = self.hood_loop(), self.roof_loop(), self.hatch_loop()
        screen, back = self.half_window("screen", self.top), self.half_window("rearScreen", self.rear)
        w, h_top, r = self.o("plateRecess")[0]
        h_low = self.o("plateRecess")[1][1]
        recess = self.rear.lift(spaced(round_corners([(w, h_top, r), (w, h_low, r), (-w, h_low, r), (-w, h_top, r)],
                                                     m.corner), self.step, True))
        self.loops.update(hood=hood, roof=roof, hatch=hatch, screen=screen, rear_screen=back, recess=recess)
        at = self.b.ridge[0]
        s = np.arange(-640.0, 440, 30)
        ridge = [np.c_[s, np.full(len(s), k * (at + d))] for k in (1, -1) for d in (-15, -5, 5, 15)]
        sc.smooth("Bonnet", m.panel(self.top_nose, hood, lines=ridge), paint, "Body", origin=(400.0, 0, 930.0))
        sc.smooth("Roof", m.panel(self.top, roof, [screen]), paint, "Body")
        sc.smooth("Hatch", m.panel(self.hatch_wrap, hatch, [back, recess]), paint, "Body", origin=(2560.0, 0, 1370.0))
        lo, hi = self.c.pts("outlines.fenderFront")[0], self.c.pts("grille.outer")[1]
        band = self.front.lift(spaced([(-lo[0] + 2, lo[1]), (lo[0] - 2, lo[1]), (lo[0] - 2, hi[1] + 3),
                                       (-lo[0] + 2, hi[1] + 3)], self.step, True))
        sc.smooth("FrontPanel", m.panel(self.front, band), paint, "Body")
        dark = Geo()
        for proj, loop, edge in ((self.wing, wing, None), (self.side, door, None), (self.corner, quarter, centre)):
            g = m.backing_strip(proj, loop, edge)
            dark.merge(g).merge(g.mirrored())
        for proj, loop in ((self.top_nose, hood), (self.top, roof), (self.hatch_wrap, hatch)):
            dark.merge(m.backing_strip(proj, loop))
        sc.smooth("ShutLines", dark, "gapDark", "Body", quads=False)
        self.glass(win_d, win_q, screen, back)

    def glass(self, win_d, win_q, screen, back):
        m, sc = self.m, self.sc
        for name, proj, loop, mirror in (("DoorGlass", self.side, win_d, True), ("RearSideGlass", self.side, win_q, True),
                                         ("Windscreen", self.top, screen, False), ("RearScreen", self.hatch_wrap, back, False)):
            g = m.panel(proj, loop, gap=4, flange=0, offset=-6.0, edge=110, rows=())
            sc.smooth(name + ("_L" if mirror else ""), g, "glass", "Glass")
            if mirror:
                sc.smooth(name + "_R", g.mirrored(), "glass", "Glass")
        seal, big, back_w = (self.c.n("outlines." + k) for k in ("windowSeal", "screenSeal", "rearScreenSeal"))
        for name, proj, loop, width, mirror in (("DoorSeal", self.side, win_d, seal, True), ("RearSideSeal", self.side, win_q, seal, True),
                                                ("ScreenSeal", self.top, screen, big, False), ("RearScreenSeal", self.hatch_wrap, back, back_w, False)):
            P = proj.snap(clean(loop, 3))
            N = normals(proj.f, P)
            c = P.mean(0)
            prof = [(-3, -3), (-2.4, 1.6), (1, 3.4), (width * 0.55, 3.6), (width - 2, 1.4), (width, -2), (width, -9), (-3, -9)]
            V, F = sweep(P, N, prof, closed=True)
            mid = (P + (V.reshape(len(P), len(prof), 3)[:, 4]) * 1.0) / 2
            if np.linalg.norm(V.reshape(len(P), len(prof), 3)[:, 4] - c, axis=1).mean() > np.linalg.norm(P - c, axis=1).mean():
                V, F = sweep(P, N, prof, closed=True, flip=True)
            sc.hard(name + ("_L" if mirror else ""), V, F, "rubber", "Trim", angle=50)
            if mirror:
                sc.hard(name + "_R", V * [1, -1, 1], F, "rubber", "Trim", angle=50)
