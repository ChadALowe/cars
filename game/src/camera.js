// Views of the car: behind it, over the bonnet, from the driver's seat, a slow turn around it on the start screen, and close to its parts in the garage.
const VIEWS = ['chase', 'bonnet', 'cockpit'];

class CarCamera {
  constructor(camera, land) {
    this.camera = camera; this.land = land; this.view = 'chase';
    this.look = { yaw: 0, pitch: 0, held: false, idle: 0 };
    this.way = 0; this.lift = 0; this.wide = 0; this.shake = 0; this.orbit = rad(GAME.camera.orbit.from); this.fresh = true;
    this.shift = [0, 0]; this.head = [0, 0, 0];
    this.eye = new THREE.Vector3(); this.aim = new THREE.Vector3(); this.turn = new THREE.Quaternion(); this.sway = new THREE.Quaternion(); this.angles = new THREE.Euler(0, 0, 0, 'YXZ');
    this.ground = { h: 0, nx: 0, ny: 1, nz: 0, kind: 0 };
  }
  useCar(spec) {
    const { eye } = spec.interior, { wheelbase, lowered } = spec.dimensions;
    this.views = spec.views;
    this.seat = [eye.w * MM, (eye.h - lowered) * MM, (wheelbase / 2 - eye.s) * MM];
  }
  // In the garage: go to `view`, given as degrees round the car from its nose, degrees up, share of the distance that shows the whole car, and height and
  // way forward of what it looks at. `drift` lets it wander on slowly from there. leave() goes back to turning around the car.
  show(view, { atOnce = false, drift = false } = {}) {
    const [yaw, pitch, far, up, along] = view, now = this.pose;
    this.goal = { yaw: rad(yaw), pitch: rad(pitch), far, up, along };
    if (!now || atOnce) this.pose = { ...this.goal };
    else { now.yaw += this.look.yaw; now.pitch += this.look.pitch; this.goal.yaw = now.yaw + wrapAngle(this.goal.yaw - now.yaw); }      // the short way round, from wherever the player had turned it
    this.look.yaw = this.look.pitch = 0; this.drift = drift;
  }
  leave() { this.goal = this.pose = null; }
  next() { this.view = VIEWS[(VIEWS.indexOf(this.view) + 1) % VIEWS.length]; this.look.yaw = this.look.pitch = 0; return this.view; }
  snap() { this.fresh = true; }
  jolt(amount) { this.shake = Math.min(GAME.camera.shakeMost, this.shake + amount); }

  // Dragging a finger or the mouse over the scene looks around.
  drag(dx, dy) {
    const C = GAME.camera;
    this.look.yaw += dx * C.lookSpeed; this.look.pitch = clamp(this.look.pitch + dy * C.lookSpeed, -C.lookUp, C.lookDown);
    this.look.idle = 0;
  }

  update(dt, car, driving, aspect) {
    const C = GAME.camera, cam = this.camera, look = this.look, kmh = Math.abs(car.speed) * 3.6;
    look.idle += dt;
    if (driving && !look.held && look.idle > C.lookHold) { look.yaw = ease(wrapAngle(look.yaw), 0, C.lookReturn, dt); look.pitch = ease(look.pitch, 0, C.lookReturn, dt); }
    let fov;
    const origin = car.origin(this.spot || (this.spot = [0, 0, 0]));
    if (!driving && this.goal) {
      const O = C.orbit, G = GARAGE.camera, P = this.pose, head = car.heading;
      if (this.drift && !look.held && look.idle > C.lookHold) this.goal.yaw += rad(G.drift) * dt;
      for (const key of Object.keys(P)) P[key] = ease(P[key], this.goal[key], G.speed, dt);
      const a = P.yaw + look.yaw + head, up = clamp(P.pitch + look.pitch, O.lowest, rad(G.highest)), far = this.views.orbitDistance * (aspect < 1 ? O.portrait : 1) * P.far;
      this.aim.set(origin[0] + Math.sin(head) * P.along, P.up, origin[2] + Math.cos(head) * P.along);
      this.eye.set(Math.sin(a) * Math.cos(up) * far, Math.sin(up) * far, Math.cos(a) * Math.cos(up) * far).add(this.aim);
      this.eye.y = Math.max(this.eye.y, O.clear);
      cam.position.copy(this.eye); cam.lookAt(this.aim);
      fov = G.fov;
      this.fresh = true;
    } else if (!driving) {
      const O = C.orbit;
      if (!look.held) this.orbit += O.speed * dt;
      const a = this.orbit + look.yaw + car.heading, up = clamp(O.pitch + look.pitch, O.lowest, O.highest), far = this.views.orbitDistance * (aspect < 1 ? O.portrait : 1);
      this.aim.set(origin[0], origin[1] + this.views.orbitAim, origin[2]);
      this.eye.set(Math.sin(a) * Math.cos(up) * far, Math.sin(up) * far, Math.cos(a) * Math.cos(up) * far).add(this.aim);
      this.eye.y = Math.max(this.eye.y, this.land.at(this.eye.x, this.eye.z, this.ground).h + O.clear);
      cam.position.copy(this.eye); cam.lookAt(this.aim);
      fov = O.fov;
      this.fresh = true;
    } else if (this.view === 'chase') {
      const V = C.chase, moving = Math.hypot(car.vel[0], car.vel[2]);
      const drift = moving > V.pathFrom && car.speed > 0 ? wrapAngle(Math.atan2(car.vel[0], car.vel[2]) - car.heading) : 0, want = car.heading + clamp(drift, -1, 1) * V.followPath * smoothstep(V.pathFrom, V.pathFull, moving);
      this.way = this.fresh ? want : this.way + wrapAngle(want - this.way) * (1 - Math.exp(-V.swing * dt));
      this.lift = this.fresh ? origin[1] : ease(this.lift, origin[1], V.rise, dt);
      this.wide = this.fresh ? 0 : ease(this.wide, clamp(car.accel[2], -V.lagBraking, V.lagPulling), V.lag, dt);
      this.fresh = false;
      const a = this.way + look.yaw, up = V.pitch + look.pitch, far = (this.views.chaseDistance + this.wide * V.stretch + kmh * V.speedDistance) * (aspect < 1 ? V.portrait : 1);
      this.aim.set(origin[0] + Math.sin(car.heading) * V.ahead, this.lift + this.views.chaseAim, origin[2] + Math.cos(car.heading) * V.ahead);
      this.eye.set(origin[0] - Math.sin(a) * Math.cos(up) * far, this.lift + this.views.chaseAim + Math.sin(up) * far, origin[2] - Math.cos(a) * Math.cos(up) * far);
      this.eye.y = Math.max(this.eye.y, this.land.at(this.eye.x, this.eye.z, this.ground).h + V.clear);
      cam.position.copy(this.eye); cam.lookAt(this.aim);
      fov = V.fov + V.speedFov * smoothstep(C.speedFovFrom, C.speedFovFull, kmh);
    } else {
      // fixed to the car; the driver's head leans a little against the forces
      const V = C[this.view], H = this.head, base = this.view === 'cockpit' ? this.seat : this.views.bonnetAt;
      for (let k = 0; k < 3; k++) H[k] = ease(H[k], clamp(car.accel[k], -C.leanMost, C.leanMost) * V.lean[k], C.leanSpeed, dt);
      const p = [base[0] - H[0], base[1] - H[1], base[2] - H[2]], x = car.axes;
      cam.position.set(...[0, 1, 2].map(k => origin[k] + x[k] * p[0] + x[3 + k] * p[1] + x[6 + k] * p[2]));
      this.angles.set(V.down + look.pitch, Math.PI + look.yaw + car.steer * V.intoBend, 0);
      cam.quaternion.fromArray(car.turn).multiply(this.sway.setFromEuler(this.angles));
      fov = V.fov + V.speedFov * smoothstep(C.speedFovFrom, C.speedFovFull, kmh);
      this.fresh = true;
    }
    this.shake = ease(this.shake, 0, C.shakeFade, dt);
    const rough = this.shake + (driving ? car.wheels.reduce((sum, w) => sum + (w.touching && w.kind === GRASS ? 1 : 0), 0) / 4 * clamp(kmh / C.grassShakeFull, 0, 1) * C.grassShake : 0);
    if (rough > 0) { const t = clock.value, [px, py, pz] = C.shakePace, [sx, sy, sz] = C.shakeSize; cam.position.x += Math.sin(t * px) * rough * sx; cam.position.y += Math.sin(t * py + 1) * rough * sy; cam.rotateZ(Math.sin(t * pz + 2) * rough * sz); }

    // tall screens get a taller view instead of a sliver, very wide ones a flatter one, and the picture moves clear of the controls
    const degrees = tan => 2 * Math.atan(tan) * 180 / Math.PI, half = Math.tan(rad(fov) / 2);
    cam.fov = Math.max(Math.min(fov, degrees(Math.tan(rad(C.widest) / 2) / aspect)), Math.min(degrees(half * C.squareAspect / aspect), C.tallest));
    cam.aspect = aspect;
    cam.near = C[driving ? this.view : 'orbit'].near; cam.far = C.far;
    cam.updateProjectionMatrix();
    cam.projectionMatrix.elements[8] = -this.shift[0];
    cam.projectionMatrix.elements[9] = -this.shift[1];
    cam.projectionMatrixInverse.copy(cam.projectionMatrix).invert();
    cam.updateMatrixWorld();
  }
}
