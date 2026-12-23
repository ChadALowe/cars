"""Build the garage's wheels, which fit every car, from config/garage.xml and save them as .blend and .glb under the name given there.

    blender -b -P blender/build_garage.py
    python blender/build_garage.py            (with the bpy package installed)

Options after "--":  --out DIR   --no-ao
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bpy  # noqa: E402
from golfkit import assemble, output  # noqa: E402
from golfkit.config import Config  # noqa: E402
from golfkit.mesher import Scene  # noqa: E402
from tuningkit.rims import Rims  # noqa: E402

ROOT = os.path.dirname(HERE)


def main():
    started, opt = time.time(), output.options()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    cfg = Config(os.path.join(ROOT, "config", "garage.xml"))
    scene = Scene(cfg)
    made = Rims(cfg, scene).build()
    out, stem = opt["out"] or os.path.join(ROOT, "model"), cfg.text("model")
    everything = [o for parts in made.values() for o in parts]
    print(f"modelled {len(made)} pieces, {output.triangles(everything)} triangles, {time.time() - started:.1f}s")
    if opt["ao"]:
        for name, parts in made.items():
            assemble.bake_ao(cfg, parts, away=[o for o in everything if o not in parts])
    os.makedirs(out, exist_ok=True)
    output.write(os.path.join(out, stem + ".glb"), output.export_copy([], [], made, ""))
    # in the .blend they stand side by side, with their nuts on
    apart = cfg.n("rims.showApart") / 1000
    for i, name in enumerate(n for n in made if n.startswith("Rim_")):
        for o in made[name]:
            o.location.y = i * apart
        for o in made["Nuts_5"]:
            nut = o.copy()
            scene.collection("Rims").objects.link(nut)
            nut.location.y = i * apart
    for o in made["Nuts_4"] + made["Nuts_5"]:
        o.hide_render = True
        o.hide_set(True)
    output.save(cfg, scene, os.path.join(out, stem + ".blend"), seat=False)
    print(f"saved to {out}, {time.time() - started:.1f}s")


main()
