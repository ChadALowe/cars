// Black dials with white figures and a red-orange needle, after the ones in the car. Drawn for the screen and for the cabin.
const DIAL_FONT = '"DIN Alternate", Bahnschrift, "Barlow Condensed", "Roboto Condensed", "Arial Narrow", Arial, sans-serif';

function dialSpec(name, units) {
  if (name === 'revs') return GAME.dials.revs;
  return units === 'mph' ? GAME.dials.mph : GAME.dials.kmh;
}

// Clockwise angle from straight up, in radians.
function dialAngle(spec, value) {
  const [from, to] = GAME.dials.sweep;
  return rad(lerp(from, to, clamp(value / spec.top, 0, 1.02)));
}

function drawDial(g, x, y, r, spec, label, labelAt) {
  const D = GAME.dials, at = (value, reach) => { const a = dialAngle(spec, value); return [x + Math.sin(a) * reach * r, y - Math.cos(a) * reach * r]; };
  g.save();
  const face = g.createRadialGradient(x, y - r * 0.3, r * 0.1, x, y, r);
  face.addColorStop(0, D.faceMiddle); face.addColorStop(1, D.face);
  g.fillStyle = face; g.beginPath(); g.arc(x, y, r, 0, TAU); g.fill();
  g.strokeStyle = D.rim; g.lineWidth = r * 0.035; g.beginPath(); g.arc(x, y, r * 0.98, 0, TAU); g.stroke();
  if (spec.redFrom < spec.top) {
    g.strokeStyle = D.red; g.lineWidth = r * 0.075; g.beginPath();
    g.arc(x, y, r * 0.86, dialAngle(spec, spec.redFrom) - Math.PI / 2, dialAngle(spec, spec.top) - Math.PI / 2); g.stroke();
  }
  g.lineCap = 'butt';
  for (let v = 0; v <= spec.top + 1e-6; v += spec.minor) {
    const main = Math.abs(v / spec.major - Math.round(v / spec.major)) < 1e-6, a = at(v, main ? 0.75 : 0.82), b = at(v, 0.9);
    g.strokeStyle = D.figures; g.lineWidth = r * (main ? 0.036 : 0.017);
    g.beginPath(); g.moveTo(...a); g.lineTo(...b); g.stroke();
  }
  g.fillStyle = D.figures; g.textAlign = 'center'; g.textBaseline = 'middle';
  g.font = `600 ${r * spec.figureSize}px ${DIAL_FONT}`;
  for (let v = 0; v <= spec.top + 1e-6; v += spec.figure) { const p = at(v, 0.555); g.fillText(String(v), p[0], p[1] + r * 0.015); }
  g.font = `600 ${r * D.labelSize}px ${DIAL_FONT}`;
  g.fillStyle = D.unitColor;
  g.fillText(label, x, y + r * labelAt);
  g.restore();
}

function drawNeedle(g, x, y, r, angle) {
  const D = GAME.dials;
  g.save(); g.translate(x, y); g.rotate(angle);
  g.fillStyle = D.needle;
  g.beginPath(); g.moveTo(-r * 0.032, r * 0.16); g.lineTo(r * 0.032, r * 0.16); g.lineTo(r * 0.012, -r * 0.84); g.lineTo(-r * 0.012, -r * 0.84); g.fill();
  g.fillStyle = D.hub; g.beginPath(); g.arc(0, 0, r * 0.11, 0, TAU); g.fill();
  g.restore();
}

// The pair on the screen: speed on the left, revs on the right, with the exact speed and the gear written in them.
class ScreenDials {
  constructor(canvas) { this.canvas = canvas; this.g = canvas.getContext('2d'); this.last = ''; }
  resize(units) {
    const box = this.canvas.getBoundingClientRect(), sharp = Math.min(window.devicePixelRatio || 1, GAME.dials.sharpest);
    this.units = units; this.last = '';
    if (!box.width) return;
    const width = Math.round(box.width * sharp), height = Math.round(box.height * sharp);
    this.canvas.width = width; this.canvas.height = height;
    const D = GAME.dials, r = this.r = Math.min(height / 2, width / 4.12) - 1;
    this.spots = { speed: [width / 2 - r * 1.03, height / 2], revs: [width / 2 + r * 1.03, height / 2] };
    const [face, g] = makeCanvas(width, height);
    for (const name of ['speed', 'revs']) { const spec = dialSpec(name, units); drawDial(g, ...this.spots[name], r, spec, spec.under, D.underAt); }
    this.face = face;
  }
  draw(speed, rpm, gear) {
    if (!this.face) return;
    const key = `${Math.round(speed * 4)}|${Math.round(rpm / 15)}|${gear}`;
    if (key === this.last) return;
    this.last = key;
    const { g, r, spots } = this, D = GAME.dials;
    g.clearRect(0, 0, this.canvas.width, this.canvas.height);
    g.drawImage(this.face, 0, 0);
    drawNeedle(g, ...spots.speed, r, dialAngle(dialSpec('speed', this.units), speed));
    drawNeedle(g, ...spots.revs, r, dialAngle(dialSpec('revs', this.units), rpm / 1000));
    g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillStyle = D.figures;
    g.font = `700 ${r * D.numberSize}px ${DIAL_FONT}`;
    g.fillText(String(Math.round(speed)), spots.speed[0], spots.speed[1] + r * D.numberAt);
    g.fillText(gear, spots.revs[0], spots.revs[1] + r * D.numberAt);
  }
}
