// Every sound is made in the browser. The engine is a set of loops, each a row of firing pulses for one engine speed,
// faded into each other and sped up or slowed down to match the revs.
class Sound {
  constructor() { this.context = null; this.on = true; this.hornDown = false; this.level = 0; }

  // Browsers only allow sound after a tap or key press, so this runs from the Drive button.
  start() {
    if (this.context) { this.context.resume().catch(() => {}); return; }
    const Context = window.AudioContext || window.webkitAudioContext;
    if (!Context) return;
    try { this.build(new Context()); } catch (problem) { console.warn('No sound:', problem); this.context = null; }
  }

  build(context) {
    const S = GAME.sound;
    this.context = context;
    this.master = context.createGain(); this.master.gain.value = 0;
    const press = context.createDynamicsCompressor();
    press.threshold.value = S.pressFrom; press.ratio.value = S.pressRatio;
    this.master.connect(press); press.connect(context.destination);
    const noise = this.noise = context.createBuffer(1, context.sampleRate * 2, context.sampleRate), data = noise.getChannelData(0), rand = randomFrom(S.seed);
    for (let i = 0; i < data.length; i++) data[i] = rand() * 2 - 1;

    this.engineTone = context.createBiquadFilter(); this.engineTone.type = 'lowpass'; this.engineTone.Q.value = S.engine.focus;
    this.engineLevel = context.createGain(); this.engineLevel.gain.value = 0;
    this.engineTone.connect(this.engineLevel); this.engineLevel.connect(this.master);
    this.loops = S.engine.loops.map(rpm => {
      const source = context.createBufferSource(), gain = context.createGain();
      source.buffer = this.engineLoop(rpm); source.loop = true; gain.gain.value = 0;
      source.connect(gain); gain.connect(this.engineTone); source.start();
      return { rpm, source, gain };
    });
    const hiss = (type, frequency, q) => {
      const source = context.createBufferSource(), filter = context.createBiquadFilter(), gain = context.createGain();
      source.buffer = noise; source.loop = true; source.loopStart = rand() * 0.5;
      filter.type = type; filter.frequency.value = frequency; filter.Q.value = q; gain.gain.value = 0;
      source.connect(filter); filter.connect(gain); gain.connect(this.master); source.start(0, rand());
      return { filter, gain };
    };
    this.intake = hiss('bandpass', S.intake.pitch, S.intake.focus);
    this.squeal = [hiss('bandpass', S.squeal.low, S.squeal.focus), hiss('bandpass', S.squeal.high, S.squeal.highFocus)];
    this.road = hiss('lowpass', S.road.pitch, S.road.focus);
    this.soft = hiss('lowpass', S.grass.pitch, S.grass.focus);
    this.wind = hiss('bandpass', S.wind.pitch, S.wind.focus);
    this.scrape = hiss('bandpass', S.scrape.pitch, S.scrape.focus);

    this.hornLevel = context.createGain(); this.hornLevel.gain.value = 0;
    const mellow = context.createBiquadFilter(); mellow.type = 'lowpass'; mellow.frequency.value = S.horn.tone;
    for (const pitch of S.horn.pitches) { const o = context.createOscillator(); o.type = 'sawtooth'; o.frequency.value = pitch; o.connect(mellow); o.start(); }
    mellow.connect(this.hornLevel); this.hornLevel.connect(this.master);
  }

  // Four pulses for every two turns of the crank. Each sets the exhaust ringing at a few fixed pitches.
  engineLoop(rpm) {
    const E = GAME.sound.engine, rate = this.context.sampleRate, turns = E.cycles, long = Math.round(turns * 120 / rpm * rate), buffer = this.context.createBuffer(1, long, rate), out = buffer.getChannelData(0);
    const rand = randomFrom(Math.round(rpm)), cylinders = E.cylinders, gap = long / (turns * 4);
    for (let k = 0; k < turns * 4; k++) {
      const at = Math.round((k + rand.range(-E.unsteady, E.unsteady)) * gap), size = cylinders[k % 4] * rand.range(1 - E.rough, 1 + E.rough);
      for (const [pitch, ring, level] of E.rings) {
        const n = Math.min(Math.round(ring * 6 * rate), long), step = TAU * pitch * rand.range(1 - E.detune, 1 + E.detune) / rate, fade = Math.exp(-1 / (ring * rate));
        for (let i = 0, a = size * level; i < n; i++, a *= fade) out[(at + i + long) % long] += Math.sin(i * step) * a * Math.min(1, i / (E.attack * rate));
      }
      const n = Math.round(E.puff * 5 * rate), fade = Math.exp(-1 / (E.puff * rate));
      for (let i = 0, a = size * E.puffLevel; i < n; i++, a *= fade) out[(at + i + long) % long] += (rand() * 2 - 1) * a;
    }
    // squash the peaks a little: that adds the overtones a small speaker can play
    const level = () => { let power = 0; for (let i = 0; i < long; i++) power += out[i] * out[i]; return Math.sqrt(power / long); };
    const push = E.rasp / level();
    for (let i = 0; i < long; i++) out[i] = Math.tanh(out[i] * push);
    const scale = E.loudness / level();
    for (let i = 0; i < long; i++) out[i] *= scale;
    return buffer;
  }

  set(param, value, time = GAME.sound.follow) { param.setTargetAtTime(value, this.context.currentTime, time); }

  update(car, { quiet, inside }) {
    if (!this.context) return;
    const S = GAME.sound, E = S.engine, rpm = clamp(car.rpm, E.slowest, E.fastest), gas = car.engine.cut ? 0 : car.engine.throttle, speed = Math.hypot(car.vel[0], car.vel[2]);
    this.set(this.master.gain, this.on && !quiet ? S.volume : 0, S.fade);
    let i = 0;
    while (i < this.loops.length - 2 && rpm > this.loops[i + 1].rpm) i++;
    const mix = clamp((rpm - this.loops[i].rpm) / (this.loops[i + 1].rpm - this.loops[i].rpm), 0, 1);
    this.loops.forEach((loop, k) => {
      const share = k === i ? Math.cos(mix * Math.PI / 2) : k === i + 1 ? Math.sin(mix * Math.PI / 2) : 0;
      this.set(loop.gain.gain, share); this.set(loop.source.playbackRate, rpm / loop.rpm, S.quick);
    });
    const pulling = lerp(E.coasting, 1, gas), revs = rpm / E.fullAt;
    this.set(this.engineLevel.gain, pulling * lerp(E.idleLevel, E.topLevel, revs) * (inside ? E.insideLevel : 1));
    this.set(this.engineTone.frequency, (lerp(E.dull, E.bright, gas) + rpm * E.brighterPerRpm) * (inside ? E.insideTone : 1));
    this.set(this.intake.gain.gain, S.intake.level * gas * revs);
    this.set(this.intake.filter.frequency, S.intake.pitch * lerp(S.intake.shift[0], S.intake.shift[1], revs));

    let squeal = 0, grass = 0, touching = 0;
    for (const w of car.wheels) if (w.touching) {
      const share = Math.min(1, w.load / w.still) / 2;
      touching += 0.25;
      if (w.kind === ASPHALT) squeal += clamp((w.slide - S.squeal.from) / S.squeal.over, 0, 1) * share; else grass += 0.25;
    }
    this.level = ease(this.level, Math.min(1, squeal), S.squeal.speed, 1 / 60);
    this.squeal.forEach((s, k) => { this.set(s.gain.gain, this.level * (k ? S.squeal.highLevel : S.squeal.level)); this.set(s.filter.frequency, (k ? S.squeal.high : S.squeal.low) * lerp(S.squeal.shift[0], S.squeal.shift[1], this.level) * (1 + S.squeal.wobble * Math.sin(clock.value * S.squeal.wobblePace + k))); });
    this.set(this.road.gain.gain, S.road.level * clamp(speed / S.road.full, 0, 1) * (touching - grass));
    this.set(this.soft.gain.gain, S.grass.level * clamp(speed / S.grass.full, 0, 1) * grass);
    this.set(this.wind.gain.gain, S.wind.level * clamp(speed / S.wind.full, 0, S.wind.most) ** 2 * (inside ? S.wind.inside : 1));
    this.set(this.scrape.gain.gain, S.scrape.level * (car.scrape || 0));
    this.set(this.hornLevel.gain, this.hornDown ? S.horn.level : 0, S.quick);
  }

  // A thump whose weight and sharpness depend on what was hit and how fast.
  knock(strength, sharp = 0.5) {
    if (!this.context || !this.on) return;
    const c = this.context, S = GAME.sound.knock, now = c.currentTime, level = clamp(strength, 0, 1) * S.level;
    if (level <= 0) return;
    const source = c.createBufferSource(), filter = c.createBiquadFilter(), gain = c.createGain(), thump = c.createOscillator(), body = c.createGain();
    source.buffer = this.noise; filter.type = 'lowpass'; filter.frequency.value = lerp(S.dull, S.sharp, sharp);
    gain.gain.setValueAtTime(level, now); gain.gain.exponentialRampToValueAtTime(0.001, now + lerp(S.softTime, S.sharpTime, sharp));
    thump.frequency.setValueAtTime(S.pitch, now); thump.frequency.exponentialRampToValueAtTime(S.pitchEnd, now + S.pitchTime);
    body.gain.setValueAtTime(level * (1 - sharp), now); body.gain.exponentialRampToValueAtTime(0.001, now + S.thumpTime);
    source.connect(filter); filter.connect(gain); gain.connect(this.master); thump.connect(body); body.connect(this.master);
    source.start(now, Math.random()); source.stop(now + S.softTime + S.sharpTime); thump.start(now); thump.stop(now + S.thumpTime + S.sharpTime);
  }
}
