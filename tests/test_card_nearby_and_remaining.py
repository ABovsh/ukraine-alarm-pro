"""Card status: alerts next to a quiet region, and how much longer an alert may last."""

import pytest
from test_card_browser import _add_region
from test_card_browser import page as browser_page_fixture
from test_card_next_release import ALERT, _card

page = browser_page_fixture

SUBSCRIBE = """
window.near = []; window.unsubs = 0;
window.ready = new EventTarget();
connection.addEventListener = (...a) => ready.addEventListener(...a);
connection.removeEventListener = (...a) => ready.removeEventListener(...a);
connection.subscribeMessage = (cb, msg, options) => {
  near.push({cb, msg, options});
  return window.subscribeFails ? Promise.reject(window.subscribeFails) : Promise.resolve(() => { unsubs += 1; });
};
window.ago = (minutes) => new Date(Date.now() - minutes * 60000).toISOString();
window.pushNear = (list) => near.at(-1).cb({nearby: list.map(([name, level, minutes], i) =>
  ({id: String(i), name, level, since: minutes === null ? null : ago(minutes)}))});
undefined;
"""
LINE = "c.shadowRoot.querySelector('.nearby')"


async def _quiet(page, config="{ sections: ['status'], language: 'uk' }", before=""):
    await page.evaluate("window.hass = makeHass()")
    await page.evaluate(SUBSCRIBE + before)
    await page.evaluate(_card(config))
    await page.clock.run_for(50)


async def _text(page):
    return await page.evaluate(f"{LINE}?.textContent.trim() ?? null")


async def test_a_quiet_card_names_the_districts_under_alert(page):
    await _quiet(page)
    assert await page.evaluate("near.map((s) => s.msg)") == [
        {"type": "ukraine_alarm_pro/nearby/subscribe", "region_id": "31"}]
    assert await _text(page) is None
    await page.evaluate("""pushNear([["Бориспільський район", "yellow", 8], ["Броварський район", "yellow", 8],
      ["Вишгородський район", "yellow", 52]])""")
    assert await _text(page) == "Тривога поруч: Бориспільський, Броварський · 8 хв, Вишгородський · 52 хв"
    # Right under the headline, and the times move on without a new message.
    assert await page.evaluate(f"{LINE}.previousElementSibling.classList.contains('head')")
    await page.clock.run_for(150000)
    assert "Броварський · 10 хв" in await _text(page)
    await page.evaluate("pushNear([])")
    assert await _text(page) is None


async def test_a_long_list_is_cut_and_the_tooltip_has_it_all(page):
    await _quiet(page)
    await page.evaluate("""pushNear([["Обухівський район", "red", 3], ["м. Харків та Харківська територіальна громада", "alert", 4],
      ["Бучанський район", "yellow", 5], ["Фастівський район", "yellow", 5], ["Крим", "yellow", null]])""")
    assert await _text(page) == "Тривога поруч: Обухівський · 3 хв, м. Харків · 4 хв, Бучанський · 5 хв +2"
    assert await page.evaluate(f"{LINE}.title") == (
        "Обухівський · 3 хв, м. Харків · 4 хв, Бучанський, Фастівський · 5 хв, Крим")
    # The red level stands out.
    assert await page.evaluate(f"[...{LINE}.querySelectorAll('.red')].map((e) => e.textContent)") == ["Обухівський"]


async def test_names_are_text_not_markup(page):
    await _quiet(page)
    await page.evaluate("""pushNear([["<img src=x> район", "yellow", 1]])""")
    assert await page.evaluate(f"{LINE}.querySelector('img')") is None
    assert "<img src=x>" in await _text(page)


@pytest.mark.parametrize("payload", ["null", "{}", "{nearby: 'x'}", "{nearby: [null, 5, {}, {name: 7}]}"])
async def test_a_damaged_message_shows_no_line(page, payload):
    await _quiet(page)
    await page.evaluate(f"near.at(-1).cb({payload})")
    assert await _text(page) is None
    assert await page.evaluate("Boolean(c.shadowRoot.querySelector('.head'))")


async def test_the_line_needs_a_quiet_region_and_fresh_data(page):
    await _quiet(page)
    await page.evaluate("""pushNear([["Бучанський район", "yellow", 5]])""")
    assert await _text(page)
    # A late neighbour list must not comfort or alarm over stale data.
    await page.evaluate("""hass.states['binary_sensor.uap_data_stale'] = {state: 'on', attributes: {}, last_updated: 's'};
      hass.entities = {...hass.entities, 'binary_sensor.uap_data_stale': {platform: 'ukraine_alarm_pro', translation_key: 'data_stale'}};
      c.hass = {...hass}""")
    assert await _text(page) is None
    await page.evaluate("hass.states['binary_sensor.uap_data_stale'] = {state: 'off', attributes: {}, last_updated: 't'}; c.hass = {...hass}")
    assert await _text(page)
    await page.evaluate(ALERT + "; c.hass = {...hass}")
    assert await _text(page) is None
    # The subscription stays: nothing to ask again when the alert is over.
    assert await page.evaluate("[near.length, unsubs]") == [1, 0]


@pytest.mark.parametrize("config", [
    "{ sections: ['status'], hide: ['status.nearby'] }", "{ sections: ['stats'] }", "{ layout: 'compact' }"])
async def test_a_card_without_the_line_does_not_ask(page, config):
    await _quiet(page, config)
    assert await page.evaluate("near.length") == 0


async def test_a_list_of_regions_does_not_ask(page):
    await page.evaluate("window.hass = makeHass()")
    await page.evaluate(_add_region("692", "Hatne"))
    await page.evaluate(SUBSCRIBE)
    await page.evaluate("""window.c = document.createElement('ukraine-alarm-pro-card');
      c.setConfig({ entities: ['binary_sensor.uap_31_alert', 'binary_sensor.uap_692_alert'] });
      c.hass = hass; document.body.appendChild(c);""")
    assert await page.evaluate("near.length") == 0


async def test_an_older_integration_shows_nothing_and_is_asked_again_later(page):
    await _quiet(page, before="window.subscribeFails = {code: 'unknown_command'};")
    assert await _text(page) is None
    assert "Home Assistant" not in await page.evaluate("c.shadowRoot.querySelector('ha-card').textContent")
    await page.evaluate("c.hass = {...hass}")
    assert await page.evaluate("near.length") == 1
    await page.evaluate("window.subscribeFails = null")
    await page.clock.run_for(5 * 60000)
    await page.evaluate("c.hass = {...hass}")
    assert await page.evaluate("near.length") == 2


async def test_a_new_connection_gets_new_subscriptions(page):
    """HA restarts: the page reconnects before the integration has loaded its commands."""
    await _quiet(page)
    assert await page.evaluate("near[0].options") == {"resubscribe": False}
    await page.evaluate("""pushNear([["Бучанський район", "yellow", 5]])""")
    await page.evaluate("window.subscribeFails = {code: 'unknown_command'}; ready.dispatchEvent(new Event('ready'))")
    await page.clock.run_for(50)
    assert await page.evaluate("[near.length, unsubs]") == [2, 0]
    # No state changes: the card's own timer asks again.
    await page.evaluate("window.subscribeFails = null")
    await page.clock.run_for(61000)
    assert await page.evaluate("near.length") == 3
    await page.evaluate("""pushNear([["Обухівський район", "yellow", 1]])""")
    assert "Обухівський" in await _text(page)
    # The old connection's messages no longer count.
    await page.evaluate("near[0].cb({nearby: []})")
    assert "Обухівський" in await _text(page)
    await page.evaluate("c.remove(); ready.dispatchEvent(new Event('ready'))")
    assert await page.evaluate("near.length") == 3


async def test_a_reconnect_keeps_the_line_until_the_new_answer(page):
    await _quiet(page)
    await page.evaluate("""pushNear([["Бучанський район", "yellow", 5]])""")
    await page.evaluate("ready.dispatchEvent(new Event('ready')); c._render()")
    assert "Бучанський" in await _text(page)
    assert await page.evaluate("[near.length, unsubs]") == [2, 0]


async def test_the_map_and_the_line_are_separate_subscriptions(page):
    await _quiet(page, "{ sections: ['status', 'map'], language: 'uk' }")
    assert sorted(await page.evaluate("near.map((s) => s.msg.type)")) == [
        "ukraine_alarm_pro/map/subscribe", "ukraine_alarm_pro/nearby/subscribe"]
    await page.evaluate("c.setConfig({ ...c._config, hide: ['status.nearby'] })")
    assert await page.evaluate("unsubs") == 1
    await page.evaluate("c.remove()")
    assert await page.evaluate("unsubs") == 2


# --- how much longer -------------------------------------------------------


def _typical(rows, median=1980, p75=4200):
    return f"""(() => {{
      const plain = hass.callWS;
      hass.callWS = async (request) => {{
        const reply = await plain(request);
        if (request.service === 'get_summary') reply.response.typical = {{ count: 598, median_seconds: {median},
          p75_seconds: {p75}, days: 90, remaining: {rows} }};
        return reply;
      }};
    }})()"""


async def _alert(page, rows, minutes=25, language="uk", **typical):
    """An alert `minutes` old; `rows` are [from, to, p25, p75] in minutes."""
    table = "[" + ",".join(
        f"{{from: {a * 60}, to: {b * 60}, p25_seconds: {low * 60}, p75_seconds: {high * 60}}}" for a, b, low, high in rows) + "]"
    await page.evaluate("window.hass = makeHass()")
    await page.evaluate(ALERT)
    await page.evaluate(f"""hass.states['sensor.uap_31_alert_started'].state =
      new Date(Date.now() - {minutes} * 60000).toISOString()""")
    await page.evaluate(_typical(table, **typical))
    await page.evaluate(_card(f"{{ sections: ['status'], language: '{language}' }}"))
    await page.clock.run_for(200)
    await page.wait_for_function("c.shadowRoot.querySelector('.typ')")
    return (await page.evaluate("c.shadowRoot.querySelector('.typ').textContent")).strip()


@pytest.mark.parametrize(("low", "high", "uk", "en"), [
    (12, 108, "Імовірно ще 10 хв – 1 год 50 хв", "Probably 10 min – 1 h 50 min more"),
    (31, 62, "Імовірно ще 30 хв – 1 год", "Probably 30 min – 1 h more"),
    (1, 16, "Імовірно ще до 15 хв", "Probably up to 15 min more"),
    (11, 12, "Імовірно ще ~10 хв", "Probably ~10 min more"),
    (0.5, 1, "Імовірно ще до 5 хв", "Probably up to 5 min more"),
    (130, 290, "Імовірно ще 2 год 10 хв – 5 год", "Probably 2 h 10 min – 5 h more"),
])
async def test_an_alert_shows_how_much_longer_it_may_last(page, low, high, uk, en):
    rows = [(0, 25, 1, 1), (25, 30, low, high), (30, 35, 1, 1)]
    assert await _alert(page, rows) == uk
    assert await _alert(page, rows, language="en") == en


async def test_the_bar_marks_the_likely_end_and_the_tooltip_explains_it(page):
    await _alert(page, [(25, 30, 25, 65)])
    solid, likely = await page.evaluate("""[...c.shadowRoot.querySelectorAll('.typbar > *')].map((e) =>
      [e.tagName, parseFloat(e.style.left || 0), parseFloat(e.style.width)])""")
    assert solid[0] == "I"
    assert likely[0] == "S"
    assert likely[1] == pytest.approx(solid[2], abs=0.2)  # continues the elapsed part
    assert likely[2] / solid[2] == pytest.approx(65 / 25, abs=0.05)
    tip = await page.evaluate("c.shadowRoot.querySelector('.typ').title")
    assert "половина" in tip
    assert "90 днів" in tip
    assert "Зазвичай ~33 хв" in tip


async def test_an_oblast_alert_counts_from_its_beginning(page):
    """Its raions take turns: `started` is 10 min ago, the sensor has been on for 70."""
    await _alert(page, [(0, 60, 170, 170), (60, 90, 110, 110)], minutes=10)
    assert "~2 год 50 хв" in await page.evaluate("c.shadowRoot.querySelector('.typ').textContent")
    await page.evaluate("""hass.states['binary_sensor.uap_31_alert'] = {...hass.states['binary_sensor.uap_31_alert'],
      last_changed: new Date(Date.now() - 70 * 60000).toISOString(), last_updated: 'z'}; c.hass = {...hass}""")
    assert "~1 год 50 хв" in await page.evaluate("c.shadowRoot.querySelector('.typ').textContent")
    # After a restart of HA the sensor is newer than the alert.
    await page.evaluate("""hass.states['binary_sensor.uap_31_alert'] = {...hass.states['binary_sensor.uap_31_alert'],
      last_changed: new Date().toISOString(), last_updated: 'y'}; c.hass = {...hass}""")
    assert "~2 год 50 хв" in await page.evaluate("c.shadowRoot.querySelector('.typ').textContent")


@pytest.mark.parametrize(("cleared", "sections", "expected"), [
    ("null", "['status', 'stats']", "~1 год 50 хв"), ("null", "['status']", "~1 год 50 хв"),
    ("new Date(Date.now() - 20 * 60000).toISOString()", "['status', 'stats']", "~2 год 50 хв"),
])
async def test_a_restart_during_a_raised_alert_keeps_its_age(page, cleared, sections, expected):
    """From yellow to red the source declares the alert again, and a restart makes the sensor
    new: only the journal still knows the alert is 70 min old. A closed alert says nothing."""
    await page.evaluate(f"""(() => {{ const boot = window.makeHass; window.makeHass = (...a) => {{
      const h = boot(...a), plain = h.callWS; h.callWS = async (request) => {{ const reply = await plain(request);
        if (request.service === 'get_summary') reply.response.last_episode = [{{ observed_cleared_at: {cleared},
          observed_started_at: new Date(Date.now() - 70 * 60000).toISOString(), declared_started_at: null }}];
        return reply; }}; return h; }}; }})()""")
    await _alert(page, [(0, 60, 170, 170), (60, 90, 110, 110)], minutes=10)
    await page.evaluate(_card(f"{{ sections: {sections}, language: 'uk' }}"))
    await page.clock.run_for(200)
    await page.wait_for_function("c.shadowRoot.querySelector('.typ')")
    assert expected in await page.evaluate("c.shadowRoot.querySelector('.typ').textContent")


async def test_past_the_table_only_a_long_alert_is_called_long(page):
    rows = [(0, 25, 10, 20)]
    # 75 min is past the length one alert in four exceeds (70 min).
    assert await _alert(page, rows, minutes=75) == "Довше, ніж зазвичай"
    # A short history: too few alerts to say, and 25 min is nothing unusual.
    assert await _alert(page, rows) == "Зазвичай ~33 хв"


async def test_an_older_integration_keeps_the_usual_length(page):
    assert await _alert(page, []) == "Зазвичай ~33 хв"
    assert await page.evaluate("c.shadowRoot.querySelectorAll('.typbar b').length") == 2


async def test_damaged_rows_fall_back_to_the_usual_length(page):
    for rows in ("undefined", "'x'", "[null, 5]", "[{from: 0, to: 9000, p25_seconds: null, p75_seconds: 'x'}]",
                 "[{from: 0, to: 9000, p25_seconds: 900, p75_seconds: 60}]"):
        await page.evaluate("window.hass = makeHass()")
        await page.evaluate(ALERT)
        await page.evaluate(_typical(rows))
        await page.evaluate(_card("{ sections: ['status'], language: 'uk' }"))
        await page.clock.run_for(200)
        await page.wait_for_function("c.shadowRoot.querySelector('.typ')")
        assert (await page.evaluate("c.shadowRoot.querySelector('.typ').textContent")).strip() == "Зазвичай ~33 хв", rows


@pytest.mark.parametrize("width", [260, 320, 492])
async def test_both_lines_fit_a_narrow_card(page, width):
    await _alert(page, [(25, 30, 70, 230)])
    fits = """(() => { const e = c.shadowRoot.querySelector('.typ, .nearby');
      return e.scrollWidth <= e.clientWidth && e.getBoundingClientRect().right <= c.getBoundingClientRect().right; })()"""
    await page.evaluate(f"c.style.cssText = 'display:block;width:{width}px'")
    assert await page.evaluate(fits)
    await _quiet(page)
    await page.evaluate(f"c.style.cssText = 'display:block;width:{width}px'")
    await page.evaluate("""pushNear([["Новоград-Волинський район", "yellow", 80], ["Білгород-Дністровський район", "red", 90],
      ["Кам’янець-Подільський район", "yellow", 100], ["Бучанський район", "yellow", 110]])""")
    assert await page.evaluate(fits)
