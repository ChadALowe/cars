"""The steps every car goes through once its parts are modelled: assemble, bake, export, save."""
import os
import sys
import time
import bpy
from . import assemble as asm, studio


def options():
    """What was typed after the script's name: --out DIR, --no-ao, --no-blueprint."""
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else ([] if bpy.app.binary_path else sys.argv[1:])
    return {"out": args[args.index("--out") + 1] if "--out" in args else None, "ao": "--no-ao" not in args, "blueprint": "--no-blueprint" not in args}


def triangles(objects):
    return sum(len(p.vertices) - 2 for o in objects for p in o.data.polygons)


def finish(cfg, scene, wheel_parts, cabin, name, stem, out, opt, started, drawing=None, calipers=None, plain=()):
    """Hang the parts on one root called `name`, bake contact shading, write stem.glb and stem.blend to `out`."""
    root, body, wheels, steer = asm.assemble(cfg, scene, wheel_parts, cabin, name, calipers)
    everything = body + wheels + [steer]
    print(f"modelled {len(everything)} objects, {triangles(everything)} triangles, {time.time() - started:.1f}s")
    if opt["ao"]:
        asm.bake_ao(cfg, everything, plain=plain)
        print(f"contact shading baked, {time.time() - started:.1f}s")
    os.makedirs(out, exist_ok=True)
    # GLB: one body mesh, four wheels, one steering wheel
    export = export_copy(body, wheels, steer)
    bpy.ops.object.select_all(action="DESELECT")
    for o in export:
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(out, stem + ".glb"), use_selection=True, export_format="GLB",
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
    if drawing and opt["blueprint"]:
        views = scene.collection("Blueprint")
        asm.blueprint(cfg, drawing, views)
        bpy.context.view_layer.layer_collection.children["Blueprint"].hide_viewport = True
        views.hide_render = True
    scene.collection("Studio")
    studio.showroom(cfg)
    for font in list(bpy.data.fonts):                                 # the lettering is mesh by now, and the font's path means nothing elsewhere
        bpy.data.fonts.remove(font)
    bpy.context.preferences.filepaths.save_version = 0                # no .blend1 copies
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, stem + ".blend"), compress=True)
    print(f"saved to {out}, {time.time() - started:.1f}s")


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
