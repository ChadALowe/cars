"""Join parts, hang the wheels, bake contact shading and lay out the scene."""
import math
import bpy
import numpy as np
from mathutils import Matrix, Vector


def join(objects, name):
    """Merge objects into the first one, keeping their materials and normals."""
    if len(objects) > 1:
        with bpy.context.temp_override(active_object=objects[0], object=objects[0], selected_objects=objects, selected_editable_objects=objects):
            bpy.ops.object.join()
    objects[0].name = objects[0].data.name = name
    return objects[0]


def empty(name, col, loc=(0, 0, 0), parent=None, size=0.2):
    e = bpy.data.objects.new(name, None)
    e.empty_display_size, e.location = size, loc
    col.objects.link(e)
    if parent:
        e.parent = parent
    return e


def assemble(cfg, scene, wheel_parts, interior, name, calipers=None, stays=None):
    """`calipers`: by corner (FL, FR, RL, RR), what stands still beside each wheel, modelled about the wheel's middle.
    `stays`: names of the wheel's parts that stay when other rims are fitted; the rest becomes a rim of its own."""
    calipers = calipers or {}
    col = scene.collection("Wheels")
    root = empty(name, scene.collection("Rig"), size=1.0)
    apart = [*wheel_parts, *interior.steering, *calipers.values()]
    keep = [o for o in scene.objects if o not in apart]
    tyre = [o for o in wheel_parts if o.name in stays]
    if len(tyre) != len(stays):
        raise ValueError(f"the wheel has no {sorted(set(stays) - {o.name for o in tyre})}")
    R = cfg.n("wheel.tyreRadius") / 1000
    wb = cfg.n("dimensions.wheelbase") / 2000
    wide = cfg.n("drawing.rearWide")                        # the rear wheels of some cars are the wider ones
    wheels = []
    for kind, one in (("Wheel_", join(tyre, "Wheel")), ("Rim_", join([o for o in wheel_parts if o not in tyre], "Rim"))):
        for corner, y, track, side in (("FL", -wb, "trackFront", 1), ("FR", -wb, "trackFront", -1), ("RL", wb, "trackRear", 1), ("RR", wb, "trackRear", -1)):
            o = one if corner == "FL" else bpy.data.objects.new(kind + corner, one.data)
            if o is not one:
                col.objects.link(o)
            o.name = kind + corner
            o.location = (side * cfg.n("dimensions." + track) / 2000, y, R)
            o.rotation_euler = (0, 0, 0 if side > 0 else math.pi)
            o.scale = (wide if corner[0] == "R" else 1, 1, 1)
            o.parent = root
            wheels.append(o)
    for corner, o in calipers.items():
        o.name = o.data.name = "Caliper_" + corner
        o.location = bpy.data.objects["Wheel_" + corner].location
        o.parent = root
        wheels.append(o)
    steer = join(interior.steering, "SteeringWheel")
    s, w, h = interior.steering_centre
    t = interior.steering_axis
    m = Matrix(((-1, 0, 0), (0, -math.sin(t), math.cos(t)), (0, math.cos(t), math.sin(t)))).to_4x4()
    steer.matrix_world = Matrix.Translation(Vector(scene.world([(s, w, h)])[0])) @ m
    for o in keep + [steer]:
        o.parent = root
    scene.objects = keep + wheels + [steer]
    return root, keep, wheels, steer


def even_out(me, values, rounds):
    """Average each corner's shade with its neighbours along the faces, keeping the two sides of a sharp edge apart."""
    vert = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get("vertex_index", vert)
    normal = np.empty(len(me.loops) * 3, np.float32)
    me.corner_normals.foreach_get("vector", normal)
    key = np.c_[vert, np.round(normal.reshape(-1, 3) * 8).astype(np.int32)]
    node = np.unique(key, axis=0, return_inverse=True)[1].ravel()
    start = np.empty(len(me.polygons), np.int32)
    me.polygons.foreach_get("loop_start", start)
    after = np.arange(1, len(vert) + 1)
    after[np.r_[start[1:], len(vert)] - 1] = start
    a, b = np.r_[node, node[after]], np.r_[node[after], node]
    count, near = np.bincount(node), np.maximum(np.bincount(a), 1)
    shade = np.bincount(node, values) / count
    for _ in range(rounds):
        shade = (shade + np.bincount(a, shade[b]) / near) / 2
    return shade[node]


def bake_ao(cfg, objects, skip=("glass", "headGlass"), plain=(), away=()):
    """Contact shading per corner, stored as the colour attribute AO. The materials `skip` are left out of it; `plain` ones cast it but take none.
    The objects `away` are not there while this is done."""
    import addon_utils
    addon_utils.enable("cycles")
    sc = bpy.context.scene
    was = sc.render.engine
    sc.render.engine = "CYCLES"
    sc.cycles.samples = cfg.i("shading.aoRays")
    w = sc.world or bpy.data.worlds.new("Bake")
    sc.world = w
    w.light_settings.distance = cfg.n("shading.aoDistance") / 1000
    sc.render.bake.target = "VERTEX_COLORS"
    hidden = [o for o in objects if o.data.materials and o.data.materials[0].name in skip]
    for o in [*hidden, *away]:
        o.hide_render = True
    seen, todo = set(), []
    for o in objects:
        if o.data in seen:
            continue
        seen.add(o.data)
        a = o.data.color_attributes.new("AO", "FLOAT_COLOR", "CORNER")
        a.data.foreach_set("color", np.ones(len(a.data) * 4, np.float32))
        o.data.color_attributes.active_color = a
        if o not in hidden:
            todo.append(o)
    bpy.ops.object.select_all(action="DESELECT")
    for o in todo:
        o.select_set(True)
    bpy.context.view_layer.objects.active = todo[0]
    bpy.ops.object.bake(type="AO")
    for o in [*hidden, *away]:
        o.hide_render = False
    sc.render.engine = was
    k = cfg.n("shading.aoStrength")
    for o in todo:
        a = o.data.color_attributes["AO"]
        v = np.empty(len(a.data) * 4, np.float32)
        a.data.foreach_get("color", v)
        v = v.reshape(-1, 4)
        shade = even_out(o.data, np.clip(v[:, 0], 0, 1), cfg.i("shading.aoSmooth"))
        bare = [i for i, m in enumerate(o.data.materials) if m.name in plain]
        if bare:
            mat, corners = (np.empty(len(o.data.polygons), np.int32) for _ in range(2))
            o.data.polygons.foreach_get("material_index", mat)
            o.data.polygons.foreach_get("loop_total", corners)
            shade[np.repeat(np.isin(mat, bare), corners)] = 1
        v[:, :3] = (1 - k * (1 - shade))[:, None]
        v[:, 3] = 1
        a.data.foreach_set("color", v.ravel())


def blueprint(cfg, image_path, col):
    """The four views of the drawing as reference planes, at the car's scale."""
    im = bpy.data.images.load(image_path)
    im.pack()
    im.filepath = ""
    W, H = im.size
    out = []
    for el in cfg.children("reference.views"):
        k = "reference.views." + el.tag + "."
        x0, y0, x1, y1 = cfg.nums(k + "crop")
        ox, oy = cfg.nums(k + "origin")
        mx, my = cfg.nums(k + "scale")
        e = bpy.data.objects.new("Blueprint_" + el.tag, None)
        view = im.copy()
        view.name = "Blueprint_" + el.tag
        px = np.empty(W * H * 4, np.float32)
        im.pixels.foreach_get(px)
        px = px.reshape(H, W, 4)[H - int(y1):H - int(y0), int(x0):int(x1)]
        view = bpy.data.images.new("Blueprint_" + el.tag, int(x1 - x0), int(y1 - y0))
        view.pixels.foreach_set(px.ravel())
        view.pack()
        e.empty_display_type, e.data = "IMAGE", view
        w_m, h_m = (x1 - x0) * mx / 1000, (y1 - y0) * my / 1000
        e.empty_display_size = max(w_m, h_m)
        e.scale = (1, 1, 1)
        e.empty_image_offset = (-(ox - x0) / (x1 - x0), -(y1 - oy) / (y1 - y0))
        e.location = cfg.nums(k + "at")
        e.rotation_euler = [math.radians(v) for v in cfg.nums(k + "turn")]
        e.use_empty_image_alpha, e.color = True, (1, 1, 1, 0.5)
        col.objects.link(e)
        out.append(e)
    bpy.data.images.remove(im)
    return out
