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
    this.setTouch(matchMedia('(pointer: coarse)').matches);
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

  setTouch(on) { this.touch = on; this.game.classList.toggle('with-touch', on); }
  setSteering(way) { this.game.classList.toggle('with-arrows', way === 'arrows'); }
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
