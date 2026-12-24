// Every sound is made in the browser. The engine is a set of loops, each a row of firing pulses for one engine speed,
// faded into each other and sped up or slowed down to match the revs. An engine with two camshafts has two such sets.
// A turbo adds a whistle that rises with the boost, and a sigh from its blow-off valve when the gas closes.
class Sound {
  constructor() { this.context = null; this.on = true; this.hornDown = false; this.level = 0; this.made = new Map(); this.running = []; this.charged = 0; }

  // Take over the engine note and horn of a car.
  useCar(spec) { this.car = spec.sound; if (this.context) this.fit(); }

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

    this.engineTone = context.createBiquadFilter(); this.engineTone.type = 'lowpass';
    this.engineLevel = context.createGain(); this.engineLevel.gain.value = 0;
    this.engineTone.connect(this.engineLevel); this.engineLevel.connect(this.master);
    const hiss = (type, frequency, q) => {
      const source = context.createBufferSource(), filter = context.createBiquadFilter(), gain = context.createGain();
      source.buffer = noise; source.loop = true; source.loopStart = rand() * 0.5;
      filter.type = type; filter.frequency.value = frequency; filter.Q.value = q; gain.gain.value = 0;
      source.connect(filter); filter.connect(gain); gain.connect(this.master); source.start(0, rand());
      return { filter, gain };
    };
    this.intake = hiss('bandpass', this.car.intake.pitch, this.car.intake.focus);
    this.squeal = [hiss('bandpass', S.squeal.low, S.squeal.focus), hiss('bandpass', S.squeal.high, S.squeal.highFocus)];
    this.road = hiss('lowpass', S.road.pitch, S.road.focus);
    this.soft = hiss('lowpass', S.grass.pitch, S.grass.focus);
    this.wind = hiss('bandpass', S.wind.pitch, S.wind.focus);
    this.scrape = hiss('bandpass', S.scrape.pitch, S.scrape.focus);
    this.rush = hiss('bandpass', S.turbo.pitch, S.turbo.focus);
    this.whistle = context.createOscillator(); this.whistleLevel = context.createGain(); this.whistleLevel.gain.value = 0;
    this.whistle.connect(this.whistleLevel); this.whistleLevel.connect(this.master); this.whistle.start();

    this.hornLevel = context.createGain(); this.hornLevel.gain.value = 0;
    this.hornTone = context.createBiquadFilter(); this.hornTone.type = 'lowpass';
    this.hornTone.connect(this.hornLevel); this.hornLevel.connect(this.master);
    this.fit();
  }

  // Put the chosen car's loops and horn in place of the last one's. The loops take a moment to work out, so they are kept.
  fit() {
    const { context, car } = this, { engine: E, intake, horn } = car;
    for (const source of this.running) { source.stop(); source.disconnect(); }
    // only what shapes the pulses matters here: an exhaust that is louder or brighter sounds from the same loops
    const kind = JSON.stringify([E.cycles, E.cylinders, E.unsteady, E.rough, E.detune, E.attack, E.puff, E.push, E.voices]);
    if (!this.made.has(kind)) this.made.set(kind, E.voices.map(voice => voice.loops.map(rpm => this.engineLoop(E, voice, rpm))));
    this.engineTone.Q.value = E.focus; this.intake.filter.Q.value = intake.focus; this.hornTone.frequency.value = horn.tone;
    this.voices = this.made.get(kind).map((buffers, v) => buffers.map((buffer, k) => {
      const source = context.createBufferSource(), gain = context.createGain();
      source.buffer = buffer; source.loop = true; gain.gain.value = 0;
      source.connect(gain); gain.connect(this.engineTone); source.start();
      return { rpm: E.voices[v].loops[k], source, gain };
    }));
    const tones = horn.pitches.map(pitch => { const o = context.createOscillator(); o.type = 'sawtooth'; o.frequency.value = pitch; o.connect(this.hornTone); o.start(); return o; });
    this.running = [...this.voices.flat().map(loop => loop.source), ...tones];
  }

  // One pulse for each cylinder in every two turns of the crank. Each sets the exhaust ringing at a few fixed pitches.
  engineLoop(E, voice, rpm) {
    const rate = this.context.sampleRate, turns = E.cycles, long = Math.round(turns * 120 / rpm * rate), buffer = this.context.createBuffer(1, long, rate), sum = new Float64Array(long);
    const rand = randomFrom(Math.round(rpm)), cylinders = E.cylinders, pulses = turns * cylinders.length, gap = long / pulses;
    for (let k = 0; k < pulses; k++) {
      const at = Math.round((k + rand.range(-E.unsteady, E.unsteady)) * gap), size = cylinders[k % cylinders.length] * rand.range(1 - E.rough, 1 + E.rough);
      for (const [pitch, ring, level] of voice.rings) {
        const n = Math.min(Math.round(ring * 6 * rate), long), step = TAU * pitch * rand.range(1 - E.detune, 1 + E.detune) / rate, fade = Math.exp(-1 / (ring * rate)), swell = E.attack * rate;
        // a sine wave that dies away; each sample follows from the two before it, which is much quicker than working out sines
        const keep = 2 * fade * Math.cos(step), drop = fade * fade;
        for (let i = 1, j = (at + 1 + long) % long, wave = size * level * fade * Math.sin(step), last = 0; i < n; i++) {
          sum[j] += i < swell ? wave * i / swell : wave;
          const next = keep * wave - drop * last;
          last = wave; wave = next;
          if (++j === long) j = 0;
        }
      }
      const n = Math.round(E.puff * 5 * rate), fade = Math.exp(-1 / (E.puff * rate));
      for (let i = 0, a = size * voice.puffLevel; i < n; i++, a *= fade) sum[(at + i + long) % long] += (rand() * 2 - 1) * a;
    }
    if (E.push !== 1) { const steady = sum.reduce((all, v) => all + v, 0) / long * (1 - E.push); for (let i = 0; i < long; i++) sum[i] -= steady; }
    // squash the peaks a little: that adds the overtones a small speaker can play
    const level = () => { let power = 0; for (let i = 0; i < long; i++) power += sum[i] * sum[i]; return Math.sqrt(power / long); };
    const push = voice.rasp / level();
    for (let i = 0; i < long; i++) sum[i] = Math.tanh(sum[i] * push);
    const scale = voice.loudness / level();
    for (let i = 0; i < long; i++) sum[i] *= scale;
    buffer.copyToChannel(Float32Array.from(sum), 0);
    return buffer;
  }

  set(param, value, time = GAME.sound.follow) { param.setTargetAtTime(value, this.context.currentTime, time); }

  update(car, { quiet, inside }) {
    if (!this.context) return;
    const S = GAME.sound, { engine: E, intake: I, horn: H } = this.car, rpm = clamp(car.rpm, E.slowest, E.fastest), gas = car.engine.cut ? 0 : car.engine.throttle, speed = Math.hypot(car.vel[0], car.vel[2]);
    this.set(this.master.gain, this.on && !quiet ? S.volume : 0, S.fade);
    const now = car.engine.wild ? 1 : 0;
    this.voices.forEach((loops, v) => {
      let i = 0;
      while (i < loops.length - 2 && rpm > loops[i + 1].rpm) i++;
      const mix = clamp((rpm - loops[i].rpm) / (loops[i + 1].rpm - loops[i].rpm), 0, 1);
      loops.forEach((loop, k) => {
        const share = v !== now ? 0 : k === i ? Math.cos(mix * Math.PI / 2) : k === i + 1 ? Math.sin(mix * Math.PI / 2) : 0;
        this.set(loop.gain.gain, share); this.set(loop.source.playbackRate, rpm / loop.rpm, S.quick);
      });
    });
    const pulling = lerp(E.coasting, 1, gas), revs = rpm / E.fullAt;
    this.set(this.engineLevel.gain, pulling * lerp(E.idleLevel, E.topLevel, revs) * (inside ? E.insideLevel : 1));
    this.set(this.engineTone.frequency, (lerp(E.dull, E.bright, gas) + rpm * E.brighterPerRpm) * (inside ? E.insideTone : 1));
    this.set(this.intake.gain.gain, I.level * gas * revs);
    this.set(this.intake.filter.frequency, I.pitch * lerp(I.shift[0], I.shift[1], revs));
    this.turbo(car.engine, inside);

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
    this.set(this.hornLevel.gain, this.hornDown ? H.level : 0, S.quick);
  }

  // Whistle and rush of the turbo. Closing the gas with pressure in the pipes opens the blow-off valve.
  turbo({ boost, throttle }, inside) {
    const T = this.car.turbo, S = GAME.sound.turbo, level = T ? boost ** S.curve * (inside ? S.inside : 1) : 0;
    this.set(this.whistleLevel.gain, T ? T.whistle * level : 0); this.set(this.rush.gain.gain, T ? T.rush * level : 0);
    if (!T) return;
    const pitch = lerp(T.pitch[0], T.pitch[1], boost);
    this.set(this.whistle.frequency, pitch); this.set(this.rush.filter.frequency, pitch * S.rushPitch);
    if (throttle > S.pulling) this.charged = boost;
    else if (throttle < S.closed && this.charged > 0) { if (this.charged > S.least) this.sigh(this.charged); this.charged = 0; }
  }

  // The blow-off valve: a sigh that falls in pitch, broken up by the flutter of the stalling turbo.
  sigh(strength) {
    const { sigh: V } = this.car.turbo, c = this.context, now = c.currentTime, end = now + V.time;
    const source = c.createBufferSource(), filter = c.createBiquadFilter(), gain = c.createGain(), beat = c.createGain();
    source.buffer = this.noise; filter.type = 'bandpass'; filter.Q.value = V.focus;
    filter.frequency.setValueAtTime(V.pitch[0], now); filter.frequency.exponentialRampToValueAtTime(V.pitch[1], end);
    gain.gain.setValueAtTime(V.level * strength, now); gain.gain.exponentialRampToValueAtTime(0.001, end);
    for (let i = 0; i < V.flutters; i++) {
      const at = now + V.time * (i + 0.5) / (V.flutters + 1);
      beat.gain.setTargetAtTime(1 - V.depth, at, V.snap); beat.gain.setTargetAtTime(1, at + V.time * 0.4 / (V.flutters + 1), V.snap);
    }
    source.connect(filter); filter.connect(gain); gain.connect(beat); beat.connect(this.master);
    source.start(now, Math.random()); source.stop(end + 0.05);
  }

  // A burst of noise through a filter, dying away, with a falling low tone under it.
  burst({ level, type, pitch, focus, time, thump, from, to, fall, last }) {
    const c = this.context, now = c.currentTime;
    const source = c.createBufferSource(), filter = c.createBiquadFilter(), gain = c.createGain(), tone = c.createOscillator(), body = c.createGain();
    source.buffer = this.noise; filter.type = type; filter.frequency.value = pitch; filter.Q.value = focus;
    gain.gain.setValueAtTime(level, now); gain.gain.exponentialRampToValueAtTime(0.001, now + time);
    tone.frequency.setValueAtTime(from, now); tone.frequency.exponentialRampToValueAtTime(to, now + fall);
    body.gain.setValueAtTime(thump, now); body.gain.exponentialRampToValueAtTime(0.001, now + last);
    source.connect(filter); filter.connect(gain); gain.connect(this.master); tone.connect(body); body.connect(this.master);
    source.start(now, Math.random()); source.stop(now + time * 1.2); tone.start(now); tone.stop(now + last * 1.2);
  }

  // A thump whose weight and sharpness depend on what was hit and how fast.
  knock(strength, sharp = 0.5) {
    const S = GAME.sound.knock, level = clamp(strength, 0, 1) * S.level;
    if (!this.context || !this.on || level <= 0) return;
    this.burst({ level, type: 'lowpass', pitch: lerp(S.dull, S.sharp, sharp), focus: S.focus, time: lerp(S.softTime, S.sharpTime, sharp),
      thump: level * (1 - sharp), from: S.pitch, to: S.pitchEnd, fall: S.pitchTime, last: S.thumpTime });
  }

  // A crack from the exhaust.
  pop(strength) {
    const P = this.car && this.car.pop, level = strength * P.level;
    if (!this.context || !this.on || level <= 0) return;
    this.burst({ level, type: 'bandpass', pitch: P.pitch * lerp(P.vary[0], P.vary[1], Math.random()), focus: P.focus, time: P.time, thump: level * P.thump, from: P.from, to: P.to, fall: P.time, last: P.time });
  }
}
