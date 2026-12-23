// The Blender model in the scene: puts body, wheels and steering wheel where the physics says, and works the lights and cabin dials.
class CarView {
  // `spec` is everything from the car's XML file.
  constructor(scene, spec, model, reflections, sun) {
    const { set, sunOnCar } = carMaterials(spec.materials, reflections), C = GAME.cabin, D = spec.drawing;
    this.spec = spec; this.materials = set; this.sunOnCar = sunOnCar; this.sun = sun;
    this.group = new THREE.Group(); this.wheels = []; this.undersides = new THREE.Group();
    const casting = D.shadowFrom.split(' ');
    const parts = name => {
      const holder = new THREE.Group();
      for (const { material, geometry } of model.meshes[model.nodes[name].mesh]) {
        const mesh = new THREE.Mesh(geometry, set[material]);
        mesh.castShadow = casting.includes(material);
        mesh.receiveShadow = true;
        if (set[material].transparent) mesh.renderOrder = 10;
        holder.add(mesh);
      }
      holder.quaternion.fromArray(model.nodes[name].turn);
      return holder;
    };
    this.group.add(parts('Body'));
    for (const name of ['Wheel_FL', 'Wheel_FR', 'Wheel_RL', 'Wheel_RR']) {
      const pivot = new THREE.Group(), axle = new THREE.Group(), at = model.nodes[name].at;
      axle.add(parts(name)); pivot.add(axle); pivot.position.fromArray(at);
      const caliper = name.replace('Wheel', 'Caliper');
      if (model.nodes[caliper]) pivot.add(parts(caliper));      // follows the wheel but does not spin
      this.group.add(pivot);
      this.wheels.push({ pivot, axle, height: at[1] });
    }
    this.steering = parts('SteeringWheel');
    this.steering.position.fromArray(model.nodes.SteeringWheel.at);
    this.steeringRest = this.steering.quaternion.clone();
    this.group.add(this.steering);

    // From the driver's seat the backs of the panels show; this paints them black. Hidden in the outside views.
    const black = new THREE.MeshBasicMaterial({ color: C.underside, side: THREE.BackSide });
    for (const { material, geometry } of model.meshes.Body) if (D.undersideOf.split(' ').includes(material)) this.undersides.add(new THREE.Mesh(geometry, black));
    this.undersides.visible = false;
    this.group.add(this.undersides);

    this.dials = this.makeDials();
    set.tailRed.emissive.set(GAME.lamps.tail); set.tailWhite.emissive.set(GAME.lamps.reverse); set.headBulb.emissive.set(GAME.lamps.head); set.headBowl.emissive.set(GAME.lamps.head);
    this.lightsOn = false; this.brakeGlow = 0;
    this.setInside(false);
    scene.add(this.group);

    const S = GAME.light.carShadow, eye = sun.shadow.camera;
    sun.castShadow = true;
    sun.shadow.mapSize.set(S.pixels, S.pixels);
    eye.left = eye.bottom = -S.size / 2; eye.right = eye.top = S.size / 2; eye.near = 1; eye.far = S.distance * 2;
    sun.shadow.bias = S.bias; sun.shadow.normalBias = S.normalBias; sun.shadow.radius = S.softness;
  }

  makeDials() {
    const I = this.spec.interior, size = this.spec.dimensions, b = I.binnacle, big = b.dialRadius * MM, y = (I.dash.top + b.height / 2 - b.dialDrop - size.lowered) * MM, z = (size.wheelbase / 2 - I.dash.rear - b.dialOut - GAME.cabin.dialLift) * MM;
    const group = new THREE.Group(), out = {}, F = GAME.dials, C = GAME.cabin, { look } = this.spec.dials, [thick, thin] = F.needleWide;
    const paint = new THREE.MeshBasicMaterial({ color: look.needle });
    const add = (name, r) => {
      const needle = new Shape(), hub = new Shape();
      needle.quad([[-r * thick, -r * F.needleTail, 0], [r * thick, -r * F.needleTail, 0], [r * thin, r * F.needleTip, 0], [-r * thin, r * F.needleTip, 0]]);
      hub.bar([[0, 0, 0, r * F.hubSize], [0, 0, C.hubThick * MM, r * F.hubSize]], 16, { capped: true });
      const dial = new THREE.Group(), face = new THREE.Mesh(new THREE.PlaneGeometry(r * 2, r * 2), new THREE.MeshBasicMaterial({ transparent: true }));
      const hand = new THREE.Mesh(needle.geometry(), paint), cap = new THREE.Mesh(hub.geometry(), new THREE.MeshBasicMaterial({ color: look.hub }));
      hand.position.z = C.needleLift * MM; cap.position.z = C.hubLift * MM;
      dial.add(face, hand, cap); group.add(dial);
      out[name] = { face, hand };
      return dial;
    };
    for (const [i, name] of this.spec.dials.order.split(' ').entries()) {
      const dial = add(name, big);
      dial.position.set((b.w + (i ? -1 : 1) * b.dialGap) * MM, y, z);
      dial.rotation.y = Math.PI;                              // facing the driver
    }
    this.small = [];
    if (this.spec.dials.boost) {
      const G = I.boostGauge, place = ({ s, w, h }) => new THREE.Vector3(w * MM, (h - size.lowered) * MM, (size.wheelbase / 2 - s) * MM), at = place(G), eye = place(I.eye), dial = add('boost', G.radius * MM);
      dial.position.copy(at); dial.lookAt(eye); dial.translateZ(C.dialLift * MM);
      this.small.push('boost');
    }
    const D = GAME.cabin.display, [canvas, g] = makeCanvas(D.pixels, Math.round(D.pixels * D.high / D.wide)), texture = new THREE.CanvasTexture(canvas);
    texture.colorSpace = THREE.SRGBColorSpace;
    const screen = new THREE.Mesh(new THREE.PlaneGeometry(D.wide * MM, D.high * MM), new THREE.MeshBasicMaterial({ map: texture }));
    screen.position.set(b.w * MM, y - b.displayDrop * MM, z); screen.rotation.y = Math.PI;
    group.add(screen);
    out.display = { g, texture, shown: '' };
    group.visible = false;
    this.group.add(group);
    out.group = group;
    return out;
  }

  // Redraw the cabin dial faces, for km/h or mph. A rev counter with a lamp for the second camshaft has a face with it dark and one with it lit.
  setFaces(units) {
    const size = GAME.cabin.dialPixels, { camLamp: word, look } = this.spec.dials;
    for (const name of ['speed', 'revs', ...this.small]) {
      const dial = this.dials[name], spec = dialSpec(this.spec.dials, name, units), lamp = name === 'revs' && word;
      for (const old of dial.looks || []) old.dispose();
      dial.looks = (lamp ? [false, true] : [false]).map(lit => {
        const [canvas, g] = makeCanvas(size, size), texture = new THREE.CanvasTexture(canvas);
        drawDial(g, size / 2, size / 2, size / 2, spec, look, spec.unit, GAME.dials.labelAt);
        if (lamp) drawCamLamp(g, size / 2, size / 2, size / 2, word, lit, look);
        texture.colorSpace = THREE.SRGBColorSpace; texture.anisotropy = GAME.quality.anisotropy;
        return texture;
      });
      dial.face.material.map = dial.looks[0];
      dial.face.material.needsUpdate = true;
    }
  }

  show(on) { this.group.visible = on; }

  // The wheels take on the look of the material that the paint names.
  setPaint(paint) {
    const { materials, drawing } = this.spec;
    for (const [name, look] of [['paint', paint], [drawing.wheels, materials[paint.wheels]]]) { const M = this.materials[name]; M.color.set(look.color); M.metalness = look.metallic; M.roughness = look.roughness; }
  }

  setInside(inside) {
    const C = GAME.cabin, M = this.materials;
    this.undersides.visible = this.dials.group.visible = inside;
    M.glass.opacity = inside ? C.glassInside : this.spec.materials.glass.alpha;
    for (const name of this.spec.drawing.brighten.split(' ')) M[name].envMapIntensity = GAME.reflections.strength * (inside ? C.lightInside : 1);
  }

  update(car, dt, sunAt) {
    const at = this.at || (this.at = [0, 0, 0]);
    car.origin(at);
    this.group.position.fromArray(at);
    this.group.quaternion.fromArray(car.turn);
    car.wheels.forEach((w, i) => {
      const view = this.wheels[i], show = clamp(w.travel, -w.settings.droop, w.settings.bump);
      view.shown = view.shown === undefined ? show : ease(view.shown, show, GAME.physics.wheelFollow, dt);
      view.pivot.position.y = view.height + view.shown;
      view.pivot.rotation.y = w.steer;
      view.axle.rotation.x = w.angle % TAU;
    });
    this.steering.quaternion.copy(this.steeringRest).multiply(CarView.twist.setFromAxisAngle(CarView.up, car.steer * car.setup.steering.wheelTurns));
    this.group.updateMatrixWorld(true);

    const L = GAME.lamps, M = this.materials, braking = car.pedals.brake > L.pedalOn && car.controls.brake + car.controls.gas > L.pedalOn;
    this.brakeGlow = approach(this.brakeGlow, braking ? 1 : 0, dt * L.switchSpeed);
    M.tailRed.emissiveIntensity = this.brakeGlow * L.brakePower + (this.lightsOn ? L.tailPower : 0);
    M.tailWhite.emissiveIntensity = car.gear < 0 ? L.reversePower : 0;
    M.headBulb.emissiveIntensity = this.lightsOn ? L.headPower : 0;
    M.headBowl.emissiveIntensity = this.lightsOn ? L.bowlPower : 0;
    this.sunOnCar.value = ease(this.sunOnCar.value, sunAt(at[0], at[2]), GAME.light.shadeSpeed, dt);

    this.sun.target.position.fromArray(at);
    this.sun.position.fromArray(at).addScaledVector(SUN, GAME.light.carShadow.distance);
    this.sun.updateMatrixWorld(); this.sun.target.updateMatrixWorld();
  }

  // boost is in bar
  showDials(speed, gear, units, { rpm, wild, boost }) {
    const D = this.dials.display, text = `${Math.round(speed)}|${gear}`;
    if (text !== D.shown) {
      const { g, texture } = D, { width, height } = g.canvas, colors = GAME.cabin.display;
      D.shown = text;
      g.fillStyle = colors.back; g.fillRect(0, 0, width, height);
      g.fillStyle = colors.ink; g.textBaseline = 'middle'; g.font = `700 ${height * colors.textSize}px ${DIAL_FONT}`;
      g.textAlign = 'right'; g.fillText(String(Math.round(speed)), width * colors.speedAt[0], height * colors.speedAt[1]);
      g.textAlign = 'center'; g.fillText(gear, width * colors.gearAt[0], height * colors.gearAt[1]);
      texture.needsUpdate = true;
    }
    const { face, looks } = this.dials.revs;
    face.material.map = looks[wild ? looks.length - 1 : 0];
    this.dials.speed.hand.rotation.z = -dialAngle(dialSpec(this.spec.dials, 'speed', units), speed);
    this.dials.revs.hand.rotation.z = -dialAngle(dialSpec(this.spec.dials, 'revs', units), rpm / 1000);
    if (this.dials.boost) this.dials.boost.hand.rotation.z = -dialAngle(this.spec.dials.boost, boost);
  }
}
CarView.twist = new THREE.Quaternion();
CarView.up = new THREE.Vector3(0, 1, 0);
