// The garage: a room of its own, away from the road. Its light is painted on, because nothing in it moves but the camera. The floor shines:
// under it everything stands a second time, upside down, and shows through.
class Room {
  constructor(renderer, fog) {
    const R = this.look = GARAGE.room, [wide, long, high] = R.size;
    this.half = [wide / 2, long / 2]; this.high = high;
    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(R.ceiling);
    this.scene.fog = fog;                                     // no haze in a room, but with the same kinds of light as outside the car's materials need no new shaders
    const lamp = new THREE.DirectionalLight(R.lamp.color, R.lamp.strength), round = rad(R.lamp.from), up = rad(R.lamp.up);
    this.scene.add(lamp, lamp.target, new THREE.HemisphereLight());
    castCarShadow(lamp);
    this.tubes = this.honeycomb();
    this.place = {
      scene: this.scene, reflections: this.reflections(renderer), strength: R.reflected.strength, light: lamp, distance: GAME.light.carShadow.distance, lightAt: () => 1,
      from: new THREE.Vector3(Math.sin(round) * Math.cos(up), Math.sin(up), Math.cos(round) * Math.cos(up)),
    };
    // each wall with what stands along it: [where it is, which way it faces]
    this.walls = [this.rightWall(), this.leftWall(), this.backWall(), this.frontWall()];
    const solid = new THREE.Group();
    solid.add(...this.walls.map(wall => wall.group), this.ceiling());
    this.below = new THREE.Group(); this.below.scale.y = -1; this.below.add(solid.clone());
    this.walls.forEach((wall, i) => { wall.twin = this.below.children[0].children[i]; });
    this.scene.add(solid, this.below, this.floor(renderer));
    this.shadow = this.under(); this.scene.add(this.shadow);
    this.twin = null;
  }

  // Put a car in the bay: what is under the floor has to be made again whenever its parts change.
  show(view, spec) {
    const D = spec.dimensions, U = this.look.under;
    view.group.updateMatrixWorld(true);
    if (this.twin) this.below.remove(this.twin);
    this.twin = view.group.clone();
    this.twin.traverse(thing => { if (thing.isMesh) { thing.castShadow = thing.receiveShadow = false; if (thing.material.transparent) thing.renderOrder = 4; } });
    this.below.add(this.twin);
    this.shadow.scale.set(D.width * MM / 2 + U.past, 1, D.length * MM / 2 + U.past);
    this.shadow.position.z = (D.wheelbase / 2 + D.frontOverhang - D.length / 2) * MM;
  }

  // Walls that would stand between the camera and the car are left out.
  update(eye) {
    for (const { group, twin, at, facing } of this.walls) {
      const away = (eye.x - at[0]) * facing[0] + (eye.z - at[1]) * facing[1];
      group.visible = twin.visible = away > this.look.hideWithin;
    }
  }

  // The tubes under the ceiling, as [x, z] of both ends.
  honeycomb() {
    const { side, across, along } = this.look.tubes, seen = new Set(), tubes = [], high = side * Math.sqrt(3);
    for (let i = 0; i < across; i++) for (let k = 0; k < along; k++) {
      const x = (i - (across - 1) / 2) * side * 1.5, z = (k - (along - 1) / 2 + (i % 2 ? 0.5 : 0)) * high - (across > 1 ? high / 4 : 0);
      for (let n = 0; n < 6; n++) {
        const [a, b] = [n, n + 1].map(m => [x + side * Math.cos(m * Math.PI / 3), z + side * Math.sin(m * Math.PI / 3)]);
        const key = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2].map(v => Math.round(v * 50)).join();
        if (!seen.has(key)) { seen.add(key); tubes.push([a, b]); }
      }
    }
    return tubes;
  }
  // Flat strips along the tubes, facing down.
  strips(width, y) {
    const shape = new Shape();
    for (const [a, b] of this.tubes) {
      const dx = b[0] - a[0], dz = b[1] - a[1], size = Math.hypot(dx, dz), sx = -dz / size * width / 2, sz = dx / size * width / 2, ex = dx / size * width * 0.29, ez = dz / size * width * 0.29;
      shape.quad([[a[0] - ex + sx, y, a[1] - ez + sz], [b[0] + ex + sx, y, b[1] + ez + sz], [b[0] + ex - sx, y, b[1] + ez - sz], [a[0] - ex - sx, y, a[1] - ez - sz]], { normal: [0, -1, 0] });
    }
    return shape.geometry();
  }

  // What the paint reflects in here: the honeycomb, two long soft lights and a dark room around them.
  reflections(renderer) {
    const R = this.look, [w, l] = this.half, h = this.high, eye = 0.6, around = new THREE.Scene(), box = new Shape();
    const wall = tint(R.reflected.walls), floor = tint(R.reflected.floor), ceiling = tint(R.reflected.ceiling);
    const corner = [[-w, -l], [w, -l], [w, l], [-w, l]];
    for (let i = 0; i < 4; i++) { const a = corner[i], b = corner[(i + 1) % 4]; box.quad([[a[0], 0, a[1]], [b[0], 0, b[1]], [b[0], h, b[1]], [a[0], h, a[1]]], { color: wall }); }
    box.quad(corner.map(([x, z]) => [x, 0, z]), { color: floor }); box.quad(corner.map(([x, z]) => [x, h, z]), { color: ceiling });
    const add = (geometry, material) => { const mesh = new THREE.Mesh(geometry, material); mesh.position.y = -eye; around.add(mesh); };
    add(box.geometry(), new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.DoubleSide, fog: false }));
    const bright = (color, level) => new THREE.MeshBasicMaterial({ color: new THREE.Color(color).multiplyScalar(level), side: THREE.DoubleSide, fog: false });
    add(this.strips(R.tubes.width * 1.6, h - R.tubes.below), bright(R.tubes.color, R.tubes.bright));
    for (const { side, high: [from, to], long, soft, bright: level } of R.panels) {
      const panel = new Shape(), x = side * (w - 0.05), full = tint(R.tubes.color), rings = 6;
      const ring = k => {                                      // from the wall's own colour at the edge to full light, `soft` metres further in
        const t = k / rings, share = t * t * (3 - 2 * t), low = from + soft * t, high = to - soft * t, z = long / 2 - soft * t;
        return { at: [[x, low, -z], [x, low, z], [x, high, z], [x, high, -z]], color: wall.map((v, i) => v + (full[i] * level - v) * share) };
      };
      for (let k = 0; k < rings; k++) {
        const a = ring(k), b = ring(k + 1);
        for (let i = 0; i < 4; i++) { const j = (i + 1) % 4; panel.quad([a.at[i], a.at[j], b.at[j], b.at[i]], { color: [a.color, a.color, b.color, b.color] }); }
      }
      panel.quad(ring(rings).at, { color: ring(rings).color });
      add(panel.geometry(), new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.DoubleSide, fog: false }));
    }
    const generator = new THREE.PMREMGenerator(renderer), map = generator.fromScene(around, 0, 0.1, 100, { size: GAME.reflections.size }).texture;
    generator.dispose();
    around.traverse(thing => { if (thing.isMesh) { thing.geometry.dispose(); thing.material.dispose(); } });
    return map;
  }

  picture(canvas, options = {}) {
    const map = new THREE.CanvasTexture(canvas);
    map.colorSpace = THREE.SRGBColorSpace; map.anisotropy = GAME.quality.anisotropy;
    return new THREE.MeshBasicMaterial({ map, fog: false, ...options });
  }
  painted() { return this.plain || (this.plain = new THREE.MeshBasicMaterial({ vertexColors: true, fog: false })); }

  ceiling() {
    const [w, l] = this.half, h = this.high, T = this.look.tubes, group = new THREE.Group(), slab = new Shape();
    slab.quad([[-w, h, -l], [w, h, -l], [w, h, l], [-w, h, l]], { color: tint(this.look.ceiling) });
    const tubes = new THREE.MeshBasicMaterial({ color: T.color, toneMapped: false, fog: false });
    const [canvas, g] = makeCanvas(4, 64), soft = g.createLinearGradient(0, 0, 0, 64);
    for (let i = 0; i <= 8; i++) soft.addColorStop(i / 8, `rgba(255,255,255,${(0.5 - 0.5 * Math.cos(i / 4 * Math.PI)) ** 2.4})`);
    g.fillStyle = soft; g.fillRect(0, 0, 4, 64);
    const glow = this.picture(canvas, { transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: T.glowLevel, color: T.color });
    const halo = new THREE.Mesh(this.strips(T.glow, h - T.below / 2), glow);
    halo.renderOrder = 4;
    group.add(new THREE.Mesh(slab.geometry(), this.painted()), new THREE.Mesh(this.strips(T.width, h - T.below), tubes), halo);
    return group;
  }

  // Polished concrete with the lines of a parking bay. More of what is below it shows the flatter one looks over it.
  floor(renderer) {
    const F = this.look.floor, [w, l] = this.half, size = F.pixels, [canvas, g] = makeCanvas(size, Math.round(size * l / w)), per = size / (w * 2), rand = randomFrom(11);
    const noise = makeNoise(5), cell = 4, [grain, c] = makeCanvas(canvas.width / cell, canvas.height / cell), dots = c.createImageData(grain.width, grain.height);
    for (let i = 0; i < dots.data.length; i += 4) {
      const x = i / 4 % grain.width, y = Math.floor(i / 4 / grain.width), v = noise.fbm(x / 34, y / 34, 4);
      dots.data.set([255, 255, 255, 0], i);
      dots.data[i + 3] = clamp((v - 0.35) * 90, 0, 40);
    }
    c.putImageData(dots, 0, 0);
    g.fillStyle = F.color; g.fillRect(0, 0, canvas.width, canvas.height);
    g.drawImage(grain, 0, 0, canvas.width, canvas.height);
    for (let i = 0; i < size * 5; i++) { g.fillStyle = `rgba(${rand() < 0.5 ? '0,0,0' : '255,255,255'},${F.speck * 2 * rand()})`; g.fillRect(rand() * canvas.width, rand() * canvas.height, rand.range(1, 2.4), rand.range(1, 2.4)); }
    // from metres to pixels; the picture's top is the far end of the room
    const at = (x, z) => [(x + w) * per, (l - z) * per], bar = (x0, z0, x1, z1) => { const a = at(x0, z1), b = at(x1, z0); g.fillRect(a[0], a[1], b[0] - a[0], b[1] - a[1]); };
    const [bw, bl] = F.bay, k = F.lineWide;
    g.fillStyle = F.line;
    for (const way of [-1, 1]) bar(way * bw / 2 - k / 2, -bl / 2, way * bw / 2 + k / 2, bl / 2);
    bar(-bw / 2, bl / 2 - k, bw / 2, bl / 2);
    g.save(); g.fillStyle = F.stripe;
    for (const way of [-1, 1]) for (let i = 0; i < 7; i++) {                 // a hatched strip beside the bay
      const z = -bl / 2 + 0.2 + i * 0.78, x = way * (bw / 2 + 0.16), p = [at(x, z), at(x + way * 0.42, z + 0.3), at(x + way * 0.42, z + 0.52), at(x, z + 0.22)];
      g.beginPath(); p.forEach(([a, b], n) => (n ? g.lineTo(a, b) : g.moveTo(a, b))); g.fill();
    }
    g.restore();
    g.globalAlpha = 0.5; g.drawImage(grain, 0, 0, canvas.width, canvas.height); g.globalAlpha = 1;      // the lines are worn as well
    // brightest under the tubes
    const pool = g.createRadialGradient(0, 0, 0, 0, 0, 1);
    pool.addColorStop(0, 'rgba(0,0,0,0)'); pool.addColorStop(0.45, 'rgba(0,0,0,0.08)'); pool.addColorStop(1, `rgba(0,0,0,${1 - F.edge})`);
    g.save(); g.translate(canvas.width / 2, canvas.height / 2); g.scale(canvas.width * 0.66, canvas.height * 0.6); g.fillStyle = pool; g.fillRect(-2, -2, 4, 4); g.restore();

    const material = extend(this.picture(canvas, { transparent: true, fog: true }), 'room-floor', {
      fragment: [['#include <map_fragment>', `diffuseColor.a = mix( ${glslNumber(F.flat)}, ${glslNumber(F.above)}, pow( abs( normalize( vAirRay ).y ), ${glslNumber(F.falloff)} ) );`]],
    });
    const plane = new THREE.Mesh(new THREE.PlaneGeometry(w * 2, l * 2).rotateX(-Math.PI / 2).rotateY(Math.PI), material);
    // the picture was drawn with the far end up and the car's left on the right: turn it to fit
    const uv = plane.geometry.attributes.uv, position = plane.geometry.attributes.position;
    for (let i = 0; i < uv.count; i++) uv.setXY(i, (position.getX(i) + w) / (w * 2), (position.getZ(i) + l) / (l * 2));
    // and more floor around the room, for a camera that stands outside it
    const apron = new Shape(), far = 30, dark = shaded(tint(F.color), F.edge * 0.5);
    for (const [x0, z0, x1, z1] of [[-far, -far, far, -l], [-far, l, far, far], [-far, -l, -w, l], [w, -l, far, l]]) apron.quad([[x0, 0, z1], [x1, 0, z1], [x1, 0, z0], [x0, 0, z0]], { color: dark });
    const group = new THREE.Group();
    plane.renderOrder = 5;
    group.add(plane, new THREE.Mesh(apron.geometry(), this.painted()));
    return group;
  }

  // The soft shadow where the car stands, darkest in the middle.
  under() {
    const { dark } = this.look.under, size = 64, [canvas, g] = makeCanvas(size, size), dots = g.createImageData(size, size);
    for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) {
      const a = Math.abs((x + 0.5) / size * 2 - 1), b = Math.abs((y + 0.5) / size * 2 - 1), out = 1 - (a ** 5 + b ** 7) ** (1 / 5);
      dots.data[(y * size + x) * 4 + 3] = 255 * dark * smoothstep(0, 0.62, out);
    }
    g.putImageData(dots, 0, 0);
    const mesh = new THREE.Mesh(new THREE.PlaneGeometry(2, 2).rotateX(-Math.PI / 2), this.picture(canvas, { transparent: true, depthWrite: false }));
    mesh.position.y = 0.004; mesh.renderOrder = 6;
    return mesh;
  }

  // One wall, painted: blocks, dark below and light above a red stripe. `more` may paint on it, in metres from its left end and from the floor.
  wall(long, more) {
    const W = this.look.walls, high = this.high, wide = W.pixels, per = wide / long, [canvas, g] = makeCanvas(wide, Math.round(high * per)), up = y => (high - y) * per;
    const rand = randomFrom(Math.round(long * 100)), rect = (x, y, w, h) => g.fillRect(x * per, up(y + h), w * per, h * per);
    g.fillStyle = W.upper; g.fillRect(0, 0, canvas.width, canvas.height);
    g.fillStyle = W.lower; rect(0, 0, long, W.stripeAt);
    const [bw, bh] = W.block;
    for (let row = 0; row * bh < high; row++) for (let x = row % 2 ? -bw / 2 : 0; x < long; x += bw) { g.fillStyle = `rgba(${rand() < 0.5 ? '0,0,0' : '255,255,255'},${rand() * 0.035})`; rect(x, row * bh, bw, bh); }
    g.strokeStyle = `rgba(0,0,0,${W.joint})`; g.lineWidth = Math.max(1, per * 0.008); g.beginPath();
    for (let row = 0; row * bh < high; row++) { g.moveTo(0, up(row * bh)); g.lineTo(canvas.width, up(row * bh)); for (let x = row % 2 ? bw / 2 : bw; x < long; x += bw) { g.moveTo(x * per, up(row * bh)); g.lineTo(x * per, up((row + 1) * bh)); } }
    g.stroke();
    g.fillStyle = W.stripe; rect(0, W.stripeAt, long, W.stripeWide);
    if (more) more(g, rect, per, up);
    // the tubes light the upper middle most; it gets darker towards the floor and the corners
    const down = g.createLinearGradient(0, 0, 0, canvas.height);
    down.addColorStop(0, `rgba(0,0,0,${W.dimHigh * 0.7})`); down.addColorStop(0.3, `rgba(0,0,0,${W.dimHigh * 0.45})`); down.addColorStop(1, `rgba(0,0,0,${W.dimLow + 0.25})`);
    g.fillStyle = down; g.fillRect(0, 0, canvas.width, canvas.height);
    const across = g.createLinearGradient(0, 0, canvas.width, 0);
    across.addColorStop(0, `rgba(0,0,0,${W.dimLow})`); across.addColorStop(0.3, 'rgba(0,0,0,0)'); across.addColorStop(0.7, 'rgba(0,0,0,0)'); across.addColorStop(1, `rgba(0,0,0,${W.dimLow})`);
    g.fillStyle = across; g.fillRect(0, 0, canvas.width, canvas.height);
    return new THREE.Mesh(new THREE.PlaneGeometry(long, high).translate(0, high / 2, 0), this.picture(canvas));
  }

  // A box with the light painted on: brightest on top.
  block(shape, [x0, y0, z0], [x1, y1, z1], color) {
    const c = tint(color), faces = [
      [[[x0, y1, z1], [x1, y1, z1], [x1, y1, z0], [x0, y1, z0]], 1], [[[x0, y0, z0], [x1, y0, z0], [x1, y0, z1], [x0, y0, z1]], 0.12],
      [[[x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]], 0.5], [[[x1, y0, z0], [x0, y0, z0], [x0, y1, z0], [x1, y1, z0]], 0.5],
      [[[x1, y0, z1], [x1, y0, z0], [x1, y1, z0], [x1, y1, z1]], 0.62], [[[x0, y0, z0], [x0, y0, z1], [x0, y1, z1], [x0, y1, z0]], 0.62]];
    for (const [corners, light] of faces) shape.quad(corners, { color: corners.map(p => shaded(c, light * lerp(0.45, 1, clamp((p[1] - y0) / Math.max(y1 - y0, 0.4), 0, 1)))) });
  }

  // On the car's right: wheels on display over a bench, and a tool chest.
  rightWall() {
    const R = this.look, x = -this.half[0], group = new THREE.Group(), wall = this.wall(this.half[1] * 2), shape = new Shape();
    wall.rotation.y = Math.PI / 2; wall.position.x = x; group.add(wall);
    const B = R.bench, C = R.chest, [z0, z1] = [B.from, B.to];
    this.block(shape, [x + 0.02, B.high - 0.06, z0], [x + B.deep, B.high, z1], B.top);
    for (const z of [z0 + 0.04, (z0 + z1) / 2, z1 - 0.12]) this.block(shape, [x + 0.06, 0, z], [x + B.deep - 0.06, B.high - 0.06, z + 0.08], B.frame);
    this.block(shape, [x + 0.06, 0.2, z0 + 0.04], [x + B.deep - 0.06, 0.25, z1 - 0.04], B.frame);
    for (const [z, w, h, d, color] of [[z0 + 0.25, 0.34, 0.2, 0.24, '#a8a69e'], [z0 + 0.75, 0.16, 0.26, 0.16, '#c9151e'], [z0 + 0.98, 0.14, 0.24, 0.14, '#26569c'], [z1 - 0.55, 0.3, 0.12, 0.34, '#3b3e44'], [z0 + 0.5, 0.42, 0.3, 0.4, '#54575c']])
      this.block(shape, [x + 0.12, h === 0.3 ? 0.25 : B.high, z], [x + 0.12 + d, (h === 0.3 ? 0.25 : B.high) + h, z + w], color);
    const a = C.at, front = x + 0.03 + C.deep;
    this.block(shape, [x + 0.03, 0.1, a], [front, C.high, a + C.wide], C.color);
    for (const z of [a + 0.06, a + C.wide - 0.16]) this.block(shape, [front - 0.2, 0, z], [front - 0.1, 0.1, z + 0.1], '#101113');
    for (let i = 0; i < C.drawers; i++) {
      const y = 0.16 + i * (C.high - 0.22) / C.drawers, h = (C.high - 0.22) / C.drawers - 0.02;
      this.block(shape, [front, y, a + 0.03], [front + 0.012, y + h, a + C.wide - 0.03], C.color);
      this.block(shape, [front + 0.012, y + h - 0.035, a + 0.08], [front + 0.03, y + h - 0.012, a + C.wide - 0.08], C.handle);
    }
    group.add(new THREE.Mesh(shape.geometry(), this.painted()));

    // the garage's own wheels, each in another colour
    const W = R.wheels, model = readModel('garage'), pegs = new Shape();
    W.show.split(' ').forEach((pair, i) => {
      const [design, color] = pair.split(':'), { rim } = GARAGE.places.wheels.options[design], look = carMaterials({ ...GARAGE.materials, rim: { ...GARAGE.materials.rim, ...GARAGE.places.rims.options[color] } }, this.place.reflections, { value: 1 });
      const wheel = new THREE.Group(), z = W.from + i * W.apart;
      for (const { material, geometry } of model.meshes[model.nodes[rim].mesh]) wheel.add(new THREE.Mesh(geometry, look[material]));
      for (const mesh of wheel.children) mesh.receiveShadow = false;
      wheel.scale.setScalar(W.scale); wheel.position.set(x + 0.17, W.high, z);
      group.add(wheel);
      pegs.bar([[x, W.high, z, 0.025], [x + 0.2, W.high, z, 0.025]], 8, { color: shaded(tint('#c9ccd0'), 0.5) });
    });
    group.add(new THREE.Mesh(pegs.geometry(), this.painted()));
    return { group, at: [x, 0], facing: [1, 0] };
  }

  // On its left: racks of tyres.
  leftWall() {
    const T = this.look.tyres, x = this.half[0], group = new THREE.Group(), wall = this.wall(this.half[1] * 2), shape = new Shape();
    wall.rotation.y = -Math.PI / 2; wall.position.x = x; group.add(wall);
    const c = tint(T.color), to = T.from + (T.count - 1) * T.apart, mid = x - T.radius - 0.08, n = 22;
    for (const y of T.levels) {
      for (let i = 0; i < T.count; i++) {
        const z = T.from + i * T.apart, r = T.radius - T.thick, ring = [];
        for (let k = 0; k <= n; k++) { const a = k / n * TAU; ring.push([mid + Math.cos(a) * r, y + Math.sin(a) * r, z, T.thick]); }
        shape.bar(ring, 9, { color: ring.map(p => shaded(c, lerp(0.3, 1.9, clamp((p[1] - y) / r * 0.5 + 0.5, 0, 1)))) });
      }
      for (const dx of [-0.17, 0.17]) shape.bar([[mid + dx, y - T.radius + 0.03, T.from - 0.3, 0.02], [mid + dx, y - T.radius + 0.03, to + 0.3, 0.02]], 6, { color: shaded(tint(T.rack), 0.7) });
    }
    const top = T.levels[T.levels.length - 1] + 0.1;
    for (const z of [T.from - 0.28, (T.from + to) / 2, to + 0.28]) for (const dx of [-0.2, 0.2]) this.block(shape, [mid + dx - 0.02, 0, z - 0.02], [mid + dx + 0.02, top, z + 0.02], T.rack);
    group.add(new THREE.Mesh(shape.geometry(), this.painted()));
    return { group, at: [x, 0], facing: [-1, 0] };
  }

  // Behind the car: the roller door.
  backWall() {
    const D = this.look.door, long = this.half[0] * 2, z = -this.half[1], group = new THREE.Group();
    const wall = this.wall(long, (g, rect, per, up) => {
      const left = (long - D.wide) / 2;
      g.fillStyle = '#15161a'; rect(left - 0.16, 0, D.wide + 0.32, D.high + 0.2);
      g.fillStyle = D.color; rect(left, 0, D.wide, D.high);
      for (let y = 0; y < D.high; y += D.slat) {
        const fade = g.createLinearGradient(0, up(y + D.slat), 0, up(y));
        fade.addColorStop(0, 'rgba(255,255,255,0.16)'); fade.addColorStop(0.4, 'rgba(255,255,255,0.02)'); fade.addColorStop(0.86, 'rgba(0,0,0,0.22)'); fade.addColorStop(1, 'rgba(0,0,0,0.6)');
        g.fillStyle = fade; rect(left, y, D.wide, D.slat);
      }
      g.fillStyle = '#101114'; rect(left, 0, D.wide, 0.09); rect(long / 2 - 0.16, 0.34, 0.32, 0.05);
    });
    wall.position.z = z; group.add(wall);
    return { group, at: [0, z], facing: [0, 1] };
  }

  // In front of it: a sign that glows.
  frontWall() {
    const S = this.look.sign, long = this.half[0] * 2, z = this.half[1], group = new THREE.Group();
    const wall = this.wall(long, (g, rect, per, up) => {
      g.save(); g.textAlign = 'center'; g.textBaseline = 'middle'; g.font = `700 ${S.high * per}px ${DIAL_FONT}`; g.lineJoin = 'round';
      g.shadowColor = S.color; g.strokeStyle = S.color;
      for (const [blur, line] of [[0.5, 0.05], [0.22, 0.045], [0.08, 0.035]]) { g.shadowBlur = blur * per; g.lineWidth = line * per; g.strokeText(S.text, long / 2 * per, up(S.at)); }
      g.shadowBlur = 0; g.strokeStyle = S.core; g.lineWidth = 0.014 * per; g.strokeText(S.text, long / 2 * per, up(S.at));
      g.restore();
    });
    wall.rotation.y = Math.PI; wall.position.z = z; group.add(wall);
    return { group, at: [0, z], facing: [0, -1] };
  }
}
