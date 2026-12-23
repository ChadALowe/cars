// The road: a closed loop through the points in game.xml, sampled every couple of metres.
// Sideways distances are positive to the left of the driving direction.
class Track {
  constructor(road) {
    this.half = road.width / 2;
    this.shoulder = road.shoulder;
    this.reach = this.half + this.shoulder;
    this.crown = road.crown;
    this.shoulderDrop = road.shoulderDrop;
    const line = Track.smoothLoop(road.loop, road.splineSteps);
    this.count = Math.round(line.length / road.sampleStep);
    this.step = line.length / this.count;
    this.length = line.length;
    const n = this.count;
    for (const key of ['x', 'y', 'z', 'dx', 'dz', 'bend', 'bank', 'climb']) this[key] = new Float32Array(n);
    for (let i = 0, j = 0; i < n; i++) {
      const s = i * this.step;
      while (line.at[j + 1] < s) j++;
      const t = (s - line.at[j]) / (line.at[j + 1] - line.at[j]), a = line.points[j], b = line.points[(j + 1) % line.points.length];
      this.x[i] = lerp(a[0], b[0], t); this.z[i] = lerp(a[1], b[1], t); this.y[i] = lerp(a[2], b[2], t);
    }
    this.y = this.blur(this.y, road.heightSmooth);
    for (let i = 0; i < n; i++) {
      const a = this.wrap(i - 1), b = this.wrap(i + 1), dx = this.x[b] - this.x[a], dz = this.z[b] - this.z[a], long = Math.hypot(dx, dz);
      this.dx[i] = dx / long; this.dz[i] = dz / long;
      this.climb[i] = (this.y[b] - this.y[a]) / (2 * this.step);
    }
    for (let i = 0; i < n; i++) {
      const a = this.wrap(i - 1), b = this.wrap(i + 1);
      this.bend[i] = Math.asin(clamp(this.dx[b] * this.dz[a] - this.dz[b] * this.dx[a], -1, 1)) / (2 * this.step);
    }
    this.bend = this.blur(this.bend, road.bendSmooth);
    this.bank = this.blur(this.bend.map(v => clamp(v * road.bankPerBend, -road.maxBank, road.maxBank)), road.bankSmooth);
    this.makeLookup(road.lookupCell);
  }

  wrap(i) { const n = this.count; return ((i % n) + n) % n; }

  // Centripetal Catmull-Rom: passes through every point without overshooting on tight ones.
  static smoothLoop(loop, steps) {
    const n = loop.length, points = [], at = [0];
    const gap = (a, b) => Math.sqrt(Math.hypot(b[0] - a[0], b[1] - a[1]));
    const mix = (a, b, ta, tb, t) => a.map((v, k) => (v * (tb - t) + b[k] * (t - ta)) / (tb - ta));
    for (let i = 0; i < n; i++) {
      const p = [-1, 0, 1, 2].map(k => loop[(i + k + n) % n]);
      const t0 = 0, t1 = gap(p[0], p[1]), t2 = t1 + gap(p[1], p[2]), t3 = t2 + gap(p[2], p[3]);
      for (let k = 0; k < steps; k++) {
        const t = t1 + (t2 - t1) * k / steps;
        const a1 = mix(p[0], p[1], t0, t1, t), a2 = mix(p[1], p[2], t1, t2, t), a3 = mix(p[2], p[3], t2, t3, t);
        points.push(mix(mix(a1, a2, t0, t2, t), mix(a2, a3, t1, t3, t), t1, t2, t));
      }
    }
    for (let i = 1; i <= points.length; i++) {
      const a = points[i - 1], b = points[i % points.length];
      at.push(at[i - 1] + Math.hypot(b[0] - a[0], b[1] - a[1]));
    }
    return { points, at, length: at[points.length] };
  }

  blur(values, metres) {
    const sigma = metres / this.step, reach = Math.ceil(sigma * 3), out = new Float32Array(this.count);
    if (reach < 1) return Float32Array.from(values);
    const weights = [];
    let total = 0;
    for (let k = -reach; k <= reach; k++) { const w = Math.exp(-0.5 * (k / sigma) ** 2); weights.push(w); total += w; }
    for (let i = 0; i < this.count; i++) {
      let sum = 0;
      for (let k = -reach; k <= reach; k++) sum += values[this.wrap(i + k)] * weights[k + reach];
      out[i] = sum / total;
    }
    return out;
  }

  // A coarse grid that remembers the nearest road sample, so finding the road under a wheel is quick.
  makeLookup(cell) {
    const margin = cell * 2, min = a => a.reduce((m, v) => Math.min(m, v)), max = a => a.reduce((m, v) => Math.max(m, v));
    const grid = this.grid = { cell, x: min(this.x) - margin, z: min(this.z) - margin };
    grid.nx = Math.ceil((max(this.x) + margin - grid.x) / cell); grid.nz = Math.ceil((max(this.z) + margin - grid.z) / cell);
    grid.near = new Uint16Array(grid.nx * grid.nz);
    for (let j = 0; j < grid.nz; j++) for (let i = 0; i < grid.nx; i++) {
      grid.near[j * grid.nx + i] = this.nearest(grid.x + (i + 0.5) * cell, grid.z + (j + 0.5) * cell, 0, this.count);
    }
    this.window = Math.ceil(cell * 0.75 / this.step) + 2;
  }

  nearest(x, z, from, to) {
    let best = Infinity, found = 0;
    for (let k = from; k < to; k++) {
      const i = k < 0 ? k + this.count : k >= this.count ? k - this.count : k, dx = this.x[i] - x, dz = this.z[i] - z, d = dx * dx + dz * dz;
      if (d < best) { best = d; found = i; }
    }
    return found;
  }

  // Nearest place on the centre line: sample `i`, fraction `t` towards the next one, distance along `s`, sideways `side`.
  locate(x, z, out) {
    const g = this.grid, ci = clamp(Math.floor((x - g.x) / g.cell), 0, g.nx - 1), cj = clamp(Math.floor((z - g.z) / g.cell), 0, g.nz - 1);
    const guess = g.near[cj * g.nx + ci];
    let i = this.nearest(x, z, guess - this.window, guess + this.window + 1);
    const along = (x - this.x[i]) * this.dx[i] + (z - this.z[i]) * this.dz[i];
    if (along < 0) i = this.wrap(i - 1);
    const j = i + 1 === this.count ? 0 : i + 1;
    const ax = this.x[i], az = this.z[i], ex = this.x[j] - ax, ez = this.z[j] - az, size = ex * ex + ez * ez;
    const t = clamp(((x - ax) * ex + (z - az) * ez) / size, 0, 1);
    const ox = x - (ax + ex * t), oz = z - (az + ez * t);
    out.i = i; out.j = j; out.t = t;
    out.s = (i + t) * this.step;
    out.gap = Math.hypot(ox, oz);
    out.side = out.gap * Math.sign(ox * ez - oz * ex);
    return out;
  }

  // Road surface height at a located place; past the edge the shoulder falls away.
  heightAt(place, side = place.side) {
    const { i, j, t } = place, bank = lerp(this.bank[i], this.bank[j], t), over = Math.abs(side) - this.half;
    const inside = Math.min(Math.abs(side), this.half) / this.half;
    return lerp(this.y[i], this.y[j], t) - side * bank - this.crown * inside * inside - (over > 0 ? over / this.shoulder * this.shoulderDrop : 0);
  }

  // Slope across the road (towards the left) at a sideways distance.
  slopeAcross(place, side = place.side) {
    const bank = lerp(this.bank[place.i], this.bank[place.j], place.t);
    if (Math.abs(side) > this.half) return -bank - Math.sign(side) * this.shoulderDrop / this.shoulder;
    return -bank - 2 * this.crown * side / (this.half * this.half);
  }

  // World position and heading at a distance along the road.
  pose(s, side = 0) {
    const at = ((s % this.length) + this.length) % this.length / this.step, i = Math.floor(at) % this.count, j = this.wrap(i + 1), t = at - Math.floor(at);
    const place = { i, j, t, side }, dx = lerp(this.dx[i], this.dx[j], t), dz = lerp(this.dz[i], this.dz[j], t);
    const x = lerp(this.x[i], this.x[j], t) + dz * side, z = lerp(this.z[i], this.z[j], t) - dx * side;
    return { x, z, y: this.heightAt(place), heading: Math.atan2(dx, dz), i, bend: this.bend[i], climb: this.climb[i] };
  }
}
