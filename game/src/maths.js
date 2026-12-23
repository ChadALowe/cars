// Small helpers used everywhere.
const TAU = Math.PI * 2;
const clamp = (v, low, high) => (v < low ? low : v > high ? high : v);
const lerp = (a, b, t) => a + (b - a) * t;
const rad = degrees => degrees * Math.PI / 180;
const smoothstep = (a, b, v) => { const t = clamp((v - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
const wrapAngle = a => a - TAU * Math.round(a / TAU);
// Move towards a target at a rate that doesn't depend on the frame rate.
const ease = (from, to, rate, dt) => lerp(to, from, Math.exp(-rate * dt));
const approach = (from, to, step) => (from < to ? Math.min(from + step, to) : Math.max(from - step, to));

// Straight lines between [x, y] points, held flat past the ends.
function curve(points) {
  return x => {
    if (x <= points[0][0]) return points[0][1];
    for (let i = 1; i < points.length; i++) {
      const [x1, y1] = points[i];
      if (x <= x1) { const [x0, y0] = points[i - 1]; return y0 + (y1 - y0) * (x - x0) / (x1 - x0); }
    }
    return points[points.length - 1][1];
  };
}

// Repeatable random numbers, so the countryside is the same on every visit.
function randomFrom(seed) {
  let a = seed >>> 0;
  const next = () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  next.range = (low, high) => low + (high - low) * next();
  next.pick = list => list[Math.floor(next() * list.length)];
  return next;
}

// Smooth value noise in two dimensions, 0 to 1.
function makeNoise(seed) {
  const rand = randomFrom(seed), table = new Float32Array(65536);
  for (let i = 0; i < table.length; i++) table[i] = rand();
  const at = (x, y) => table[((y & 255) << 8) | (x & 255)];
  const value = (x, y) => {
    const xi = Math.floor(x), yi = Math.floor(y), fx = x - xi, fy = y - yi;
    const u = fx * fx * (3 - 2 * fx), v = fy * fy * (3 - 2 * fy);
    return lerp(lerp(at(xi, yi), at(xi + 1, yi), u), lerp(at(xi, yi + 1), at(xi + 1, yi + 1), u), v);
  };
  value.fbm = (x, y, octaves) => {
    let sum = 0, size = 0.5, total = 0;
    for (let i = 0; i < octaves; i++) { sum += value(x, y) * size; total += size; size /= 2; x = x * 2 + 17.3; y = y * 2 + 9.1; }
    return sum / total;
  };
  // The same noise, repeating every `period` cells, for textures that tile.
  value.tiled = (x, y, period) => {
    const xi = Math.floor(x), yi = Math.floor(y), fx = x - xi, fy = y - yi, wrap = v => ((v % period) + period) % period;
    const u = fx * fx * (3 - 2 * fx), v = fy * fy * (3 - 2 * fy), x0 = wrap(xi), x1 = wrap(xi + 1), y0 = wrap(yi), y1 = wrap(yi + 1);
    return lerp(lerp(at(x0, y0), at(x1, y0), u), lerp(at(x0, y1), at(x1, y1), u), v);
  };
  return value;
}

function makeCanvas(width, height) {
  const canvas = document.createElement('canvas');
  canvas.width = width; canvas.height = height;
  return [canvas, canvas.getContext('2d', { willReadFrequently: false })];
}
