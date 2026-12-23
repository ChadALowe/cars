// Trees, bushes and roadside grass. Leaves are drawn on canvas; crowns are clusters of leaf cards shaded as if round.
const LEAF_CELLS = { a: [0, 0], b: [1, 0], spruce: [0, 1], bark: [1, 1] };       // column, row in the leaf texture

function leafTexture() {
  const T = GAME.trees, half = T.pixels / 2, [canvas, g] = makeCanvas(T.pixels, T.pixels), rand = randomFrom(T.seed);
  const leaf = (x, y, long, way, light) => {
    const [r, gr, b] = rgb(T.leafColor).map(v => clamp(Math.round(v * light), 0, 255));
    g.save(); g.translate(x, y); g.rotate(way);
    g.fillStyle = `rgb(${r},${gr},${b})`;
    g.beginPath(); g.moveTo(-long / 2, 0); g.quadraticCurveTo(-long * 0.1, -long * 0.42, long / 2, 0); g.quadraticCurveTo(-long * 0.1, long * 0.42, -long / 2, 0); g.fill();
    g.restore();
  };
  for (const cell of ['a', 'b']) {
    const cx = LEAF_CELLS[cell][0] * half + half / 2, cy = half / 2, lobes = Array.from({ length: 7 }, () => rand.range(0.72, 1));
    for (let i = 0; i < T.leaves; i++) {
      const depth = i / T.leaves, way = rand() * TAU, lobe = way / TAU * 7, k = Math.floor(lobe), edge = lerp(lobes[k % 7], lobes[(k + 1) % 7], smoothstep(0, 1, lobe - k));
      const r = Math.sqrt(rand()) * half * 0.455 * edge, x = cx + Math.cos(way) * r, y = cy + Math.sin(way) * r;
      const light = lerp(0.42, 1.12, depth) * lerp(1.1, 0.84, (y - cy) / half + 0.5) * rand.range(0.86, 1.14);
      leaf(x, y, rand.range(0.045, 0.08) * half, rand() * TAU, light);
    }
  }
  // a spruce bough: a stem along the middle with side shoots full of needles
  g.save(); g.translate(0, half); g.lineCap = 'round';
  for (let i = 0; i < 86; i++) {
    const t = i / 85, x = lerp(0.02, 0.9, t) * half, side = i % 2 ? 1 : -1, long = half * 0.46 * (1 - t) ** 0.7 * rand.range(0.75, 1) + half * 0.03, way = side * rand.range(0.75, 1.05);
    for (let k = 0; k < 40; k++) {
      const u = k / 39, px = x + Math.cos(way) * long * u, py = half / 2 + Math.sin(way) * long * u, spread = rand.range(-1, 1) * 1.2, tone = lerp(0.5, 1.2, u) * rand.range(0.75, 1.2);
      const [r, gr, b] = rgb(T.needleColor).map(v => clamp(Math.round(v * tone), 0, 255));
      g.strokeStyle = `rgb(${r},${gr},${b})`; g.lineWidth = half / 230;
      g.beginPath(); g.moveTo(px, py); g.lineTo(px + Math.cos(way + spread) * half * 0.035, py + Math.sin(way + spread) * half * 0.035); g.stroke();
    }
  }
  g.restore();
  const [r, gr, b] = rgb(T.barkColor);
  g.fillStyle = T.barkColor; g.fillRect(half, half, half, half);
  for (let i = 0; i < 1500; i++) {
    const tone = rand.range(0.5, 1.4), x = half + rand() * half, y = half + rand() * half;
    g.strokeStyle = `rgba(${r * tone | 0},${gr * tone | 0},${b * tone | 0},0.5)`; g.lineWidth = rand.range(1, 4) * half / 512;
    g.beginPath(); g.moveTo(x, y); g.lineTo(clamp(x + rand.range(-5, 5), half, half * 2), Math.min(y + rand.range(10, 60) * half / 512, half * 2)); g.stroke();
  }
  return cutoutTexture(canvas, g, T.cutoff);
}

// Leaves would thin out in the distance as the texture shrinks. These smaller versions keep the same amount of leaf in each corner.
function cutoutTexture(canvas, g, cutoff) {
  const size = canvas.width, levels = [], cells = 2;
  let data = new Float32Array(g.getImageData(0, 0, size, size).data);
  const mean = (d, n) => {                                  // average leaf colour and coverage of each cell
    const out = [], c = n / cells;
    for (let cy = 0; cy < cells; cy++) for (let cx = 0; cx < cells; cx++) {
      const sum = [0, 0, 0, 0]; let solid = 0;
      for (let y = cy * c; y < (cy + 1) * c; y++) for (let x = cx * c; x < (cx + 1) * c; x++) {
        const k = (y * n + x) * 4, a = d[k + 3];
        for (let i = 0; i < 3; i++) sum[i] += d[k + i] * a;
        sum[3] += a; if (a >= cutoff * 255) solid++;
      }
      out.push({ color: sum.slice(0, 3).map(v => v / (sum[3] || 1)), solid: solid / (c * c) });
    }
    return out;
  };
  const wanted = mean(data, size);
  for (let i = 0; i < size * size; i++) if (data[i * 4 + 3] < 8) {
    const cell = Math.floor((i % size) / (size / cells)) + Math.floor(Math.floor(i / size) / (size / cells)) * cells;
    data.set(wanted[cell].color, i * 4);
  }
  for (let n = size; ; n /= 2) {
    const out = new Uint8ClampedArray(data.length);
    if (n >= cells) {
      const c = n / cells;
      for (let cy = 0; cy < cells; cy++) for (let cx = 0; cx < cells; cx++) {
        const alphas = [];
        for (let y = cy * c; y < (cy + 1) * c; y++) for (let x = cx * c; x < (cx + 1) * c; x++) alphas.push(data[(y * n + x) * 4 + 3]);
        alphas.sort((a, b) => b - a);
        const goal = wanted[cy * cells + cx].solid, edge = alphas[clamp(Math.floor(goal * alphas.length), 0, alphas.length - 1)];
        const gain = n === size || edge <= 0 ? 1 : clamp(cutoff * 255 / edge, 1, 6);
        for (let y = cy * c; y < (cy + 1) * c; y++) for (let x = cx * c; x < (cx + 1) * c; x++) {
          const k = (y * n + x) * 4;
          out[k] = data[k]; out[k + 1] = data[k + 1]; out[k + 2] = data[k + 2]; out[k + 3] = data[k + 3] * gain;
        }
      }
    } else out.set(data);
    levels.push({ data: new Uint8Array(out.buffer), width: n, height: n });
    if (n === 1) break;
    const m = n / 2, next = new Float32Array(m * m * 4);
    for (let y = 0; y < m; y++) for (let x = 0; x < m; x++) for (let k = 0; k < 4; k++) {
      const a = (y * 2 * n + x * 2) * 4 + k, b = a + n * 4;
      next[(y * m + x) * 4 + k] = (data[a] + data[a + 4] + data[b] + data[b + 4]) / 4;
    }
    data = next;
  }
  const texture = new THREE.DataTexture(levels[0].data, size, size);
  texture.mipmaps = levels;
  texture.generateMipmaps = false;
  texture.minFilter = THREE.LinearMipmapLinearFilter;
  texture.magFilter = THREE.LinearFilter;
  texture.anisotropy = 4;
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.needsUpdate = true;
  return texture;
}

const cellUv = (cell, inset = 0.02) => {
  const [c, r] = LEAF_CELLS[cell], a = inset / 2, x0 = c / 2 + a, x1 = (c + 1) / 2 - a, y0 = r / 2 + a, y1 = (r + 1) / 2 - a;
  return [[x0, y1], [x1, y1], [x1, y0], [x0, y0]];           // data textures count rows from the top
};

function broadleafTree(kind, rand, share) {
  const s = new Shape(), { height, crown, crownFrom, blobs, cards, card, trunk } = kind;
  const middle = [0, (height + crownFrom) / 2, 0], tall = (height - crownFrom) / 2, bark = cellUv('bark');
  const centres = Array.from({ length: blobs }, (_, i) => {
    const up = blobs === 1 ? 0 : lerp(-0.62, 0.72, i / (blobs - 1)), way = i * 2.4 + rand.range(-0.4, 0.4), out = Math.sqrt(1 - up * up) * rand.range(0.38, 0.62);
    return [Math.cos(way) * out * crown, middle[1] + up * tall * 0.72, Math.sin(way) * out * crown];
  });
  if (trunk > 0) {
    const lean = [rand.range(-0.2, 0.2), rand.range(-0.2, 0.2)], fork = lerp(crownFrom, middle[1], 0.5), wood = [0.8, 0.8, 0.8], dark = [0.4, 0.4, 0.4], uv = [bark[0][0], bark[0][1], bark[1][0], bark[2][1]];
    s.bar([[0, -0.6, 0, trunk * 1.5], [0, 0.35, 0, trunk * 1.05], [lean[0], fork, lean[1], trunk * 0.72], [lean[0] * 2, middle[1] + tall * 0.3, lean[1] * 2, trunk * 0.3]], 7, { color: [wood, wood, dark, dark], uv });
    if (share === 1) for (const c of centres.slice(0, 4)) s.bar([[lean[0], fork * 0.92, lean[1], trunk * 0.42], [c[0] * 0.8, c[1], c[2] * 0.8, trunk * 0.16]], 5, { color: [dark, dark], uv });
  }
  const perBlob = Math.max(2, Math.round(cards * share)), size = card / Math.sqrt(share);
  for (const c of centres) for (let i = 0; i < perBlob; i++) {
    const up = rand.range(-0.55, 1), way = rand() * TAU, flat = Math.sqrt(1 - up * up), out = [Math.cos(way) * flat, up, Math.sin(way) * flat];
    const reach = [crown * 0.36, tall * 0.4, crown * 0.36], p = out.map((v, k) => c[k] + v * reach[k]);
    // each card faces roughly outwards with a random tilt
    const face = new THREE.Vector3(out[0] + rand.range(-0.6, 0.6), out[1] * 0.6 + rand.range(-0.4, 0.4), out[2] + rand.range(-0.6, 0.6)).normalize();
    const a = new THREE.Vector3(0, 1, 0).cross(face).normalize(), b = face.clone().cross(a), roll = rand() * TAU, w = size * rand.range(0.4, 0.58);
    const u = a.clone().multiplyScalar(Math.cos(roll)).addScaledVector(b, Math.sin(roll)), v = face.clone().cross(u);
    const corners = [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([q, r]) => [p[0] + (u.x * q + v.x * r) * w, p[1] + (u.y * q + v.y * r) * w, p[2] + (u.z * q + v.z * r) * w]);
    const round = corners.map(k => new THREE.Vector3((k[0] - middle[0]) / crown, (k[1] - middle[1]) / tall + 0.25, (k[2] - middle[2]) / crown));
    s.quad(corners, {
      uv: cellUv(rand() < 0.5 ? 'a' : 'b'),
      normal: round.map(k => k.clone().normalize().toArray()),
      color: round.map(k => { const light = lerp(GAME.trees.inside, 1, clamp(k.length() * 0.55 + k.y * 0.42, 0, 1)); return [light, light, light]; }),
    });
  }
  return s.geometry();
}

function spruceTree(kind, rand, share) {
  const s = new Shape(), { height, crown, crownFrom, blobs: layers, cards, trunk } = kind, bark = cellUv('bark'), rows = Math.max(4, Math.round(layers * Math.sqrt(share))), each = Math.max(4, Math.round(cards * Math.sqrt(share)));
  s.bar([[0, -0.6, 0, trunk * 1.3], [0, height * 0.94, 0, trunk * 0.15]], 6, { color: [[0.6, 0.6, 0.6], [0.35, 0.35, 0.35]], uv: [bark[0][0], bark[0][1], bark[1][0], bark[2][1]] });
  for (let k = 0; k < rows; k++) {
    const t = k / (rows - 1), y = lerp(crownFrom + height * 0.06, height * 0.95, t), long = crown * (1 - t * 0.93) ** 0.85 * rand.range(0.92, 1.08), wide = long * 0.72 * TAU / each * 0.95, drop = long * lerp(0.5, 0.75, t);
    for (let i = 0; i < each; i++) {
      const way = (i + (k % 2) / 2) / each * TAU + rand.range(-0.14, 0.14), cos = Math.cos(way), sin = Math.sin(way), reach = long * rand.range(0.85, 1.1);
      const at = (r, w, h) => [cos * r - sin * w, h, sin * r + cos * w], uv = cellUv('spruce', 0.01), dark = GAME.trees.inside, tip = lerp(0.72, 1, t);
      const n = (r, h) => { const size = Math.hypot(r, h); return [cos * r / size, h / size, sin * r / size]; };
      s.quad([at(0, -wide / 2, y + drop * 0.18), at(reach, -wide / 2, y - drop), at(reach, wide / 2, y - drop), at(0, wide / 2, y + drop * 0.18)], {
        uv, normal: [n(0.4, 1), n(1, 0.55), n(1, 0.55), n(0.4, 1)], color: [[dark, dark, dark], [tip, tip, tip], [tip, tip, tip], [dark, dark, dark]],
      });
    }
  }
  return s.geometry();
}

const WIND_GLSL = (strength, height) => `
  #ifdef USE_INSTANCING
    vec2 gust = sin( clock * vec2( 1.1, 1.7 ) + instanceMatrix[ 3 ].xz * 0.13 + position.y * 0.35 );
    transformed.xz += gust * ${glslNumber(strength)} * position.y * position.y / ${glslNumber(height)};
  #endif`;

function plantMaterial(map, name, { sway, height, cutoff }) {
  return extend(new THREE.MeshLambertMaterial({ map, vertexColors: true, side: THREE.DoubleSide, alphaTest: cutoff || 0, alphaToCoverage: !!cutoff }), name, {
    defines: { SUN_SHADE: '1.0' }, uniforms: { clock },
    vertex: [['#include <common>', 'uniform float clock;'], ['#include <begin_vertex>', WIND_GLSL(sway, height)]],
    fragment: [
      ['#include <normal_fragment_begin>', 'normal = normalize( vNormal );'],          // both sides of a card are lit as the round crown
      ['#include <lights_fragment_begin>', `
        #if NUM_DIR_LIGHTS > 0
          float through = pow( saturate( dot( - geometryViewDir, directionalLights[ 0 ].direction ) ), 3.0 );
          reflectedLight.directDiffuse += diffuseColor.rgb * directionalLights[ 0 ].color * through * ${glslNumber(GAME.trees.glow)};
        #endif`],
    ],
  });
}

// Decide where everything grows. Returns [{ kind, x, y, z, size, turn, light, gap }].
function chooseTrees(land, track, keepClear) {
  const T = GAME.trees, rand = randomFrom(T.seed + 1), list = [], taken = new Map(), place = { i: 0, j: 0, t: 0, s: 0, side: 0, gap: 0 };
  const free = (x, z, room) => {
    const c = T.spacingCell, ci = Math.floor(x / c), cj = Math.floor(z / c);
    for (let j = cj - 2; j <= cj + 2; j++) for (let i = ci - 2; i <= ci + 2; i++) for (const o of taken.get(`${i},${j}`) || []) if (Math.hypot(o.x - x, o.z - z) < (o.room + room) / 2) return false;
    return true;
  };
  const add = (name, x, z, { size = 1, margin = T.fromRoad, crowd = 1, anywhere = false } = {}) => {
    const kind = T.kinds[name], gap = track.locate(x, z, place).gap, room = kind.room * size * crowd;
    if (gap < track.half + margin || (!anywhere && keepClear(x, z, kind.crown * size)) || !free(x, z, room)) return false;
    const tree = { name, x, z, y: land.heightAt(x, z) - 0.05, size, turn: rand() * TAU, light: rand.range(1 - T.vary, 1 + T.vary), warm: rand.range(-T.vary, T.vary), gap, room };
    const key = `${Math.floor(x / T.spacingCell)},${Math.floor(z / T.spacingCell)}`;
    if (!taken.has(key)) taken.set(key, []);
    taken.get(key).push(tree); list.push(tree);
    return true;
  };
  for (const row of T.avenues) {
    for (let s = row.from; s < row.to; s += row.every) for (const way of [-1, 1]) {
      const at = track.pose(s + rand.range(-0.6, 0.6), way * (track.half + row.beside));
      add(row.kind, at.x, at.z, { size: rand.range(0.92, 1.1), margin: row.beside - 1.5, crowd: 0.5 });
    }
  }
  for (const wood of T.woods) {
    const names = wood.mix.split(' ');
    for (let i = 0, tries = 0; i < wood.count && tries < wood.count * 12; tries++) {
      const way = rand() * TAU, r = wood.radius * Math.sqrt(rand()), x = wood.at[0] + Math.cos(way) * r, z = wood.at[1] + Math.sin(way) * r;
      if (add(rand.pick(names), x, z, { size: rand.range(0.72, 1.14) })) i++;
    }
  }
  for (const [x, z] of T.singles) add(rand.pick(T.singleKinds.split(' ')), x, z, { size: rand.range(0.9, 1.2) });
  for (const [x, z, size] of T.gardenTrees) add(rand.pick(T.gardenKinds.split(' ')), x, z, { size, crowd: 0.6, anywhere: true });
  for (let i = 0; i < T.bushes; i++) {
    const s = rand() * track.length, side = (rand() < 0.5 ? -1 : 1) * (track.half + rand.range(T.bushFrom, T.bushTo)), at = track.pose(s, side);
    add('bush', at.x, at.z, { size: rand.range(0.6, 1.5), margin: T.bushFrom - 1 });
  }
  return list;
}

// Turn the list into instanced meshes, one per kind and map square, with simpler shapes far from the road.
function growTrees(list, map) {
  const T = GAME.trees, group = new THREE.Group(), rand = randomFrom(T.seed + 2), shapes = {}, squares = new Map();
  for (const [name, kind] of Object.entries(T.kinds)) {
    const make = kind.shape === 'spruce' ? spruceTree : broadleafTree;
    shapes[name] = { near: Array.from({ length: T.variants }, () => make(kind, rand, 1)), far: [make(kind, rand, T.farShare)] };
  }
  const material = plantMaterial(map, 'tree', { sway: T.sway, height: T.swayHeight, cutoff: T.cutoff });
  for (const tree of list) {
    const far = tree.gap > T.farFrom, shape = far ? 0 : Math.floor(rand() * T.variants), key = [tree.name, far, shape, Math.floor(tree.x / T.square), Math.floor(tree.z / T.square)].join();
    if (!squares.has(key)) squares.set(key, { geometry: shapes[tree.name][far ? 'far' : 'near'][shape], trees: [], leaf: tint(T.kinds[tree.name].leaf) });
    squares.get(key).trees.push(tree);
  }
  const matrix = new THREE.Matrix4(), turn = new THREE.Quaternion(), up = new THREE.Vector3(0, 1, 0), color = new THREE.Color();
  for (const { geometry, trees, leaf } of squares.values()) {
    const mesh = new THREE.InstancedMesh(geometry, material, trees.length);
    trees.forEach((tree, i) => {
      matrix.compose(new THREE.Vector3(tree.x, tree.y, tree.z), turn.setFromAxisAngle(up, tree.turn), new THREE.Vector3(tree.size, tree.size, tree.size));
      mesh.setMatrixAt(i, matrix);
      mesh.setColorAt(i, color.setRGB(leaf[0] * tree.light * (1 + tree.warm), leaf[1] * tree.light, leaf[2] * tree.light * (1 - tree.warm)));
    });
    mesh.computeBoundingSphere();
    group.add(mesh);
  }
  return group;
}

// The outer edge of a set of points.
function outline(points) {
  const sorted = [...points].sort((a, b) => a[0] - b[0] || a[1] - b[1]), turn = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
  const half = list => { const out = []; for (const p of list) { while (out.length > 1 && turn(out[out.length - 2], out[out.length - 1], p) <= 0) out.pop(); out.push(p); } return out.slice(0, -1); };
  return [...half(sorted), ...half(sorted.reverse())];
}

// The shadows those trees throw, drawn flat on a map of the land. Also kept small in memory, to dim the car underneath.
// `blocks` are solid shapes: lists of [x, height, z] corners.
function drawShade(land, list, blocks) {
  const size = GAME.shade.pixels, [canvas, g] = makeCanvas(size, size), per = size / land.size, reach = Math.hypot(SUN.x, SUN.z) / SUN.y, way = Math.atan2(-SUN.z, -SUN.x);
  g.fillStyle = '#fff'; g.fillRect(0, 0, size, size);
  const [blob, b] = makeCanvas(64, 64), fade = b.createRadialGradient(32, 32, 0, 32, 32, 32);
  fade.addColorStop(0, 'rgba(0,0,0,0.92)'); fade.addColorStop(0.62, 'rgba(0,0,0,0.8)'); fade.addColorStop(1, 'rgba(0,0,0,0)');
  b.fillStyle = fade; b.fillRect(0, 0, 64, 64);
  for (const tree of list) {
    const kind = GAME.trees.kinds[tree.name], x = (tree.x - land.x0) * per, y = (tree.z - land.z0) * per;
    const middle = (kind.height + kind.crownFrom) / 2 * tree.size, tall = (kind.height - kind.crownFrom) / 2 * tree.size, round = kind.crown * tree.size;
    g.save(); g.translate(x, y); g.rotate(way);
    if (kind.trunk > 0) { g.fillStyle = 'rgba(0,0,0,0.6)'; g.fillRect(0, -kind.trunk * per, middle * reach * per, kind.trunk * 2 * per); }
    const long = Math.hypot(round, tall * reach);
    g.drawImage(blob, (middle * reach - long * 1.1) * per, -round * 1.1 * per, long * 2.2 * per, round * 2.2 * per);
    g.globalAlpha = 0.6; g.drawImage(blob, -round * 0.5 * per, -round * 0.5 * per, round * per, round * per);
    g.restore();
  }
  g.fillStyle = 'rgba(0,0,0,0.9)';
  for (const block of blocks) {
    const cast = block.map(([x, high, z]) => [(x - land.x0 - SUN.x / SUN.y * high) * per, (z - land.z0 - SUN.z / SUN.y * high) * per]);
    g.beginPath(); outline(cast).forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y))); g.fill();
  }
  const texture = new THREE.CanvasTexture(canvas);
  texture.flipY = false;
  texture.generateMipmaps = true;
  texture.minFilter = THREE.LinearMipmapLinearFilter;
  const small = GAME.shade.lookup, [, s] = makeCanvas(small, small);
  s.imageSmoothingQuality = 'high';
  s.drawImage(canvas, 0, 0, small, small);
  const data = s.getImageData(0, 0, small, small).data, open = new Uint8Array(small * small);
  for (let i = 0; i < open.length; i++) open[i] = data[i * 4];
  const sunAt = (x, z) => {
    const px = clamp((x - land.x0) / land.size * small - 0.5, 0, small - 1.001), pz = clamp((z - land.z0) / land.size * small - 0.5, 0, small - 1.001), i = Math.floor(px), j = Math.floor(pz), u = px - i, v = pz - j, k = j * small + i;
    return lerp(lerp(open[k], open[k + 1], u), lerp(open[k + small], open[k + small + 1], u), v) / 255;
  };
  return { texture, sunAt };
}

// Tufts of long grass, with a poppy or daisy here and there, along both edges of the road.
function growVerge(track, land, keepClear) {
  const V = GAME.verge, rand = randomFrom(V.seed), root = tint(V.root), tips = V.tips.split(' ').map(tint), group = new THREE.Group();
  const tuft = flower => {
    const s = new Shape();
    for (let i = 0; i < V.blades; i++) {
      const way = rand() * TAU, out = rand.range(0, 0.13), x = Math.cos(way) * out, z = Math.sin(way) * out, tall = rand.range(0.55, 1), lean = rand.range(0.1, 0.42), w = rand.range(0.018, 0.034), a = rand() * TAU;
      const cx = Math.cos(a) * w, cz = Math.sin(a) * w, tip = [x + Math.cos(way) * lean, tall, z + Math.sin(way) * lean];
      s.triangle([[x - cx, 0, z - cz], [x + cx, 0, z + cz], tip], { normal: [Math.cos(way) * 0.3, 0.95, Math.sin(way) * 0.3], color: [root, root, rand.pick(tips)] });
      if (flower && i < 3) {
        const r = 0.05, c = tint(flower), p = tip.map((v, k) => (k === 1 ? v * 0.95 : v));
        s.quad([[p[0] - r, p[1], p[2] - r], [p[0] - r, p[1] + 0.02, p[2] + r], [p[0] + r, p[1], p[2] + r], [p[0] + r, p[1] + 0.02, p[2] - r]], { normal: [0, 1, 0], color: c });
        s.quad([[p[0] - r, p[1] - r, p[2]], [p[0] + r, p[1] - r, p[2]], [p[0] + r, p[1] + r, p[2]], [p[0] - r, p[1] + r, p[2]]], { normal: [0, 1, 0], color: c });
      }
    }
    return s.geometry();
  };
  const kinds = [...Array.from({ length: V.variants }, () => tuft(null)), ...V.flowers.split(' ').map(tuft)];
  const material = plantMaterial(null, 'verge', { sway: V.sway, height: 1, cutoff: 0 });
  const matrix = new THREE.Matrix4(), turn = new THREE.Quaternion(), up = new THREE.Vector3(0, 1, 0), stretch = V.chunk, tiles = [];
  for (let from = 0; from < track.length; from += stretch) {
    const each = kinds.map(() => []);
    for (let i = 0; i < V.perMetre * stretch * 2; i++) {
      const side = (rand() < 0.5 ? -1 : 1) * (track.half + V.from + rand() ** 1.6 * V.wide), at = track.pose(from + rand() * stretch, side);
      if (keepClear(at.x, at.z, 0.5)) continue;
      const y = Math.max(at.y, land.heightAt(at.x, at.z)) - 0.04, tall = rand.range(...V.height) * lerp(0.7, 1.15, (Math.abs(side) - track.half) / (V.from + V.wide));
      const kind = rand() < V.flowerShare ? V.variants + Math.floor(rand() * (kinds.length - V.variants)) : Math.floor(rand() * V.variants);
      each[kind].push(matrix.compose(new THREE.Vector3(at.x, y, at.z), turn.setFromAxisAngle(up, rand() * TAU), new THREE.Vector3(tall * 1.3, tall, tall * 1.3)).clone());
    }
    const middle = track.pose(from + stretch / 2), tile = new THREE.Group();
    each.forEach((list, k) => {
      if (!list.length) return;
      const mesh = new THREE.InstancedMesh(kinds[k], material, list.length);
      list.forEach((m, i) => mesh.setMatrixAt(i, m));
      mesh.computeBoundingSphere();
      tile.add(mesh);
    });
    tiles.push({ tile, x: middle.x, z: middle.z });
    group.add(tile);
  }
  // only the tufts close by are worth drawing
  const update = eye => { for (const t of tiles) t.tile.visible = Math.hypot(t.x - eye.x, t.z - eye.z) < V.seenFrom + stretch / 2; };
  return { group, update };
}
