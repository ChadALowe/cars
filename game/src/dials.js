// Two dials in the colours of the car's own (`look` in its XML file). Drawn for the screen and for the cabin.
const DIAL_FONT = '"DIN Alternate", Bahnschrift, "Barlow Condensed", "Roboto Condensed", "Arial Narrow", Arial, sans-serif';

// The scale of one dial; `dials` is that part of the car's XML file.
function dialSpec(dials, name, units) {
  if (name === 'revs' || name === 'boost') return dials[name];
  return units === 'mph' ? dials.mph : dials.kmh;
}

// Clockwise angle from straight up, in radians.
function dialAngle(spec, value) {
  const [from, to] = GAME.dials.sweep;
  return rad(lerp(from, to, clamp(value / spec.top, 0, GAME.dials.pastTop)));
}

// `number` is the widest one written in the dial later: figures of the scale that it would run into are left out.
function drawDial(g, x, y, r, spec, look, label, labelAt, number = '') {
  const D = GAME.dials, at = (value, reach) => { const a = dialAngle(spec, value); return [x + Math.sin(a) * reach * r, y - Math.cos(a) * reach * r]; };
  g.save();
  const face = g.createRadialGradient(x, y - r * 0.3, r * 0.1, x, y, r);
  face.addColorStop(0, look.faceMiddle); face.addColorStop(1, look.face);
  g.fillStyle = face; g.beginPath(); g.arc(x, y, r, 0, TAU); g.fill();
  g.strokeStyle = look.rim; g.lineWidth = r * D.rimWidth; g.beginPath(); g.arc(x, y, r * (1 - D.rimWidth / 2), 0, TAU); g.stroke();
  if (spec.redFrom < spec.top) {
    g.strokeStyle = look.red; g.lineWidth = r * D.redWidth; g.beginPath();
    g.arc(x, y, r * D.redAt, dialAngle(spec, spec.redFrom) - Math.PI / 2, dialAngle(spec, spec.top) - Math.PI / 2); g.stroke();
  }
  g.lineCap = 'butt';
  const [long, short] = D.tickFrom, [thick, thin] = D.tickWidth;
  for (let v = 0; v <= spec.top + 1e-6; v += spec.minor) {
    const main = Math.abs(v / spec.major - Math.round(v / spec.major)) < 1e-6, a = at(v, main ? long : short), b = at(v, D.tickTo);
    g.strokeStyle = look.figures; g.lineWidth = r * (main ? thick : thin);
    g.beginPath(); g.moveTo(...a); g.lineTo(...b); g.stroke();
  }
  g.fillStyle = look.figures; g.textAlign = 'center'; g.textBaseline = 'middle';
  g.font = `700 ${r * D.numberSize}px ${DIAL_FONT}`;
  const wide = g.measureText(number).width / 2 + r * D.numberRoom, high = r * (D.numberSize + spec.figureSize) * D.figureHigh / 2;
  g.font = `600 ${r * spec.figureSize}px ${DIAL_FONT}`;
  for (let v = 0; v <= spec.top + 1e-6; v += spec.figure) {
    const p = at(v, D.figureAt), text = String(v); p[1] += r * D.figureDrop;
    if (number && Math.abs(p[0] - x) < wide + g.measureText(text).width / 2 && Math.abs(p[1] - y - r * D.numberAt) < high) continue;
    g.fillText(text, p[0], p[1]);
  }
  g.font = `600 ${r * D.labelSize}px ${DIAL_FONT}`;
  g.fillStyle = look.unitColor;
  g.fillText(label, x, y + r * labelAt);
  g.restore();
}

function drawNeedle(g, x, y, r, angle, look) {
  const D = GAME.dials, [thick, thin] = D.needleWide;
  g.save(); g.translate(x, y); g.rotate(angle);
  g.fillStyle = look.needle;
  g.beginPath(); g.moveTo(-r * thick, r * D.needleTail); g.lineTo(r * thick, r * D.needleTail); g.lineTo(r * thin, -r * D.needleTip); g.lineTo(-r * thin, -r * D.needleTip); g.fill();
  g.fillStyle = look.hub; g.beginPath(); g.arc(0, 0, r * D.hubSize, 0, TAU); g.fill();
  g.restore();
}

// A word in the upper half of the rev counter that lights up when the engine is on its second camshaft.
function drawCamLamp(g, x, y, r, word, lit, look) {
  const { size, at } = GAME.dials.camLamp;
  g.save();
  g.textAlign = 'center'; g.textBaseline = 'middle'; g.font = `700 ${r * size}px ${DIAL_FONT}`;
  g.fillStyle = lit ? look.lampLit : look.lampDark; g.fillText(word, x, y + r * at);
  g.restore();
}

// The turbo's pressure as an arc in the rev counter, in its `place` 'middle' or 'rim': `share` of it is lit.
function drawBoost(g, x, y, r, share, place) {
  const { width, dark, light, [place]: { sweep: [from, to], at } } = GAME.dials.boostArc, start = rad(from) - Math.PI / 2, long = rad(to - from);
  g.save();
  g.lineWidth = r * width; g.lineCap = 'round';
  for (const [color, part] of [[dark, 1], [light, clamp(share, 0, 1)]]) if (part > 0.01) { g.strokeStyle = color; g.beginPath(); g.arc(x, y, r * at, start, start + long * part, long < 0); g.stroke(); }
  g.restore();
}

// The pair on the screen, with the exact speed and the gear written in them.
class ScreenDials {
  constructor(canvas) { this.canvas = canvas; this.g = canvas.getContext('2d'); this.last = ''; }
  useCar(spec) { this.dials = spec.dials; }
  resize(units) {
    const box = this.canvas.getBoundingClientRect(), sharp = Math.min(window.devicePixelRatio || 1, GAME.dials.sharpest);
    this.units = units; this.last = '';
    if (!box.width) return;
    const width = Math.round(box.width * sharp), height = Math.round(box.height * sharp);
    this.canvas.width = width; this.canvas.height = height;
    const D = GAME.dials, r = this.r = Math.min(height / 2, width / (4 * D.apart)) - 1;
    const names = this.dials.order.split(' ');
    this.spots = { [names[0]]: [width / 2 - r * D.apart, height / 2], [names[1]]: [width / 2 + r * D.apart, height / 2] };
    const [face, g] = makeCanvas(width, height);
    for (const name of names) { const spec = dialSpec(this.dials, name, units); drawDial(g, ...this.spots[name], r, spec, this.dials.look, spec.under, D.underAt, name === 'revs' ? '0' : '000'); }
    this.face = face;
  }
  // boost is in bar
  draw(speed, gear, { rpm, wild, boost }) {
    if (!this.face) return;
    const key = `${Math.round(speed * 4)}|${Math.round(rpm / 15)}|${gear}|${wild}|${Math.round(boost * 50)}`;
    if (key === this.last) return;
    this.last = key;
    const { g, r, spots } = this, D = GAME.dials, look = this.dials.look;
    g.clearRect(0, 0, this.canvas.width, this.canvas.height);
    g.drawImage(this.face, 0, 0);
    if (this.dials.camLamp) drawCamLamp(g, ...spots.revs, r, this.dials.camLamp, wild, look);
    if (this.dials.boost) drawBoost(g, ...spots.revs, r, boost / this.dials.boost.top, this.dials.camLamp ? 'rim' : 'middle');
    drawNeedle(g, ...spots.speed, r, dialAngle(dialSpec(this.dials, 'speed', this.units), speed), look);
    drawNeedle(g, ...spots.revs, r, dialAngle(dialSpec(this.dials, 'revs', this.units), rpm / 1000), look);
    g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillStyle = look.figures;
    g.font = `700 ${r * D.numberSize}px ${DIAL_FONT}`;
    g.fillText(String(Math.round(speed)), spots.speed[0], spots.speed[1] + r * D.numberAt);
    g.fillText(gear, spots.revs[0], spots.revs[1] + r * D.numberAt);
  }
}
