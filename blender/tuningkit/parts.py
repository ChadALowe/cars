"""The parts of the body kits. Each hugs the finished car, whose surface is found with rays (skin.py).

Where things sit and how big they are on one car is in that car's file, under "kit"; the shapes that all cars share are in garage.xml, under "shapes".
Points are (s, w, h) in millimetres: s behind the front axle, w half width with the car's left positive, h height.
"""
import math
from fnmatch import fnmatchcase
import bpy
import numpy as np
from golfkit.mesher import grid_faces, round_corners, spaced
from golfkit.surface import Curve
from golfkit.trim import lathe
from suprakit.trim import Trim
from .skin import Edge, Skin, along_sill, even, filled, round_bumper

LEFT, FLIP = np.array([1, 1, 1.0]), np.array([1, -1, 1.0])


def smooth_step(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


class Parts:
    def __init__(self, cfg, shared, scene, objects):
        self.c, self.g, self.sc, self.objects = cfg, shared, scene, list(objects)
        self.made, self.now, self.replaces = {}, None, shared.text("shapes.replaces").split()
        scene.add_materials(shared)
        bpy.context.view_layer.update()
        self.fitted = {el.tag: [o for o in objects if any(fnmatchcase(o.name, name) for name in (el.text or "").split())] for el in cfg.children("kit.fitted")}
        for slot, found in self.fitted.items():
            for name in cfg.text("kit.fitted." + slot).split():
                if not any(fnmatchcase(o.name, name) for o in found):
                    raise ValueError(f"kit.fitted.{slot}: the car has no part {name}")
        inside = shared.text("shapes.skip").split()
        self.outside = [o for o in objects if not any(fnmatchcase(o.name, name) for name in inside)]

    # ------------------------------------------------------------- tools
    def skin(self, without=None, half="left"):
        """The car's outside, without the part it comes with in this place."""
        off = self.fitted.get(without, [])
        return Skin(self.sc, [o for o in self.outside if o not in off], half, self.g.n("shapes.stray"), self.g.n("shapes.bulge"), self.c.n("kit.reach"))

    def begin(self, name):
        self.now = self.made.setdefault(name, [])

    def put(self, name, P, F, mat, angle=34):
        ob = self.sc.hard(name, np.asarray(P, float).reshape(-1, 3), F, mat, "Kit", angle=angle)
        self.sc.objects.remove(ob)                                       # the car itself goes on without them
        self.now.append(ob)
        return ob

    def pair(self, name, P, F, mat, angle=34):
        for tag, k in (("_L", LEFT), ("_R", FLIP)):
            self.put(name + tag, np.asarray(P, float).reshape(-1, 3) * k, F, mat, angle)

    @staticmethod
    def tube_faces(n, m):
        """A closed section of m points at n places, with both ends shut."""
        return grid_faces(n, m, wrap_cols=True) + [tuple(range(m)), tuple(range((n - 1) * m, n * m))]

    def across(self, name, G, mat, angle=34):
        """G: places x section x 3, from the car's middle to its left side; made for both sides in one piece."""
        full = np.concatenate([G[:0:-1] * FLIP, G])
        self.put(name, full, self.tube_faces(*full.shape[:2]), mat, angle)

    def rows(self, key):
        return [tuple(float(v) for v in p.split(",")) for p in self.g.text("shapes." + key).split()]

    def profile(self, cfg, key, at):
        """Points "place,value" as a smooth curve, read at these places."""
        p = cfg.arr(key)
        return Curve(p, 0.04 * (p[-1, 0] - p[0, 0]), (p[-1, 0] - p[0, 0]) / 400)(at)

    def strip(self, edge, rows, reach, lift=1.0):
        """A section "up,out,share" along an edge: height above it, distance out from the car's surface there, and share of `reach` on top."""
        G, grip = [], self.g.n("shapes.grip")
        for up, out, share in rows:
            h = edge.low + (up * lift if up > 0 else up)
            G.append(edge.at(edge.out(np.maximum(h, edge.low + grip)) + out + share * reach, h))
        return np.stack(G, 1)

    def board(self, edge, level, thick, reach, inner):
        """A flat board under an edge: `level` is its underside."""
        b = min(3.0, thick / 3)
        rows = ((-inner, thick), (reach - b, thick), (reach, thick - b), (reach, b), (reach - b, 0.0), (-inner, 0.0))
        return np.stack([edge.at(np.broadcast_to(np.asarray(out, float), edge.t.shape), np.full(len(edge.t), level + up)) for out, up in rows], 1)

    def riser(self, edge, top, foot):
        """Closes the gap between a board and the car: a thin wall that goes `top` up the car's surface."""
        grip, high = self.g.n("shapes.grip"), edge.low + top
        a, b = edge.out(high), edge.out(np.maximum(np.full(len(high), foot), edge.low + grip))
        mid = (high + foot) / 2
        c = edge.out(np.maximum(mid, edge.low + grip))
        return np.stack([edge.at(a - 4, high), edge.at(a + 1.5, high), edge.at(a + 3.5, high - 3), edge.at(np.maximum(c, a) + 4, mid), edge.at(b + 5, np.full(len(high), foot)), edge.at(b - 8, np.full(len(high), foot))], 1)

    def rod(self, name, A, B, r, mat, sides=8):
        A, B = np.asarray(A, float), np.asarray(B, float)
        d = (B - A) / np.linalg.norm(B - A)
        u = np.cross(d, [0, 1, 0] if abs(d[1]) < 0.9 else [1, 0, 0])
        u /= np.linalg.norm(u)
        v, q = np.cross(d, u), np.linspace(0, 2 * math.pi, sides, endpoint=False)
        ring = r * (np.cos(q)[:, None] * u + np.sin(q)[:, None] * v)
        self.pair(name, np.vstack([A + ring, B + ring]), self.tube_faces(2, sides), mat, 40)

    def bolt(self, C, n, r, high):
        """A domed bolt head on the point C, looking along n. Returns points and faces."""
        n = np.asarray(n, float) / np.linalg.norm(n)
        u = np.cross(n, [0, 0, 1.0])
        u = u / np.linalg.norm(u) if np.linalg.norm(u) > 1e-6 else np.array([1.0, 0, 0])
        v, q = np.cross(n, u), np.linspace(0, 2 * math.pi, 6, endpoint=False)
        ring = lambda k, z: C + r * k * (np.cos(q)[:, None] * u + np.sin(q)[:, None] * v) + n * z
        return np.vstack([ring(1, -1), ring(1, high * 0.55), ring(0.62, high)]), grid_faces(3, 6, wrap_cols=True) + [tuple(range(12, 18))]

    @staticmethod
    def gather(pieces):
        P, F, base = [], [], 0
        for p, f in pieces:
            P.append(p)
            F += [tuple(base + i for i in t) for t in f]
            base += len(p)
        return np.vstack(P), F

    def section(self, edge, a, b, count=0):
        """Part of an edge, between two shares of its length: `count` points, or as many as the edge has there."""
        a, b, least = a * edge.t[-1], b * edge.t[-1], self.g.n("shapes.least")
        t = np.linspace(a, b, count) if count else np.r_[a, edge.t[(edge.t > a + least) & (edge.t < b - least)], b]
        go = lambda v: np.interp(t, edge.t, v)
        n = np.stack([go(edge.n[:, i]) for i in (0, 1)], 1)
        part = Edge(edge.skin, np.stack([go(edge.P[:, i]) for i in (0, 1)], 1), n / np.linalg.norm(n, axis=1, keepdims=True), go(edge.low), 0, False)
        return part, t / edge.t[-1]

    def bumper(self, end):
        k = f"kit.{end}."
        return round_bumper(self.skin(end, self.c.text(k + "measure")), -1 if end == "front" else 1, self.c.n(k + "pivot"), self.c.n(k + "until"), self.c.nums(k + "heights"),
                            *(self.g.n("shapes." + n) for n in ("grip", "step", "turn", "soft", "notch")))

    # ------------------------------------------------------------- the front
    def front(self):
        c, k = self.c, "kit.front."
        edge = self.bumper("front")
        self.begin("front_lip")
        self.across("Lip", self.strip(edge, self.rows("lip.section"), self.profile(c, k + "lipReach", edge.share)), "kit")

        self.begin("front_splitter")
        thick, reach = self.g.n("shapes.splitter.thickness"), self.profile(c, k + "splitterReach", edge.share)
        level = edge.low.min() - c.n(k + "splitterDrop") - thick
        self.across("Riser", self.riser(edge, self.g.n("shapes.splitter.rise"), level + thick), "kit")
        self.across("Splitter", self.board(edge, level, thick, reach, self.g.n("shapes.splitter.inner")), "kit")
        self.fences(edge, reach, level + thick)
        self.stays(edge, reach, level + thick)
        self.canards(edge)

    def fences(self, edge, reach, foot):
        """Upright plates on the ends of the splitter."""
        a, b = self.c.nums("kit.front.fence")
        thick, high, inset = (self.g.n("shapes.fence." + n) for n in ("thickness", "height", "inset"))
        part, share = self.section(edge, a, b, 9)
        out = np.interp(share, edge.share, reach) - inset
        tall = high * np.interp((share - a) / (b - a), *self.g.arr("shapes.fence.outline").T)
        z = np.full(len(share), foot - 2.0)
        G = np.stack([part.at(out - thick, z), part.at(out, z), part.at(out, foot + tall), part.at(out - thick, foot + tall)], 1)
        self.pair("Fence", G, self.tube_faces(len(share), 4), "kit", 30)

    def stays(self, edge, reach, foot):
        """Thin rods that hold the splitter up."""
        r, (inner, up) = self.g.n("shapes.stay.radius"), self.c.nums("kit.front.stay")
        lean = self.g.n("shapes.stay.foot")
        x = edge.place(inner)
        part, _ = self.section(edge, x, x + 1e-3, 2)
        A = part.at(np.interp(x, edge.share, reach) * lean * np.ones(2), np.full(2, foot))[0]
        z = np.full(2, foot + up)
        B = part.at(part.out(z) - 3, z)[0]
        self.rod("Stay", A, B, r, "kitMetal")
        P, F = self.bolt(A, (0, 0, 1), r * 2.4, 5)
        self.pair("StayFoot", P, F, "kitMetal")

    def canards(self, edge):
        """Small winglets on the corners of the bumper, one above the other."""
        thick, lip = self.g.n("shapes.canard.thickness"), self.g.n("shapes.canard.lip")
        shape = self.g.arr("shapes.canard.outline")
        for i, (a, b, h0, h1, wide) in enumerate(self.c.pts("kit.front.canards")):
            part, share = self.section(edge, a, b, 11)
            f = (share - a) / (b - a)
            h = h0 + (h1 - h0) * (0.35 * f + 0.65 * f * f)
            on, w = part.out(h), wide * np.interp(f, *shape.T)
            tip = lip * smooth_step(f * 3)
            G = np.stack([part.at(on - 5, h), part.at(on + w, h + w * 0.08), part.at(on + w + 1.5, h + w * 0.08 + tip), part.at(on + w - thick, h + w * 0.08 + tip),
                          part.at(on + w - thick - 1.5, h + w * 0.08 + thick), part.at(on - 5, h + thick)], 1)
            self.pair(f"Canard{i}", G, self.tube_faces(len(f), 6), "kit", 30)

    # ------------------------------------------------------------- the sides
    def sides(self):
        c, k = self.c, "kit.sides."
        s0, s1 = c.nums(k + "between")
        edge = along_sill(self.skin("sides"), s0, s1, c.nums(k + "heights"), self.g.n("shapes.grip"), self.g.n("shapes.step") * 1.5, self.g.n("shapes.soft"))
        self.begin("sides_skirts")
        reach, lift = self.profile(self.g, "shapes.skirt.reach", edge.share) * c.n(k + "reach"), self.profile(self.g, "shapes.skirt.lift", edge.share)
        G = self.strip(edge, self.rows("skirt.section"), reach, lift)
        self.pair("SideSkirt", G, self.tube_faces(*G.shape[:2]), "kit")

        self.begin("sides_blades")
        thick, reach = self.g.n("shapes.splitter.thickness"), self.profile(self.g, "shapes.blade.reach", edge.share) * c.n(k + "blade")
        level = edge.low.min() - c.n(k + "bladeDrop") - thick
        for name, G in (("BladeRiser", self.riser(edge, self.g.n("shapes.blade.rise"), level + thick)), ("Blade", self.board(edge, level, thick, reach, self.g.n("shapes.blade.inner")))):
            self.pair(name, G, self.tube_faces(*G.shape[:2]), "kit")
        a, b = self.g.nums("shapes.blade.fin")
        part, share = self.section(edge, a, b, 8)
        thin, inset, high = (self.g.n("shapes.fence." + n) for n in ("thickness", "inset", "height"))
        out = np.interp(share, edge.share, reach) - inset
        tall = high * self.g.n("shapes.blade.finHeight") * np.interp((share - a) / (b - a), *self.g.arr("shapes.blade.finOutline").T)
        foot = np.full(len(share), level + thick - 2)
        G = np.stack([part.at(out - thin, foot), part.at(out, foot), part.at(out, level + thick + tall), part.at(out - thin, level + thick + tall)], 1)
        self.pair("BladeFin", G, self.tube_faces(len(share), 4), "kit", 30)

    # ------------------------------------------------------------- the rear
    def round_pipe(self, name, edge, section, reach, a=0.0, lift=1.0):
        """A strip under the rear bumper from the share `a` out to both wheel arches, with a gap where the exhaust comes out. From 0 it goes on across the middle."""
        pipe, room, (length, share_left) = self.c.nums("kit.exhaust.at")[1], self.g.n("shapes.pipes.room"), self.g.nums("shapes.pipes.taper")
        near, far, long, rows = edge.place(abs(pipe) - room), edge.place(abs(pipe) + room), edge.t[-1], self.rows(section)

        def run(a, b):
            part, share = self.section(edge, a, b)
            part.soft, part.mirror = edge.soft, a == 0
            beside = np.min([np.abs(share - end) * long if end in (a, b) else np.full(len(share), length) for end in (near, far)], 0)      # it gets thinner towards the pipe
            return self.strip(part, rows, np.interp(share, edge.share, reach) * (share_left + (1 - share_left) * smooth_step(beside / length)), lift)

        put = lambda tag, G: self.put(name + tag, G, self.tube_faces(*G.shape[:2]), "kit")
        this, other = (LEFT, FLIP) if pipe > 0 else (FLIP, LEFT)
        if self.c.text("kit.exhaust.mirrored") == "yes":                    # a pipe on both sides: a gap on each
            if a == 0:
                middle = run(a, near)
                put("", np.concatenate([middle[:0:-1] * other, middle * this]))
            elif (near - a) * long > 2 * length:
                put("Near", run(a, near) * this)
                put("NearOther", run(a, near) * other)
            put("Far", run(far, 1.0) * this)
            put("FarOther", run(far, 1.0) * other)
            return
        whole = run(a, 1.0)
        if a == 0:
            put("", np.concatenate([whole[:0:-1] * other, run(a, near) * this]))
        else:
            put("Other", whole * other)
            if (near - a) * long > 2 * length:
                put("Near", run(a, near) * this)
        put("Far", run(far, 1.0) * this)

    def rear(self):
        c, k = self.c, "kit.rear."
        edge = self.bumper("rear")
        self.begin("rear_apron")
        self.round_pipe("Apron", edge, "apron.section", self.profile(c, k + "apronReach", edge.share), 0.0, c.n(k + "apronLift"))

        self.begin("rear_diffuser")
        half, high = c.nums(k + "tray")
        self.round_pipe("Spat", edge, "spat.section", self.profile(c, k + "spatReach", edge.share), edge.place(half + self.g.n("shapes.fin.beside")))
        # the tray: a dark panel up the middle of the bumper, going on under the car
        part, share = self.section(edge, 0.0, edge.place(half), 9)
        part.mirror = True
        run, drop = c.nums(k + "under")
        up = np.array([high, high, high * 0.55, 6.0])
        G = [part.at(part.out(part.low + high) - 5, part.low + high)]
        for u, out in zip(up, (3.0, 5.0, 6.0, 8.0)):
            h = part.low + u
            G.append(part.at(part.out(np.maximum(h, part.low + self.g.n("shapes.grip"))) + out, h - (2 if out == 5.0 else 0)))
        G.append(part.at(np.full(len(share), -run), part.low - drop))
        G.append(part.at(np.full(len(share), -run), part.low - drop + 6))
        self.across("Tray", np.stack(G, 1), "kitDark", 30)
        # its fins
        thin, out, deep = (self.g.n("shapes.fin." + n) for n in ("thickness", "out", "deep"))
        n = c.i(k + "fins")
        for i, w in enumerate(np.linspace(-half, half, n)):
            j = np.interp(abs(w), part.P[:, 1], np.arange(len(part.P)))
            pick = lambda v: float(np.interp(j, np.arange(len(v)), v))
            s, low = pick(part.P[:, 0]), pick(part.low)
            at = lambda u: s + pick(part.out(np.maximum(part.low + u, part.low + self.g.n("shapes.grip"))))
            q = [(at(high) - 6, low + high - 4), (at(high) + out * 0.55, low + high - 8, 10), (at(high * 0.5) + out, low + high * 0.42, 24), (at(6) + out, low - deep * 0.55, 18), (s - run * 0.25, low - deep, 20),
                 (s - run * 0.95, low - drop - 10), (s - run * 0.95, low - drop + 8), (s - run * 0.2, low + 4), (at(6) - 6, low + 8)]
            line = np.array(round_corners(q, 10))
            V, F = Trim.solid([line], thin)
            self.put(f"DiffuserFin{i}", np.c_[V[:, 0], w - thin / 2 + V[:, 2], V[:, 1]], F, "kit", 30)

    # ------------------------------------------------------------- wide arches
    def arches(self):
        c, k = self.c, "kit.arches."
        self.begin("arches_wide")
        skin, high = self.skin("arches"), c.n("wheel.tyreRadius") + c.n("dimensions.lowered")
        rows, least, soft = self.rows("arch.section"), c.n(k + "bodyFrom"), self.g.n("shapes.arch.soft")
        flange, bolts = c.n(k + "flange"), []
        for name, axle in (("front", 0.0), ("rear", c.n("dimensions.wheelbase"))):
            a, b = np.radians(c.nums(k + name + ".angles"))
            q = np.linspace(a, b, self.g.i("shapes.arch.places"))
            go = lambda r: (axle + r * np.cos(q), high + r * np.sin(q))
            r0, r1 = c.nums(k + "opening")
            edge = np.full(len(q), np.nan)
            for r in np.arange(r1, r0, -1.5):                              # from the body inwards to where it ends
                s, h = go(r)
                w = np.array([skin.side(x, y) for x, y in zip(s, h)])
                edge = np.where(np.isfinite(w) & (w > least), r, edge)
            t = q * np.nanmean(edge)
            edge = even(t, filled(edge), soft)
            on = {}

            def body(rho):
                """The car's surface that far from the opening's edge: the highest of three places close together, so that no crease pokes through."""
                w = []
                for near in (-6, 0, 6):
                    w.append([skin.side(x, y) for x, y in zip(*go(edge + max(rho + near, 5.0)))])
                w = np.array(w)
                return even(t, filled(np.max(np.where(w > least, w, -1), 0) + np.where(np.max(w, 0) > least, 0, np.nan)), soft)
            f = (q - a) / (b - a)
            wide = np.interp(f, *self.g.arr("shapes.arch.ends").T) * c.n(k + "wider")
            face = np.max(body(6.0)) + wide
            G = []
            for rho, out, share in rows:
                rho = rho * flange if rho > 0 else rho
                key = max(rho, 5.0)
                on.setdefault(key, body(key))
                s, h = go(edge + rho)
                G.append(np.c_[s, on[key] * (1 - share) + face * share + out, h])
            G = np.stack(G, 1)
            self.pair("Arch" + name.capitalize(), G, self.tube_faces(*G.shape[:2]), "kit")
            size, tall, seat, gap = (self.g.n("shapes.bolt." + n) for n in ("radius", "height", "seat", "distance"))
            rho = flange - seat
            s, h = go(edge + rho)
            w = body(rho) + self.g.n("shapes.bolt.plate")
            n = max(2, int(round((t[-1] - t[0]) * (np.mean(edge) + rho) / np.mean(edge) / gap)))
            for x in (np.arange(n) + 0.5) / n:
                C = np.array([np.interp(x, f, v) for v in (s, w, h)])
                bolts.append(self.bolt(C, (0, 1, 0), size, tall))
        P, F = self.gather(bolts)
        self.pair("ArchBolts", P, F, "kitMetal", 30)

    # ------------------------------------------------------------- wings
    def wing(self):
        c, k = self.c, "kit.wing."
        skin = self.skin("wing")
        self.begin("wing_lip")
        foot, back, tip = (c.arr(k + "lip." + n) for n in ("foot", "back", "tip"))
        W = foot[-1, 0]
        w = np.concatenate([np.linspace(0, W * 0.8, 13), W * (0.8 + 0.2 * np.array([0.3, 0.55, 0.76, 0.9, 1.0]))])
        read = lambda p: Curve(p, 18)(w)
        s0, s1, s2 = read(foot), read(back), read(tip)
        rise = Curve(c.arr(k + "lip.rise"), 18)(w)
        ground = lambda s: even(w, filled([skin.top(x, y) for x, y in zip(s, w)]), 20, True)
        h0, h1 = ground(s0), ground(s1)
        slope = (ground(s0) - ground(s0 - 25)) / 25
        kick, thick, sink = (self.g.n("shapes.ducktail." + n) for n in ("kick", "thickness", "sink"))
        h2, L = h0 + rise, s2 - s0
        G = [np.c_[s0, w, h0 - sink]]
        for u in self.g.nums("shapes.ducktail.places"):
            a, b = u * u * (3 - 2 * u), u * (1 - u) ** 2 * L * slope - u * u * (1 - u) * L * kick
            s = s0 + u * L
            G.append(np.c_[s, w, np.maximum(h0 + (h2 - h0) * a + b, np.where(s < s1, ground(np.minimum(s, s1)) + 1.5, -1e9)) + (1.0 if u == 0 else 0)])
        G += [np.c_[s2 - 1, w, h2 - thick], np.c_[s1 * 0.45 + s2 * 0.55, w, h1 * 0.4 + (h2 - thick) * 0.6], np.c_[s1, w, h1 - sink]]
        self.across("Ducktail", np.stack(G, 1), "kit")
        self.big_wing(skin)

    def big_wing(self, skin):
        """A blade across the car on two stands, with a board at each end."""
        c, k = self.c, "kit.wing.gt."
        self.begin("wing_gt")
        half, chord, pitch = (c.n(k + n) for n in ("half", "chord", "pitch"))
        nose = np.array(c.nums(k + "nose"))                                # s, h of its leading edge
        a = math.radians(pitch)
        along, up = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
        sec = self.g.arr("shapes.blade3.section") * chord
        line = nose + sec[:, :1] * along + sec[:, 1:] * up
        W = np.linspace(-half, half, 13)
        dip = np.interp(np.abs(W) / half, *self.g.arr("shapes.blade3.dip").T) * chord
        V = np.array([[(s, x, h - d) for s, h in line] for x, d in zip(W, dip)])
        self.put("WingBlade", V, self.tube_faces(len(W), len(line)), "kit", 40)
        # boards
        thick = self.g.n("shapes.board.thickness")
        q = self.g.pts("shapes.board.outline")
        p = np.array(round_corners([(nose[0] + x * chord, nose[1] - dip[-1] + y * chord, r) for x, y, r in q], 8))
        V, F = Trim.solid([p], thick)
        self.pair("WingBoard", np.c_[V[:, 0], half - 1 + V[:, 2], V[:, 1]], F, "kit", 30)
        # stands: their feet follow the car
        w, (f0, f1), (b0, b1) = c.n(k + "stand"), c.nums(k + "foot"), self.g.nums("shapes.stand.grip")
        deep, thin = self.g.n("shapes.stand.bow"), self.g.n("shapes.stand.thickness")
        s = np.linspace(f0, f1, 9)
        low = filled([skin.top(x, w) for x in s])
        under = lambda x: (nose + along * chord * x + up * chord * np.interp(x, *self.g.arr("shapes.stand.under").T))
        A, B = under(b0), under(b1)

        def side(p, q, bow):
            u = np.linspace(0, 1, 9)[1:-1, None]
            n = np.array([-(q - p)[1], (q - p)[0]]) / np.linalg.norm(q - p)
            return p + (q - p) * u + n * bow * 4 * u * (1 - u)
        F0, F1 = np.array([s[0], low[0] - 4]), np.array([s[-1], low[-1] - 4])
        ring = np.vstack([np.c_[s, low - 4], side(F1, B, deep), [B], [A], side(A, F0, -deep)])
        mid = ring.mean(0)
        width = np.array([np.linalg.norm(F1 - F0), np.linalg.norm(B - A)])
        rim = self.g.n("shapes.stand.rim")
        # one opening, a smaller copy of the plate itself
        t = np.linspace(0.16, 0.84, 9)[:, None]
        lead, trail = F0 + (A - F0) * t, F1 + (B - F1) * t
        n = np.array([(A - F0)[1], -(A - F0)[0]]) / np.linalg.norm(A - F0)
        lead = lead + n * (rim - deep * 4 * t * (1 - t)) if (F1 - F0) @ n > 0 else lead - n * (rim - deep * 4 * t * (1 - t))
        n = np.array([(B - F1)[1], -(B - F1)[0]]) / np.linalg.norm(B - F1)
        trail = trail + n * (rim + deep * 4 * t * (1 - t)) if (F0 - F1) @ n > 0 else trail - n * (rim + deep * 4 * t * (1 - t))
        loops = [ring]
        if min(width) > rim * 2.6 and np.linalg.norm(A - F0) > rim * 4:
            loops.append(np.array(round_corners([*[(*p, 6) for p in lead[[0]]], *[(*p, 0) for p in lead[1:-1]], (*lead[-1], 6), (*trail[-1], 6), *[(*p, 0) for p in trail[-2:0:-1]], (*trail[0], 6)], 5)))
        V, F = Trim.solid(loops, thin)
        self.pair("WingStand", np.c_[V[:, 0], w - thin / 2 + V[:, 2], V[:, 1]], F, "kitMetal", 30)
        half_foot, tall = self.g.nums("shapes.stand.foot")
        s = np.linspace(f0 - 8, f1 + 8, 7)
        G = np.stack([np.c_[s, np.full(7, w + x), filled([skin.top(y, w + x) for y in s]) + z] for x, z in ((-half_foot, -2), (-half_foot, tall * 0.7), (-half_foot + 3, tall), (half_foot - 3, tall), (half_foot, tall * 0.7), (half_foot, -2))], 1)
        self.pair("WingFoot", G, self.tube_faces(7, 6), "kitMetal")

    # ------------------------------------------------------------- the bonnet
    def bonnet(self):
        """Two rows of louvres and a pair of bonnet pins, on the car's own bonnet."""
        c, k, skin = self.c, "kit.bonnet.", self.skin()
        self.begin("bonnet_vents")
        pitch, long, high, end = (self.g.n("shapes.louvre." + n) for n in ("pitch", "length", "height", "ends"))
        shape = self.g.arr("shapes.louvre.section")
        up, back = [], []
        for s, w, wide, count, turn in c.pts(k + "louvres"):
            t = math.radians(turn)
            along, across = np.array([math.cos(t), math.sin(t)]), np.array([-math.sin(t), math.cos(t)])
            on = lambda q: np.c_[q, [skin.top(*x) for x in q]]
            for i in range(int(count)):
                m = np.array([s, w]) + along * (i - (count - 1) / 2) * pitch
                x = np.concatenate([[-wide / 2, -wide / 2 + end], np.linspace(-wide / 2 + end, wide / 2 - end, 5)[1:-1], [wide / 2 - end, wide / 2]])
                tall = np.where(np.abs(x) > wide / 2 - end / 2, 0.0, high)
                G = np.stack([on(m + np.outer(x, across) + along * (f - 0.5) * long) + np.c_[np.zeros((len(x), 2)), tall * z + 0.8] for f, z in shape], 1)
                n, r = G.shape[:2]
                up.append((G.reshape(-1, 3), grid_faces(n, r)))
                foot = on(m + np.outer(x, across) + along * 0.5 * long) + [0, 0, 0.4]
                back.append((np.vstack([G[:, -1], foot]), grid_faces(2, n)))
        P, F = self.gather(up)
        self.open_pair("Louvres", P, F, "kit", (0, 0, 1))
        P, F = self.gather(back)
        self.open_pair("LouvreBacks", P, F, "kitDark", (1, 0, 0.2))
        s, w = c.nums(k + "pin")
        r, tall, pin = self.g.nums("shapes.pin")
        h = skin.top(s, w)
        d = np.array([skin.top(s - 10, w) - skin.top(s + 10, w), skin.top(s, w - 10) - skin.top(s, w + 10), 20.0])
        d /= np.linalg.norm(d)
        C = np.array([s, w, h])
        parts = [self.bolt(C, d, r, tall), self.bolt(C + d * tall * 0.9, d, pin, tall * 2.6)]
        self.pair("BonnetPin", *self.gather(parts), "kitMetal", 30)

    def open_pair(self, name, P, F, mat, toward):
        """Open sheets on both sides, all facing one way."""
        for tag, k in (("_L", LEFT), ("_R", FLIP)):
            ob = self.sc.sheet(name + tag, P * k, F, mat, "Kit", toward, 40)
            self.sc.objects.remove(ob)
            self.now.append(ob)

    # ------------------------------------------------------------- exhausts
    def exhaust(self):
        at = np.array(self.c.nums("kit.exhaust.at"))                       # s, w, h of the end of the car's own pipe
        sides = (1, -1) if self.c.text("kit.exhaust.mirrored") == "yes" else (1,)
        for option in ("big", "twin"):
            self.begin("exhaust_" + option)
            k = f"shapes.pipes.{option}."
            r, out, long = (self.g.n(k + n) for n in ("radius", "out", "length"))
            prof = [(r * x, z) for x, z in self.g.pts("shapes.pipes.section")]
            for i, (side, off) in enumerate((side, off) for side in sides for off in self.g.nums(k + "beside")):
                C = at * [1, side, 1] + [out, side * off, 0]
                for tag, mat, points in (("Pipe", "kitMetal", [(x, z if z > -900 else -long) for x, z in prof]), ("Throat", "kitDark", [(0.0, -self.g.n("shapes.pipes.deep")), (r * 0.93, -self.g.n("shapes.pipes.deep"))])):
                    V, F = lathe(points, 20)
                    P = C + np.c_[V[:, 2], V[:, 0], V[:, 1]]
                    if tag == "Pipe":
                        self.put(f"{tag}{i}", P, F, mat, 40)
                    else:
                        ob = self.sc.sheet(f"{tag}{i}", P, F, mat, "Kit", (1, 0, 0))
                        self.sc.objects.remove(ob)
                        self.now.append(ob)

    def build(self):
        for make in (self.front, self.sides, self.rear, self.arches, self.wing, self.bonnet, self.exhaust):
            make()
        return self

    def rounds(self):
        """The parts in groups that can be fitted together: one of each place at a time, and the wide arches, which reach over their neighbours, alone."""
        places = {}
        for name in self.made:
            places.setdefault(name.split("_")[0], []).append(name)
        alone = [places.pop(slot) for slot in self.g.text("shapes.alone").split() if slot in places]
        most = max(len(names) for names in places.values())
        return [[names[i] for names in places.values() if i < len(names)] for i in range(most)] + alone
