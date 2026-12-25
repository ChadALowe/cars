// A game controller, wired or over Bluetooth. Browsers don't announce its buttons, so it is read once for every picture.
class Controller {
  // `act` receives one-off presses like Input's, and also start and back. `menu` moves the choice on the screens: { move(x, y), press() }.
  // `used` hears that the player has a controller in hand, `gone` that it went away.
  constructor({ act, menu, look, used, gone }) {
    Object.assign(this, { act, menu, look, used, gone });
    this.names = Object.entries(GAME.gamepad.buttons).map(([name, at]) => [name, [at].flat()]);
    this.down = new Set(); this.old = new Set(); this.rest = new Set(); this.next = 0; this.wasDriving = false; this.inHand = false;
    this.clear();
    addEventListener('gamepaddisconnected', () => { if (this.pad && !this.find()) { this.clear(); this.pad = null; this.gone(); } });
  }
  clear() { this.steer = this.gas = this.brake = 0; this.horn = this.hand = this.pressing = this.byButton = false; }

  // The one played with last, or else the first. A page inside another one may not be allowed to ask.
  find() {
    let all = [];
    try { all = [...(navigator.getGamepads ? navigator.getGamepads() : [])].filter(pad => pad && pad.connected); } catch { this.barred = true; }
    const busy = pad => pad.buttons.some(button => button.pressed) || pad.axes.slice(0, 4).some(v => Math.abs(v) > GAME.gamepad.awake && Math.abs(v) <= 1);
    return all.find(pad => pad.index === this.index && busy(pad)) || all.find(busy) || all.find(pad => pad.index === this.index) || all[0];
  }

  // A stick's way from the middle, 0 to 1 past the loose bit there.
  stick(pad, at) {
    const { slack, full } = GAME.gamepad, v = pad.axes[at] || 0;
    return Math.sign(v) * clamp((Math.abs(v) - slack) / (full - slack), 0, 1);
  }

  poll(dt, driving) {
    if (this.barred) return;
    const pad = this.pad = this.find(), G = GAME.gamepad;
    if (!pad) return;
    const how = name => Math.max(...[G.buttons[name]].flat().map(i => (pad.buttons[i] ? Math.max(pad.buttons[i].value, pad.buttons[i].pressed ? G.pressed : 0) : 0)));
    [this.old, this.down] = [this.down, this.old]; this.down.clear();
    for (const [name] of this.names) if (how(name) > G.trigger) this.down.add(name);
    // what was held when the screen changed counts again only after letting go, so the press that starts a drive doesn't pull the handbrake
    if (driving !== this.wasDriving) { this.wasDriving = driving; for (const name of this.down) this.rest.add(name); }
    for (const name of this.rest) if (!this.down.has(name)) this.rest.delete(name);
    const held = name => this.down.has(name) && !this.rest.has(name), pressed = name => held(name) && !this.old.has(name);
    // the browser doesn't know every make. Of an unknown one the sticks may rest anywhere, so only its buttons tell that it is in use
    const known = pad.mapping === 'standard', x = this.stick(pad, G.steerAxis), y = this.stick(pad, G.upAxis), [lookX, lookY] = G.lookAxes.map(at => (known ? this.stick(pad, at) : 0));

    if (this.down.size || (known && (x || y || lookX || lookY))) {
      // on the menus the first press only says hello, and shows where the choice is
      if (!driving && !(this.inHand && pad.index === this.index)) for (const name of this.down) this.rest.add(name);
      this.index = pad.index; this.used();
    }
    if (!this.inHand) { this.clear(); return; }
    const pull = name => (held(name) ? clamp((how(name) - G.trigger) / (1 - G.trigger), 0, 1) : 0);
    this.gas = pull('gas'); this.brake = pull('brake'); this.hand = driving && held('hand'); this.horn = driving && held('horn'); this.pressing = !driving && held('press');
    this.steer = held('right') || held('left') ? (held('right') ? 1 : 0) - (held('left') ? 1 : 0) : Math.sign(x) * Math.abs(x) ** G.curve;
    this.byButton = held('right') || held('left');
    if (lookX || lookY) this.look(lookX * G.lookSpeed * dt, lookY * G.lookSpeed * dt);
    if (pressed('start')) this.act('start');
    else if (driving) { for (const name of ['view', 'reset', 'lights', 'shiftUp', 'shiftDown']) if (pressed(name)) this.act(name); }
    else this.choose(dt, x, y, held, pressed);
  }

  // On the other screens: a push moves on once, and goes on moving while it lasts.
  choose(dt, x, y, held, pressed) {
    const G = GAME.gamepad, side = (held('right') ? 1 : 0) - (held('left') ? 1 : 0) || (Math.abs(x) > G.push ? Math.sign(x) : 0), up = (held('down') ? 1 : 0) - (held('up') ? 1 : 0) || (Math.abs(y) > G.push ? Math.sign(y) : 0);
    this.next -= dt;
    if (!side && !up) { this.next = 0; this.moving = false; }
    else if (this.next <= 0) {
      if (Math.abs(y) > Math.abs(x) || (up && !side)) this.menu.move(0, up); else this.menu.move(side, 0);
      this.next = this.moving ? G.repeat : G.firstRepeat; this.moving = true;
    }
    if (pressed('press')) this.menu.press();
    else if (pressed('back')) this.act('back');
  }

  // A shake in the hands for a hit, where the controller and the browser can.
  rumble(force) {
    const motor = this.pad && this.inHand && this.pad.vibrationActuator, { time, strong, weak } = GAME.gamepad.rumble;
    if (motor && motor.playEffect) Promise.resolve(motor.playEffect('dual-rumble', { duration: time * 1000, strongMagnitude: force * strong, weakMagnitude: force * weak })).catch(() => {});
  }
}
