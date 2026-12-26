"""The card's optional country map section."""

import pytest
from test_card_browser import page as browser_page_fixture
from test_card_next_release import _card

page = browser_page_fixture

SUBSCRIBE = """
window.subs = []; window.unsubs = 0;
connection.subscribeMessage = (cb, msg) => {
  // The alerts-nearby line has its own subscription and its own tests.
  if (!msg.type.endsWith('/map/subscribe')) return Promise.resolve(() => {});
  subs.push({cb, msg});
  return window.subscribeFails ? Promise.reject(window.subscribeFails) : Promise.resolve(() => { unsubs += 1; });
};
// Fill the rest of the country with explicit quiet records for focused examples.
window.pushMap = (sample, own = "31", available = true, incomplete = undefined) => {
  const rest = Object.keys({...MAP_OBLASTS, ...MAP_CITIES}).filter(id => !sample.some(t => t.id === id));
  const tiles = sample.concat(rest.map(id => ({id, name:id, level:'none', coverage:'none'})));
  subs.at(-1).cb({tiles, own, available, incomplete});
};
undefined;
"""
TILES = """[
  {id: "14", name: "Київська область", level: "red", coverage: "whole"},
  {id: "22", name: "Харківська область", level: "yellow", coverage: "partial"},
  {id: "27", name: "Львівська область", level: "none", coverage: "none"},
  {id: "28", name: "Донецька область", level: "alert", coverage: "whole"},
  {id: "31", name: "м. Київ", level: "none", coverage: "none"},
]"""


async def _map_card(page, config="{ sections: ['status', 'map'] }"):
    await page.evaluate("window.hass = makeHass()")
    await page.evaluate(SUBSCRIBE)
    await page.evaluate(_card(config))
    await page.clock.run_for(50)


async def test_map_is_off_unless_picked(page):
    await _map_card(page, "{}")
    assert await page.evaluate("subs.length") == 0
    assert await page.evaluate("c.shadowRoot.querySelector('.sec.map')") is None
    stub = await page.evaluate("customElements.get('ukraine-alarm-pro-card').getStubConfig(makeHass())")
    assert "map" not in stub["sections"]


REGIONS = """[...c.shadowRoot.querySelectorAll('.sec.map svg g:not(.city)')].filter(g =>
  !/^\\d+ ·/.test(g.querySelector('title').textContent)).map((g) => [
  g.querySelector('text').textContent, g.getAttribute('class'), g.querySelector('path').classList.contains('own')])"""
CITY = """(() => { const g = c.shadowRoot.querySelector('.sec.map svg g.city');
  return g && [g.getAttribute('class'), Boolean(g.querySelector('.capital.own')), g.querySelector('title').textContent]; })()"""


async def test_every_name_on_the_map_looks_the_same(page):
    """The colour of an oblast tells its alert; a name that changes colour too would seem to mean something."""
    await _map_card(page)
    await page.evaluate(f"""(() => {{
      const zhytomyr = Object.keys(MAP_DISTRICTS['10']).map((id, i) =>
        ({{id, name: id, level: i ? 'yellow' : 'none', coverage: i ? 'whole' : 'none'}}));
      pushMap({TILES}.concat([
        {{id: '10', name: 'Житомирська область', level: 'yellow', coverage: 'partial', districts: zhytomyr}},
        {{id: '21', name: 'Сумська область', level: 'yellow', coverage: 'whole'}}]));
    }})()""")
    await page.clock.run_for(50)
    looks = await page.evaluate("""[...c.shadowRoot.querySelectorAll('.geography text')].map((text) => {
      const s = getComputedStyle(text);
      return [text.parentElement.getAttribute('class'), s.fill, s.stroke, s.strokeWidth].join(' | '); })""")
    assert {"yellow", "yellow split", "yellow part", "red", "alert", "none"} <= {look.split(" | ")[0] for look in looks}
    assert len({look.split(" | ", 1)[1] for look in looks}) == 1


async def test_map_subscribes_once_with_the_card_region_and_draws_the_regions(page):
    await _map_card(page)
    assert await page.evaluate("subs.map((s) => s.msg)") == [
        {"type": "ukraine_alarm_pro/map/subscribe", "region_id": "31"},
    ]
    await page.evaluate(f"pushMap({TILES})")
    # Real outlines; the own region is painted last.
    # The card's region is Kyiv city, so the city marker, not the oblast, is outlined.
    assert await page.evaluate(REGIONS) == [
        ["Kyi", "red", False],
        ["Khar", "yellow part", False],
        ["Lviv", "none", False],
        ["Don", "alert", False],
    ]
    # The city keeps its own state: quiet inside an oblast under alert, drawn over it.
    assert await page.evaluate(CITY) == ["city none", True, "Kyiv city · Quiet · My region"]
    assert await page.evaluate("c.shadowRoot.querySelector('.sec.map svg').lastElementChild.classList.contains('city')")
    assert await page.evaluate("c.shadowRoot.querySelectorAll('.sec.map svg path').length") == 25
    # Every other change of state redraws, but never subscribes again.
    await page.evaluate("hass = {...hass}; c.hass = hass")
    assert await page.evaluate("subs.length") == 1
    summary = await page.evaluate("c.shadowRoot.querySelector('.sec.map .summary').textContent")
    assert "Alerts in 3 of 29 regions" in summary
    legend = await page.evaluate("c.shadowRoot.querySelector('.sec.map .legend').textContent")
    assert "Red1" in legend.replace(" ", "")
    assert "Yellow1" in legend.replace(" ", "")
    assert "Unrated1" in legend.replace(" ", "")
    title = await page.evaluate("c.shadowRoot.querySelector('g.part path title').textContent")
    assert title == "Харківська область · Yellow · part of the region"


async def test_an_oblast_own_region_outlines_the_oblast(page):
    await _map_card(page)
    await page.evaluate(f"pushMap({TILES}, '22')")
    assert await page.evaluate(REGIONS) == [
        ["Kyi", "red", False],
        ["Lviv", "none", False],
        ["Don", "alert", False],
        ["Khar", "yellow part", True],
    ]
    assert await page.evaluate(CITY) == ["city none", False, "Kyiv city · Quiet"]


async def test_kyiv_city_under_alert_inside_a_quiet_oblast(page):
    await _map_card(page)
    await page.evaluate("""pushMap([{id: "14", name: "Київська область", level: "none", coverage: "none"},
      {id: "31", name: "м. Київ", level: "red", coverage: "whole"}], '14')""")
    assert await page.evaluate(REGIONS) == [["Kyi", "none", True]]
    assert await page.evaluate(CITY) == ["city red", False, "Kyiv city · Red"]
    summary = await page.evaluate("c.shadowRoot.querySelector('.sec.map .summary').textContent")
    assert "Alerts in 1 of 29 regions" in summary


async def test_ukrainian_labels_and_a_quiet_country(page):
    await _map_card(page, "{ sections: ['map'], language: 'uk' }")
    await page.evaluate("""pushMap([{id: "14", name: "Київська область", level: "none", coverage: "none"}])""")
    text = await page.evaluate("c.shadowRoot.querySelector('.sec.map').textContent")
    assert "Україна зараз" in text
    assert "Тривог немає" in text
    assert await page.evaluate("c.shadowRoot.querySelector('.sec.map svg text').textContent") == "Київ."


async def test_map_unsubscribes_when_removed_or_dropped(page):
    await _map_card(page)
    await page.evaluate("c.setConfig({ entity: 'binary_sensor.uap_31_alert', sections: ['status'] })")
    await page.clock.run_for(50)
    assert await page.evaluate("unsubs") == 1
    await page.evaluate("c.setConfig({ entity: 'binary_sensor.uap_31_alert', sections: ['map'] })")
    await page.clock.run_for(50)
    assert await page.evaluate("subs.length") == 2
    await page.evaluate("c.remove()")
    await page.clock.run_for(50)
    assert await page.evaluate("unsubs") == 2


async def test_older_integration_explains_the_missing_map(page):
    await page.evaluate("window.subscribeFails = {code: 'unknown_command', message: 'Unknown command.'}")
    await _map_card(page)
    note = await page.evaluate("c.shadowRoot.querySelector('.sec.map').textContent")
    assert "restart" in note.lower()
    await page.evaluate("hass = {...hass}; c.hass = hass")
    assert await page.evaluate("subs.length") == 1


async def test_stale_data_hides_the_map(page):
    await _map_card(page)
    await page.evaluate(f"pushMap({TILES})")
    await page.evaluate("""hass.states['binary_sensor.uap_data_stale'] = {...hass.states['binary_sensor.uap_data_stale'],
      state: 'on', last_updated: 'b'}; c.hass = {...hass}""")
    assert await page.evaluate("c.shadowRoot.querySelector('.sec.map').classList.contains('stale')")
    assert await page.evaluate("c.shadowRoot.querySelector('.sec.map svg')") is None


async def test_editor_offers_the_map_section(page):
    await page.evaluate("""window.ed = document.createElement('ukraine-alarm-pro-card-editor');
      ed.setConfig({ entity: 'binary_sensor.uap_31_alert' }); document.body.appendChild(ed);""")
    rows = await page.evaluate("[...ed.querySelectorAll('[data-toggle]')].map((el) => [el.dataset.toggle, el.checked])")
    assert ["map", False] in rows


QUIET = """[{id: "14", name: "Київська область", level: "none", coverage: "none"}]"""


@pytest.mark.parametrize(("language", "warning", "quiet", "active"), [
    ("uk", "Неповні дані мапи", "Тривог немає", "Тривога у 3 з 29 регіонів"),
    ("en", "Incomplete map data", "No alerts", "Alerts in 3 of 29 regions"),
])
async def test_unplaced_alert_shows_incomplete_summary(page, language, warning, quiet, active):
    await _map_card(page, f"{{ sections: ['map'], language: '{language}' }}")
    summary = "c.shadowRoot.querySelector('.sec.map .summary span').textContent"
    await page.evaluate(f"pushMap({QUIET})")
    assert await page.evaluate(summary) == quiet

    # All 29 tiles are present, but the server cannot place an active alert.
    await page.evaluate(f"pushMap({QUIET}, '14', true, true)")
    assert await page.evaluate(summary) == warning
    assert await page.evaluate("c.shadowRoot.querySelectorAll('.geography g').length") == 29
    await page.evaluate(f"pushMap({TILES}, '31', true, true)")
    assert await page.evaluate(summary) == warning
    assert await page.evaluate("c.shadowRoot.querySelectorAll('.geography g.red').length") == 1
    assert await page.evaluate("c.shadowRoot.querySelectorAll('.geography g.yellow.part').length") == 1

    await page.evaluate(f"pushMap({QUIET}, '14', false, true)")
    assert await page.evaluate(summary) == warning
    assert await page.evaluate("c.shadowRoot.querySelector('.sec.map svg')") is None

    # The flag disappears when all alerts can be placed.
    await page.evaluate(f"pushMap({TILES})")
    assert await page.evaluate(summary) == active
    await page.evaluate(f"pushMap({QUIET})")
    assert await page.evaluate(summary) == quiet


async def test_no_map_since_the_start_is_not_a_quiet_country(page):
    await _map_card(page, "{ sections: ['map'], language: 'uk' }")
    await page.evaluate(f"pushMap({QUIET}, '14', false)")
    text = await page.evaluate("c.shadowRoot.querySelector('.sec.map').textContent")
    assert "Тривог немає" not in text
    assert "Даних ще немає" in text


async def test_stale_or_missing_data_never_says_no_alerts(page):
    await _map_card(page, "{ sections: ['map'], language: 'uk' }")
    await page.evaluate(f"pushMap({QUIET})")
    await page.evaluate("""hass.states['binary_sensor.uap_data_stale'] = {...hass.states['binary_sensor.uap_data_stale'],
      state: 'on', last_updated: 'b'}; c.hass = {...hass}""")
    text = await page.evaluate("c.shadowRoot.querySelector('.sec.map').textContent")
    assert "Тривог немає" not in text
    assert "Немає свіжих даних" in text
    await page.evaluate("""hass.states['binary_sensor.uap_data_stale'] = {...hass.states['binary_sensor.uap_data_stale'],
      state: 'off', last_updated: 'c'};
      hass.states['binary_sensor.uap_31_alert'] = {...hass.states['binary_sensor.uap_31_alert'],
      state: 'unavailable', last_updated: 'c'}; c.hass = {...hass}""")
    assert await page.evaluate("c.shadowRoot.querySelector('.sec.map').classList.contains('stale')")
    assert await page.evaluate("c.shadowRoot.querySelector('.sec.map svg')") is None
    text = await page.evaluate("c.shadowRoot.querySelector('.sec.map').textContent")
    assert "Тривог немає" not in text


async def test_the_restart_note_retries_once_home_assistant_is_back(page):
    await page.evaluate("window.subscribeFails = {code: 'unknown_command', message: 'Unknown command.'}")
    await _map_card(page)
    # Home Assistant restarts with the new integration; the page is not reloaded.
    await page.evaluate("window.subscribeFails = null")
    await page.clock.run_for(130000)
    await page.evaluate("hass = {...hass}; c.hass = hass")
    await page.clock.run_for(50)
    assert await page.evaluate("subs.length") == 2
    await page.evaluate(f"pushMap({TILES})")
    assert await page.evaluate("c.shadowRoot.querySelectorAll('.sec.map svg g').length") == 29


async def test_independent_city_markers_above_their_oblasts(page):
    await _map_card(page)
    await page.evaluate(f"""pushMap([...{TILES},
      {{id:'12', level:'none', coverage:'none'}}, {{id:'17', level:'red', coverage:'whole'}},
      {{id:'564', name:'Запоріжжя', level:'red', coverage:'whole'}},
      {{id:'926', name:'Миколаїв', level:'none', coverage:'none'}},
      {{id:'1293', name:'Харків', level:'yellow', coverage:'whole'}}], '564')""")
    cities = await page.evaluate("""[...c.shadowRoot.querySelectorAll('g.city')].map(g =>
      [g.querySelector('title').textContent, g.getAttribute('class'), !!g.querySelector('.own')])""")
    assert cities == [
        ["Kyiv city · Quiet", "city none", False],
        ["Запоріжжя · Red · My region", "city red", True],
        ["Миколаїв · Quiet", "city none", False],
        ["Харків · Yellow", "city yellow", False],
    ]
    assert "6 of 29" in await page.evaluate("c.shadowRoot.querySelector('.summary').textContent")


async def test_mixed_levels_show_both_scopes_but_count_once(page):
    await _map_card(page)
    await page.evaluate("""pushMap([{id:'14', name:'Київська область', level:'red',
        coverage:'whole', whole_level:'yellow'}])""")
    assert "url(" in await page.evaluate("getComputedStyle(c.shadowRoot.querySelector('.oblast')).fill")
    text = await page.evaluate("c.shadowRoot.querySelector('.sec.map').innerText")
    assert "1 of 29" in text
    assert "Yellow · Red locally" in text


async def test_map_requires_explicit_availability(page):
    await _map_card(page)
    await page.evaluate("""window.complete = Object.keys({...MAP_OBLASTS,...MAP_CITIES}).map(id =>
      ({id, name:id, level:'none', coverage:'none'})); pushMap(complete)""")
    assert "No alerts" in await page.evaluate("c.shadowRoot.querySelector('.sec.map').innerText")
    for data in ["{tiles:complete}", "{tiles:complete,available:false}"]:
        await page.evaluate(f"subs.at(-1).cb({data})")
        assert await page.evaluate("!!c.shadowRoot.querySelector('.sec.map.stale')")
        assert not await page.evaluate("c.shadowRoot.querySelector('.sec.map svg')")
        assert "No alerts" not in await page.evaluate("c.shadowRoot.querySelector('.sec.map').textContent")


async def test_unknown_tile_is_ignored(page):
    await _map_card(page)
    await page.evaluate("pushMap([{id:'777', name:'Unknown', level:'red', coverage:'whole'}])")
    assert await page.evaluate("c.shadowRoot.querySelector('.sec.map .summary span').textContent") == "No alerts"
    await page.evaluate(f"pushMap([...{TILES}, {{id:'777', name:'Unknown', level:'red', coverage:'whole'}}])")
    assert await page.evaluate("c.shadowRoot.querySelector('.sec.map .summary span').textContent") == "Alerts in 3 of 29 regions"
    assert await page.evaluate("c.shadowRoot.querySelectorAll('.sec.map svg g').length") == 29
    assert await page.evaluate("c.shadowRoot.querySelector('.legend i.red + b').textContent") == "1"
    assert "Unknown" not in await page.evaluate("c.shadowRoot.querySelector('.sec.map').textContent")


@pytest.mark.parametrize(("rid", "damage"), [
    ("14", "missing"), ("31", "missing"), ("14", "level"), ("31", "coverage"),
    ("14", "quiet_coverage"), ("14", "whole_level"), ("14", "duplicate"), ("14", "name"),
])
async def test_missing_or_damaged_tile_is_neutral(page, rid, damage):
    await _map_card(page, "{ sections: ['map'], language: 'uk' }")
    await page.evaluate("""([id, damage]) => {
      const tiles = Object.keys({...MAP_OBLASTS, ...MAP_CITIES}).filter(rid => rid !== id)
        .map(rid => ({id: rid, name: rid, level:'none', coverage:'none'}));
      const tile = {id, name:id, level:'red', coverage:'whole'};
      if (damage === 'level') tiles.push({...tile, level:'future'});
      if (damage === 'coverage') tiles.push({...tile, coverage:'none'});
      if (damage === 'quiet_coverage') tiles.push({...tile, level:'none'});
      if (damage === 'whole_level') tiles.push({...tile, whole_level:'future'});
      if (damage === 'duplicate') tiles.push(tile, {...tile, level:'yellow'});
      if (damage === 'name') tiles.push({...tile, name:{toString:null}});
      window.incomplete = tiles;
      subs.at(-1).cb({tiles, own:id, available:true});
    }""", [rid, damage])
    assert await page.evaluate("c.shadowRoot.querySelector('.sec.map .summary span').textContent") == "Неповні дані мапи"
    assert await page.evaluate("c.shadowRoot.querySelectorAll('.sec.map svg g').length") == 29
    for level in ["red", "yellow"]:
        assert await page.evaluate(f"c.shadowRoot.querySelector('.legend i.{level} + b').textContent") == "0"

    # Valid alerts remain visible and counted, while the incomplete summary stays.
    await page.evaluate("""id => {
      Object.assign(incomplete.find(t => t.id === '22'), {level:'yellow', coverage:'partial'});
      Object.assign(incomplete.find(t => t.id === '28'), {level:'red', coverage:'whole'});
      subs.at(-1).cb({tiles:incomplete, own:id, available:true});
    }""", rid)
    assert await page.evaluate("c.shadowRoot.querySelector('.sec.map .summary span').textContent") == "Неповні дані мапи"
    assert await page.evaluate("c.shadowRoot.querySelectorAll('.sec.map svg g').length") == 29
    assert await page.evaluate("c.shadowRoot.querySelectorAll('.sec.map svg g.none').length") == 26
    neutral = await page.evaluate("""() => {
      const shape = c.shadowRoot.querySelector('.geography .own');
      return [shape.parentElement.getAttribute('class'), shape.querySelector('title').textContent,
        getComputedStyle(shape).fill];
    }""")
    assert neutral[0] == ("city" if rid == "31" else "")
    assert "Неповні дані мапи" in neutral[1]
    assert neutral[2] == await page.evaluate("getComputedStyle(c.shadowRoot.querySelector('.geography g.none path')).fill")
    assert await page.evaluate("c.shadowRoot.querySelectorAll('.geography g.yellow.part').length") == 1
    assert await page.evaluate("c.shadowRoot.querySelectorAll('.geography g.red').length") == 1
    for level in ["red", "yellow"]:
        assert await page.evaluate(f"c.shadowRoot.querySelector('.legend i.{level} + b').textContent") == "1"


async def test_empty_tile_payload_is_incomplete(page):
    await _map_card(page)
    await page.evaluate("subs.at(-1).cb({tiles:[],available:true})")
    assert await page.evaluate("c.shadowRoot.querySelector('.sec.map .summary span').textContent") == "Incomplete map data"
    assert await page.evaluate("c.shadowRoot.querySelectorAll('.sec.map svg g').length") == 29
    assert not await page.evaluate("c.shadowRoot.querySelector('.geography g:is(.none, .red, .yellow, .alert)')")


async def test_partial_coverage_uses_stripes_and_a_key(page):
    await _map_card(page)
    await page.evaluate(f"pushMap({TILES})")
    assert "url(" in await page.evaluate("getComputedStyle(c.shadowRoot.querySelector('.part path')).fill")
    assert "Partial" in await page.evaluate("c.shadowRoot.querySelector('.legend').innerText")
    await page.evaluate("pushMap([])")
    assert not await page.evaluate("c.shadowRoot.querySelector('.legend .part')")
    assert await page.evaluate("c.shadowRoot.querySelector('pattern')") is None


async def test_city_centres_stay_visible_on_each_background(page):
    await _map_card(page)
    for level in ["none", "yellow", "red"]:
        await page.evaluate("""level => pushMap(['31','14'].map(id => ({
          id, level, name:id, coverage:level==='none'?'none':'whole'
        })), '14')""", level)
        markers = await page.evaluate("""[...c.shadowRoot.querySelectorAll('g.city')].map(g => [
          g.querySelector('.capital').getBoundingClientRect().width,
          !!g.querySelector('.halo'), g.lastElementChild.classList.contains('capital')
        ])""")
        assert len(markers) == 4
        for width, halo, on_top in markers:
            assert width >= 9
            assert halo
            assert on_top


async def test_phone_labels_distinguish_the_oblast_and_fit_both_languages(page):
    await _map_card(page, "{sections:['map'], language:'uk'}")
    await page.evaluate("pushMap([])")
    for lang, label in [("uk", "Київ."), ("en", "Kyi")]:
        await page.evaluate("""lang => {
          c.setConfig({entity:'binary_sensor.uap_31_alert',sections:['map'],language:lang});
          c.hass = {...hass}; c._render();
        }""", lang)
        await page.clock.run_for(50)
        await page.evaluate("pushMap([])")
        assert await page.evaluate("c.shadowRoot.querySelector('text.kyiv').textContent") == label
        problems = await page.evaluate("""() => {
          const labels = [...c.shadowRoot.querySelectorAll('.geography text')];
          const boxes = [...labels, ...c.shadowRoot.querySelectorAll('.capital')].map(el => el.getBoundingClientRect());
          if (labels.length !== 25) return ["missing labels"];
          return labels.flatMap((el,i) => {
            const a = boxes[i];
            const bad = boxes.findIndex((b,j) => j>i &&
              a.right > b.left && a.left < b.right && a.bottom > b.top && a.top < b.bottom);
            if (bad >= 0 || Math.round(a.height) < 11) return [[el.textContent, a.height, labels[bad]?.textContent, bad]];
            return [];
          });
        }""")
        assert not problems, (lang, problems)


async def test_phone_legend_separates_threats_without_an_air_level(page):
    await _map_card(page)
    await page.evaluate(f"pushMap({TILES})")
    assert await page.evaluate("""() => {
      const root = c.shadowRoot;
      const key = root.querySelector('.legend');
      const color = s => getComputedStyle(key.querySelector(s)).backgroundColor;
      const fill = s => getComputedStyle(root.querySelector('.geography g.' + s + ' path')).fill;
      return color('.alert') !== color('.red') && color('.alert') === fill('alert')
        && color('.red') === fill('red') && parseFloat(getComputedStyle(key).fontSize) >= 12;
    }""")
    assert "Unrated" in await page.evaluate("c.shadowRoot.querySelector('.legend').innerText")


async def test_mixed_note_stays_on_one_line_on_a_phone(page):
    await _map_card(page, "{sections:['map'], language:'uk'}")
    await page.evaluate("""pushMap([{id:'22', name:'Харківська область', level:'red',
        coverage:'whole', whole_level:'alert'}])""")
    note = await page.evaluate("""() => {
      const el = c.shadowRoot.querySelector('.map .mixed');
      return [el.innerText, el.offsetHeight, el.scrollWidth <= el.clientWidth];
    }""")
    assert note[1] <= 18
    assert note[2]
    assert note[0] == "Харківська · Без рівня · Червоний місцями"
    assert "Харківська область" in await page.evaluate("c.shadowRoot.querySelector('.oblast[fill] title').textContent")


# Kyiv oblast: one red district, one with a yellow hromada, five quiet ones.
SPLIT = """{id:'14', name:'Київська область', level:'red', coverage:'partial', districts:
  Object.keys(MAP_DISTRICTS[14]).map(id => id === '75' ? {id, name:'Бучанський район', level:'red', coverage:'whole'}
    : id === '76' ? {id, name:'Обухівський район', level:'yellow', coverage:'partial'}
    : {id, name:'Район ' + id, level:'none', coverage:'none'})}"""
DISTRICTS = """[...c.shadowRoot.querySelectorAll('.geography .district')].map(p =>
  [p.querySelector('title').textContent, p.getAttribute('fill')])"""


async def test_a_partial_oblast_shows_which_districts_are_under_alert(page):
    await _map_card(page)
    await page.evaluate(f"pushMap([{SPLIT}])")
    drawn = await page.evaluate(DISTRICTS)
    assert len(drawn) == 7
    assert ["Бучанський район · Red", "var(--red)"] in drawn
    assert ["Обухівський район · Yellow · part of the region", "url(#part-yellow)"] in drawn
    assert sum(fill == "none" and "Quiet" in title for title, fill in drawn) == 5
    # The oblast keeps its name and state, and still counts once.
    assert await page.evaluate("c.shadowRoot.querySelector('.split title').textContent") == (
        "Київська область · Red · part of the region")
    assert "Alerts in 1 of 29 regions" in await page.evaluate("c.shadowRoot.querySelector('.summary').textContent")
    # Stripes are explained only while something is striped.
    assert await page.evaluate("!!c.shadowRoot.querySelector('.legend .part')")
    await page.evaluate(f"""(() => {{ const tile = {SPLIT};
      tile.districts.find(d => d.id === '76').coverage = 'whole'; pushMap([tile]); }})()""")
    assert not await page.evaluate("!!c.shadowRoot.querySelector('.legend .part')")
    # A higher level in part of a district is striped too, without a note per district.
    await page.evaluate(f"""(() => {{ const tile = {SPLIT};
      Object.assign(tile.districts.find(d => d.id === '76'), {{level:'red', coverage:'whole', whole_level:'yellow'}});
      pushMap([tile]); }})()""")
    assert await page.evaluate("!!c.shadowRoot.querySelector('.legend .part')")
    assert not await page.evaluate("!!c.shadowRoot.querySelector('.map .mixed')")


@pytest.mark.parametrize("damage", [
    "tile.districts.pop()", "tile.districts[0].level = 'future'", "tile.districts[0].id = '999'",
    "tile.districts[1] = tile.districts[0]", "tile.districts = 'x'", "tile.districts[0] = null",
])
async def test_incomplete_districts_fall_back_to_stripes(page, damage):
    await _map_card(page)
    await page.evaluate(f"(() => {{ const tile = {SPLIT}; {damage}; pushMap([tile]); }})()")
    assert await page.evaluate(DISTRICTS) == []
    assert "url(" in await page.evaluate("getComputedStyle(c.shadowRoot.querySelector('g.red.part .oblast')).fill")


async def test_the_own_district_is_outlined_instead_of_its_oblast(page):
    await _map_card(page)
    await page.evaluate("""window.withOwn = (district) => { pushMap([]);
      subs.at(-1).cb({tiles: Object.keys({...MAP_OBLASTS, ...MAP_CITIES}).map(id =>
        ({id, name:id, level:'none', coverage:'none'})), own:'14', own_district:district, available:true}); }""")
    await page.evaluate("withOwn('75')")
    assert await page.evaluate("c.shadowRoot.querySelectorAll('.geography .mine').length") == 1
    assert not await page.evaluate("!!c.shadowRoot.querySelector('.oblast.own')")
    assert "My region" in await page.evaluate("c.shadowRoot.querySelector('.legend').textContent")
    # An unknown district: the oblast outline is still right.
    await page.evaluate("withOwn('999')")
    assert not await page.evaluate("!!c.shadowRoot.querySelector('.geography .mine')")
    assert await page.evaluate("!!c.shadowRoot.querySelector('.oblast.own')")


async def test_every_outline_is_closed_and_districts_fill_their_oblast(page):
    problems = await page.evaluate(r"""() => {
      const area = (path) => path.split('M').slice(1).reduce((sum, ring) => {
        const p = ring.replace('Z', '').split(' ').map(s => s.split(',').map(Number));
        if (p.length < 3 || p.some(q => q.length !== 2 || q.some(Number.isNaN))) throw Error(ring);
        return sum + Math.abs(p.reduce((s, [x, y], i) => {
          const [u, v] = p[(i + 1) % p.length]; return s + x * v - u * y; }, 0)) / 2; }, 0);
      return Object.entries(MAP_DISTRICTS).flatMap(([id, districts]) => {
        const share = Object.values(districts).reduce((s, d) => s + area(mapPath(d)), 0) / area(mapPath(MAP_OBLASTS[id]));
        // Kyiv city is a hole in its districts; occupied Luhansk districts are not in the alert tree.
        const floor = id === '16' ? .6 : id === '14' ? .96 : .995;
        return share >= floor && share <= 1.005 ? [] : [[id, share]];
      });
    }""")
    assert problems == []
    assert await page.evaluate("Object.values(MAP_DISTRICTS).flatMap(Object.keys).length") == 122
