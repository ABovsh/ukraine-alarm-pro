/*
 * Ukraine Alarm Pro card — shipped with the integration, no HACS frontend
 * resource needed. Pick a region's alert sensor; with one region the card
 * finds it on its own. Durations tick in the browser and statistics come from
 * the integration's local journal.
 */
const DOMAIN = "ukraine_alarm_pro";
const CARD = "ukraine-alarm-pro-card";

const I18N = {
  uk: {
    alert: "Тривога",
    quiet: "Тихо",
    noData: "Даних ще немає",
    stale: "Немає свіжих даних",
    staleNote: "Дані застаріли — стан може бути неактуальним",
    since: "з",
    d: "дн",
    h: "год",
    m: "хв",
    whole: "Увесь регіон",
    partial: "Частина регіону",
    unknownCoverage: "Охоплення не визначено",
    level: { yellow: "Жовтий рівень", red: "Червоний рівень", unrecognized: "Рівень не вказано" },
    types: {
      air: "Повітряна тривога",
      artillery: "Загроза артобстрілу",
      urban_fights: "Вуличні бої",
      chemical: "Хімічна загроза",
      nuclear: "Радіаційна загроза",
      unrecognized: "Невідомий тип",
    },
    updated: "оновлено",
    notFound: "Не знайдено сутностей Ukraine Alarm Pro",
    last24: "24 год",
    week: "7 днів",
    today: "Сьогодні",
    avgShort: "середня",
    now: "зараз",
    noAlerts: "без тривог",
    noObservedAlerts: "За час спостереження тривог не було",
    statsUnavailable: "Статистика недоступна",
    mapTitle: "Україна зараз", mapIn: "Тривога у", mapOf: "з", mapRegions: "регіонів", mapQuiet: "Тривог немає",
    mapLevel: { red: "Червоний", yellow: "Жовтий", alert: "Інша загроза", none: "Тихо" },
    mapLegend: { red: "Червоний", yellow: "Жовтий", alert: "Інша" },
    mapOwn: "Мій регіон", mapPart: "частина області", mapLabel: 2,
    mapRestart: "Мапа з'явиться після перезапуску Home Assistant",
    mapUnavailable: "Мапа недоступна: немає списку регіонів",
    quietFor: "без тривог з",
    longest: "Найдовша",
    longestShort: "найдовша",
    average: "Середня",
    ongoing: "триває",
    journalSince: "дані з",
    gaps: "були перерви в даних",
    dataOk: "Дані повні",
    dataNearlyComplete: "Дані практично повні",
    sec: "с",
    shareH: "частка",
    totalH: "разом",
    countH: "к-сть",
    incomplete: "Неповна статистика",
    plural: ["тривога", "тривоги", "тривог"],
    levelWord: { yellow: "жовтий", red: "червоний", unrecognized: "рівень не вказано" },
    clearedAt: "відбій",
    mig: { takeoff: "Зліт МіГ-31К", launch: "Пуск «Кинджала» з МіГ-31К" },
    airfields: { savasleika: "Саваслейка", mozdok: "Моздок" },
    countryScope: "По країні",
    country: {
      ballistics: { active: "Балістика" },
      strategic_aviation: { active: "Стратегічна авіація", launch: "Пуск зі стратегічної авіації" },
      tactical_aviation: { active: "Тактична авіація", launch: "Пуск з тактичної авіації" },
      missile_carriers: { active: "Ракетоносії", launch: "Пуск з кораблів" },
    },
    usually: "Зазвичай",
    oneInFour: "кожна четверта довше",
    days: "днів",
    chartTitle: "години тривоги",
    timelineLabel: "Смуга тривог за 24 год",
    dataGap: "неповні дані",
    beforeStart: "до початку спостережень",
    max: "макс.",
  },
  en: {
    alert: "Alert",
    quiet: "All quiet",
    noData: "No data yet",
    stale: "No fresh data",
    staleNote: "Data is stale — the state may be outdated",
    since: "since",
    d: "d",
    h: "h",
    m: "min",
    whole: "Whole region",
    partial: "Part of the region",
    unknownCoverage: "Coverage unknown",
    level: { yellow: "Yellow level", red: "Red level", unrecognized: "Level not specified" },
    types: {
      air: "Air raid alert",
      artillery: "Artillery threat",
      urban_fights: "Urban fighting",
      chemical: "Chemical threat",
      nuclear: "Nuclear threat",
      unrecognized: "Unknown type",
    },
    updated: "updated",
    notFound: "No Ukraine Alarm Pro entities found",
    last24: "24 h",
    week: "7 days",
    today: "Today",
    avgShort: "average",
    now: "now",
    noAlerts: "no alerts",
    noObservedAlerts: "No alerts during observed time",
    statsUnavailable: "Statistics unavailable",
    mapTitle: "Ukraine now", mapIn: "Alerts in", mapOf: "of", mapRegions: "regions", mapQuiet: "No alerts",
    mapLevel: { red: "Red", yellow: "Yellow", alert: "Other threat", none: "Quiet" },
    mapLegend: { red: "Red", yellow: "Yellow", alert: "Other" },
    mapOwn: "My region", mapPart: "part of the region", mapLabel: 3,
    mapRestart: "The map appears after Home Assistant restarts",
    mapUnavailable: "Map unavailable: no list of regions",
    quietFor: "no alerts since",
    longest: "Longest",
    longestShort: "longest",
    average: "Average",
    ongoing: "ongoing",
    journalSince: "data since",
    gaps: "data had gaps",
    dataOk: "Data is complete",
    dataNearlyComplete: "Data is nearly complete",
    sec: "s",
    shareH: "share",
    totalH: "total",
    countH: "count",
    incomplete: "Incomplete statistics",
    plural: ["alert", "alerts", "alerts"],
    levelWord: { yellow: "yellow", red: "red", unrecognized: "level not specified" },
    clearedAt: "cleared",
    mig: { takeoff: "MiG-31K take-off", launch: "Kinzhal launch from MiG-31K" },
    airfields: { savasleika: "Savasleyka", mozdok: "Mozdok" },
    countryScope: "Country-wide",
    country: {
      ballistics: { active: "Ballistic threat" },
      strategic_aviation: { active: "Strategic aviation", launch: "Strategic aviation launch" },
      tactical_aviation: { active: "Tactical aviation", launch: "Tactical aviation launch" },
      missile_carriers: { active: "Missile carriers", launch: "Missile launch from ships" },
    },
    usually: "Usually",
    oneInFour: "one in four over",
    days: "days",
    chartTitle: "alert hours",
    timelineLabel: "Alerts over the last 24 h",
    dataGap: "partial data",
    beforeStart: "before observations",
    max: "max",
  },
};

const TYPE_ICONS = {
  air: "mdi:airplane-alert",
  artillery: "mdi:bomb",
  urban_fights: "mdi:pistol",
  chemical: "mdi:biohazard",
  nuclear: "mdi:radioactive",
  unrecognized: "mdi:help-circle-outline",
};

// The card language wins over the user's profile language.
const languageOf = (hass, forced) =>
  forced === "uk" || forced === "en" ? forced : hass?.locale?.language || hass?.language;

const lang = (hass, forced) => ((languageOf(hass, forced) || "en").startsWith("uk") ? I18N.uk : I18N.en);

const esc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

// A new registry object accompanies additions, removals and renames. States
// may arrive later, so index registered ids even when they have no state yet.
const candidateIndexes = new WeakMap();
function candidates(hass, key) {
  if (!hass.entities) return [];
  let index = candidateIndexes.get(hass.entities);
  if (!index) {
    index = new Map();
    for (const [id, entry] of Object.entries(hass.entities)) {
      if (entry?.platform !== DOMAIN) continue;
      if (!index.has(entry.translation_key)) index.set(entry.translation_key, []);
      index.get(entry.translation_key).push(id);
    }
    index.get("alert")?.sort((a, b) => a.localeCompare(b));
    candidateIndexes.set(hass.entities, index);
  }
  return index.get(key) || [];
}

function alertEntities(hass) {
  return candidates(hass, "alert").filter((id) => id.startsWith("binary_sensor.") && hass.states[id]);
}

function regionIdOf(hass, alertId) {
  const attr = hass.states[alertId]?.attributes?.region_id;
  if (attr) return String(attr);
  const match = /^binary_sensor\.uap_(.+)_alert$/.exec(alertId);
  return match ? match[1] : null;
}

const ROW_KEYS = {
  threat: "threat", level: "air_alert_level", started: "alert_started",
  cleared: "alert_cleared", percentage24h: "alert_percentage_24h",
};
const REGION_KEYS = { ...ROW_KEYS, event: "event", percentage7d: "alert_percentage_7d" };

function resolveIds(hass, ids, keys, regionId = null) {
  for (const [field, key] of Object.entries(keys)) {
    if (ids[field] && hass.states[ids[field]]) continue;
    ids[field] = candidates(hass, key).find((id) => {
      const state = hass.states[id];
      return state && (regionId === null || String(state.attributes.region_id ?? "") === regionId);
    });
  }
}

function span(t, seconds) {
  const minutes = Math.max(0, Math.floor(seconds / 60));
  const d = Math.floor(minutes / 1440);
  const h = Math.floor(minutes / 60);
  if (d >= 2) return `${d} ${t.d} ${Math.floor((minutes % 1440) / 60)} ${t.h}`;
  return h ? `${h} ${t.h} ${minutes % 60} ${t.m}` : `${minutes} ${t.m}`;
}

const duration = (t, from) => span(t, (Date.now() - from.getTime()) / 1000);

// Ukrainian plural: 1 тривога, 2–4 тривоги, 5+ тривог (11–14 always the last).
function ukrainianForm(n) {
  const mod10 = n % 10;
  const mod100 = n % 100;
  if (mod10 === 1 && mod100 !== 11) return 0;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return 1;
  return 2;
}

function alerts(t, n) {
  if (t === I18N.en) return `${n} ${n === 1 ? t.plural[0] : t.plural[1]}`;
  return `${n} ${t.plural[ukrainianForm(n)]}`;
}

const dateOf = (stamp) => {
  const date = stamp ? new Date(stamp) : null;
  return date && !Number.isNaN(date.getTime()) ? date : null;
};

const dayMonth = (date, hass) =>
  date.toLocaleDateString(hass?.locale?.language || undefined, {
    day: "2-digit",
    month: "2-digit",
    timeZone: hass?.config?.time_zone || undefined,
  });

// The card is built from sections the user picks and orders in the editor.
const SECTIONS = ["status", "details", "timeline", "stats", "map"];
// New cards, saved layouts and "Reset" keep the four sections cards always had: the map is opt-in.
const DEFAULT_SECTIONS = ["status", "details", "timeline", "stats"];
// Map tiles by region id: grid row and column, then the Ukrainian and English labels.
// Cities listed beside their oblast (Kyiv, Kharkiv...) share its tile on the server.
const MAP_TILES = {
  8: [1, 2, "Вол", "Vol"], 5: [1, 3, "Рів", "Riv"], 10: [1, 4, "Жит", "Zhy"], 14: [1, 5, "Київ", "Kyiv"],
  25: [1, 6, "Чер", "Chg"], 20: [1, 7, "Сум", "Sum"],
  27: [2, 1, "Льв", "Lviv"], 21: [2, 2, "Тер", "Ter"], 3: [2, 3, "Хме", "Khm"], 4: [2, 4, "Він", "Vin"],
  24: [2, 5, "Чрк", "Chk"], 19: [2, 6, "Пол", "Pol"], 22: [2, 7, "Хар", "Khar"], 16: [2, 8, "Луг", "Luh"],
  11: [3, 1, "Зак", "Zak"], 13: [3, 2, "Іва", "IF"], 26: [3, 3, "Чнв", "Chv"], 15: [3, 5, "Кір", "Kir"],
  9: [3, 6, "Дні", "Dni"], 28: [3, 7, "Дон", "Don"],
  18: [4, 4, "Оде", "Ode"], 17: [4, 5, "Мик", "Myk"], 23: [4, 6, "Хер", "Khe"], 12: [4, 7, "Зап", "Zap"],
  9999: [5, 6, "Крм", "Cri"],
};
const MAP_LEVELS = ["red", "yellow", "alert"];
// 0.12 saved a fifth section, "records" (longest and average); the statistics table carries both now, so it is dropped.
const RETIRED_SECTIONS = ["records"];
// What each section is made of. `hide: [section.item]` drops an item; the ids are part of saved configs.
const ITEMS = {
  status: ["timer", "updated", "typical", "mig"],
  details: ["level", "types", "coverage", "reason"],
  stats: ["today", "day", "week", "month", "bar", "total", "count", "longest", "average", "lamp", "chart"],
};
// The 0.11 card's `layout` values, as the sections that show the same things.
const LEGACY_LAYOUTS = {
  compact: { sections: ["status"], hide: ["status.updated", "status.typical"] },
  status: { sections: ["status", "details"], hide: [] },
  full: { sections: DEFAULT_SECTIONS, hide: [] },
};
// Of a section's items, these must keep one shown; the rest (bar, longest, average) only trim the table.
const REQUIRED = { stats: ["today", "day", "week", "month"] };
// Hiding `item` would leave its section with nothing to show.
const lastShown = (section, hide, item) => {
  const group = REQUIRED[section] || ITEMS[section];
  return group.includes(item) && group.filter((other) => !hide.includes(`${section}.${other}`)).length === 1;
};
const validItem = (id) => {
  const [section, item] = String(id).split(".");
  return Boolean(ITEMS[section]?.includes(item));
};

// A saved `layout:` opens as its sections; an unknown one as the full card.
function normalizeConfig(config) {
  const { layout, ...rest } = config || {};
  const legacy = rest.sections === undefined ? LEGACY_LAYOUTS[layout] || LEGACY_LAYOUTS.full : null;
  const picked = rest.sections ?? legacy.sections;
  const kept = Array.isArray(picked) ? picked.filter((section) => !RETIRED_SECTIONS.includes(section)) : picked;
  const sections = Array.isArray(kept) && !kept.length && picked.length ? ["status"] : kept;
  if (!Array.isArray(sections) || !sections.length || sections.some((section) => !SECTIONS.includes(section))) {
    throw new Error(`sections: choose from ${SECTIONS.join(", ")}`);
  }
  const hide = [...new Set([...(Array.isArray(rest.hide) ? rest.hide : []), ...(legacy?.hide || [])])].filter(validItem);
  // Several regions make a list; a list of one is the usual card for that region.
  const listed = Array.isArray(rest.entities) ? [...new Set(rest.entities.filter((id) => typeof id === "string" && id))] : [];
  delete rest.entities;
  if (listed.length > 1) rest.entities = listed;
  else if (listed.length === 1 && !rest.entity) rest.entity = listed[0];
  return { ...rest, sections: [...new Set(sections)], hide };
}
const STATS_FRESH_ACTIVE = 300000;
const STATS_FRESH_QUIET = 600000;
// A failed call (a reconnect, a restart, an older integration) is retried, not final.
const STATS_RETRY = 120000;


// One cache per HA connection: multiple cards share both in-flight calls and
// answers. It disappears with the connection and never crosses HA instances.
const requestCaches = new WeakMap();
function journalCache(hass) {
  const owner = hass.connection || hass.callWS;
  let connection = requestCaches.get(owner);
  if (!connection) {
    connection = { current: { requests: new Map() } };
    requestCaches.set(owner, connection);
    // HA can reconnect with the same connection object, including after a restart.
    hass.connection?.addEventListener?.("ready", () => {
      connection.current = { requests: new Map() };
    });
  }
  return connection.current;
}

async function journalAction(hass, rid, section, data) {
  const history = section === "history";
  const call = (serviceData) => hass.callWS({ type: "call_service", domain: DOMAIN,
    service: history ? "get_history" : "get_summary", service_data: { region_id: rid, ...serviceData },
    return_response: true });
  const selector = !history && section !== "full" ? section : null;
  try {
    return (await call(selector ? { ...data, selector } : data)).response;
  } catch (error) {
    // The dashboard JS can update before the Python action schema does.
    if (!selector || error?.code !== "invalid_format"
      || !/extra keys not allowed.*\bselector\b/.test(error.message)) throw error;
    return (await call(data)).response;
  }
}

async function readJournal(hass, cache, rid, section) {
  const data = section === "history" ? { limit: 1 } : { days: 7 };
  const action = () => journalAction(hass, rid, section, data);
  const direct = () => hass.callWS({ type: `${DOMAIN}/journal`, region_id: rid, section, ...data });
  if (cache.support) {
    const supported = await cache.support;
    if (supported !== undefined) return supported ? direct() : action();
    return readJournal(hass, cache, rid, section);
  }
  // Use the first real read as the probe. Other sections wait for this answer.
  const first = direct();
  cache.support = first.then(() => true, error => {
    if (typeof error?.code === "string") return error.code !== "unknown_command";
    // A lost connection cannot tell us which commands the server supports.
    cache.support = undefined;
    return undefined;
  });
  try {
    return await first;
  } catch (error) {
    if (error?.code !== "unknown_command") throw error;
    return action();
  }
}

function sharedRequest(hass, cache, rid, section, trigger, maxAge) {
  const key = `${rid}|${section}`;
  const previous = cache.requests.get(key);
  if (!previous?.failed && previous?.trigger === trigger && Date.now() - previous.fetched < maxAge) return previous.promise;
  if (previous?.pending && previous.trigger === trigger) return previous.promise;
  if (previous?.failed && Date.now() - previous.fetched < STATS_RETRY) return previous.promise;
  const record = { trigger, fetched: Date.now(), pending: true };
  record.promise = readJournal(hass, cache, rid, section).then((response) => section === "history"
      ? { summary: null, episodes: response.episodes || [] }
      : { summary: response, episodes: response.last_episode || [] })
    .catch((error) => { record.failed = true; throw error; })
    .finally(() => { record.pending = false; record.fetched = Date.now(); });
  cache.requests.set(key, record);
  return record.promise;
}

// Preserve the ha-card (and keyboard focus). Only changed text, attributes
// and child nodes are patched; timers do not replace the entire shadow DOM.
function patchAttributes(old, node) {
  // Attribute removal mutates a live NamedNodeMap; snapshot the names first.
  for (const name of old.getAttributeNames()) {
    if (!node.hasAttribute(name)) old.removeAttribute(name);
  }
  for (const attr of node.attributes) {
    if (old.getAttribute(attr.name) !== attr.value) old.setAttribute(attr.name, attr.value);
  }
}

function patchNode(old, node) {
  if (node.nodeType === 3) {
    if (old.nodeValue !== node.nodeValue) old.nodeValue = node.nodeValue;
  } else if (node.nodeType === 1) {
    patchAttributes(old, node);
    patchChildren(old, node);
  }
}

function patchChildren(parent, incoming) {
  const next = [...incoming.childNodes];
  for (let i = 0; i < next.length; i++) {
    const old = parent.childNodes[i];
    const node = next[i];
    if (!old || old.nodeType !== node.nodeType || old.nodeName !== node.nodeName) {
      const replacement = node.cloneNode(true);
      if (old) old.replaceWith(replacement); else parent.appendChild(replacement);
      continue;
    }
    patchNode(old, node);
  }
  while (parent.childNodes.length > next.length) parent.lastChild.remove();
}

function patchDOM(root, html) {
  if (typeof document === "undefined") { root.innerHTML = html; return; }
  const template = document.createElement("template");
  template.innerHTML = html;
  patchChildren(root, template.content);
}

// Positions of the local 00/06/12/18 o'clock hours inside a [lo, hi) window.
function clockMarks(lo, hi, timeZone) {
  let hourOf;
  try {
    hourOf = new Intl.DateTimeFormat("en-GB", { hour: "numeric", hourCycle: "h23", timeZone: timeZone || undefined });
  } catch {
    hourOf = new Intl.DateTimeFormat("en-GB", { hour: "numeric", hourCycle: "h23" });
  }
  const marks = [];
  for (let at = Math.ceil(lo / 3600000) * 3600000; at < hi; at += 3600000) {
    const hour = Number(hourOf.format(new Date(at)));
    if (hour % 6 === 0) marks.push({ hour, left: ((at - lo) / (hi - lo)) * 100 });
  }
  return marks;
}

const hhmm = (date, hass) =>
  date.toLocaleTimeString(hass?.locale?.language || undefined, {
    hour: "2-digit",
    minute: "2-digit",
    timeZone: hass?.config?.time_zone || undefined,
  });

class UkraineAlarmProCard extends HTMLElement {
  static getConfigElement() {
    return document.createElement(`${CARD}-editor`);
  }

  static getStubConfig(hass) {
    const [first] = alertEntities(hass);
    return first ? { entity: first, sections: [...DEFAULT_SECTIONS] } : { sections: [...DEFAULT_SECTIONS] };
  }

  setConfig(config) {
    this._config = normalizeConfig(config);
    this._stats = null;
    this._chartSelection = null;
    this._coverageOpen = false;
    this._key = null;
    this._generation = (this._generation || 0) + 1;
    this._loading = false;
    this._statsFailed = null;
    this._entityCache = null;
    if (this._hass) this._render();
    this._syncMap();
  }

  set hass(hass) {
    const owner = hass?.connection || hass?.callWS;
    if (this._connectionOwner !== owner) {
      this._connectionOwner = owner;
      this._generation = (this._generation || 0) + 1;
      this._loading = false;
      this._stats = null;
      this._chartSelection = null;
      this._coverageOpen = false;
      this._statsFailed = null;
      this._entityCache = null;
      this._key = null;
    }
    this._hass = hass;
    const key = this._stateKey();
    if (key !== this._key) {
      this._key = key;
      this._render();
    }
    this._maybeRefresh();
    this._syncMap();
  }

  connectedCallback() {
    this._inView = typeof IntersectionObserver === "undefined";
    const tick = () => {
      if (!this._visible()) return;
      this._maybeRefresh();
      this._render();
    };
    this._visibility = tick;
    this._outsideChart = (event) => {
      if (!this._chartSelection) return;
      const inside = event.composedPath().some((node) => node?.dataset?.chart && node.getRootNode() === this.shadowRoot);
      if (!inside) this._selectChart(null);
    };
    if (typeof document !== "undefined") {
      document.addEventListener("visibilitychange", tick);
      document.addEventListener("click", this._outsideChart, true);
    }
    if (typeof IntersectionObserver !== "undefined") {
      this._observer = new IntersectionObserver(([entry]) => { this._inView = entry.isIntersecting; tick(); });
      this._observer.observe(this);
    }
    clearInterval(this._timer);
    this._timer = setInterval(tick, 30000);
    tick();
    this._syncMap();
  }

  disconnectedCallback() {
    clearInterval(this._timer);
    this._observer?.disconnect();
    if (typeof document !== "undefined") {
      document.removeEventListener("visibilitychange", this._visibility);
      document.removeEventListener("click", this._outsideChart, true);
    }
    this._generation = (this._generation || 0) + 1;
    this._loading = false;
    this._dropMap();
  }

  // The map is a subscription: the integration pushes every region's state
  // when it changes. One per card and connection, for the card's own region.
  _syncMap() {
    const hass = this._hass;
    const want = Boolean(this.isConnected && this._config && !this._config.entities && this._on("map")
      && hass?.connection?.subscribeMessage);
    const ids = want ? this._entities() : null;
    const rid = ids ? regionIdOf(hass, ids.alert) : null;
    const sub = this._mapSub;
    // "restart" retries too: after Home Assistant restarts the page keeps its connection.
    const failedLongAgo = sub?.failedAt && Date.now() - sub.failedAt > STATS_RETRY;
    if (sub && (!want || sub.owner !== hass.connection || sub.rid !== rid || failedLongAgo)) this._dropMap();
    if (!want || this._mapSub) return;
    const next = { owner: hass.connection, rid };
    this._mapSub = next;
    const msg = { type: `${DOMAIN}/map/subscribe` };
    if (rid) msg.region_id = rid;
    hass.connection.subscribeMessage((data) => {
      if (this._mapSub !== next) return;
      this._map = data;
      this._render();
    }, msg).then((unsub) => {
      if (this._mapSub === next) next.unsub = unsub;
      else unsub();
    }, (error) => {
      if (this._mapSub !== next) return;
      // An older integration has no map command until HA restarts with the new one.
      this._map = { error: error?.code === "unknown_command" ? "restart" : "unavailable" };
      next.failedAt = Date.now();
      this._render();
    });
  }

  _dropMap() {
    const sub = this._mapSub;
    this._mapSub = null;
    this._map = null;
    sub?.unsub?.();
  }

  _visible() {
    return this.isConnected && this._inView !== false && (typeof document === "undefined" || document.visibilityState !== "hidden");
  }

  getCardSize() {
    if (this._config?.entities) return Math.max(1, Math.ceil(this._config.entities.length * 0.8 + (this._config.name ? 0.5 : 0)));
    // The statistics table: a header and a line per period, and the month chart under it.
    const periods = ["stats.day", "stats.week", "stats.today", "stats.month"].filter((id) => !this._config?.hide?.includes(id)).length;
    const chart = this._config?.hide?.includes("stats.chart") ? 0 : 1.5;
    const weight = { status: 1, details: 1, timeline: 0.5, stats: 0.5 + 0.5 * periods + chart, map: 3 };
    return Math.max(1, Math.ceil((this._config?.sections || DEFAULT_SECTIONS).reduce((sum, section) => sum + weight[section], 0)));
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto" };
  }

  _on(section) {
    return this._config.sections.includes(section);
  }

  _shows(section, item) {
    return this._on(section) && !this._config.hide.includes(`${section}.${item}`);
  }

  // The smallest journal answer this card shows: the full summary, one part of
  // it, the last episode for "quiet since", or nothing.
  _journalPart(ids) {
    const alertOn = this._hass.states[ids.alert].state === "on";
    const typical = alertOn && this._shows("status", "typical");
    const timeline = this._on("timeline");
    const quietTimer = !alertOn && this._shows("status", "timer");
    const needsEpisode = quietTimer && !known(this._hass.states[ids.cleared]);
    if (this._on("stats") || (timeline && (typical || needsEpisode))) return "full";
    if (timeline) return "timeline";
    if (typical) return "typical";
    return quietTimer && !ids.cleared ? "history" : null;
  }

  // Statistics come from the journal: fetched again after every alert
  // event, and on a timer so ongoing durations and the 24 h window move.
  _maybeRefresh() {
    // The list reads entity states only; it never calls the journal.
    if (!this._hass || !this._config || this._config.entities || !this._visible()) return;
    const ids = this._entities();
    const rid = ids && regionIdOf(this._hass, ids.alert);
    if (!rid) return;
    const section = this._journalPart(ids);
    if (!section) return;
    const cache = journalCache(this._hass);
    if (this._journalCache !== cache) {
      this._journalCache = cache;
      this._generation = (this._generation || 0) + 1;
      this._loading = false;
      this._stats = null;
      this._statsFailed = null;
    }
    if (this._loading) return;
    if (this._statsFailed?.rid === rid && Date.now() - this._statsFailed.at < STATS_RETRY) return;
    const event = ids.event ? this._hass.states[ids.event] : undefined;
    const percentages = [ids.percentage24h, ids.percentage7d].map((id) => this._hass.states[id]?.last_updated).join("|");
    const day = new Date().toLocaleDateString("sv", { timeZone: this._hass.config?.time_zone || undefined });
    // "typical" reads closed episodes only: events and shares within an alert
    // (a new reason, a level change) do not change it; its start and end do.
    const typicalOnly = section === "typical";
    const trigger = `${rid}|${section}|${typicalOnly ? "" : event?.state}|${this._hass.states[ids.alert].state}|${typicalOnly ? "" : percentages}|${day}`;
    const age = this._stats ? Date.now() - this._stats.fetched : Infinity;
    const maxAge = this._hass.states[ids.alert].state === "on" ? STATS_FRESH_ACTIVE : STATS_FRESH_QUIET;
    if (this._stats?.trigger === trigger && age < maxAge) return;
    const generation = this._generation;
    this._loading = true;
    sharedRequest(this._hass, cache, rid, section, trigger, maxAge)
      .then((result) => {
        if (generation !== this._generation) return;
        this._stats = { rid, trigger, fetched: Date.now(), ...result };
        this._statsFailed = null;
      })
      .catch(() => {
        if (generation === this._generation) this._statsFailed = { rid, at: Date.now() };
      })
      .finally(() => {
        if (generation !== this._generation) return;
        this._loading = false;
        if (this._visible()) this._render();
      });
  }

  _entities() {
    const hass = this._hass;
    const cached = this._entityCache;
    const alert = this._config.entity || (cached && cached.registry === hass.entities && hass.states[cached.ids.alert]
      ? cached.ids.alert : alertEntities(hass)[0]);
    if (!alert || !hass.states[alert]) return null;
    const rid = regionIdOf(hass, alert);
    if (!cached || cached.registry !== hass.entities || cached.ids.alert !== alert || cached.rid !== rid) {
      this._entityCache = { registry: hass.entities, rid, ids: { alert } };
    }
    const { ids } = this._entityCache;
    resolveIds(hass, ids, REGION_KEYS, rid);
    resolveIds(hass, ids, CARD_HUB_KEYS);
    return ids;
  }

  _stateKey() {
    if (this._config?.entities && this._hass) {
      const rows = this._list();
      return [...rows.flatMap((row) => Object.values(row)), ...Object.values(this._listCache.hubs)]
        .map((id) => { const s = id && this._hass.states[id]; return s ? `${id}|${s.state}|${s.last_updated}` : "-"; })
        .join(";") + `;${this._hass.locale?.language};${this._config.language}`;
    }
    const ids = this._hass && this._config ? this._entities() : null;
    if (!ids) return "none";
    return Object.values(ids)
      .map((id) => {
        const s = id && this._hass.states[id];
        return s ? `${id}|${s.state}|${s.last_updated}` : "-";
      })
      .join(";") + `;${this._hass.locale?.language};${this._config.language}`;
  }

  // Times and dates follow the card language, not only the user's profile.
  _fmt() {
    return { locale: { language: languageOf(this._hass, this._config.language) }, config: this._hass.config };
  }

  // The 24 h and 7 d results, with the live percentage sensors taking precedence.
  _rolling(stats) {
    const { summary } = stats;
    const ids = this._entities();
    const current = (result, id) => {
      const state = id && this._hass.states[id];
      if (!state) return result;
      const numeric = known(state) && Number.isFinite(Number(state.state));
      return { ...result, percentage: numeric ? Number(state.state) : null,
        coverage_complete: numeric && (state.attributes.coverage_complete ?? result?.coverage_complete ?? false),
        quality: state.attributes.quality || result?.quality };
    };
    const day = current(summary?.rolling_24h, ids?.percentage24h);
    const week = current(summary?.rolling_7d, ids?.percentage7d);
    const hi = dateOf(summary?.rolling_calculated_at)?.getTime() || Date.now();
    return { day, week, hi };
  }

  _timelineHtml(t, stats) {
    const fmt = this._fmt();
    const { day, hi } = this._rolling(stats);
    // The strip draws only the last 24 hours: a gap earlier in the week does not hatch it,
    // nor does a gap too short to withhold the share (under 1 % of the day).
    // An answer from before the all clear, or a failed refresh, is not current:
    // no live segment, and the strip is marked like other incomplete data.
    const ids = this._entities();
    const alertOn = Boolean(ids) && this._hass.states[ids.alert]?.state === "on";
    const outdated = this._statsFailed?.rid === stats?.rid
      || (!alertOn && (day?.intervals || []).some((interval) => interval.ongoing));
    const incomplete = !Number.isFinite(day?.percentage) || outdated;
    // Complete 24 h union supplied by the same calculation as the sensors.
    const lo = hi - 86400000;
    let selectedTitle = "";
    const segments = (day?.intervals || []).map((interval) => {
      const from = Math.max(dateOf(interval.start)?.getTime() || lo, lo);
      const to = Math.min(dateOf(interval.end)?.getTime() || hi, hi);
      const left = ((from - lo) / 86400000) * 100;
      const width = Math.max(((to - from) / 86400000) * 100, 0.6);
      const title = `${hhmm(new Date(from), fmt)}–${hhmm(new Date(to), fmt)} · ${span(t, (to-from)/1000)}`;
      const level = ["red", "yellow"].includes(interval.maximum_air_level) ? interval.maximum_air_level : "other";
      const selected = this._chartSelected("timeline", interval.start);
      if (selected) selectedTitle = title;
      return `<span class="seg ${level}${interval.ongoing && alertOn && !outdated ? " live" : ""}${interval.had_gap ? " gap" : ""}${selected ? " selected" : ""}" data-chart-item="${esc(interval.start)}" style="left:${left.toFixed(2)}%;width:${width.toFixed(2)}%" title="${esc(title)}"></span>`;
    }).join("");
    // The strip is a rolling 24 h; mark the real local 00/06/12/18 hours on it.
    const marks = clockMarks(lo, hi, fmt.config?.time_zone);
    const ticks = marks.map((mark) => `<span class="tick" style="left:${mark.left.toFixed(2)}%"></span>`).join("");
    const labels = marks
      .filter((mark) => mark.left > 7 && mark.left < 86)
      .map((mark) => `<span style="left:${mark.left.toFixed(2)}%">${String(mark.hour).padStart(2, "0")}</span>`)
      .join("");
    const axis = selectedTitle ? esc(selectedTitle) : `${labels}<span class="end">${esc(t.now)}</span>`;
    return `<div class="strip${incomplete ? " incomplete" : ""}">${ticks}${segments}</div>
      <div class="axis" aria-live="polite">${axis}</div>`;
  }

  // The share of time as text; the sensors know it only with complete coverage.
  _pct(t, value) {
    const language = this._fmt().locale.language;
    return `${value.toLocaleString(language, { minimumFractionDigits: 1, maximumFractionDigits: 1 })}${t === I18N.en ? "%" : " %"}`;
  }

  // A lamp per period: green when its data is complete, yellow when it is partial. The tooltip says why;
  // a gap too short to move the share (under 1 % of the period) leaves the lamp green.
  _lamp(t, result, stats) {
    const quality = result?.quality;
    const length = result?.window_seconds || ((dateOf(result?.end) - dateOf(result?.start)) / 1000) || 0;
    const noticeable = length ? (result?.gap_seconds || 0) / length >= 0.01 : false;
    const since = dateOf(stats.summary?.coverage_start);
    const reasons = [];
    // "gaps" outranks a short journal; only_gaps === false says the gap was not the only doubt.
    const hidden = quality === "gaps" && result?.only_gaps === false;
    const journalSince = since ? `: ${t.journalSince} ${dayMonth(since, this._hass)}` : "";
    if (quality === "incomplete" || hidden) reasons.push(t.incomplete + journalSince);
    else if (quality && !["complete", "gaps"].includes(quality)) reasons.push(t.incomplete);
    const gap = result?.gap_seconds || 0;
    if (quality === "gaps") reasons.push(`${t.gaps}: ${gap < 60 ? `${Math.round(gap)} ${t.sec}` : span(t, gap)}`);
    const warn = Boolean(quality && !["complete", "gaps"].includes(quality)) || (quality === "gaps" && (noticeable || hidden));
    const status = quality === "gaps" ? t.dataNearlyComplete : t.dataOk;
    return { warn, tip: warn ? reasons.join(" · ") : [status, ...reasons].join(" · ") };
  }

  _statsHtml(t, stats) {
    const fmt = this._fmt();
    const { day, week } = this._rolling(stats);
    // With gaps the sensors say unknown; the share of the time that has data is still a fair number.
    const share = (result) => {
      if (Number.isFinite(result?.percentage)) return result.percentage;
      return result?.quality === "gaps" ? result.covered_percentage ?? null : null;
    };
    // Today and the month are cut at local midnight on the server; the same response carries them.
    const calendar = stats.summary?.calendar;
    const monthName = (period) => {
      const name = new Intl.DateTimeFormat(fmt.locale.language, { month: "long", timeZone: fmt.config?.time_zone || undefined })
        .format(dateOf(period.start) || new Date());
      return name.charAt(0).toUpperCase() + name.slice(1);
    };
    const own = (result) => (Number.isFinite(result?.percentage) ? result.percentage : null);
    const periods = [
      calendar?.today ? ["today", t.today, calendar.today, own(calendar.today)] : null,
      ["day", t.last24, day, share(day)],
      ["week", t.week, week, share(week)],
      calendar?.month ? ["month", monthName(calendar.month), calendar.month, own(calendar.month)] : null,
    ].filter((period) => period && this._shows("stats", period[0]));
    const table = periods.length ? this._tableHtml(t, stats, periods) : "";
    const chart = calendar?.month && this._shows("stats", "chart") ? this._monthChartHtml(t, calendar.month, monthName(calendar.month)) : "";
    return table + chart;
  }

  // Hours under alert per day of the current month; days still to come stay empty.
  _monthChartHtml(t, month, name) {
    const daily = Array.isArray(month.daily) ? month.daily : [];
    const match = /^(\d{4})-(\d{2})-/.exec(daily[0]?.date || "");
    if (!match) return "";
    const [year, mon] = [Number(match[1]), Number(match[2])];
    const days = new Date(Date.UTC(year, mon, 0)).getUTCDate();
    const byDay = new Map(daily.map((day) => [Number(String(day.date).slice(8, 10)), day]));
    const label = (day) => `${String(day).padStart(2, "0")}.${String(mon).padStart(2, "0")}`;
    let top = null;
    for (const [day, entry] of byDay) {
      if ((entry.observed_duration_seconds || 0) > (top?.seconds || 0)) top = { day, seconds: entry.observed_duration_seconds };
    }
    let selectedTitle = "";
    const bars = Array.from({ length: days }, (_, i) => {
      const entry = byDay.get(i + 1);
      if (!entry) return `<div class="bar future"></div>`;
      const seconds = Math.max(entry.observed_duration_seconds || 0, 0);
      const quality = ["gaps", "before_start"].includes(entry.quality) ? entry.quality : "";
      const title = monthDayDetail(t, label(i + 1), entry, seconds, quality);
      const selected = this._chartSelected("month", entry.date);
      if (selected) selectedTitle = title;
      const height = Math.min(seconds / 86400, 1) * 100;
      const classes = ["bar", top?.day === i + 1 && "top", quality, selected && "selected"].filter(Boolean);
      return `<div class="${classes.join(" ")}" data-chart-item="${esc(entry.date)}" title="${esc(title)}"><i style="height:${(seconds ? Math.max(height, 2) : 0).toFixed(1)}%"></i></div>`;
    }).join("");
    let hint = t.noAlerts;
    if (top) hint = `${t.max} ${label(top.day)} · ${span(t, top.seconds)}`;
    else if (month.percentage === null || daily.every((day) => day.quality === "before_start")) hint = t.noData;
    else if (daily.some((day) => (day.quality ?? month.quality) !== "complete")) hint = t.noObservedAlerts;
    const axis = [1, 8, 15, 22, 29].filter((day) => day <= days)
      .map((day) => `<span style="left:${(((day - 0.5) / days) * 100).toFixed(2)}%">${day}</span>`).join("");
    const title = `${name} · ${t.chartTitle}`;
    return `<div class="mchart" data-chart="month" role="group" tabindex="0" aria-label="${esc(title)}">`
      + `<div class="mtitle"><span>${esc(selectedTitle ? name : title)}</span><span class="mhint" aria-live="polite">${esc(selectedTitle || hint)}</span></div>`
      + `<div class="mbars"><span class="mgrid"></span>${bars}</div><div class="axis">${axis}</div></div>`;
  }

  // A line per period; the columns shrink on a narrow card instead of switching to another view.
  _tableHtml(t, stats, periods) {
    const shown = (item) => this._shows("stats", item);
    const columns = ["total", "count", "longest", "average"].filter(shown);
    const head = (text, right) => `<div class="hd${right ? " n" : ""}">${esc(text)}</div>`;
    const labels = { total: t.totalH, count: t.countH, longest: t.longestShort, average: t.avgShort };
    const cells = periods.map(([, label, result, percentage]) => {
      const { warn, tip } = this._lamp(t, result, stats);
      const lamp = shown("lamp") && result ? `<i class="lamp ${warn ? "warn" : "ok"}" role="img" aria-label="${esc(tip)}"></i>` : "";
      const count = result?.count || 0;
      const seconds = result?.observed_duration_seconds || 0;
      const average = result?.average_duration_seconds ?? (count ? seconds / count : null);
      const bar = shown("bar") ? `<i style="width:${(Math.min(Math.max(percentage ?? 0, 0), 100) * 0.9).toFixed(1)}%"></i>` : "";
      const value = {
        total: result ? span(t, seconds) : "—",
        count: result ? String(count) : "—",
        longest: count ? span(t, result.longest_duration_seconds || 0) : "—",
        average: count && average !== null ? span(t, average) : "—",
      };
      return `<div class="c l"${lamp ? ` title="${esc(tip)}"` : ""}>${lamp}${esc(label)}</div>`
        + `<div class="c p">${esc(percentage === null ? "—" : this._pct(t, percentage))}${bar}</div>`
        + columns.map((column) => `<div class="c n${column === "count" ? " dim" : ""}">${esc(value[column])}</div>`).join("");
    });
    return `<div class="tbl" style="grid-template-columns: repeat(${columns.length + 2}, auto)">`
      + head("") + head(t.shareH) + columns.map((column) => head(labels[column], true)).join("") + cells.join("") + "</div>";
  }

  _moreInfo(entityId) {
    this.dispatchEvent(new CustomEvent("hass-more-info", { bubbles: true, composed: true, detail: { entityId } }));
  }

  _render() {
    if (!this._hass || !this._config) return;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    const t = lang(this._hass, this._config.language);
    if (this._config.entities) { this._renderList(t); return; }
    const ids = this._entities();
    if (!ids) {
      patchDOM(this.shadowRoot, `${STYLE}<ha-card><div class="empty">${esc(t.notFound)}</div></ha-card>`);
      return;
    }
    const view = this._view(t, ids);
    if (!view.active || view.threat?.attributes?.coverage !== "partial") this._coverageOpen = false;
    const { sections } = this._config;
    const compact = sections.length === 1 && sections[0] === "status";
    const parts = sections.map((section) => this._sectionHtml(section, t, view)).filter(Boolean);
    // An active alert on stale data is flagged whatever the user picked: a
    // quiet card says "no fresh data" in its title, an active one must not
    // let an old alert pass for a current one.
    if (view.stale && view.active) {
      parts.splice(sections[0] === "status" ? 1 : 0, 0, `<div class="foot"><span class="dot"></span>${esc(t.staleNote)}</div>`);
    }
    patchDOM(this.shadowRoot, `${STYLE}
      <ha-card class="${view.status}${compact ? " compact" : ""}" tabindex="0" role="button" aria-label="${esc(view.name)}: ${esc(view.title)}">
        ${this._countryHtml(t, ids)}${parts.join("\n")}
      </ha-card>`);
    this._bindOpen();
  }

  // A tap opens the region (the row's in the list, the card's otherwise) unless
  // tap_action says otherwise; hold_action and double_tap_action are HA's usual.
  _bindOpen() {
    const card = this.shadowRoot.querySelector("ha-card");
    if (!card || this._eventCard === card) return;
    this._eventCard = card;
    const detail = (event) => event.composedPath().find((el) => el?.dataset?.chart || el?.hasAttribute?.("data-coverage"));
    const aim = (event) => {
      const path = event?.composedPath?.() || [];
      const chip = path.find((el) => el?.dataset?.more);
      if (chip) return { more: chip.dataset.more };
      const row = path.find((el) => el?.dataset?.entity);
      return { entity: row ? row.dataset.entity : !this._config.entities && this._entities()?.alert };
    };
    let holdTimer = null;
    let held = false;
    let start = null;
    let pending = null;
    const release = () => { clearTimeout(holdTimer); holdTimer = null; };
    card.addEventListener("pointerdown", (event) => {
      held = false;
      start = [event.clientX, event.clientY];
      release();
      if (detail(event)) return;
      const target = aim(event);
      if (!this._hasAction("hold_action") || !target.entity) return;
      holdTimer = setTimeout(() => { held = true; holdTimer = null; this._act("hold", target.entity); }, HOLD_MS);
    });
    card.addEventListener("pointermove", (event) => {
      if (holdTimer && start && Math.hypot(event.clientX - start[0], event.clientY - start[1]) > 10) release();
    });
    for (const type of ["pointerup", "pointercancel", "pointerleave"]) card.addEventListener(type, release);
    card.addEventListener("contextmenu", (event) => { if (this._hasAction("hold_action")) event.preventDefault(); });
    const tap = (event, now) => {
      const target = aim(event);
      if (target.more) { this._moreInfo(target.more); return; }
      if (!target.entity) return;
      if (now || !this._hasAction("double_tap_action")) { this._act("tap", target.entity); return; }
      if (pending) {
        const first = pending.entity;
        clearTimeout(pending.timer);
        pending = null;
        if (first === target.entity) { this._act("double_tap", first); return; }
        this._act("tap", first);
      }
      const timer = setTimeout(() => { pending = null; this._act("tap", target.entity); }, DOUBLE_TAP_MS);
      pending = { entity: target.entity, timer };
    };
    card.addEventListener("click", (event) => {
      // The release that ends a hold is not also a tap.
      if (held) { held = false; return; }
      const control = detail(event);
      if (control) {
        event.stopPropagation();
        if (control.dataset.chart) this._pickChartAt(control, event.clientX);
        else this._toggleCoverage();
        return;
      }
      tap(event, false);
    });
    card.addEventListener("keydown", (event) => {
      const control = detail(event);
      if (control?.dataset.chart) {
        this._chartKey(control, event);
      } else if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        if (control) this._toggleCoverage(); else tap(event, true);
      }
    });
  }

  _chartSelected(name, key) {
    return this._chartSelection?.name === name && this._chartSelection.key === key;
  }

  _selectChart(name, key) {
    this._chartSelection = name ? { name, key } : null;
    this._render();
  }

  _pickChartAt(chart, x) {
    let nearest = null, distance = Infinity;
    for (const item of chart.querySelectorAll("[data-chart-item]")) {
      const { left, right } = item.getBoundingClientRect();
      const gap = Math.max(left - x, x - right, 0);
      if (gap < distance) { nearest = item; distance = gap; }
    }
    if (!nearest) return;
    const name = chart.dataset.chart;
    const key = nearest.dataset.chartItem;
    if (this._chartSelected(name, key)) this._selectChart(null);
    else this._selectChart(name, key);
  }

  _chartKey(chart, event) {
    if (!["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Escape", "Enter", " "].includes(event.key)) return;
    event.preventDefault();
    event.stopPropagation();
    if (event.key === "Escape") {
      if (this._chartSelection) this._selectChart(null);
      return;
    }
    const items = [...chart.querySelectorAll("[data-chart-item]")];
    if (!items.length || event.key === "Enter" || event.key === " ") return;
    const name = chart.dataset.chart;
    const selected = items.findIndex((item) => this._chartSelected(name, item.dataset.chartItem));
    const left = event.key === "ArrowLeft" || event.key === "ArrowUp";
    const last = items.length - 1;
    const step = left ? -1 : 1;
    const index = left && selected < 0 ? last : Math.max(0, Math.min(last, selected + step));
    this._selectChart(name, items[index].dataset.chartItem);
  }

  _toggleCoverage() {
    this._coverageOpen = !this._coverageOpen;
    this._render();
  }

  _hasAction(key) {
    const action = this._config[key]?.action;
    return Boolean(action) && action !== "none";
  }

  // Without a tap_action a tap opens the entity directly, as before; anything
  // configured goes to Home Assistant's own action handler.
  _act(action, entity) {
    if (action === "tap" && !this._config.tap_action) { this._moreInfo(entity); return; }
    const { tap_action, hold_action, double_tap_action } = this._config;
    this.dispatchEvent(new CustomEvent("hass-action", { bubbles: true, composed: true,
      detail: { config: { entity, tap_action, hold_action, double_tap_action }, action } }));
  }

  // Country-wide threats in one row, only while one is up: the MiG-31K, ballistics,
  // strategic and tactical aviation, missile carriers. An unknown state draws nothing.
  // A chip opens its own sensor (`data-more`), not the card's tap action.
  _countryHtml(t, ids) {
    if (this._config.hide.includes("status.mig")) return "";
    const chips = [];
    const mig = ids.mig && this._hass.states[ids.mig];
    if (mig && t.mig[mig.state]) {
      const since = dateOf(mig.attributes.since);
      const parts = [t.mig[mig.state], t.airfields[mig.attributes.airfield], since && `${t.since} ${hhmm(since, this._fmt())}`];
      chips.push(["mig", mig.state, ids.mig, "mdi:airplane-alert", parts]);
    }
    for (const [key, icon] of COUNTRY) {
      const state = ids[key] && this._hass.states[ids[key]];
      const text = state && t.country[key][state.state];
      if (!text) continue;
      const since = dateOf(state.attributes.since);
      chips.push([key, state.state, ids[key], icon, [text, since && `${t.since} ${hhmm(since, this._fmt())}`]]);
    }
    if (!chips.length) return "";
    return `<div class="country"><span class="scope">${esc(t.countryScope)}</span>${chips.map(countryChip).join("")}</div>`;
  }

  // The listed regions that exist, each with the sensors its row reads.
  // After a restart states arrive one by one while the registry stays the same:
  // a region or sensor still missing is looked up again on the next update.
  _list() {
    const hass = this._hass;
    if (this._listCache?.registry !== hass.entities || this._listCache?.configured !== this._config.entities) {
      this._listCache = { registry: hass.entities, configured: this._config.entities, regions: new Map(), hubs: {} };
    }
    const { regions, hubs } = this._listCache;
    resolveIds(hass, hubs, LIST_HUB_KEYS);
    const rows = [];
    for (const alert of this._config.entities) {
      if (!hass.states[alert]) continue;
      const rid = regionIdOf(hass, alert);
      let cached = regions.get(alert);
      if (cached?.rid !== rid) {
        cached = { rid, ids: { alert } };
        regions.set(alert, cached);
      }
      resolveIds(hass, cached.ids, ROW_KEYS, rid);
      rows.push(cached.ids);
    }
    return rows;
  }

  // How long the alert or the quiet has lasted; nothing when the data cannot say.
  _rowTime(t, flags, started, cleared) {
    const fmt = this._fmt();
    if (flags.active) {
      const since = dateOf(known(started)?.state);
      return since ? `${esc(duration(t, since))}<div class="lsub">${esc(t.since)} ${esc(hhmm(since, fmt))}</div>` : "";
    }
    const ended = !flags.noData && !flags.stale ? dateOf(known(cleared)?.state) : null;
    if (!ended) return "";
    const day = Date.now() - ended > 86400000 ? `${dayMonth(ended, fmt)} ` : "";
    return `${esc(duration(t, ended))}<div class="lsub">${esc(t.clearedAt)} ${esc(day)}${esc(hhmm(ended, fmt))}</div>`;
  }

  _renderList(t) {
    const hass = this._hass;
    const listed = this._list();
    const { hubs } = this._listCache;
    const stale = staleOf(hass, hubs);
    const rows = listed.map((ids) => {
      const st = (id) => (id ? hass.states[id] : undefined);
      const alert = st(ids.alert);
      const threat = st(ids.threat);
      const flags = {
        active: alert.state === "on",
        noData: ["unavailable", "unknown"].includes(alert.state),
        stale,
        air: st(ids.level)?.state,
        types: String(threat?.attributes?.active_threat_types || "").split(",").filter(Boolean),
      };
      // A line is narrow: an air alert with a known level says only the level.
      const word = flags.active && t.levelWord[flags.air];
      let sub = esc(titleOf(t, flags));
      if (word && flags.types[0] === "air") sub = `<b class="lv ${esc(flags.air)}">${esc(t.level[flags.air])}</b>`;
      else if (word) sub += ` · <b class="lv ${esc(flags.air)}">${esc(word)}</b>`;
      const time = this._rowTime(t, flags, st(ids.started), st(ids.cleared));
      const share = known(st(ids.percentage24h));
      const value = share && Number.isFinite(Number(share.state)) ? this._pct(t, Number(share.state)) : "—";
      const name = shortName(threat?.attributes?.region_name || alert.attributes.friendly_name || ids.alert);
      return `<div class="lrow ${statusOf(flags)}" data-entity="${esc(ids.alert)}" role="button" tabindex="0" aria-label="${esc(name)}: ${esc(titleOf(t, flags))}">`
        + `<span class="ldot"></span><div class="lname">${esc(name)}<div class="lsub">${sub}</div></div>`
        + `<div class="ltime">${time}</div><div class="lpct">${esc(value)}<div class="lsub">${esc(t.last24)}</div></div></div>`;
    });
    const head = this._config.name ? `<div class="lhead">${esc(this._config.name)}</div>` : "";
    const note = stale ? `<div class="foot"><span class="dot"></span>${esc(t.staleNote)}</div>` : "";
    const body = rows.length ? rows.join("") : `<div class="empty">${esc(t.notFound)}</div>`;
    patchDOM(this.shadowRoot, `${STYLE}<ha-card class="list">${head}${this._countryHtml(t, hubs)}${note}${body}</ha-card>`);
    this._bindOpen();
  }

  // Everything the markup needs, read once from the entities.
  _view(t, ids) {
    const hass = this._hass;
    const st = (id) => (id ? hass.states[id] : undefined);
    const alert = st(ids.alert);
    const rid = regionIdOf(hass, ids.alert);
    const threat = st(ids.threat);
    const flags = {
      active: alert.state === "on",
      noData: ["unavailable", "unknown"].includes(alert.state),
      stale: staleOf(hass, ids),
      air: st(ids.level)?.state,
      types: String(threat?.attributes?.active_threat_types || "")
        .split(",")
        .filter(Boolean),
    };
    return {
      ...flags,
      name: this._config.name || threat?.attributes?.region_name || alert.attributes.friendly_name,
      status: statusOf(flags),
      title: titleOf(t, flags),
      threat,
      level: st(ids.level),
      started: st(ids.started),
      cleared: st(ids.cleared),
      updated: st(ids.updated),
      statsFailed: this._statsFailed?.rid === rid,
      journal: this._stats?.rid === rid ? this._stats : null,
    };
  }

  _timerHtml(t, view) {
    const fmt = this._fmt();
    if (view.active) {
      const since = dateOf(known(view.started)?.state);
      if (!since) return "";
      return `<div class="timer"><div class="big">${esc(duration(t, since))}</div><div class="small">${esc(t.since)} ${esc(hhmm(since, fmt))}</div></div>`;
    }
    if (view.noData || view.stale) return "";
    const cleared = dateOf(known(view.cleared)?.state)
      || dateOf(view.journal?.episodes.find((ep) => ep.observed_cleared_at)?.observed_cleared_at);
    if (!cleared) return "";
    const day = Date.now() - cleared > 86400000 ? dayMonth(cleared, fmt) : "";
    return `<div class="timer quiet"><div class="big">${esc(duration(t, cleared))}</div><div class="small">${esc(t.quietFor)} ${esc(day)} ${esc(hhmm(cleared, fmt))}</div></div>`;
  }

  _chips(t, view) {
    if (!view.active) return [];
    const chips = !this._shows("details", "types") ? [] : view.types
      .slice(1)
      .map((type) => chip(TYPE_ICONS[type] || TYPE_ICONS.unrecognized, t.types[type] || type));
    const levelText = this._shows("details", "level") && t.level[view.air];
    // The feed's reason already names the level ("Ракетна загроза (червоний рівень)"):
    // the chip says the threat and the level once, and the reason line goes.
    const merged = this._mergedReasons(view);
    const label = merged ? `${merged.join(" · ")} · ${t.levelWord[view.air]}` : levelText;
    if (levelText) chips.push(`<span class="chip level ${esc(view.air)}"><span class="dot"></span>${esc(label)}</span>`);
    const coverage = this._shows("details", "coverage") ? view.threat?.attributes?.coverage : undefined;
    if (coverage === "whole") chips.push(chip("mdi:map", t.whole));
    if (coverage === "unrecognized") chips.push(chip("mdi:map-search", t.unknownCoverage));
    if (coverage === "partial") chips.push(this._coverageChip(t, view.threat.attributes));
    return chips;
  }

  _coverageChip(t, attrs) {
    const areas = (attrs.affected_regions || []).map((region) => region.region_name).filter(Boolean);
    if (!areas.length) return chip("mdi:map-marker-radius", t.partial);
    const names = areas.slice(0, 3);
    const more = (attrs.affected_region_count ?? areas.length) - names.length;
    const details = names.map(shortName).join(", ") + (more > 0 ? ` +${more}` : "");
    const label = this._coverageOpen ? details : t.partial;
    return `<span class="chip coverage" data-coverage role="button" tabindex="0" aria-expanded="${this._coverageOpen}" title="${esc(details)}">`
      + `<ha-icon icon="mdi:map-marker-radius"></ha-icon><span>${esc(label)}</span></span>`;
  }

  // The reasons without their "(… рівень)" tail, when the level chip carries them.
  _mergedReasons(view) {
    if (!view.active || !hasLevel(view) || !this._shows("details", "level") || !this._shows("details", "reason")) return null;
    const names = [...new Set((view.level?.attributes?.reasons || []).map(withoutLevel).filter(Boolean))];
    return names.length ? names : null;
  }

  // The update time rides quietly in the region line; stale data turns it red.
  _meta(t, view) {
    const updated = dateOf(known(view.updated)?.state);
    if (!updated || view.noData) return "";
    const cls = view.stale ? "meta bad" : "meta";
    return ` <span class="${cls}">· ${esc(t.updated)} ${esc(hhmm(updated, this._fmt()))}</span>`;
  }

  _sectionHtml(section, t, view) {
    if (section === "status") return this._headHtml(t, view) + this._typicalHtml(t, view);
    if (section === "map") return this._mapHtml(t, view);
    if (section === "details") {
      const chips = this._chips(t, view);
      const reasons = view.active && this._shows("details", "reason") && !this._mergedReasons(view)
        ? (view.level?.attributes?.reasons || []).join(" · ") : "";
      if (!chips.length && !reasons) return "";
      const chipsHtml = chips.length ? `<div class="chips">${chips.join("")}</div>` : "";
      const reasonsHtml = reasons ? `<div class="reasons">${esc(reasons)}</div>` : "";
      return `<div class="sec details">${chipsHtml}${reasonsHtml}</div>`;
    }
    return this._journalHtml(section, t, view);
  }

  _mapHtml(t, view) {
    const map = this._map;
    if (!map) return "";
    if (map.error) return `<div class="sec map note" role="status">${esc(map.error === "restart" ? t.mapRestart : t.mapUnavailable)}</div>`;
    const tiles = (Array.isArray(map.tiles) ? map.tiles : []).filter((tile) => MAP_TILES[tile?.id]);
    if (!tiles.length) return "";
    const levelOf = (tile) => (MAP_LEVELS.includes(tile.level) ? tile.level : "none");
    const count = (level) => tiles.filter((tile) => levelOf(tile) === level).length;
    const active = tiles.length - count("none");
    const cells = tiles.map((tile) => {
      const [row, col] = MAP_TILES[tile.id];
      const level = levelOf(tile);
      const part = level !== "none" && tile.coverage === "partial";
      const own = String(tile.id) === String(map.own);
      const cls = ["tile", level === "none" ? "quiet" : level, part && "part", own && "own"].filter(Boolean).join(" ");
      const title = [tile.name, t.mapLevel[level], part && t.mapPart, own && t.mapOwn].filter(Boolean).join(" · ");
      return `<div class="${cls}" style="grid-area:${row}/${col}" title="${esc(title)}">${esc(MAP_TILES[tile.id][t.mapLabel])}</div>`;
    }).join("");
    const legend = MAP_LEVELS.filter((level) => level !== "alert" || count(level))
      .map((level) => `<span><i class="${level}"></i>${esc(t.mapLegend[level])} <b>${count(level)}</b></span>`).join("")
      + (tiles.some((tile) => String(tile.id) === String(map.own)) ? `<span><i class="own"></i>${esc(t.mapOwn)}</span>` : "");
    // Blank tiles before the first map, or tiles from stale data, never read as "no alerts".
    const unsure = map.available === false || view.stale || view.noData;
    let summary = esc(t.mapQuiet);
    if (map.available === false) summary = esc(t.noData);
    else if (view.stale || view.noData) summary = esc(t.stale);
    else if (active) summary = `${esc(t.mapIn)} <b>${active} ${esc(t.mapOf)} ${tiles.length}</b> ${esc(t.mapRegions)}`;
    return `<div class="sec map${unsure ? " stale" : ""}"><div class="summary"><b>${esc(t.mapTitle)}</b><span>${summary}</span></div>`
      + `<div class="tiles">${cells}<div class="legend">${legend}</div></div></div>`;
  }

  _journalHtml(section, t, view) {
    if (section === "stats" && view.statsFailed) return `<div class="sec stats" role="status">${esc(t.statsUnavailable)}</div>`;
    if (!view.journal) return "";
    const html = { timeline: this._timelineHtml, stats: this._statsHtml }[section].call(this, t, view.journal);
    const chart = section === "timeline" ? ` data-chart="timeline" role="group" tabindex="0" aria-label="${esc(t.timelineLabel)}"` : "";
    return html ? `<div class="sec ${section}"${chart}>${html}</div>` : "";
  }

  // How long an alert here usually lasts, against how long this one has run.
  _typicalHtml(t, view) {
    const typical = view.journal?.summary?.typical;
    const since = view.active && dateOf(known(view.started)?.state);
    if (!typical || !since || !this._shows("status", "typical")) return "";
    const median = typical.median_seconds;
    const upper = typical.p75_seconds;
    if (!positive(median) || !positive(upper)) return "";
    const elapsed = Math.max((Date.now() - since.getTime()) / 1000, 0);
    const scale = Math.max(upper * 1.25, elapsed);
    const at = (seconds) => `${((seconds / scale) * 100).toFixed(1)}%`;
    const tip = `${t.usually} ~${span(t, median)}, ${t.oneInFour} ${span(t, upper)} · ${typical.days} ${t.days}`;
    return `<div class="typ" title="${esc(tip)}"><div class="typbar"><i style="width:${at(elapsed)}"></i>`
      + `<b style="left:${at(median)}"></b><b style="left:${at(upper)}"></b></div>`
      + `<span>${esc(t.usually)} ~${esc(span(t, median))}</span></div>`;
  }

  _headHtml(t, view) {
    // Without the level chip the level still shows, next to the region name.
    const inline = this._shows("details", "level") ? "" : levelSuffix(t, view);
    const meta = this._shows("status", "updated") ? this._meta(t, view) : "";
    const name = !this._config.name && String(view.name).endsWith(" область")
      ? `${esc(shortName(view.name))}<span class="oblast"> область</span>` : esc(view.name);
    return `<div class="sec head">
          <div class="badge"><span class="pulse"></span><ha-icon icon="${STATUS_ICONS[view.status]}"></ha-icon></div>
          <div class="titles">
            <div class="status">${esc(view.title)}</div>
            <div class="region"><span class="place">${name}</span>${inline}${meta}</div>
          </div>
          ${this._shows("status", "timer") ? this._timerHtml(t, view) : ""}
        </div>`;
  }
}

// Country-wide threat sensors, in the feed's order, with their chip icons.
const COUNTRY = [
  ["ballistics", "mdi:rocket-launch"],
  ["strategic_aviation", "mdi:airplane"],
  ["tactical_aviation", "mdi:airplane-takeoff"],
  ["missile_carriers", "mdi:ferry"],
];
const LIST_HUB_KEYS = { stale: "data_stale", updated: "last_update", mig: "mig_status", ...Object.fromEntries(COUNTRY.map(([key]) => [key, key])) };
const CARD_HUB_KEYS = LIST_HUB_KEYS;

// The integration's own stale limit plus the minute the last-update sensor is truncated to.
const STALE_MS = (900 + 60) * 1000;

// The data_stale diagnostic decides. If the user disabled it, the last update
// does: unknown (no snapshot since a restart) or too old means stale.
function staleOf(hass, ids) {
  const verdict = ids.stale && hass.states[ids.stale]?.state;
  if (verdict === "on" || verdict === "off") return verdict === "on";
  const updated = ids.updated && hass.states[ids.updated];
  if (!updated) return false;
  const at = Date.parse(updated.state);
  return !Number.isFinite(at) || Date.now() - at > STALE_MS;
}
const countryChip = ([key, state, id, icon, parts]) => {
  const detail = esc(parts.filter(Boolean).join(" · "));
  return `<span class="ct ${key} ${esc(state)}" data-more="${esc(id)}" role="button" tabindex="0" title="${detail}" aria-label="${detail}">`
    + `<ha-icon icon="${icon}"></ha-icon><span>${esc(parts[0])}</span></span>`;
};

function monthDayDetail(t, date, entry, seconds, quality) {
  if (quality === "before_start") return `${date} · ${t.beforeStart}`;
  if (!seconds && !entry.count) return `${date} · ${quality ? t.dataGap : t.noAlerts}`;
  const detail = `${date} · ${span(t, seconds)} · ${alerts(t, entry.count || 0)}`;
  return quality ? `${detail} · ${t.dataGap}` : detail;
}
// "Ракетна загроза (червоний рівень)" -> "Ракетна загроза": drop a trailing "(…)".
const withoutLevel = (reason) => {
  const text = String(reason).trim();
  const open = text.lastIndexOf("(");
  return (text.endsWith(")") && open >= 0 ? text.slice(0, open) : text).trim();
};
const positive = (value) => Number.isFinite(value) && value > 0;
const hasLevel = (view) => ["red", "yellow", "unrecognized"].includes(view.air);
const HOLD_MS = 500;
const DOUBLE_TAP_MS = 250;

const STATUS_ICONS = {
  red: "mdi:alarm-light",
  yellow: "mdi:alarm-light",
  alert: "mdi:alarm-light",
  quiet: "mdi:shield-check",
  stale: "mdi:cloud-off-outline",
  nodata: "mdi:timer-sand",
};

const known = (state) => (state && !["unknown", "unavailable"].includes(state.state) ? state : null);

const chip = (icon, text) => `<span class="chip"><ha-icon icon="${icon}"></ha-icon>${esc(text)}</span>`;

function statusOf({ noData, active, stale, air }) {
  if (noData) return "nodata";
  if (active) return air === "red" || air === "yellow" ? air : "alert";
  return stale ? "stale" : "quiet";
}

function titleOf(t, { noData, active, stale, types }) {
  if (noData) return t.noData;
  if (active) return t.types[types[0]] || t.alert;
  return stale ? t.stale : t.quiet;
}

// "… територіальна громада" is the official name; a list line keeps "… громада".
const OFFICIAL_HROMADA = " територіальна громада";
const shortName = (name) => {
  const text = String(name);
  if (text.endsWith(" область")) return text.slice(0, -" область".length);
  return text.endsWith(OFFICIAL_HROMADA) ? `${text.slice(0, -OFFICIAL_HROMADA.length)} громада` : text;
};

// Without the level chip, the level sits next to the region name.
function levelSuffix(t, view) {
  const text = view.active && t.level[view.air];
  return text ? ` <span class="lvl ${esc(view.air)}"><span class="dot"></span>${esc(text)}</span>` : "";
}

const STYLE = `<style>
  :host {
    --uap-red: #eb454d; --uap-yellow: #efaa19; --uap-green: #29a270; --uap-gray: #8a8f98;
    --uap-muted: color-mix(in srgb, var(--secondary-text-color) 78%, var(--primary-text-color));
    --uap-line: color-mix(in srgb, var(--primary-text-color) 10%, transparent);
    --uap-danger: color-mix(in srgb, var(--uap-red) 62%, var(--primary-text-color));
    --uap-warning: color-mix(in srgb, var(--uap-yellow) 52%, var(--primary-text-color));
  }
  /* Theme text tracks the HA dashboard even when the OS theme differs. */
  @supports (color: oklch(from white l c h)) {
    :host {
      --uap-danger: oklch(from var(--primary-text-color) calc(.37 + .46 * l) .17 22);
      --uap-warning: oklch(from var(--primary-text-color) calc(.30 + .58 * l) .15 74);
    }
  }
  ha-card { display: block; position: relative; overflow: hidden; padding: 12px min(3.25%, 14px); cursor: pointer;
    --accent: var(--uap-green); --ink: var(--primary-text-color); container-type: inline-size;
    --surface: var(--ha-card-background, var(--card-background-color, #fff)); line-height: 1.3; }
  ha-card.red, ha-card.alert, .lrow.red, .lrow.alert { --accent: var(--uap-red); --ink: var(--uap-danger); }
  ha-card.yellow, .lrow.yellow { --accent: var(--uap-yellow); --ink: var(--uap-warning); }
  ha-card.stale, ha-card.nodata, .lrow.stale, .lrow.nodata { --accent: var(--uap-gray); }
  ha-card:is(.red, .alert, .yellow) {
    background: linear-gradient(165deg, color-mix(in srgb, var(--accent) 12%, transparent), transparent 145px), var(--surface); }
  ha-card.compact:is(.red, .alert, .yellow, .quiet) {
    background: linear-gradient(105deg, color-mix(in srgb, var(--accent) 16%, transparent),
      color-mix(in srgb, var(--accent) 4%, transparent)), var(--surface);
    border-color: color-mix(in srgb, var(--accent) 32%, var(--surface)); }
  ha-card:focus-visible { outline: 2px solid var(--primary-color); outline-offset: -2px; }
  .head { display: flex; align-items: center; gap: 10px; }
  .badge { position: relative; flex: none; width: 38px; height: 38px; border-radius: 12px;
    display: grid; place-items: center; color: var(--accent); background: color-mix(in srgb, var(--accent) 15%, transparent); }
  ha-card:is(.red, .alert, .yellow) .badge { color: #fff; background: var(--accent); }
  ha-card.yellow .badge { color: #432a00; }
  .badge ha-icon { --mdc-icon-size: 22px; display: flex; }
  .pulse { display: none; position: absolute; inset: 0; border-radius: inherit; }
  ha-card.red .pulse, ha-card.alert .pulse, ha-card.yellow .pulse { display: block; animation: pulse 1.8s ease-out infinite; }
  @keyframes pulse { from { box-shadow: 0 0 0 0 color-mix(in srgb, var(--accent) 55%, transparent); }
    to { box-shadow: 0 0 0 9px transparent; } }
  .titles { min-width: 0; flex: 1; }
  .region { display: flex; align-items: center; flex-wrap: wrap; gap: 2px 6px; font-size: 12px; color: var(--uap-muted); }
  .place { font-weight: 500; overflow-wrap: anywhere; color: var(--primary-text-color); }
  .meta { white-space: nowrap; }
  .meta.bad { color: var(--uap-danger); }
  .status { font-size: 17px; font-weight: 700; line-height: 23px; letter-spacing: -.02em;
    color: var(--primary-text-color); overflow-wrap: anywhere; }
  ha-card.stale .status, ha-card.nodata .status { color: var(--uap-muted); }
  .timer { flex: none; text-align: right; font-variant-numeric: tabular-nums; }
  .timer .big { font-size: 21px; font-weight: 700; line-height: 23px; white-space: nowrap;
    letter-spacing: -.025em; color: var(--ink); }
  .timer.quiet .big { font-size: 17px; font-weight: 600; }
  .timer .small { font-size: 12px; white-space: nowrap; color: var(--uap-muted); }
  .dot { flex: none; width: 7px; height: 7px; border-radius: 50%; display: inline-block; background: currentColor; }
  .lvl { display: inline-flex; align-items: center; gap: 4px; font-weight: 500; color: var(--ink); }
  .lvl .dot { width: 5px; height: 5px; background: var(--accent); }
  @container (max-width: 340px) {
    .head { gap: 7px; }
    .head .badge { width: 32px; height: 32px; border-radius: 10px; }
    .status { font-size: 15px; line-height: 21px; }
    .timer .big { font-size: 18px; line-height: 21px; }
    .timer.quiet .big { font-size: 15px; }
    .timer .small, .region { font-size: 11px; }
    .region { column-gap: 4px; }
    .region .oblast { display: none; }
  }
  .sec + .sec, .foot + .sec, .sec + .foot { margin-top: 10px; }
  .stats[role="status"] { font-size: 12px; color: var(--secondary-text-color); }
  .sec.timeline + .sec.stats { margin-top: 8px; }
  .chips, .country { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; }
  .chip, .ct { box-sizing: border-box; display: inline-flex; align-items: center; gap: 5px; max-width: 100%;
    padding: 4px 8px; border-radius: 7px; font-size: 12px; line-height: 16px; color: var(--primary-text-color); }
  .chip { background: color-mix(in srgb, var(--primary-text-color) 6%, transparent); }
  .chip ha-icon, .ct ha-icon { --mdc-icon-size: 15px; display: flex; flex: none; color: var(--uap-muted); }
  .chip.level.red .dot { background: var(--uap-red); }
  .chip.level.yellow .dot { background: var(--uap-yellow); }
  .chip.level.unrecognized .dot { background: var(--uap-gray); }
  .coverage { min-width: 0; cursor: pointer; }
  .coverage > span { white-space: nowrap; overflow-x: auto; scrollbar-width: none; }
  .coverage[aria-expanded="true"] { flex: 1 1 6rem; }
  .coverage:focus-visible, [data-chart]:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 1px; }
  [data-chart] { cursor: pointer; }
  .chips + .reasons { margin-top: 6px; }
  .reasons { font-size: 12.5px; color: var(--secondary-text-color);
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .foot { display: flex; align-items: center; gap: 6px; font-size: 12px; color: var(--uap-danger); }
  .strip { position: relative; height: 9px; border-radius: 3px; overflow: hidden;
    background: var(--uap-line); }
  .strip.incomplete { background: repeating-linear-gradient(45deg, rgba(127,127,127,.14) 0 3px, transparent 3px 7px); }
  .tick { position: absolute; top: 0; bottom: 0; width: 1px; background: color-mix(in srgb, var(--primary-text-color) 18%, transparent); }
  .seg { position: absolute; top: 0; bottom: 0; border-radius: 2px; background: var(--uap-red); }
  .seg.yellow { background: var(--uap-yellow); }
  .seg.other { background: color-mix(in srgb, var(--uap-red) 70%, var(--uap-gray)); }
  .seg.gap { background-image: repeating-linear-gradient(45deg, rgba(255,255,255,.35) 0 3px, transparent 3px 6px); }
  .seg.live { animation: live 1.8s ease-in-out infinite; }
  @keyframes live { 50% { opacity: .55; } }
  .axis { position: relative; height: 13px; margin-top: 3px; font-size: 10.5px; line-height: 13px;
    color: var(--uap-muted); font-variant-numeric: tabular-nums; }
  .axis span { position: absolute; top: 0; transform: translateX(-50%); }
  .axis .end { right: 0; transform: none; }
  /* A line per period; a narrow card gets smaller type and tighter columns, not another layout. */
  .tbl { display: grid; justify-content: space-between; column-gap: 5px; align-items: baseline;
    font-variant-numeric: tabular-nums; font-size: 11.5px; color: var(--primary-text-color); overflow-x: auto; }
  .tbl .hd { padding-bottom: 4px; font-size: 11px; color: var(--uap-muted); white-space: nowrap; }
  .tbl .c { padding: 4px 0 5px; white-space: nowrap; }
  .tbl .n { text-align: right; }
  .tbl .p { position: relative; font-size: 13px; font-weight: 600; }
  .tbl .p i, .tbl .p:has(i)::before { position: absolute; left: 0; bottom: 1px; height: 3px; border-radius: 2px; }
  .tbl .p i { background: var(--primary-color); }
  .tbl .p:has(i)::before { content: ""; width: 90%; background: var(--uap-line); }
  .tbl .l { font-weight: 500; }
  .lamp { display: inline-block; width: 6px; height: 6px; margin-right: 5px; border-radius: 50%; vertical-align: middle; }
  .lamp.ok { background: var(--uap-green); opacity: .68; }
  .lamp.warn { background: var(--uap-yellow); }
  @container (max-width: 355px) {
    .tbl { column-gap: 4px; font-size: 10.5px; letter-spacing: -.02em; }
    .tbl .hd { font-size: 9.5px; }
    .tbl .p { font-size: 11.5px; }
    .tbl .c.n { font-size: 10px; word-spacing: -1px; }
    .lamp { margin-right: 3px; }
    .chip, .ct { font-size: 11px; gap: 4px; padding: 3px 6px; }
    .chips, .country { gap: 4px; }
    .chip { padding-inline: 5px; letter-spacing: -.015em; }
  }
  ha-card.compact { padding: 11px 12px; }
  @media (prefers-reduced-motion: reduce) { .pulse, .seg.live { animation: none !important; } }
  /* The timer keeps the right-hand column; only a very narrow card (a half-width
     tile on a phone) moves it under the title instead of colliding with it. */
  @container (max-width: 280px) {
    .head { flex-wrap: wrap; row-gap: 2px; }
    .timer { order: 3; flex-basis: 100%; display: flex; flex-wrap: wrap; align-items: baseline; gap: 0 8px;
      text-align: left; padding-left: 39px; }
    .timer .small { white-space: normal; }
  }
  .empty { padding: 8px; color: var(--secondary-text-color); }
  /* The month chart: a bar per day, the height is the hours under alert out of 24. */
  .tbl + .mchart { margin-top: 8px; padding-top: 8px; border-top: 1px solid var(--uap-line); }
  .mtitle { display: flex; flex-wrap: wrap; align-items: baseline; gap: 2px 6px; margin-bottom: 4px;
    font-size: 12px; font-weight: 600; color: var(--primary-text-color); }
  .mtitle .mhint { margin-left: auto; font-size: 11px; font-weight: 400; color: var(--uap-muted); }
  @container (max-width: 340px) {
    .mtitle { font-size: 10.5px; letter-spacing: -.02em; font-weight: 500; }
    .mtitle .mhint { font-size: 10.5px; }
  }
  .mbars { position: relative; height: 48px; display: grid; grid-auto-flow: column; grid-auto-columns: 1fr; gap: 2px; align-items: end;
    border-bottom: 1px solid color-mix(in srgb, var(--primary-text-color) 15%, transparent); }
  .mgrid { position: absolute; left: 0; right: 0; bottom: 50%; border-top: 1px dashed color-mix(in srgb, var(--primary-text-color) 15%, transparent); }
  .bar { height: 100%; display: flex; align-items: flex-end; }
  .bar i { display: block; width: 100%; border-radius: 2px 2px 0 0; background: color-mix(in srgb, var(--primary-color) 62%, transparent); }
  .bar.top i { background: var(--primary-color); }
  .bar.gaps, .bar.before_start {
    background: repeating-linear-gradient(135deg, transparent 0 2px, color-mix(in srgb, var(--primary-text-color) 11%, transparent) 2px 3px);
  }
  .bar.selected, .seg.selected { outline: 1px solid var(--primary-color); outline-offset: -1px; }
  .bar.selected { background-color: color-mix(in srgb, var(--primary-color) 20%, transparent); }
  .seg.selected { outline-color: var(--primary-text-color); }
  .country { margin-bottom: 10px; }
  .country .scope { font-size: 11px; color: var(--uap-muted); white-space: nowrap; margin-right: 2px; }
  .ct { font-weight: 500; color: var(--uap-warning); --c: var(--uap-yellow); cursor: pointer;
    background: color-mix(in srgb, var(--c) 12%, transparent); }
  .ct.launch, .ct.ballistics { --c: var(--uap-red); color: var(--uap-danger); }
  .ct ha-icon { color: inherit; }
  .ct:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 1px; }
  ha-card.list .country { margin: 6px 0 2px; }
  /* How long an alert here usually lasts. */
  .typ { display: flex; align-items: center; gap: 9px; margin-top: 6px; font-size: 11px;
    color: var(--uap-muted); font-variant-numeric: tabular-nums; }
  .typ + .sec, .typ + .foot { margin-top: 8px; }
  .typbar { flex: 1; position: relative; height: 4px; border-radius: 3px; background: var(--uap-line); }
  .typbar i { position: absolute; inset: 0 auto 0 0; max-width: 100%; border-radius: 3px; background: var(--accent); }
  .typbar b { position: absolute; top: -2px; width: 2px; height: 8px; margin-left: -1px; border-radius: 1px;
    background: var(--uap-muted); }
  .typbar b + b { opacity: .6; }
  /* Several regions: a line each. */
  ha-card.list { padding: 6px 14px; }
  .lhead { padding: 6px 0 2px; font-size: 14px; font-weight: 600; color: var(--primary-text-color); }
  ha-card.list .foot { padding: 6px 0 0; }
  .lrow { display: grid; grid-template-columns: 10px minmax(0, 1fr) auto auto; gap: 10px; align-items: center; padding: 8px 0; cursor: pointer;
    --accent: var(--uap-green); }
  .lrow + .lrow { border-top: 1px solid var(--uap-line); }
  .lrow:focus-visible { outline: 2px solid var(--primary-color); outline-offset: -2px; border-radius: 6px; }
  .ldot { width: 9px; height: 9px; border-radius: 50%; background: var(--accent); }
  .lrow:is(.red, .alert, .yellow) .ldot { box-shadow: 0 0 0 3px color-mix(in srgb, var(--accent) 16%, transparent); }
  .lname, .ltime, .lpct { font-size: 14px; font-weight: 600; line-height: 19px; white-space: nowrap;
    color: var(--primary-text-color); }
  .lname, .lsub { min-width: 0; overflow: hidden; text-overflow: ellipsis; }
  .lsub { font-size: 11.5px; font-weight: 400; line-height: 15px; color: var(--uap-muted); }
  .lv { font-weight: 500; color: var(--ink); }
  .ltime, .lpct { text-align: right; font-variant-numeric: tabular-nums; }
  .ltime { color: var(--ink); }
  .lrow.quiet .ltime { font-weight: 500; color: var(--uap-muted); }
  .lrow.quiet .lname { font-weight: 500; }
  .lpct { font-size: 13px; min-width: 58px; }
  @container (max-width: 320px) {
    .lrow { gap: 7px; }
    .lname, .ltime { font-size: 13px; }
    .lpct { min-width: 48px; font-size: 12px; }
    .lsub { font-size: 11px; }
  }
  @container (max-width: 280px) { .lrow { grid-template-columns: 10px minmax(0, 1fr) auto; } .lpct { display: none; } }
  .sec.map { font-variant-numeric: tabular-nums; color: var(--primary-text-color); }
  .sec.map:not(:first-child) { margin-top: 12px; padding-top: 10px; border-top: 1px solid var(--uap-line); }
  .sec.map.note { font-size: 12px; color: var(--uap-muted); }
  .map .summary { display: flex; align-items: baseline; justify-content: space-between; flex-wrap: wrap; gap: 4px; margin-bottom: 10px; font-size: 13px; }
  .map .summary span { font-size: 12px; color: var(--uap-muted); }
  .map .summary b { color: var(--primary-text-color); }
  .tiles { display: grid; grid-template-columns: repeat(8, minmax(0, 1fr)); grid-auto-rows: 28px; gap: 4px; }
  .sec.map.stale .tiles { opacity: .45; }
  .tile { display: grid; place-items: center; min-width: 0; overflow: hidden; font-size: 11.5px; font-weight: 500; border-radius: 6px;
    background: color-mix(in srgb, var(--primary-text-color) 7%, transparent); color: var(--uap-muted); }
  .tile:is(.red, .alert), .legend i:is(.red, .alert) { background: #c23644; color: #fff; }
  .tile.yellow, .legend i.yellow { background: #f7bc42; color: #422900; }
  .tile:is(.red, .yellow, .alert) { font-weight: 600; }
  /* Under alert in part of the region only: the same colour, lighter. */
  .tile.part:is(.red, .alert) { background: color-mix(in srgb, #c23644 45%, transparent); color: var(--primary-text-color); }
  .tile.part.yellow { background: color-mix(in srgb, #f7bc42 42%, transparent); color: var(--primary-text-color); }
  .tile.own { outline: 2px solid var(--primary-text-color); outline-offset: 1px; font-weight: 700; }
  .map .legend { grid-area: 4 / 1 / 6 / 4; display: grid; align-content: center; width: max-content; gap: 2px;
    color: var(--uap-muted); font-size: 11px; line-height: 13px; }
  .legend span { display: flex; align-items: center; gap: 6px; }
  .legend i { width: 9px; height: 9px; border-radius: 3px; }
  .legend i.own { box-sizing: border-box; border: 1.5px solid var(--primary-text-color); }
  .legend b { margin-left: auto; padding-left: 4px; color: var(--primary-text-color); }
  @container (max-width: 340px) {
    .tiles { grid-auto-rows: 26px; }
    .tile { font-size: 10.5px; letter-spacing: -.025em; }
    .map .summary span, .map .legend { font-size: 10.5px; }
  }
</style>`;

// Editor words, in Home Assistant's language; the card's own `language` is a setting in it.
const EDITOR_I18N = {
  uk: {
    entity: "Регіони", name: "Назва", language: "Мова картки",
    tap_action: "Дія при натисканні", hold_action: "Дія при утриманні",
    listNote: "Кілька регіонів показуються списком: рядок на регіон. Розділи нижче стосуються картки одного регіону.",
    head: "Розділи", reset: "Скинути", up: "Вище", down: "Нижче", items: "Що показувати",
    names: {
      status: ["Стан", "регіон, тривога чи тихо, тривалість"],
      details: ["Деталі тривоги", "рівень, інші загрози, охоплення, причина"],
      timeline: ["Смуга 24 год", "коли були тривоги за добу"],
      stats: ["Статистика", "частка часу під тривогою, кількість, найдовша й середня тривога за 24 год, 7 днів, сьогодні й місяць; графік за місяць"],
      map: ["Мапа країни", "тривоги в усіх регіонах України"],
    },
    item: {
      status: { timer: "Тривалість", updated: "Час оновлення", typical: "Зазвичай триває", mig: "Загрози по країні" },
      details: { level: "Рівень", types: "Інші загрози", coverage: "Охоплення", reason: "Причина" },
      stats: { today: "Сьогодні", day: "24 год", week: "7 днів", month: "Поточний місяць", bar: "Смужка частки", total: "Разом", count: "Кількість", longest: "Найдовша", average: "Середня", lamp: "Індикатор повноти даних", chart: "Графік за місяць" },
    },
    languages: { auto: "Як у Home Assistant", uk: "Українська", en: "English" },
  },
  en: {
    entity: "Regions", name: "Name", language: "Card language",
    tap_action: "Tap action", hold_action: "Hold action",
    listNote: "Several regions are shown as a list, a line each. The sections below apply to a one-region card.",
    head: "Sections", reset: "Reset", up: "Move up", down: "Move down", items: "What to show",
    names: {
      status: ["Status", "region, alert or quiet, duration"],
      details: ["Alert details", "level, other threats, coverage, reason"],
      timeline: ["24 h strip", "when the alerts were over the day"],
      stats: ["Statistics", "share of time under alert, count, longest and average alert over 24 h, 7 days, today and this month; month chart"],
      map: ["Country map", "alerts in every region of Ukraine"],
    },
    item: {
      status: { timer: "Duration", updated: "Update time", typical: "Usual length", mig: "Country-wide threats" },
      details: { level: "Level", types: "Other threats", coverage: "Coverage", reason: "Reason" },
      stats: { today: "Today", day: "24 h", week: "7 days", month: "This month", bar: "Share bar", total: "Total", count: "Count", longest: "Longest", average: "Average", lamp: "Data completeness lamp", chart: "Month chart" },
    },
    languages: { auto: "As in Home Assistant", uk: "Українська", en: "English" },
  },
};

class UkraineAlarmProCardEditor extends HTMLElement {
  setConfig(config) {
    const { sections, hide, entity, entities } = normalizeConfig(config);
    const next = { ...config, sections, hide };
    delete next.entity;
    delete next.entities;
    if (entity) next.entity = entity;
    if (entities) next.entities = entities;
    this._config = next;
    this._render();
  }

  // HA sets `hass` on every state change. Redrawing the section list then would
  // drop keyboard focus and lose a click pressed across the update, so only a
  // language change (or the first `hass`) redraws; the form just gets the new one.
  set hass(hass) {
    const before = this._labels();
    const first = !this._hass;
    this._hass = hass;
    if (first || !this._form || this._labels() !== before) this._render();
    else this._form.hass = hass;
  }

  _labels() {
    return (this._hass?.locale?.language || this._hass?.language || "en").startsWith("uk") ? EDITOR_I18N.uk : EDITOR_I18N.en;
  }

  // Only what the user set is written: no `layout`, and no empty `hide`.
  _emit(next) {
    const { layout, ...rest } = { ...this._config, ...next };
    if (!rest.hide?.length) delete rest.hide;
    this._config = { ...rest, hide: rest.hide || [] };
    this._render();
    this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: rest }, bubbles: true, composed: true }));
  }

  _toggle(key) {
    const on = this._config.sections;
    if (on.includes(key)) {
      if (on.length > 1) this._emit({ sections: on.filter((section) => section !== key) });
      else this._render();
    } else this._emit({ sections: [...on, key] });
  }

  _move(key, dir) {
    const on = [...this._config.sections];
    const i = on.indexOf(key);
    const j = i + dir;
    if (i < 0 || j < 0 || j >= on.length) return;
    [on[i], on[j]] = [on[j], on[i]];
    this._emit({ sections: on });
  }

  // Items hide one at a time; a section always keeps at least one of its required items.
  _toggleItem(id) {
    const [section, item] = id.split(".");
    const hide = [...this._config.hide];
    if (hide.includes(id)) hide.splice(hide.indexOf(id), 1);
    else if (!lastShown(section, hide, item)) hide.push(id);
    else { this._render(); return; }
    this._emit({ hide });
  }

  _expand(key) {
    this._open = this._open || new Set();
    if (!this._open.delete(key)) this._open.add(key);
    this._render();
  }

  _sectionsHtml() {
    const l = this._labels();
    const on = this._config.sections;
    const hide = this._config.hide;
    const rows = [...on, ...SECTIONS.filter((section) => !on.includes(section))];
    return rows.map((key) => {
      const [name, hint] = l.names[key];
      const shown = on.includes(key);
      const i = on.indexOf(key);
      const lock = shown && on.length === 1 ? " disabled" : "";
      const expandable = shown && Boolean(ITEMS[key]);
      const open = expandable && this._open?.has(key);
      const openClass = open ? "open" : "";
      const expand = expandable
        ? `<button type="button" data-expand="${key}" class="${openClass}" title="${esc(l.items)}" aria-expanded="${Boolean(open)}"><ha-icon icon="mdi:tune-variant"></ha-icon></button>`
        : "";
      const move = (dir, off) => {
        const label = dir < 0 ? l.up : l.down;
        const icon = dir < 0 ? "up" : "down";
        return `<button type="button" data-move="${key}" data-dir="${dir}"${off ? " disabled" : ""} title="${esc(label)}"><ha-icon icon="mdi:chevron-${icon}"></ha-icon></button>`;
      };
      const items = open
        ? `<div class="items">${ITEMS[key].map((item) => {
          const id = `${key}.${item}`;
          const checked = !hide.includes(id);
          return `<label><input type="checkbox" data-item="${id}"${checked ? " checked" : ""}${checked && lastShown(key, hide, item) ? " disabled" : ""}><span>${esc(l.item[key][item])}</span></label>`;
        }).join("")}</div>`
        : "";
      return `<div class="row${shown ? "" : " off"}"><label><input type="checkbox" data-toggle="${key}"${shown ? " checked" : ""}${lock}><span>${esc(name)}<small>${esc(hint)}</small></span></label>`
        + expand + (shown ? move(-1, i === 0) + move(1, i === on.length - 1) : "") + `</div>${items}`;
    }).join("");
  }

  _render() {
    if (!this._config || typeof document === "undefined") return;
    if (!this._list) {
      this.innerHTML = `<style>${EDITOR_CSS}</style><div class="form"></div><div class="note"></div><div class="top"><b></b><button type="button" class="reset"></button></div><div class="list"></div>`;
      this._list = this.querySelector(".list");
      this.addEventListener("click", (event) => {
        const button = event.target.closest?.("button");
        if (button?.dataset.move) this._move(button.dataset.move, Number(button.dataset.dir));
        else if (button?.dataset.expand) this._expand(button.dataset.expand);
        else if (button?.classList.contains("reset")) this._emit({ sections: [...DEFAULT_SECTIONS], hide: [] });
      });
      this.addEventListener("change", (event) => {
        if (event.target.dataset?.toggle) this._toggle(event.target.dataset.toggle);
        else if (event.target.dataset?.item) this._toggleItem(event.target.dataset.item);
      });
    }
    const l = this._labels();
    this.querySelector(".note").textContent = this._config.entities ? l.listNote : "";
    this.querySelector(".top b").textContent = l.head;
    this.querySelector(".top .reset").textContent = l.reset;
    this._list.innerHTML = this._sectionsHtml();
    if (!this._hass || !customElements.get("ha-form")) return;
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.computeLabel = (field) => this._labels()[field.name];
      this._form.addEventListener("value-changed", (event) => {
        event.stopPropagation();
        const { entity, name, language, tap_action, hold_action } = event.detail.value;
        const next = { ...this._config };
        // One region is `entity`; several are `entities` and make the card a list.
        const picked = (Array.isArray(entity) ? entity : [entity]).filter(Boolean);
        delete next.entity;
        delete next.entities;
        if (picked.length > 1) next.entities = picked;
        else if (picked.length === 1) next.entity = picked[0];
        // Empty fields and the "auto" language are defaults, not written into YAML.
        for (const [key, value] of Object.entries({ name, language })) {
          if (value && value !== "auto") next[key] = value; else delete next[key];
        }
        for (const [key, value] of Object.entries({ tap_action, hold_action })) {
          if (value && typeof value === "object") next[key] = value; else delete next[key];
        }
        this._config = next;
        this._emit({});
      });
      this.querySelector(".form").appendChild(this._form);
    }
    this._form.hass = this._hass;
    this._form.schema = [
      { name: "entity", selector: { entity: { multiple: true, filter: [{ integration: DOMAIN, domain: "binary_sensor", device_class: "safety" }] } } },
      { name: "name", selector: { text: {} } },
      { name: "language", selector: { select: { mode: "dropdown", options: Object.entries(l.languages).map(([value, label]) => ({ value, label })) } } },
      { name: "tap_action", selector: { ui_action: {} } },
      { name: "hold_action", selector: { ui_action: {} } },
    ];
    this._form.data = { entity: this._config.entities || (this._config.entity ? [this._config.entity] : []),
      name: this._config.name, language: this._config.language || "auto",
      tap_action: this._config.tap_action, hold_action: this._config.hold_action };
  }
}

const EDITOR_CSS = `
  .form { margin-bottom: 12px; }
  .note:not(:empty) { margin: -4px 0 12px; font-size: 13px; color: var(--secondary-text-color); }
  .top { display: flex; align-items: center; justify-content: space-between; margin: 0 0 6px; }
  .top button { border: 0; background: none; color: var(--primary-color); font: inherit; cursor: pointer; }
  .row { display: flex; align-items: center; gap: 4px; min-height: 44px; border-bottom: 1px solid var(--divider-color); }
  .row label { display: flex; align-items: center; gap: 10px; flex: 1; min-width: 0; cursor: pointer; }
  .row input { flex: none; width: 20px; height: 20px; margin: 0; accent-color: var(--primary-color); }
  .row span { display: flex; flex-direction: column; } .row small { color: var(--secondary-text-color); }
  .row.off span { opacity: .55; }
  .row button { display: flex; width: 40px; height: 40px; align-items: center; justify-content: center; border: 0;
    border-radius: 50%; background: none; color: var(--primary-text-color); cursor: pointer; }
  .row button:disabled { opacity: .25; cursor: default; }
  .row button.open { color: var(--primary-color); }
  .items { display: flex; flex-wrap: wrap; gap: 4px 14px; padding: 6px 0 10px 30px; border-bottom: 1px solid var(--divider-color); }
  .items label { display: flex; align-items: center; gap: 6px; min-height: 32px; cursor: pointer; }
  .items input { flex: none; width: 18px; height: 18px; margin: 0; accent-color: var(--primary-color); }
`;

// Loaded as an early "extra module": the frontend can swap its element registry
// after that, dropping a definition made too soon. Re-check for a while so the
// card always ends up defined in the registry the dashboards actually use.
function register() {
  if (!window.customElements.get(CARD)) window.customElements.define(CARD, UkraineAlarmProCard);
  if (!window.customElements.get(`${CARD}-editor`)) window.customElements.define(`${CARD}-editor`, UkraineAlarmProCardEditor);
}
register();
// Frequent at first, then sparse: a slow phone can finish booting late.
let registerChecks = 0;
const registerTimer = setInterval(() => {
  register();
  if (++registerChecks >= 600) clearInterval(registerTimer);
}, 200);

window.customCards = window.customCards || [];
if (!window.customCards.some((card) => card.type === CARD)) {
  window.customCards.push({
    type: CARD,
    name: "Ukraine Alarm Pro",
    description: "Air raid alerts for one region: pick, hide and reorder status, details, timeline and statistics.",
    preview: true,
    documentationURL: "https://github.com/ABovsh/ukraine-alarm-pro",
  });
}
