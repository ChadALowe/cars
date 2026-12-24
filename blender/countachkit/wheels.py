"""The car's own wheels: a dished face with five round holes, and calipers behind it."""
import math
import numpy as np
from integrakit.wheels import Wheels as Calipers
from suprakit.wheels import Wheels as Shared


class Wheels(Calipers):
    RIM, CAP, NUT = "alloy", "alloy", "steel"
    START, NUTS_AT = 90.0, 0.0                                             # one spoke points up

    def measure(self):
        self.apart = lambda r: 0 * r                                       # single spokes: nothing lies beside their middle line

    def windows(self):
        at, hole = self.c.n("wheel.spokes.at"), self.c.n("wheel.spokes.hole")
        a = np.linspace(0, 2 * math.pi, 28, endpoint=False)
        turn = math.pi / self.pairs
        return [np.c_[np.cos(a), np.sin(a)] * hole + at * np.array([math.cos(t), math.sin(t)]) for t in (self.start + (2 * k + 1) * turn for k in range(self.pairs))]

    def build(self):
        return Shared.build(self)                                          # no maker's sign to add
