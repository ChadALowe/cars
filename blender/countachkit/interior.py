"""The Countach's cabin: tan leather, a very wide tunnel between two thin seats, a square box of dials and a gated gear lever."""
import numpy as np
from golfkit.interior import Interior as Shared
from golfkit.mesher import grid_faces
from golfkit.trim import lathe


class Interior(Shared):
    spokes = (8, 172, 270)

    def pad(self, hub):
        """The wheel's middle: a round black boss with the horn in it."""
        V, F = lathe([(0, 14), (hub * 0.52, 12), (hub * 0.62, 7), (hub * 0.66, 2), (hub * 0.95, 0), (hub, -6), (hub * 0.94, -26)], 28)
        return [(V, F, "rubber")]

    def build(self):
        self.tub()
        self.seats()
        self.dash()
        self.tunnel()
        self.fittings()
        self.wheel()

    def block(self, name, key, mat, both=False):
        """A block "s from, s to, w from, w to, h from, h to" out of the settings; "both": on the left and the right."""
        s0, s1, w0, w1, h0, h1 = self.c.nums("interior." + key)
        for tag, k in (("_L", 1), ("_R", -1)) if both else (("", 1),):
            self.box(name + tag, ((s0 + s1) / 2, k * (w0 + w1) / 2, (h0 + h1) / 2), (abs(s1 - s0), abs(w1 - w0), abs(h1 - h0)), mat, n=16)

    def across(self, name, key, half, mat, toward, both=False):
        """A sheet across the car through the points "s,h" of a key."""
        line = self.c.arr("interior." + key)
        wide = [min(half, float(self.sh.f.pane(np.array([s]), np.array([h]))[0]) - self.k("glassGap")) for s, h in line]
        V = np.array([(s, w, h) for (s, h), k in zip(line, wide) for w in (-k, k)])
        self.sc.sheet(name, V, grid_faces(len(line), 2), mat, "Interior", toward, 30)

    def tub(self):
        half = self.k("halfWidth")
        self.across("CabinFloor", "floorLine", half, "carpet", (0, 0, 1))
        self.across("Footwell", "footwell.line", self.k("footwell.halfWidth"), "carpet", (1, 0, 1))
        line, w, end, top = self.c.arr("interior.footwell.line"), self.k("footwell.halfWidth"), self.k("footwell.end"), self.k("footwell.top")
        side = np.array([(s, w, h) for s, h in line] + [(end, w, line[-1][1]), (end, w, top)], float)
        for tag, k in (("_L", 1), ("_R", -1)):
            self.sc.sheet("FootwellSide" + tag, side * [1, k, 1], [tuple(range(len(side)))], "carpet", "Interior", (0, -k, 0), 30)
            V = np.array([(end, w, line[-1][1]), (end, half, line[-1][1]), (end, half, top), (end, w, top)], float)
            self.sc.sheet("FootwellEnd" + tag, V * [1, k, 1], [(0, 1, 2, 3)], "carpet", "Interior", (1, 0, 0), 30)
        self.across("Bulkhead", "bulkhead", half, "cabin", (-1, 0, 0))
        self.block("Sill", "sill", "cabinDark", True)
        s, h, w = (self.c.nums("interior.doorCard." + q) for q in ("s", "h", "w"))
        V = np.array([(x, y, z) for x in s for z, y in zip(h, w)], float)
        for tag, k in (("_L", 1), ("_R", -1)):
            self.sc.sheet("DoorCard" + tag, V * [1, k, 1], grid_faces(len(s), len(h)), "cabin", "Interior", (0, -k, 0), 40)
        self.block("Armrest", "armrest", "cabinDark", True)

    def seats(self):
        for i, el in enumerate(self.c.children("interior.seat.pieces")):
            s, h, long, wide, thick, lean = (float(v) for v in el.text.split())
            for tag, k in (("_L", 1), ("_R", -1)):
                self.box(f"Seat{i}{tag}", (s, k * self.k("seat.w"), h), (long, wide, thick), el.get("material"), lean=lean, n=7)

    def dash(self):
        sec = self.c.arr("interior.dash.section")
        half, n = self.k("dash.halfWidth"), len(sec)
        V = np.array([(s, w, h) for w in (-half, half) for s, h in sec])
        self.part("Dashboard", V, grid_faces(2, n, wrap_cols=True) + [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))], "cabinDark", 30)
        bw, width, height, depth, drop = (self.k("binnacle." + q) for q in ("w", "width", "height", "depth", "drop"))
        top, rear = self.k("dash.top"), self.k("dash.rear")
        self.box("Binnacle", (rear - depth / 2 + 4, bw, top + height / 2 - drop), (depth, width, height), "cabinDark", n=14)
        self.dial_rims()
        for i, el in enumerate(self.c.children("interior.dash.parts")):
            s, w, h, wide, tall = (float(v) for v in el.text.split())
            put = self.t.frame_at(np.array([s, w, h]), np.array([1.0, 0, 0]), (0, -1, 0))
            self.t.slab(f"DashPart{i}", (wide, tall, 6), put, el.get("material"), "Interior", 6, 1.5)

    def tunnel(self):
        """The wide middle between the seats, with the open gate of the gear lever and its chromed stick."""
        sec = self.c.arr("interior.tunnel.section")
        half, n = self.k("tunnel.halfWidth"), len(sec)
        V = np.array([(s, w, h) for w in (-half, half) for s, h in sec])
        self.part("Tunnel", V, grid_faces(2, n, wrap_cols=True) + [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))], "cabin", 30)
        s, w, h, wide, long = (self.k("gate." + q) for q in ("s", "w", "h", "width", "length"))
        self.box("Gate", (s, w, h), (long, wide, 8), "steel", n=16)
        for i, x in enumerate(np.linspace(-0.3, 0.3, 3)):
            self.box(f"GateSlot{i}", (s, w + x * wide, h + 5), (long * 0.66, 7, 2), "gapDark", n=16)
        self.box("GateCross", (s, w, h + 5.4), (7, wide * 0.66, 2), "gapDark", n=16)
        ks, kw, kh, r = (self.k("gearKnob." + q) for q in ("s", "w", "h", "radius"))
        V, F = lathe([(0, r), (r * 0.75, r * 0.66), (r, 0), (r * 0.75, -r * 0.66), (8, -r), (8, h - kh)], 18)
        self.sc.sheet("GearLever", V + [ks, kw, kh], F, "chrome", "Interior", lambda c: c - [ks, kw, min(c[2], kh)], 60)
