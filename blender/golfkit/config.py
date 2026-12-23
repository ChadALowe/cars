"""Read XML keys by dotted path. A missing key is an error, never a silent default."""
import xml.etree.ElementTree as ET
import numpy as np


class Config:
    def __init__(self, path):
        self.path = path
        self.root = ET.parse(path).getroot()

    def node(self, key):
        el = self.root
        for part in key.split("."):
            el = el.find(part)
            if el is None:
                raise KeyError(f"{self.path}: no XML key '{key}'")
        return el

    def text(self, key):
        return (self.node(key).text or "").strip()

    def n(self, key):
        return float(self.text(key))

    def i(self, key):
        return int(self.n(key))

    def nums(self, key):
        return [float(v) for v in self.text(key).split()]

    def pts(self, key):
        """List of tuples: (a, b) or (a, b, cornerRadius)."""
        return [tuple(float(v) for v in p.split(",")) for p in self.text(key).split()]

    def arr(self, key):
        return np.array([p[:2] for p in self.pts(key)], float)

    def children(self, key):
        return list(self.node(key))
