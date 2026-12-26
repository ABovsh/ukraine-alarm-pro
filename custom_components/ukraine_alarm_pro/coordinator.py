"""Push-based coordinator fed by the transport supervisor."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from dataclasses import asdict
from datetime import datetime
from typing import Any
from uuid import uuid4

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api.supervisor import MODE_WS
from .const import (
    CONF_REGIONS,
    COUNTRY_UNAVAILABLE_AFTER_SECONDS,
    DOMAIN,
    ISSUE_COUNTRY_FEED_UNAVAILABLE,
    ISSUE_FEED_UNAVAILABLE,
    RESTORE_MAX_AGE_SECONDS,
    SAVE_DELAY_SECONDS,
    SIGNAL_MAP,
    STALE_AFTER_SECONDS,
    STORAGE_VERSION,
    snapshot_confirmation_storage_key,
)
from .events import (
    EVENT_CLEARED,
    EVENT_LAUNCH,
    EVENT_STARTED,
    ORIGIN_BOOTSTRAP,
    ORIGIN_LIVE,
    ORIGIN_RECOVERY,
    SCHEMA_VERSION,
    AlertEventHub,
    EventListener,
    RegionState,
)
from .history import (
    HISTORY_STORAGE_VERSION,
    AlertHistory,
    heartbeat_storage_key,
    history_storage_key,
)
from .models import (
    Alert,
    CountryThreat,
    MigState,
    RegionView,
    Snapshot,
    ThreatLevel,
    parse_alert_levels,
    region_view,
)
from .regions import REGION_TREE_KEY
from .store import CheckedStore

_LOGGER = logging.getLogger(__name__)


def _may_be_the_same_flight(mig: MigState, known: MigState) -> bool:
    """A frame can leave out the airfield or the time: that is no other flight."""
    return mig.airfield in (known.airfield, "unknown") and mig.since in (known.since, "")


class AlarmCoordinator(DataUpdateCoordinator[Snapshot]):
    """Holds the latest snapshot; updates are pushed, never polled."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        supervisor,
        store: Store,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=None,
        )
        self.supervisor = supervisor
        self.last_push: datetime | None = None
        self.started_at = dt_util.utcnow()
        self._started_monotonic = time.monotonic()
        self._last_push_monotonic: float | None = None
        self._country_monotonic: float | None = None
        self._store = store
        self._confirmation_store = CheckedStore(
            hass,
            STORAGE_VERSION,
            snapshot_confirmation_storage_key(entry.entry_id),
            atomic_writes=True,
        )
        self._saved_active: tuple | None = None
        self._saved_generation: str | None = None
        self._saved_confirmed: datetime | None = None
        self.last_saved_at: datetime | None = None
        self._save_lock = asyncio.Lock()
        self._save_failed = False
        self._history_save_failed = False
        self.changed_regions: set[str] | None = None
        # The regions above and below each chosen one, and the reverse.
        self._around: dict[str, tuple[list[str], list[str]]] = {}
        self._dependents: dict[str, set[str]] = {}
        self._read_regions()
        # The regions of the entry as completed while it runs: no reload for these.
        self.completed_regions: dict[str, dict[str, Any]] | None = None
        self.percentages: dict[tuple[str, int], dict[str, Any]] = {}
        self._percentage_listeners: list = []
        self.journal_regions: frozenset[str] | None = None
        # Seconds since the restored map was last confirmed; None if none restored.
        self.restored_age: float | None = None
        self._health_listeners: list = []
        self._mig_monotonic: float | None = None
        self._mig: MigState | None = None
        self._mig_announced: MigState | None = None
        self._mig_event_listeners: list = []
        self._country: dict[str, CountryThreat] | None = None
        self._country_announced: dict[str, str] = {}
        self.country_last_transitions: dict[str, dict[str, Any]] = {}
        entry.async_on_unload(self.country_last_transitions.clear)
        self._country_event_listeners: list[EventListener] = []
        self._region_detail_listeners: list = []
        self._views: dict[str, RegionView] = {}
        self._views_of: Snapshot | None = None
        self.events = AlertEventHub()
        self.history = AlertHistory(
            CheckedStore(
                hass,
                HISTORY_STORAGE_VERSION,
                history_storage_key(entry.entry_id),
            ),
            heartbeat_store=CheckedStore(
                hass,
                HISTORY_STORAGE_VERSION,
                heartbeat_storage_key(entry.entry_id),
            ),
        )

    async def async_restore(self) -> None:
        """Publish the alert map the last run ended with, if it is recent.

        `last_push` deliberately stays unset: the map was restored, not
        received, so `binary_sensor.uap_data_stale` reports it as untrustworthy
        until a transport actually delivers. Entities still come up with the
        last known state instead of `unavailable`, which is what an automation
        reading them during a post-blackout restart needs.
        """
        try:
            stored = await self._store.async_load()
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning(
                "Alert snapshot unreadable — starting without cache: %s", err
            )
            return
        if not isinstance(stored, dict):
            return
        written = _stored_datetime(stored.get("saved_at"))
        if written is not None:
            self.last_saved_at = written
        confirmed = _stored_datetime(stored.get("confirmed_at", stored.get("saved_at")))
        generation = stored.get("generation")
        if isinstance(generation, str) and generation:
            try:
                checkpoint = await self._confirmation_store.async_load()
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("Snapshot confirmation unreadable: %s", err)
            else:
                if isinstance(checkpoint, dict):
                    if checkpoint.get("generation") == generation:
                        confirmed = _stored_datetime(checkpoint.get("confirmed_at")) or confirmed
                    elif written is not None and confirmed is not None:
                        # Fall back to the map's own stamp, bounded by its actual
                        # reception in case the map was written after a feed outage.
                        confirmed = min(written, confirmed)
        if confirmed is None:
            return
        age = (dt_util.utcnow() - confirmed).total_seconds()
        if not 0 <= age <= RESTORE_MAX_AGE_SECONDS:
            _LOGGER.debug("Stored alert map is %.0fs old — starting blank", age)
            return
        snap = _snapshot_from_store(stored)
        if snap is None:
            return
        if isinstance(generation, str) and generation:
            self._saved_active = (snap.signature, snap.names)
            self._saved_generation = generation
            self._saved_confirmed = confirmed
        self.restored_age = age
        _LOGGER.debug("Restored the alert map saved %.0fs ago", age)
        self.async_set_updated_data(snap)

    @callback
    def _store_data(
        self, snap: Snapshot | None = None, confirmed: datetime | None = None
    ) -> dict[str, Any]:
        snap = snap or self.data
        return {
            "saved_at": dt_util.utcnow().isoformat(),
            "confirmed_at": (confirmed or self.last_push).isoformat(),
            "regions": {
                rid: [asdict(alert) for alert in alerts]
                for rid, alerts in snap.regions.items()
                if alerts
            }
            if snap is not None
            else {},
            "names": dict(snap.names) if snap is not None else {},
        }

    async def async_save_now(self, _now: datetime | None = None, *, final: bool = False) -> None:
        """Persist changed content or a new five-minute confirmation checkpoint.

        The final save before an unload or a stop keeps the last confirmation
        however recent it is: a restored map that looks older than it is loses
        to the older copy that the HTTP cache still serves.

        Driven by a fixed interval and by unload — deliberately NOT by the push
        path. `Store.async_delay_save` is a trailing debounce: every call moves
        the pending write further out, and the country-wide map changes every
        couple of minutes during a mass raid, so saving on change postponed the
        write indefinitely and nothing ever reached the disk — precisely during
        the event this exists for.

        A map that no transport has confirmed is never written back. It can only
        be one we restored, and re-saving it would renew its `saved_at`: an
        uplink that stays down would keep re-stamping the same pre-outage map
        every interval, and `RESTORE_MAX_AGE_SECONDS` would never expire it.
        """
        async with self._save_lock:
            snap = self.data
            confirmed = self.last_push
            if snap is None or confirmed is None:
                return
            active = (snap.signature, snap.names)
            generation = self._saved_generation
            unchanged = generation is not None and active == self._saved_active
            if unchanged and self._saved_confirmed is not None:
                unsaved = (confirmed - self._saved_confirmed).total_seconds()
                if unsaved == 0 or (not final and 0 < unsaved < SAVE_DELAY_SECONDS):
                    return
            try:
                if unchanged:
                    await self._confirmation_store.async_save({
                        "generation": generation,
                        "confirmed_at": confirmed.isoformat(),
                    })
                else:
                    generation = uuid4().hex
                    stored = self._store_data(snap, confirmed)
                    stored["generation"] = generation
                    await self._store.async_save(stored)
                    self._saved_generation = generation
                    self._saved_active = active
                    self.last_saved_at = dt_util.utcnow()
            except Exception as err:  # noqa: BLE001
                log = _LOGGER.debug if self._save_failed else _LOGGER.warning
                log("Could not save alert snapshot; will retry: %s", err)
                self._save_failed = True
                return
            self._saved_confirmed = confirmed
            self._save_failed = False

    async def _async_update_data(self) -> Snapshot:
        """Serve the pushed snapshot back.

        Data arrives over the transport, never by polling, but HA can still
        route a manual `homeassistant.update_entity` here; without this the
        base class raises NotImplementedError and marks the update failed.
        """
        if self.data is None:
            raise UpdateFailed("no alert snapshot received yet")
        return self.data

    def handle_snapshot(self, snap: Snapshot) -> None:
        # Unchanged maps move liveness and journal confirmation only. HA
        # compares state AND attributes before emitting state_changed; skipping
        # callbacks also avoids aggregation/serialization work before that check.
        was_stale = self.is_stale
        previous_country = self._country if self._ws_value_is_fresh(self._country_monotonic) else None
        if was_stale:
            self._mig = None
            self._country = None
            self.history.mark_gap(self._regions)
        now = dt_util.utcnow()
        monotonic = time.monotonic()
        clock_jump = (
            self.last_push is not None
            and self._last_push_monotonic is not None
            and abs(
                (now - self.last_push).total_seconds()
                - (monotonic - self._last_push_monotonic)
            )
            > 60
        )
        if clock_jump:
            self.history.mark_gap(self._regions)
        self.last_push = now
        self._last_push_monotonic = monotonic
        country_updated = self._update_country_fields(snap, monotonic)
        old = self.data
        sources = set(snap.signature) | set(old.signature if old else {})
        changed_sources = {
            rid
            for rid in sources
            if old is None or snap.signature.get(rid) != old.signature.get(rid)
        }
        names = set(snap.names) | set(old.names if old else {})
        changed_sources.update(
            rid
            for rid in names
            if old is None or snap.names.get(rid) != old.names.get(rid)
        )
        affected = (
            set(self._regions)
            if old is None or was_stale
            else set().union(
                *(self._dependents.get(rid, set()) for rid in changed_sources)
            )
        )
        changed = old is None or bool(changed_sources)
        self.history.confirm(self._regions, self.last_push)
        for rid in affected:
            self._views.pop(rid, None)
        self._views_of = snap
        self.changed_regions = None if was_stale else affected
        if changed:
            self.async_set_updated_data(snap)
        else:
            # Keep precise service fields for diagnostics/storage, without
            # invalidating unaffected RegionViews or notifying entities.
            self.data = snap
            # Explicit clear records can change map availability even when
            # the active declarations are unchanged. Do not notify entities.
            if not was_stale and old.regions.keys() != snap.regions.keys():
                async_dispatcher_send(self.hass, SIGNAL_MAP)
        if was_stale and not changed:
            # Regaining freshness is news even when the map is unchanged: the
            # health entities must not wait for their minute tick. HA drops
            # the identical region states, so this costs no region rows.
            self.async_update_listeners()
        elif not changed and country_updated:
            # Health entities compare their publish keys, including recovery
            # with the same value after the country feed expired.
            for listener in tuple(self._health_listeners):
                listener()
        self._publish_events(was_stale=was_stale, changed=changed)
        if clock_jump or affected:
            self.async_update_percentages(region_ids=None if clock_jump else affected)
        self.changed_regions = None
        if snap.mig is not None and self._mig is not None:
            self._publish_mig_event(self._mig, launch_known=snap.mig_launch_known)
        if snap.country is not None and self.supervisor.mode == MODE_WS:
            self._publish_country_events(snap.country, previous_country or {})
        if was_stale:
            ir.async_delete_issue(self.hass, DOMAIN, ISSUE_FEED_UNAVAILABLE)

    def _update_country_fields(self, snap: Snapshot, received: float) -> bool:
        """Store fresh fields before listeners read this snapshot. HTTP has neither."""
        changed = False
        if (mig := snap.mig) is not None:
            previous = self.mig_state
            if (
                not snap.mig_launch_known
                and previous is not None
                and previous.status == "launch"
                and _may_be_the_same_flight(mig, previous)
            ):
                mig = previous
            changed = mig != previous
            self._mig = mig
            self._mig_monotonic = received
        if snap.country is not None and self.supervisor.mode == MODE_WS:
            changed |= (
                snap.country != self._country
                or not self._ws_value_is_fresh(self._country_monotonic)
            )
            self._country = snap.country
            if snap.country:  # An empty object carries no country data to be fresh.
                self._country_monotonic = received
                ir.async_delete_issue(self.hass, DOMAIN, ISSUE_COUNTRY_FEED_UNAVAILABLE)
        return changed

    @callback
    def _publish_mig_event(self, mig: MigState, *, launch_known: bool) -> None:
        """Publish a transition after its sensor state is up to date.

        The first status of a run is no transition: a flight already under way
        at start-up must not be announced again after every restart.
        """
        announced = self._mig_announced
        if (
            announced is not None and announced.status == "launch" and not launch_known
            and _may_be_the_same_flight(mig, announced)
        ):
            # The same flight without its launch flag: the launch stays announced.
            return
        self._mig_announced = mig
        if announced is None or announced.status == mig.status:
            return
        # A launch flag going down mid-flight is not a new take-off.
        if announced.status == "launch" and mig.status == "takeoff":
            return
        event_type = "cleared" if mig.status == "none" else mig.status
        for listener in tuple(self._mig_event_listeners):
            listener(event_type, {"airfield": mig.airfield, "since": mig.since})

    @callback
    def _publish_country_events(
        self, country: dict[str, CountryThreat], previous_country: dict[str, CountryThreat]
    ) -> None:
        """Announce observed status changes after updating the sensors."""
        for key, current in country.items():
            previous = self._country_announced.get(key)
            self._country_announced[key] = current.status
            if previous is None or previous == current.status:
                continue
            event_type = {
                "none": EVENT_CLEARED,
                "active": EVENT_STARTED,
                "launch": EVENT_LAUNCH,
            }[current.status]
            # A launch flag dropping while a threat persists is not a new start.
            if previous == "launch" and current.status == "active":
                event_type = None
            origin = ORIGIN_LIVE if key in previous_country else ORIGIN_RECOVERY
            try:
                datetime.fromisoformat(current.since)
            except ValueError:
                timestamp_usable = False
            else:
                timestamp_usable = True
            self.country_last_transitions[key] = {
                "previous": previous,
                "current": current.status,
                "timestamp_usable": timestamp_usable,
                "event_type": event_type,
                "origin": origin,
                "observed_at": dt_util.utcnow().isoformat(),
            }
            if event_type is None:
                continue
            payload = {
                "schema_version": SCHEMA_VERSION,
                "threat": key,
                "previous": previous,
                "current": current.status,
                "since": current.since,
                "origin": origin,
            }
            for listener in tuple(self._country_event_listeners):
                listener(event_type, payload)

    def add_country_event_listener(self, listener: EventListener) -> Callable[[], None]:
        self._country_event_listeners.append(listener)
        return lambda: self._country_event_listeners.remove(listener)

    @property
    def mig_state(self) -> MigState | None:
        """Known only on a live WebSocket; polling carries no MiG data."""
        return self._mig if self._ws_value_is_fresh(self._mig_monotonic) else None

    def country_state(self, key: str) -> CountryThreat | None:
        """Like the MiG: known only on a live WebSocket with fresh data."""
        if self._country is None or not self._ws_value_is_fresh(self._country_monotonic):
            return None
        return self._country.get(key)

    def _ws_value_is_fresh(self, received: float | None) -> bool:
        return (
            self.supervisor.mode == MODE_WS
            and not self.is_stale
            and received is not None
            and time.monotonic() < received + COUNTRY_UNAVAILABLE_AFTER_SECONDS
        )

    def add_mig_event_listener(self, listener):
        self._mig_event_listeners.append(listener)
        return lambda: self._mig_event_listeners.remove(listener)

    @callback
    def _publish_events(self, *, was_stale: bool, changed: bool) -> None:
        """Turn the accepted snapshot into region events, after the states.

        The first snapshot of a run and the first after a gap are resyncs, not
        live transitions: what happened in between was not observed.
        """
        if not self.events.bootstrapped:
            origin = ORIGIN_BOOTSTRAP
        elif was_stale or self.events.stale_announced:
            origin = ORIGIN_RECOVERY
        elif changed:
            origin = ORIGIN_LIVE
        else:
            return
        states = {}
        for rid, info in self._regions.items():
            if (
                origin == ORIGIN_LIVE
                and self.changed_regions is not None
                and rid not in self.changed_regions
            ):
                continue
            view = self.region_view(rid)
            if view is not None:
                states[rid] = (info["name"], RegionState.from_view(view))
        self.events.accept(
            states, origin=origin, observed_at=self.last_push.isoformat()
        )

    @callback
    def async_check_stale(self, _now: datetime | None = None) -> None:
        """Announce once that the data went stale; the alert state is kept."""
        before = self.history.version
        if self.is_stale:
            async_dispatcher_send(self.hass, SIGNAL_MAP)
            self.history.mark_gap(self._regions)
            self.events.announce_stale(
                {rid: info["name"] for rid, info in self._regions.items()},
                observed_at=dt_util.utcnow().isoformat(),
            )
        self._async_report_feed_health()
        if self.history.version != before:
            self.async_update_percentages()

    @callback
    def _async_report_feed_health(self) -> None:
        """Raise a repair issue only when no source delivers alert data.

        Polling after a WebSocket failure still delivers alerts, so it is no
        problem for the user. Before the first snapshot, the start-up grace
        period counts as the window instead of a push that never happened.
        """
        reference = (
            self._last_push_monotonic
            if self._last_push_monotonic is not None
            else self._started_monotonic
        )
        now = time.monotonic()
        no_feed = now - reference > STALE_AFTER_SECONDS
        last_country = self._country_monotonic
        country_reference = self._started_monotonic if last_country is None else last_country
        # With no data at all, the general issue says enough.
        no_country = not no_feed and now >= country_reference + COUNTRY_UNAVAILABLE_AFTER_SECONDS
        for issue_id, active in (
            (ISSUE_FEED_UNAVAILABLE, no_feed),
            (ISSUE_COUNTRY_FEED_UNAVAILABLE, no_country),
        ):
            if active:
                ir.async_create_issue(
                    self.hass,
                    DOMAIN,
                    issue_id,
                    is_fixable=False,
                    severity=ir.IssueSeverity.WARNING,
                    translation_key=issue_id,
                )
            else:
                ir.async_delete_issue(self.hass, DOMAIN, issue_id)

    async def async_flush_history(self, _now: datetime | None = None) -> None:
        """Persist the journal; a failed write stays pending for the next try."""
        try:
            await self.history.async_flush()
        # Disk trouble must not break the periodic timer or unload.
        except Exception as err:  # noqa: BLE001
            log = _LOGGER.debug if self._history_save_failed else _LOGGER.warning
            log("Could not save the alert history; will retry: %s", err)
            self._history_save_failed = True
        else:
            self._history_save_failed = False
            if self.history.recovered:
                # The journal unreadable at setup was loaded and this session
                # added to it: last clears and shares may have moved.
                self.history.recovered = False
                self.async_update_percentages()

    @property
    def _regions(self) -> dict[str, dict[str, Any]]:
        return self.config_entry.data.get(CONF_REGIONS, {})

    def _read_regions(self) -> None:
        self._around = {
            rid: (info.get("ancestors", []), info.get("descendants", []))
            for rid, info in self._regions.items()
        }
        self._dependents = {}
        for rid, (ancestors, descendants) in self._around.items():
            for source in (rid, *ancestors, *descendants):
                self._dependents.setdefault(source, set()).add(rid)

    @callback
    def async_regions_completed(self) -> None:
        """The entry has learnt of districts it lacked: show their alerts from now on.

        Without a reload, which would make every region start anew and an alert
        of that moment pass for one that was already there. What a completed
        region said before is no evidence, so its journal has a gap here.
        """
        before = self._around
        self._read_regions()
        completed = {rid for rid, around in self._around.items() if around != before.get(rid)}
        self.async_tree_changed()
        if not self.events.bootstrapped or self.is_stale:
            return  # The next map is reported as a recovery anyway.
        self.history.mark_gap(completed)
        states = {
            rid: (self._regions[rid]["name"], RegionState.from_view(view))
            for rid in completed if (view := self.region_view(rid)) is not None
        }
        self.events.accept(
            states, origin=ORIGIN_RECOVERY, observed_at=dt_util.utcnow().isoformat()
        )
        self.async_update_percentages(region_ids=completed)

    def region_view(self, region_id: str) -> RegionView | None:
        """The region's aggregated alerts, computed once per accepted map.

        Six entities per region read it on every update; aggregating in each
        getter repeated the same work six times. Region trees only change
        through a reload, which builds a new coordinator, or async_tree_changed.
        """
        snap = self.data
        if snap is None or region_id not in self._around:
            return None
        ancestors, descendants = self._around[region_id]
        if snap is not self._views_of:
            self._views = {}
            self._views_of = snap
        view = self._views.get(region_id)
        if view is None:
            view = self._views[region_id] = region_view(
                snap, region_id, ancestors, descendants,
                self._children(region_id, descendants),
            )
        return view

    @callback
    def async_tree_changed(self) -> None:
        """Coverage was judged by another tree, or by none: judge it again."""
        self._views = {}
        self.async_update_listeners()

    def _children(self, region_id: str, descendants) -> dict[str, list[str]] | None:
        """Direct children by region, or None when the tree cannot vouch for them.

        A tree that lost a saved region may have lost others: "every district
        is under alert" would then be a guess, so coverage stays partial.
        """
        tree = self.hass.data.get(REGION_TREE_KEY)
        if not tree or region_id not in tree or any(rid not in tree for rid in descendants):
            return None
        return {
            rid: tree[rid]["children"]
            for rid in (region_id, *tree[region_id]["descendants"])
        }

    def alert_in_selected_regions(self) -> bool:
        """Any configured region under alert; the watchdog then checks sooner."""
        for rid in self._regions:
            view = self.region_view(rid)
            if view is not None and view.threat is not ThreatLevel.NONE:
                return True
        return False

    def handle_mode_change(self, mode: str) -> None:
        """Refresh entities immediately so the transport sensor never lags."""
        if mode != MODE_WS:
            self._mig = None
            self._country = None
        self.async_update_listeners()

    @property
    def seconds_since_push(self) -> float | None:
        """Age of the newest snapshot, or None if nothing arrived yet."""
        if self.last_push is None:
            return None
        if self._last_push_monotonic is None:
            return None
        return max(0, time.monotonic() - self._last_push_monotonic)

    @property
    def is_stale(self) -> bool:
        """True when the feed went quiet — displayed state can't be trusted."""
        age = self.seconds_since_push
        return age is None or age > STALE_AFTER_SECONDS

    def add_percentage_listener(self, listener):
        self._percentage_listeners.append(listener)
        return lambda: self._percentage_listeners.remove(listener)

    def add_health_listener(self, listener):
        self._health_listeners.append(listener)
        return lambda: self._health_listeners.remove(listener)

    def add_region_detail_listener(self, listener):
        self._region_detail_listeners.append(listener)
        return lambda: self._region_detail_listeners.remove(listener)

    @callback
    def async_update_listeners(self) -> None:
        """Publish freshness and region details before alert-triggered actions."""
        for listener in tuple(self._health_listeners):
            listener()
        for listener in tuple(self._region_detail_listeners):
            listener()
        super().async_update_listeners()
        async_dispatcher_send(self.hass, SIGNAL_MAP)

    @callback
    def async_update_percentages(
        self, _now: datetime | None = None, *, region_ids=None
    ) -> None:
        now = dt_util.utcnow()
        for rid in self._regions if region_ids is None else region_ids:
            for seconds, result in self.history.rolling_pair(rid, now=now).items():
                self.percentages[(rid, seconds)] = result
                result["calculated_at"] = now.isoformat()
        # Journal listeners of other regions skip their scan; None means all.
        self.journal_regions = None if region_ids is None else frozenset(region_ids)
        try:
            for listener in tuple(self._percentage_listeners):
                listener()
        finally:
            self.journal_regions = None


def _stored_datetime(value: Any) -> datetime | None:
    """Read an offset-aware timestamp from a storage record."""
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def _snapshot_from_store(stored: dict[str, Any]) -> Snapshot | None:
    """Rebuild a snapshot from disk, ignoring anything malformed."""
    raw = stored.get("regions")
    if not isinstance(raw, dict):
        return None
    regions: dict[str, list[Alert]] = {}
    for rid, alerts in raw.items():
        if not isinstance(alerts, list):
            continue
        regions[str(rid)] = [
            Alert(
                type=str(a.get("type", "")),
                last_update=str(a.get("last_update", "")),
                region_id=str(a.get("region_id", "")),
                region_type=str(a.get("region_type", "")),
                levels=parse_alert_levels(a.get("levels"), stored=True),
            )
            for a in alerts
            if isinstance(a, dict)
        ]
    names = stored.get("names")
    return Snapshot(
        regions=regions,
        names={str(k): str(v) for k, v in names.items()}
        if isinstance(names, dict)
        else {},
    )
