"""The whole country at oblast level, for the card's map section.

Computed on request from the map the integration already holds and pushed to
subscribed cards over the WebSocket API: no entity, no attribute and nothing
in the recorder.
"""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .api.errors import TransportError
from .const import DOMAIN, SIGNAL_MAP
from .models import Alert, Snapshot, air_alert_levels
from .regions import _async_load_cache, async_get_region_tree

_LOGGER = logging.getLogger(__name__)
_LOGGED_UNLOCATABLE: set[str] = set()

# The tree's test region is never on a map.
SKIP = frozenset({"0"})


def _level(found: list[Alert]) -> str:
    if not found:
        return "none"
    air = air_alert_levels(found)
    for level in ("red", "yellow"):
        if level in air:
            return level
    # Shelling, street fights or an air alert without a published level.
    return "alert"


def _tile_of(tree: dict[str, dict[str, Any]], region_id: str) -> str | None:
    info = tree.get(region_id)
    if info is None:
        return None
    top = info["ancestors"][-1] if info["ancestors"] else region_id
    return top if top in tree and top not in SKIP else None


def country_tiles(snap: Snapshot | None, tree: dict[str, dict[str, Any]]) -> list[dict[str, str]]:
    """Keep each top-level region independent, including cities beside oblasts."""
    # Copies normally follow their declaration. With an older cached tree,
    # the container can still locate a newly introduced declaring region.
    by_tile: dict[str, list[Alert]] = {}
    if snap is not None:
        for container, alerts in snap.active.items():
            for alert in alerts:
                top = _tile_of(tree, alert.region_id)
                if alert.region_id not in tree and alert.region_id not in SKIP:
                    top = _tile_of(tree, container)
                    if top is None and alert.region_id not in _LOGGED_UNLOCATABLE:
                        _LOGGED_UNLOCATABLE.add(alert.region_id)
                        _LOGGER.debug(
                            "Skipping map alert declared in unknown region %s under unlocatable region %s",
                            alert.region_id, container,
                        )
                if top is not None:
                    by_tile.setdefault(top, []).append(alert)
    tiles = []
    for tile, info in tree.items():
        if info["ancestors"] or tile in SKIP:
            continue
        found = by_tile.get(tile, [])
        level = _level(found)
        whole = _level([alert for alert in found if alert.region_id == tile])
        coverage = "none"
        if found:
            coverage = "whole" if whole != "none" else "partial"
        item = {
            "id": tile,
            "name": info["name"],
            "level": level,
            "coverage": coverage,
        }
        # Coverage describes any threat. A higher local level must not
        # overwrite the level declared for the whole region on the map.
        if whole != "none" and whole != level:
            item["whole_level"] = whole
        tiles.append(item)
    return sorted(tiles, key=lambda tile: (len(tile["id"]), tile["id"]))


async def _async_tree(hass: HomeAssistant) -> dict[str, dict[str, Any]]:
    """The saved tree first: a page load must not wait for the network."""
    cached = await _async_load_cache(hass)
    if cached is not None:
        return cached[0]
    flat, _ = await async_get_region_tree(hass)
    return flat


def _snapshot(hass: HomeAssistant) -> Snapshot | None:
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED and not entry.runtime_data.is_stale:
            return entry.runtime_data.data
    return None


def _usable(snap: Snapshot, tree: dict[str, dict[str, Any]]) -> bool:
    # Every region with an alert is in `regions`: if none of them can be
    # placed, the map would read as quiet while an alert is live.
    return any(_tile_of(tree, rid) is not None for rid in snap.regions)


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/map/subscribe",
    vol.Optional("region_id"): cv.string,
})
@websocket_api.async_response
async def _websocket_map(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    try:
        tree = await _async_tree(hass)
    except TransportError:
        connection.send_error(msg["id"], "region_tree_unavailable", "The region tree is unavailable")
        return
    own = _tile_of(tree, msg["region_id"]) if "region_id" in msg else None
    sent: dict[str, Any] | None = None

    @callback
    def push() -> None:
        nonlocal sent
        snap = _snapshot(hass)
        # An empty snapshot or a quiet snapshot without any known tiles
        # cannot substantiate an all-clear.
        if snap is not None and not _usable(snap, tree):
            snap = None
        payload = {"tiles": country_tiles(snap, tree), "available": snap is not None}
        if payload == sent:
            return
        sent = payload
        connection.send_message(websocket_api.event_message(msg["id"], {**payload, "own": own}))

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(hass, SIGNAL_MAP, push)
    connection.send_result(msg["id"])
    push()


@callback
def async_register_map(hass: HomeAssistant) -> None:
    """Register the map subscription command."""
    websocket_api.async_register_command(hass, _websocket_map)
