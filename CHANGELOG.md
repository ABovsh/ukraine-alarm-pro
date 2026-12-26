# Changelog

All notable changes to this project are documented here.
This project follows [Semantic Versioning](https://semver.org/).

## 0.20.1 - 2026-12-24

### 🐛 Fixed

- **An oblast gets the alerts of all its raions.** One chosen from a damaged list of regions could miss some for good. Affected oblasts now repair themselves once a whole list arrives, without a reload.
- **A reload no longer brings back an older map.** An ended alert could return, or a new one could go off, for a minute, and for up to 13 when the official map failed just then.
- **A lost connection no longer brings back an older map when the service sends no map numbers.** An alert could end or return by mistake for about a minute. This is a safeguard: the service sends numbers today.
- **An ended alert no longer returns when the service restarts its map numbers.** An older copy of the map from the cache could bring it back for about two minutes.
- **The same MiG-31K launch is no longer announced twice.** It could repeat when a message left out the launch, the airfield or the time, as after a connection drop.
- **The stale-data event no longer gives an alert start later than its own time.** This happened when the clock of Home Assistant went back during an alert.
- **Alerts return sooner when both map sources were down.** The official map is asked again within five minutes, and about a minute after the proxy answers first; before, it could be left alone for ten.
- **The backup map is read every minute again after a short outage.** Failures of an earlier outage could put off the next reading by up to five minutes.
- **A quiet day no longer shows its alert share as -0.0 %.** This happened on days with short gaps in the data.
- **Card: the list of regions no longer cuts off the threat level on narrow phones.** A long line such as "Artillery threat · red" now wraps instead.

## 0.20.0 - 2026-12-23

### ✨ Added

- **Card: the country map shows which raions are under alert.** When an alert covers only part of an oblast, or levels differ within it, each raion gets its own colour.
- **Card: a quiet region shows alerts in neighbouring raions.** The "Alert nearby" line names up to three, newest first, with how long each has lasted; it can be hidden in the card editor under Status.

### 🔧 Changed

- **Card: an active alert shows how much longer it may last.** "Probably 10 min – 1 h 50 min more" replaces the usual length: half of similar past alerts ended within that range.
- **Card: the map outlines your raion instead of the whole oblast.** This applies when the card's region is a raion or a hromada.

### 🐛 Fixed

- **Card: an oblast with an alert in all of its raions is no longer drawn as partial.** The official map declares most oblast-wide alerts raion by raion, so nearly every oblast was striped.
- **The `coverage` attribute reports `whole` when every raion is under the same type of alert.** Before, an oblast sensor said `partial` and the card showed "Part of the region".
- **A short connection drop no longer hides an alert for minutes.** The map is read again after every reconnect, so an alert announced meanwhile shows within about a minute instead of up to 12.
- **Card: the country map keeps updating after Home Assistant restarts.** On a page left open during the restart it could freeze until the page was reloaded.
- **Alerts return sooner after an internet outage.** The map is usually read within a minute of the connection coming back; before, it could take five.
- **The `coverage` attribute updates once the list of regions loads.** After a start without a saved list it stayed `partial` until the next change.
- **A damaged update from the official site no longer clears active alerts.**
- **An older copy of the alert map no longer replaces a newer one.** A cached answer from the official site or an update received out of order could briefly bring back the previous state.

## 0.19.0 - 2026-12-18

### ✨ Added

- **Card: a Country map shows alerts across Ukraine.** Off by default: alert levels within oblast borders, stripes for partial alerts, separate markers for Kyiv, Kharkiv, Zaporizhzhia and Mykolaiv, your region outlined.

### 🔧 Changed

- **Card: the alert status comes first, with the region name under it.** The new order applies to single-region cards with Status enabled.
- **Card: the usual alert length sits at the end of its bar.** During an alert, the tooltip shows the median, the length one in four alerts exceeds, and the number of days covered.
- **Card: a calmer look that follows the dashboard theme.**
  - Softer alert tints; a Status-only card gets a thin state-coloured border and turns lightly green when quiet.
  - The 24 h strip shows bare hours, such as `06` for `06:00`.
  - The Statistics table drops row dividers, and region-list markers have softer halos.

## [0.18.0] - 2026-12-17

### ✨ Added

- The event notification blueprint accepts several regions in one automation.
- A daily summary blueprint: today's alert count and total duration for one
  region at a chosen time.
- Diagnostics keep the latest transition of each country-wide threat.
- Preview a support summary with coarse freshness and save status without
  sharing your monitored places or detailed logs.

### 🔧 Changed

- After a data gap, the card takes the 24 h / 7 d share of covered time from
  the integration (`covered_percentage` in `get_summary`) instead of computing
  it itself.
- `get_summary` takes an optional `selector` (`typical` or `timeline`); a card
  that needs only that part no longer requests the full summary.
- `get_summary` periods include `only_gaps`: `false` when a data gap is not the
  only reason the data is incomplete.
- An unchanged alert map no longer rewrites the full snapshot file every
  5 minutes; a small confirmation file is updated instead.
- The card looks up its sensors faster on dashboards with many entities.
- Large journals take less time to update the 24-hour and 7-day shares.
- Dashboard history refreshes avoid service-call events when the integration
  supports direct reads.

### 🐛 Fixed

- After a data gap, the card could show an alert share above 100 %.
- A double tap on two different regions ran the double-tap action on the second
  region.
- The month chart said "no alerts" for a month with incomplete data.
- The test notification no longer says there is no real alert.
- The card shows "Statistics unavailable" when the journal cannot be read.
- The event notification blueprint no longer repeats the last notification after
  the integration is reloaded or its regions are changed.
- The event notification blueprint sends both notifications when a region starts
  and escalates within the same millisecond.
- The card warns about incomplete data when a short data gap occurs in a journal
  that is younger than the period.
- With the `data_stale` diagnostic disabled, the card uses the last update time
  and no longer shows unconfirmed data as "All quiet".
- A WebSocket update with an empty country-wide threat object makes those threats
  `unknown` instead of keeping their old status. A missing launch flag no longer
  ends a launch, so the same launch is not reported twice.
- If writing the alert journal to disk fails, the write is retried. Before this
  fix, one failure could leave an ended alert open and make it longer.
- If the alert journal cannot be read at startup because of a disk error, the
  saved journal is no longer overwritten. When the file can be read again, the
  alerts recorded since startup are added to it.
- After a data gap during which a region's alert was replaced by a new one, the
  all clear no longer reports an observed duration that includes the gap.
- A backward clock correction no longer produces a negative observed duration.
- In a new installation, statistics start from the first data received, not from
  when the integration was added.
- After a restart and before new data arrive, today's and this month's shares
  no longer count the time since the last data as covered.
- After an all clear, the card's 24-hour strip stops showing an alert as ongoing,
  even if the journal refresh failed. The card also no longer reloads typical
  durations on every alert update.
- If the region list from the alert service arrived without an oblast's
  districts while regions were being changed in Configure, the stored districts
  of that oblast were removed and their alerts no longer turned the oblast on.
  Districts missing from the list are now kept.
- A data frame without the MiG launch flag no longer ends a launch, so the same
  launch is no longer announced twice on the MiG event.
- The MiG sensor shows a confirmed take-off even when the launch flag is missing.
- When a different alert replaced the previous one during a data gap, its first
  red or yellow level could be reported as an update instead of an escalation.
- Overlapping artillery alerts no longer suppress or repeat air alert escalations.
- A new reason or coverage during an ongoing alert no longer rewrites the whole
  alert journal on disk; only the small confirmation file is updated.
- A change in one region no longer makes every region's "last cleared" sensor
  re-scan its history.
- If a map listed the same region twice, the second record replaced the first,
  so an empty duplicate could clear an active alert. The alerts of both records
  are now kept.
- A data frame without the MiG flag no longer ends an ongoing MiG flight, so the
  same take-off is no longer announced again.
- After a quick reload during a new alert, the first HTTP map could be older
  than the restored one and switch the alert off as current data. The first
  HTTP map now waits until the map cache has expired (up to 30 seconds).
- After a damaged or unreadable WebSocket update, the map is reloaded over HTTP
  once the map cache has caught up, 30 seconds later. Before this fix, the
  previous map stayed current until the next update or the check up to 12
  minutes later.

## [0.17.0] - 2026-11-30

### ✨ Added

- Country-wide threat events for ballistics, strategic and tactical aviation, and
  missile carriers. The notification blueprint filters by threat and event type
  and offers Ukrainian and English messages.
- Select an interval on the 24 h strip or a day on the month chart for details in
  the existing caption. The month chart hatches days with incomplete coverage.
- A coverage indicator for each day in the monthly `get_summary` response.

### 🔧 Changed

- Country-wide threats have a shared label and compact buttons. Tap a button to
  open its sensor and see details.
- Tap the partial-coverage badge to see up to three affected areas and the count
  of any remaining areas.

### 🐛 Fixed

- A missing or invalid country-wide threat flag now leaves that threat unknown.

## [0.16.0] - 2026-11-19

### ✨ Added

- The official map's HTTP snapshot is the first fallback when the WebSocket fails;
  siren.pp.ua becomes the second. The integration moves on after two failures in a row
  or a rate limit and tries the official map again at most every 10 minutes. Country-wide
  threats and the MiG-31K still come from the WebSocket only.
- `sensor.uap_transport` has a `source` attribute: `websocket`, `official_http` or `siren`.
- A repair issue, "Country-wide threat data unavailable", when the WebSocket has sent no
  country-wide data for 6 hours while regional alerts keep arriving from a fallback. It
  clears with the next WebSocket data; a restart starts the count again.

### 🔧 Changed

- While a selected region is under alert, a silent WebSocket is cross-checked after
  10–12 minutes instead of 12, depending on how often the map publishes, so a stalled
  connection is replaced sooner.
- siren.pp.ua is asked with `If-None-Match`; an unchanged answer costs no download.

### 🗑️ Removed

- Downloading official air-alert history from the map: its endpoint no longer answers.
  The integration no longer requests the map page and the history every hour, and the
  journal holds only what the integration received itself. Episodes imported by
  earlier versions (`start_origin: history`) stay in the journal and statistics until
  they leave the 90-day window.

### Fixed

- Alert-time percentages exclude outages from the time under alert as well as the
  observation period. A restart during a day-long alert can no longer push the share
  above 100%. Daily totals for multi-day alerts account for daylight-saving changes.
- A newly selected region shows unknown coverage until the journal first observes it.
- When two region editors are open, an outdated selection prompts for review before
  saving. An invalid date in the saved region list is handled as a damaged cache.

## [0.15.0] - 2026-11-12

### ✨ Added

- Country-wide threats from the official map: `sensor.uap_ballistics` (`none`, `active`),
  `sensor.uap_strategic_aviation`, `sensor.uap_tactical_aviation` and
  `sensor.uap_missile_carriers` (`none`, `active`, `launch`), with `since` when the map
  gives a time. Like the MiG-31K status they are `unknown` in polling mode or with stale
  data, and write a row only on a change.
- The card's MiG-31K line is now a line of labels for every active country-wide threat.
  A label opens its sensor. `status.mig` hides the whole line.
- During an alert the card shows how long alerts in the region usually last: the median
  and the length one in four alerts exceed, over 90 days, with a bar for the current
  alert. Needs at least 10 finished alerts; hide it with `status.typical`. `get_summary`
  returns the same figures as `typical` (`count`, `median_seconds`, `p75_seconds`, `days`).
- `tap_action`, `hold_action` and `double_tap_action`, as in Home Assistant's standard
  cards; the editor sets the first two. Without them a tap opens the region as before.

### 🔧 Changed

- `alert_percentage_24h` and `alert_percentage_7d` keep a value when the data gaps in the
  window add up to less than 1% of it, such as after a restart; the share is taken over
  the time that has data. `quality` stays `gaps` and `coverage_complete` `false`. Longer
  gaps still give `unknown`.
- The level label carries the map's reason: "Ракетна загроза · червоний" instead of
  "Червоний рівень" plus a separate reason line. The line returns when the level label
  is hidden.
- Cards saved with `layout: compact` also hide the usual length.

### 🐛 Fixed

- The 24 h strip was hatched as incomplete when a gap was anywhere in the last 7 days.
- After a Home Assistant restart the list of regions could miss a region, or its time and
  share, until the page was reloaded.
- The card editor redrew its section list on every state change in Home Assistant,
  losing focus and sometimes a click.

## [0.14.0] - 2026-11-01

### ✨ Added

- `sensor.uap_mig_status`: MiG-31K activity for the whole country, `none`, `takeoff` or
  `launch` (Kinzhal), with `airfield` and `since` during a take-off. Only the WebSocket
  carries this data: in polling mode or with stale data the state is `unknown`.
- `event.uap_mig_event`: `takeoff`, `launch` and `cleared`. A take-off from before Home
  Assistant started is not announced as a new one.
- The card shows a line during a take-off or launch; hide it with `status.mig`.
- Several regions in one card: **Regions** in the editor or `entities:` in YAML show a
  line per region with the state, duration and the 24 h share. A tap opens that region.
  This view makes no journal calls. A one-region card is unchanged.
- A chart of the current month under the statistics table: a bar per day, its height the
  hours under alert out of 24. Hide it with `stats.chart`.

### 🔧 Changed

- Existing cards with the Statistics section show the month chart unless it is hidden.
- The last-confirmed stamps are saved in a separate small file, so the alert journal is
  written only when its content changes, not every five minutes. Measured on one
  installation: 294 bytes per save instead of 970 KB while no alert changed.

## [0.13.0] - 2026-10-22

### ✨ Added

- Calendar statistics for today and the current month. Closes #5, requested by @milair.
  - `get_summary` returns `calendar`: `today` (from local midnight) and `month` (from the
    first of the month) with `count`, `observed_duration_seconds`,
    `longest_duration_seconds`, `average_duration_seconds`, `percentage` (share of time
    under alert over the time the journal covers), `quality`, `coverage_complete` and
    `gap_seconds`, plus `month.daily`. An alert across midnight is split between the
    periods. No new entities.
  - The card's Statistics section is a table with a row per period: today, 24 h, 7 days
    and the current month. Columns: share of time under alert with a bar, total, count,
    longest and average alert. A lamp next to each period is green when the data is
    complete and yellow when it is partial; the tooltip gives the reason. On a narrow
    card the type and column gaps shrink.
  - The editor hides any period and, inside the table, the bar, the total, count,
    longest and average columns and the lamp (`stats.today`, `stats.month`, `stats.bar`,
    `stats.total`, `stats.count`, `stats.longest`, `stats.average`, `stats.lamp`).

### 🔧 Changed

- The "Longest and average" section (`records`) is removed: the statistics table carries
  the same numbers. A saved `records` is skipped; the rest of the card stays.
- The journal parses each stored timestamp once, so the 24 h and 7 d recalculation takes
  about 12 ms instead of 29 ms at 9,000 episodes per region.

## [0.12.0] - 2026-10-21

### ✨ Added

- The card is built from sections: Status, Alert details, 24 h strip, Statistics and
  Longest and average. A visual editor switches them on and off, sets their order and
  hides single items; YAML uses `sections` and `hide`.
- `sensor.uap_<id>_alert_cleared`: when the last alert in the region ended. Written
  once per all clear and restored from the journal after a restart.

### 🐛 Fixed

- A data gap of up to 5 minutes with the same regional state on both sides and no
  alert edge across it no longer makes the 24 h and 7 d percentages `unknown`, so a
  Home Assistant restart does not hide them for a day or a week.
- When the watchdog finds that the WebSocket missed updates, polling starts at once
  until the WebSocket publishes again. Before, a reconnect to another silent socket
  left the map refreshed only every ~13 minutes.

### 🔧 Changed

- Card design: smaller status tile, update time next to the region name instead of a
  footer, a 24 h strip marked with local clock hours, two statistics tiles with the
  share of time as the headline, and a tinted card during an alert.
- A card without statistics sections reads the time since the all clear from
  `alert_cleared` and makes no journal requests.
- Saved `layout: compact|status|full` cards keep working and open as the matching
  sections; the card editor replaces `layout` with `sections` on the first edit.

### ⚠️ Breaking

- `sensor.uap_active_regions` no longer has `state_class: measurement`. Its state and
  history remain; long-term statistics stop, existing rows are kept. Statistics
  graphs that use it stop receiving new data.

## [0.11.0] - 2026-10-05

### ✨ Added

- Two time-under-alert sensors per region: `alert_percentage_24h` and
  `alert_percentage_7d`. They use exact rolling windows, merge overlapping
  intervals, include ongoing alerts and round values to 0.1%. Their scope matches
  the existing binary sensor, including all threat types and administrative levels.
  Incomplete coverage produces `unknown` with data-quality metadata.
- Sensors and the card share percentage calculations over the entire regional
  journal, including more than 50 episodes in a day. The card distinguishes
  incomplete statistics, stale data and partial geographical coverage.
- Keyboard activation of the card with Enter or Space, with focus preserved on updates.

### 🐛 Fixed

- Failed snapshot and journal writes remain pending for retry, and concurrent writes
  are serialized. Unreadable caches no longer prevent startup. Checkpoints preserve
  confirmations of unchanged maps; shutdown cannot renew the age of old data.
- Journal coverage and data gaps are tracked per region, including quiet periods
  and restarts. Air-only official history no longer implies complete all-threat
  coverage. Local calendar summaries handle 23- and 25-hour days correctly.
- Backfill completion is saved after the final chunk and recognized after abrupt
  power loss, so an old pending marker cannot block daily history refreshes.
- HTTP seed, fallback and watchdog requests share an in-flight request and preserve
  its original revision, preventing late responses from overwriting newer push data.
- HTTP 429 and `Retry-After` use bounded delays; failed retries back off with jitter.
  WebSocket cancellation closes the socket and clears its heartbeat timer.
- Freshness uses a monotonic clock; system time changes produce explicit
  statistical uncertainty. Equivalent declaration timestamps no longer create
  duplicate alert changes.
- Alert notifications read the updated threat, declared start time and air-alert
  level even when Home Assistant registers binary sensors first. Regional details
  are published before the alert transition that triggers an action.
- Changing the card's region while a request is pending no longer leaves it loading.
  Periodic requests pause while the card is hidden or offscreen and resume when needed.

### 🔧 Changed

- Unaffected region views skip unrelated updates. Receipt-only metadata does not
  trigger alert transitions; starts, escalations and clears remain immediate.
- Percentage sensors publish only changed values or quality metadata and have no
  scheduled recorder statistics. The card uses the integration's own journal.
- Last-update state is rounded to a minute on every publication path. Exact
  reception and disk-write times remain in diagnostics. Detailed threat attributes
  stay live but are omitted from new recorder payloads; existing records remain.
- History retains up to 10,000 completed episodes per region for 90 days, with
  explicit truncation status. Official backfill uses persisted seven-day chunks
  and resumes failed parts without re-fetching successful parts.
- Cards share cached requests, fetch only needed data for compact/status layouts
  and update existing DOM nodes.

### ⚠️ Breaking

- For users of `0.11.0rc1` and `0.11.0rc2`, `alert_percentage_24h` and
  `alert_percentage_7d` no longer have `state_class: measurement`, so future
  long-term statistics stop accumulating. Existing records, entity IDs, live
  values and ordinary state-change history are preserved. These sensors were
  not present in stable `0.10.0`.

### Updating

Update through HACS, restart Home Assistant and reload the dashboard page.
Journal migration preserves existing episodes, entity IDs and automations.
The new percentage windows need complete coverage after the upgrade: values
remain `unknown` while coverage is incomplete; official AIR-only history cannot
prove the absence of every threat type. Update imported notification blueprints
separately if needed.

## [0.11.0rc2] - 2026-10-05

### 🐛 Fixed

- Backfill completion is saved immediately after the final chunk. A restart after
  abrupt power loss also recognizes an already-completed cursor, so an old pending
  marker cannot permanently block the next daily history refresh.

## [0.11.0rc1] - 2026-10-05

### ✨ Added

- Two time-under-alert sensors for each region: `alert_percentage_24h` and
  `alert_percentage_7d`. They use exactly 86,400 and 604,800 seconds, merge overlapping
  intervals, include ongoing alerts and round the value to 0.1%. Their scope matches
  the existing binary sensor, including all threat types and administrative levels.
  Incomplete coverage produces `unknown` with quality metadata.
- A shared percentage calculation for sensors and the card. The card uses the entire
  journal, including more than 50 episodes in a day, and marks incomplete statistics
  separately from stale data and partial geographical coverage.
- Keyboard activation of the card with Enter or Space, with focus preserved on updates.

### 🐛 Fixed

- Failed snapshot writes remain pending for retry. Unreadable caches no longer prevent
  startup. Periodic checkpoints preserve confirmations of unchanged maps; shutdown
  cannot renew the age of old data. Concurrent snapshot and journal writes are serialized.
- Journal coverage and exact data gaps are tracked per region, including quiet periods
  and restarts. Air-only official history no longer implies complete all-threat coverage.
  Existing episodes are preserved during migration; a full percentage window must
  accumulate valid coverage after upgrading.
- HTTP seed, fallback and watchdog requests share an in-flight request and retain its
  original revision, preventing a late response from overwriting newer WebSocket data.
- HTTP 429 and `Retry-After` use bounded retry delays. Healthy fallback still polls every
  60 seconds; failing retries back off with jitter. WebSocket cancellation closes the
  socket and clears its heartbeat timer, including with newer aiohttp versions.
- Transport freshness uses a monotonic clock; system time changes produce explicit
  statistical uncertainty. Local calendar summaries correctly handle 23- and 25-hour days.

### 🔧 Changed

- Unaffected region views are retained and their entities skip unrelated updates.
  Receipt-only metadata changes do not trigger alert transitions. Alert starts,
  escalations and clears remain immediate.
- Last-update state is rounded to a minute on every publication path; exact reception
  and disk write times remain in diagnostics. Large threat attributes remain live but
  are omitted from new recorder payloads. Optional recorder exclusions are documented.
- Completed history is capped at 10,000 episodes per region instead of a shared 1,000;
  truncation is explicit. Official backfill uses persisted seven-day chunks and resumes
  failed parts without re-fetching successful parts.
- Cards share cached requests, fetch only needed data for compact/status layouts,
  suspend requests while hidden or offscreen, and update existing DOM nodes.

## [0.10.0] - 2026-09-19

### ✨ Added

- **Card statistics and alert history are complete from the first day.** A few minutes
  after start-up the alert journal is filled with the official alert history from the
  alert map for the last 90 days, and a daily run fills any period Home Assistant was
  off. These episodes carry the official start and all-clear times and
  `start_origin: history`.

### 🐛 Fixed

- **No alert update is lost when the map sends several at once.** The alert server can
  pack several messages into one WebSocket frame; such a frame was read as a broken
  connection, its updates were dropped and the WebSocket reconnected. Every message in
  the frame is now applied.
- **A damaged saved file no longer stops the integration from loading.** A stored alert
  map or journal with an unreadable time is ignored instead of failing setup.
- **Removing the integration deletes its saved alert map and journal** instead of
  leaving them in `.storage`.
- **Setup and Configure require at least one region.** An empty choice used to create
  an entry that monitored nothing.

### 🔧 Changed

- **The card takes less space on a phone.** The duration stays on the right of the
  region and status instead of taking its own row, and the quiet card no longer repeats
  «No active alerts» under «All quiet». On a narrow card the statistics wrap instead of
  being cut off.

  <img src="https://github.com/ABovsh/ukraine-alarm-pro/raw/v0.10.0/docs/images/status-card.jpg" alt="The card in 0.10.0: compact, status only and full layouts" width="420">

- **Repairs no longer warns when the integration falls back to polling.** The
  «Alert WebSocket unavailable» issue is removed; polling still delivers alerts. The
  new «Alert data unavailable» issue appears only when neither the WebSocket nor the
  fallback source has delivered data for 15 minutes, and clears when data arrives.

## [0.9.0] - 2026-09-15

### ✨ Added

- **An alert card for your dashboard, with nothing extra to install.** The
  integration adds `custom:ukraine-alarm-pro-card` to the card picker. It shows
  the alert state, threat, air alert level and reason, how long the alert has
  lasted or how long since the last all clear, and whether the data is fresh.
  It also shows the alert count, total duration and share of time under alert
  for 24 hours and 7 days. Three layouts (`full`, `status`, `compact`),
  Ukrainian or English, and it keeps working after you rename entities.
- **Automations can react to what changed, not only to a state.**
  `event.uap_<id>_event` fires once per change with its type (`started`,
  `escalated`, `threat_added`, `updated`, `cleared`, `data_stale`, `resynced`)
  and the state before and after. The first data after a restart or a lost
  connection is `resynced`, never a false `started` or `cleared`.
- **Alert notifications from those events, ready to import.** The
  `alert_notify_events` blueprint sends a Ukrainian or English message when an
  alert starts, the level rises or a threat is added, the alert ends, data goes
  stale or the connection returns. It sends nothing for the first data after a
  restart. The `test_notification` script runs the same actions with a «ТЕСТ»
  message, so you can check delivery without an alert.
- **Alert history for each region.** `ukraine_alarm_pro.get_history` returns
  past alerts with start, end, threat types and the highest air alert level.
  `ukraine_alarm_pro.get_summary` returns the count, total and longest duration
  for today or the last 7 days, day by day. History is kept for 90 days.
- **You can see whether an alert covers your whole region or only part of it.**
  The threat sensor gains `coverage` (`whole`, `partial`, `unrecognized`,
  `none`), `coverage_by_type` and `affected_regions`, the districts or hromadas
  that declared the alert.
- **Regions can be changed while the region list is unavailable.** The list is
  saved after every successful download and refreshed daily. A selected region
  missing from a new list is kept instead of being removed.
- **Integration icon** on the Integrations page (Home Assistant 2026.3 and later).

### 🐛 Fixed

- **One damaged record in the feed no longer clears active alerts.** The record
  was skipped or read as "no alerts". Now the whole update is rejected and the
  last known state is kept.
- **Alerts appear after startup even when the first request fails.** The startup
  request is retried every 60 s, backing off to 5 minutes. Before, nothing
  arrived until the alert map next changed.
- **An active alert no longer reads as clear for a moment when the server is
  slow.** A late reply could overwrite newer WebSocket data. Late replies are
  now discarded.
- **`binary_sensor.uap_data_stale` reflects the connection more accurately.** It
  no longer turns on for up to a minute while a healthy feed is quiet, and it
  turns off as soon as fresh data arrives.
- **A restart no longer loses the last few minutes of alert state.** The alert
  map is now also saved when Home Assistant stops.

### 🔧 Changed

- **Setup no longer aborts when the region list cannot be downloaded.** The form
  shows an error and you can try again.
- **Diagnostics show when data was last accepted and when the connection was
  last checked** as separate fields.

## [0.8.0] - 2026-09-08

### ✨ Added

- Per-region air alert level sensor with yellow/red levels and source reasons.
  Simultaneous levels are preserved, with red displayed first; other threat
  sensors keep their existing states. Level changes survive restarts.
- Optional yellow-to-red escalation action in the notification blueprint, with
  `level` and `reason` template variables. Update the imported blueprint separately.

### 🔧 Changed

- Air-level history records only changed local states or attributes, with bounded
  reasons and no periodic timestamps or long-term statistics.

## [0.7.1] - 2026-09-03

### 🐛 Fixed

- **A restored alert map renewed its own age.** `async_restore` deliberately
  leaves the push clock unset, because a restored map was not received — but
  the periodic save wrote it straight back with a fresh `saved_at`. An uplink
  that stayed down therefore kept re-stamping the same pre-outage map every
  five minutes, and the six-hour limit that is supposed to discard it never
  expired: the map outlived by days the restart it was only meant to bridge.
  Nothing is written back until a transport has actually confirmed it.
- **`active_alerts` was ordered by comparing timestamps as text.** The feed
  mixes whole-second and microsecond stamps inside the same second, and `Z`
  sorts after `.`, so an alert declared at the top of the second ranked as the
  newer one. The list is capped at 25 entries, so on a region carrying more
  than that the cap could drop the newest alert instead of the oldest.
  Declaration times are parsed before they are compared.

## [0.7.0] - 2026-09-02

### ✨ Added

- **`sensor.uap_<id>_alert_started` — when the alert was declared.** Both feeds
  stamp every alert with its declaration time and the integration was dropping
  it into an attribute string. As a timestamp entity it is correct on the first
  state after a restart and correct for an alert declared before the region was
  selected, which a duration counted from when Home Assistant noticed the alert
  is not. `unknown` while the region is quiet.
- **The alert map survives a restart.** It is written to `.storage` and
  republished at startup, so the region entities come up with the last known
  state instead of `unavailable` — the case that actually happens here is the
  power returning before the uplink. A stored map older than 6 hours is
  discarded rather than resurrected, and `binary_sensor.uap_data_stale` stays
  on until a transport really delivers, so a restored state is never reported
  as confirmed. The write is driven by a 5-minute interval rather than by the
  pushes themselves: `Store.async_delay_save` is a trailing debounce, and a map
  that keeps changing — which is what a mass raid looks like — would postpone
  the write forever (verified on the live feed: 12 consecutive changes, none
  more than ~2 minutes apart, and nothing on disk after 7 minutes).
- **An automation blueprint**, `blueprints/automation/ukraine_alarm_pro/alert_notify.yaml`,
  with an import link in the README. It triggers only on a real `off` → `on`
  transition, so a restart mid-raid does not re-announce it, and it is guarded
  by `binary_sensor.uap_data_stale`. Both actions get `region`, `threat`,
  `threat_types`, `started`, `started_local`, `duration` and a ready `message`.

### 🐛 Fixed

- **One declared alert was counted once per region it reached.** Alerts are
  deduplicated by the region they were found under, but an affected region
  repeats its ancestor's alert verbatim, so a raion-wide raid was counted again
  for every hromada below it that echoed it. Measured against the live feed on
  2026-09-02, Харківська область reported `active_alert_count: 12` for 10
  distinct alerts. The key is now the region that *declared* the alert.
- **`region_id` in `active_alerts` named the wrong region** — where the alert
  was found, not who declared it.
- **README.uk.md documented `region_ids`** on `sensor.uap_active_regions`, an
  attribute 0.6.2 removed.

### ⚠️ Breaking

- `active_alerts` entries changed shape: `region_id` is now the region that
  declared the alert (it used to be the region it was found under), and each
  entry gains `region_name`. The list is ordered newest declaration first, so
  the 25-entry cap drops the oldest rather than an arbitrary slice.
- `sensor.uap_<id>_threat` gains a constant `region_name` attribute. It costs
  bytes on a recorder row but never a row of its own, and it saves templates
  from parsing the friendly name.
- The config entry's diagnostics dump lists each active alert as an object
  (`type`, `declared_by`, `declared_by_name`, `since`) instead of a bare type
  string.

## [0.6.2] - 2026-09-02

### 🏗️ Packaging

- **Distributed as a release asset.** `hacs.json` now sets `zip_release` with
  `ukraine_alarm_pro.zip`, and a workflow builds that zip from the tag and
  attaches it to every published release (it fails if the manifest version and
  the tag disagree). HACS installs tagged versions instead of tracking the
  default branch, and the asset's download counter shows how many installs the
  integration actually has.

### 🐛 Fixed

- **Two entities wrote a recorder row on every country-wide map change.**
  Measured on a live recorder over 24 h with the WebSocket up the whole time:
  `binary_sensor.uap_data_stale` 744 rows and `sensor.uap_active_regions` 739,
  neither of which had anything new to say. Home Assistant stores a row when the
  state *or the attributes* differ, and both entities published a value that
  moves whenever any of Ukraine's regions goes on or off alert.

### ⚠️ Breaking

- `binary_sensor.uap_data_stale` no longer publishes a `last_update` attribute.
  It was the push clock, which moves every few seconds; the same value has its
  own entity, `sensor.uap_last_update`. Templates reading the attribute must
  point at that sensor instead.
- `sensor.uap_active_regions` no longer publishes a `region_ids` attribute. It
  was a ~66-entry list rewritten (state row and all) on every map change, even
  while the count itself sat still. The same breakdown is in the config entry's
  diagnostics download.

### 📝 Docs

- README: how to get "percentage of the day under alert" (today and rolling 7
  days) out of core's `history_stats`, and why the integration does not ship
  those sensors itself — `history_stats` reads the recorder history that already
  exists, so it is correct immediately, while an in-integration counter would
  have to start from zero.

## [0.6.1] - 2026-08-08

### 🐛 Fixed

- **`sensor.uap_last_update` stopped moving on a healthy feed.** 0.5.0 stopped
  the coordinator from notifying on an unchanged alert map and 0.5.1 stopped
  the staleness tick from republishing an unchanged verdict — together they
  took this sensor from ~34,000 recorder rows/day to zero, but
  `coordinator.last_push` keeps moving every couple of seconds, so the
  published state froze at the last alert-map change and a feed that was up
  the whole time was displayed as hours old (measured on the live recorder
  2026-08-08: 0 rows/h after 08:00). The staleness tick now republishes this
  sensor when the push clock enters a new minute — ~1,400 rows/day at worst,
  and the frontend renders a live "x minutes ago" from the static state in
  between. `binary_sensor.uap_data_stale` is unaffected: its state is the
  verdict, so it still publishes only on a transition.

## [0.6.0] - 2026-08-08

### ✨ Added

- **Deselecting a region now deletes its entities.** The region list has always
  been editable from **Settings → Devices & services → Ukraine Alarm Pro →
  Configure**, but Home Assistant keeps registry entries for entities a platform
  stopped creating: a removed region left `sensor.uap_<id>_threat` and
  `binary_sensor.uap_<id>_alert` behind as permanently unavailable entities that
  had to be hunted down in the entity registry by hand. Setup now purges the
  entities of regions that are no longer selected.

## [0.5.1] - 2026-08-08

### 🐛 Fixed

- **The staleness tick republished unchanged state every minute.** 0.5.0 stopped
  the coordinator from notifying entities on an unchanged alert map, but the
  60 s tick that ages the staleness verdict still called
  `async_write_ha_state()` unconditionally. Because `last_update` moves on every
  push, each tick landed a fresh recorder row — `binary_sensor.uap_data_stale`
  and `sensor.uap_last_update` were still writing ~1,700 rows/day each on a
  perfectly healthy feed (measured 2026-08-08). The tick now publishes only when
  the stale/healthy verdict actually changes.

## [0.5.0] - 2026-08-08

### 🐛 Fixed

- **Entities wrote state on every feed republish.** The alert feed resends the
  same alert map every ~2.6 s; each resend updated all entities, which put
  ~65,000 rows/day into the recorder database (measured 2026-08-07) —
  `sensor.uap_last_update` and `binary_sensor.uap_data_stale` alone accounted
  for it. The coordinator now compares the incoming alert map against the
  current one and only notifies entities when it actually changed. The
  liveness clock still advances on every push, so staleness detection is
  unchanged.

## [0.4.0] - 2026-07-26

### ✨ Added

- **`active_threat_types` attribute on the threat sensor.** Comma-separated
  list of every distinct active threat type for the region, most severe
  first (e.g. `artillery,air`). Empty string when no alert is active.

## [0.3.0] - 2026-07-25

### 🐛 Fixed

- **Alert state was blank for minutes after every restart.** The alert feed sends no
  history when it connects — it only publishes when something changes somewhere in the
  country, which was measured at over two minutes on a quiet day. The current alert map is
  now fetched right away, so the entities are populated a couple of seconds after startup.
- **A calm country could be mistaken for a broken connection.** The watchdog dropped the
  connection after 15 quiet minutes even when nothing was wrong. It now cross-checks the
  alert map first and only reconnects when the connection really did miss updates — and
  the cross-check itself keeps the data fresh, so `binary_sensor.uap_data_stale` no longer
  turns on during a quiet night.
- **A healthy connection could fall back to polling.** The server recycles long-lived
  connections (its access token lasts two hours); three of those recycles in a row were
  counted as failures and pushed the integration onto the slower polling fallback.
- **A feed response the integration cannot make sense of no longer reads as an all-clear.**
  An unexpected payload is now handled as a transport failure — it reconnects or falls back
  instead of silently clearing every region.

### ✨ Added

- **Ukrainian interface.** The configuration dialog, the options dialog, the repair message,
  the threat states and every entity name are now translated — Home Assistant picks the
  language from your profile. A Ukrainian README is available at
  [README.uk.md](README.uk.md).

### 🔧 Changed

- Entity names come from the translation files instead of being fixed English strings.
  Entity IDs are unchanged; names you set yourself are unaffected.
- `binary_sensor.uap_data_stale` reports the time of the last update instead of a
  seconds-since counter, which used to write a database row every minute forever. The age
  is still available on `sensor.uap_last_update` and in diagnostics.

## [0.2.0] - 2026-07-25

### 🐛 Fixed

- **Alerts declared below the selected region were invisible.** Alerts are published at
  whichever administrative level they were declared at, so an oblast entity stayed "no
  alert" while its raions were under an air raid — at the time of writing that affected 6
  of 29 oblasts simultaneously. Regions now also inherit alerts from their descendants.
  Existing configurations are upgraded automatically on the next restart.
- Duplicate alerts in the feed are no longer listed twice in the `active_alerts` attribute.
- A manual `homeassistant.update_entity` no longer raises an error in the log.
- The WebSocket read loop now reports a clean transport error instead of an unexpected
  internal error when the connection is closed underneath it.
- A malformed or self-referential region tree can no longer crash the configuration flow.
- Upgrading an older configuration no longer waits for the region endpoint during startup —
  it runs in the background, so an unreachable endpoint cannot slow down every restart.
- The watchdog no longer claims to restart the polling transport (it only ever restarted the
  WebSocket); while polling, it now reports that the feed itself is unavailable.

### ✨ Added

- **Feed watchdog.** A WebSocket that stays connected but stops publishing is now detected
  after 15 minutes and restarted, instead of serving a frozen alert map indefinitely.
- **`binary_sensor.uap_data_stale`** (diagnostic, problem class) — on when no update has
  arrived for 15 minutes, with the age of the last update in its attributes.
- **Repair issue** when the integration falls back to polling, cleared on recovery.
- **Options flow** — the monitored regions can be changed from *Configure* without removing
  and re-adding the integration.
- **Diagnostics download** with transport state, configured regions and active alerts.
- Unknown alert types are logged once with a warning so they can be mapped later.
- `sensor.uap_active_regions` now lists the counted regions in a `region_ids` attribute.
- Region sensors expose `active_alert_count`; the `active_alerts` list is capped at 25
  entries so a country-wide attack does not flood the recorder.

### 🔧 Changed

- Diagnostic entities (transport, last update, data stale) now report immediately after a
  restart instead of staying unavailable until the first alert update arrives.
- Background transport tasks are owned by the config entry, so Home Assistant cancels them
  on unload and waits for them at shutdown.
- Only one instance of the integration can be configured (previously enforced in the flow
  only).
- README rewritten: entity table, region-inheritance rules, reliability and troubleshooting.

## [0.1.2] - 2026-07-18

### 🐛 Fixed

- Transport mode changes reach the entities immediately, so the transport sensor no longer
  lags behind a fallback or recovery.

## [0.1.1] - 2026-07-18

### 🐛 Fixed

- Hardening of the transport supervisor: neither the WebSocket loop nor the polling
  fallback can die silently on an unexpected error.

## [0.1.0] - 2026-07-17

Initial release: keyless push alerts over the official alert map's WebSocket, polling
fallback via siren.pp.ua, per-region threat and alert entities, hub diagnostics.
