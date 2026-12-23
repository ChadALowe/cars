// What the player has picked, kept between visits where the browser allows it. Paint, garage parts and best laps belong to each car.
class Choices {
  constructor(saved) {
    this.values = { ...GAME.choices }; this.listeners = [];
    this.paints = {}; this.tunes = {}; this.bests = {}; this.tunedBests = {};
    for (const [name, spec] of Object.entries(CARS)) { this.paints[name] = Object.keys(spec.paints)[0]; this.tunes[name] = standardParts(name); this.bests[name] = this.tunedBests[name] = 0; }
    let kept = {};
    try { kept = JSON.parse(localStorage.getItem(GAME.storage.name)) || {}; } catch { /* private window or blocked storage: start fresh */ }
    for (const from of [kept, saved || {}]) {
      for (const name of Object.keys(this.values)) if (typeof from[name] === 'string') this.values[name] = from[name];
      for (const name of Object.keys(CARS)) {
        // before there was a second car, one paint and one best lap were kept, both the Golf's
        const first = name === GAME.storage.firstCar, paint = from.paints ? from.paints[name] : first && from.paint, best = from.bests ? from.bests[name] : first && from.best;
        if (Object.hasOwn(PAINTS[name], paint)) this.paints[name] = paint;
        if (Number.isFinite(best) && best > 0) this.bests[name] = best;
        // parts that the garage no longer has are left off
        for (const [place, option] of Object.entries((from.tunes && from.tunes[name]) || {})) if (Object.hasOwn(OFFERS[name], place) && Object.hasOwn(OFFERS[name][place].options, option)) this.tunes[name][place] = option;
        const tunedBest = from.tunedBests && from.tunedBests[name];
        if (Number.isFinite(tunedBest) && tunedBest > 0) this.tunedBests[name] = tunedBest;
      }
    }
    if (!Object.hasOwn(CARS, this.values.car)) this.values.car = GAME.choices.car;
  }
  // The parts on the car in use, as { place: option }.
  get tune() { return this.tunes[this.values.car]; }
  get(name) {
    const { car } = this.values;
    if (name === 'paint') return this.paints[car];
    if (name === 'kit') return kitOn(car, this.tune) || '';
    return name in this.tune ? this.tune[name] : this.values[name];
  }
  set(name, value) {
    if (this.get(name) === value) return;
    const { car } = this.values;
    if (name === 'paint') this.paints[car] = value;
    else if (name === 'kit') this.tunes[car] = { ...this.tune, ...kitParts(car, value) };
    else if (name in this.tune) this.tunes[car] = { ...this.tune, [name]: value };
    else this.values[name] = value;
    this.keep(); this.tell(name);
  }
  // A car whose parts make it drive in another way keeps best laps of its own.
  get records() {
    const { car } = this.values;
    if (this.checked !== this.tune) { this.checked = this.tune; this.other = drivesOtherwise(car, tuned(car, this.tune)); }
    return this.other ? this.tunedBests : this.bests;
  }
  get best() { return this.records[this.values.car]; }
  set best(time) { this.records[this.values.car] = time; }
  tell(name) { for (const listener of this.listeners) listener(name, this.get(name)); }
  keep() { try { localStorage.setItem(GAME.storage.name, JSON.stringify(this.all)); } catch { /* fine, it just isn't remembered */ } }
  get all() { return { ...this.values, paints: this.paints, tunes: this.tunes, bests: this.bests, tunedBests: this.tunedBests }; }
}
