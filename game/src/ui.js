// The screens around the picture: loading, start, driving and the menu.
const byId = id => document.getElementById(id);

// Works with any finger, also while others are held down (a browser only makes a "click" from the first), and from the keyboard.
// Buttons marked data-early act on touching down instead of letting go.
function onPress(button, act) {
  let done = -1e9;
  if ('early' in button.dataset) {
    button.addEventListener('pointerdown', event => { done = event.timeStamp; act(); });
    button.addEventListener('click', event => { if (event.detail === 0) act(); });
    return;
  }
  button.addEventListener('pointerup', event => {
    const box = button.getBoundingClientRect();
    if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) return;
    done = event.timeStamp; act();
  });
  button.addEventListener('click', event => { if (event.timeStamp - done > GAME.controls.clickGap * 1000) act(); });
}

class Screens {
  constructor(choices, act) {
    this.choices = choices; this.act = act; this.shown = 'loading'; this.toastEnds = 0; this.texts = new Map();
    this.game = byId('game');
    for (const button of document.querySelectorAll('[data-press]')) onPress(button, () => act(button.dataset.press));
    for (const [name, spec] of Object.entries(CARS)) byId('cars').append(this.pick('car', name, [['name', spec.words.short]]));
    for (const input of document.querySelectorAll('#panel input[type=radio]')) this.bind(input);
    const full = byId('fullscreen'), root = document.documentElement;
    full.hidden = !(document.fullscreenEnabled && root.requestFullscreen);
    full.addEventListener('click', () => { (document.fullscreenElement ? document.exitFullscreen() : root.requestFullscreen({ navigationUI: 'hide' })).catch(() => { full.hidden = true; }); });
    document.addEventListener('fullscreenchange', () => { full.textContent = document.fullscreenElement ? 'Leave full screen' : 'Full screen'; });
    byId('drive').addEventListener('click', () => act('drive'));
    byId('settings').addEventListener('click', () => act('settings'));
    for (const id of ['garage', 'to-garage']) byId(id).addEventListener('click', () => act('garage'));
    byId('bay-drive').addEventListener('click', () => act('drive'));
    byId('bay-done').addEventListener('click', () => act('pause'));
    byId('resume').addEventListener('click', () => act('pause'));
    byId('restart').addEventListener('click', () => act('restart'));
    byId('change').addEventListener('click', () => act('cars'));
    this.setHands(matchMedia('(pointer: coarse)').matches ? 'touch' : 'keys');
    this.setSteering(choices.get('steering')); this.setGears(choices.get('gears'));
  }

  bind(input) {
    input.checked = this.choices.get(input.name) === input.value;
    input.addEventListener('change', () => { if (input.checked) this.choices.set(input.name, input.value); });
  }
  // One thing to choose from: a radio button and some spans, each given as [class, words, background].
  pick(what, value, parts) {
    const label = document.createElement('label'), input = document.createElement('input');
    input.type = 'radio'; input.name = what; input.value = value; this.bind(input); label.append(input);
    for (const [kind, words, color] of parts) { const span = document.createElement('span'); span.className = kind; if (words) span.textContent = words; if (color) span.style.background = color; label.append(span); }
    return label;
  }

  // The name, the line under it and the paints of the chosen car. The style sheet does the rest, by data-car.
  useCar(name) {
    if (this.game.dataset.car === name) return;
    const { words } = CARS[name];
    this.game.dataset.car = name;
    this.write('car-name', words.name); this.write('car-tip', words.tip);
    this.showPaints();
  }
  // The car's own paints, and the garage's if it wears one of those.
  showPaints() {
    const { car } = this.game.dataset, now = this.choices.paints[car], box = byId('paints');
    for (const old of box.querySelectorAll('label')) old.remove();
    for (const [id, paint] of Object.entries(PAINTS[car])) if (id in CARS[car].paints || id === now) box.append(this.pick('paint', id, [['dot', '', paint.color], ['name', paint.name]]));
  }

  // What became of the car in the garage, in place of the line under its name.
  showTuned(spec) {
    const { car } = this.game.dataset, [power, weight] = [Figures.power(spec), spec.drive.mass].map(value => Math.round(value).toLocaleString('en'));
    this.write('car-line', drivesOtherwise(car, spec) ? `Tuned in your garage: ${power} hp and ${weight} kg.` : CARS[car].words.line);
    this.showPaints();
  }
  busy(on) { for (const id of ['garage', 'to-garage']) byId(id).textContent = on ? 'Opening' : 'Garage'; }

  // What the player drives with: touch, keys or pad (a real controller).
  setHands(kind) { this.hands = kind; for (const each of ['touch', 'keys', 'pad']) this.game.classList.toggle(`with-${each}`, kind === each); }
  get touch() { return this.hands === 'touch'; }
  get help() { return byId(`help-${this.hands}`).textContent; }
  setSteering(way) { this.game.classList.toggle('with-arrows', way === 'arrows'); this.game.classList.toggle('with-stick', way === 'gamepad'); }

  // For a controller: the choice moves to the nearest button that way. In the garage it leaves the parts only past the last one of them.
  get screen() { return byId({ start: 'start', garage: 'bay', menu: 'panel', settings: 'panel' }[this.shown]); }
  get first() { return byId({ start: 'drive', garage: 'page-0', menu: 'resume', settings: 'resume' }[this.shown]); }
  get chosen() { const { activeElement } = document; return activeElement && activeElement !== this.screen && activeElement.matches('button, input') && this.screen.contains(activeElement) ? activeElement : null; }
  move(x, y) {
    const from = this.chosen, shelf = byId('shelf'), inside = shelf.contains(from);
    if (!from) { this.first.focus(); return; }
    const box = from.getBoundingClientRect(), view = shelf.getBoundingClientRect(), at = [(box.left + box.right) / 2, (box.top + box.bottom) / 2];
    const nearest = among => {
      let found = null, closest = Infinity;
      for (const each of among) {
        const to = each.getBoundingClientRect();
        if (each === from || !to.width || each.hasAttribute('data-by-hand')) continue;
        const ahead = x ? (x > 0 ? to.left - box.right : box.left - to.right) : (y > 0 ? to.top - box.bottom : box.top - to.bottom);
        const centre = [(to.left + to.right) / 2, (to.top + to.bottom) / 2], past = x ? (centre[0] - at[0]) * x : (centre[1] - at[1]) * y;
        if (past <= 0 || ahead < -Math.min(x ? to.width : to.height, x ? box.width : box.height) / 2) continue;
        const aside = x ? Math.max(0, to.top - box.bottom, box.top - to.bottom) + Math.abs(centre[1] - at[1]) * GAME.gamepad.middles : Math.max(0, to.left - box.right, box.left - to.right) + Math.abs(centre[0] - at[0]) * GAME.gamepad.middles;
        const far = Math.max(0, ahead) + aside * GAME.gamepad.aside;
        if (far < closest) { closest = far; found = each; }
      }
      return found;
    };
    const all = [...this.screen.querySelectorAll('button, input')], parts = all.filter(each => shelf.contains(each)), rest = all.filter(each => !shelf.contains(each));
    const seen = parts.filter(each => { const to = each.getBoundingClientRect(); return to.bottom > view.top && to.top < view.bottom; });
    const next = (inside && nearest(parts)) || nearest(inside ? rest : rest.concat(seen));
    if (next) { next.focus(); next.scrollIntoView({ block: 'nearest' }); }
  }
  press() {
    const { chosen } = this;
    if (!chosen) { this.first.focus(); return; }
    // picking a car or a part puts new things on the screen, so the choice finds its place again
    const { name, value, id } = chosen;
    chosen.click();
    if (!chosen.isConnected) { const again = name ? this.screen.querySelector(`input[name="${name}"][value="${value}"]`) : byId(id); if (again) again.focus(); }
  }
  setInside(on) { this.game.classList.toggle('inside', on); }      // the cabin has its own dials
  setGears(way) { this.game.classList.toggle('with-gears', way === 'manual'); }

  loading(step, share) { byId('loading-step').textContent = step; byId('loading-bar').style.transform = `scaleX(${share})`; }
  failed(message) { this.show('loading'); byId('loading').classList.add('failed'); byId('loading-step').textContent = message; byId('reload').hidden = false; byId('reload').onclick = () => location.reload(); }

  // name: loading, start, garage, drive, menu (paused) or settings (from the start screen)
  show(name) {
    this.shown = name;
    this.game.dataset.screen = name;
    const visible = { loading: ['loading'], start: ['start'], garage: ['bay'], drive: ['hud', 'touch'], menu: ['hud', 'panel'], settings: ['panel'] }[name];
    for (const id of ['loading', 'start', 'bay', 'hud', 'touch', 'panel']) byId(id).hidden = !visible.includes(id);
    byId('panel-title').textContent = name === 'menu' ? 'Paused' : 'Settings';
    byId('resume').textContent = name === 'menu' ? 'Drive on' : 'Done';
    byId('restart').hidden = byId('change').hidden = byId('to-garage').hidden = name !== 'menu';
    if (name === 'menu' || name === 'settings') { byId('panel').scrollTop = 0; byId('resume').focus({ preventScroll: true }); }
    else if ((name === 'start' || name === 'garage') && !this.touch) byId(name === 'start' ? 'drive' : 'page-0').focus({ preventScroll: true });
    else if (document.activeElement && document.activeElement !== document.body) document.activeElement.blur();
  }

  // Only touch the page when the words change.
  write(id, text) { if (this.texts.get(id) === text) return; this.texts.set(id, text); byId(id).textContent = text; }

  toast(text, seconds, now) { this.write('toast', text); byId('toast').classList.add('shown'); this.toastEnds = now + seconds; }
  clearToast() { this.toastEnds = 0; byId('toast').classList.remove('shown'); }

  update(now, laps) {
    this.write('lap-number', laps.wrongWay ? 'Wrong way' : `Lap ${laps.number}`);
    this.write('lap-time', Laps.show(laps.time));
    this.write('lap-best', this.choices.best ? Laps.show(this.choices.best) : 'none yet');
    if (this.toastEnds && now > this.toastEnds) this.clearToast();
  }

  // The road seen from above, north up, with a dot for the car.
  drawMap(track) {
    const map = byId('map'), points = [];
    let x0 = Infinity, x1 = -Infinity, z0 = Infinity, z1 = -Infinity;
    for (let i = 0; i < track.count; i += GAME.map.every) {
      const x = track.x[i], z = track.z[i];
      points.push(`${x.toFixed(0)} ${z.toFixed(0)}`);
      x0 = Math.min(x0, x); x1 = Math.max(x1, x); z0 = Math.min(z0, z); z1 = Math.max(z1, z);
    }
    const { room, line } = GAME.map;
    map.setAttribute('viewBox', `${(x0 - room).toFixed(0)} ${(z0 - room).toFixed(0)} ${(x1 - x0 + room * 2).toFixed(0)} ${(z1 - z0 + room * 2).toFixed(0)}`);
    for (const id of ['map-edge', 'map-road']) byId(id).setAttribute('d', `M${points.join('L')}Z`);
    const a = track.pose(GAME.road.start, line), b = track.pose(GAME.road.start, -line);
    byId('map-start').setAttribute('d', `M${a.x.toFixed(0)} ${a.z.toFixed(0)}L${b.x.toFixed(0)} ${b.z.toFixed(0)}`);
    this.mapCar = byId('map-car');
  }
  moveMap(x, z, heading) { this.mapCar.setAttribute('transform', `translate(${x.toFixed(1)} ${z.toFixed(1)}) rotate(${(180 - heading * 180 / Math.PI).toFixed(0)})`); }
}
