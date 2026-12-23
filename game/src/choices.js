// What the player has picked, kept between visits where the browser allows it.
class Choices {
  constructor(saved) {
    this.values = { ...GAME.choices }; this.listeners = []; this.best = 0;
    let kept = {};
    try { kept = JSON.parse(localStorage.getItem(Choices.key)) || {}; } catch { /* private window or blocked storage: start fresh */ }
    for (const from of [kept, saved || {}]) {
      for (const name of Object.keys(this.values)) if (typeof from[name] === 'string') this.values[name] = from[name];
      if (Number.isFinite(from.best) && from.best > 0) this.best = from.best;
    }
    if (!(this.values.paint in GAME.paints)) this.values.paint = GAME.choices.paint;
  }
  get(name) { return this.values[name]; }
  set(name, value) { if (this.values[name] === value) return; this.values[name] = value; this.keep(); this.tell(name); }
  tell(name) { for (const listener of this.listeners) listener(name, this.values[name]); }
  keep() { try { localStorage.setItem(Choices.key, JSON.stringify(this.all)); } catch { /* fine, it just isn't remembered */ } }
  get all() { return { ...this.values, best: this.best }; }
}
Choices.key = 'golf-gti-drive';
