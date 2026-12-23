"""Cabin of the Integra Type R: silver panel with round vents and white dials, red bucket seats and carpet, three-spoke wheel with the red sign."""
import numpy as np
from golfkit.mesher import grid_faces, round_corners, spaced
from golfkit.trim import lathe
from suprakit.interior import Interior as Shared


class Interior(Shared):
    spokes = (4, 176, 270)
    FACE, PANEL, FLOOR = "cabin", "cabin", "carpet"
    SMALL = "dialWhite", "emblem"

    def build(self):
        self.liner()
        self.door_cards()
        self.floor()
        self.seats()
        self.rear_seats()
        self.dash()
        self.silver_panel()
        self.vents()
        self.stack()
        self.boot()
        self.fittings()
        self.wheel()

    def sills(self, d):
        return ()

    def door_cards(self):
        """With a panel of the seats' cloth on each door."""
        super().door_cards()
        belt, (a, b), out = np.array(self.c.pts("outlines.belt"), float), self.c.nums("interior.doorCloth.ends"), self.k("doorCloth.out")
        shape, card = self.c.arr("interior.doorCloth.heights"), self.c.arr("interior.doorCard.shape")[::-1]
        S = np.linspace(a, b, 9)
        low, high = (np.interp(S, *shape[i::2].T) for i in (0, 1))
        H = low[:, None] + (high - low)[:, None] * np.linspace(0, 1, 5)
        S = np.repeat(S[:, None], 5, 1)
        over = H - np.interp(S, belt[:, 0], belt[:, 2])
        V = np.c_[S.ravel(), self.b.side(S.ravel(), H.ravel()) - np.interp(over, card[:, 0], card[:, 1]).ravel() - out, H.ravel()]
        for tag, q in (("_L", 1), ("_R", -1)):
            self.sc.sheet("DoorCloth" + tag, V * [1, q, 1], grid_faces(9, 5), "seat", "Interior", (0, -q, 0.2), 50)

    def seats(self):
        """One-piece bucket seats: a back with wings at the shoulders and a slotted plate under its round head, and a cushion with raised sides."""
        k, a = "interior.seat.", np.radians(self.k("seat.lean"))
        up, ahead = np.array([np.sin(a), 0, np.cos(a)]), np.array([-np.cos(a), 0, np.sin(a)])           # along the back, and out of it towards the wheel
        inner, top = self.c.nums(k + "insert")
        # sections from the middle of the front round one edge to the middle of the rear: across, outwards
        half = [np.array([(0, y), (0.55 * i, y + 1), (i, y + 3 + 0.1 * r), (i + 0.28 * g, y + 0.75 * r), (i + 0.6 * g, y + r), (i + 0.9 * g, y + 0.72 * r), (w, y + 0.15 * r - 0.1 * t),
                          (0.97 * w, y - 0.6 * t), (0.8 * w, y - 0.95 * t), (0.4 * w, y - t), (0, y - t)])
                for z, w, r, t, y in self.c.pts(k + "back") for i in (min(inner, 0.62 * w),) for g in (w - i,)]
        Z = [p[0] for p in self.c.pts(k + "back")]
        cushion = [np.array([(0, h), (0.55 * i, h), (i, h + 3 + 0.1 * r), (i + 0.35 * g, h + 0.8 * r), (i + 0.7 * g, h + r), (w, h + 0.5 * r), (w * 1.01, h * 0.5 + low * 0.5), (w * 0.97, low), (0.5 * w, low), (0, low)])
                   for d, w, h, r, low in self.c.pts(k + "cushion") for i in (min(inner, 0.62 * w),) for g in (w - i,)]
        D = [p[0] for p in self.c.pts(k + "cushion")]
        slot, word = self.c.nums(k + "slots"), self.c.nums(k + "word")
        face = lambda z: np.interp(z, Z, [q[0, 1] for q in half])                                       # how far the middle of the back stands out at this height
        for tag, side in (("_L", 1), ("_R", -1)):
            foot = np.array([self.k("seat.s"), self.k("seat.w") * side, self.k("seat.h")])
            for name, sections, at, last in (("SeatBack", half, lambda q, z: foot + up * z + ahead * q[:, 1:] + [0, 1, 0] * q[:, :1], top), ("SeatCushion", cushion, lambda q, d: foot + [-d, 0, 0] + [0, 0, 1] * q[:, 1:] + [0, 1, 0] * q[:, :1], D[-3])):
                places = Z if name == "SeatBack" else D
                rows = [at(np.vstack([q, q[-2:0:-1] * [-1, 1]]), z) for q, z in zip(sections, places)]
                n, m = len(rows[0]), len(rows)
                faces = grid_faces(m, n, wrap_cols=True)
                cloth = [f for f in faces if places[f[0] // n] < last and places[max(j // n for j in f)] <= last and {j % n for j in f} <= {n - 2, n - 1, 0, 1, 2}]
                V = np.vstack(rows)
                self.part(name + tag, V, faces + [tuple(range(n)), tuple(range(n * (m - 1), n * m))], "seat", 60)
                used = sorted({j for f in cloth for j in f})
                new = {j: i for i, j in enumerate(used)}
                out = ahead if name == "SeatBack" else np.array([0, 0, 1.0])
                self.sc.sheet(name + "Cloth" + tag, V[used] + out * 1.5, [tuple(new[j] for j in f) for f in cloth], "seatCheck", "Interior", out, 60)
            put = lambda z, x=0, over=0: self.t.frame_at(foot + up * z + ahead * (face(z) + over) + [0, x, 0], ahead, (0, 1, 0))
            z, w, h, x, sw, sh = slot
            self.t.slab("SeatPlate" + tag, (w, h, 9), put(z, over=-3), "gauge", "Interior", h * 0.46, 2)
            for i, q in enumerate((x, -x)):
                self.t.slab(f"SeatSlot{i}{tag}", (sw, sh, 1), put(z, q, 6.5), "gapDark", "Interior", sh * 0.46, 0.4)
            V, F = self.t.text_mesh("RECARO", word[1], word[2], 2.5, word[3])
            self.sc.hard("SeatWord" + tag, put(word[0], over=2)(V), F, "alloy", "Interior", angle=30)

    def upright(self, name, outline, s, thick, mat, step=30):
        """A plate with an outline "w,h" that faces the driver."""
        q = np.array(spaced(round_corners(outline, 8), step, True))
        n, c = len(q), q.mean(0)
        rows = [np.c_[np.full(n, s + d), c + (q - c) * k] for d, k in ((0, 1.0), (thick * 0.7, 1.0), (thick, 0.99))]
        self.part(name, np.vstack(rows), grid_faces(3, n, wrap_cols=True) + [tuple(range(n)), tuple(range(2 * n, 3 * n))], mat, 30)

    def silver_panel(self):
        """The silver band behind the wheel, from the driver's door to the middle, with three round knobs."""
        s, thick = self.k("dash.rear") + self.k("silver.at"), self.k("silver.thickness")
        self.upright("SilverPanel", self.c.pts("interior.silver.outline"), s, thick, "stack")
        r, knob, deep = self.c.nums("interior.silver.knob")
        for i, (w, h) in enumerate(self.c.pts("interior.silver.knobs")):
            put = self.t.frame_at(np.array([s + thick, w, h]), np.array([1.0, 0, 0]), (0, -1, 0))
            V, F = lathe([(r, -1), (r, 1.2), (r - 2, 2), (knob + 1, 2)], 26)
            self.sc.sheet(f"KnobPlate{i}", put(V), F, "badge", "Interior", (1, 0, 0), 40)
            V, F = lathe([(knob + 1, 1), (knob, deep * 0.8), (knob * 0.85, deep), (0, deep)], 22)
            self.sc.sheet(f"Knob{i}", put(V), F, "steel", "Interior", lambda c, o=np.array([s, w, h]): c - o, 40)

    def vents(self):
        """Round air vents: a ring, a dark hollow and three slats."""
        r, ring, deep = self.c.nums("interior.vents.size")
        for i, (s, w, h) in enumerate(self.c.pts("interior.vents.at")):
            C = np.array([s, w, h])
            put = self.t.frame_at(C, np.array([1.0, 0, 0]), (0, -1, 0))
            V, F = lathe([(r + ring, -6), (r + ring, 3), (r + ring * 0.5, 6), (r, 3), (r - 2, -deep), (0, -deep)], 28)
            self.sc.sheet(f"Vent{i}", put(V), F, "cabin", "Interior", lambda c, C=C: np.array([30.0, 0, 0]) - (c - C) * (0.5 if np.hypot(*(c - C)[1:]) < r + ring * 0.6 else -1), 40)
            for j, y in enumerate((-0.45, 0, 0.45)):
                half = r * (1 - y * y) ** 0.5 - 1
                q = np.array([(-half, y * r - 1.5, -2), (half, y * r - 1.5, -2), (half, y * r + 5, -deep + 4), (-half, y * r + 5, -deep + 4)])
                self.part(f"VentSlat{i}{j}", np.vstack([put(q), put(q + [0, 2.4, 0])]), [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "gauge", 20)

    def boot(self):
        """The leather boot of the gear lever in its bright ring."""
        s, w, h = (self.k("gearBoot." + q) for q in ("s", "w", "h"))
        V, F = lathe([(float(r), float(z)) for r, z in self.c.pts("interior.gearBoot.shape")], 20)
        self.sc.sheet("GearBoot", np.c_[V[:, 0] * self.k("gearBoot.long") + s, V[:, 1] + w, V[:, 2] + h], F, "rubber", "Interior", lambda c: c - [s, w, h - 40], 70)
        V, F = lathe([(float(r), float(z)) for r, z in self.c.pts("interior.gearBoot.ring")], 28)
        self.sc.sheet("GearBootRing", np.c_[V[:, 0] * self.k("gearBoot.long") + s, V[:, 1] + w, V[:, 2] + h], F, "steel", "Interior", (0, 0, 1), 60)

    def gear_lever(self, top):
        """The drop-shaped titanium knob on its lever; boot() makes what is under it."""
        s, w, h = (self.k("gearKnob." + q) for q in ("s", "w", "h"))
        V, F = lathe([(float(r), float(z)) for r, z in self.c.pts("interior.gearKnob.shape")], 20)
        self.sc.sheet("GearKnob", V + [s, w, h], F, "steel", "Interior", lambda c: c - [s, w, h + 30], 50)

    def spoke(self, hub, R):
        return tuple(self.c.pts("interior.steering.spoke"))

    def pad(self, hub):
        """The broad pad with the maker's sign in its middle."""
        p = np.array(spaced(round_corners(self.c.pts("interior.steering.pad"), 5, True), 14, True))
        c, n = p.mean(0), len(p)
        rows = [np.c_[c + (p - c) * k, np.full(n, z)] for k, z in ((0.84, -44), (0.97, -30), (1.0, -14), (0.97, -4), (0.9, 3.5), (0.78, 7.4), (0.5, 9))]
        V = np.vstack(rows)
        out = [(V, grid_faces(len(rows), n, wrap_cols=True) + [tuple(range(n)), tuple(range(len(V) - n, len(V)))], "cabin")]
        width, y, z = self.c.nums("interior.steering.sign")
        return out + [(V + [0, y, z], F, mat) for V, F, mat in self.t.emblem_parts(width)]
