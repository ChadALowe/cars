"""Build the Honda CR-X from config/crx.xml and save honda-crx.blend and honda-crx.glb.

    blender -b -P blender/build_crx.py
    python blender/build_crx.py            (with the bpy package installed)

Options after "--":  --out DIR   --no-ao
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bpy  # noqa: E402
from crxkit.body import Shell  # noqa: E402
from crxkit.interior import Interior  # noqa: E402
from crxkit.trim import Trim  # noqa: E402
from crxkit.wheels import Wheels  # noqa: E402
from golfkit import output  # noqa: E402
from golfkit.config import Config  # noqa: E402
from golfkit.mesher import Mesher, Scene  # noqa: E402
from tuningkit.parts import Parts  # noqa: E402

ROOT = os.path.dirname(HERE)


def main():
    started, opt = time.time(), output.options()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    cfg = Config(os.path.join(ROOT, "config", "crx.xml"))
    mesher, scene = Mesher(cfg), Scene(cfg)
    shell = Shell(cfg, mesher, scene)
    shell.build()
    trim = Trim(cfg, mesher, scene, shell)
    trim.build()
    cabin = Interior(cfg, mesher, scene, shell, trim)
    cabin.build()
    kit = Parts(cfg, Config(os.path.join(ROOT, "config", "garage.xml")), scene, scene.objects).build()
    wheel_parts = Wheels(cfg, scene, trim).build()
    output.finish(cfg, scene, wheel_parts, cabin, "Honda_CRX_VTEC", cfg.text("model"), opt["out"] or os.path.join(ROOT, "model"), opt, started, kit)


main()
