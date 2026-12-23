// A small village with a church, a landmark at the end of the first straight.
function wallTexture(timbered) {
  const size = 256, [canvas, g] = makeCanvas(size, size), rand = randomFrom(timbered ? 8 : 6), V = GAME.village;
  g.fillStyle = '#f2efe6'; g.fillRect(0, 0, size, size);
  for (let i = 0; i < 900; i++) { g.fillStyle = `rgba(90,80,60,${rand() * 0.05})`; g.fillRect(rand() * size, rand() * size, rand.range(4, 40), rand.range(2, 14)); }
  if (timbered) {
    g.strokeStyle = V.beams; g.lineWidth = 15;
    const beam = (...p) => { g.beginPath(); g.moveTo(p[0], p[1]); for (let i = 2; i < p.length; i += 2) g.lineTo(p[i], p[i + 1]); g.stroke(); };
    beam(0, 5, size, 5); beam(0, size - 5, size, size - 5); beam(0, 128, 66, 128); beam(190, 128, size, 128);
    beam(66, 0, 66, size); beam(190, 0, 190, size); beam(0, 0, 0, size); beam(size, 0, size, size); beam(6, 250, 60, 134); beam(250, 250, 196, 134);
  }
  // window with shutters; row 0 of the canvas is the top of the storey
  const [x, y, w, h] = [88, 66, 80, 108];
  g.fillStyle = 'rgba(0,0,0,0.25)'; g.fillRect(x - 5, y - 3, w + 12, h + 12);
  g.fillStyle = '#f7f5ee'; g.fillRect(x - 5, y - 5, w + 10, h + 10);
  const glass = g.createLinearGradient(0, y, 0, y + h);
  glass.addColorStop(0, '#50626f'); glass.addColorStop(0.55, '#26313a'); glass.addColorStop(1, '#1c2429');
  g.fillStyle = glass; g.fillRect(x + 3, y + 3, w - 6, h - 6);
  g.fillStyle = '#f7f5ee'; g.fillRect(x + w / 2 - 3, y, 6, h); g.fillRect(x, y + h * 0.36, w, 5);
  g.fillStyle = '#b9b3a5'; g.fillRect(x - 9, y + h + 5, w + 18, 7);
  if (!timbered) for (const sx of [x - 43, x + w + 7]) {
    g.fillStyle = V.shutters; g.fillRect(sx, y - 3, 36, h + 8);
    g.fillStyle = 'rgba(0,0,0,0.22)'; for (let k = 0; k < 12; k++) g.fillRect(sx + 5, y + 4 + k * 9, 26, 3);
  }
  return tilingTexture(canvas, { color: true });
}

function roofTexture() {
  const size = 256, [canvas, g] = makeCanvas(size, size), rand = randomFrom(9);
  g.fillStyle = '#8f8f8f'; g.fillRect(0, 0, size, size);
  for (let row = 0; row < 12; row++) for (let i = -1; i < 14; i++) {
    const w = size / 13, h = size / 12, x = (i + (row % 2) / 2) * w, y = row * h, tone = Math.round(rand.range(178, 255));
    g.fillStyle = `rgb(${tone},${tone},${tone})`; g.fillRect(x + 1, y, w - 2, h - 2);
    g.fillStyle = 'rgba(0,0,0,0.42)'; g.fillRect(x, y + h - 4, w, 4);
  }
  return tilingTexture(canvas, { color: true });
}

// `shadows` collects the outline of each building for the shade map.
function buildVillage(land, solids, shadows) {
  const V = GAME.village, walls = new Shape(), timber = new Shape(), roofs = new Shape(), plain = new Shape(), rand = randomFrom(V.seed);
  const wallTints = V.walls.split(' ').map(tint), roofTints = V.roofs.split(' ').map(tint), stone = tint(V.stone), dark = tint(V.wood);
  const { tile, storey, eaves, pitch, sunk } = V.house;
  const gabled = (x, z, base, turn, wide, deep, wallHigh, slope, shape, color, roofColor, storeys) => {
    const cos = Math.cos(turn), sin = Math.sin(turn), at = (a, y, b) => [x + a * cos + b * sin, y, z - a * sin + b * cos];
    const w = wide / 2, d = deep / 2, high = base + wallHigh, ridge = high + d * Math.tan(rad(slope)), across = Math.max(1, Math.round(wide / tile)), along = Math.max(1, Math.round(deep / tile)), low = base - sunk;
    const under = -sunk / storey;
    const wall = (a, b, n) => shape.quad([at(a[0], low, a[1]), at(b[0], low, b[1]), at(b[0], high, b[1]), at(a[0], high, a[1])], { uv: [[0, under], [n, under], [n, storeys], [0, storeys]], color });
    wall([-w, d], [w, d], across); wall([w, d], [w, -d], along); wall([w, -d], [-w, -d], across); wall([-w, -d], [-w, d], along);
    for (const s of [1, -1]) {
      const gable = [at(s * w, high, s * d), at(s * w, high, -s * d), at(s * w, ridge, 0)];
      shape.triangle(gable, { uv: [[0, 0.02], [along, 0.02], [along / 2, (ridge - high) / storey]], color });
      // the roof slopes stick out past the walls
      const o = eaves, drop = o * Math.tan(rad(slope)), long = (d + o) / Math.cos(rad(slope));
      roofs.quad([at(-s * (w + o), high - drop, s * (d + o)), at(s * (w + o), high - drop, s * (d + o)), at(s * (w + o), ridge + 0.05, 0), at(-s * (w + o), ridge + 0.05, 0)], { uv: [[0, 0], [(wide + 2 * o) / 3, 0], [(wide + 2 * o) / 3, long / 3], [0, long / 3]], color: roofColor });
      roofs.quad([at(s * (w + o), high - drop - 0.2, s * (d + o)), at(-s * (w + o), high - drop - 0.2, s * (d + o)), at(-s * (w + o), ridge - 0.15, 0), at(s * (w + o), ridge - 0.15, 0)], { color: shaded(roofColor, 0.35) });
    }
    shadows.push([-w, w].flatMap(a => [at(a, 0, d), at(a, 0, -d), at(a, wallHigh, d), at(a, wallHigh, -d), at(a, ridge - base, 0)]));
    solids.wall(at(-w, 0, d), at(w, 0, d)); solids.wall(at(w, 0, d), at(w, 0, -d)); solids.wall(at(w, 0, -d), at(-w, 0, -d)); solids.wall(at(-w, 0, -d), at(-w, 0, d));
    return { at, ridge, high };
  };
  for (const [x, z, turn, wide, deep, storeys, beams] of V.houses) {
    const base = Math.min(...[[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([a, b]) => land.heightAt(x + a * wide / 2, z + b * deep / 2))) + 0.15;
    const color = beams ? [1, 1, 1] : rand.pick(wallTints), t = rad(turn);
    const { at, ridge } = gabled(x, z, base, t, wide, deep, storeys * storey, pitch + rand.range(-3, 3), beams ? timber : walls, color, rand.pick(roofTints), storeys);
    const c = at(wide * rand.range(-0.3, 0.3), 0, deep * 0.12);
    plain.box(c[0], c[2], ridge - 1.6, ridge + 0.7, 0.7, 0.55, t, { color: tint(V.chimney) });
    const door = at(wide * 0.02, 0, deep / 2 + 0.03);
    plain.box(door[0], door[2], base - 0.3, base + 2.15, 1.15, 0.1, t, { color: dark });
  }
  // the church: nave, square tower and a tall pointed roof
  const C = V.church, [cx, cz] = C.at, t = rad(C.turn), base = land.heightAt(cx, cz), white = tint(C.wall), slate = tint(C.roof);
  const nave = gabled(cx, cz, base, t, C.nave[0], C.nave[1], C.nave[2], 52, plain, white, tint(V.roofs.split(' ')[0]), 1), [tx, , tz] = nave.at(-C.nave[0] / 2 - C.tower[0] / 2 + 0.3, 0, 0);
  plain.box(tx, tz, base - 2, base + C.tower[1], C.tower[0], C.tower[0], t, { color: white });
  const tw = C.tower[0] / 2 + 0.35, cos = Math.cos(t), sin = Math.sin(t), corner = (a, y, b) => [tx + a * cos + b * sin, y, tz - a * sin + b * cos], top = base + C.tower[1], tip = [tx, top + C.spire, tz];
  const ring = [[-tw, tw], [tw, tw], [tw, -tw], [-tw, -tw]];
  ring.forEach((a, i) => { const b = ring[(i + 1) % 4]; plain.triangle([corner(a[0], top, a[1]), corner(b[0], top, b[1]), tip], { color: slate }); });
  for (const [a, b, turnBy] of [[0, 1, 0], [1, 0, 90], [0, -1, 180], [-1, 0, 270]]) {
    const out = C.tower[0] / 2 + 0.04, f = corner(a * out, 0, b * out), way = t + rad(turnBy);
    plain.box(f[0], f[2], top - 3.6, top - 1.7, 0.9, 0.06, way, { color: tint('#22262b') });         // belfry opening
    plain.box(f[0], f[2], top - 6.6, top - 4.6, 2, 0.05, way, { color: tint('#f4f1e6') });             // clock
    plain.box(f[0], f[2], top - 5.65, top - 4.8, 0.16, 0.12, way, { color: tint('#22262b') });
    plain.box(f[0], f[2], top - 5.7, top - 5.54, 0.9, 0.12, way, { color: tint('#22262b') });
  }
  for (let k = 0; k < 4; k++) for (const s of [1, -1]) {
    const w = nave.at(lerp(-0.34, 0.38, k / 3) * C.nave[0], 0, s * (C.nave[1] / 2 + 0.03));
    plain.box(w[0], w[2], base + 1.8, base + C.nave[2] - 1, 0.95, 0.08, t, { color: tint('#2b353c') });
  }
  shadows.push([...ring.flatMap(([a, b]) => [corner(a, 0, b), corner(a, C.tower[1], b)]), [tx, C.tower[1] + C.spire, tz]]);
  const low = corner(-tw, 0, tw), high = corner(tw, 0, tw), far = corner(tw, 0, -tw), back = corner(-tw, 0, -tw);
  solids.wall(low, high); solids.wall(high, far); solids.wall(far, back); solids.wall(back, low);
  // garden walls along the lane
  for (const [ax, az, bx, bz] of V.gardenWalls) {
    const long = Math.hypot(bx - ax, bz - az), way = Math.atan2(-(bz - az), bx - ax), steps = Math.max(1, Math.round(long / 6));
    for (let k = 0; k < steps; k++) {
      const u = (k + 0.5) / steps, x = lerp(ax, bx, u), z = lerp(az, bz, u), y = land.heightAt(x, z);
      plain.box(x, z, y - 1, y + 1.05, long / steps + 0.02, 0.35, way, { color: stone });
    }
    solids.wall([ax, 0, az], [bx, 0, bz]);
  }
  const group = new THREE.Group(), add = (shape, map) => { if (shape.count) { const m = new THREE.Mesh(shape.geometry(), new THREE.MeshLambertMaterial({ map, vertexColors: true })); group.add(m); } };
  add(walls, wallTexture(false)); add(timber, wallTexture(true)); add(roofs, roofTexture()); add(plain, null);
  return group;
}
