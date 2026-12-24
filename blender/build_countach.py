"""Build the Lamborghini Countach from config/countach.xml and save lamborghini-countach.blend and lamborghini-countach.glb.

    blender -b -P blender/build_countach.py
    python blender/build_countach.py            (with the bpy package installed)

Options after "--":  --out DIR   --no-ao
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bpy  # noqa: E402
from countachkit.body import Body  # noqa: E402
from countachkit.interior import Interior  # noqa: E402
from countachkit.trim import Trim  # noqa: E402
from countachkit.wheels import Wheels  # noqa: E402
from golfkit import output  # noqa: E402
from golfkit.config import Config  # noqa: E402
from golfkit.mesher import Scene  # noqa: E402
from tuningkit.parts import Parts  # noqa: E402

ROOT = os.path.dirname(HERE)


def main():
    started, opt = time.time(), output.options()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    cfg = Config(os.path.join(ROOT, "config", "countach.xml"))
    scene = Scene(cfg)
    body = Body(cfg, scene)
    body.build()
    trim = Trim(cfg, None, scene, body)
    trim.build()
    cabin = Interior(cfg, None, scene, body, trim)
    cabin.build()
    kit = Parts(cfg, Config(os.path.join(ROOT, "config", "garage.xml")), scene, scene.objects).build()
    wheels = Wheels(cfg, scene, trim)
    wheel_parts = wheels.build()
    output.finish(cfg, scene, wheel_parts, cabin, "Lamborghini_Countach", cfg.text("model"), opt["out"] or os.path.join(ROOT, "model"), opt, started, kit,
                  calipers=wheels.calipers(), plain=cfg.text("shading.plain").split())


if __name__ == "__main__":
    main()
