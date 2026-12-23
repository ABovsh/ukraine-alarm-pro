"""The whole country at oblast level, for the card's map section.

Computed on request from the map the integration already holds and pushed to
subscribed cards over the WebSocket API: no entity, no attribute and nothing
in the recorder.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.util import dt as dt_util

from .api.errors import TransportError
from .const import CONF_REGIONS, DOMAIN, SIGNAL_MAP
from .models import (
    Alert,
    Snapshot,
    air_alert_levels,
    declared_at,
    fully_covered,
    region_alerts,
)
from .neighbours import NEIGHBOURS
from .regions import REGION_TREE_KEY, async_get_region_tree, async_load_saved_tree

_LOGGER = logging.getLogger(__name__)
_LOGGED_UNLOCATABLE: set[str] = set()

# The tree's test region is never on a map.
SKIP = frozenset({"0"})
# Front-line districts stay under artillery alerts for months: no news to anyone.
NEARBY_MAX_AGE = timedelta(hours=24)


def _level(found: list[Alert]) -> str:
    if not found:
        return "none"
    air = air_alert_levels(found)
    for level in ("red", "yellow"):
        if level in air:
            return level
    # Shelling, street fights or an air alert without a published level.
    return "alert"


_RANK = {"none": 0, "alert": 1, "yellow": 2, "red": 3}


def _state(
    region_id: str, found: list[Alert], tree: dict[str, dict[str, Any]]
) -> dict[str, str]:
    """One region's highest level and how much of it that alert covers.

    An alert in every district is an alert in the whole region: the official
    map declares most oblast-wide alerts district by district.
    """
    level = _level(found)
    if level == "none":
        return {"level": level, "coverage": "none"}
    # The highest level that all of the region is under, at least.
    declared: dict[str, list[Alert]] = {}
    for alert in found:
        declared.setdefault(alert.region_id, []).append(alert)
    levels = {rid: _RANK[_level(alerts)] for rid, alerts in declared.items()}
    children = {rid: tree[rid].get("children", ()) for rid in (
        region_id, *tree[region_id].get("descendants", ()))}
    whole = next((
        name for name in ("red", "yellow", "alert")
        if fully_covered(region_id, {r for r, v in levels.items() if v >= _RANK[name]}, children)
    ), "none")
    state = {"level": level, "coverage": "partial" if whole == "none" else "whole"}
    # A higher local level must not overwrite the level of the whole region.
    if whole not in ("none", level):
        state["whole_level"] = whole
    return state


def _districts(
    tile: str, found: list[Alert], tree: dict[str, dict[str, Any]]
) -> list[dict[str, str]] | None:
    """Every district's own state, or None when an alert has no known district."""
    children = tree[tile].get("children")
    if not children:
        return None
    own = [alert for alert in found if alert.region_id == tile]
    below: dict[str, list[Alert]] = {}
    for alert in found:
        if alert.region_id == tile:
            continue
        path = [alert.region_id, *tree.get(alert.region_id, {}).get("ancestors", ())]
        if len(path) < 2 or path[-1] != tile:
            return None
        below.setdefault(path[-2], []).append(alert)
    if not below.keys() <= set(children):
        return None
    result = []
    for rid in children:
        # The oblast's own alert is in force in each of its districts.
        inherited = [replace(alert, region_id=rid) for alert in own]
        state = _state(rid, inherited + below.get(rid, []), tree)
        result.append({"id": rid, "name": tree[rid]["name"], **state})
    return sorted(result, key=lambda item: (len(item["id"]), item["id"]))


def _tile_of(tree: dict[str, dict[str, Any]], region_id: str) -> str | None:
    info = tree.get(region_id)
    if info is None or region_id in SKIP:
        return None
    top = info["ancestors"][-1] if info["ancestors"] else region_id
    return top if top in tree and top not in SKIP else None


def _own(tree: dict[str, dict[str, Any]], region_id: str | None) -> dict[str, str | None]:
    """The card's region on the map: its tile and, below an oblast, its district."""
    tile = _tile_of(tree, region_id) if region_id is not None else None
    own: dict[str, str | None] = {"own": tile}
    if tile is not None and region_id != tile:
        district = [region_id, *tree[region_id]["ancestors"]][-2]
        if district in tree[tile].get("children", ()):
            own["own_district"] = district
    return own


def country_payload(snap: Snapshot | None, tree: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Place alerts and determine map availability in the same pass."""
    # Copies normally follow their declaration. With an older cached tree,
    # the container can still locate a newly introduced declaring region.
    by_tile: dict[str, list[Alert]] = {}
    available = False
    incomplete = False
    if snap is not None:
        for container, alerts in snap.regions.items():
            container_tile = _tile_of(tree, container)
            if not alerts and container_tile is not None:
                available = True
            for alert in alerts:
                if alert.region_id in SKIP:
                    continue
                top = _tile_of(tree, alert.region_id) or container_tile
                if top is None:
                    incomplete = True
                    if alert.region_id not in _LOGGED_UNLOCATABLE:
                        _LOGGED_UNLOCATABLE.add(alert.region_id)
                        _LOGGER.debug(
                            "Skipping map alert declared in unknown region %s under unlocatable region %s",
                            alert.region_id, container,
                        )
                    continue
                by_tile.setdefault(top, []).append(alert)
                available = True
    tiles = []
    for tile, info in tree.items():
        if info["ancestors"] or tile in SKIP:
            continue
        found = by_tile.get(tile, [])
        item = {"id": tile, "name": info["name"], **_state(tile, found, tree)}
        # Only an uneven oblast needs its districts drawn.
        if (item["coverage"] == "partial" or "whole_level" in item) and (
            districts := _districts(tile, found, tree)
        ):
            item["districts"] = districts
        tiles.append(item)
    payload = {
        "tiles": sorted(tiles, key=lambda tile: (len(tile["id"]), tile["id"])),
        "available": available,
    }
    if incomplete:
        payload["incomplete"] = True
    return payload


def _around(tree: dict[str, dict[str, Any]], region_id: str | None) -> set[str]:
    """The districts next to a region; below a district, the rest of it too."""
    info = tree.get(region_id) if region_id is not None else None
    if info is None:
        return set()
    if region_id in NEIGHBOURS:
        return set(NEIGHBOURS[region_id])
    for rid in info["ancestors"]:
        if rid in NEIGHBOURS:
            return {rid, *NEIGHBOURS[rid]}
    inside = set(info.get("descendants", ())) & NEIGHBOURS.keys()
    return {other for rid in inside for other in NEIGHBOURS[rid]} - inside


def nearby_payload(
    snap: Snapshot | None, tree: dict[str, dict[str, Any]], region_id: str | None, now: datetime
) -> dict[str, Any]:
    """Alerts in the districts around a region, the newest first."""
    found = []
    for rid in _around(tree, region_id) & tree.keys() if snap is not None else ():
        info = tree[rid]
        alerts = [
            (declared, alert)
            for alert in region_alerts(snap, rid, info["ancestors"], info.get("descendants", ()))
            if (declared := declared_at(alert)) is None or now - declared <= NEARBY_MAX_AGE
        ]
        if alerts:
            since = min((declared for declared, _ in alerts if declared), default=None)
            found.append((since, rid, _level([alert for _, alert in alerts])))
    found.sort(key=lambda item: (item[0] is None, -item[0].timestamp() if item[0] else 0, item[1]))
    return {"nearby": [
        {"id": rid, "name": tree[rid]["name"], "level": level, "since": since and since.isoformat()}
        for since, rid, level in found
    ]}


async def _async_ensure_tree(hass: HomeAssistant) -> None:
    """The saved tree first: a page load must not wait for the network."""
    if not await async_load_saved_tree(hass):
        flat, _ = await async_get_region_tree(hass)
        hass.data.setdefault(REGION_TREE_KEY, flat)


def _tree_with_monitored_regions(hass: HomeAssistant) -> dict[str, dict[str, Any]]:
    """Use stored ancestry only for missing monitored regions with an existing tile."""
    tree = hass.data[REGION_TREE_KEY]
    missing = {}
    for entry in hass.config_entries.async_entries(DOMAIN):
        for rid, info in entry.data.get(CONF_REGIONS, {}).items():
            ancestors = info.get("ancestors")
            if rid not in tree and ancestors and _tile_of(tree, ancestors[-1]) == ancestors[-1]:
                missing[rid] = info
    return {**tree, **missing}


def _snapshot(hass: HomeAssistant) -> Snapshot | None:
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED and not entry.runtime_data.is_stale:
            return entry.runtime_data.data
    return None


async def _async_subscribe(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
    compute: Callable[[dict[str, dict[str, Any]]], dict[str, Any]],
) -> None:
    """Send the payload now and after every map change that alters it."""
    try:
        await _async_ensure_tree(hass)
    except TransportError:
        connection.send_error(msg["id"], "region_tree_unavailable", "The region tree is unavailable")
        return
    sent: dict[str, Any] | None = None

    @callback
    def push() -> None:
        nonlocal sent
        payload = compute(_tree_with_monitored_regions(hass))
        if payload == sent:
            return
        sent = payload
        connection.send_message(websocket_api.event_message(msg["id"], payload))

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(hass, SIGNAL_MAP, push)
    connection.send_result(msg["id"])
    push()


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/map/subscribe",
    vol.Optional("region_id"): cv.string,
})
@websocket_api.async_response
async def _websocket_map(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    await _async_subscribe(hass, connection, msg, lambda tree: {
        **country_payload(_snapshot(hass), tree), **_own(tree, msg.get("region_id"))})


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/nearby/subscribe",
    vol.Required("region_id"): cv.string,
})
@websocket_api.async_response
async def _websocket_nearby(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    await _async_subscribe(hass, connection, msg, lambda tree: nearby_payload(
        _snapshot(hass), tree, msg["region_id"], dt_util.utcnow()))


@callback
def async_register_map(hass: HomeAssistant) -> None:
    """Register the card's map and nearby subscriptions."""
    websocket_api.async_register_command(hass, _websocket_map)
    websocket_api.async_register_command(hass, _websocket_nearby)
