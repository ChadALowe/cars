// The ground: a height grid shaped around the road, and one function that tells a wheel what it is standing on.
const ASPHALT = 0, SHOULDER = 1, GRASS = 2;

class Land {
  constructor(track, settings) {
    const L = this.settings = settings;
    this.track = track;
    [this.x0, this.z0] = [L.centre[0] - L.size / 2, L.centre[1] - L.size / 2];
    this.size = L.size;
    this.cells = Math.round(L.size / L.cell);
    this.cell = L.size / this.cells;
    this.wave = makeNoise(L.seed);
    this.place = { i: 0, j: 0, t: 0, s: 0, side: 0, gap: 0 };
    const pad = GAME.carPark, turn = rad(pad.turn);
    this.pad = { x: pad.centre[0], z: pad.centre[1], halfLong: pad.size[0] / 2, halfWide: pad.size[1] / 2, cos: Math.cos(turn), sin: Math.sin(turn), y: pad.height };
    this.shape();
  }

  // Position inside the car park: distance along and across it from its centre.
  padLocal(x, z) {
    const p = this.pad, dx = x - p.x, dz = z - p.z;
    return [dx * p.cos - dz * p.sin, dx * p.sin + dz * p.cos];
  }

  shape() {
    const L = this.settings, track = this.track, n = this.cells + 1, height = this.height = new Float32Array(n * n);
    this.roadGap = new Float32Array(n * n);
    const posts = [];
    const every = Math.max(1, Math.round(L.anchorEvery / track.step));
    for (let i = 0; i < track.count; i += every) posts.push([track.x[i], track.z[i], track.y[i]]);
    const soft = L.anchorSoft * L.anchorSoft;
    for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) {
      const x = this.x0 + i * this.cell, z = this.z0 + j * this.cell;
      // open country: the road's own heights spread outwards, plus rolling hills that grow with distance from it
      let sum = 0, weights = 0;
      for (const [px, pz, py] of posts) {
        const dx = x - px, dz = z - pz, w = 1 / (dx * dx + dz * dz + soft), ww = w * w;
        sum += py * ww; weights += ww;
      }
      const place = track.locate(x, z, this.place), gap = place.gap;
      const hills = (this.wave.fbm(x / L.hillLength + 40, z / L.hillLength + 40, 4) - L.hillLevel) * L.hillHeight;
      let h = sum / weights + hills * smoothstep(L.flatBeside, L.hillsFull, gap);
      const edge = Math.min(x - this.x0, z - this.z0, this.x0 + this.size - x, this.z0 + this.size - z);
      h = lerp(L.edgeHeight, h, smoothstep(0, L.edgeFade, edge));
      // beside the road the ground follows it, just below the tarmac
      const reach = track.half + L.flatBeside, side = clamp(place.side, -reach, reach);
      const beside = track.heightAt(place, clamp(side, -track.half, track.half)) - L.belowRoad;
      h = lerp(beside, h, smoothstep(reach, reach + L.blendBeside, gap));
      const [along, across] = this.padLocal(x, z);
      const out = Math.hypot(Math.max(0, Math.abs(along) - this.pad.halfLong), Math.max(0, Math.abs(across) - this.pad.halfWide));
      h = lerp(this.pad.y - L.belowRoad, h, smoothstep(this.cell * 1.5, this.cell * 1.5 + L.blendBeside / 2, out));
      height[j * n + i] = h;
      this.roadGap[j * n + i] = gap;
    }
  }

  // Height of the grid itself, on exactly the triangles that get drawn.
  heightAt(x, z) {
    const n = this.cells + 1, fx = clamp((x - this.x0) / this.cell, 0, this.cells - 0.001), fz = clamp((z - this.z0) / this.cell, 0, this.cells - 0.001);
    const i = Math.floor(fx), j = Math.floor(fz), u = fx - i, v = fz - j, k = j * n + i, h = this.height;
    return u + v <= 1
      ? h[k] + u * (h[k + 1] - h[k]) + v * (h[k + n] - h[k])
      : h[k + n + 1] + (1 - u) * (h[k + n] - h[k + n + 1]) + (1 - v) * (h[k + 1] - h[k + n + 1]);
  }

  // What is under a point: height, surface normal and kind of ground. Reuses `out`, so it makes no garbage.
  at(x, z, out) {
    const n = this.cells + 1, c = this.cell, fx = clamp((x - this.x0) / c, 0, this.cells - 0.001), fz = clamp((z - this.z0) / c, 0, this.cells - 0.001);
    const i = Math.floor(fx), j = Math.floor(fz), u = fx - i, v = fz - j, k = j * n + i, H = this.height;
    let h, gx, gz;
    if (u + v <= 1) {
      gx = H[k + 1] - H[k]; gz = H[k + n] - H[k];
      h = H[k] + u * gx + v * gz;
    } else {
      gx = H[k + n + 1] - H[k + n]; gz = H[k + n + 1] - H[k + 1];
      h = H[k + n + 1] - (1 - u) * gx - (1 - v) * gz;
    }
    gx /= c; gz /= c;
    let kind = GRASS;
    const track = this.track, place = track.locate(x, z, this.place);
    if (place.gap < track.reach) {
      const road = track.heightAt(place);
      if (road > h) {
        const climb = (track.y[place.j] - track.y[place.i]) / track.step, across = track.slopeAcross(place), i2 = place.i;
        h = road;
        gx = climb * track.dx[i2] + across * track.dz[i2];
        gz = climb * track.dz[i2] - across * track.dx[i2];
        kind = place.gap <= track.half ? ASPHALT : SHOULDER;
      }
    }
    if (kind !== ASPHALT) {
      const p = this.pad, [along, across] = this.padLocal(x, z);
      if (Math.abs(along) < p.halfLong && Math.abs(across) < p.halfWide && p.y > h - 0.05) { h = Math.max(h, p.y); gx = gz = 0; kind = ASPHALT; }
    }
    const L = this.settings;
    if (kind === GRASS) h += (this.wave(x / L.bumpLength, z / L.bumpLength) - 0.5) * L.bumpHeight;
    const size = Math.sqrt(gx * gx + gz * gz + 1);
    out.h = h; out.nx = -gx / size; out.ny = 1 / size; out.nz = -gz / size; out.kind = kind; out.s = place.s; out.side = place.side;
    return out;
  }
}
