"""Build the Golf GTI Mk2 from config/golf.xml and save golf-gti-mk2.blend and golf-gti-mk2.glb.

    blender -b -P blender/build_golf.py
    python blender/build_golf.py            (with the bpy package installed)

Options after "--":  --out DIR   --no-ao   --no-blueprint
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bpy  # noqa: E402
from golfkit import output  # noqa: E402
from golfkit.body import Shell  # noqa: E402
from golfkit.config import Config  # noqa: E402
from golfkit.interior import Interior  # noqa: E402
from golfkit.mesher import Mesher, Scene  # noqa: E402
from golfkit.trim import Trim  # noqa: E402
from golfkit.wheels import Wheels  # noqa: E402
from tuningkit.parts import Parts  # noqa: E402

ROOT = os.path.dirname(HERE)


def main():
    started, opt = time.time(), output.options()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    cfg = Config(os.path.join(ROOT, "config", "golf.xml"))
    mesher, scene = Mesher(cfg), Scene(cfg)
    shell = Shell(cfg, mesher, scene)
    shell.build()
    trim = Trim(cfg, mesher, scene, shell)
    trim.build()
    cabin = Interior(cfg, mesher, scene, shell, trim)
    cabin.build()
    kit = Parts(cfg, Config(os.path.join(ROOT, "config", "garage.xml")), scene, scene.objects).build()
    wheel_parts = Wheels(cfg, scene, trim).build()
    output.finish(cfg, scene, wheel_parts, cabin, "Golf_GTI_Mk2", cfg.text("model"), opt["out"] or os.path.join(ROOT, "model"), opt, started, kit,
                  os.path.join(ROOT, "reference", "golf-gti-1990-drawing.png"))


main()
