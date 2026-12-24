// Rubber on the road, smoke from the tyres, dust from the verge and pops from the exhaust.
class SkidMarks {
  constructor(scene, land) {
    const S = GAME.skids, n = this.count = S.count;
    this.land = land; this.next = 0; this.trails = Array.from({ length: 4 }, () => null);
    const position = new THREE.BufferAttribute(new Float32Array(n * 12), 3), color = new THREE.BufferAttribute(new Float32Array(n * 16), 4), index = [];
    position.setUsage(THREE.DynamicDrawUsage); color.setUsage(THREE.DynamicDrawUsage);
    for (let i = 0; i < n; i++) { const k = i * 4; index.push(k, k + 1, k + 2, k + 2, k + 1, k + 3); }
    this.geometry = new THREE.BufferGeometry();
    this.geometry.setAttribute('position', position); this.geometry.setAttribute('color', color); this.geometry.setIndex(index);
    const mesh = new THREE.Mesh(this.geometry, new THREE.MeshBasicMaterial({ vertexColors: true, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -3, side: THREE.DoubleSide }));
    mesh.frustumCulled = false; mesh.renderOrder = 2;
    scene.add(mesh);
    this.tones = { asphalt: tint(S.rubber), soil: tint(S.soil) };
    this.ground = { h: 0, nx: 0, ny: 1, nz: 0, kind: 0 };
  }
  update(car) {
    const S = GAME.skids, position = this.geometry.attributes.position, color = this.geometry.attributes.color;
    let from = Infinity, to = -1;
    car.wheels.forEach((w, i) => {
      const strength = w.touching ? clamp((w.slide - S.from) / (S.full - S.from), 0, 1) * (w.kind === ASPHALT ? 1 : S.onGrass) : 0;
      if (strength <= S.faintest) { this.trails[i] = null; return; }
      const x = car.pos[0] + w.arm[0], z = car.pos[2] + w.arm[2], g = this.land.at(x, z, this.ground), trail = this.trails[i], tone = this.tones[w.kind === ASPHALT ? 'asphalt' : 'soil'];
      if (trail && Math.hypot(x - trail.x, z - trail.z) < S.every) return;
      const dx = trail ? x - trail.x : car.vel[0], dz = trail ? z - trail.z : car.vel[2], long = Math.hypot(dx, dz) || 1, half = S.width / 2, y = g.h + S.lift;
      const here = { x, z, strength, left: [x + dz / long * half, y, z - dx / long * half], right: [x - dz / long * half, y, z + dx / long * half] };
      if (trail && long < S.longest) {
        const k = this.next; this.next = (k + 1) % this.count;
        position.array.set([...(trail.left), ...(trail.right), ...here.left, ...here.right], k * 12);
        const a = trail.strength * S.dark, b = strength * S.dark;
        color.array.set([...tone, a, ...tone, a, ...tone, b, ...tone, b], k * 16);
        from = Math.min(from, k); to = Math.max(to, k);
      }
      this.trails[i] = here;
    });
    if (to < 0) return;
    position.clearUpdateRanges(); color.clearUpdateRanges();
    position.addUpdateRange(from * 12, (to - from + 1) * 12); color.addUpdateRange(from * 16, (to - from + 1) * 16);
    position.needsUpdate = color.needsUpdate = true;
  }
  clear() { this.geometry.attributes.color.array.fill(0); this.geometry.attributes.color.clearUpdateRanges(); this.geometry.attributes.color.needsUpdate = true; this.trails.fill(null); }
}

class Puffs {
  constructor(scene) {
    const P = GAME.puffs, n = this.count = P.count;
    this.next = 0; this.due = [0, 0, 0, 0];
    this.items = Array.from({ length: n }, () => ({ life: 0, span: 1, vx: 0, vy: 0, vz: 0, grow: 0 }));
    const g = this.geometry = new THREE.BufferGeometry();
    for (const [name, size] of [['position', 3], ['look', 3], ['tone', 3]]) { const a = new THREE.BufferAttribute(new Float32Array(n * size), size); a.setUsage(THREE.DynamicDrawUsage); g.setAttribute(name, a); }
    const [canvas, c] = makeCanvas(64, 64), rand = randomFrom(2);
    for (let i = 0; i < 26; i++) {
      const x = 32 + rand.range(-12, 12), y = 32 + rand.range(-12, 12), r = rand.range(8, 18), fade = c.createRadialGradient(x, y, 0, x, y, r);
      fade.addColorStop(0, 'rgba(255,255,255,0.13)'); fade.addColorStop(1, 'rgba(255,255,255,0)');
      c.fillStyle = fade; c.fillRect(0, 0, 64, 64);
    }
    this.material = new THREE.ShaderMaterial({
      uniforms: { map: { value: new THREE.CanvasTexture(canvas) }, scale: { value: 400 } }, transparent: true, depthWrite: false,
      vertexShader: `
        attribute vec3 look; attribute vec3 tone;                 // look: size, strength, turn
        uniform float scale;
        varying vec4 vTone; varying float vTurn; varying vec3 vRay;
        void main() {
          vec4 mv = viewMatrix * vec4( position, 1.0 );
          vRay = ( vec4( mv.xyz, 0.0 ) * viewMatrix ).xyz;
          vTone = vec4( tone, look.y * smoothstep( ${glslNumber(P.nearFade[0])}, ${glslNumber(P.nearFade[1])}, - mv.z ) );
          vTurn = look.z;
          gl_PointSize = look.y > 0.0 ? min( look.x * scale / max( - mv.z, 0.1 ), ${glslNumber(P.largest)} ) : 0.0;
          gl_Position = projectionMatrix * mv;
        }`,
      fragmentShader: `
        uniform sampler2D map;
        varying vec4 vTone; varying float vTurn; varying vec3 vRay;
        ${AIR_GLSL}
        void main() {
          vec2 p = gl_PointCoord - 0.5;
          float c = cos( vTurn ), s = sin( vTurn );
          float a = texture2D( map, mat2( c, -s, s, c ) * p * 1.1 + 0.5 ).a * vTone.a;
          if ( a < 0.004 ) discard;
          gl_FragColor = vec4( addHaze( vTone.rgb, vRay ), a );
          #include <tonemapping_fragment>
          #include <colorspace_fragment>
        }`,
    });
    const cloud = new THREE.Points(g, this.material);
    cloud.frustumCulled = false; cloud.renderOrder = 12;
    scene.add(cloud);
    this.tones = { smoke: tint(P.smoke), dust: tint(P.dust) };
  }
  add(x, y, z, vx, vy, vz, { size, grow, strength, span, tone }) {
    const k = this.next; this.next = (k + 1) % this.count;
    Object.assign(this.items[k], { life: span, span, vx, vy, vz, grow, strength });
    const a = this.geometry.attributes;
    a.position.array.set([x, y, z], k * 3); a.look.array.set([size, 0, Math.random() * TAU], k * 3); a.tone.array.set(tone, k * 3);
    a.tone.needsUpdate = true;
  }
  fromCar(car, dt) {
    const P = GAME.puffs, speed = Math.hypot(car.vel[0], car.vel[2]);
    car.wheels.forEach((w, i) => {
      if (!w.touching) return;
      const loose = w.kind !== ASPHALT, amount = loose ? clamp(speed / P.dustFull, 0, 1) * (P.dustRolling + w.slide) * (w.front ? P.dustFront : 1) : clamp((w.slide - P.smokeFrom) / P.smokeOver, 0, 1);
      this.due[i] += amount * (loose ? P.dustRate : P.smokeRate) * dt;
      while (this.due[i] >= 1) {
        this.due[i]--;
        const j = () => (Math.random() - 0.5) * P.spread, k = loose ? P.dustCarry : P.smokeCarry;
        this.add(car.pos[0] + w.arm[0] + j(), car.pos[1] + w.arm[1] + P.above, car.pos[2] + w.arm[2] + j(), car.vel[0] * k + j() * P.scatter, lerp(P.rise[0], P.rise[1], Math.random()), car.vel[2] * k + j() * P.scatter,
          loose ? { size: P.dustSize, grow: P.dustGrow, strength: P.dustStrength * Math.min(1, amount), span: P.dustSpan, tone: this.tones.dust } : { size: P.smokeSize, grow: P.smokeGrow, strength: P.smokeStrength * amount, span: P.smokeSpan, tone: this.tones.smoke });
      }
    });
  }
  update(dt, viewHeight, fov) {
    this.material.uniforms.scale.value = viewHeight / (2 * Math.tan(rad(fov) / 2));
    const a = this.geometry.attributes, p = a.position.array, l = a.look.array;
    const P = GAME.puffs, slow = Math.exp(-P.drag * dt), sink = Math.exp(-P.riseDrag * dt), { fadeIn, fadeOut } = P;
    let any = false;
    this.items.forEach((it, k) => {
      if (it.life <= 0) return;
      any = true;
      it.life -= dt;
      const t = 1 - Math.max(0, it.life) / it.span;
      it.vx *= slow; it.vz *= slow; it.vy *= sink;
      p[k * 3] += it.vx * dt; p[k * 3 + 1] += it.vy * dt; p[k * 3 + 2] += it.vz * dt;
      l[k * 3] += it.grow * dt;
      l[k * 3 + 1] = it.life <= 0 ? 0 : it.strength * Math.min(1, t * fadeIn) * (1 - t) ** fadeOut;
    });
    if (any || this.was) { a.position.needsUpdate = a.look.needsUpdate = true; }
    this.was = any;
  }
}

// Pops from the exhaust, each with a lick of flame, when the gas closes while the engine spins fast. Cars without them set none in their file.
class Backfire {
  constructor(pop) {
    const F = GAME.flame, [canvas, g] = makeCanvas(64, 128);
    const rgb = (hex, a) => `rgba(${[1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16)).join(',')},${a})`;
    // a teardrop: hot at the pipe (top of the picture), fading out at the tip
    const along = g.createLinearGradient(0, 0, 0, 128);
    [F.root, F.middle, F.tip].forEach((color, i) => along.addColorStop(F.at[i], rgb(color, F.solid[i])));
    along.addColorStop(1, rgb(F.tip, 0));
    g.filter = `blur(${F.soft}px)`; g.fillStyle = along;
    g.beginPath(); g.moveTo(22, 4); g.bezierCurveTo(4, 48, 14, 92, 32, 122); g.bezierCurveTo(50, 92, 60, 48, 42, 4); g.fill();
    const map = new THREE.CanvasTexture(canvas); map.colorSpace = THREE.SRGBColorSpace;
    const material = new THREE.MeshBasicMaterial({ map, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide, toneMapped: false, fog: false });
    const lick = new THREE.Group();
    for (const turn of [0, Math.PI / 2]) {
      const sheet = new THREE.Mesh(new THREE.PlaneGeometry(F.width, F.length), material), spoke = new THREE.Group();
      sheet.rotation.x = Math.PI / 2; sheet.position.z = -F.length / 2;          // from the pipe backwards, the hot end first
      sheet.renderOrder = 13; spoke.rotation.z = turn; spoke.add(sheet); lick.add(spoke);
    }
    this.licks = [lick, lick.clone()];                                           // the second for a car with pipes on both sides
    this.flame = new THREE.Group(); this.flame.add(...this.licks);
    this.flame.visible = false;
    this.pop = pop; this.due = []; this.lit = 0; this.armed = false;
  }
  useCar(spec, view) {
    const { s, w, h } = spec.exhaust, { wheelbase, lowered } = spec.dimensions;
    for (const [i, lick] of this.licks.entries()) lick.position.set((i ? -w : w) * MM, (h - lowered) * MM, (wheelbase / 2 - s) * MM);
    this.licks[1].visible = spec.kit.exhaust.mirrored === 'yes';
    view.group.add(this.flame);
    this.clear();
  }
  clear() { this.due.length = 0; this.lit = 0; this.armed = false; this.flame.visible = false; }
  update(car, dt) {
    const F = GAME.flame, M = car.setup.engine, [fewest, most] = M.pops, gas = car.engine.throttle;
    if (gas > F.pulling && car.rpm > M.popsFrom) this.armed = most > 0;
    else if (this.armed && gas < F.closed) {
      this.armed = false;
      const count = car.shifting > 0 ? 1 : Math.round(lerp(fewest, most, Math.random()));       // a gear change gives a single crack
      for (let i = 0; i < count; i++) this.due.push(i ? Math.random() * M.popsWithin : 0);
    }
    this.lit = Math.max(0, this.lit - dt);
    this.due = this.due.filter(wait => {
      if (wait > 0) return true;
      const strength = lerp(F.strength[0], F.strength[1], Math.random()), size = lerp(F.vary[0], F.vary[1], strength);
      this.pop(strength);
      this.lit = F.time;
      for (const lick of this.licks) { lick.scale.set(size, size, size * lerp(F.vary[0], F.vary[1], Math.random())); lick.rotation.z = Math.random() * TAU; }
      return false;
    }).map(wait => wait - dt);
    this.flame.visible = this.lit > 0;
  }
}
