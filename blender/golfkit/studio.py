"""Lights, cameras and still renders."""
import math
import bpy
from mathutils import Vector


def setup(samples=32, size=(900, 560), sky=0.9, transparent=False):
    import addon_utils
    addon_utils.enable("cycles")
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples, sc.cycles.use_denoising = samples, True
    sc.cycles.max_bounces = 6
    sc.render.resolution_x, sc.render.resolution_y = size
    sc.render.film_transparent = transparent
    sc.view_settings.view_transform = "Khronos PBR Neutral"
    w = bpy.data.worlds.get("Studio") or bpy.data.worlds.new("Studio")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out, bg = nt.nodes.new("ShaderNodeOutputWorld"), nt.nodes.new("ShaderNodeBackground")
    ramp, sep, geo = nt.nodes.new("ShaderNodeValToRGB"), nt.nodes.new("ShaderNodeSeparateXYZ"), nt.nodes.new("ShaderNodeTexCoord")
    ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[0].color = 0.47, (0.03, 0.03, 0.033, 1)
    ramp.color_ramp.elements[1].position, ramp.color_ramp.elements[1].color = 0.6, (0.42, 0.45, 0.5, 1)
    m = nt.nodes.new("ShaderNodeMapRange")
    m.inputs[1].default_value, m.inputs[2].default_value = -1, 1
    nt.links.new(geo.outputs["Generated"], sep.inputs[0])
    nt.links.new(sep.outputs[2], m.inputs[0])
    nt.links.new(m.outputs[0], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], bg.inputs[0])
    bg.inputs[1].default_value = sky
    nt.links.new(bg.outputs[0], out.inputs[0])


def light(name, loc, target, size, power, color=(1, 1, 1)):
    d = bpy.data.lights.new(name, "AREA")
    d.shape, d.size, d.size_y, d.energy, d.color = "RECTANGLE", size[0], size[1], power, color
    o = bpy.data.objects.new(name, d)
    bpy.data.collections["Studio"].objects.link(o) if "Studio" in bpy.data.collections else bpy.context.scene.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return o


def camera(name, loc, target, lens=50, ortho=None):
    d = bpy.data.cameras.new(name)
    d.lens = lens
    if ortho:
        d.type, d.ortho_scale = "ORTHO", ortho
    o = bpy.data.objects.new(name, d)
    bpy.data.collections["Studio"].objects.link(o) if "Studio" in bpy.data.collections else bpy.context.scene.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return o


def floor(color=(0.35, 0.35, 0.36)):
    me = bpy.data.meshes.new("Floor")
    k = 40
    me.from_pydata([(-k, -k, 0), (k, -k, 0), (k, k, 0), (-k, k, 0)], [], [(0, 1, 2, 3)])
    m = bpy.data.materials.new("Floor")
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = 0.55
    me.materials.append(m)
    o = bpy.data.objects.new("Floor", me)
    bpy.data.collections["Studio"].objects.link(o) if "Studio" in bpy.data.collections else bpy.context.scene.collection.objects.link(o)
    return o


def shoot(cam, path):
    bpy.context.scene.camera = cam
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


def showroom(cfg, seat=True):
    """Leave the saved file ready to render: lights, floor and a few cameras, one of them on the driver's `seat`."""
    setup(96, (1920, 1080))
    floor((0.05, 0.05, 0.055))
    light("Key", (-4.6, -4.2, 4.4), (0, 0, 0.7), (5.5, 2.4), 420)
    light("Strip", (0.2, 0.2, 4.4), (0, 0, 0), (1.5, 7.5), 240)
    light("Rim", (5.5, 4.2, 2.6), (0, 0, 0.6), (4, 1.8), 260)
    cams = {"Front three-quarter": ((4.5, -5.4, 1.45), (0.05, -0.1, 0.6), 52), "Rear three-quarter": ((4.4, 5.7, 1.7), (0, 0.1, 0.62), 52),
            "Side": ((9.5, 0, 0.9), (0, 0, 0.68), 62)}
    if seat:
        cams["Driver"] = (None, None, 20)
    made = {}
    for n, (loc, to, lens) in cams.items():
        if loc is None:
            mid = cfg.n("dimensions.wheelbase") / 2
            s, w, h = (cfg.n("interior.eye." + k) for k in ("s", "w", "h"))
            loc = (w / 1000, (s - mid) / 1000, h / 1000)
            to = (loc[0], loc[1] - 4, loc[2] - 0.5)
        made[n] = camera(n, loc, to, lens)
        made[n].data.clip_start = 0.02
    bpy.context.scene.camera = made["Front three-quarter"]
