"""Pack the Blender models, the XML settings and the game source into one offline page: index.html

    python3 build.py            (standard library only)

Change a car in Blender, export it over its .glb in model/, run this again and the game has the new car.
Which cars go in is the <cars> key of config/game.xml.
"""
import base64, json, math, pathlib, struct, sys, zlib
from array import array
from xml.etree import ElementTree

ROOT = pathlib.Path(__file__).resolve().parent
GAME = ROOT / "game"
SCRIPTS = ("config.js", "maths.js", "tuning.js", "look.js", "sky.js", "inflate.js", "model.js", "track.js", "land.js", "shapes.js", "ground.js", "plants.js",
           "village.js", "roadside.js", "car.js", "world.js", "dials.js", "carview.js", "room.js", "figures.js", "effects.js", "camera.js",
           "sound.js", "input.js", "controller.js", "laps.js", "choices.js", "ui.js", "garage.js", "main.js")

if sys.byteorder != "little":
    sys.exit("build.py writes the model in the machine's byte order, which has to be little-endian")


def read_glb(path):
    """Return the glTF description and a function that reads one accessor as (flat values, components per item)."""
    raw = path.read_bytes()
    size = struct.unpack_from("<I", raw, 12)[0]
    gltf = json.loads(raw[20:20 + size])
    data = memoryview(raw)[20 + size + 8:]
    kinds = {5120: "b", 5121: "B", 5122: "h", 5123: "H", 5125: "I", 5126: "f"}
    widths = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}

    def accessor(index):
        acc = gltf["accessors"][index]
        view = gltf["bufferViews"][acc["bufferView"]]
        width = widths[acc["type"]]
        out = array(kinds[acc["componentType"]])
        if view.get("byteStride", width * out.itemsize) != width * out.itemsize:
            sys.exit("build.py needs the plain, non-interleaved GLB that Blender exports")
        start = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
        out.frombytes(data[start:start + acc["count"] * width * out.itemsize])
        return out, width

    return gltf, accessor


def octahedral(normals):
    """Unit vectors as two 16-bit numbers each: small, and still fine enough for clean reflections in the paint."""
    out = array("h")
    for i in range(0, len(normals), 3):
        x, y, z = normals[i:i + 3]
        total = abs(x) + abs(y) + abs(z) or 1.0
        x, y = x / total, y / total
        if z < 0:
            x, y = (1 - abs(y)) * math.copysign(1, x), (1 - abs(x)) * math.copysign(1, y)
        out.extend((round(x * 32767), round(y * 32767)))
    return out


def spread(values, width):
    """Numbers that deflate well: each as its difference from the item before, the low bytes together and then the high ones."""
    out = bytearray()
    for k in range(width):
        row = values[k::width]
        steps = array("H", ((v - last) & 65535 for v, last in zip(row, [0, *row]))).tobytes()
        out += steps[0::2] + steps[1::2]
    return bytes(out)


def pack_model(path):
    """Positions become 16-bit steps inside each part's own box, about 0.06 mm on the whole car. readModel() in game/src/model.js undoes the packing."""
    gltf, accessor = read_glb(path)
    blob, meshes = bytearray(), {}
    for mesh in gltf["meshes"]:
        parts = meshes[mesh["name"]] = []
        for prim in mesh["primitives"]:
            pos, _ = accessor(prim["attributes"]["POSITION"])
            normals, _ = accessor(prim["attributes"]["NORMAL"])
            shade, width = accessor(prim["attributes"]["COLOR_0"])
            index, _ = accessor(prim["indices"])
            count = len(pos) // 3
            low = [min(pos[k::3]) for k in range(3)]
            size = [max(max(pos[k::3]) - low[k], 1e-9) for k in range(3)]
            steps = array("H", (round((v - low[i % 3]) / size[i % 3] * 65535) for i, v in enumerate(pos)))
            top = 65535 if shade.typecode == "H" else 255 if shade.typecode == "B" else 1
            ao = array("B", (round(v / top * 255) for v in shade[::width]))
            parts.append({"material": gltf["materials"][prim["material"]]["name"], "at": len(blob), "verts": count,
                          "count": len(index), "low": low, "size": size})
            blob += spread(steps, 3) + spread(octahedral(normals), 2) + bytes((v - last) & 255 for v, last in zip(ao, [0, *ao]))
            blob += spread(array("H", index), 3)
    nodes = {node["name"]: {"mesh": gltf["meshes"][node["mesh"]]["name"], "at": node.get("translation", [0, 0, 0]),
                            "turn": node.get("rotation", [0, 0, 0, 1])} for node in gltf["nodes"] if "mesh" in node}
    squeeze = zlib.compressobj(9, zlib.DEFLATED, -15)
    return {"nodes": nodes, "meshes": meshes, "bytes": len(blob)}, squeeze.compress(blob) + squeeze.flush()


def inline(text):
    """Script text that can sit inside a <script> element."""
    return text.replace("</script", "<\\/script")


def read_settings(name):
    """The XML tree, and the text to put in the page."""
    path = ROOT / "config" / f"{name}.xml"
    tree = ElementTree.parse(path)                    # a typo in the XML should stop the build, not the game
    text = path.read_text(encoding="utf8")
    if "</script" in text:
        sys.exit(f"{path} must not contain a closing script tag")
    return tree, f'<script type="application/xml" id="{name}-xml">{text.strip()}</script>'


def main():
    game, text = read_settings("game")
    garage, more = read_settings("garage")
    settings, models, sizes = [text, more], [], []

    def add_model(name, stem):
        layout, blob = pack_model(ROOT / "model" / f"{stem}.glb")
        models.append(f'<script type="text/plain" id="{name}-model">{base64.b64encode(blob).decode()}</script>\n'
                      f'<script type="application/json" id="{name}-layout">{json.dumps(layout, separators=(",", ":"))}</script>')
        sizes.append(f"{name} {len(blob) / 1048576:.2f} MB")

    # every car has a file with the parts that the garage can put on it; the garage's wheels fit all of them
    for name in game.findtext("cars").split():
        tree, text = read_settings(name)
        settings.append(text)
        add_model(name, tree.findtext("model"))
        add_model(f"{name}-parts", tree.findtext("model") + "-parts")
    add_model("garage", garage.findtext("model"))

    page = (GAME / "src" / "template.html").read_text(encoding="utf8")
    source = "\n".join((GAME / "src" / name).read_text(encoding="utf8") for name in SCRIPTS)
    blocks = {
        "<!--STYLE-->": "<style>\n" + (GAME / "src" / "style.css").read_text(encoding="utf8") + "</style>",
        "<!--SETTINGS-->": "\n".join(settings),
        "<!--MODELS-->": "\n".join(models),
        "<!--THREE-->": "<script>" + inline((GAME / "vendor" / "three.min.js").read_text(encoding="utf8")) + "</script>",
        "<!--GAME-->": "<script>\n" + inline(source) + "\n</script>",
    }
    for marker, block in blocks.items():
        if page.count(marker) != 1:
            sys.exit(f"template.html needs exactly one {marker}")
        page = page.replace(marker, block)
    out = ROOT / "index.html"
    out.write_text(page, encoding="utf8")
    print(f"built {out.relative_to(ROOT.parent)}: {len(page) / 1048576:.2f} MB, models: {', '.join(sizes)}")


if __name__ == "__main__":
    main()
