// The page around the card: the least of Home Assistant it needs, and the look at what it drew.
customElements.define('ha-card', class extends HTMLElement {
  connectedCallback() { this.style.display = 'block'; }
});
customElements.define('ha-icon', class extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({mode: 'open'}).innerHTML =
      '<style>:host{display:inline-block;width:var(--mdc-icon-size,24px);height:var(--mdc-icon-size,24px)}</style>';
  }
});

const RealDate = Date;
let now = RealDate.now();
window.Date = class extends RealDate {
  constructor(...args) { super(...(args.length ? args : [now])); }
  static now() { return now; }
};

window.ready = () => Promise.all(['400', '500', '700'].map((weight) => document.fonts.load(`${weight} 16px Roboto`)));

const painted = () => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)));

let card;
let answers;

const ask = async (message) => {
  if (message.type === 'ukraine_alarm_pro/journal') return answers.journal[message.region_id][message.section];
  throw new Error(`the card asked for ${message.type}`);
};

let connection;
let listeners;

const connect = () => {
  listeners = [];
  connection = {
    addEventListener: () => {}, removeEventListener: () => {},
    subscribeMessage: async (callback, message) => {
      const one = {callback, message};
      listeners.push(one);
      tell(one);
      return () => { listeners = listeners.filter((other) => other !== one); };
    },
  };
};

const tell = ({callback, message}) => {
  const data = message.type.endsWith('map/subscribe') ? answers.map : answers.nearby[message.region_id];
  if (data) callback(data);
};

window.show = async (given) => {
  now = given.now;
  answers = given;
  if (given.fresh) connect();
  const hass = {
    states: given.states, entities: given.entities, language: given.language, connection, callWS: ask,
    locale: {language: given.language, time_format: '24'}, config: {time_zone: 'Europe/Kyiv'}, user: {is_admin: true},
    themes: {darkMode: true}, callService: async () => {}, formatEntityState: (state) => state.state,
  };
  if (given.fresh) {
    card?.remove();
    card = document.createElement('ukraine-alarm-pro-card');
    card.setConfig(given.config);
    card.hass = hass;
    document.body.append(card);
    await new Promise((done) => setTimeout(done, 40));
  } else {
    card.hass = hass;
    listeners.forEach(tell);
    await new Promise((done) => setTimeout(done, 5));
  }
  await painted();
  return look();
};

const name = (element) => {
  const known = element.closest('[class]');
  return `${known?.className ?? element.tagName} “${element.innerText?.trim().slice(0, 40) ?? ''}”`.replaceAll('\n', ' ');
};

const visible = (element) => element.checkVisibility({opacityProperty: true, visibilityProperty: true});

// The part of a box left after every clipping element around it.
const clipped = (box, holder, root) => {
  let {left, right, top, bottom} = box;
  for (let around = holder; around && around !== root; around = around.parentElement) {
    const style = getComputedStyle(around);
    if (style.overflowX === 'visible' || style.display === 'inline') continue;
    const edge = around.getBoundingClientRect();
    left = Math.max(left, edge.left); right = Math.min(right, edge.right);
    top = Math.max(top, edge.top); bottom = Math.min(bottom, edge.bottom);
  }
  return {left, right, top, bottom, height: bottom - top};
};

// Boxes of the texts a person reads, each with the element that holds it.
const texts = (root) => {
  const found = [];
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const node = walker.currentNode;
    const holder = node.parentElement;
    if (!node.data.trim() || holder.closest('style,option,[aria-hidden=true]') || !visible(holder)) continue;
    const range = document.createRange();
    range.selectNodeContents(node);
    for (const box of range.getClientRects()) if (box.width > 1) found.push({holder, box});
  }
  return found;
};

const look = () => {
  const root = card.shadowRoot.querySelector('ha-card');
  const words = texts(root);
  const cut = new Set();
  for (const {holder, box} of words) {
    if (box.left < -0.5 || box.right > innerWidth + 0.5) cut.add(name(holder));
    for (let around = holder; around && around !== root; around = around.parentElement) {
      if (getComputedStyle(around).overflowX === 'visible' || getComputedStyle(around).display === 'inline') continue;
      // A long name of a list row ends in dots by design; numbers never do.
      if (around.matches('.lname')) continue;
      const edge = around.getBoundingClientRect();
      if (box.right > edge.right + 1.5 || box.left < edge.left - 1.5) cut.add(name(around));
    }
  }
  const overlaps = new Set();
  const seen = words.map(({holder, box}) => ({holder, box: clipped(box, holder, root)}));
  for (const [index, one] of seen.entries()) {
    for (const other of seen.slice(index + 1)) {
      if (one.holder === other.holder) continue;
      const wide = Math.min(one.box.right, other.box.right) - Math.max(one.box.left, other.box.left);
      const high = Math.min(one.box.bottom, other.box.bottom) - Math.max(one.box.top, other.box.top);
      // Line boxes are taller than their letters, so a small vertical touch is no overlap.
      if (wide > 2 && high > 0 && high > 0.4 * Math.min(one.box.height, other.box.height)) {
        overlaps.add(`${name(one.holder)} and ${name(other.holder)}`);
      }
    }
  }
  const kinds = ['nodata', 'red', 'yellow', 'alert', 'stale', 'quiet'];
  const kind = (element) => kinds.find((one) => element.classList.contains(one)) ?? null;
  const rows = [...root.querySelectorAll('.lrow')];
  const legend = root.querySelector('.legend');
  const counted = [...(legend?.querySelectorAll('span') ?? [])].filter((row) => row.querySelector('b'));
  return {
    text: root.innerText,
    cut: [...cut],
    overlaps: [...overlaps],
    status: rows.length ? rows.map(kind) : [kind(root)],
    // The chip says whether the alert covers the whole region or a part of it.
    covered: root.querySelector('ha-icon[icon="mdi:map"]') ? 'whole'
      : root.querySelector('ha-icon[icon="mdi:map-marker-radius"]') ? 'partial' : 'none',
    striped: Boolean(legend?.querySelector('i.part')),
    map: legend && Object.fromEntries(
      counted.map((row) => [row.querySelector('i').className, Number(row.querySelector('b').innerText)])),
  };
};
