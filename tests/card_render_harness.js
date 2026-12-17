// Renders the bundled card in node for fixed scenarios and prints the HTML.
const fs = require("fs");
const NOW = Date.parse("2026-09-15T12:30:00Z");
Date.now = () => NOW;
let Card;
globalThis.HTMLElement = class {
  attachShadow() {
    this.shadowRoot = { innerHTML: "", querySelector: () => ({ addEventListener() {} }) };
    return this.shadowRoot;
  }
  dispatchEvent() {}
};
globalThis.window = globalThis;
globalThis.customElements = { get: () => Card, define: (_n, c) => { Card = c; } };
globalThis.setInterval = () => 0;
globalThis.clearInterval = () => {};
globalThis.CustomEvent = class { constructor(type, init) { this.type = type; this.detail = init?.detail; } };
eval(fs.readFileSync(process.argv[2], "utf8"));

const iso = (min) => new Date(NOW - min * 60000).toISOString();
const reg = (key) => ({ platform: "ukraine_alarm_pro", translation_key: key });

function hass({ alert = "off", threat = "none", types = "", level = "none", reasons = [], coverage = "none",
  areas = [], started = "unknown", stale = "off", withHub = true, language = "uk" } = {}) {
  const states = {
    "binary_sensor.uap_31_alert": { state: alert, attributes: { region_id: "31", friendly_name: "Київ тривога" }, last_updated: "a" },
    "sensor.uap_31_threat": { state: threat, attributes: { region_id: "31", region_name: "м. Київ", active_threat_types: types, coverage, affected_regions: areas }, last_updated: "a" },
    "sensor.uap_31_air_alert_level": { state: level, attributes: { region_id: "31", reasons }, last_updated: "a" },
    "sensor.uap_31_alert_started": { state: started, attributes: { region_id: "31" }, last_updated: "a" },
    "event.uap_31_event": { state: "2026-09-15T12:00:00Z", attributes: { region_id: "31" }, last_updated: "a" },
  };
  const entities = {
    "binary_sensor.uap_31_alert": reg("alert"), "sensor.uap_31_threat": reg("threat"),
    "sensor.uap_31_air_alert_level": reg("air_alert_level"), "sensor.uap_31_alert_started": reg("alert_started"),
    "event.uap_31_event": reg("event"),
  };
  if (withHub) {
    states["binary_sensor.uap_data_stale"] = { state: stale, attributes: {}, last_updated: "a" };
    states["sensor.uap_last_update"] = { state: iso(1), attributes: {}, last_updated: "a" };
    entities["binary_sensor.uap_data_stale"] = reg("data_stale");
    entities["sensor.uap_last_update"] = reg("last_update");
  }
  return { states, entities, locale: { language }, language, config: { time_zone: "Europe/Kyiv" }, callWS: () => new Promise(() => {}) };
}

const episodes = [
  { observed_started_at: iso(20), observed_cleared_at: null, maximum_air_level: "red", had_gap: false },
  { observed_started_at: iso(200), observed_cleared_at: iso(170), maximum_air_level: "yellow", had_gap: true },
  { observed_started_at: iso(600), observed_cleared_at: iso(590), maximum_air_level: "none", had_gap: false },
  { observed_started_at: iso(2000), observed_cleared_at: iso(1900), maximum_air_level: "red", had_gap: false },
];
const quietEpisodes = episodes.slice(1);
const summary = (extra = {}) => ({
  count: 3, observed_duration_seconds: 8400, longest_duration_seconds: 6000, has_gaps: false,
  period_start: iso(6 * 1440), coverage_start: iso(3 * 1440), ...extra,
});

const period = (extra = {}) => ({
  start: "2026-09-01T00:00:00+03:00", end: iso(0), count: 7, observed_duration_seconds: 23400,
  longest_duration_seconds: 7200, average_duration_seconds: 3343, quality: "complete",
  coverage_complete: true, gap_seconds: 0, percentage: 29.5, ...extra,
});
const rolling = (extra = {}) => ({
  percentage: 36.7, coverage_complete: true, quality: "complete", count: 10, observed_duration_seconds: 31724,
  longest_duration_seconds: 8565, window_seconds: 86400, gap_seconds: 0, ...extra,
});
const calendar = (today = {}, month = {}) => ({
  today: period({ start: "2026-09-15T00:00:00+03:00", count: 2, observed_duration_seconds: 4500,
    longest_duration_seconds: 3000, average_duration_seconds: 2250, percentage: 35.6, ...today }),
  month: { ...period(month), daily: [] },
});

const alertRed = { alert: "on", threat: "air", types: "air,artillery", level: "red", reasons: ["Ракетна загроза", "Балістика"],
  coverage: "partial", areas: [{ region_name: "Фастівський район" }, { region_name: "Бучанський район" }, { region_name: "Обухівський район" }, { region_name: "Броварський район" }], started: iso(20) };

const scenarios = {
  quiet_full: [{}, { layout: "full" }, { episodes: quietEpisodes, summary: summary() }],
  quiet_status: [{}, { layout: "status" }, { episodes: quietEpisodes, summary: summary() }],
  quiet_compact: [{}, { layout: "compact" }, { episodes: quietEpisodes, summary: summary() }],
  quiet_full_no_stats: [{}, { layout: "full" }, null],
  quiet_full_no_week: [{}, { layout: "full" }, { episodes: [], summary: null }],
  quiet_full_gaps_old_journal: [{}, { layout: "full" }, { episodes: quietEpisodes, summary: summary({ has_gaps: true, coverage_start: iso(30 * 1440), count: 0 }) }],
  alert_red_full: [alertRed, { layout: "full" }, { episodes, summary: summary() }],
  alert_red_status: [alertRed, { layout: "status" }, { episodes, summary: summary() }],
  alert_red_compact: [alertRed, { layout: "compact" }, { episodes, summary: summary() }],
  alert_yellow_whole: [{ alert: "on", threat: "air", types: "air", level: "yellow", coverage: "whole", started: iso(95) }, { layout: "status" }, null],
  alert_unrecognized: [{ alert: "on", threat: "unrecognized", types: "unrecognized", level: "unrecognized", coverage: "unrecognized", started: "unknown" }, { layout: "status" }, null],
  alert_partial_two: [{ ...alertRed, areas: [{ region_name: "A" }, { region_name: "" }] }, { layout: "status" }, null],
  alert_long: [{ ...alertRed, started: iso(3 * 1440 + 125) }, { layout: "compact" }, null],
  stale: [{ stale: "on" }, { layout: "full" }, { episodes: quietEpisodes, summary: summary() }],
  alert_stale: [{ ...alertRed, stale: "on" }, { layout: "status" }, null],
  no_data: [{ alert: "unavailable" }, { layout: "status" }, null],
  no_hub: [{ withHub: false }, { layout: "status" }, null],
  english_full: [{ language: "en" }, { layout: "full", language: "en" }, { episodes: quietEpisodes, summary: summary() }],
  english_alert: [alertRed, { layout: "full", language: "en" }, { episodes, summary: summary({ count: 1 }) }],
  forced_uk_on_en: [{ language: "en" }, { layout: "compact", language: "uk", name: "Дім <b>" }, { episodes: quietEpisodes, summary: summary() }],
  plural_forms: [{}, { layout: "full" }, { episodes: quietEpisodes, summary: summary({ count: 22 }) }],
  alert_three_areas: [{ ...alertRed, areas: alertRed.areas.slice(0, 3) }, { layout: "status" }, null],
  alert_two_days: [{ ...alertRed, started: iso(2 * 1440 + 61) }, { layout: "compact" }, null],
  alert_one_day: [{ ...alertRed, started: iso(1440 + 61) }, { layout: "compact" }, null],
  big_share: [{}, { layout: "full" }, { episodes: [{ observed_started_at: iso(900), observed_cleared_at: iso(100), maximum_air_level: "red", had_gap: false }], summary: summary({ observed_duration_seconds: 200000 }) }],
  share_capped: [{}, { layout: "full" }, { episodes: quietEpisodes, summary: summary({ observed_duration_seconds: 9000000 }) }],
  sections_reordered: [alertRed, { sections: ["stats", "status"] }, { episodes, summary: summary() }],
  sections_details_only: [alertRed, { sections: ["details"], hide: ["details.coverage", "details.reason"] }, null],
  sections_status_no_timer: [alertRed, { sections: ["status"], hide: ["status.timer"] }, null],
  sections_week_only: [{}, { sections: ["status", "stats"], hide: ["stats.day"] }, { episodes: quietEpisodes, summary: summary() }],
};
Object.assign(scenarios, {
  calendar_full: [{}, { layout: "full" }, { episodes: quietEpisodes, summary: summary({ calendar: calendar(), rolling_24h: rolling(), rolling_7d: rolling({ percentage: null, quality: "gaps", coverage_complete: false, count: 47, observed_duration_seconds: 165413, longest_duration_seconds: 18485, window_seconds: 604800, gap_seconds: 55 }) }) }],
  calendar_english: [{ language: "en" }, { layout: "full", language: "en" }, { episodes: quietEpisodes, summary: summary({ calendar: calendar(), rolling_24h: rolling(), rolling_7d: rolling({ percentage: null, quality: "gaps", coverage_complete: false, count: 47, observed_duration_seconds: 165413, longest_duration_seconds: 18485, window_seconds: 604800, gap_seconds: 55 }) }) }],
  calendar_quiet: [{}, { layout: "full" }, { episodes: quietEpisodes, summary: summary({ calendar: calendar(
    { count: 0, observed_duration_seconds: 0, longest_duration_seconds: 0, average_duration_seconds: null, percentage: 0 },
    { count: 0, observed_duration_seconds: 0, longest_duration_seconds: 0, average_duration_seconds: null, percentage: 0 }) }) }],
  calendar_incomplete_month: [{}, { layout: "full" }, { episodes: quietEpisodes, summary: summary({ calendar: calendar({}, { quality: "incomplete", coverage_complete: false }) }) }],
  calendar_gaps_month: [{}, { layout: "full" }, { episodes: quietEpisodes, summary: summary({ calendar: calendar({}, { quality: "gaps", coverage_complete: false, gap_seconds: 99 }) }) }],
  calendar_no_details: [{}, { sections: ["stats"], hide: ["stats.bar", "stats.longest", "stats.average", "stats.lamp"] }, { episodes: quietEpisodes, summary: summary({ calendar: calendar(), rolling_24h: rolling() }) }],
  calendar_no_percent: [{}, { sections: ["stats"], hide: ["stats.day", "stats.week", "stats.today"] }, { episodes: quietEpisodes, summary: summary({ calendar: calendar({}, { percentage: null, quality: "incomplete", coverage_complete: false }) }) }],
  calendar_big_gaps_month: [{}, { layout: "full" }, { episodes: quietEpisodes, summary: summary({ calendar: calendar({}, { quality: "gaps", coverage_complete: false, gap_seconds: 40000 }) }) }],
  calendar_stale_week: [{}, { layout: "full" }, { episodes: quietEpisodes, summary: summary({ rolling_24h: rolling(), rolling_7d: rolling({ percentage: null, quality: "stale", coverage_complete: false, window_seconds: 604800, gap_seconds: 600 }), calendar: calendar() }) }],
  records_dropped: [{}, { sections: ["status", "records"] }, { episodes: quietEpisodes, summary: summary({ calendar: calendar() }) }],
  calendar_today_gaps: [{}, { sections: ["stats"], hide: ["stats.day", "stats.week", "stats.month"] }, { episodes: quietEpisodes, summary: summary({ calendar: calendar({ quality: "incomplete", coverage_complete: false }) }) }],
  table_share_only: [{}, { sections: ["stats"], hide: ["stats.total", "stats.count", "stats.longest", "stats.average"] }, { episodes: quietEpisodes, summary: summary({ calendar: calendar(), rolling_24h: rolling() }) }],
  calendar_today_only: [{}, { sections: ["stats"], hide: ["stats.day", "stats.week", "stats.month"] }, { episodes: quietEpisodes, summary: summary({ calendar: calendar(), rolling_24h: rolling(), rolling_7d: rolling({ percentage: null, quality: "gaps", coverage_complete: false, count: 47, observed_duration_seconds: 165413, longest_duration_seconds: 18485, window_seconds: 604800, gap_seconds: 55 }) }) }],
  calendar_all_periods_hidden: [{}, { sections: ["stats"], hide: ["stats.today", "stats.day", "stats.week", "stats.month"] }, { episodes: quietEpisodes, summary: summary({ calendar: calendar(), rolling_24h: rolling() }) }],
  calendar_hidden: [{}, { sections: ["stats"], hide: ["stats.today"] }, { episodes: quietEpisodes, summary: summary({ calendar: calendar(), rolling_24h: rolling(), rolling_7d: rolling({ percentage: null, quality: "gaps", coverage_complete: false, count: 47, observed_duration_seconds: 165413, longest_duration_seconds: 18485, window_seconds: 604800, gap_seconds: 55 }) }) }],
});
for (const n of [1, 2, 4, 5, 11, 12, 14, 15, 21, 25, 111]) {
  scenarios[`plural_${n}`] = [{}, { layout: "full" }, { episodes: quietEpisodes, summary: summary({ count: n }) }];
  scenarios[`plural_en_${n}`] = [{ language: "en" }, { layout: "full", language: "en" }, { episodes: quietEpisodes, summary: summary({ count: n }) }];
}

// Another region next to 31, for the several-regions list.
function addRegion(hs, { rid, name, alert = "off", threat = "none", types = "", level = "none", started = "unknown",
  cleared = "unknown", pct = undefined }) {
  const add = (id, key, state, attributes = {}) => {
    hs.states[id] = { state, attributes: { region_id: rid, ...attributes }, last_updated: "a" };
    hs.entities[id] = reg(key);
  };
  add(`binary_sensor.uap_${rid}_alert`, "alert", alert);
  add(`sensor.uap_${rid}_threat`, "threat", threat, { region_name: name, active_threat_types: types });
  add(`sensor.uap_${rid}_air_alert_level`, "air_alert_level", level);
  add(`sensor.uap_${rid}_alert_started`, "alert_started", started);
  add(`sensor.uap_${rid}_alert_cleared`, "alert_cleared", cleared);
  if (pct !== undefined) add(`sensor.uap_${rid}_alert_percentage_24h`, "alert_percentage_24h", pct, { coverage_complete: true });
  return hs;
}
const LIST = { entities: ["binary_sensor.uap_31_alert", "binary_sensor.uap_692_alert", "binary_sensor.uap_695_alert"] };
const listRegions = (hs) => {
  addRegion(hs, { rid: "692", name: "Гатненська громада", cleared: iso(135), pct: "71.04" });
  addRegion(hs, { rid: "695", name: "Кожанська громада", alert: "on", threat: "air", types: "air", level: "yellow", started: iso(612), pct: "unknown" });
  addRegion(hs, { rid: "700", name: "Гатненська територіальна громада", alert: "on", threat: "artillery", types: "artillery,air", level: "yellow", started: iso(5) });
  hs.states["sensor.uap_31_alert_percentage_24h"] = { state: "58.4", attributes: { region_id: "31" }, last_updated: "a" };
  hs.entities["sensor.uap_31_alert_percentage_24h"] = reg("alert_percentage_24h");
  return hs;
};
const listScenarios = {
  list_mixed: [alertRed, LIST],
  list_named: [alertRed, { ...LIST, name: "Мої регіони" }],
  list_stale: [{ ...alertRed, stale: "on" }, LIST],
  list_one: [alertRed, { entities: ["binary_sensor.uap_31_alert"] }],
  list_english: [{ ...alertRed, language: "en" }, { ...LIST, language: "en" }],
  list_missing: [alertRed, { entities: ["binary_sensor.uap_31_alert", "binary_sensor.uap_999_alert"] }],
  list_long_name: [{}, { entities: ["binary_sensor.uap_31_alert", "binary_sensor.uap_700_alert"] }],
};
// The country-wide MiG-31K status, in the single card and the list.
const withMig = (hs, state, attributes = {}) => {
  hs.states["sensor.uap_mig_status"] = { state, attributes, last_updated: "a" };
  hs.entities["sensor.uap_mig_status"] = reg("mig_status");
  return hs;
};
const migTakeoff = { airfield: "savasleika", since: iso(25) };
const migScenarios = {
  mig_takeoff: [{}, { layout: "status" }, "takeoff", migTakeoff],
  mig_launch: [{}, { layout: "status" }, "launch", { airfield: "mozdok", since: iso(25) }],
  mig_unknown_field: [{}, { layout: "status" }, "takeoff", { airfield: "unknown", since: "" }],
  mig_none: [{}, { layout: "status" }, "none", {}],
  mig_no_data: [{}, { layout: "status" }, "unknown", {}],
  mig_hidden: [{}, { layout: "status", hide: ["status.mig"] }, "takeoff", migTakeoff],
  mig_english: [{ language: "en" }, { layout: "status", language: "en" }, "launch", migTakeoff],
  mig_no_status_section: [alertRed, { sections: ["details"] }, "takeoff", migTakeoff],
  mig_list: [{}, LIST, "takeoff", migTakeoff],
  mig_list_hidden: [{}, { ...LIST, hide: ["status.mig"] }, "takeoff", migTakeoff],
};
// A month of daily totals: September 2026 up to the 15th.
const daily = Array.from({ length: 15 }, (_, i) => ({
  date: `2026-09-${String(i + 1).padStart(2, "0")}`, count: [0, 3600, 43200, 7200, 86400, 600][i % 6] ? (i % 3) + 1 : 0, observed_duration_seconds: [0, 3600, 43200, 7200, 86400, 600][i % 6],
}));
const monthStats = (extra = {}) => ({ episodes: quietEpisodes, summary: summary({ calendar: { ...calendar(), month: { ...calendar().month, daily } }, rolling_24h: rolling(), ...extra }) });
Object.assign(scenarios, {
  month_chart: [{}, { sections: ["stats"] }, monthStats()],
  month_chart_hidden: [{}, { sections: ["stats"], hide: ["stats.chart"] }, monthStats()],
  month_chart_english: [{ language: "en" }, { sections: ["stats"], language: "en" }, monthStats()],
  month_chart_no_daily: [{}, { sections: ["stats"] }, { episodes: quietEpisodes, summary: summary({ calendar: calendar(), rolling_24h: rolling() }) }],
  month_chart_quiet: [{}, { sections: ["stats"] }, { episodes: quietEpisodes, summary: summary({ calendar: { ...calendar(), month: { ...calendar().month, daily: daily.map((d) => ({ ...d, count: 0, observed_duration_seconds: 0 })) } } }) }],
});

const out = {};
for (const [name, [h, config]] of Object.entries(listScenarios)) {
  const card = new Card();
  Object.defineProperty(card, "isConnected", { value: false });
  card.setConfig(config);
  card.hass = listRegions(hass(h));
  card._render();
  out[name] = card.shadowRoot.innerHTML.split("</style>").pop().replace(/\s+/g, " ").trim();
  out[`${name}_size`] = card.getCardSize();
}
for (const [name, [h, config, state, attributes]] of Object.entries(migScenarios)) {
  const card = new Card();
  Object.defineProperty(card, "isConnected", { value: false });
  card.setConfig(config);
  card.hass = withMig(config.entities ? listRegions(hass(h)) : hass(h), state, attributes);
  card._render();
  out[name] = card.shadowRoot.innerHTML.split("</style>").pop().replace(/\s+/g, " ").trim();
}
out.list_stub_editor_round_trip = (() => { const c = new Card(); c.setConfig(LIST); return c._config.entities; })();
for (const [name, [h, config, stats]] of Object.entries(scenarios)) {
  const card = new Card();
  Object.defineProperty(card, "isConnected", { value: false });
  card.setConfig(config);
  const hs = hass(h);
  card.hass = hs;
  if (stats) card._stats = { rid: "31", trigger: "x", fetched: NOW, ...stats };
  card._render();
  out[name] = card.shadowRoot.innerHTML.split("</style>").pop().replace(/\s+/g, " ").trim();
}
const empty = new Card();
Object.defineProperty(empty, "isConnected", { value: false });
empty.setConfig({});
empty.hass = { states: {}, entities: {}, locale: { language: "uk" } };
out.not_found = empty.shadowRoot.innerHTML.split("</style>").pop().replace(/\s+/g, " ").trim();
out.card_size = ["full", "status", "compact", "bogus"].map((layout) => { const c = new Card(); c.setConfig({ layout }); return [c._config.sections.join(","), c._config.hide.join(","), c.getCardSize()]; });
out.bad_section = (() => { try { new Card().setConfig({ sections: ["status", "radar"] }); return "accepted"; } catch (e) { return String(e.message); } })();
out.stub = Card.getStubConfig(hass({}));
console.log(JSON.stringify(out, null, 1));
