"""Build the Golf GTI Mk2 from config/car.xml and save golf-gti-mk2.blend and golf-gti-mk2.glb.

    blender -b -P golf/blender/build_golf.py
    python golf/blender/build_golf.py            (with the bpy package installed)

Options after "--":  --out DIR   --no-ao   --no-blueprint
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bpy  # noqa: E402
from golfkit import assemble as asm  # noqa: E402
from golfkit.body import Shell  # noqa: E402
from golfkit.config import Config  # noqa: E402
from golfkit.interior import Interior  # noqa: E402
from golfkit.mesher import Mesher, Scene  # noqa: E402
from golfkit.trim import Trim  # noqa: E402
from golfkit.wheels import Wheels  # noqa: E402

ROOT = os.path.dirname(HERE)
args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else (sys.argv[1:] if "bpy" in sys.argv[0] or __name__ == "__main__" and not bpy.app.binary_path else [])
OUT = args[args.index("--out") + 1] if "--out" in args else os.path.join(ROOT, "model")


def triangles(objects):
    return sum(len(p.vertices) - 2 for o in objects for p in o.data.polygons)


def main():
    t = time.time()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    cfg = Config(os.path.join(ROOT, "config", "car.xml"))
    mesher, scene = Mesher(cfg), Scene(cfg)
    shell = Shell(cfg, mesher, scene)
    shell.build()
    trim = Trim(cfg, mesher, scene, shell)
    trim.build()
    cabin = Interior(cfg, mesher, scene, shell, trim)
    cabin.build()
    wheel_parts = Wheels(cfg, scene, trim).build()
    root, body, wheels, steer = asm.assemble(cfg, scene, wheel_parts, cabin)
    everything = body + wheels + [steer]
    print(f"modelled {len(everything)} objects, {triangles(everything)} triangles, {time.time() - t:.1f}s")
    if "--no-ao" not in args:
        asm.bake_ao(cfg, everything)
        print(f"contact shading baked, {time.time() - t:.1f}s")
    os.makedirs(OUT, exist_ok=True)
    # GLB: one body mesh, four wheels, one steering wheel
    export = export_copy(body, wheels, steer)
    bpy.ops.object.select_all(action="DESELECT")
    for o in export:
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "golf-gti-mk2.glb"), use_selection=True, export_format="GLB",
                              export_yup=True, export_normals=True, export_vertex_color="ACTIVE", export_all_vertex_colors=False,
                              export_materials="EXPORT", export_texcoords=False, export_animations=False, export_cameras=False, export_lights=False)
    for o in export:
        me = o.data
        bpy.data.objects.remove(o)
        if me and not me.users:
            bpy.data.meshes.remove(me)
    bpy.data.collections.remove(bpy.data.collections["Export"])
    for o in wheels + [steer]:
        o.name = o.name.removesuffix("_src")
    if "--no-blueprint" not in args:
        views = scene.collection("Blueprint")
        asm.blueprint(cfg, os.path.join(ROOT, "reference", "golf-gti-1990-drawing.png"), views)
        bpy.context.view_layer.layer_collection.children["Blueprint"].hide_viewport = True
        views.hide_render = True
    from golfkit import studio
    scene.collection("Studio")
    studio.showroom(cfg)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "golf-gti-mk2.blend"), compress=True)
    print(f"saved to {OUT}, {time.time() - t:.1f}s")


def export_copy(body, wheels, steer):
    col = bpy.data.collections.new("Export")
    bpy.context.scene.collection.children.link(col)
    copies = []
    for o in body:
        c = o.copy()
        c.data = o.data.copy()
        c.data.transform(o.matrix_world)
        c.parent, c.matrix_world = None, __import__("mathutils").Matrix()
        col.objects.link(c)
        copies.append(c)
    one = asm.join(copies, "Body")
    out = [one]
    for o in wheels + [steer]:
        c = o.copy()
        m = o.matrix_world.copy()
        c.parent = None
        c.matrix_world = m
        base = o.name
        o.name = base + "_src"
        c.name = base
        col.objects.link(c)
        out.append(c)
    bpy.context.view_layer.update()
    return out


main()
