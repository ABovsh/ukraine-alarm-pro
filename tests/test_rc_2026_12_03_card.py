"""Rolling coverage, selective journal requests and dashboard card regressions."""

import json
from datetime import timedelta
from pathlib import Path
from unittest.mock import Mock

import pytest
import yaml
from test_alert_history import T0, _hist
from test_calendar_stats import _episode
from test_card_browser import _add_region
from test_card_browser import page as browser_page_fixture
from test_card_next_release import _card
from test_entities import _setup
from test_typical_and_small_gaps import _alerts

from custom_components.ukraine_alarm_pro.const import DOMAIN

page = browser_page_fixture


@pytest.mark.parametrize(("start", "end", "covered_hours"), [
    (-168, 0, (22, 166)), (-8, -3, (4, 4)), (-10, -8, (2, 2)),
], ids=["inside", "partial", "outside"])
async def test_rolling_covered_share(page, start, end, covered_hours):
    history, clock = _hist(now=T0 - timedelta(days=10))
    await history.async_load()
    hour = timedelta(hours=1)
    history.confirm(["31"], clock["now"])
    clock["now"] = T0
    _episode(history, T0 + start * hour, T0 + end * hour)
    history.confirm(["31"], T0 - 4 * hour)
    history.mark_gap(["31"])
    history.confirm(["31"], T0 - 2 * hour)
    results = [history.rolling("31", days * 86400) for days in (1, 7)]
    expected = [round(100 * n / (24 * d - 2), 1) for n, d in zip(covered_hours, (1, 7), strict=True)]
    assert all(result["percentage"] is None for result in results)
    html = await page.evaluate("""([day, week]) => {
      const h = makeHass();
      for (const id of Object.keys(h.states).filter(id => id.includes('percentage'))) delete h.states[id];
      const card = makeCard(h);
      return card._statsHtml(I18N.en, {summary: {rolling_24h: day, rolling_7d: week}});
    }""", results)
    for pct in expected:
        assert f">{pct:.1f}%" in html
    assert html.count('class="lamp warn"') == 2
    assert [r["covered_percentage"] for r in results] == expected


async def test_double_tap_requires_same_entity(page):
    await page.evaluate("window.hass = makeHass()")
    await page.evaluate(_add_region("692", "Region B"))
    await page.evaluate(_card("""{entities: ['binary_sensor.uap_31_alert', 'binary_sensor.uap_692_alert'],
      tap_action: {action:'more-info'}, double_tap_action: {action:'toggle'}}"""))
    await page.evaluate("window.rows = c.shadowRoot.querySelectorAll('.lrow'); rows[0].click(); rows[1].click()")
    await page.clock.run_for(300)
    await page.evaluate("rows[0].click(); rows[0].click()")
    await page.clock.run_for(300)
    assert await page.evaluate("events.map(([,e]) => [e.action, e.config.entity])") == [
        ["tap", "binary_sensor.uap_31_alert"], ["tap", "binary_sensor.uap_692_alert"],
        ["double_tap", "binary_sensor.uap_31_alert"],
    ]


@pytest.mark.parametrize(("language", "complete", "partial", "empty"), [
    ("en", "no alerts", "No alerts during observed time", "No data yet"),
    ("uk", "без тривог", "За час спостереження тривог не було", "Даних ще немає"),
])
async def test_quiet_month_caption(page, language, complete, partial, empty):
    captions = await page.evaluate("""(language) => {
      const card = makeCard(makeHass());
      return [[['complete'],0], [['before_start','gaps'],0], [['before_start'],null], [['gaps'],null]]
        .map(([qualities,percentage]) => {
          const daily = qualities.map((quality,i) => ({date:'2026-10-0'+(i+1), quality, observed_duration_seconds:0}));
          const el = document.createElement('div');
          el.innerHTML = card._monthChartHtml(I18N[language], {daily, percentage}, '10');
          return el.querySelector('.mhint').textContent;
        });
    }""", language)
    assert captions == [complete, partial, empty, empty]


@pytest.mark.parametrize("listed", [False, True], ids=["single", "list"])
async def test_missing_companion_lookup_cost(page, listed):
    result = await page.evaluate("""listed => {
      const h = makeHass(), id = 'sensor.uap_31_alert_started', late = h.states[id];
      delete h.states[id];
      let scans = 0;
      const counted = obj => new Proxy(obj, {ownKeys(target) { scans++; return Reflect.ownKeys(target); }});
      h.entities = counted(h.entities);
      h.states = counted(h.states);
      const c = document.createElement('ukraine-alarm-pro-card');
      c.setConfig(listed ? {entities:['binary_sensor.uap_31_alert','binary_sensor.second']} : {});
      c.hass = h;
      const row = () => listed ? c._list()[0] : c._entities();
      const initial = scans;
      for (let i=0; i<1000; i++) { h.states['sensor.other'] = {state:String(i)}; row(); }
      const repeat = scans-initial;
      h.states[id] = late;
      const found = row().started;
      h.entities = {...h.entities, 'sensor.renamed':h.entities[id]};
      delete h.entities[id];
      h.states['sensor.renamed'] = late;
      delete h.states[id];
      return [repeat,found,row().started];
    }""", listed)
    assert result == [0, "sensor.uap_31_alert_started", "sensor.renamed"]


@pytest.mark.parametrize("selector", ["typical", "timeline"])
async def test_summary_selector_skips_unused_work(hass, enable_custom_integrations, monkeypatch, selector):
    entry, _ = await _setup(hass)
    coordinator = entry.runtime_data
    history, _ = await _alerts([30] * 10)
    monkeypatch.setattr(coordinator, "history", history)
    for seconds in (86400, 604800):
        coordinator.percentages["31", seconds] = dict(history.rolling("31", seconds), calculated_at=T0.isoformat())

    async def summary(**fields):
        return await hass.services.async_call(DOMAIN, "get_summary", {"region_id": "31", **fields},
                                              blocking=True, return_response=True)

    full = await summary()
    # "typical" also names the open episode, whose start the card counts from.
    for name in ("calendar", "rolling", "summary", *(["history"] if selector == "timeline" else [])):
        monkeypatch.setattr(history, name, Mock(side_effect=AssertionError(name)))
    keys = ["typical", "last_episode"] if selector == "typical" else ["rolling_24h", "rolling_calculated_at"]
    assert await summary(selector=selector) == {key: full[key] for key in keys}
    assert all("covered_percentage" in full[key] for key in ("rolling_24h", "rolling_7d"))


async def test_cards_share_only_matching_selectors(page):
    await page.evaluate("""window.IntersectionObserver = undefined;
      window.hass = makeHass(); hass.states['binary_sensor.uap_31_alert'].state = 'on';""")
    for sections in ("['status']", "['timeline']", "['stats']", "['timeline']", "['status']"):
        await page.evaluate(_card(f"{{sections:{sections}}}"))
    await page.clock.run_for(200)
    assert await page.evaluate("calls.map(c => c.service_data.selector || 'full').sort()") == ["full", "timeline", "typical"]


@pytest.mark.parametrize(("language", "caption"), [("uk", "Статистика недоступна"), ("en", "Statistics unavailable")])
async def test_failed_stats_caption_and_retry(page, language, caption):
    await page.evaluate("""window.IntersectionObserver = undefined;
      window.hass = makeHass(); window.fail = true; window.attempts = 0;
      const service = hass.callWS;
      hass.callWS = async req => {
        if (req.type === 'ukraine_alarm_pro/journal') return service(req);
        attempts++;
        if (fail) throw Error();
        return service(req);
      };
      void 0;""")
    await page.evaluate(_card(f"{{sections:['stats'], language:'{language}'}}"))
    await page.clock.run_for(200)
    for attempt in (1, 3):
        assert await page.evaluate("c.shadowRoot.querySelector('.sec.stats')?.textContent.trim()") == caption
        await page.evaluate("window.fail = false")
        await page.clock.fast_forward(110000)
        assert await page.evaluate("attempts") == attempt
        await page.clock.fast_forward(15000)
        await page.evaluate("c.hass = hass")
        assert await page.evaluate("!!c.shadowRoot.querySelector('.stats .tbl')") is True
        if attempt == 1:
            await page.evaluate("""fail=true; hass.states['event.uap_31_event'].state='new'; c.hass=hass;""")


def test_selector_action_metadata():
    component = Path(__file__).parents[1] / "custom_components/ukraine_alarm_pro"
    fields = yaml.safe_load((component / "services.yaml").read_text())["get_summary"]["fields"]
    assert fields["selector"]["selector"]["select"]["options"] == ["typical", "timeline"]
    translation = fields["selector"]["selector"]["select"]["translation_key"]
    for path in [component / "strings.json", *(component / "translations").glob("*.json")]:
        strings = json.loads(path.read_text())
        assert set(strings["selector"][translation]["options"]) == {"typical", "timeline"}
        label = strings["services"]["get_summary"]["fields"]["selector"]
        assert label["name"]
        assert label["description"]


async def test_auto_discovery_waits_for_registry(page):
    await page.evaluate("""window.hass = makeHass(); window.registry = hass.entities;
      delete hass.entities;
      window.c = document.createElement('ukraine-alarm-pro-card');
      c.setConfig({}); c.hass = hass;""")
    assert await page.evaluate("c._entities()") is None
    await page.evaluate("hass.entities = registry; c.hass = hass")
    assert await page.evaluate("c._entities().alert") == "binary_sensor.uap_31_alert"


@pytest.mark.parametrize("listed", [False, True], ids=["single", "list"])
async def test_renamed_country_chip_opens_new_entity(page, listed):
    await page.evaluate("""window.hass = makeHass();
      hass.entities['sensor.original'] = {platform:'ukraine_alarm_pro', translation_key:'ballistics'};
      hass.states['sensor.original'] = {state:'active', attributes:{}, last_updated:'a'};""")
    config = "{entities:['binary_sensor.uap_31_alert','binary_sensor.second']}" if listed else "{sections:['status']}"
    await page.evaluate(_card(config))
    await page.evaluate("""hass.entities = {...hass.entities, 'sensor.renamed':hass.entities['sensor.original']};
      hass.states['sensor.renamed'] = hass.states['sensor.original'];
      delete hass.entities['sensor.original'];
      delete hass.states['sensor.original'];
      c.hass = {...hass};
      c.shadowRoot.querySelector('.ct.ballistics').click();""")
    assert await page.evaluate("events.at(-1)[1].entityId") == "sensor.renamed"


async def test_selector_falls_back_to_full_summary_on_older_backend(page):
    """Card JS is served at once after an update; the old Python schema rejects `selector`."""
    await page.evaluate("""window.IntersectionObserver = undefined;
      window.hass = makeHass(); hass.states['binary_sensor.uap_31_alert'].state = 'on';
      const service = hass.callWS;
      hass.callWS = async req => {
        if (req.service_data?.selector) throw {code: 'invalid_format', message: "extra keys not allowed @ data['selector']"};
        return service(req);
      };
      void 0;""")
    await page.evaluate(_card("{sections:['status']}"))
    await page.clock.run_for(200)
    assert await page.evaluate("calls.map(c => c.service_data.selector || 'full')") == ["full"]
    assert await page.evaluate("!!c._stats?.summary && !c._statsFailed") is True


async def test_direct_journal_shares_connection_and_renegotiates_after_reconnect(page):
    await page.evaluate("""window.IntersectionObserver = undefined;
      window.hass = makeHass();
      hass.connection = new EventTarget();
      window.directCalls = [];
      const service = hass.callWS;
      hass.callWS = async req => {
        if (req.type !== 'ukraine_alarm_pro/journal') return service(req);
        directCalls.push(req.section);
        if (hass.connection.old) throw {code: 'unknown_command'};
        return {rolling_24h: {quality: 'stale'}, last_episode: []};
      };
      window.cards = [];
      window.mountJournal = (h, sections, extras={}) => {
        const card = document.createElement('ukraine-alarm-pro-card');
        card.setConfig({sections, ...extras});
        cards.push(card);
        card.hass = h;
        document.body.appendChild(card);
      };
      mountJournal(hass, ['stats']);
      mountJournal(hass, ['stats']);""")
    await page.wait_for_function("cards.slice(0, 2).every(c => c._stats?.summary?.rolling_24h?.quality === 'stale')")
    await page.evaluate("""window.other = {...hass, connection: new EventTarget()};
      mountJournal(other, ['stats']);
      Object.defineProperty(document, 'visibilityState', {configurable:true,value:'hidden'});
      mountJournal(hass, ['timeline']);
      mountJournal(hass, ['stats'], {entities:['binary_sensor.uap_31_alert', 'binary_sensor.second']});
      """)
    await page.wait_for_function("cards[2]._stats")
    assert await page.evaluate("directCalls") == ["full", "full"]
    assert await page.evaluate("calls") == []
    await page.evaluate("""document.querySelectorAll('ukraine-alarm-pro-card')[3].remove();
      Object.defineProperty(document, 'visibilityState', {configurable:true,value:'visible'});
      hass.connection.old = true;
      hass.connection.dispatchEvent(new Event('ready'));
      cards[0].hass = hass;
      cards[1].hass = hass;
      mountJournal(hass, ['timeline']);
      """)
    await page.wait_for_function("cards[0]._stats?.summary?.calendar && cards[5]._stats")
    assert await page.evaluate("directCalls") == ["full", "full", "full"]
    assert await page.evaluate("calls.map(c => c.service_data.selector || 'full').sort()") == ["full", "timeline"]
    assert await page.evaluate("cards[4]._stats == null") is True


@pytest.mark.parametrize("direct_supported", [True, False], ids=["direct-denied", "legacy-denied"])
async def test_journal_permission_error_never_retries_another_route(page, direct_supported):
    await page.evaluate("""supported => {
      window.IntersectionObserver = undefined;
      window.hass = makeHass();
      window.attempts = [];
      hass.callWS = async req => {
        attempts.push([req.type, req.section || req.service_data.selector || 'full']);
        if (req.type === 'ukraine_alarm_pro/journal' && !supported) throw {code: 'unknown_command'};
        throw {code: 'unauthorized', message: 'Unauthorized'};
      };
    }""", direct_supported)
    await page.evaluate(_card("{sections:['timeline']}"))
    await page.wait_for_function("c._statsFailed")
    expected = [["ukraine_alarm_pro/journal", "timeline"]]
    if not direct_supported:
        expected.append(["call_service", "timeline"])
    assert await page.evaluate("attempts") == expected
