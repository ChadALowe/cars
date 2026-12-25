// Starts everything and runs the frames.

// Makes the picture coarser when frames take too long, and finer again when there is time to spare.
class Sharpness {
  constructor(apply) { this.apply = apply; this.share = 1; this.sum = 0; this.frames = 0; this.patience = GAME.screen.settle; this.calm = 0; this.before = null; this.useless = 0; this.fixed = false; }
  measure(gap) {
    const S = GAME.screen;
    if (this.fixed || gap >= S.longestFrame) return;
    this.sum += gap; this.calm += gap; this.frames++;
    if (this.frames < S.measure) return;
    const time = this.sum / this.frames;
    this.sum = this.frames = 0;
    if (this.before && time > this.before.time * (1 - S.gain)) {        // the last step down didn't help: the picture isn't what takes the time
      this.useless++;
      if (this.useless > 1) { this.fixed = true; this.change(this.before.first); return; }
    } else if (this.before) this.useless = 0;
    const first = this.before && this.useless ? this.before.first : this.share;
    this.before = null;
    if (time > S.slowFrame && this.share > S.coarsest) {
      if (this.calm < this.patience) this.patience = Math.min(GAME.screen.longestWait, this.patience * 2);   // went up too soon last time
      this.before = { time, first }; this.calm = 0;
      this.change(Math.max(S.coarsest, this.share * S.stepDown));
    } else if (time < S.fastFrame && this.share < 1 && this.calm > this.patience) this.change(Math.min(1, this.share * S.stepUp));
  }
  change(share) { this.share = share; this.apply(); }
}

async function start(saved) {
  const choices = new Choices(saved && saved.choices), S = GAME.screen, calm = matchMedia('(prefers-reduced-motion: reduce)');
  let mode = 'loading', stale = true, now = 0, helped = false, padHelped = false, lastKnock = -1;
  const ui = new Screens(choices, act);
  const canvas = byId('view');
  let renderer;
  try { renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' }); }
  catch { ui.failed("This browser can't show 3D graphics. Try another browser, or turn on hardware acceleration in its settings."); return; }
  renderer.toneMapping = THREE.NeutralToneMapping; renderer.toneMappingExposure = GAME.light.exposure;
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFShadowMap;
  canvas.addEventListener('webglcontextlost', () => { mode = 'lost'; ui.failed('The phone took the graphics back for something else.'); });

  const scene = new THREE.Scene(), eye = new THREE.PerspectiveCamera();
  let steps = 0;
  // Let the browser show what has changed on the page before the next piece of work.
  const shown = () => new Promise(done => { const t = setTimeout(done, 120); requestAnimationFrame(() => { clearTimeout(t); setTimeout(done, 0); }); });
  const tell = async name => { ui.loading(name, ++steps / 6); await shown(); };
  const world = await buildWorld(renderer, scene, tell);
  await tell('Fetching the car');
  const { place: road, track, land, solids, loose, verge } = world;
  const camera = new CarCamera(eye, land), laps = new Laps(track), sound = new Sound(), backfire = new Backfire(strength => sound.pop(strength));
  const skids = new SkidMarks(scene, land), puffs = new Puffs(scene), dials = new ScreenDials(byId('dials'));
  const input = new Input(act, { start: () => { camera.look.held = true; }, move: (x, y) => { camera.drag(x, y); stale = true; }, end: () => { camera.look.held = false; } }, takeUp);
  addEventListener('pointerdown', event => { if (event.pointerType === 'touch') input.used('touch'); }, true);
  const coarse = matchMedia('(pointer: coarse)');
  const controller = input.pad = new Controller({
    act: what => {
      if (what === 'start') act(mode === 'start' || mode === 'garage' ? 'drive' : 'pause');
      else if (what !== 'back') act(what);
      else if (mode !== 'start') act('pause');
    },
    menu: { move: (x, y) => ui.move(x, y), press: () => ui.press() },
    look: (x, y) => { camera.drag(-x, -y); stale = true; },
    used: () => takeUp('pad'),
    gone: () => { if (ui.hands !== 'pad') return; takeUp(coarse.matches ? 'touch' : 'keys'); if (mode === 'drive') go('menu'); }
  });
  // The player has taken something else in hand: fingers, keys or a controller.
  function takeUp(kind) {
    controller.inHand = kind === 'pad';
    if (ui.hands === kind) return;
    ui.setHands(kind); layout();
    if (kind !== 'pad') return;
    if (mode === 'drive') { if (!padHelped) { padHelped = true; ui.toast(ui.help, GAME.messages.help, now); } }
    else if (!ui.chosen) ui.first.focus();
  }
  const hit = { x: 0, z: 0, nx: 0, nz: 0, deep: 0 }, place = { i: 0, j: 0, t: 0, s: 0, side: 0, gap: 0 }, hard = GAME.solids;
  const fixedHit = { bounce: hard.bounce, rub: hard.rub }, railHit = { bounce: hard.bounce, rub: hard.railRub };
  const sharpness = new Sharpness(resize);

  // The cars. One is unpacked when it is first picked, then kept. `stand` is the car as it stands in the garage, `car` the same one on the road.
  const views = {}, figures = new Figures(), revs = { held: false, left: 0, byPad: false };
  let car, view, stand = null, room = null, faces = null, changing = null;
  function useCar(name) {
    const fresh = !views[name];
    if (fresh) views[name] = new CarView(name, road);
    if (view) view.show(false);
    view = views[name];
    view.show(true);
    ui.useCar(name);
    fit(); toGrid(); ui.showTuned(car.spec);
    if (fresh) { view.setInside(true); render(1 / 60); view.setInside(false); }      // draw all its parts once, so the first change of view doesn't stutter
  }
  // Put on the parts that were chosen, and make the car drive as it should with them.
  function fit() {
    const name = choices.get('car'), spec = tuned(name, choices.tune);
    car = new Car(land, spec);
    view.fit(spec, choices.tune);
    camera.useCar(spec); dials.useCar(spec); sound.useCar(spec); backfire.useCar(spec, view);
    for (const setting of ['paint', 'gears', 'aids', 'lights']) apply(setting, choices.get(setting));
    if (faces !== spec.dials) { faces = spec.dials; apply('units', choices.get('units')); }
    if (mode === 'garage') park(spec);
  }

  // Stand the car in the garage as it is now, and work out what it can do.
  function park(spec) {
    const name = choices.get('car'), units = choices.get('units'), show = (now, standard) => { bay.showFigures(now, standard, units); stale = true; };
    stand = new Car(FLAT, spec); stand.automatic = false; stand.gear = 0;
    view.update(stand, 1); room.show(view, spec);
    figures.ask(name, CARS[name], units, standard => { if (drivesOtherwise(name, spec)) figures.ask(`${name} ${JSON.stringify(choices.tune)}`, spec, units, now => show(now, standard)); else show(standard, standard); });
  }
  async function openGarage() {
    try {
      if (!room) { ui.busy(true); await shown(); room = new Room(renderer, scene.fog); }
      go('garage');
    } finally { ui.busy(false); }
  }
  // In there the engine runs only while it is revved, and a moment longer.
  function idle(gap) {
    figures.update();
    if (revs.held) revs.left = GARAGE.rev.after;
    else if (revs.left > 0) revs.left = Math.max(0, revs.left - gap); else return;
    stand.controls.gas = revs.held ? 1 : 0;
    const count = Math.max(1, Math.ceil(gap * GAME.physics.stepsPerSecond));
    for (let i = 0; i < count; i++) stand.step(gap / count);
    backfire.update(stand, gap);
    sound.update(stand, { quiet: revs.left === 0, inside: false });
  }
  const bay = new GarageScreen({ get: name => choices.get(name), pick: (...what) => ui.pick(...what) }, {
    turn: (place, atOnce) => { camera.show(place || GARAGE.kitView, { atOnce: atOnce || calm.matches, drift: !place && !calm.matches }); stale = true; },
    rev: on => { if (on) sound.start(); revs.held = on; stale = true; },
    colored: () => view.colored,
  });

  async function changeCar(name) {
    ui.useCar(name);                                          // the words and colours change at once, the car a moment later
    await shown();
    if (choices.get('car') === name) { useCar(name); layout(); changing = null; }      // else another one has been picked meanwhile
  }

  function putOnRoad(s) {
    const at = track.pose(s, -GAME.road.lane);
    car.place(at.x, at.y, at.z, at.heading);
    camera.snap();
  }
  function toGrid() { loose.reset(); skids.clear(); laps.reset(); backfire.clear(); putOnRoad(GAME.road.start - GAME.road.grid); input.release(); }
  function rescue(message) {
    track.locate(car.pos[0], car.pos[2], place);
    putOnRoad(place.s);
    if (message) ui.toast(message, GAME.messages.short, now);
  }

  // Everything a button or key can ask for.
  function act(what) {
    stale = true;
    if (changing) { changing.then(() => act(what)); return; }
    if (what === 'drive') { sound.start(); go('drive'); if (ui.hands === 'pad' ? !padHelped : !helped) { helped = true; if (ui.hands === 'pad') padHelped = true; ui.toast(ui.help, GAME.messages.help, now); } }
    else if (what === 'settings') go('settings');
    else if (what === 'garage') { sound.start(); changing = openGarage().finally(() => { changing = null; }); }
    else if (what === 'pause') {
      if (mode === 'drive') go('menu');
      else if (mode === 'menu') { sound.start(); go('drive'); }
      else if (mode === 'settings' || mode === 'garage') go('start');
    }
    else if (what === 'restart') { toGrid(); sound.start(); go('drive'); ui.clearToast(); }
    else if (what === 'cars') { toGrid(); ui.clearToast(); go('start'); }
    else if (mode !== 'drive') return;
    else if (what === 'view') { const inside = camera.next() === 'cockpit'; view.setInside(inside); ui.setInside(inside); }
    else if (what === 'reset') rescue();
    else if (what === 'lights') choices.set('lights', choices.get('lights') === 'on' ? 'off' : 'on');
    else if (what === 'shiftUp' || what === 'shiftDown') { if (!car.automatic) car.shiftBy(what === 'shiftUp' ? 1 : -1); }
  }
  function go(name) {
    const was = mode;
    mode = name; input.live = name === 'drive'; stale = true;
    if (name !== 'drive') { input.release(); sound.update(car, { quiet: true, inside: false }); }
    if (was === 'garage' && name !== 'garage') { revs.held = false; revs.left = 0; view.enter(road); camera.leave(); toGrid(); }
    if (name === 'garage') { view.enter(room.place); backfire.clear(); bay.enter(); park(car.spec); }
    view.setInside((name === 'drive' || name === 'menu') && camera.view === 'cockpit');
    if (name === 'start') ui.showTuned(car.spec);
    ui.show(name);
    layout();
  }

  // In the garage the gas trigger revs the engine, and so does holding the button on it.
  function revByPad() {
    const on = controller.gas > 0 || (controller.pressing && ui.chosen === byId('bay-rev'));
    if (on !== revs.byPad) { revs.byPad = on; bay.press(on); }
  }

  function apply(name, value) {
    stale = true;
    if (name === 'car') changing = changeCar(value);
    else if (name === 'paint') view.setPaint(PAINTS[choices.get('car')][value]);
    else if (name === 'kit' || name in choices.tune) { fit(); if (mode !== 'garage') toGrid(); }
    else if (name === 'units') { view.setFaces(value); dials.resize(value); }
    else if (name === 'gears') { car.automatic = value === 'automatic'; if (car.automatic && car.gear === 0) car.shift(1); ui.setGears(value); }
    else if (name === 'steering') { ui.setSteering(value); input.release(); input.stick = value === 'gamepad'; layout(); }
    else if (name === 'aids') car.aids = value === 'on';
    else if (name === 'sound') sound.on = value === 'on';
    else if (name === 'lights') { view.lightsOn = value === 'on'; for (const box of document.querySelectorAll('input[name=lights]')) box.checked = box.value === value; }
  }

  function resize() {
    const wide = canvas.clientWidth || innerWidth, high = canvas.clientHeight || innerHeight;
    renderer.setPixelRatio(Math.min(devicePixelRatio || 1, S.sharpest) * sharpness.share);
    renderer.setSize(wide, high, false);
    stale = true;
  }
  function layout() {
    resize();
    const tall = innerWidth < innerHeight, shift = GAME.camera.shift;
    if (mode === 'drive' || mode === 'menu') camera.shift = !ui.touch ? shift.driveKeys : tall ? shift.driveTall : shift.driveWide;
    else if (mode === 'start') {                              // the car stands where the title and the card leave room for it
      const title = document.querySelector('#start header').getBoundingClientRect(), card = document.querySelector('#start .grille').getBoundingClientRect();
      camera.shift = tall ? [0, 1 - 2 * lerp(title.bottom, card.top, shift.startDown) / innerHeight] : [card.right / innerWidth, shift.startUp];
    }
    else if (mode === 'garage') {                             // and here in what the figures and the parts leave free
      const top = byId('figures').getBoundingClientRect().bottom, card = document.querySelector('#bay .grille').getBoundingClientRect();
      camera.shift = tall ? [0, 1 - (top + card.top) / innerHeight] : [card.right / innerWidth, -top / innerHeight];
    }
    dials.resize(choices.get('units'));
  }

  function knock(speed, sharp) {
    const K = GAME.sound.knock;
    if (speed < K.from || now - lastKnock < K.gap) return;
    lastKnock = now;
    const force = clamp((speed - K.from) / (K.full - K.from), K.faintest, 1);
    sound.knock(force, sharp); camera.jolt(force * GAME.camera.knockShake); controller.rumble(force);
  }

  function drive(gap) {
    input.update(gap, car.controls);
    const count = Math.max(1, Math.ceil(gap * GAME.physics.stepsPerSecond)), dt = gap / count, K = GAME.sound.knock;
    for (let i = 0; i < count; i++) {
      car.step(dt);
      for (const bar of solids.near(car.pos[0], car.pos[2])) {
        if (!car.touches(bar.ax, bar.az, bar.bx, bar.bz, bar.r, hit)) continue;
        const speed = car.knock(hit.x, hit.z, hit.nx, hit.nz, hit.deep, bar.kind === 'rail' ? railHit : fixedHit);
        car.scrape = Math.max(car.scrape, clamp(Math.abs(car.speed) / GAME.sound.scrape.full, 0, 1));
        knock(speed, bar.kind === 'rail' ? K.rail : K.wall);
      }
      loose.collide(car, hit, (item, speed) => knock(speed * Math.min(1, item.kind.mass / K.fullMass), item.kind.mass > K.softMass ? K.soft : K.light));
    }
    loose.update(gap);
    skids.update(car); puffs.fromCar(car, gap); backfire.update(car, gap);

    track.locate(car.pos[0], car.pos[2], place);
    const forward = car.vel[0] * track.dx[place.i] + car.vel[2] * track.dz[place.i], lap = laps.update(place.s, place.side, forward, gap);
    if (lap && lap.counts) {
      const best = !choices.best || lap.time < choices.best;
      if (best) { choices.best = lap.time; choices.keep(); }
      ui.toast(`${Laps.show(lap.time)}${best ? ', your best lap' : ''}`, GAME.messages.lap, now);
    } else if (lap) ui.toast("That lap doesn't count, part of the road was skipped", GAME.messages.short, now);

    const edge = Math.min(car.pos[0] - land.x0, car.pos[2] - land.z0, land.x0 + land.size - car.pos[0], land.z0 + land.size - car.pos[2]);
    if (car.flipped > GAME.rescue.flippedFor) rescue('Back on its wheels');
    else if (!(edge > GAME.rescue.edge)) rescue("That's as far as the land goes");

    const speed = Math.abs(car.speed) * (choices.get('units') === 'mph' ? 2.236936 : 3.6);
    const gear = car.gear < 0 ? 'R' : String(car.gear), engine = { rpm: car.rpm, wild: car.engine.wild, boost: car.engine.boost * car.setup.engine.turbo.bar };
    if (camera.view === 'cockpit') view.showDials(speed, gear, choices.get('units'), engine); else dials.draw(speed, gear, engine);
    ui.update(now, laps); ui.moveMap(car.pos[0], car.pos[2], car.heading);
    sound.hornDown = input.horn;
    sound.update(car, { quiet: false, inside: camera.view === 'cockpit' });
  }

  function render(gap) {
    if (mode === 'garage') {
      view.update(stand, gap);
      camera.update(gap, stand, false, canvas.width / canvas.height);
      room.update(eye.position);
      renderer.render(room.scene, eye);
      return;
    }
    view.update(car, gap);
    camera.update(gap, car, mode === 'drive' || mode === 'menu', canvas.width / canvas.height);
    puffs.update(gap, canvas.height, eye.fov);
    verge.update(eye.position);
    renderer.render(scene, eye);
  }

  let last = 0;
  function frame(time) {
    requestAnimationFrame(frame);
    const gap = Math.min((time - last) / 1000, S.longestFrame);
    last = time;
    if (gap <= 0 || document.hidden || mode === 'loading' || mode === 'lost') return;
    controller.poll(gap, mode === 'drive');
    if (mode === 'garage') { revByPad(); idle(gap); }
    const still = mode === 'menu' || ((mode === 'start' || mode === 'settings' || (mode === 'garage' && !revs.left)) && calm.matches);
    if (still && !stale) return;
    stale = false;
    if (mode !== 'menu') { now += gap; clock.value = now; }
    if (mode === 'drive') drive(gap);
    render(mode === 'menu' ? 0 : still ? 1e-4 : gap);
    if (mode === 'drive') sharpness.measure(gap);
  }

  ui.drawMap(track);
  await tell('Warming up');
  useCar(choices.get('car'));
  for (const name of ['steering', 'sound']) apply(name, choices.get(name));
  choices.listeners.push(apply);
  go('start');
  render(1 / 60);
  requestAnimationFrame(time => { last = time; requestAnimationFrame(frame); });

  addEventListener('resize', layout);
  document.addEventListener('visibilitychange', () => {
    if (document.hidden && mode === 'drive') go('menu');
    if (document.hidden) bay.press(false);
    if (sound.context && document.hidden) sound.context.suspend().catch(() => {});
  });
  const hot = window.claude && window.claude.hot;
  if (hot && hot.snapshot) hot.snapshot(() => ({ choices: choices.all }));
  // for tests and for the curious
  window.golf = { clock, puffs, camera, input, laps, world, sound, choices, ui, renderer, sharpness, eye, backfire, act, drive, rescue, putOnRoad, bay, figures, revs, get room() { return room; }, get stand() { return stand; }, get mode() { return mode; }, get car() { return car; }, get view() { return view; } };
}

(function begin() {
  const run = saved => start(saved).catch(problem => { console.error(problem); byId('loading-step').textContent = `Something went wrong while loading: ${problem.message}`; byId('reload').hidden = false; byId('reload').onclick = () => location.reload(); });
  const hot = window.claude && window.claude.hot;
  if (hot && hot.ready) hot.ready(run); else run(hot && hot.data);
})();
