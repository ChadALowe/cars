// What the garage offers, and what a car becomes with the chosen parts on it. The offers and all that they change are in
// garage.xml, and under "tuning" in each car's file.
const GARAGE = readSettings('garage');

// The places on one car that can be changed: { name, view, options }. An option is named by its key; the first one is the way the car comes.
const OFFERS = Object.fromEntries(Object.entries(CARS).map(([car, spec]) => {
  const without = spec.tuning.without.split(' '), places = {};
  for (const [place, what] of Object.entries(GARAGE.places)) {
    const { options } = place in spec.tuning ? spec.tuning[place] : what;
    places[place] = { ...what, options: Object.fromEntries(Object.entries(options).filter(([option]) => !without.includes(`${place}.${option}`))) };
  }
  return [car, places];
}));
const PAINTS = Object.fromEntries(Object.entries(CARS).map(([car, spec]) => [car, { ...spec.paints, ...GARAGE.paints }]));

const standardParts = car => Object.fromEntries(Object.entries(OFFERS[car]).map(([place, { options }]) => [place, Object.keys(options)[0]]));

// The parts that a kit puts on a car, on top of what it leaves alone.
function kitParts(car, kit) {
  const standard = standardParts(car), keeps = GARAGE.keeps.split(' '), { parts = {} } = { ...GARAGE.kits[kit] };
  return Object.fromEntries(Object.keys(standard).filter(place => !keeps.includes(place)).map(place => [place, place in parts ? parts[place] : standard[place]]));
}
// The kit that a car wears, or nothing if it is a mix of the player's own.
const kitOn = (car, parts) => Object.keys(GARAGE.kits).find(kit => Object.entries(kitParts(car, kit)).every(([place, option]) => parts[place] === option));

// A copy of some settings with one key changed. What doesn't change is shared, not copied.
function changed(tree, [key, ...rest], make, path) {
  const old = tree[key], copy = strict({ ...tree }, path);
  copy[key] = rest.length ? changed(old, rest, make, `${path}.${key}`) : make(old);
  return copy;
}
const each = (old, make) => (Array.isArray(old) ? old.map(make) : make(old));
const CHANGES = {
  set: (old, value) => value,
  plus: (old, value) => each(old, v => v + value),
  times: (old, value) => each(old, v => v * value),
  bend: (old, points, spec) => { const times = curve(points), { limit } = spec.drive.engine; return old.map(([rpm, v]) => [rpm, v * times(rpm / limit)]); },
};

// A car's settings with everything worked in that its parts change. The car as it comes gives its own settings back.
function tuned(car, parts) {
  const chosen = Object.entries(parts).map(([place, option]) => OFFERS[car][place].options[option]);
  const find = path => { const keys = path.split('.'); return keys.reduce((tree, key) => tree[key], keys[0] in CARS[car] ? CARS[car] : GARAGE); };
  let spec = CARS[car];
  for (const [way, change] of Object.entries(CHANGES)) for (const option of chosen) if (way in option) {
    for (const [path, value] of Object.entries(option[way])) {
      const by = typeof value === 'string' ? find(value) : value;
      spec = changed(spec, path.split('.'), old => change(old, by, spec), car);
    }
  }
  return spec;
}
// Whether a car's parts change how it drives, and not only how it looks.
const drivesOtherwise = (car, spec) => spec.drive !== CARS[car].drive || spec.dimensions !== CARS[car].dimensions;
