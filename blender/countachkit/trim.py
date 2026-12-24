"""Everything on the folded body: lamps and black trims laid onto it, shut lines, lettering, plates, the four pipes, the big wing
and what is under the car."""
import numpy as np
from golfkit.mesher import grid_faces, spaced
from golfkit.trim import Trim as Shared, lathe
from suprakit.trim import Trim as Solid
from tuningkit.skin import Skin, even
from .body import FLIP, VIEWS, flat, flow

LEFT = np.array([1, 1, 1.0])


class Trim(Shared):
    def __init__(self, cfg, mesher, scene, body):
        self.c, self.m, self.sc, self.sh, self.b = cfg, mesher, scene, body, None
        self.wb = cfg.n("dimensions.wheelbase")

    def build(self):
        import bpy
        bpy.context.view_layer.update()
        self.skin = Skin(self.sc, list(self.sc.objects))                  # the bare body: what is laid on it follows this
        for part in (self.patches, self.ribbons, self.lettering, self.pipes, self.flares, self.wing, self.wheelhouses, self.underbody):
            part()

    # laid onto the body ----------------------------------------------------------
    def cast(self, view, q, lift, name):
        """Points of a view (2D) on the body, `lift` out from it."""
        axes, third, out = VIEWS[view]
        P = np.zeros((len(q), 3))
        P[:, list(axes)] = q
        for p in P:
            s, w, h = p
            v = self.skin.side(s, h) if view == "side" else self.skin.top(s, w) if view == "top" else self.skin.end(w, h, int(out))
            if not np.isfinite(v):
                raise ValueError(f"{name}: nothing of the body at {p.round()} in the {view} view")
            p[third] = v + out * lift
        return P

    def laid(self, name, V, F, mat, view, both=True):
        axes, third, out = VIEWS[view]
        toward = np.zeros(3)
        toward[third] = out
        for tag, k in (("_L", LEFT), ("_R", FLIP)) if both else (("", LEFT),):
            self.sc.sheet(name + tag, V * k, F, mat, "Trim", toward * k, 40)

    def patches(self):
        step = self.c.n("mesh.patchStep")
        for i, el in enumerate(self.c.children("body.patches")):
            view = el.get("view")
            loop = spaced(np.array([[float(v) for v in p.split(",")] for p in el.text.split()]), step, True)
            uv, faces, _ = flat(loop, [], [], step)
            self.laid(f"Patch{i}", self.cast(view, uv, float(el.get("lift")), f"patch {i}"), faces, el.get("material"), view)

    def ribbons(self):
        step = self.c.n("mesh.ribbonStep")
        for i, el in enumerate(self.c.children("body.ribbons")):
            view, half = el.get("view"), float(el.get("width")) / 2
            line = spaced(np.array([[float(v) for v in p.split(",")] for p in el.text.split()]), step)
            d = np.gradient(line, axis=0)
            n = np.c_[-d[:, 1], d[:, 0]] / np.linalg.norm(d, axis=1, keepdims=True)
            q = np.stack([line + n * half, line - n * half], 1).reshape(-1, 2)
            self.laid(f"Line{i}", self.cast(view, q, float(el.get("lift")), f"ribbon {i}"), grid_faces(len(line), 2), el.get("material"), view, el.get("single") != "yes")

    def lettering(self):
        k = "body.lettering."
        behind = lambda w, h, lift: np.array([self.skin.end(w, h, 1) + lift, w, h])
        ahead = lambda w, h, lift: np.array([self.skin.end(w, h, -1) - lift, w, h])
        # the script on the tail
        c = lambda q: self.c.n(k + "name." + q)
        put = self.frame_at(behind(c("w"), c("h"), c("lift")), np.array([1.0, 0, 0]), (0, -1, 0))
        V, F = self.text_mesh(self.c.text(k + "name.text"), c("width"), c("height"), 4)
        self.sc.hard("Script", put(V), F, self.c.text(k + "name.material"), "Trim", angle=30)
        for tag, where, way, right in (("Rear", behind, (1.0, 0, 0), (0, -1, 0)), ("Front", ahead, (-1.0, 0, 0), (0, 1, 0))):
            key = k + tag.lower() + "Plate."
            c = lambda q: self.c.n(key + q)
            put = self.frame_at(where(c("w"), c("h"), c("lift")), np.array(way), right)
            self.slab(tag + "Plate", (c("width"), c("height"), 4), put, "plateWhite", "Trim", 10, 1.5)
            V, F = self.text_mesh(self.c.text(key + "text"), c("width") * 0.82, c("height") * 0.56, 1.5, 0.028)
            self.sc.hard(tag + "PlateInk", put(V + [0, 0, 4]), F, "plateInk", "Trim", angle=30)
        toward = np.array([0, 0, 1.0])
        for name, mat, inset, lift in (("NoseSign", "emblem", 0, 5), ("NoseSignField", "gloss", 3, 6.5), ("NoseSignMark", "emblem", 13, 8)):
            q = flow(np.vstack([self.c.arr(k + "noseSign")] * 2)[:len(self.c.arr(k + "noseSign")) + 1], 6)[:-1]
            uv, faces, _ = flat(self.sh.inset(q, inset) if inset else q, [], [], 14)
            self.sc.sheet(name, self.cast("top", uv, lift, "nose sign"), faces, mat, "Trim", toward, 40)

    # solid pieces ----------------------------------------------------------------
    def pipes(self):
        k = "body.pipes."
        s, h, r, long, wall = (self.c.n(k + q) for q in ("s", "h", "radius", "length", "wall"))
        i = 0
        for side in (1, -1):
            for w in self.c.nums(k + "at"):
                C = np.array([s, side * w, h])
                for tag, mat, prof in (("Exhaust", "chrome", [(r - wall, -long / 3), (r - wall, -3), (r - wall / 2, 0), (r, -3), (r, -long)]),
                                       ("ExhaustThroat", "gapDark", [(0.0, -long / 3), (r - wall + 0.5, -long / 3)])):
                    V, F = lathe(prof, 20)
                    P = C + np.c_[V[:, 2], V[:, 0], V[:, 1]]
                    if tag == "Exhaust":
                        self.sc.hard(f"{tag}{i}", P, F, mat, "Trim", angle=40)
                    else:
                        self.sc.sheet(f"{tag}{i}", P, F, mat, "Trim", (1, 0, 0), 40)
                i += 1

    def flares(self):
        """Round lips over the wheels: out of the body in a hollow-free bow, round the edge, and back in towards the wheel."""
        k = "body.flares."
        prof, edge, sink, back = self.c.arr(k + "profile"), *(self.c.n(k + q) for q in ("edge", "sink", "back"))
        a = np.radians([15, 45, 75, 100])
        for name in ("front", "rear"):
            lip, foot = self.sh.flare(name)
            base = self.cast("side", foot, -sink, f"flare {name}")
            along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(foot, axis=0), axis=1))]
            base[:, 1] = even(along, base[:, 1], self.c.n(k + "soft"))                              # over the step where door and skirt meet
            out = lip - base
            level = out * [1, 0, 1]
            inward = level / np.maximum(np.linalg.norm(level, axis=1, keepdims=True), 1e-6)
            rows = [base - [0, 12, 0]] + [base + out * [x, y, x] for x, y in prof]
            corner = lip - inward * edge - [0, edge, 0]
            rows += [corner + inward * edge * np.sin(t) + [0, edge * np.cos(t), 0] for t in a]
            rows += [lip - [0, back * 0.4, 0], lip - [0, back, 0]]
            G = np.stack(rows, 1)
            for tag, way in (("_L", LEFT), ("_R", FLIP)):
                self.sc.hard(f"Flare{name.capitalize()}{tag}", G.reshape(-1, 3) * way, grid_faces(len(lip), G.shape[1]), "paint", "Body", angle=40)

    def wing(self):
        k = "body.wing."
        rows = [tuple(float(v) for v in p.split(",")) for p in self.c.text(k + "rows").split()]
        section = self.c.arr(k + "section")
        half = [np.c_[s + section[:, 0] * chord, np.full(len(section), w), h + section[:, 1] * chord] for w, s, h, chord in rows]
        G = np.array([r * FLIP for r in half[:0:-1]] + half)
        n, m = G.shape[:2]
        F = grid_faces(n, m, wrap_cols=True) + [tuple(range(m)), tuple(range((n - 1) * m, n * m))]
        self.sc.hard("WingBlade", G.reshape(-1, 3), F, "paint", "Trim", angle=32)
        # the plates on its ends
        w, s, h, chord = rows[-1]
        outline = self.c.arr(k + "endPlate") * chord + [s, h]
        thick = self.c.n(k + "endThick")
        V, F = Solid.solid([spaced(outline, 60, True)], thick)
        P = np.c_[V[:, 0], w - thick / 2 + V[:, 2], V[:, 1]]
        post = lambda q: self.c.n(k + "post." + q)
        for tag, side in (("_L", LEFT), ("_R", FLIP)):
            self.sc.hard("WingEnd" + tag, P * side, F, "paint", "Trim", angle=30)
            foot, head = self.c.arr(k + "post.foot"), self.c.arr(k + "post.head")
            ring = np.vstack([foot, head[::-1]])
            V, G = Solid.solid([spaced(ring, 80, True)], post("thick"))
            self.sc.hard("WingPost" + tag, np.c_[V[:, 0], post("w") - post("thick") / 2 + V[:, 2], V[:, 1]] * side, G, "paint", "Trim", angle=30)

    # underneath --------------------------------------------------------------------
    def wheelhouses(self):
        """A closed, dark housing over each wheel."""
        high, low, inset, leg = (self.c.n("wheelhouse." + q) for q in ("h", "low", "inset", "legInset"))
        for name, axle in (("front", 0.0), ("rear", self.wb)):
            R, inner = self.c.n(f"wheelhouse.{name}.radius"), self.c.n(f"wheelhouse.{name}.inner")
            a = np.linspace(0, np.pi, 17)
            line = np.vstack([[(axle - R, low)], np.c_[axle - R * np.cos(a), high + R * np.sin(a)], [(axle + R, self.c.n(f"wheelhouse.{name}.behind"))]])
            n = len(line)
            out = self.sh.f["body.plan"](line[:, 0]) - np.where(line[:, 1] <= high + 1, leg, inset)
            roof = np.stack([np.c_[line[:, 0], w, line[:, 1]] for w in (np.full(n, inner), out)], 1).reshape(-1, 3)
            wall = np.c_[line[:, 0], np.full(n, inner), line[:, 1]]
            for tag, k in (("_L", 1), ("_R", -1)):
                self.sc.sheet(f"Wheelhouse{name}{tag}", roof * [1, k, 1], grid_faces(n, 2), "gapDark", "Underside",
                              lambda c, axle=axle: -np.array([c[0] - axle, 0, max(c[2] - high, 0)]), 60)
                self.sc.sheet(f"WheelhouseWall{name}{tag}", wall * [1, k, 1], [(i, i + 1, n - 2 - i, n - 1 - i) for i in range(n // 2 - 1)] + [(n // 2 - 1, n // 2, n // 2 + 1)],
                              "gapDark", "Underside", (0, k, 0), 60)

    def underbody(self):
        u = "underbody."
        h, high, hw, sw, a, b, s0, s1 = (self.c.n(u + q) for q in ("h", "rearH", "halfWidth", "sillHalfWidth", "front", "rear", "sillFrom", "sillTo"))
        quads = [((a, -hw, h), (s1, -hw, h), (s1, hw, h), (a, hw, h)), ((s1, -hw, high), (b, -hw, high), (b, hw, high), (s1, hw, high)),
                 ((s1, -hw, h), (s1, hw, h), (s1, hw, high), (s1, -hw, high))]
        quads += [((s0, k * hw, h), (s1, k * hw, h), (s1, k * sw, h), (s0, k * sw, h)) for k in (1, -1)]
        V = np.array([p for q in quads for p in q], float)
        self.sc.sheet("Underbody", V, [tuple(range(i, i + 4)) for i in range(0, len(V), 4)], "gapDark", "Underside", (0, 0, -1))
