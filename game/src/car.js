// How the car drives: one rigid body on four sprung wheels, tyres with a limited amount of grip to share between
// steering, braking and pulling, and a petrol engine, with or without a turbo, turning the front or the rear wheels through a gearbox.
//
// Directions: x is the car's left, y up, z forwards. The body's origin is its centre of gravity.
const MM = 0.001, GRAVITY = GAME.physics.gravity, RPM = 60 / TAU;

class Car {
  // `spec` is everything from the car's XML file.
  constructor(land, spec) {
    const V = this.setup = spec.drive, D = spec.dimensions;
    this.land = land; this.spec = spec;
    this.mass = V.mass;
    this.inertia = V.inertia;                                 // about left, up and forward axes
    this.base = D.wheelbase * MM;
    this.radius = spec.wheel.tyreRadius * MM;
    this.centre = [0, V.centreHeight, this.base * (V.frontWeight - 0.5)];      // centre of gravity in the model's coordinates
    this.stands = V.centreHeight - V.drop;                    // and its height above the ground; lowering springs let the body down
    this.pos = [0, 0, 0]; this.vel = [0, 0, 0]; this.spin = [0, 0, 0]; this.turn = [0, 0, 0, 1];
    this.axes = new Float64Array(9);                          // left, up, forward in world directions
    this.wheels = [];
    for (const front of [true, false]) for (const way of [1, -1]) {
      const S = front ? V.frontAxle : V.rearAxle;
      this.wheels.push({
        front, way, settings: S, driven: front === (V.drivenAxle === 'front'),
        x: way * (front ? D.trackFront : D.trackRear) * MM / 2, y: this.radius - this.stands, z: (front ? 1 : -1) * this.base / 2 - this.centre[2],
        still: V.mass * GRAVITY * (front ? V.frontWeight : 1 - V.frontWeight) / 2,       // load when parked
        travel: 0, load: 0, touching: false, speed: 0, angle: 0, steer: 0, slide: 0, firm: 1, kind: ASPHALT,
        at: [0, 0, 0], arm: [0, 0, 0], ground: { h: 0, nx: 0, ny: 1, nz: 0, kind: ASPHALT, s: 0, side: 0 },
      });
    }
    this.pulling = this.wheels.filter(w => w.driven);
    this.torque = curve(V.engine.torque);
    this.engine = { speed: V.engine.idle / RPM, throttle: 0, cut: false, wild: false, boost: 0, passed: 0 };       // wild: on its second camshaft; boost: share of the turbo's full pressure; passed: torque through the clutch
    this.hull = V.hull.map(p => p.map((v, k) => v - this.centre[k]));
    this.hullGround = { ...this.wheels[0].ground };
    this.box = { halfWide: D.width * MM / 2 - V.cornerRound, halfLong: D.length * MM / 2 - V.cornerRound, middle: (D.wheelbase / 2 + D.frontOverhang - D.length / 2) * MM - this.centre[2], round: V.cornerRound };
    this.aids = true; this.automatic = true;
    this.controls = { steer: 0, gas: 0, brake: 0, hand: 0 };  // steer: -1 left to 1 right
    this.place(0, 0, 0, 0);
  }

  // Stand the car still at a spot (its own ground point), pointing along a heading.
  place(x, y, z, heading) {
    this.pos = [x + Math.sin(heading) * this.centre[2], y + this.stands, z + Math.cos(heading) * this.centre[2]];
    this.vel = [0, 0, 0]; this.spin = [0, 0, 0];
    this.turn = [0, Math.sin(heading / 2), 0, Math.cos(heading / 2)];
    for (const w of this.wheels) { w.speed = 0; w.travel = 0; w.slide = 0; w.steer = 0; w.firm = 1; }
    this.gear = 1; this.shifting = 0; this.sinceShift = 9; this.keen = 0; this.stopped = 0; this.steer = 0; this.speed = 0; this.sideSpeed = 0;
    this.engine.speed = this.setup.engine.idle / RPM; this.engine.wild = false; this.engine.boost = 0; this.engine.passed = 0;
    this.accel = [0, 0, 0]; this.bump = 0; this.pedals = { gas: 0, brake: 0, hand: 0 }; this.sinceHand = 9; this.flipped = 0;
    this.readAxes();
  }

  readAxes() {
    const [x, y, z, w] = this.turn, a = this.axes;
    a[0] = 1 - 2 * (y * y + z * z); a[1] = 2 * (x * y + z * w); a[2] = 2 * (x * z - y * w);
    a[3] = 2 * (x * y - z * w); a[4] = 1 - 2 * (x * x + z * z); a[5] = 2 * (y * z + x * w);
    a[6] = 2 * (x * z + y * w); a[7] = 2 * (y * z - x * w); a[8] = 1 - 2 * (x * x + y * y);
  }

  get heading() { return Math.atan2(this.axes[6], this.axes[8]); }
  get rpm() { return this.engine.speed * RPM; }
  // Where the model's own origin (mid-wheelbase, on the ground unless the car is lowered) is in the world.
  origin(out = [0, 0, 0]) {
    const a = this.axes, c = this.centre;
    for (let k = 0; k < 3; k++) out[k] = this.pos[k] - a[k] * c[0] - a[3 + k] * c[1] - a[6 + k] * c[2];
    return out;
  }

  ratio(gear = this.gear) {
    const E = this.setup.gears;
    return (gear < 0 ? -E.reverse : gear === 0 ? 0 : E.ratios[gear - 1]) * E.final;
  }

  // The largest useful steering angle at this speed, so full deflection never asks for much more than the tyres can give.
  steerLimit(speed) {
    const S = this.setup.steering, useful = Math.atan(this.base * S.sideways * GRAVITY / Math.max(speed * speed, 1)) + rad(this.aids ? S.spare : S.spareWithoutAids);
    return Math.min(rad(S.lock), useful);
  }

  shift(gear) {
    if (gear === this.gear) return;
    this.gear = gear; this.shifting = this.setup.gears.shiftTime; this.sinceShift = 0;
  }

  // Called by the shift buttons when the box is manual.
  shiftBy(step) {
    const { reverseBelow, ratios } = this.setup.gears, top = ratios.length;
    let next = this.gear + step;
    if (next === 0) next += step;
    if (next < -1 || next > top) return;
    if (next < 0 && this.speed > reverseBelow) return;
    if (next > 0 && this.gear < 0 && this.speed < -reverseBelow) return;
    this.shift(next);
  }

  // Turn what the driver asks for into pedals, and pick the gear.
  drive(dt) {
    const V = this.setup, G = V.gears, { gas, brake, hand } = this.controls, P = this.pedals, forward = this.speed;
    this.sinceShift += dt; this.shifting = Math.max(0, this.shifting - dt);
    if (this.automatic) {
      // holding the brake at a standstill selects reverse; the accelerator then works as the brake until the car stops
      this.stopped = Math.abs(forward) < G.standstill ? this.stopped + dt : 0;
      if (this.gear > 0 && brake > G.pedalOn && gas < G.pedalOn && this.stopped > G.reverseAfter) this.shift(-1);
      else if (this.gear < 0 && gas > G.pedalOn && forward > -G.standstill) this.shift(1);
      const backing = this.gear < 0;
      P.gas = backing ? brake * G.reversePower : gas;
      P.brake = backing ? gas : brake;
      if (!backing && this.shifting === 0) {
        const urge = Math.max(gas, brake * G.brakeUrge), rpm = Math.max(0, forward) / this.radius * this.ratio() * RPM;
        // the gearbox is at once as keen as the pedals and calms down slowly, so a short lift of the gas doesn't bring a change up
        this.keen = G.calmTime > 0 ? Math.max(urge, this.keen - dt / G.calmTime) : urge;
        const up = lerp(G.upEasy, G.upHard, this.keen), down = lerp(G.downEasy, G.downHard, urge), leaning = Math.abs(this.accel[0]) > G.holdInCorners;
        const reached = clamp(this.engine.speed * RPM, rpm, rpm * (1 + G.slipSeen));      // the wheels always slip a little when pulling hard
        if (this.sinceShift > G.shiftGap && this.gear < G.ratios.length && reached > (leaning ? Math.max(up, G.upLeaning) : up)) this.shift(this.gear + 1);
        else if (this.sinceShift > G.shiftGap && this.gear > 1 && rpm < down) this.shift(this.gear - 1);
      }
    } else { P.gas = gas; P.brake = brake; }
    if (P.gas < G.pedalOff && Math.abs(forward) < G.holdBelow) P.brake = Math.max(P.brake, G.hold);       // don't roll away on hills
    P.hand = hand;
    this.sinceHand = hand > G.pedalOn ? 0 : this.sinceHand + dt;

    // steering, with a little opposite lock added when the back steps out
    const S = V.steering, v = Math.abs(forward), help = this.aids ? S.help : S.helpWithoutAids;
    let target = -this.controls.steer * this.steerLimit(v);
    if (help > 0 && forward > S.helpAbove && this.sinceHand > S.helpAfterHandbrake) {
      const drift = Math.atan2(this.sideSpeed, forward), spare = Math.max(0, Math.abs(drift) - rad(S.helpFrom)) * Math.sign(drift);
      target = clamp(target + spare * help, -rad(S.lock), rad(S.lock));
    }
    this.steer = approach(this.steer, target, rad(S.rate) * dt);
    const tan = Math.tan(this.steer);
    for (const w of this.wheels) if (w.front) w.steer = Math.abs(tan) < 1e-4 ? this.steer : Math.atan(this.base / (this.base / tan - w.x));
  }

  // The turbo builds up pressure when there is exhaust gas to spin it: slowly at low revs, quicker further up, and it is gone at once when the gas closes.
  blow(rpm, dt) {
    const { from, full, rise, fall, second, dip } = this.setup.engine.turbo, E = this.engine, [joins, within] = second;
    const joining = joins > 0 ? Math.max(0, 1 - Math.abs(rpm - joins) / within) : 0;      // while the second turbo joins in, the pressure sags
    const want = clamp((rpm - from) / (full - from), 0, 1) * E.throttle * (1 - dip * joining);
    const time = want > E.boost ? lerp(rise[0], rise[1], clamp(rpm / this.setup.engine.limit, 0, 1)) : fall;
    return E.boost = ease(E.boost, want, 1 / time, dt);
  }

  step(dt) {
    const W = GAME.physics, V = this.setup, T = V.tyres, { pos, vel, spin, axes: a, wheels, radius: R, engine: E } = this;
    this.drive(dt);
    this.readAxes();
    const lx = a[0], ly = a[1], lz = a[2], ux = a[3], uy = a[4], uz = a[5], fx = a[6], fy = a[7], fz = a[8];
    let Fx = 0, Fy = -this.mass * GRAVITY, Fz = 0, Tx = 0, Ty = 0, Tz = 0;
    const push = (px, py, pz, rx, ry, rz) => { Fx += px; Fy += py; Fz += pz; Tx += ry * pz - rz * py; Ty += rz * px - rx * pz; Tz += rx * py - ry * px; };
    this.speed = vel[0] * fx + vel[1] * fy + vel[2] * fz;
    this.sideSpeed = vel[0] * lx + vel[1] * ly + vel[2] * lz;

    // where each wheel sits on the ground, and how far its spring is pushed in
    for (const w of wheels) {
      const S = w.settings, hx = lx * w.x + ux * w.y + fx * w.z, hy = ly * w.x + uy * w.y + fy * w.z, hz = lz * w.x + uz * w.y + fz * w.z;
      const g = this.land.at(pos[0] + hx, pos[2] + hz, w.ground), facing = ux * g.nx + uy * g.ny + uz * g.nz;
      const travel = facing > W.standsFrom ? (R - (pos[1] + hy - g.h) * g.ny) / facing : -S.droop;
      w.touching = travel > -S.droop;
      w.kind = g.kind;
      if (w.touching) {
        w.travel = Math.min(travel, S.bump * W.squash);
        const cx = hx + ux * w.travel - g.nx * R, cy = hy + uy * w.travel - g.ny * R, cz = hz + uz * w.travel - g.nz * R;
        w.arm[0] = cx; w.arm[1] = cy; w.arm[2] = cz;
        w.vx = vel[0] + spin[1] * cz - spin[2] * cy; w.vy = vel[1] + spin[2] * cx - spin[0] * cz; w.vz = vel[2] + spin[0] * cy - spin[1] * cx;
        const closing = -(w.vx * g.nx + w.vy * g.ny + w.vz * g.nz) / facing;
        w.load = w.still + S.spring * w.travel + (closing > 0 ? S.damperIn : S.damperOut) * closing + Math.max(0, travel - S.bump) * S.bumpStop;
      } else {
        w.travel = Math.max(-S.droop, w.travel - W.dropSpeed * dt);
        w.load = 0;
      }
    }
    for (let i = 0; i < 4; i += 2) {                          // anti-roll bars tie left and right together
      const bar = wheels[i].settings.antiRoll * (wheels[i].travel - wheels[i + 1].travel);
      if (wheels[i].touching) wheels[i].load += bar;
      if (wheels[i + 1].touching) wheels[i + 1].load -= bar;
    }

    // engine and clutch
    const [left, right] = this.pulling, ratio = this.ratio(), axle = (left.speed + right.speed) / 2, M = V.engine, C = V.gears;
    const gas = this.shifting > 0 ? 0 : this.pedals.gas, rpm = E.speed * RPM;
    E.throttle = ease(E.throttle, gas, M.response, dt);
    const [wildFrom, wildUntil] = M.secondCam;
    E.wild = wildFrom > 0 && rpm > (E.wild ? wildUntil : wildFrom);
    if (rpm > M.limit) E.cut = true; else if (rpm < M.limit - M.limitGap) E.cut = false;
    let pull = E.cut ? 0 : this.torque(rpm) * E.throttle;
    if (M.turbo.bar > 0) pull *= 1 - M.turbo.share * (1 - this.blow(rpm, dt));
    pull -= (M.dragFixed + M.dragPerRpm * rpm) * (1 - E.throttle);
    if (rpm < M.idle) pull += (M.idle - rpm) * M.idleHelp;
    // a quick start: with the gas down the clutch slips for longer and keeps the engine at higher revs; lifting off opens it again
    const quick = C.launchRevs > 0 && this.gear === 1, late = quick ? E.throttle : 0, lockAbove = C.lockAbove + C.launchRevs * late;
    const pedal = !left.front && this.pedals.hand > C.pedalOn;        // with a handbrake on the driven wheels, the driver steps on the clutch as well
    const input = axle * ratio, engaged = this.gear !== 0 && this.shifting === 0 && !pedal, together = engaged && input * RPM > lockAbove && Math.abs(E.speed - input) * RPM < C.lockWithin;
    let drive = 0, carried = 0;                                // torque at the axle; engine inertia the wheels carry along
    if (together) {
      E.speed = input; E.passed = pull;
      drive = pull * ratio * C.efficiency;
      carried = M.inertia * ratio * ratio;
    } else {
      const from = C.biteFrom + C.launchHold * late, slip = E.speed - input;
      const bite = engaged ? clamp((rpm - from) / (C.biteFull + C.launchRevs * late - from), input * RPM > lockAbove ? 1 : 0, 1) ** (1 + C.launchCurve * late) * (quick && input * RPM < lockAbove ? late : 1) * C.clutch : 0;
      // the more it slips, the more it passes on. How far both sides give way within the step has to count, or it would push one way and then the other
      const give = dt * (1 / M.inertia + ratio * ratio * C.efficiency / (4 * V.wheelInertia) * (1 / left.firm + 1 / right.firm));
      const passed = E.passed = clamp(E.passed + (slip * C.clutchPerSlip - E.passed) / (1 + C.clutchPerSlip * give), -bite, bite);
      E.speed = Math.max(0, E.speed + (pull - passed) / M.inertia * dt);
      drive = passed * ratio * C.efficiency;
    }

    const travel = Math.hypot(this.speed, this.sideSpeed), crooked = Math.atan2(Math.abs(this.sideSpeed), Math.abs(this.speed)) * smoothstep(T.lowSpeed, 2 * T.lowSpeed, travel);
    let slowest = 0;
    for (const w of wheels) {
      const S = w.settings, g = w.ground;
      const inertia = V.wheelInertia + (w.driven ? carried / 2 : 0);
      let torque = 0;
      if (w.driven) {
        const other = w === left ? right : left;
        torque = drive / 2 - clamp((w.speed - other.speed) * C.diffLock, -C.diffMax, C.diffMax);
      }
      const eased = S.brakeByLoad ? Math.min(1, w.load / w.still) : 1;      // the valve that eases the rear brakes when the back gets light
      let brake = this.pedals.brake * (this.aids ? 1 : T.brakeWithoutAids) * S.brake * eased + (w.front ? 0 : this.pedals.hand * V.handbrake);
      if (!w.touching || w.load <= 0) {
        w.load = 0; w.slide = 0; w.firm = 1;
        w.speed += torque / inertia * dt;
        w.speed = approach(w.speed, 0, brake / inertia * dt);
        w.angle += w.speed * dt;
        continue;
      }
      // the wheel's own forward and left, laid flat on the ground
      const sin = Math.sin(w.steer), cos = Math.cos(w.steer);
      let dx = fx * cos + lx * sin, dy = fy * cos + ly * sin, dz = fz * cos + lz * sin;
      const dn = dx * g.nx + dy * g.ny + dz * g.nz;
      dx -= dn * g.nx; dy -= dn * g.ny; dz -= dn * g.nz;
      const long = Math.hypot(dx, dy, dz) || 1;
      dx /= long; dy /= long; dz /= long;
      const sx = g.ny * dz - g.nz * dy, sy = g.nz * dx - g.nx * dz, sz = g.nx * dy - g.ny * dx;
      const along = w.vx * dx + w.vy * dy + w.vz * dz, across = w.vx * sx + w.vy * sy + w.vz * sz;

      const ground = W.ground[g.kind === ASPHALT ? 'asphalt' : g.kind === SHOULDER ? 'shoulder' : 'grass'];
      const grip = w.load * ground.grip * (g.kind === ASPHALT ? 1 : T.offRoad) * S.grip * clamp(1 - T.loadFade * (w.load / w.still - 1), T.leastGrip, T.mostGrip);
      const pace = Math.max(Math.abs(along), T.lowSpeed), nx = (w.speed * R - along) / pace / T.peakSlip, ny = -across / pace / Math.tan(rad(S.peakAngle));
      const amount = Math.hypot(nx, ny), rise = 2 * amount / (1 + amount * amount);
      const per = amount < 1e-4 ? grip * 2 : grip * (amount < 1 ? rise : T.slide + (1 - T.slide) * rise) / amount;
      let side = per * ny;
      if (this.aids) {                                         // keep braking and pulling inside what the tyre has left
        const spare = grip * Math.sqrt(Math.max(T.leastPull, 1 - Math.min(1, side * side / (grip * grip)))) * R;
        if (this.pedals.hand < V.gears.pedalOn || w.front) brake = Math.min(brake, spare * T.brakeAid);
        if (w.driven && Math.abs(along) < T.pullAidBelow) {       // a little wheelspin is fine, a lot of it is caught
          let most = spare * lerp(T.pullAid, T.pullAidSpinning, smoothstep(T.spinFrom, T.spinTo, Math.abs(nx)));
          if (!w.front) most *= 1 - smoothstep(rad(T.calmFrom), rad(T.calmTo), crooked);      // the gas comes back once the tail is in line again
          torque = clamp(torque, -most, most);
        }
      } else if (w.driven && !w.front) {                       // burnouts and power slides yes, but no endless wheelspin on a straight
        const most = grip * R * lerp(T.burnout, T.pullWithoutAids, g.kind === ASPHALT ? smoothstep(T.burnoutBelow, T.burnoutBelow * 1.5, Math.abs(along)) : 1);
        torque = clamp(torque, -most, most);
      }
      // solve the wheel's speed together with the tyre's grip on it, which stays stable however stiff the tyre is
      const stiff = per * R / (pace * T.peakSlip), firm = w.firm = 1 + dt * R * stiff / inertia;
      let speed = (w.speed + dt / inertia * (torque + stiff * along)) / firm;
      speed = approach(speed, 0, dt * brake / (inertia * firm));
      let pullForce = clamp(stiff * (speed - along / R), -grip, grip);
      w.speed = speed;
      w.angle += speed * dt;
      const total = Math.hypot(pullForce, side);
      if (total > grip) { pullForce *= grip / total; side *= grip / total; }
      w.slide = amount > 1 ? Math.min(amount - 1, 3) * Math.min(1, Math.hypot(speed * R - along, across) / T.squealAt) : 0;
      slowest = Math.max(slowest, w.slide);
      const drag = (ground.drag + ground.dragPerSpeed * Math.abs(along)) * w.load * clamp(along / T.lowSpeed, -1, 1);
      const p = pullForce - drag;
      push(g.nx * w.load + dx * p + sx * side, g.ny * w.load + dy * p + sy * side, g.nz * w.load + dz * p + sz * side, w.arm[0], w.arm[1], w.arm[2]);
    }

    // air
    const v = Math.hypot(vel[0], vel[1], vel[2]), air = -0.5 * W.airDensity * V.dragArea * v;
    Fx += air * vel[0]; Fy += air * vel[1]; Fz += air * vel[2];
    for (const [area, z] of [[V.air.front, this.base / 2 - this.centre[2]], [V.air.rear, -this.base / 2 - this.centre[2]]]) if (area) {
      const down = -0.5 * W.airDensity * area * this.speed * this.speed;
      push(ux * down, uy * down, uz * down, fx * z, fy * z, fz * z);
    }

    // the body itself touching the ground, in a ditch or on its roof
    this.scrape = 0;
    for (const [hx, hy, hz] of this.hull) {
      const rx = lx * hx + ux * hy + fx * hz, ry = ly * hx + uy * hy + fy * hz, rz = lz * hx + uz * hy + fz * hz;
      if (pos[1] + ry > this.wheels[0].ground.h + W.hullCheck) continue;
      const g = this.land.at(pos[0] + rx, pos[2] + rz, this.hullGround), deep = (g.h - pos[1] - ry) * g.ny;
      if (deep <= 0) continue;
      const wx = vel[0] + spin[1] * rz - spin[2] * ry, wy = vel[1] + spin[2] * rx - spin[0] * rz, wz = vel[2] + spin[0] * ry - spin[1] * rx;
      const vn = wx * g.nx + wy * g.ny + wz * g.nz, N = Math.max(0, W.hullSpring * deep - W.hullDamper * vn);
      const tx = wx - vn * g.nx, ty = wy - vn * g.ny, tz = wz - vn * g.nz, vt = Math.hypot(tx, ty, tz), rub = W.hullGrip * N / Math.max(vt, W.hullSlow);
      push(g.nx * N - tx * rub, g.ny * N - ty * rub, g.nz * N - tz * rub, rx, ry, rz);
      this.scrape = Math.max(this.scrape, Math.min(1, N / (this.mass * GRAVITY)) * Math.min(1, vt / 4));
    }

    // turning, worked out in the car's own directions
    const I = this.inertia;
    let wl = spin[0] * lx + spin[1] * ly + spin[2] * lz, wu = spin[0] * ux + spin[1] * uy + spin[2] * uz, wf = spin[0] * fx + spin[1] * fy + spin[2] * fz;
    const ml = Tx * lx + Ty * ly + Tz * lz, mf = Tx * fx + Ty * fy + Tz * fz;
    let mu = Tx * ux + Ty * uy + Tz * uz;
    if (this.aids && this.sinceHand > V.steering.helpAfterHandbrake && v > V.steering.helpAbove) {
      const most = V.steering.spinLimit * GRAVITY / v;          // turning faster than the grip allows means the car is spinning
      mu -= clamp(wu - clamp(wu, -most, most), -1, 1) * V.steering.spinHelp;
    }
    wl += (ml - (I[2] - I[1]) * wu * wf) / I[0] * dt; wu += (mu - (I[0] - I[2]) * wf * wl) / I[1] * dt; wf += (mf - (I[1] - I[0]) * wl * wu) / I[2] * dt;
    spin[0] = wl * lx + wu * ux + wf * fx; spin[1] = wl * ly + wu * uy + wf * fy; spin[2] = wl * lz + wu * uz + wf * fz;

    const ax = Fx / this.mass, ay = Fy / this.mass, az = Fz / this.mass, soft = 1 - Math.exp(-W.accelSmooth * dt);
    this.accel[0] += (ax * lx + ay * ly + az * lz - this.accel[0]) * soft;
    this.accel[1] += (ax * ux + ay * uy + az * uz - this.accel[1]) * soft;
    this.accel[2] += (ax * fx + ay * fy + az * fz - this.accel[2]) * soft;
    vel[0] += ax * dt; vel[1] += ay * dt; vel[2] += az * dt;
    if (this.pedals.brake > C.pedalOn && this.pedals.gas < C.pedalOff && v < C.parkedBelow && wheels.every(w => w.touching)) vel[0] = vel[2] = 0;
    pos[0] += vel[0] * dt; pos[1] += vel[1] * dt; pos[2] += vel[2] * dt;
    const [qx, qy, qz, qw] = this.turn, h = dt / 2, [ox, oy, oz] = spin;
    const q = this.turn;
    q[0] = qx + h * (ox * qw + oy * qz - oz * qy); q[1] = qy + h * (oy * qw + oz * qx - ox * qz);
    q[2] = qz + h * (oz * qw + ox * qy - oy * qx); q[3] = qw - h * (ox * qx + oy * qy + oz * qz);
    const size = Math.hypot(q[0], q[1], q[2], q[3]);
    for (let k = 0; k < 4; k++) q[k] /= size;
    this.readAxes();
    this.flipped = this.axes[4] < GAME.rescue.upright && v < GAME.rescue.slowerThan ? this.flipped + dt : 0;
    this.squeal = slowest;
  }

  // A knock from the side at a world position: `nx, nz` points from the obstacle to the car. Returns how hard it was in m/s.
  knock(x, z, nx, nz, deep, { bounce, rub, mass = Infinity, vx = 0, vz = 0 }) {
    const { pos, vel, spin } = this, rx = x - pos[0], rz = z - pos[2], I = this.inertia[1];
    const share = mass === Infinity ? 1 : mass / (mass + this.mass);
    pos[0] += nx * deep * share; pos[2] += nz * deep * share;
    const wx = vel[0] + spin[1] * rz - vx, wz = vel[2] - spin[1] * rx - vz, into = wx * nx + wz * nz;
    if (into >= 0) return 0;
    const arm = rz * nx - rx * nz, j = -(1 + bounce) * into / (1 / this.mass + 1 / mass + arm * arm / I);
    const tx = -nz, tz = nx, along = wx * tx + wz * tz, armT = rz * tx - rx * tz;
    const jt = clamp(-along / (1 / this.mass + 1 / mass + armT * armT / I), -rub * j, rub * j);
    vel[0] += (nx * j + tx * jt) / this.mass; vel[2] += (nz * j + tz * jt) / this.mass;
    spin[1] += (arm * j + armT * jt) / I;
    return -into;
  }

  // Overlap between the car's outline and a round-ended bar from (ax, az) to (bx, bz). Fills `hit` and returns true if they touch.
  touches(ax, az, bx, bz, r, hit) {
    const { pos, axes: a, box: B } = this, flat = Math.hypot(a[6], a[8]) || 1, fx = a[6] / flat, fz = a[8] / flat, lx = fz, lz = -fx;
    const ox = pos[0] + fx * B.middle, oz = pos[2] + fz * B.middle, reach = r + B.round;
    // into the car's own coordinates: u to the left, v forwards
    const au = (ax - ox) * lx + (az - oz) * lz, av = (ax - ox) * fx + (az - oz) * fz, bu = (bx - ox) * lx + (bz - oz) * lz, bv = (bx - ox) * fx + (bz - oz) * fz;
    let best = Infinity, pu = 0, pv = 0, qu = 0, qv = 0;
    const consider = (cu, cv, eu, ev) => { const d = Math.hypot(cu - eu, cv - ev); if (d < best) { best = d; pu = cu; pv = cv; qu = eu; qv = ev; } };
    const inBox = (u, v) => [clamp(u, -B.halfWide, B.halfWide), clamp(v, -B.halfLong, B.halfLong)];
    consider(...inBox(au, av), au, av);
    const eu = bu - au, ev = bv - av, size = eu * eu + ev * ev;
    if (size > 1e-6) {
      consider(...inBox(bu, bv), bu, bv);
      for (const cu of [-B.halfWide, B.halfWide]) for (const cv of [-B.halfLong, B.halfLong]) {
        const t = clamp(((cu - au) * eu + (cv - av) * ev) / size, 0, 1);
        consider(cu, cv, au + eu * t, av + ev * t);
      }
    }
    if (best >= reach) return false;
    let nu = pu - qu, nv = pv - qv, deep = reach - best;
    if (best < 1e-6) {                                        // the bar reaches inside the outline: push out through the nearest side
      const sideU = B.halfWide - Math.abs(qu), sideV = B.halfLong - Math.abs(qv);
      if (sideU < sideV) { nu = -Math.sign(qu || 1); nv = 0; deep = reach + sideU; } else { nu = 0; nv = -Math.sign(qv || 1); deep = reach + sideV; }
    } else { nu /= best; nv /= best; }
    hit.nx = nu * lx + nv * fx; hit.nz = nu * lz + nv * fz; hit.deep = deep;
    hit.x = ox + qu * lx + qv * fx; hit.z = oz + qu * lz + qv * fz;
    return true;
  }
}
