// Every tunable value lives in the XML files in config/: game.xml, and one for each car. Asking for a key that isn't there throws,
// so a typo shows up at once instead of turning into a quiet default.
const NUMBER = /^-?(\d+\.?\d*|\.\d+)(e-?\d+)?$/i;

function parseValue(text) {
  const t = text.trim();
  if (NUMBER.test(t)) return Number(t);
  if (!t) return t;
  const items = t.split(/\s+/).map(item => item.split(',').map(n => (NUMBER.test(n) ? Number(n) : NaN)));
  // "1 2 3" is a list of numbers, "1,2 3,4" a list of points
  if (items.flat().every(Number.isFinite)) return items.map(item => (item.length > 1 ? item : item[0]));
  return t.replace(/\s+/g, ' ');
}

function strict(values, path) {
  return new Proxy(values, {
    get(target, key) {
      if (key in target || typeof key === 'symbol') return target[key];
      if (key === 'toJSON' || key === 'then') return undefined;
      throw new Error(`Missing XML key: ${path}.${key}`);
    },
  });
}

function parseNode(node, path) {
  const kids = [...node.children];
  if (!kids.length) return parseValue(node.textContent);
  if (node.getAttribute('list') === 'yes') return kids.map((kid, i) => parseNode(kid, `${path}[${i}]`));
  const values = {};
  for (const kid of kids) {
    if (kid.tagName in values) throw new Error(`XML key given twice: ${path}.${kid.tagName}`);
    values[kid.tagName] = parseNode(kid, `${path}.${kid.tagName}`);
  }
  return strict(values, path);
}

function readSettings(name) {
  const doc = new DOMParser().parseFromString(document.getElementById(`${name}-xml`).textContent.trim(), 'application/xml');
  const problem = doc.querySelector('parsererror');
  if (problem) throw new Error(`${name}.xml: ${problem.textContent}`);
  return parseNode(doc.documentElement, name);
}

const GAME = readSettings('game');
const CARS = Object.fromEntries(GAME.cars.split(' ').map(name => [name, readSettings(name)]));
