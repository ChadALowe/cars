"""Build the Honda Integra Type R from config/integra.xml and save honda-integra.blend and honda-integra.glb.

    blender -b -P blender/build_integra.py
    python blender/build_integra.py            (with the bpy package installed)

Options after "--":  --out DIR   --no-ao
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bpy  # noqa: E402
from integrakit.body import Shell  # noqa: E402
from integrakit.interior import Interior  # noqa: E402
from integrakit.trim import Trim  # noqa: E402
from integrakit.wheels import Wheels  # noqa: E402
from golfkit import output  # noqa: E402
from golfkit.config import Config  # noqa: E402
from golfkit.mesher import Mesher, Scene  # noqa: E402
from tuningkit.parts import Parts  # noqa: E402

ROOT = os.path.dirname(HERE)


def main():
    started, opt = time.time(), output.options()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    cfg = Config(os.path.join(ROOT, "config", "integra.xml"))
    mesher, scene = Mesher(cfg), Scene(cfg)
    shell = Shell(cfg, mesher, scene)
    shell.build()
    trim = Trim(cfg, mesher, scene, shell)
    trim.build()
    cabin = Interior(cfg, mesher, scene, shell, trim)
    cabin.build()
    kit = Parts(cfg, Config(os.path.join(ROOT, "config", "garage.xml")), scene, scene.objects).build()
    wheels = Wheels(cfg, scene, trim)
    wheel_parts = wheels.build()
    output.finish(cfg, scene, wheel_parts, cabin, "Honda_Integra_DC5", cfg.text("model"), opt["out"] or os.path.join(ROOT, "model"), opt, started, kit, calipers=wheels.calipers(),
                  plain=cfg.text("shading.plain").split())


main()
