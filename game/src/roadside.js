// Things beside the road: rails, bend markers, the start gantry, and loose objects that can be knocked about.

// Fixed obstacles, filed by map square so only the ones near the car are checked. All are round-ended bars; a tree is a short one.
class Solids {
  constructor() { this.cell = GAME.solids.cell; this.squares = new Map(); }
  add(ax, az, bx, bz, r, kind) {
    const bar = { ax, az, bx, bz, r, kind }, c = this.cell, reach = r + GAME.solids.reach;
    for (let j = Math.floor((Math.min(az, bz) - reach) / c); j <= Math.floor((Math.max(az, bz) + reach) / c); j++) {
      for (let i = Math.floor((Math.min(ax, bx) - reach) / c); i <= Math.floor((Math.max(ax, bx) + reach) / c); i++) {
        const key = i * 4096 + j;
        if (!this.squares.has(key)) this.squares.set(key, []);
        this.squares.get(key).push(bar);
      }
    }
  }
  round(x, z, r, kind) { this.add(x, z, x, z, r, kind); }
  wall(a, b, r = GAME.solids.wall, kind = 'wall') { this.add(a[0], a[2], b[0], b[2], r, kind); }
  near(x, z) { return this.squares.get(Math.floor(x / this.cell) * 4096 + Math.floor(z / this.cell)) || NOTHING; }
}
const NOTHING = [];

// Cones, marker posts, signs and hay bales: they stand until hit, then slide, tip over and come to rest.
class Loose {
  constructor(land) {
    this.land = land; this.items = []; this.group = new THREE.Group(); this.sets = [];
    this.matrix = new THREE.Matrix4(); this.turn = new THREE.Quaternion(); this.tip = new THREE.Quaternion(); this.axis = new THREE.Vector3();
    this.point = new THREE.Vector3(); this.size = new THREE.Vector3(1, 1, 1); this.ground = { h: 0, nx: 0, ny: 1, nz: 0, kind: 0 };
  }
  add(name, geometry, material, places) {
    const kind = GAME.loose[name], mesh = new THREE.InstancedMesh(geometry, material, places.length);
    mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    mesh.castShadow = kind.shadow === 1;
    places.forEach(({ x, z, y, turn = 0 }, i) => {
      const item = { name, kind, mesh, i, home: { x, y, z, turn }, x, y, z, turn, vx: 0, vy: 0, vz: 0, spin: 0, tip: 0, tipSpeed: 0, tipWay: 0, moving: false, moved: false };
      this.items.push(item); this.show(item);
    });
    mesh.computeBoundingSphere();
    mesh.frustumCulled = false;
    this.group.add(mesh);
  }
  show(item) {
    this.turn.setFromAxisAngle(this.axis.set(0, 1, 0), item.turn);
    if (item.tip) this.turn.premultiply(this.tip.setFromAxisAngle(this.axis.set(Math.cos(item.tipWay), 0, -Math.sin(item.tipWay)), item.tip));
    item.mesh.setMatrixAt(item.i, this.matrix.compose(this.point.set(item.x, item.y + Math.sin(Math.min(item.tip, Math.PI / 2)) * item.kind.lie, item.z), this.turn, this.size));
    item.mesh.instanceMatrix.needsUpdate = true;
  }
  reset() { for (const item of this.items) if (item.moved) { Object.assign(item, item.home, { vx: 0, vy: 0, vz: 0, spin: 0, tip: 0, tipSpeed: 0, moving: false, moved: false }); this.show(item); } }

  // Knock whatever the car has driven into. Calls onHit(item, speed) for sound.
  collide(car, hit, onHit) {
    const [px, , pz] = car.pos, L = GAME.loose.knocked;
    for (const item of this.items) {
      if (Math.abs(item.x - px) > 4 || Math.abs(item.z - pz) > 4) continue;
      const kind = item.kind;
      if (item.tip > L.flatFrom && kind.flat) continue;               // lying flat: the car rolls over it
      if (!car.touches(item.x, item.z, item.x, item.z, kind.radius, hit)) continue;
      const speed = car.knock(hit.x, hit.z, hit.nx, hit.nz, hit.deep, { bounce: L.carBounce, rub: L.carRub, mass: kind.mass, vx: item.vx, vz: item.vz });
      const share = car.mass / (car.mass + kind.mass);
      item.x -= hit.nx * hit.deep * share; item.z -= hit.nz * hit.deep * share;
      if (speed <= 0) continue;
      const kick = speed * share * L.kick;
      item.vx -= hit.nx * kick; item.vz -= hit.nz * kick; item.vy = Math.min(speed * kind.hop, L.hopMost);
      item.spin = (Math.random() - 0.5) * speed * kind.twist; item.tipWay = Math.atan2(item.vx, item.vz);
      item.tipSpeed = kind.tips ? L.tipLeast + speed * L.tipPerSpeed : 0;
      item.moving = item.moved = true;
      onHit(item, speed);
    }
  }
  update(dt) {
    const L = GAME.loose.knocked;
    for (const item of this.items) {
      if (!item.moving) continue;
      const kind = item.kind, g = this.land.at(item.x + item.vx * dt, item.z + item.vz * dt, this.ground);
      item.x += item.vx * dt; item.z += item.vz * dt; item.vy -= GRAVITY * dt; item.y += item.vy * dt;
      if (item.y <= g.h) {
        item.y = g.h;
        if (item.vy < -L.bounceFrom) { item.vy *= -L.bounce; } else item.vy = 0;
        const slow = Math.max(0, 1 - kind.rub * GRAVITY * dt / Math.max(0.05, Math.hypot(item.vx, item.vz)));
        item.vx *= slow; item.vz *= slow; item.spin *= Math.exp(-L.spinFade * dt);
      }
      item.turn += item.spin * dt;
      if (kind.tips) { item.tip = Math.min(Math.PI / 2, item.tip + item.tipSpeed * dt); }
      if (Math.hypot(item.vx, item.vz) < L.restBelow && item.y <= g.h + 0.01 && (!kind.tips || item.tip >= Math.PI / 2)) item.moving = false;
      this.show(item);
    }
  }
}

function markerPost() {                                       // German roadside post: white, black band, reflector
  const s = new Shape(), P = GAME.posts, white = tint(P.white), black = tint(P.black), w = P.wide, d = P.deep, h = P.high, [from, to] = P.band, [low, top] = P.reflectorAt;
  s.box(0, 0, -P.buried, h * from, w, d, 0, { color: white, top: false });
  s.box(0, 0, h * from, h * to, w, d, 0, { color: black, top: false });
  s.box(0, 0, h * to, h, w * P.capWide, d * P.capWide, 0, { color: white });
  for (const way of [1, -1]) s.box(0, way * d / 2, h * low, h * top, w * P.reflectorWide, P.reflectorThick, 0, { color: tint(P.reflector) });
  return s.geometry();
}

function roadCone() {
  const s = new Shape(), C = GAME.cone, orange = tint(C.color), white = tint(C.band), h = C.high, r = C.radius;
  s.box(0, 0, 0, C.footHigh, r * C.footWide, r * C.footWide, 0, { color: shaded(orange, 0.7) });
  const at = t => lerp(r, r * C.tip, t), [a, b, c, d] = C.bands;
  const ring = (a, b, color) => s.bar([[0, a * h, 0, at(a)], [0, b * h, 0, at(b)]], 12, { color });
  ring(C.footHigh / h, a, orange); ring(a, b, white); ring(b, c, orange); ring(c, d, white);
  s.bar([[0, d * h, 0, at(d)], [0, h, 0, at(1)]], 12, { color: orange, capped: true });
  return s.geometry();
}

function hayBale() {
  const s = new Shape(), B = GAME.bale, straw = tint(B.color), r = B.radius, w = B.wide / 2;
  s.bar([[-w, r * 0.96, 0, r], [w, r * 0.96, 0, r]], 20, { color: straw, uv: [0, 0, 6, 1], capped: true });
  return s.geometry();
}

function strawTexture() {
  const size = 256, [canvas, g] = makeCanvas(size, size), rand = randomFrom(12);
  g.fillStyle = '#b8b8b8'; g.fillRect(0, 0, size, size);
  for (let i = 0; i < 2600; i++) {
    const tone = Math.round(rand.range(90, 255)), x = rand() * size, y = rand() * size, way = rand.range(-0.5, 0.5);
    g.strokeStyle = `rgba(${tone},${tone},${tone},0.55)`; g.lineWidth = rand.range(0.7, 1.8);
    g.beginPath(); g.moveTo(x, y); g.lineTo(x + Math.sin(way) * 26, y + Math.cos(way) * 26); g.stroke();
  }
  return tilingTexture(canvas, { color: true });
}

// A painted sign. The strip under the picture stays white, for the legs and the back.
const SIGN_STRIP = 16, SIGN_FONT = '"DIN Alternate", Bahnschrift, "Arial Narrow", Arial, sans-serif';
function signTexture(draw, width, height) {
  const [canvas, g] = makeCanvas(width, height + SIGN_STRIP);
  g.fillStyle = '#fff'; g.fillRect(0, 0, width, height + SIGN_STRIP);
  draw(g, width, height);
  g.fillStyle = '#fff'; g.fillRect(0, height + 2, width, SIGN_STRIP);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = GAME.quality.anisotropy;
  return { texture, bottom: SIGN_STRIP / (height + SIGN_STRIP) };
}

const chevrons = way => (g, w, h) => {
  g.fillStyle = '#f4f3ef'; g.fillRect(0, 0, w, h);
  g.fillStyle = '#c4161c';
  for (let k = -1; k < 3; k++) {
    const x = (k + 0.15) * w / 2, t = w / 4.4, tip = way * w * 0.2;
    g.beginPath(); g.moveTo(x, 0); g.lineTo(x + t, 0); g.lineTo(x + t + tip, h / 2); g.lineTo(x + t, h); g.lineTo(x, h); g.lineTo(x + tip, h / 2); g.fill();
  }
  g.strokeStyle = '#c4161c'; g.lineWidth = 6; g.strokeRect(3, 3, w - 6, h - 6);
};

// A flat board on two legs, facing +z.
function board(wide, high, foot, bottom, back) {
  const s = new Shape(), w = wide / 2, grey = tint(back), top = foot + high, plain = [0.5, bottom * 0.3];
  s.quad([[-w, foot, 0.03], [w, foot, 0.03], [w, top, 0.03], [-w, top, 0.03]], { uv: [[0, bottom], [1, bottom], [1, 1], [0, 1]] });
  s.quad([[w, foot, 0], [-w, foot, 0], [-w, top, 0], [w, top, 0]], { uv: [plain, plain, plain, plain], color: grey });
  for (const side of [-0.6, 0.6]) s.bar([[side * w, -0.4, -0.03, 0.03], [side * w, top - 0.04, -0.03, 0.03]], 6, { color: grey, uv: [...plain, ...plain] });
  return s.geometry();
}

function buildRoadside(track, land, solids, loose) {
  const group = new THREE.Group(), painted = new THREE.MeshLambertMaterial({ vertexColors: true }), P = GAME.posts;
  const inPad = (x, z, room) => { const [a, b] = land.padLocal(x, z); return Math.abs(a) < land.pad.halfLong + room && Math.abs(b) < land.pad.halfWide + room; };
  const onGroundAt = (x, z) => land.at(x, z, { h: 0 }).h;

  // marker posts, closer together in bends
  const posts = [];
  for (let s = 0; s < track.length;) {
    const bend = Math.abs(track.pose(s).bend);
    for (const way of [1, -1]) {
      const at = track.pose(s, way * (track.half + P.beside));
      if (!inPad(at.x, at.z, 1)) posts.push({ x: at.x, z: at.z, y: onGroundAt(at.x, at.z), turn: at.heading });
    }
    s += lerp(P.every, P.everyInBends, smoothstep(1 / P.straightFrom, 1 / P.tightFrom, bend));
  }
  loose.add('post', markerPost(), painted, posts);

  // red and white boards on the outside of tight bends
  const B = GAME.bendSigns;
  for (const way of [1, -1]) {
    const places = [];
    for (let s = 0; s < track.length; s += B.every) {
      const at = track.pose(s, -way * (track.half + B.beside)), seenFrom = track.pose(s - B.seenFrom);
      if (track.pose(s).bend * way > 1 / B.tighterThan) places.push({ x: at.x, z: at.z, y: onGroundAt(at.x, at.z), turn: Math.atan2(seenFrom.x - at.x, seenFrom.z - at.z) });
    }
    if (!places.length) continue;
    // a left-hand bend (way 1) shows arrows pointing left as the driver sees them
    const { texture, bottom } = signTexture(chevrons(-way), 256, 128);
    loose.add('sign', board(B.size[0], B.size[1], B.foot, bottom, B.back), new THREE.MeshLambertMaterial({ map: texture, vertexColors: true }), places);
  }

  // steel rail
  const R = GAME.rails, rails = new Shape(), steel = tint(R.color);
  for (const [from, to, way] of R.stretches) {
    const count = Math.round((to - from) / R.postEvery);
    let last = null;
    for (let k = 0; k <= count; k++) {
      const s = lerp(from, to, k / count), at = track.pose(s, way * (track.half + R.beside)), y = Math.max(onGroundAt(at.x, at.z), at.y);
      const flare = k === 0 || k === count ? -R.endDrop : 0, here = { x: at.x, z: at.z, y: y + R.high + flare, nx: -way * Math.cos(at.heading), nz: way * Math.sin(at.heading) };
      rails.box(at.x - here.nx * R.postBehind, at.z - here.nz * R.postBehind, y - R.postBuried, here.y + R.postAbove, R.postSize[0], R.postSize[1], at.heading, { color: shaded(steel, R.postShade) });
      if (last) {
        // the rail's W section, as heights and distances towards the road
        const W = R.section;
        for (let j = 0; j + 1 < W.length; j++) {
          const [h0, o0] = W[j], [h1, o1] = W[j + 1], p = (e, h, o) => [e.x + e.nx * o, e.y + h, e.z + e.nz * o];
          const q = way > 0 ? [p(last, h0, o0), p(here, h0, o0), p(here, h1, o1), p(last, h1, o1)] : [p(here, h0, o0), p(last, h0, o0), p(last, h1, o1), p(here, h1, o1)];
          rails.quad(q, { color: steel }); rails.quad([q[1], q[0], q[3], q[2]], { color: shaded(steel, R.backShade) });
        }
        solids.add(last.x, last.z, here.x, here.z, R.thick, 'rail');
      }
      last = here;
    }
  }
  if (rails.count) group.add(new THREE.Mesh(rails.geometry(), new THREE.MeshLambertMaterial({ vertexColors: true })));

  // start and finish gantry
  const G = GAME.gantry, start = track.pose(GAME.road.start), frame = new THREE.Group(), legs = new Shape(), red = tint(G.color), reach = track.half + G.beside;
  for (const way of [1, -1]) {
    legs.box(way * reach, 0, -G.buried, G.high + G.board, G.leg, G.leg, 0, { color: red });
    const at = track.pose(GAME.road.start, way * reach);
    solids.round(at.x, at.z, G.leg * 0.7, 'wall');
  }
  frame.add(new THREE.Mesh(legs.geometry(), painted));
  const banner = signTexture((g, w, h) => {
    g.fillStyle = G.color; g.fillRect(0, 0, w, h);
    const c = h / 5;
    for (const x0 of [0, w - c * 6]) for (let i = 0; i < 6; i++) for (let j = 0; j < 5; j++) { g.fillStyle = (i + j) % 2 ? '#111' : '#f6f5f1'; g.fillRect(x0 + i * c, j * c, c, c); }
    g.fillStyle = '#f6f5f1'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.font = `700 ${h * 0.68}px ${SIGN_FONT}`;
    g.fillText(G.text, w / 2, h * 0.54);
  }, 1024, 128);
  const face = new Shape(), out = G.leg / 2 + 0.02, uv = [[0, banner.bottom], [1, banner.bottom], [1, 1], [0, 1]];
  for (const way of [1, -1]) face.quad([[-way * reach, G.high, way * out], [way * reach, G.high, way * out], [way * reach, G.high + G.board, way * out], [-way * reach, G.high + G.board, way * out]], { uv });
  frame.add(new THREE.Mesh(face.geometry(), new THREE.MeshLambertMaterial({ map: banner.texture })));
  frame.position.set(start.x, start.y, start.z);
  frame.rotation.y = start.heading;
  group.add(frame);

  // yellow place-name sign at the edge of the village
  const N = GAME.placeSign, at = track.pose(N.at, -(track.half + N.beside)), name = signTexture((g, w, h) => {
    g.fillStyle = N.color; g.fillRect(0, 0, w, h);
    g.strokeStyle = N.ink; g.lineWidth = 10; g.strokeRect(12, 12, w - 24, h - 24);
    g.fillStyle = N.ink; g.textAlign = 'center'; g.textBaseline = 'middle';
    g.font = `600 ${h * 0.34}px ${SIGN_FONT}`; g.fillText(N.name, w / 2, h * 0.42);
    g.font = `500 ${h * 0.15}px ${SIGN_FONT}`; g.fillText(N.district, w / 2, h * 0.74);
  }, 512, 256);
  const sign = new THREE.Mesh(board(N.size[0], N.size[1], N.foot, name.bottom, N.back), new THREE.MeshLambertMaterial({ map: name.texture, vertexColors: true }));
  sign.position.set(at.x, onGroundAt(at.x, at.z), at.z);
  sign.rotation.y = at.heading + Math.PI;
  group.add(sign);
  solids.round(at.x, at.z, N.solid, 'post');

  // hay bales in the fields and by the car park, cones on the car park
  loose.add('bale', hayBale(), new THREE.MeshLambertMaterial({ map: strawTexture(), vertexColors: true }), GAME.bale.places.map(([x, z, turn]) => ({ x, z, y: onGroundAt(x, z), turn: rad(turn) })));
  loose.add('cone', roadCone(), painted, GAME.cone.places.map(([a, b]) => {
    const p = land.pad, x = p.x + a * p.cos + b * p.sin, z = p.z - a * p.sin + b * p.cos;
    return { x, z, y: onGroundAt(x, z), turn: 0 };
  }));
  return group;
}
