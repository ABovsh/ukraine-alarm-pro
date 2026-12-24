"""Virtual time, and Home Assistant lives around one alert service.

The real integration runs in a real Home Assistant. Only its HTTP session is
replaced, by the services of ``feed.py``. The event loop jumps to its next timer
whenever nothing else can run, so every retry, timeout and interval happens as
it would, and a quiet day takes a second or two.
"""

from __future__ import annotations

import asyncio
import contextlib
import copy
import logging
import random
import shutil
import sys
import tempfile
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from homeassistant import bootstrap, loader
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import CoreState, callback
from homeassistant.helpers import (
    area_registry,
    category_registry,
    device_registry,
    entity_registry,
    floor_registry,
    issue_registry,
    label_registry,
    restore_state,
    storage,
)
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from homeassistant.util.file import WriteError
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_test_home_assistant,
    mock_storage,
)

import custom_components

from .feed import TREE, Feed, tree_answer

DOMAIN = "ukraine_alarm_pro"
ENTRY_ID = "sim"
START = 1_800_000_000.0
_REGISTRIES = (
    area_registry, category_registry, device_registry, entity_registry,
    floor_registry, issue_registry, label_registry,
)
# The notification blueprints: a file, and the inputs that lead to an action.
NOTICES = {
    "alert_notify_events.yaml": {
        "on_started": "started", "on_cleared": "cleared", "on_escalation": "escalated",
        "on_stale": "data_stale", "on_resynced": "resynced",
    },
}


class Dice:
    """Random numbers for the retry delays, a row of its own for each loop.

    From one shared row a single extra poll would move the delays of the stream
    too, and the comparison with the last release would report luck as change.
    """

    def __init__(self, seed: int) -> None:
        self._seed = seed
        self._rows: dict[str, random.Random] = {}

    def random(self) -> float:
        loop = sys._getframe(1).f_code.co_name
        return self._rows.setdefault(loop, random.Random(f"{self._seed} {loop}")).random()


class Clock:
    """The one clock. ``skew`` is how wrong Home Assistant's wall clock is."""

    def __init__(self, start: float = START) -> None:
        self.start, self.offset, self.skew = start, 0.0, 0.0

    def monotonic(self) -> float:
        return 1000.0 + self.offset

    def time(self) -> float:
        return self.start + self.offset + self.skew

    @property
    def minutes(self) -> float:
        return round(self.offset / 60, 1)


class _Clocks:
    """Stand-ins for every way the code reads a clock; real outside a life."""

    clock: Clock | None = None
    real = (time.time, time.monotonic, dt_util.utcnow, dt_util.now)

    @classmethod
    def time(cls) -> float:
        return cls.real[0]() if cls.clock is None else cls.clock.time()

    @classmethod
    def monotonic(cls) -> float:
        return cls.real[1]() if cls.clock is None else cls.clock.monotonic()

    @classmethod
    def utcnow(cls) -> datetime:
        return cls.real[2]() if cls.clock is None else datetime.fromtimestamp(cls.clock.time(), UTC)

    @classmethod
    def now(cls, zone: Any = None) -> datetime:
        if cls.clock is None:
            return cls.real[3](zone)
        return datetime.fromtimestamp(cls.clock.time(), zone or dt_util.get_default_time_zone())


def take_over_clocks() -> None:
    """Replace the clocks, private copies included. Call before the integration loads."""
    fakes = dict(zip(map(id, _Clocks.real), (
        _Clocks.time, _Clocks.monotonic, _Clocks.utcnow, _Clocks.now), strict=True))
    places = [time, *(module for name, module in list(sys.modules.items()) if name.startswith("homeassistant"))]
    for module in places:
        for name, value in list(vars(module).items()):
            if id(value) in fakes and (module is not time or name in ("time", "monotonic")):
                setattr(module, name, fakes[id(value)])


class VirtualLoop(asyncio.SelectorEventLoop):
    """Jumps to the next timer when idle, but waits for real executor jobs."""

    def __init__(self, clock: Clock) -> None:
        self._clock, self._jobs = clock, 0
        super().__init__()
        real_select = self._selector.select

        def select(timeout: float | None = None):
            if timeout is not None and timeout <= 0:
                return real_select(timeout)
            if self._jobs or timeout is None:
                return real_select(0.02)
            events = real_select(0)
            if not events:
                clock.offset += timeout
            return events

        self._selector.select = select

    def time(self) -> float:
        return self._clock.monotonic()

    def run_in_executor(self, executor, func, *args):
        self._jobs += 1
        future = super().run_in_executor(executor, func, *args)
        future.add_done_callback(self._job_done)
        return future

    def _job_done(self, _future) -> None:
        self._jobs -= 1


class LogRecorder(logging.Handler):
    """Everything the integration logs at warning or above, and every error."""

    def __init__(self) -> None:
        super().__init__(logging.WARNING)
        self.rows: list[tuple[float, str, str]] = []

    def emit(self, record: logging.LogRecord) -> None:
        if record.levelno >= logging.ERROR or DOMAIN in record.name:
            text = record.getMessage()
            if record.exc_info:
                text += f" | {record.exc_info[1]!r}"
            self.rows.append((_Clocks.monotonic(), record.levelname, text))


class Subscription:
    """A card that is open on some dashboard and listens to one command."""

    def __init__(self, hass: Any, command: str, **data: Any) -> None:
        self.sent: list[Any] = []
        self.error: Any = None
        self.command, self.data = command, data
        everything = SimpleNamespace(access_all_entities=lambda _policy: True)
        connection = SimpleNamespace(
            subscriptions={}, user=SimpleNamespace(permissions=everything, is_admin=True),
            send_result=lambda _id, result=None: result is not None and self.sent.append(result),
            send_error=lambda *error: setattr(self, "error", error),
            send_message=lambda message: self.sent.append(message["event"]),
            async_handle_exception=lambda _msg, err: setattr(self, "error", err),
        )
        handler, schema = hass.data["websocket_api"][f"{DOMAIN}/{command}"]
        message = {"id": 1, "type": f"{DOMAIN}/{command}", **data}
        handler(hass, connection, schema(message) if schema else message)

    @property
    def last(self) -> Any:
        return self.sent[-1] if self.sent else None


class World:
    """One alert service, one config entry, any number of Home Assistant lives."""

    def __init__(self, clock: Clock, plan: dict[str, Any]) -> None:
        self.clock, self.plan = clock, plan
        self.feed = Feed(clock, plan)
        self.data = {"regions": {rid: self.stored(rid) for rid in plan["regions"]}}
        self.store: dict[str, Any] = {}
        # Whether the disk takes writes, and whether it gives back what it holds.
        self.disk = self.readable = True
        self.writes: list[tuple[float, str]] = []
        self.hass = self.entry = self._context = None
        self.log = LogRecorder()
        # (time, entity id, old state, new state) of the integration's entities.
        self.changes: list[tuple[float, str, Any, Any]] = []
        self.notices: list[tuple[float, dict[str, Any]]] = []
        self.on_change = lambda _entity_id: None
        self._order = random.Random(plan.get("seed", 0))
        self.map: Subscription | None = None
        self.nearby: dict[str, Subscription] = {}
        self._folder = tempfile.mkdtemp(prefix="uap-sim-")

    @staticmethod
    def stored(rid: str) -> dict[str, Any]:
        """A chosen region as the entry keeps it."""
        region = TREE[rid]
        return {"name": region.name, "ancestors": region.above, "descendants": region.below}

    # -- Home Assistant lives

    async def start(self) -> bool:
        self._context = async_test_home_assistant(load_registries=False, initial_state=CoreState.not_running)
        hass = self.hass = await self._context.__aenter__()
        hass.config.config_dir = self._folder
        setup = getattr(device_registry, "async_setup", None)
        if setup:
            setup(hass)
        for registry in _REGISTRIES:
            await registry.async_load(hass)
        await restore_state.async_load(hass)
        hass.data[bootstrap.DATA_REGISTRIES_LOADED] = None
        await hass.config.async_set_time_zone("Europe/Kyiv")
        hass.data.pop(loader.DATA_CUSTOM_COMPONENTS, None)
        self._replace_http()
        hass.bus.async_listen("state_changed", self._on_change)
        self.entry = MockConfigEntry(
            domain=DOMAIN, entry_id=ENTRY_ID, title="Ukraine Alarm Pro", data=self.data, version=1,
        )
        self.entry.add_to_hass(hass)
        self._draw_platform_order()
        await hass.config_entries.async_setup(ENTRY_ID)
        if self.plan.get("notify"):
            await self._add_automations()
        await hass.async_start()
        self._open_cards()
        return self.loaded

    def _draw_platform_order(self) -> None:
        """Platforms are set up in the order they happen to load; here the seed draws it."""
        forward = self.hass.config_entries.async_forward_entry_setups

        async def in_drawn_order(entry: Any, platforms: Any) -> None:
            platforms = sorted(platforms)
            self._order.shuffle(platforms)
            for platform in platforms:
                await forward(entry, [platform])

        self.hass.config_entries.async_forward_entry_setups = in_drawn_order

    def _open_cards(self) -> None:
        commands = self.hass.data.get("websocket_api", {})
        self.map, self.nearby = None, {}
        if f"{DOMAIN}/map/subscribe" in commands:
            self.map = Subscription(self.hass, "map/subscribe")
        if f"{DOMAIN}/nearby/subscribe" in commands:
            for rid in self.regions:
                self.nearby[rid] = Subscription(self.hass, "nearby/subscribe", region_id=rid)

    async def _add_automations(self) -> None:
        source = Path(custom_components.__path__[0]).parent / "blueprints/automation" / DOMAIN
        target = Path(self._folder) / "blueprints/automation" / DOMAIN
        if source.is_dir() and not target.exists():
            shutil.copytree(source, target)
        automations = []
        for name, inputs in NOTICES.items():
            if not (target / name).exists():
                continue
            text = (target / name).read_text(encoding="utf-8")
            entities = [f"event.uap_{rid}_event" for rid in self.regions]
            actions = {
                slot: [{"action": "sim.note", "data": {
                    "kind": kind, "region": "{{ region }}", "message": "{{ message }}",
                    "sent_for": "{{ payload.transition_id }}",
                }}]
                for slot, kind in inputs.items()
            }
            # Before 0.18.0 one automation watched one region.
            groups = [entities] if "multiple: true" in text else entities
            automations += [
                {"alias": f"{name} {number}", "use_blueprint": {
                    "path": f"{DOMAIN}/{name}", "input": {"event_entity": group, **actions}}}
                for number, group in enumerate(groups)
            ]
        self.hass.services.async_register(
            "sim", "note", lambda call: self.notices.append((self.clock.monotonic(), dict(call.data)))
        )
        if automations:
            assert await async_setup_component(self.hass, "automation", {"automation": automations})

    async def stop(self, *, crash: bool = False) -> None:
        """End this life; a crash keeps only what storage already held."""
        saved = copy.deepcopy(self.store) if crash else None
        self.data = dict(self.entry.data)
        await self.hass.async_stop(force=True)
        await self._context.__aexit__(None, None, None)
        if saved is not None:
            self.store.clear()
            self.store.update(saved)
        self.hass = None
        # A process that ended keeps no timers, no tasks and no sockets.
        ours = self.feed.timers
        for handle in list(asyncio.get_running_loop()._scheduled):
            if handle not in ours:
                handle.cancel()
        for task in asyncio.all_tasks():
            if task is not asyncio.current_task():
                task.cancel()
        self.feed.sockets.clear()
        self.feed.busy = 0
        await asyncio.sleep(0)

    async def reload(self) -> bool:
        return await self.hass.config_entries.async_reload(ENTRY_ID)

    async def choose(self, regions: list[str], submitting: Callable[[], None]) -> str:
        """Pick other regions in Configure; the answer of the form."""
        flows = self.hass.config_entries.options
        form = await flows.async_init(ENTRY_ID)
        if form["type"] != "form":
            return str(form.get("reason"))
        submitting()
        answer = await flows.async_configure(form["flow_id"], {"regions": regions})
        if answer["type"] == "form":
            flows.async_abort(form["flow_id"])
            return str(answer["errors"])
        await self.hass.async_block_till_done()
        self.data = dict(self.entry.data)
        return "saved"

    async def remove(self) -> None:
        await self.hass.config_entries.async_remove(ENTRY_ID)

    def _replace_http(self) -> None:
        dice = Dice(self.plan.get("seed", 0))
        for name, module in list(sys.modules.items()):
            if name.startswith(f"custom_components.{DOMAIN}"):
                if hasattr(module, "async_get_clientsession"):
                    module.async_get_clientsession = lambda *_a, **_k: self.feed
                if hasattr(module, "_RNG"):
                    module._RNG = dice

    @callback
    def _on_change(self, heard) -> None:
        entity_id = heard.data["entity_id"]
        if ".uap_" in entity_id:
            self.changes.append(
                (self.clock.monotonic(), entity_id, heard.data["old_state"], heard.data["new_state"])
            )
            self.on_change(entity_id)

    # -- the disk

    @contextlib.contextmanager
    def disk_drive(self):
        """Storage in memory, with a disk that can refuse."""
        with mock_storage(self.store):
            write, load = storage.Store._async_write_data, storage.Store._async_load

            async def _async_write_data(store, *args):
                if DOMAIN in store.key:
                    if not self.disk:
                        raise WriteError("no space left on device")
                    self.writes.append((self.clock.monotonic(), store.key))
                return await write(store, *args)

            async def _async_load(store):
                if DOMAIN in store.key and not self.readable and store.key in self.store:
                    raise OSError(5, "input/output error")
                return await load(store)

            storage.Store._async_write_data, storage.Store._async_load = _async_write_data, _async_load
            try:
                yield
            finally:
                storage.Store._async_write_data, storage.Store._async_load = write, load

    def save_tree(self) -> None:
        """The region list saved by an earlier life."""
        now = datetime.fromtimestamp(self.clock.time(), UTC).isoformat()
        self.store[f"{DOMAIN}.regions"] = {
            "version": 1, "minor_version": 1, "key": f"{DOMAIN}.regions",
            "data": {"schema": 1, "source": "", "fetched_at": now, "tree": tree_answer()},
        }

    def saved(self, what: str) -> dict[str, Any] | None:
        """What storage holds under a key that contains this word."""
        return next((row["data"] for key, row in self.store.items() if what in key and "beat" not in key), None)

    def retry_cards(self) -> None:
        """A card asks again some time after an error."""
        if self.map is not None and self.map.error:
            self.map = Subscription(self.hass, self.map.command)
        for rid, card in self.nearby.items():
            if card.error:
                self.nearby[rid] = Subscription(self.hass, card.command, **card.data)

    # -- what a person sees

    @property
    def loaded(self) -> bool:
        return self.hass is not None and self.entry.state is ConfigEntryState.LOADED

    @property
    def regions(self) -> list[str]:
        source = self.entry.data if self.entry is not None else self.data
        return list(source["regions"])

    def state(self, entity_id: str) -> Any:
        return None if self.hass is None else self.hass.states.get(entity_id)

    def value(self, entity_id: str) -> str | None:
        state = self.state(entity_id)
        return None if state is None else state.state

    def entities(self) -> dict[str, Any]:
        if self.hass is None:
            return {}
        return {
            state.entity_id: state for state in self.hass.states.async_all() if ".uap_" in state.entity_id
        }

    async def ask(self, service: str, **data: Any) -> dict[str, Any] | None:
        """The answer of one of the integration's actions; None before it existed."""
        if not self.loaded or not self.hass.services.has_service(DOMAIN, service):
            return None
        return await self.hass.services.async_call(DOMAIN, service, data, blocking=True, return_response=True)

    def issues(self) -> set[str]:
        return {issue for domain, issue in issue_registry.async_get(self.hass).issues if domain == DOMAIN}

    def tidy(self) -> None:
        shutil.rmtree(self._folder, ignore_errors=True)


def run_world(scenario, plan: dict[str, Any]) -> Any:
    """Run ``await scenario(world)`` in virtual time and return its result."""
    clock = _Clocks.clock = Clock(plan.get("start", START))
    loop = VirtualLoop(clock)
    asyncio.set_event_loop(loop)
    root, level = logging.getLogger(), logging.getLogger().level
    root.setLevel(logging.WARNING)
    world = None

    async def main():
        nonlocal world
        world = World(clock, plan)
        root.addHandler(world.log)
        with world.disk_drive():
            try:
                return await scenario(world)
            finally:
                if world.hass is not None:
                    with contextlib.suppress(Exception):
                        await world.stop()

    try:
        return loop.run_until_complete(main())
    finally:
        if world is not None:
            root.removeHandler(world.log)
            world.tidy()
        root.setLevel(level)
        for task in asyncio.all_tasks(loop):
            task.cancel()
        with contextlib.suppress(Exception):
            loop.run_until_complete(asyncio.sleep(0))
        loop.close()
        asyncio.set_event_loop(None)
        _Clocks.clock = None
