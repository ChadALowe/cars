// Collects triangles into one geometry, so scenery that never moves can be drawn in a few large pieces.
const tint = hex => { const c = new THREE.Color(hex); return [c.r, c.g, c.b]; };
const shaded = (color, amount) => color.map(v => v * amount);

class Shape {
  constructor() { this.position = []; this.normal = []; this.uv = []; this.color = []; this.index = []; }

  get count() { return this.position.length / 3; }

  point(p, n, uv = [0, 0], c = [1, 1, 1]) {
    this.position.push(p[0], p[1], p[2]); this.normal.push(n[0], n[1], n[2]); this.uv.push(uv[0], uv[1]); this.color.push(c[0], c[1], c[2]);
    return this.count - 1;
  }

  // Four corners, anticlockwise seen from the front. Colours and normals can be one for all or one each.
  quad(corners, { normal, uv = [[0, 0], [1, 0], [1, 1], [0, 1]], color = [1, 1, 1] } = {}) {
    const n = normal || Shape.facing(corners[0], corners[1], corners[2]), first = this.count;
    corners.forEach((p, i) => this.point(p, Array.isArray(n[0]) ? n[i] : n, uv[i], Array.isArray(color[0]) ? color[i] : color));
    this.index.push(first, first + 1, first + 2, first, first + 2, first + 3);
  }

  triangle(corners, { normal, uv = [[0, 0], [1, 0], [0.5, 1]], color = [1, 1, 1] } = {}) {
    const n = normal || Shape.facing(...corners), first = this.count;
    corners.forEach((p, i) => this.point(p, Array.isArray(n[0]) ? n[i] : n, uv[i], Array.isArray(color[0]) ? color[i] : color));
    this.index.push(first, first + 1, first + 2);
  }

  static facing(a, b, c) {
    const u = [b[0] - a[0], b[1] - a[1], b[2] - a[2]], v = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
    const n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]], size = Math.hypot(...n) || 1;
    return n.map(k => k / size);
  }

  // A box standing on y = low, turned about the vertical. `uvPer` is metres per texture repeat on the walls.
  box(x, z, low, high, wide, deep, turn, { color = [1, 1, 1], uvPer = 1, top = true } = {}) {
    const cos = Math.cos(turn), sin = Math.sin(turn);
    const at = (a, y, b) => [x + a * cos + b * sin, y, z - a * sin + b * cos];
    const w = wide / 2, d = deep / 2, ring = [[-w, d], [w, d], [w, -d], [-w, -d]];
    for (let i = 0; i < 4; i++) {
      const a = ring[i], b = ring[(i + 1) % 4], long = Math.hypot(b[0] - a[0], b[1] - a[1]) / uvPer, tall = (high - low) / uvPer;
      this.quad([at(a[0], low, a[1]), at(b[0], low, b[1]), at(b[0], high, b[1]), at(a[0], high, a[1])], { uv: [[0, 0], [long, 0], [long, tall], [0, tall]], color });
    }
    if (top) this.quad(ring.map(([a, b]) => at(a, high, b)), { color });
  }

  // A round bar through a list of [x, y, z, radius] points.
  bar(points, sides, { color = [1, 1, 1], uv = null, capped = false } = {}) {
    let before = -1;
    points.forEach((p, k) => {
      const a = points[Math.max(0, k - 1)], b = points[Math.min(points.length - 1, k + 1)];
      const way = new THREE.Vector3(b[0] - a[0], b[1] - a[1], b[2] - a[2]).normalize();
      const u = new THREE.Vector3(Math.abs(way.y) > 0.9 ? 1 : 0, Math.abs(way.y) > 0.9 ? 0 : 1, 0).cross(way).normalize(), v = way.clone().cross(u);
      const first = this.count;
      for (let i = 0; i <= sides; i++) {
        const t = i / sides * TAU, n = u.clone().multiplyScalar(Math.cos(t)).addScaledVector(v, Math.sin(t));
        this.point([p[0] + n.x * p[3], p[1] + n.y * p[3], p[2] + n.z * p[3]], [n.x, n.y, n.z], uv ? [lerp(uv[0], uv[2], i / sides), lerp(uv[1], uv[3], k / (points.length - 1))] : [i / sides, k], Array.isArray(color[0]) ? color[k] : color);
        if (before >= 0 && i < sides) { const q = first + i, o = before + i; this.index.push(o, o + 1, q, q + 1, q, o + 1); }
      }
      if (capped && (k === 0 || k === points.length - 1)) {
        const n = k ? [way.x, way.y, way.z] : [-way.x, -way.y, -way.z], c = this.point([p[0], p[1], p[2]], n, [0.5, 0.5], Array.isArray(color[0]) ? color[k] : color), rim = this.count;
        for (let i = 0; i <= sides; i++) {
          const j = (first + i) * 3;
          this.point([this.position[j], this.position[j + 1], this.position[j + 2]], n, [0.5 + 0.5 * Math.cos(i / sides * TAU), 0.5 + 0.5 * Math.sin(i / sides * TAU)], Array.isArray(color[0]) ? color[k] : color);
          if (i < sides) this.index.push(c, k ? rim + i : rim + i + 1, k ? rim + i + 1 : rim + i);
        }
      }
      before = first;
    });
  }

  geometry() {
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(this.position), 3));
    g.setAttribute('normal', new THREE.BufferAttribute(new Float32Array(this.normal), 3));
    g.setAttribute('uv', new THREE.BufferAttribute(new Float32Array(this.uv), 2));
    g.setAttribute('color', new THREE.BufferAttribute(new Float32Array(this.color), 3));
    g.setIndex(this.index);
    return g;
  }
}
