// Turns thumbs and keys into steering and pedals.
class Input {
  // `act` receives one-off presses: view, reset, pause, lights, shiftUp, shiftDown. `look` receives drags over the scene.
  constructor(act, look, used) {
    this.act = act; this.look = look; this.used = used;      // used('touch' | 'keys') tells which kind of controls the player has their hands on
    this.keys = new Set(); this.held = new Map();            // held: pointer id -> what that finger is on
    this.thumb = { id: null, from: 0, value: 0 };
    this.steer = 0; this.gas = 0; this.brake = 0; this.hand = 0; this.horn = false; this.live = false;
    this.wheel = document.getElementById('wheel');
    this.bindKeys(); this.bindWheel(); this.bindButtons(); this.bindScene();
  }

  static get keyNames() {
    return { ArrowUp: 'gas', KeyW: 'gas', ArrowDown: 'brake', KeyS: 'brake', ArrowLeft: 'left', KeyA: 'left', ArrowRight: 'right', KeyD: 'right', Space: 'hand', KeyH: 'horn' };
  }
  static get pressNames() {
    return { KeyC: 'view', KeyR: 'reset', KeyP: 'pause', Escape: 'pause', KeyL: 'lights', KeyE: 'shiftUp', KeyQ: 'shiftDown' };
  }

  bindKeys() {
    addEventListener('keydown', event => {
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      const hold = Input.keyNames[event.code], press = Input.pressNames[event.code];
      if (press === 'pause' && !event.repeat) { this.act(press); return; }
      if (!this.live || (!hold && !press)) return;
      event.preventDefault();
      this.used('keys');
      if (hold) this.keys.add(hold); else if (!event.repeat) this.act(press);
    });
    addEventListener('keyup', event => { this.keys.delete(Input.keyNames[event.code]); });
    addEventListener('blur', () => this.release());
  }

  // Slide a thumb anywhere in the left-hand area; the starting point is the middle.
  bindWheel() {
    const zone = document.getElementById('steer'), thumb = this.thumb;
    zone.addEventListener('pointerdown', event => {
      if (thumb.id !== null) return;
      event.preventDefault();
      // carry on from wherever the wheel is, so putting a thumb back down never jerks the car
      thumb.value = Math.sign(this.steer) * Math.abs(this.steer) ** (1 / GAME.controls.thumbCurve);
      thumb.id = event.pointerId; thumb.from = event.clientX - thumb.value * this.range(); thumb.moved = false;
      zone.setPointerCapture(event.pointerId);
      const box = this.wheel.getBoundingClientRect(), middle = Math.hypot(event.clientX - box.left - box.width / 2, event.clientY - box.top - box.height / 2) < box.width * GAME.controls.hornSize;
      thumb.horn = middle; thumb.time = event.timeStamp;
    });
    zone.addEventListener('pointermove', event => {
      if (event.pointerId !== thumb.id) return;
      const range = this.range(), raw = (event.clientX - thumb.from) / range;
      // past full lock the middle follows the thumb, so turning back works at once
      if (raw > 1) thumb.from = event.clientX - range; else if (raw < -1) thumb.from = event.clientX + range;
      thumb.value = clamp(raw, -1, 1);
      if (Math.abs(raw) > GAME.controls.tapSlack) { thumb.moved = true; this.steered = true; }
    });
    const end = event => {
      if (event.pointerId !== thumb.id) return;
      if (thumb.horn && !thumb.moved && event.timeStamp - thumb.time < GAME.controls.hornTap * 1000) this.toot = GAME.controls.hornTime;     // a tap on the middle sounds the horn
      thumb.id = null; thumb.value = 0;
    };
    zone.addEventListener('pointerup', end); zone.addEventListener('pointercancel', end); zone.addEventListener('lostpointercapture', end);
  }
  range() { const C = GAME.controls; return C.thumbRange * clamp(Math.min(innerWidth, innerHeight) / C.thumbScreen, C.thumbScale[0], C.thumbScale[1]); }

  // Pedals and buttons share one handler, so a thumb can roll from gas to brake without lifting.
  bindButtons() {
    const zone = document.getElementById('touch'), names = ['gas', 'brake', 'hand', 'left', 'right'], parts = names.map(name => [name, document.getElementById(`touch-${name}`)]);
    // the control under a finger, or the closest one if it only just misses
    const under = (x, y, among = names) => {
      let found = null, closest = GAME.controls.pedalSlack;
      for (const [name, part] of parts) {
        const box = part.getBoundingClientRect();
        if (!box.width || !among.includes(name)) continue;
        const outside = Math.max(box.left - x, x - box.right, box.top - y, y - box.bottom);
        if (outside < closest) { closest = outside; found = name; }
      }
      return found;
    };
    const show = () => { const on = new Set(this.held.values()); for (const [name, part] of parts) part.classList.toggle('pressed', on.has(name)); };
    zone.addEventListener('pointerdown', event => {
      if (event.target.closest('#steer, [data-press]')) return;
      const name = under(event.clientX, event.clientY);
      if (!name) return;
      event.preventDefault();
      this.held.set(event.pointerId, name); zone.setPointerCapture(event.pointerId); show();
    });
    zone.addEventListener('pointermove', event => {
      const now = this.held.get(event.pointerId);
      if (!now) return;
      // rolling works between the pedals, and between the steering arrows
      const pair = [['gas', 'brake'], ['left', 'right'], ['hand']].find(set => set.includes(now)), name = under(event.clientX, event.clientY, pair);
      if (name && name !== now) { this.held.set(event.pointerId, name); show(); }
    });
    const end = event => { if (this.held.delete(event.pointerId)) show(); };
    zone.addEventListener('pointerup', end); zone.addEventListener('pointercancel', end); zone.addEventListener('lostpointercapture', end);
    this.showHeld = show;
  }

  bindScene() {
    const scene = document.getElementById('view'); let id = null, x = 0, y = 0;
    scene.addEventListener('pointerdown', event => { if (id !== null) return; id = event.pointerId; x = event.clientX; y = event.clientY; scene.setPointerCapture(id); this.look.start(); });
    scene.addEventListener('pointermove', event => { if (event.pointerId !== id) return; this.look.move(event.clientX - x, event.clientY - y); x = event.clientX; y = event.clientY; });
    const end = event => { if (event.pointerId === id) { id = null; this.look.end(); } };
    scene.addEventListener('pointerup', end); scene.addEventListener('pointercancel', end);
    for (const type of ['contextmenu', 'gesturestart', 'dblclick']) document.addEventListener(type, event => event.preventDefault());
  }

  release() { this.keys.clear(); this.held.clear(); this.thumb.id = null; this.thumb.value = 0; this.showHeld(); }

  // Smooth everything a little: thumbs jump, pedals are on or off, feet and hands are not.
  update(dt, controls) {
    const C = GAME.controls, on = new Set(this.held.values()), down = name => this.keys.has(name) || on.has(name);
    const buttons = (down('right') ? 1 : 0) - (down('left') ? 1 : 0), thumb = Math.sign(this.thumb.value) * Math.abs(this.thumb.value) ** C.thumbCurve;
    if (this.thumb.id !== null) this.steer = ease(this.steer, thumb, C.thumbFollow, dt);
    else if (buttons) this.steer = approach(this.steer, buttons, (this.steer * buttons < 0 ? C.buttonReturn : C.buttonTurn) * dt);
    else this.steer = approach(this.steer, 0, C.buttonReturn * dt);
    this.gas = approach(this.gas, down('gas') ? 1 : 0, dt / (down('gas') ? C.gasTime : C.liftTime));
    this.brake = approach(this.brake, down('brake') ? 1 : 0, dt / (down('brake') ? C.brakeTime : C.liftTime));
    this.hand = down('hand') ? 1 : 0;
    this.toot = Math.max(0, (this.toot || 0) - dt);
    this.horn = this.keys.has('horn') || this.toot > 0;
    controls.steer = this.steer; controls.gas = this.gas; controls.brake = this.brake; controls.hand = this.hand;
    this.wheel.style.transform = `rotate(${(this.steer * C.wheelTurn).toFixed(1)}deg)`;
  }
}
