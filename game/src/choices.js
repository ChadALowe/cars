// What the player has picked, kept between visits where the browser allows it. Paint and best lap belong to each car.
class Choices {
  constructor(saved) {
    this.values = { ...GAME.choices }; this.listeners = [];
    this.paints = {}; this.bests = {};
    for (const [name, spec] of Object.entries(CARS)) { this.paints[name] = Object.keys(spec.paints)[0]; this.bests[name] = 0; }
    let kept = {};
    try { kept = JSON.parse(localStorage.getItem(Choices.key)) || {}; } catch { /* private window or blocked storage: start fresh */ }
    for (const from of [kept, saved || {}]) {
      for (const name of Object.keys(this.values)) if (typeof from[name] === 'string') this.values[name] = from[name];
      for (const name of Object.keys(CARS)) {
        // before there was a second car, one paint and one best lap were kept, both the Golf's
        const first = name === Choices.firstCar, paint = from.paints ? from.paints[name] : first && from.paint, best = from.bests ? from.bests[name] : first && from.best;
        if (Object.hasOwn(CARS[name].paints, paint)) this.paints[name] = paint;
        if (Number.isFinite(best) && best > 0) this.bests[name] = best;
      }
    }
    if (!Object.hasOwn(CARS, this.values.car)) this.values.car = GAME.choices.car;
  }
  get(name) { return name === 'paint' ? this.paints[this.values.car] : this.values[name]; }
  set(name, value) {
    if (this.get(name) === value) return;
    if (name === 'paint') this.paints[this.values.car] = value; else this.values[name] = value;
    this.keep(); this.tell(name);
  }
  get best() { return this.bests[this.values.car]; }
  set best(time) { this.bests[this.values.car] = time; }
  tell(name) { for (const listener of this.listeners) listener(name, this.get(name)); }
  keep() { try { localStorage.setItem(Choices.key, JSON.stringify(this.all)); } catch { /* fine, it just isn't remembered */ } }
  get all() { return { ...this.values, paints: this.paints, bests: this.bests }; }
}
Choices.key = 'golf-gti-drive';
Choices.firstCar = 'golf';
