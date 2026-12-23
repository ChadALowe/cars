"""The steps every car goes through once its parts are modelled: assemble, bake, export, save."""
import os
import sys
import time
import bpy
from mathutils import Matrix
from . import assemble as asm, studio


def options():
    """What was typed after the script's name: --out DIR, --no-ao, --no-blueprint."""
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else ([] if bpy.app.binary_path else sys.argv[1:])
    return {"out": args[args.index("--out") + 1] if "--out" in args else None, "ao": "--no-ao" not in args, "blueprint": "--no-blueprint" not in args}


def triangles(objects):
    return sum(len(p.vertices) - 2 for o in objects for p in o.data.polygons)


def finish(cfg, scene, wheel_parts, cabin, name, stem, out, opt, started, kit, drawing=None, calipers=None, plain=()):
    """Hang the parts on one root called `name`, bake contact shading, write stem.glb, stem-parts.glb and stem.blend to `out`.

    `kit` (tuningkit.parts.Parts) knows which of the car's own parts come off, and has made those that can be fitted instead.
    """
    root, body, wheels, steer = asm.assemble(cfg, scene, wheel_parts, cabin, name, calipers, cfg.text("kit.rims.stays").split())
    everything = body + wheels + [steer]
    options = [o for made in kit.made.values() for o in made]
    for o in options:
        o.parent = root
    print(f"modelled {len(everything)} objects, {triangles(everything)} triangles, and {triangles(options)} triangles of parts, {time.time() - started:.1f}s")
    if opt["ao"]:
        shade(cfg, everything, kit, plain)
        print(f"contact shading baked, {time.time() - started:.1f}s")
    os.makedirs(out, exist_ok=True)
    # GLB: the body, what comes off it, four tyres and rims, the steering wheel; and the parts of the kit in a file of their own
    write(os.path.join(out, stem + ".glb"), export_copy(body, wheels + [steer], kit.fitted))
    write(os.path.join(out, stem + "-parts.glb"), export_copy([], [], kit.made, ""))
    if drawing and opt["blueprint"]:
        views = scene.collection("Blueprint")
        asm.blueprint(cfg, drawing, views)
        bpy.context.view_layer.layer_collection.children["Blueprint"].hide_viewport = True
        views.hide_render = True
    put_away(scene, kit)
    save(cfg, scene, os.path.join(out, stem + ".blend"))
    print(f"saved to {out}, {time.time() - started:.1f}s")


def shade(cfg, everything, kit, plain):
    """The car gets no shading from parts that may come off; they get theirs from the car, and every part of the kit as if it was fitted."""
    options = [o for made in kit.made.values() for o in made]
    loose = [o for slot in kit.g.text("shapes.noShade").split() for o in kit.fitted.get(slot, [])]
    asm.bake_ao(cfg, [o for o in everything if o not in loose], plain=plain, away=loose + options)
    if loose:
        asm.bake_ao(cfg, loose, plain=plain, away=options)
    for together in kit.rounds():
        fitted = [o for name in together for o in kit.made[name]]
        slots = {name.split("_")[0] for name in together}
        gone = [o for slot in slots if slot in kit.replaces for o in kit.fitted.get(slot, [])]
        asm.bake_ao(cfg, fitted, plain=plain, away=gone + [o for o in options if o not in fitted])


def write(path, export):
    bpy.ops.object.select_all(action="DESELECT")
    for o in export:
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=path, use_selection=True, export_format="GLB",
                              export_yup=True, export_normals=True, export_vertex_color="ACTIVE", export_all_vertex_colors=False,
                              export_materials="EXPORT", export_texcoords=False, export_animations=False, export_cameras=False, export_lights=False)
    for o in export:
        me = o.data
        bpy.data.objects.remove(o)
        if me and not me.users:
            bpy.data.meshes.remove(me)
    bpy.data.collections.remove(bpy.data.collections["Export"])
    for o in bpy.data.objects:
        o.name = o.name.removesuffix("_src")


def put_away(scene, kit):
    """In the .blend every part of the kit has a collection of its own that is switched off, so that the file opens with the car as it comes."""
    for name, made in kit.made.items():
        col = bpy.data.collections.new("Kit " + name)
        scene.collection("Kit").children.link(col)
        for o in made:
            scene.collection("Kit").objects.unlink(o)
            col.objects.link(o)
        col.hide_render = col.hide_viewport = True


def save(cfg, scene, path, seat=True):
    scene.collection("Studio")
    studio.showroom(cfg, seat)
    for font in list(bpy.data.fonts):                                 # the lettering is mesh by now, and the font's path means nothing elsewhere
        bpy.data.fonts.remove(font)
    bpy.context.preferences.filepaths.save_version = 0                # no .blend1 copies
    bpy.ops.wm.save_as_mainfile(filepath=path, compress=True)


def export_copy(body, whole, groups, prefix="Fitted_"):
    """Copies to be written to a file: `body` as one mesh, each of the `groups` as one, and the objects `whole` as they are."""
    col = bpy.data.collections.new("Export")
    bpy.context.scene.collection.children.link(col)
    bpy.context.view_layer.update()

    def one(objects, name):
        copies = []
        for o in objects:
            c = o.copy()
            c.data = o.data.copy()
            c.data.transform(o.matrix_world)
            c.parent, c.matrix_world = None, Matrix()
            col.objects.link(c)
            copies.append(c)
        return asm.join(copies, name)
    apart = {o for made in groups.values() for o in made}
    out = [one([o for o in body if o not in apart], "Body")] if body else []
    out += [one(made, prefix + name) for name, made in groups.items() if made]
    for o in whole:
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
