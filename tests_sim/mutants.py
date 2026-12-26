"""The integration broken on purpose: a rule that no longer notices is too wide.

An exception added to ``rules.py`` for one honest life can also excuse a real bug,
and no past release has that bug to show it. ``verify`` runs these lives too: whole
on this code, broken with the mutation named in the plan.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from unittest.mock import patch

# (mutation, the rule it must break, a life that once passed with it)
LIVES: tuple[tuple[str, str, dict[str, Any]], ...] = (
    ("no last save", "an older map came back", {
        "regions": ["124"], "front": False, "seed": 1, "steps": [
            ["wait", 280], ["recount"], ["wait", 1], ["alert", "31"], ["wait", 24], ["alert", "124"], ["wait", 5],
            ["reload"], ["wait", 130]]}),
    ("no live starts", "the journal has not the start of an alert", {
        "regions": ["124"], "front": False, "seed": 1, "steps": [
            ["wait", 100], ["alert", "124"], ["wait", 700], ["mute"], ["wait", 39], ["alert", "31"], ["wait", 5],
            ["regions", ["31"]], ["wait", 90], ["regions", ["124"]], ["wait", 170]]}),
    ("no live starts", "the journal has not the start of an alert", {
        "regions": ["124"], "front": False, "seed": 5, "steps": [
            ["wait", 100], ["alert", "124"], ["wait", 700], ["slow", 10], ["drop"], ["wait", 14], ["reload"],
            ["wait", 180]]}),
    ("no live starts", "the journal has not an alert that was announced", {
        "regions": ["124"], "front": False, "seed": 1, "steps": [
            ["wait", 100], ["alert", "124"], ["wait", 580], ["reload"], ["wait", 240], ["cancel", "124"],
            ["wait", 100]]}),
    ("no live starts", "the journal has not an alert that was announced", {
        "regions": ["124"], "front": False, "seed": 1, "steps": [
            ["wait", 100], ["alert", "124"], ["wait", 580], ["regions", ["31"]], ["wait", 90], ["regions", ["124"]],
            ["wait", 240], ["cancel", "124"], ["wait", 100]]}),
    ("stale from the proxy", "fresh data is called stale", {
        "regions": ["124"], "front": False, "seed": 0, "siren_lag": 115, "steps": [
            ["wait", 100], ["alert", "124", "AIR", "yellow", ""], ["wait", 1], ["trouble", "http", "limited"],
            ["reload"], ["wait", 610]]}),
)


@contextmanager
def broken_on_purpose(how: str | None) -> Iterator[None]:
    """One mutation of the integration for the length of a life."""
    if how is None:
        yield
        return
    from custom_components.ukraine_alarm_pro.binary_sensor import DataStaleBinarySensor
    from custom_components.ukraine_alarm_pro.coordinator import AlarmCoordinator
    from custom_components.ukraine_alarm_pro.history import AlertHistory

    save, note = AlarmCoordinator.async_save_now, AlertHistory.handle_event

    async def no_last_save(self: Any, now: Any = None, *, final: bool = False) -> None:
        if not final:
            await save(self, now)

    def no_live_starts(self: Any, kind: str, payload: dict[str, Any]) -> None:
        if kind != "started":
            note(self, kind, payload)

    def stale_from_the_proxy(self: Any) -> bool:
        snap = self.coordinator.data
        return self.coordinator.is_stale or snap is not None and self.coordinator.supervisor.source == "siren"

    owner, name, instead = {
        "no last save": (AlarmCoordinator, "async_save_now", no_last_save),
        "no live starts": (AlertHistory, "handle_event", no_live_starts),
        "stale from the proxy": (DataStaleBinarySensor, "is_on", property(stale_from_the_proxy)),
    }[how]
    with patch.object(owner, name, instead):
        yield


__all__ = ["LIVES", "broken_on_purpose"]
