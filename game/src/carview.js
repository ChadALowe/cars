// The Blender model in the scene: puts body, wheels and steering wheel where the physics says, wears the garage's parts, and works the lights and cabin dials.
class CarView {
  // `place` is where the car stands: { scene, reflections, strength, light, from (where the light comes from), distance, lightAt(x, z) }.
  constructor(name, place) {
    const spec = CARS[name], model = this.model = readModel(name), D = spec.drawing;
    this.name = name; this.spec = spec; this.sunOnCar = { value: 1 };
    this.materials = carMaterials(spec.materials, place.reflections, this.sunOnCar);
    this.kit = carMaterials(GARAGE.materials, place.reflections, this.sunOnCar);
    // the car's own rims have a material to themselves, so that they can take another colour
    this.ownRim = carMaterials({ rim: spec.materials[D.wheels] }, place.reflections, this.sunOnCar).rim;
    this.everything = [...Object.values(this.materials), ...Object.values(this.kit), this.ownRim];
    this.group = new THREE.Group(); this.backs = []; this.own = {}; this.added = {}; this.wheels = [];

    // From the driver's seat the backs of the panels show; these paint them black. Hidden in the outside views.
    const black = new THREE.MeshBasicMaterial({ color: GAME.cabin.underside, side: THREE.BackSide }), casting = D.shadowFrom.split(' ');
    const panels = node => {
      const piece = this.piece(model, node, this.materials, casting);
      for (const mesh of [...piece.children]) if (D.undersideOf.split(' ').includes(mesh.name)) { const back = new THREE.Mesh(mesh.geometry, black); piece.add(back); this.backs.push(back); }
      this.group.add(piece);
      return piece;
    };
    panels('Body');
    for (const node of Object.keys(model.nodes)) if (node.startsWith('Fitted_')) this.own[node.slice('Fitted_'.length)] = panels(node);
    for (const [corner, way, track] of [['FL', 1, 'trackFront'], ['FR', -1, 'trackFront'], ['RL', 1, 'trackRear'], ['RR', -1, 'trackRear']]) {
      const pivot = new THREE.Group(), axle = new THREE.Group(), { at } = model.nodes[`Wheel_${corner}`];
      const rim = this.piece(model, `Rim_${corner}`, { ...this.materials, [D.wheels]: this.ownRim }, casting);
      axle.add(this.piece(model, `Wheel_${corner}`, this.materials, casting), rim); pivot.add(axle); pivot.position.fromArray(at);
      if (model.nodes[`Caliper_${corner}`]) pivot.add(this.piece(model, `Caliper_${corner}`, this.materials, casting));      // follows the wheel but does not spin
      this.group.add(pivot);
      this.wheels.push({ pivot, axle, rim, way, track, at, height: at[1], other: {} });
    }
    this.steering = this.piece(model, 'SteeringWheel', this.materials, casting);
    this.steering.position.fromArray(model.nodes.SteeringWheel.at);
    this.steeringRest = this.steering.quaternion.clone();
    this.group.add(this.steering);

    this.dials = this.makeDials();
    const set = this.materials;
    set.tailRed.emissive.set(GAME.lamps.tail); set.tailWhite.emissive.set(GAME.lamps.reverse); set.headBulb.emissive.set(GAME.lamps.head); set.headBowl.emissive.set(GAME.lamps.head);
    this.lightsOn = false; this.brakeGlow = 0;
    this.enter(place);
  }

  // One node of a model with its materials.
  piece(model, node, look, casting) {
    const piece = new THREE.Group(), { mesh: name, turn } = model.nodes[node];
    for (const { material, geometry } of model.meshes[name]) {
      const mesh = new THREE.Mesh(geometry, look[material]);
      mesh.name = material;
      mesh.castShadow = casting.includes(material);
      mesh.receiveShadow = true;
      if (look[material].transparent) mesh.renderOrder = 10;
      piece.add(mesh);
    }
    piece.quaternion.fromArray(turn);
    return piece;
  }

  // Stand in another place, in the light there.
  enter(place) {
    this.place = place;
    place.scene.add(this.group);
    for (const material of this.everything) { material.envMap = place.reflections; material.envMapIntensity = place.strength; }
    this.sunOnCar.value = 1;
    this.setInside(false);
  }

  // Put on what was chosen in the garage. `spec` is the car's settings with all of it worked in.
  fit(spec, parts) {
    const offers = OFFERS[this.name], chosen = this.chosen = Object.fromEntries(Object.entries(parts).map(([place, option]) => [place, offers[place].options[option]]));
    const asItCame = place => parts[place] === Object.keys(offers[place].options)[0], replaced = GARAGE.shapes.replaces.split(' '), casting = GARAGE.shadowFrom.split(' ');
    this.spec = spec;
    for (const [place, piece] of Object.entries(this.own)) piece.visible = asItCame(place) || !replaced.includes(place);
    const wanted = Object.values(chosen).filter(option => 'part' in option).map(option => option.part);
    for (const part of wanted) if (!this.added[part]) this.group.add(this.added[part] = this.piece(readModel(`${this.name}-parts`), part, this.kit, casting));
    for (const [part, piece] of Object.entries(this.added)) piece.visible = wanted.includes(part);

    // what the parts, the bonnet and the windows are made of
    const all = { ...this.kit, ...this.materials }, { bonnet } = spec.drawing, { material } = chosen.finish, skin = all['skin' in chosen.bonnet ? chosen.bonnet.skin : bonnet];
    this.colored = false;                                     // whether any part on the car takes the colour chosen for them
    for (const [part, piece] of Object.entries(this.added)) for (const mesh of piece.children) if (mesh.name === 'kit') {
      const vents = 'part' in chosen.bonnet && part === chosen.bonnet.part;
      mesh.material = vents && material === 'paint' ? skin : all[material];      // painted vents are painted like the bonnet they are in
      if (piece.visible) this.colored = true;
    }
    for (const mesh of this.own.bonnet.children) if (mesh.name === bonnet) mesh.material = skin;
    this.windows = 'alpha' in chosen.glass ? chosen.glass : spec.materials.glass;
    this.materials.glass.color.set(this.windows.color); this.materials.glass.opacity = this.windows.alpha;

    // wheels of another design, scaled to this car's; wide arches move them out, lowering springs move them up into the body
    const { radius, face, studs } = spec.kit.rims, R = GARAGE.rims, { rim } = { rim: '', ...chosen.wheels };
    for (const wheel of this.wheels) {
      wheel.rim.visible = !rim;
      if (rim && !wheel.other[rim]) {
        const design = wheel.other[rim] = new THREE.Group(), model = readModel('garage');
        design.add(...[rim, `Nuts_${studs}`].map(node => this.piece(model, node, this.kit, casting)));
        design.scale.set(wheel.way * face / R.face, radius / R.radius, radius / R.radius);
        wheel.axle.add(design);
      }
      for (const [name, design] of Object.entries(wheel.other)) design.visible = name === rim;
      wheel.pivot.position.x = wheel.at[0] + wheel.way * (spec.dimensions[wheel.track] - CARS[this.name].dimensions[wheel.track]) * MM / 2;
      wheel.axle.scale.x = spec.drawing.wheelWide * (wheel.track === 'trackRear' ? spec.drawing.rearWide : 1);
      wheel.height = wheel.at[1] + spec.drive.drop;
    }
    this.boostGauge();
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
      out[name] = { face, hand, dial };
      return dial;
    };
    for (const [i, name] of this.spec.dials.order.split(' ').entries()) {
      const dial = add(name, big);
      dial.position.set((b.w + (i ? -1 : 1) * b.dialGap) * MM, y, z);
      dial.rotation.y = Math.PI;                              // facing the driver
    }
    const D = GAME.cabin.display, [canvas, g] = makeCanvas(D.pixels, Math.round(D.pixels * D.high / D.wide)), texture = new THREE.CanvasTexture(canvas);
    texture.colorSpace = THREE.SRGBColorSpace;
    const screen = new THREE.Mesh(new THREE.PlaneGeometry(D.wide * MM, D.high * MM), new THREE.MeshBasicMaterial({ map: texture }));
    screen.position.set(b.w * MM, y - b.displayDrop * MM, z); screen.rotation.y = Math.PI;
    group.add(screen);
    out.display = { g, texture, shown: '' };
    group.visible = false;
    this.group.add(group);
    out.group = group; out.add = add;
    return out;
  }

  // The extra dial for the turbo's pressure, turned to the driver. The Supra has one built in, other cars get it in a small housing together with a turbo.
  boostGauge() {
    const { interior: { boostGauge: G, eye }, dimensions: { wheelbase, lowered }, dials: { boost } } = this.spec;
    if (boost && !this.dials.boost) {
      const place = ({ s, w, h }) => new THREE.Vector3(w * MM, (h - lowered) * MM, (wheelbase / 2 - s) * MM), dial = this.dials.add('boost', G.radius * MM);
      dial.position.copy(place(G)); dial.quaternion.setFromRotationMatrix(new THREE.Matrix4().lookAt(place(eye), dial.position, CarView.up)); dial.translateZ(GAME.cabin.dialLift * MM);
      if (G.housing === 'added') {
        const cup = new Shape(), r = (G.radius + GAME.cabin.gaugeEdge) * MM, back = -GAME.cabin.dialLift * MM;
        cup.bar([[0, 0, back - G.depth * MM, r * 0.7], [0, 0, back - G.depth * 0.6 * MM, r], [0, 0, back, r]], 24, { capped: true });
        const shape = cup.geometry();
        shape.setAttribute('shade', new THREE.BufferAttribute(new Float32Array(cup.count).fill(1), 1));
        dial.add(new THREE.Mesh(shape, this.materials.gauge));
      }
    }
    if (this.dials.boost) this.dials.boost.dial.visible = Boolean(boost);
  }

  // Redraw the cabin dial faces, for km/h or mph. A rev counter with a lamp for the second camshaft has a face with it dark and one with it lit.
  setFaces(units) {
    const size = GAME.cabin.dialPixels, { camLamp: word, look } = this.spec.dials;
    for (const name of ['speed', 'revs', ...(this.spec.dials.boost ? ['boost'] : [])]) {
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

  // The car's own wheels take on the look of the material that the paint names, unless they have been given a colour of their own.
  setPaint(paint) {
    const { materials, drawing, paints } = this.spec, M = this.materials, { rims } = this.chosen;
    const give = (material, { color, metallic, roughness }) => { material.color.set(color); material.metalness = metallic; material.roughness = roughness; };
    const own = materials['wheels' in paint ? paint.wheels : Object.values(paints)[0].wheels];
    give(M.paint, paint); M.paint.clearcoat = 'coat' in paint ? paint.coat : materials.paint.coat;
    give(M[drawing.wheels], own);
    give(this.ownRim, 'color' in rims ? rims : own); give(this.kit.rim, 'color' in rims ? rims : GARAGE.materials.rim);
  }

  setInside(inside) {
    const C = GAME.cabin, M = this.materials;
    this.dials.group.visible = inside;
    for (const back of this.backs) back.visible = inside;
    M.glass.opacity = inside ? C.glassInside : (this.windows || this.spec.materials.glass).alpha;
    for (const name of this.spec.drawing.brighten.split(' ')) M[name].envMapIntensity = this.place.strength * (inside ? C.lightInside : 1);
  }

  update(car, dt) {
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
    this.sunOnCar.value = ease(this.sunOnCar.value, this.place.lightAt(at[0], at[2]), GAME.light.shadeSpeed, dt);

    const { light, from, distance } = this.place;
    light.target.position.fromArray(at);
    light.position.fromArray(at).addScaledVector(from, distance);
    light.updateMatrixWorld(); light.target.updateMatrixWorld();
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
    if (this.spec.dials.boost) this.dials.boost.hand.rotation.z = -dialAngle(this.spec.dials.boost, boost);
  }
}
CarView.twist = new THREE.Quaternion();
CarView.up = new THREE.Vector3(0, 1, 0);

// Lets a light throw the car's shadow, sharp enough for the few metres around it.
function castCarShadow(light) {
  const S = GAME.light.carShadow, eye = light.shadow.camera;
  light.castShadow = true;
  light.shadow.mapSize.set(S.pixels, S.pixels);
  eye.left = eye.bottom = -S.size / 2; eye.right = eye.top = S.size / 2; eye.near = 1; eye.far = S.distance * 2;
  light.shadow.bias = S.bias; light.shadow.normalBias = S.normalBias; light.shadow.radius = S.softness;
}
