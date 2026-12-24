# Ukraine Alarm Pro

[![HACS Default](https://img.shields.io/badge/HACS-Default-41BDF5.svg?style=for-the-badge)](https://github.com/hacs/default)
![Version](https://img.shields.io/badge/version-0.20.1-blue?style=for-the-badge)
![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2025.1%2B-41BDF5?style=for-the-badge&logo=home-assistant)
[![Downloads](https://img.shields.io/github/downloads/ABovsh/ukraine-alarm-pro/total?style=for-the-badge&color=41BDF5&label=downloads)](https://github.com/ABovsh/ukraine-alarm-pro/releases)

[![Quality Gate](https://sonarcloud.io/api/project_badges/measure?project=ABovsh_ukraine-alarm-pro&metric=alert_status)](https://sonarcloud.io/summary/new_code?id=ABovsh_ukraine-alarm-pro)

🇺🇦 [Українська](README.md) · **English**

Air-raid alerts for Home Assistant from the official [alert map](https://map.ukrainealarm.com/).
Updates arrive over WebSocket without an API key; fresh data requires an internet connection.

[Installation](#installation) · [Card](#dashboard-card) · [Notifications](#notifications) ·
[Entities](#entities) · [Help](#help) · [Updating](#updating) · [Changelog](CHANGELOG.md)

<a id="how-it-differs-from-ukraine_alarm"></a>

## Features

- **Alerts for an oblast, raion or hromada.** Each selected region includes alerts
  from its administrative ancestors and the regions within it. Coverage shows
  whether an alert affects the whole region or only part of it.
- **Modular dashboard card.** Current state, alert duration or time since the all
  clear, alert details, a day strip and statistics for 24 hours, 7 days, today and the month. The card's
  sections are switched on, off and reordered in its editor, and a chart shows the
  alert hours of the current month. Several regions are shown as a list, a line each.
- **Country-wide threats.** MiG-31K take-off and Kinzhal launch, ballistic threat,
  strategic and tactical aviation, missile carriers at sea: separate sensors and a line on
  the card for the whole country. Only the WebSocket carries this data.
- **Up to 90 days of history.** Alerts the integration observed itself: start, all
  clear, levels and threats of each episode.
- **Events and notification blueprints.** Alert start, escalation, new threats,
  all clear and data gaps, with messages in Ukrainian or English.
- **Air alert level and reason.** Yellow or red and the reason, when supplied by
  the source; other threat types are available separately.
- **Last known state during outages.** The saved alert map is restored after a
  restart; a separate sensor and the card indicate stale data.
- **One shared connection for selected regions.** The integration does not limit
  their number and switches to a fallback source after repeated WebSocket failures or
  when a cross-check shows that the WebSocket missed updates.

## Installation

You need **Home Assistant 2025.1 or newer**, internet access and a configured **HACS**.

The integration is in the **HACS default store**; no custom repository is needed.

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=ABovsh&repository=ukraine-alarm-pro&category=integration)

1. Open **HACS** and search for **Ukraine Alarm Pro**.
2. Download the integration and restart Home Assistant.
3. Open **Settings → Devices & services → Add integration** and find **Ukraine Alarm Pro**.
4. In **Regions to monitor**, select at least one region and save.
   The full tree is available, down to hromadas.
5. Add a [dashboard card](#adding-the-card). Wait for fresh data:
   `binary_sensor.uap_data_stale` should be `off`. Then set up
   [event notifications](#notifications-from-events) if needed.

### Changing regions

**Settings → Devices & services → Ukraine Alarm Pro → Configure**.
Entities of removed regions are deleted automatically; check any automations and cards
that use them.

The region list is saved locally and refreshed daily. If the proxy is unavailable,
the form uses the saved copy and shows its date. A selected region missing from the
current list stays selected with a ⚠ mark. First-time setup without a saved copy
requires the region-list source to be available.

## Dashboard card

The card is part of the integration; there is nothing else to install. Its view depends
on how many regions you select: one region gives the full card, several give a compact
list. You can combine them, for example a list of all regions and a full card for yours.

| Several regions and the country map | One region |
| --- | --- |
| <img src="docs/images/card-regions-0.19.0.png" alt="Compact list: threats under the country-wide label, a line per region with the state, duration and share of time under alert over 24 h" width="400"><br><br><img src="docs/images/card-map-districts-0.20.0.png" alt="Map with the raions under alert, four independent cities and counts by level" width="400"> | <img src="docs/images/card-full-0.20.0.png" alt="Full card: country-wide threats, status, how much longer the alert may last, alert details, day strip, statistics table and the selected day on the month chart" width="400"><br><br><img src="docs/images/card-nearby-0.20.0.png" alt="Card of a quiet region with the Alert nearby line: neighbouring raions and how long their alerts have lasted" width="400"> |

The values in the screenshots are examples.

The full card is built from sections: switch on the ones you need in the card editor and
set their order there.

| Section | What it shows | Items you can hide |
| --- | --- | --- |
| Status | region name, alert or quiet, how long the alert has lasted or how long since the all clear, when quiet, the neighbouring raions under alert, and during an alert how much longer it may last | duration, update time, "Alert nearby", "Likely time left", country-wide threats |
| Alert details | level, other threats, coverage (the whole region or part of it) and reason | each of the four |
| 24 h strip | when the alerts were over the last day, marked at hours 00, 06, 12 and 18 | — |
| Statistics | a table with a row per period (today since local midnight, 24 h, 7 days, the current month). Columns: share of time under alert with a bar, total, count, longest and average alert. On a narrow card the type and column gaps shrink | each period; the bar, the total, count, longest and average columns; the lamp; the month chart |
| Country map | Oblasts, raions and four cities. When only part of an oblast is under alert, you see which raions. An outline marks your raion, oblast or city. The legend counts each region once at its highest level. No new entities or database records. Off by default | — |

- Alert details appear only during an alert. Without the "Alert details" section the
  level is shown next to the region name.
- The map's reason, such as "Ракетна загроза (червоний рівень)", goes into the level
  label: "Ракетна загроза · red". It gets a line of its own only when the level label is hidden.
- "Alert nearby" appears when your region is quiet and a neighbouring raion is under
  alert. The line names up to three, the newest alerts first; the tooltip has the full
  list. Neighbouring raions are the ones that share a border. For a hromada the rest of
  its own raion counts too, for an oblast the raions just outside it, and for Kharkiv,
  Zaporizhzhia and Mykolaiv the raion around the city and that raion's neighbours. Alerts that have
  lasted more than a day are left out. The line does not mean your region will be next.
- "Probably 10 min – 1 h 50 min more" at the end of the bar: the card takes the region's
  finished alerts of the last 90 days that lasted about as long as the current one or longer.
  Half of them ended within this range. The dark part of the bar is how long the alert has
  run, the light part is the upper limit. It is an estimate from past alerts, not a
  forecast of the all clear.
- With fewer than 10 alerts that long in the journal, the card says "Longer than usual" or
  "Usually ~33 min" (the median). With fewer than 10 finished alerts in total there is no
  bar.
- When data is stale the card says "No fresh data", not "All quiet", and shows the
  update time in red. An active alert on stale data gets a separate warning.
- During an alert the card is tinted in the level's colour.
- The country map is a separate section, off by default. An oblast is filled red or yellow
  when the alert is declared for the oblast itself or in all of its raions. When only some
  raions are under alert, or their levels differ, each raion is drawn on its own. Stripes
  mean an alert in some hromadas of a raion. Kyiv, Kharkiv,
  Zaporizhzhia and Mykolaiv have separate markers and count independently of their oblasts.
  An outline identifies the card's raion, oblast or city. A threat without a level,
  such as shelling, is burgundy and counted as "Unrated" in the legend.
- Without a fresh, complete map the card shows a notice and hides the geography and counts.
- The integration pushes the map and the "Alert nearby" line to the card over the
  WebSocket API and creates no entities or database writes for them. After an update the
  map, "Alert nearby" and the likely time left start working once Home Assistant restarts.

Tapping the card opens the alert sensor with its history. Tab moves focus to the card;
Enter or Space opens the same sensor. **Tap action** and **Hold action** in the editor, or
`tap_action`, `hold_action` and `double_tap_action` in YAML, set another action, as in Home
Assistant's standard cards. In the list the action applies to the region whose line was
tapped. A country-wide threat label always opens its own sensor.

Tap “Part of the region” during an alert to see up to three affected districts or
communities and the count of the remaining ones.

Tap the 24 h strip or month chart to show the nearest alert interval or day in
the chart caption. Use the arrow keys when a chart has focus. Tap again, tap
outside the chart, or press Esc to restore the usual caption. Hatching on the
month chart marks days with partial data or days before observations began.
Taps inside the chart select details and do not run the card's `tap_action`.

### Adding the card

1. After installing the integration, reload Home Assistant in your browser or app.
2. On a dashboard, choose **Edit dashboard → Add card** and find **Ukraine Alarm Pro**.
3. In **Regions**, pick your region's alert sensor. **Add entity** adds another region.
   If the integration has a single region, the card selects it automatically. Several
   regions are shown as a list: a line per region with its state, duration and the share
   of time under alert over 24 h. Tapping a line opens that region.
4. In the **Sections** list, tick the sections you need and order them with the arrows.
   The slider button next to a section opens its items. Optionally set **Name**
   (for example, "Home") and **Card language**.
5. Press **Save**. Sections apply to a one-region card; to see the details and
   statistics of several regions, add a card for each.

<img src="docs/images/card-editor-0.20.0.png" alt="Card editor: regions, name, language, tap and hold actions, sections and the items of the Status section" width="400">

For YAML-mode dashboards, add the resource manually:
`/ukraine_alarm_pro/ukraine-alarm-pro-card.js`, type `module`.
If the card does not appear, see [Help](#help).

### Card in YAML

```yaml
type: custom:ukraine-alarm-pro-card
entity: binary_sensor.uap_31_alert  # optional with a single region
# entities:                         # instead of entity: several regions, a line each
#   - binary_sensor.uap_31_alert
#   - binary_sensor.uap_692_alert
name: Home                          # optional
sections:                           # optional; without it, four sections in this order
  - status
  - details
  - timeline
  - stats
#  - map                            # the country map, only when added
hide:                               # optional: section items not to show
  - details.reason
language: auto                      # auto (Home Assistant language), uk or en
tap_action:                         # optional; without it a tap opens the region
  action: navigate
  navigation_path: /uap-alarm
hold_action:                        # optional
  action: more-info
```

Items for `hide`: `status.timer`, `status.updated`, `status.nearby`, `status.typical`, `status.mig` (the whole country-wide threats line), `details.level`, `details.types`,
`details.coverage`, `details.reason`, `stats.day`, `stats.week`, `stats.today`, `stats.month`, `stats.bar`, `stats.total`, `stats.count`, `stats.longest`, `stats.average`, `stats.lamp`, `stats.chart`. The 0.12 `records` section no longer exists: its numbers are in the statistics table, and it is skipped in saved cards. Cards saved with
`layout:` before 0.12 open with the matching sections: `compact` — "Status" without the
update time, "Alert nearby" and "Likely time left", `status` — "Status" and "Alert details", `full` — every section but the map.

Under the table is a chart of the current month: a bar per day, its height the hours
under alert out of 24. The longest day is highlighted. The tooltip on a bar gives the
date, duration and number of alerts. Hide the chart with `stats.chart`.

The share for today and the month is the alert duration divided by the part of the period the journal covers; data gaps inside the period are subtracted. A lamp next to the period name is green when the data is complete and yellow when it is partial (the journal does not cover the whole period, stale data, or gaps over 1% of the period). The tooltip gives the reason.

Statistics come from the [alert journal](#alert-history).
With complete data the percentages match the [time-under-alert sensors](#time-under-alert);
gaps shorter than 1% of the window do not hide the sensors; with longer ones the sensors
are `unknown` and the card shows the share of the time that has data.
Incomplete statistics, stale data and partial geographical coverage have separate indicators.
Cards for the same region share requests and pause them in a hidden tab or offscreen.
A card without the day strip and statistics asks the journal only during an alert, for
the likely time left (at most once in 5 minutes); it reads the time since the all clear from
`sensor.uap_<id>_alert_cleared`. The card creates no database rows. Entities may be renamed: the card finds them by region.

## Notifications

### Notifications from events

The [event notification blueprint](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FABovsh%2Fukraine-alarm-pro%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fukraine_alarm_pro%2Falert_notify_events.yaml) reads one or more `event.uap_<id>_event` entities and
sends ready-made messages in Ukrainian or English, for example
"м. Київ: air raid alert since 14:32. Level: red. Reason: …" or
"м. Київ: all clear. Observed duration: 1 h 12 min."

To get started:

1. Import the blueprint linked above and create an automation from it.
2. In **Alert events**, select the `event.uap_<id>_event` of one or more regions, then choose
   **Message language**.
3. For each event you want reported, add a notification action with `{{ message }}`
   as its message and save the automation.

Separate actions cover the start, a raised level or a new threat, the all clear, stale
data and restored data; an empty action sends nothing. The first data after a Home
Assistant start is silent by default. If an alert ended during a data gap, a
connection-restored message is sent, not an all clear. Actions can use `message`,
`event_type`, `origin`, `region`, `threat_types`, `added_types`, `level`, `reason` and
`payload`.

To check the actions without an alert, import the [test script](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FABovsh%2Fukraine-alarm-pro%2Fblob%2Fmain%2Fblueprints%2Fscript%2Fukraine_alarm_pro%2Ftest_notification.yaml). It sends a
message marked "TEST" and changes no alert entity, event or history.

The [daily summary](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FABovsh%2Fukraine-alarm-pro%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fukraine_alarm_pro%2Fdaily_summary.yaml) sends today's alert count and total duration for one
region at the time you choose. If part of the day has no data, the message says so.

### Earlier sensor-based blueprint

Use notifications from events for new automations. The [sensor-based blueprint](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FABovsh%2Fukraine-alarm-pro%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fukraine_alarm_pro%2Falert_notify.yaml)
stays for existing automations: an action for the start of an alert, one for the
all clear and an optional yellow-to-red action. It does not fire when Home Assistant
restarts during an alert, and sends nothing while the data is stale.

If you write a sensor-based automation by hand, add the same condition:

```yaml
condition:
  - condition: state
    entity_id: binary_sensor.uap_data_stale
    state: "off"
```

See [Updating](#updating) for imported blueprint updates.

## Entities

`<id>` is the numeric region ID (for example, `31`). These are the initial entity IDs;
if you rename them, use your own IDs in automations.

| Entity | Type | Description |
| --- | --- | --- |
| `binary_sensor.uap_<id>_alert` | safety | on while any alert is active in the region |
| `sensor.uap_<id>_threat` | enum | highest active threat: `none`, `air`, `artillery`, `urban_fights`, `chemical`, `nuclear`, `unrecognized` |
| `sensor.uap_<id>_air_alert_level` | enum | air alert level: `none`, `yellow`, `red`, `unrecognized` |
| `sensor.uap_<id>_alert_started` | timestamp | when the oldest active alert was declared; `unknown` while the region is quiet |
| `sensor.uap_<id>_alert_cleared` | timestamp | when the last alert in the region ended; unchanged during a new alert |
| `sensor.uap_<id>_alert_percentage_24h` | % | time under alert over the last 86,400 seconds |
| `sensor.uap_<id>_alert_percentage_7d` | % | time under alert over the last 604,800 seconds |
| `event.uap_<id>_event` | event | alert changes in the region: one event per accepted change |
| `sensor.uap_mig_status` | enum | MiG-31K: `none`, `takeoff`, `launch`; see [Country-wide threats](#country-wide-threats) |
| `event.uap_mig_event` | event | events `takeoff`, `launch`, `cleared` |
| `event.uap_country_threat_event` | event | country-wide threat events `started`, `launch`, `cleared` |
| `sensor.uap_ballistics` | enum | ballistic threat: `none`, `active` |
| `sensor.uap_strategic_aviation` | enum | strategic aviation: `none`, `active` (airborne), `launch` (missile launch) |
| `sensor.uap_tactical_aviation` | enum | tactical aviation: `none`, `active`, `launch` |
| `sensor.uap_missile_carriers` | enum | missile carriers at sea: `none`, `active`, `launch` |
| `sensor.uap_transport` | diagnostic | `websocket` or `polling`; the `source` attribute names the source: `websocket`, `official_http` or `siren` |
| `sensor.uap_last_update` | diagnostic | last data received, rounded to a minute |
| `sensor.uap_active_regions` | diagnostic | how many regions are in alert country-wide |
| `binary_sensor.uap_data_stale` | diagnostic | on when no data has arrived for 15 minutes |

`sensor.uap_<id>_threat` carries an `active_alerts` attribute — the active alerts with the
name of the region that declared each one (at most 25 entries, the full number is in
`active_alert_count`). The complete list is in the diagnostics.

### Time under alert

Each selected region gets `alert_percentage_24h` and `alert_percentage_7d` sensors.
An alert means the same thing as `binary_sensor.uap_<id>_alert`: any active threat
(`air`, `artillery`, `urban_fights`, `chemical`, `nuclear` or `unrecognized`) in the
region, an ancestor, or part of the region.

These rolling windows span exactly 86,400 and 604,800 seconds, regardless of midnight
or daylight saving time. Percentage is `100 × alert duration inside the window / window duration`.
The current alert is included. Intervals are clipped to the window and overlapping
administrative declarations are counted once. One hour out of 24 is **4.2%**; the
native value is rounded to 0.1%.

Incomplete coverage produces `unknown`. The exception is data gaps that together take
less than 1% of the window (14 min 24 s of a day, 1 h 40 min of 7 days): the percentage
is then taken over the time that has data, `quality` stays `gaps` and `coverage_complete`
`false`. Such a gap moves the percentage by less than 1%. `quality` and `coverage_complete` describe
it: `complete` means a fully covered window, `incomplete` means observation began
inside the window, `gaps` means a recorded outage, `stale` means an ongoing outage
or waiting for confirmation after startup, `truncated` means the retention cap
removed needed history, and `clock_jump` means a system clock change.
`window_seconds` and `threat_scope: any_alert` describe the measurement.

After upgrading, a full window requires 24 hours or seven days of continuous coverage.
A data gap of up to 5 minutes does not count when the region's state is the same on
both sides and no alert started or ended at its edges, so an ordinary Home Assistant
restart does not hide the percentage. A longer gap, or one with a state change, leaves
an exact gap from the last confirmation to recovery.
A percentage becomes available again when that gap leaves its window.

One shared calculation runs about every five minutes and after journal changes.
Sensors publish only a changed rounded value or quality; the card reads those same
values. Calculation uses the in-memory journal, without recorder queries.

### Alert coverage

The `coverage` attribute tells whether the alert covers the whole region:

- `whole` — the region itself or a higher-level region containing it declared the alert,
  or an alert of the same type is active in all of its raions or hromadas;
- `partial` — alerts are declared only in part of the region, such as one raion of an
  oblast;
- `unrecognized` — an alert exists, but its region is not among the stored higher and
  lower levels;
- `none` — no active alerts.

If `whole` and `partial` apply together, the attribute shows `whole`. `coverage_by_type`
gives the coverage of each threat type. `affected_regions` lists up to 25 regions that
declared active alerts; `affected_region_count` is the full number of such regions. It
is not the number of hromadas in alert or a share of the area. Coverage does not change
`binary_sensor.uap_<id>_alert`: a partial alert is still an alert.

### Level and reasons

The air alert level covers the same region and its ancestors and descendants.
If yellow and red are active together, the sensor reports `red`; `active_levels`
contains both. `unrecognized` means an air alert exists but the source supplied no
recognized level. `none` means no air alert; other threat types remain on `threat`.

The `reasons` attribute contains up to 25 source reasons, each limited to 256 characters;
`reason_count` is the full count of distinct nonempty reasons. An empty reason does
not imply a weapon type. Full reasons and each level's declaration time are available
in diagnostics. The sensor has no long-term statistics; repeated publications without changes
do not add history rows.

### Alert events

`event.uap_<id>_event` has these event types:

- `started` — an alert started in the region;
- `escalated` — the air alert level rose to yellow or red;
- `threat_added` — a new threat type joined an active alert;
- `updated` — any other change: a lower level, different reasons or coverage, or one of
  several types ended;
- `cleared` — the alert ended while data arrived without a gap;
- `data_stale` — the data went stale; the last known state is kept;
- `resynced` — the first data after startup or after a gap.

One change produces one event. If a type is added and the level rises together, one
`escalated` event arrives with the new type in `added_types`. After startup or a gap
the integration does not know what happened meanwhile, so it sends `resynced` with the
current state instead of `started` or `cleared`.

Event attributes: `schema_version`, `transition_id`, `region_id`, `region_name`,
`event_type`, `observed_at` (when the integration accepted the change, not an official
time), `origin` (`live`, `recovery` or `bootstrap`), `previous` and `current` (`active`,
`threat_types`, `air_level`, `reasons`, `coverage`, `declared_started_at`),
`added_types`, `removed_types`, `had_gap`, plus `observed_active_since` and
`active_since_known` — when the integration first saw the current alert and whether that
was its real start.

### Country-wide threats

Country-wide threat data comes from the official alert map.

- `sensor.uap_mig_status`: `none`, `takeoff` or `launch`. Attributes during a take-off:
  `airfield` (`savasleika`, `mozdok` or `unknown`) and `since`.
- `unknown` means there is no data: only the WebSocket carries it, so in polling mode
  or with stale data the state is unknown, not `none`.
- `event.uap_mig_event` fires when the state changes. A take-off from before Home
  Assistant started is not announced as a new one.
- `sensor.uap_ballistics`, `sensor.uap_strategic_aviation`, `sensor.uap_tactical_aviation`
  and `sensor.uap_missile_carriers`: `none`, `active` (aviation airborne, ships at sea) or
  `launch` (missile launch; ballistics has no separate launch). The `since` attribute is the
  map's time when it gives one. They are `unknown` in polling mode or with stale data too.
  A missing threat flag also makes that threat's state `unknown`.
- The card shows threat labels under “Country-wide” while a threat is active. Tap a
  label to open its sensor for details. To show these labels on only one card,
  use `hide: [status.mig]` on the others or turn off “Country-wide threats” in
  their editors.

#### Country-wide threat notifications

`event.uap_country_threat_event` reports the start of a threat (`started`), a missile
launch (`launch`), and the end of a threat (`cleared`). The first known status of
each threat after Home Assistant starts establishes its initial state. If several
threats change in one snapshot, the integration publishes one event per threat.

Event attributes:

- `schema_version: 1`
- `threat` — `ballistics`, `strategic_aviation`, `tactical_aviation`, or `missile_carriers`
- `previous`, `current` — previous and current statuses (`none`, `active`, `launch`)
- `since` — time of the current status from the map, if available
- `origin` — `live` for a live change or `recovery` for a change found when
  data returns

In the [notification blueprint](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FABovsh%2Fukraine-alarm-pro%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fukraine_alarm_pro%2Fcountry_threat_notify.yaml), choose the threats, event types, and language.
Use `{{ message }}` in the notification action. By default, the blueprint skips
`recovery` events and checks that `binary_sensor.uap_data_stale` is off.

## Alert history

The integration keeps a journal of alert episodes for each region. An episode is one
continuous period while `binary_sensor.uap_<id>_alert` is on: two overlapping alerts
form one episode from the first start to the last clear.

Read it with actions that return a response:

```yaml
action: ukraine_alarm_pro.get_history
data:
  region_id: "31"
  limit: 20
response_variable: history
```

`get_history` returns up to 100 episodes, newest first, including the current one.
`get_summary` with `days: 1` (today) or `days: 7` returns the episode count,
`observed_duration_seconds`, `longest_duration_seconds`, `has_gaps` and `daily` — count and
duration per day — over Home Assistant's local days.

`get_summary` also returns `calendar` with the periods `today` (from local midnight) and
`month` (from the first of the current month, in Home Assistant's time zone). Each period
has `count`, `observed_duration_seconds`, `longest_duration_seconds`,
`average_duration_seconds` (`null` when there were no alerts), `percentage` (share of time under alert over the time the journal covers; `null` when nothing is covered), `quality`,
`coverage_complete` and `gap_seconds`; `calendar.month.daily` has the count, duration,
and data quality for each day of the month. A day's `quality` is `complete`,
`gaps` (a data gap or partial coverage), or `before_start` (before observations began).
An alert that crosses midnight is split: each period counts it
once and only its own part of the duration. If the journal starts after the period
start, `quality` is `incomplete` and `coverage_complete` is `false`: the data is partial,
not zero.

```yaml
action: ukraine_alarm_pro.get_summary
data:
  region_id: "31"
response_variable: summary
# {{ summary.calendar.month.count }} alerts this month,
# {{ summary.calendar.today.observed_duration_seconds }} s today
```

Call the service on an event, for example the all clear, not every minute: each call is
recorded in the recorder as a `call_service` event.

`observed_started_at` and `observed_cleared_at` are when the integration received the
data; `declared_started_at` is the declaration time from the source. If data was
interrupted or an alert was already active at startup, `had_gap` is `true` and
`source_start_known` is `false`.

The journal holds only what the integration received itself, from its first start on.
Periods when Home Assistant was off remain gaps. `coverage_start` is where the region's
journal begins; before it the data is unknown, not zero.

Versions before 0.16.0 downloaded official air-alert history from the map. Those episodes
(`start_origin: history`, type `air`, no levels) are kept and counted in statistics until
they leave the 90-day window.

Completed episodes are kept for up to 90 days and at most 10,000 **per region**; current
episodes are preserved. Needed history removed by the cap is reported as `truncated`.
Recorder history is not affected.

Calendar fields in `get_summary` remain compatible. Additional `rolling_24h`,
`rolling_7d` and `rolling_calculated_at` contain the shared sensor/card calculation.
Statistics use the region's entire journal, independently of the `get_history` limit.

## Recorder

Live `active_alerts`, `affected_regions` and `coverage_by_type` attributes remain
available to cards and automations but are omitted from new recorder attributes.
This reduces payload bytes; state row counts depend on Home Assistant changes to
both state and attributes. Existing records are retained.

You may add this optional profile for country-wide diagnostics to your configuration:

```yaml
recorder:
  exclude:
    entities:
      - sensor.uap_last_update
      - sensor.uap_transport
      - sensor.uap_active_regions
```

Use current IDs for renamed entities. The integration never edits recorder configuration.
Keeping data-staleness and regional event history helps explain outages and alert transitions.

Percentage sensors have no `state_class`: recorder stores value and data-quality
changes, but does not create scheduled five-minute or hourly statistics.
Recalculating an unchanged percentage and quality does not create a new state row.
Card statistics come from the integration's own 90-day journal.
For `0.11.0rc1` and `0.11.0rc2` users: these sensors no longer accumulate long-term
statistics; existing records remain. IDs, current values and ordinary state-change
history are preserved.
`sensor.uap_<id>_alert_cleared` is written only after an all clear and has no
`state_class`. Since 0.12 `sensor.uap_active_regions` has no `state_class` either: its
state and ordinary history remain, regular statistics are no longer collected, and
existing statistics rows stay.

## Help

- **Card will not load.** For "Custom element doesn't exist", first reload the page
  or clear the app's frontend cache. Check that Home Assistant was restarted after
  installation and that YAML-mode dashboards have the card resource. For
  "Configuration error", also check `type`, `entity`, `sections`, `hide` and `language` against the example above.
- **No fresh data.** Check access to the [data sources](#data-sources) and
  `sensor.uap_last_update`. A saved state does not confirm a current alert or all clear.
- **No notifications.** Check the selected event entity and automation actions.
  Empty actions send nothing; the test script helps check delivery.

### What to know about the data

- `sensor.uap_active_regions` may stay above zero because the source carries
  permanent alerts for occupied territories.
- For the same reason `sensor.uap_<id>_alert_started` shows an old date for an oblast that
  contains such a region. Pick your own raion or hromada.
- An alert type the integration does not know is reported as `unrecognized` and logged once.

## Diagnostics

For a support request, open **Developer tools → Actions**, select **Get support summary**
(`ukraine_alarm_pro.get_support_summary`) and run it without inputs. The action returns a
preview you can review and copy. It sends nothing outside Home Assistant.

The preview includes software versions, the transport and source category, a broad
freshness band for the monitored regions, country-wide data availability, snapshot save
status and a region-count band. It omits region and entity identifiers, locations, exact
times, URLs, alert details and raw errors. Review the response before sharing because
unusual combinations can still be identifying.

Download full diagnostics from the integration menu under
**Settings → Devices & services → Ukraine Alarm Pro**. The file includes the data channel,
age of the last data, exact reception time and separate snapshot write time, selected
regions and active alerts with full reasons.
There are no API keys, but the selected regions may reveal places you are interested in;
review the file before publishing it.

If the problem persists, [open an issue](https://github.com/ABovsh/ukraine-alarm-pro/issues)
with a description and the support summary or relevant excerpts from full diagnostics.

## Updating

Back up Home Assistant before installing **0.20.1**. To roll back,
choose the earlier version in HACS and restart HA.

Update through HACS, restart Home Assistant and reload the page containing the card.
Journal migration preserves existing episodes, entity IDs and automations. Full
coverage for new percentages starts accumulating after the upgrade, as described above.
Read the [changelog](CHANGELOG.md) and
[release notes](https://github.com/ABovsh/ukraine-alarm-pro/releases) before updating.
Update imported notification blueprints separately; the earlier sensor-based blueprint
remains available for existing automations.

## Data sources

- [ukrainealarm.com](https://map.ukrainealarm.com/) — primary, push over a WebSocket.
- A snapshot of the same map over HTTP — first fallback.
- [siren.pp.ua](https://siren.pp.ua/) — volunteer proxy, second fallback.

After repeated WebSocket failures, the integration switches to polling with a 60-second
pause between successful requests. It polls the official map first; it moves to
siren.pp.ua after two failures in a row or a 429/503 answer, and returns to the map after a
successful trial request, at most once every 10 minutes. The fallbacks carry regional
alerts only: country-wide threats and the MiG-31K come from the WebSocket alone. Failures
use bounded backoff; `Retry-After` is respected. Concurrent maintenance requests share one
HTTP request.

When the WebSocket has sent nothing for 12 minutes, or 10 during an alert in the selected
regions while the map updates often, the integration cross-checks the map with the fallback. A match means the map did
not change; a mismatch means the WebSocket missed updates, and the integration switches to
polling. It periodically retries the WebSocket and switches back after receiving data.

After every new connection, including after a short drop, the integration reads the map
over HTTP up to four times within a minute, unless the WebSocket sends a new one first.
An alert announced during the drop then does not wait for the next change of the map.
The data channel, the source and the time of the last data received are visible in the
diagnostic entities.

Two issues can appear under Repairs:

- **Alert data unavailable** — neither the WebSocket nor the fallback sources have
  delivered data for 15 minutes.
- **Country-wide threat data unavailable** — the WebSocket has sent no country-wide data
  for 6 hours. Regional alerts still arrive from the fallback source, while the MiG-31K and
  country-wide threat sensors are `unknown`. A Home Assistant restart starts the count again.

Confirmed state is checkpointed at most once every five minutes for an unchanged map
and at shutdown. Failed writes remain pending for retry. Restored maps expire six
hours after their last reception, independently of disk write time. Shutting down
with stale data does not renew that expiry.

Oblast and raion boundaries: SSPE "Kartographia" via [OCHA Ukraine](https://data.humdata.org/dataset/cod-ab-ukr),
[CC BY-IGO 3.0](https://creativecommons.org/licenses/by/3.0/igo/); simplified for the card.

License: [MIT](LICENSE).
