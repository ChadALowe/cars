// What a car can do, worked out by driving it with the game's own physics on a flat, empty road: a little in every frame, so that the garage stays smooth.
const FLAT = { at(x, z, out) { return Object.assign(out, { h: 0, nx: 0, ny: 1, nz: 0, kind: ASPHALT, s: 0, side: 0 }); } };
const HORSEPOWER = 735.49875, MPH = 0.44704, KMH = 1 / 3.6;

class Figures {
  constructor() { this.known = new Map(); this.work = null; }

  // `done` gets { power, weight, sprint, top, grip } for these settings, at once if they are known.
  ask(key, spec, units, done) {
    const name = `${key}|${units}`;
    this.work = null;
    if (this.known.has(name)) done(this.known.get(name));
    else this.work = { steps: this.measure(spec, units), finish: result => { this.known.set(name, result); done(result); } };
  }
  get busy() { return Boolean(this.work); }

  update() {
    const until = performance.now() + GARAGE.figures.perFrame;
    while (this.work && performance.now() < until) {
      const { value, done } = this.work.steps.next();
      if (done) { const { finish } = this.work; this.work = null; finish(value); }
    }
  }

  *measure(spec, units) {
    const F = GARAGE.figures, V = spec.drive, dt = 1 / GAME.physics.stepsPerSecond, unit = units === 'mph' ? MPH : KMH;
    const power = Figures.power(spec), top = Figures.top(spec) / unit;

    let car = new Car(FLAT, spec), sprint = 0, time = 0;
    const fast = (units === 'mph' ? F.sprintMph : F.sprint) * unit;
    car.controls.gas = 1;
    for (let i = 1; !sprint && time < F.patience; i++) {
      car.step(dt); time += dt;
      if (car.speed >= fast) sprint = time;
      if (i % 40 === 0) yield;
    }

    // round a wide bend, already up to speed, until it settles
    const bend = Math.min((units === 'mph' ? F.bendMph : F.bend) * unit, top * unit * 0.9);
    let pull = 0, count = 0;
    car = new Car(FLAT, spec);
    car.vel[2] = car.speed = bend;
    for (const wheel of car.wheels) wheel.speed = bend / car.radius;
    while (car.gear < V.gears.ratios.length && bend / car.radius * car.ratio() * RPM > lerp(V.gears.upEasy, V.gears.upHard, 0.5)) car.gear++;
    car.engine.speed = bend / car.radius * car.ratio();
    for (let i = 1, t = 0; t < F.settle + F.hold; i++, t += dt) {
      car.controls.steer = Math.min(1, t * 2); car.controls.gas = clamp((bend - car.speed) * 1.2, 0, 1);
      car.step(dt);
      if (t > F.settle) { pull += Math.abs(car.accel[0]); count++; }
      if (i % 40 === 0) yield;
    }
    return { power, weight: V.mass, sprint, top, grip: pull / count / GRAVITY };
  }

  // Horsepower at the best engine speed.
  static power({ drive: { engine } }) {
    const torque = curve(engine.torque);
    let most = 0;
    for (let rpm = engine.idle; rpm <= engine.limit; rpm += 50) most = Math.max(most, torque(rpm) * rpm / RPM / HORSEPOWER);
    return most;
  }

  // Metres per second at which the air, or the rev limit, holds it.
  static top(spec) {
    const { drive: V, wheel } = spec, G = V.gears, torque = curve(V.engine.torque), R = wheel.tyreRadius * MM, { asphalt } = GAME.physics.ground;
    let top = 0;
    for (let v = 20; v < GARAGE.figures.fastest; v += 0.25) {
      const press = 0.5 * GAME.physics.airDensity * v * v, hold = press * V.dragArea + (asphalt.drag + asphalt.dragPerSpeed * v) * (V.mass * GRAVITY + press * (V.air.front + V.air.rear));
      const pull = Math.max(...G.ratios.map(ratio => { const rpm = v / R * ratio * G.final * RPM; return rpm > V.engine.limit ? 0 : torque(rpm) * ratio * G.final * G.efficiency / R; }));
      if (pull > hold) top = v;
    }
    return top;
  }
}
