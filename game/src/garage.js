// The garage's screen: pages of parts under the picture (or beside it), and the figures that they change over it.
class GarageScreen {
  // `turn` shows a place on the car: it gets the camera's view, or nothing for the whole car. `rev` gets true while the engine is to be revved.
  // `colored` tells whether the car wears any part that takes the colour chosen for them.
  constructor(choices, { turn, rev, colored }) {
    this.choices = choices; this.turn = turn; this.colored = colored; this.page = 0; this.tabs = [];
    const pages = byId('pages');
    GARAGE.pages.forEach(({ name }, i) => {
      const tab = document.createElement('button');
      tab.textContent = name; tab.id = `page-${i}`; tab.setAttribute('role', 'tab'); tab.setAttribute('aria-controls', 'shelf');
      tab.addEventListener('click', () => this.open(i));
      pages.append(tab); this.tabs.push(tab);
    });
    pages.addEventListener('keydown', event => {
      const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
      if (!step) return;
      event.preventDefault();
      this.open((this.page + step + this.tabs.length) % this.tabs.length); this.tabs[this.page].focus();
    });
    // held down with a finger, the mouse or a key
    const button = byId('bay-rev'), press = this.press = on => { button.classList.toggle('pressed', on); rev(on); };
    button.addEventListener('pointerdown', event => { button.setPointerCapture(event.pointerId); press(true); });
    for (const type of ['pointerup', 'pointercancel', 'lostpointercapture', 'blur']) button.addEventListener(type, () => press(false));
    button.addEventListener('keydown', event => { if ((event.key === ' ' || event.key === 'Enter') && !event.repeat) { event.preventDefault(); press(true); } });
    button.addEventListener('keyup', () => press(false));
  }

  // Everything for the car in use, from the first page.
  enter() {
    const none = { power: 0, weight: 0, sprint: 0, top: 0, grip: 0 };            // shown as dashes until they are worked out
    this.car = this.choices.get('car'); this.showFigures(none, none, this.choices.get('units')); this.open(0, true);
  }

  open(page, atOnce = false) {
    const shelf = byId('shelf'), { places } = GARAGE.pages[page];
    this.page = page;
    this.tabs.forEach((tab, i) => { tab.setAttribute('aria-selected', i === page); tab.tabIndex = i === page ? 0 : -1; });
    shelf.setAttribute('aria-labelledby', `page-${page}`);
    shelf.replaceChildren(...places.split(' ').map(place => this.place(place)));
    shelf.scrollTop = 0;
    this.refresh();
    this.turn(this.view(places.split(' ')[0]), atOnce);
  }

  // One thing to choose: its name, the options, and a line about the one that is on.
  place(what) {
    const [box, title, choice, line] = ['div', 'p', 'div', 'p'].map(kind => document.createElement(kind)), { words } = GARAGE;
    const dotted = what === 'paint' || what === 'rims', offers = what === 'kit' ? GARAGE.kits : what === 'paint' ? PAINTS[this.car] : OFFERS[this.car][what].options;
    title.textContent = what in words ? words[what] : OFFERS[this.car][what].name;
    title.id = `title-${what}`; title.className = 'title'; choice.className = 'choice'; line.className = 'line';
    box.className = dotted ? 'dots' : what === 'kit' ? 'kits' : 'chips'; box.dataset.place = what;
    box.setAttribute('role', 'radiogroup'); box.setAttribute('aria-labelledby', title.id);
    for (const [id, offer] of Object.entries(offers)) choice.append(this.choices.pick(what, id, dotted ? [['dot', '', this.color(what, offer)], ['name', offer.name]] : [['name', offer.name]]));
    choice.addEventListener('change', () => { this.refresh(); this.turn(this.view(what)); });
    box.append(title, choice, line);
    return box;
  }
  // A dot for "as it comes" shows the colour that the car's own wheels have.
  color(what, offer) {
    if ('color' in offer) return offer.color;
    const { materials, paints } = CARS[this.car], paint = PAINTS[this.car][this.choices.get('paint')], { wheels } = 'wheels' in paint ? paint : Object.values(paints)[0];
    return materials[wheels].color;
  }
  view(what) {
    if (what === 'kit' || what === 'paint' || !('view' in OFFERS[this.car][what])) return null;
    const { view, ...place } = OFFERS[this.car][what], other = 'side' in place && place.side.split('.').reduce((tree, key) => tree[key], CARS[this.car]) < 0;
    return other ? [-view[0], ...view.slice(1)] : view;
  }

  // Show which options are on, after a kit has changed several at once.
  refresh() {
    for (const box of byId('shelf').children) {
      const { place } = box.dataset, on = this.choices.get(place);
      for (const input of box.querySelectorAll('input')) input.checked = input.value === on;
      box.querySelector('.line').textContent = this.line(place, on);
    }
  }
  line(place, on) {
    const { words, kits } = GARAGE;
    if (place === 'paint') return '';
    if (place === 'kit' && !on) return words.mixed;
    if (place === 'finish' && !this.colored()) return words.nothing;
    const option = place === 'kit' ? kits[on] : OFFERS[this.car][place].options[on];
    return 'line' in option ? option.line : '';
  }

  // `now` and `standard`: { power, weight, sprint, top, grip }.
  showFigures(now, standard, units) {
    const mph = units === 'mph', F = GARAGE.figures, minus = '\u2212';
    const rows = [
      ['Power', 'power', 0, 'hp'], ['Weight', 'weight', 0, 'kg'], [`0\u2013${mph ? F.sprintMph : F.sprint}`, 'sprint', 1, 's'], ['Top speed', 'top', 0, mph ? 'mph' : 'km/h'], ['Grip', 'grip', 2, 'g'],
    ];
    const show = (value, digits) => value.toLocaleString('en', { minimumFractionDigits: digits, maximumFractionDigits: digits });
    byId('figures').replaceChildren(...rows.map(([name, key, digits, unit]) => {
      const box = document.createElement('div'), what = document.createElement('dt'), value = document.createElement('dd'), small = document.createElement('small'), than = document.createElement('dd');
      const by = Number((Number(now[key].toFixed(digits)) - Number(standard[key].toFixed(digits))).toFixed(digits));
      what.textContent = name; value.textContent = now[key] ? show(now[key], digits) : '\u2013'; small.textContent = unit; value.append(' ', small);
      than.className = 'than'; than.textContent = by ? `${by > 0 ? '+' : minus}${show(Math.abs(by), digits)}` : '';
      box.append(what, value, than);
      return box;
    }));
  }
}
