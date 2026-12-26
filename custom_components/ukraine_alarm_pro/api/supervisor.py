"""WS-primary / poll-fallback transport supervisor."""

from __future__ import annotations

import asyncio
import itertools
import logging
import random
import time
from collections import deque
from collections.abc import Callable, Coroutine
from statistics import median
from typing import Any

from ..const import (
    CROSS_CHECK_MEDIAN_FACTOR,
    CROSS_CHECK_MIN_INTERVALS,
    CROSS_CHECK_MIN_SECONDS,
    CROSS_CHECK_WINDOW_SECONDS,
    HTTP_MAP_MAX_LAG_SECONDS,
)
from ..models import Snapshot
from .errors import LostPublication, TransportError, Unreachable
from .poll import SOURCE_SIREN

_LOGGER = logging.getLogger(__name__)

# Backoff jitter only — SystemRandom to keep security scanners quiet.
_RNG = random.SystemRandom()

MODE_WS = "websocket"
MODE_POLL = "polling"

DEFAULT_MAX_WS_FAILURES = 3
DEFAULT_POLL_INTERVAL = 60.0
DEFAULT_WS_RETRY_DELAY = 5.0
DEFAULT_WS_PROBE_INTERVAL = 300.0
DEFAULT_STALE_AFTER = 900.0
DEFAULT_WATCHDOG_INTERVAL = 60.0
# The WS channel serves an empty history, so a fresh connection stays blind
# until the map changes somewhere in the country (measured: minutes). Seed from
# the polling endpoint instead — after a short grace period, so a WS that does
# deliver straight away spares the volunteer-run proxy the request.
DEFAULT_SEED_DELAY = 2.0
# A failed seed is retried until the first snapshot is accepted — the WS may
# stay silent for hours — no more often than the polling fallback would ask,
# doubling up to the WS probe interval.
DEFAULT_SEED_RETRY_MAX = 300.0
# A session that streamed for this long was healthy; the drop that ended it is
# the server recycling an idle socket (2 h token TTL), not a broken transport.
DEFAULT_HEALTHY_SESSION = 120.0

# The proxy numbers nothing and its delay is not bounded: its map may replace a
# numbered one, or follow a publication, only after this long.
UNNUMBERED_MAP_GUARD_SECONDS = 120.0
# After a new subscription the HTTP map is read at these seconds: when it says its
# cache expires, when it usually has caught up, and, to be sure, at
# HTTP_MAP_MAX_LAG_SECONDS.
CATCH_UP_READS = (10.0, 35.0)
# A connection that keeps dropping is not read more often than polling would.
DROP_READ_INTERVAL_SECONDS = 60.0
_NEVER = float("-inf")

TaskFactory = Callable[[Coroutine[Any, Any, None], str], "asyncio.Task[None]"]


def _default_task_factory(
    coro: Coroutine[Any, Any, None], name: str
) -> asyncio.Task[None]:
    return asyncio.get_running_loop().create_task(coro, name=name)


def _retrieve_error(task: asyncio.Task) -> None:
    """The callers handle a failed request; one nobody waits for is no error."""
    if not task.cancelled():
        task.exception()


class TransportSupervisor:
    """Runs the WS stream, degrades to polling, probes WS to recover."""

    def __init__(
        self,
        ws: Any,
        poll: Any,
        max_ws_failures: int = DEFAULT_MAX_WS_FAILURES,
        poll_interval: float = DEFAULT_POLL_INTERVAL,
        ws_retry_delay: float = DEFAULT_WS_RETRY_DELAY,
        ws_probe_interval: float = DEFAULT_WS_PROBE_INTERVAL,
        stale_after: float = DEFAULT_STALE_AFTER,
        watchdog_interval: float = DEFAULT_WATCHDOG_INTERVAL,
        seed_delay: float = DEFAULT_SEED_DELAY,
        healthy_session: float = DEFAULT_HEALTHY_SESSION,
        seed_retry_interval: float | None = None,
        seed_retry_max: float = DEFAULT_SEED_RETRY_MAX,
    ) -> None:
        self._ws = ws
        self._poll = poll
        self._max_ws_failures = max_ws_failures
        self._poll_interval = poll_interval
        self._ws_retry_delay = ws_retry_delay
        self._ws_probe_interval = ws_probe_interval
        self._stale_after = stale_after
        self._watchdog_interval = watchdog_interval
        self._seed_delay = seed_delay
        self._healthy_session = healthy_session
        self._seed_retry_interval = (
            poll_interval if seed_retry_interval is None else seed_retry_interval
        )
        self._seed_retry_max = max(seed_retry_max, self._seed_retry_interval)
        self._listener: Callable[[Snapshot], None] | None = None
        self._mode_listener: Callable[[str], None] | None = None
        self._task: asyncio.Task | None = None
        self._poll_task: asyncio.Task | None = None
        self._watchdog_task: asyncio.Task | None = None
        self._seed_task: asyncio.Task | None = None
        self._resync_task: asyncio.Task | None = None
        # Reads the map again after a dropped connection and a new subscription.
        self._catch_up_task: asyncio.Task | None = None
        self._subscribed = False
        self._http_task: asyncio.Task | None = None
        self._http_revision = 0
        # Replaced with each shared HTTP request and cleared on stop.
        self._http_started_at = 0.0
        # A lost publication or a fast reload sets this lower bound on HTTP request
        # start time. The next accepted map or stop clears it.
        self._http_not_before = 0.0
        self._poll_failures = 0
        self._poll_retry_after = 0.0
        self._unreachable = False
        self._last_poll_warning: float | None = None
        self._last_ws_exception: tuple[type, float] | None = None
        self._task_factory: TaskFactory = _default_task_factory
        # Monotonic clocks, kept apart on purpose: only accepted data counts as
        # a success; a cross-check attempt merely rate-limits the next one.
        self._last_success: float | None = None
        self._last_check: float | None = None
        self._started_at: float | None = None
        self._last_snap: Snapshot | None = None
        self.snapshot_source: str | None = None
        # Local receipt order, bumped for every accepted snapshot — identical
        # ones included. It orders our own awaits, not the provider's data.
        self.snapshot_revision = 0
        # The provider's number of the last accepted map that had one, when a map
        # with that number first arrived, and when one was last accepted.
        self._order: int | None = None
        self._order_at = self._numbered_at = _NEVER
        # The last number before the server began to count again, and when it did.
        self._old_order: int | None = None
        self._recounted_at = 0.0
        self._unnumbered_at = _NEVER
        # The last publication, usable or not.
        self._published_at = _NEVER
        self._drop_read_at = _NEVER
        # When the WebSocket published (HTTP answers excluded), for the
        # cross-check threshold; and whether a selected region is under alert.
        self._ws_times: deque[float] = deque(maxlen=200)
        self.alert_active: Callable[[], bool] | None = None
        self._running = False
        self.mode = MODE_WS

    def set_listener(self, listener: Callable[[Snapshot], None]) -> None:
        self._listener = listener

    def set_mode_listener(self, listener: Callable[[str], None]) -> None:
        self._mode_listener = listener

    def _emit(self, snap: Snapshot, *, source: str = MODE_WS) -> None:
        self._http_not_before = 0.0
        if self._resync_task is not None:
            if self._resync_task is not asyncio.current_task():
                self._resync_task.cancel()
            self._resync_task = None
        self.snapshot_revision += 1
        self._last_success = time.monotonic()
        if snap.order is None:
            self._unnumbered_at = self._last_success
        else:
            self._numbered_at = self._last_success
            if snap.order != self._order:
                if source == MODE_WS and self._order is not None and snap.order < self._order:
                    self._old_order, self._recounted_at = self._order, self._last_success
                self._order = snap.order
                self._order_at = self._last_success
        self._last_snap = snap
        self.snapshot_source = source
        if self._listener is not None:
            self._listener(snap)

    def _is_older(self, snap: Snapshot, asked_at: float | None = None) -> bool:
        """The provider numbered this map before the one accepted a moment ago.

        The number is the time of the last change, not of the answer: a cache
        a few seconds old can be hours behind by number. So the guard runs on
        our own clock, from when the newer map first arrived, and ends when the
        caches have caught up: a server that starts counting again must not
        freeze the map. An HTTP answer is as old as its request, `asked_at`.
        Right after such a start a cache can still hold a map with an old,
        higher number.
        """
        if (
            asked_at is not None and snap.order is not None
            and self._old_order is not None and self._order is not None
            and self._order < snap.order <= self._old_order
            and asked_at - self._recounted_at < HTTP_MAP_MAX_LAG_SECONDS
        ):
            _LOGGER.debug("Discarded an alert map from before the server counted again")
            return True
        if (
            snap.order is None
            or self._order is None
            or snap.order >= self._order
            or (time.monotonic() if asked_at is None else asked_at) - self._order_at
            >= HTTP_MAP_MAX_LAG_SECONDS
        ):
            return False
        _LOGGER.debug("Discarded an alert map older than the current one")
        return True

    def _may_be_older(self, snap: Snapshot) -> bool:
        """An HTTP answer that could predate the current map.

        Two numbers settle it. Between a numbered map and one without only time
        does. In a feed that never had numbers our requests order the HTTP
        answers, and only time tells them from a publication.
        """
        requested = self._http_started_at
        if self._order is None:
            lag = (
                UNNUMBERED_MAP_GUARD_SECONDS
                if self.poll_source == SOURCE_SIREN
                else HTTP_MAP_MAX_LAG_SECONDS
            )
            return requested < self._published_at + lag
        if snap.order is None:
            newest = max(self._published_at, self._numbered_at)
            return requested - newest < UNNUMBERED_MAP_GUARD_SECONDS
        return (
            self._is_older(snap, requested)
            or requested - self._unnumbered_at < HTTP_MAP_MAX_LAG_SECONDS
        )

    def _emit_if_current(self, snap: Snapshot, revision: int) -> bool:
        """Accept an HTTP answer only if nothing newer arrived while it was out.

        The request can take up to its 30 s timeout, and the WS may publish in
        the meantime: publishing the older answer afterwards would roll the
        map back — an active alert could flip to clear until the next change.
        """
        if not self._running or revision != self.snapshot_revision:
            _LOGGER.debug("Discarded an HTTP snapshot superseded while in flight")
            return False
        if self._may_be_older(snap):
            _LOGGER.debug("Discarded an HTTP snapshot that may predate the current map")
            return False
        self._emit(snap, source=self.poll_source)
        return True

    async def start(self, task_factory: TaskFactory | None = None) -> None:
        """Start the transport tasks, optionally through HA's task tracker."""
        if task_factory is not None:
            self._task_factory = task_factory
        self._running = True
        self._started_at = time.monotonic()
        self._ws.on_connected = self._on_subscribed
        self._task = self._task_factory(self._run(), f"{MODE_WS}-supervisor")
        self._watchdog_task = self._task_factory(self._watchdog(), "transport-watchdog")
        self._seed_task = self._task_factory(self._seed(), "initial-seed")

    def hold_seed(self, age: float) -> None:
        """A map confirmed `age` seconds ago was restored: no older copy may replace it.

        Whoever asks over HTTP first waits for the official cache: without a
        stream that is the polling fallback. The proxy can be further behind,
        so the restored map also counts as a publication.
        """
        self._published_at = time.monotonic() - age
        self._http_not_before = max(
            self._http_not_before, self._published_at + HTTP_MAP_MAX_LAG_SECONDS
        )

    async def _resync(self) -> None:
        """Fetch the map after a lost publication: a reconnect serves no history.

        Without this the previous map stayed trusted until the watchdog's
        cross-check, minutes later, while a healthy socket stayed silent.
        """
        lost = self.snapshot_revision
        await asyncio.sleep(self._seed_delay)
        attempt = 0
        while self._running and self.snapshot_revision == lost and self.mode == MODE_WS:
            snap = await self._fetch_poll("Could not reload the alert map after a damaged update")
            if snap is not None and self._emit_if_current(snap, lost):
                return
            await asyncio.sleep(
                self._next_seed_delay(attempt) * (1 + _RNG.random() * 0.2)
            )
            attempt += 1

    def _on_subscribed(self) -> None:
        """Changes from before this subscription are not in the stream."""
        self._subscribed = True
        self._read_past_the_cache()

    def _read_past_the_cache(self) -> None:
        """Read the map soon, and once more when no cache can be behind."""
        times = (0.0, *CATCH_UP_READS, HTTP_MAP_MAX_LAG_SECONDS)
        self._start_catch_up(
            *(later - earlier for earlier, later in itertools.pairwise(times))
        )

    def _on_dropped(self) -> None:
        """Do not wait for the new connection: it may take a while."""
        now = time.monotonic()
        # Without numbers an early answer could be the older map.
        if self._order is None or now - self._drop_read_at < DROP_READ_INTERVAL_SECONDS:
            return
        self._drop_read_at = now
        self._start_catch_up(self._seed_delay)

    def _start_catch_up(self, *delays: float) -> None:
        self._cancel_catch_up()
        # While polling, the poll loop goes on until the stream publishes.
        if self._running and self.mode == MODE_WS:
            self._catch_up_task = self._task_factory(self._catch_up(*delays), "map-catch-up")

    def _cancel_catch_up(self) -> None:
        if self._catch_up_task is not None:
            self._catch_up_task.cancel()
            self._catch_up_task = None

    async def _catch_up(self, *delays: float) -> None:
        """Read the map after each delay; only the last read has to succeed.

        An alert announced while the connection was down, or just before it was
        subscribed, would otherwise stay unseen until the map next changes or
        the watchdog checks, up to 12 minutes later. A publication on the new
        connection is a full map and ends this.
        """
        for left, delay in zip(reversed(range(len(delays))), delays, strict=True):
            await asyncio.sleep(max(delay, 0.0))
            if left and self._order is None:
                continue  # Nothing yet to tell an older answer by.
            await self._read_until_taken(retry=not left)
        if self.mode == MODE_WS and self.poll_source == SOURCE_SIREN:
            # Its copy can be further behind than the official one.
            await asyncio.sleep(UNNUMBERED_MAP_GUARD_SECONDS - HTTP_MAP_MAX_LAG_SECONDS)
            await self._read_until_taken(retry=True)

    async def _read_until_taken(self, *, retry: bool) -> None:
        due = time.monotonic()
        attempt = 0
        while self.mode == MODE_WS and not await self._read_again(due) and retry:
            await asyncio.sleep(
                self._next_seed_delay(attempt) * (1 + _RNG.random() * 0.2)
            )
            attempt += 1

    async def _read_again(self, due: float) -> bool:
        """Accept an HTTP map requested at `due` or later."""
        while True:
            revision = self.snapshot_revision
            snap = await self._fetch_poll("Could not reload the alert map after a reconnect")
            requested = self._http_started_at
            if revision != self.snapshot_revision:
                # Another reader of the same request has accepted its answer.
                if requested >= due:
                    return True
                continue
            if snap is None:
                return False
            accepted = self._emit_if_current(snap, revision)
            if requested >= due:
                return accepted

    async def _seed(self) -> None:
        """Fill in a first snapshot the WebSocket cannot provide.

        Subscribing yields an empty history, so the region entities would stay
        blank from startup until the alert map next changes anywhere in the
        country — minutes, and precisely when the user needs them most.
        """
        await asyncio.sleep(self._seed_delay)
        attempt = 0
        while self._last_success is None:
            revision = self.snapshot_revision
            snap = await self._fetch_poll("Could not seed the initial alert map")
            # The WS may have delivered while the request was in flight.
            if snap is not None and self._emit_if_current(snap, revision):
                return
            if self._last_success is not None:
                return
            await asyncio.sleep(
                self._next_seed_delay(attempt) * (1 + _RNG.random() * 0.2)
            )
            attempt += 1

    def _next_seed_delay(self, attempt: int) -> float:
        return max(
            min(
                self._seed_retry_interval * 2 ** min(attempt, 16), self._seed_retry_max
            ),
            self._poll_retry_after,
        )

    async def _fetch_poll(self, context: str) -> Snapshot | None:
        revision = self.snapshot_revision
        while revision == self.snapshot_revision:
            now = time.monotonic()
            if now < self._http_not_before:
                await asyncio.sleep(self._http_not_before - now)
                continue
            if self._http_task is None or self._http_task.done():
                self._http_revision = revision
                self._http_started_at = now
                self._http_task = asyncio.create_task(
                    self._poll.fetch(), name="uap-http-snapshot"
                )
                self._http_task.add_done_callback(_retrieve_error)
            started = self._http_started_at
            request_revision = self._http_revision
            error = None
            # Shared: wait() leaves the request running when this caller is
            # cancelled, and its later failure is not logged as unhandled.
            request = self._http_task
            await asyncio.wait({request})
            try:
                snap = request.result()
            # Best effort only: a failing cross-check must never kill the caller.
            except Exception as err:  # noqa: BLE001
                snap, error = None, err
            if revision != self.snapshot_revision:
                return None
            if started < self._http_not_before:
                # The shared request predates the loss or its cache deadline.
                # Let it finish, then share a new request.
                continue
            if request_revision != revision:
                return None
            self._unreachable = isinstance(error, Unreachable)
            if error is None:
                self._poll_retry_after = 0.0
            else:
                self._poll_retry_after = getattr(error, "retry_after", 0.0)
                now = time.monotonic()
                if self._last_poll_warning is None or now - self._last_poll_warning >= 300:
                    _LOGGER.warning("%s: %s", context, error)
                    self._last_poll_warning = now
            return snap
        return None

    async def stop(self) -> None:
        # First: an answer already on its way back must not reach the listener.
        self._running = False
        tasks = [
            task
            for task in (
                self._task,
                self._poll_task,
                self._watchdog_task,
                self._seed_task,
                self._resync_task,
                self._catch_up_task,
                self._http_task,
            )
            if task is not None
        ]
        for task in tasks:
            task.cancel()
        if tasks:
            # gather() re-raises a cancellation of *this* task, which is what
            # a caller shutting us down expects, while swallowing the children's.
            await asyncio.gather(*tasks, return_exceptions=True)
        self._task = self._poll_task = self._watchdog_task = None
        self._seed_task = None
        self._resync_task = None
        self._catch_up_task = None
        self._http_task = None
        self._http_started_at = self._http_not_before = 0.0
        await self._ws.close()

    async def _run(self) -> None:
        failures = 0
        while True:
            started = time.monotonic()
            self._subscribed = lost = False
            try:
                async for snap in self._ws.stream():
                    failures = 0
                    self._set_mode(MODE_WS)
                    self._accept_ws(snap)
            except TransportError as err:
                failures = self._count_failure(failures, started)
                if lost := isinstance(err, LostPublication):
                    self._published_at = time.monotonic()
                if lost and self._order is not None:
                    self._read_past_the_cache()
                elif lost:
                    # The HTTP map is cached: until the cache has caught up with
                    # the lost change, it can still serve the map before it.
                    self._http_not_before = time.monotonic() + HTTP_MAP_MAX_LAG_SECONDS
                    if self._resync_task is None or self._resync_task.done():
                        self._resync_task = self._task_factory(self._resync(), "map-resync")
                _LOGGER.debug(
                    "WS failure %s/%s: %s", failures, self._max_ws_failures, err
                )
            except asyncio.CancelledError:
                raise
            except Exception as err:  # the transport task must never die silently
                failures = self._count_failure(failures, started)
                now = time.monotonic()
                if (
                    self._last_ws_exception is None
                    or self._last_ws_exception[0] is not type(err)
                    or now - self._last_ws_exception[1] >= 300
                ):
                    _LOGGER.exception(
                        "Unexpected WS transport error (%s/%s)",
                        failures,
                        self._max_ws_failures,
                    )
                    self._last_ws_exception = (type(err), now)
            if self._subscribed and not lost:
                self._on_dropped()
            if failures >= self._max_ws_failures:
                self._set_mode(MODE_POLL)
                delay = self._ws_probe_interval
            else:
                delay = min(
                    self._ws_retry_delay * (2 ** min(max(failures - 1, 0), 16)),
                    self._ws_probe_interval,
                )
            await asyncio.sleep(delay * (1 + _RNG.random() * 0.2))

    def _accept_ws(self, snap: Snapshot) -> None:
        self._published_at = time.monotonic()
        self._ws_times.append(self._published_at)
        if self._is_older(snap):
            # Out of order, or the server counts again and this is the current
            # map: once the caches have caught up, the HTTP map settles it.
            self._read_past_the_cache()
            return
        self._cancel_catch_up()
        self._emit(snap)

    def cross_check_after(self, now: float) -> float:
        """Silence before a cross-check: shorter while a selected region is under alert."""
        try:
            alert = self.alert_active is not None and self.alert_active()
        except Exception:  # the watchdog must never die
            _LOGGER.debug("Alert check for the watchdog failed", exc_info=True)
            alert = False
        if not alert:
            return self._stale_after
        recent = [t for t in self._ws_times if now - t <= CROSS_CHECK_WINDOW_SECONDS]
        if len(recent) <= CROSS_CHECK_MIN_INTERVALS:
            return self._stale_after
        gaps = [later - earlier for earlier, later in itertools.pairwise(recent)]
        return min(
            max(CROSS_CHECK_MEDIAN_FACTOR * median(gaps), CROSS_CHECK_MIN_SECONDS),
            self._stale_after,
        )

    def _count_failure(self, failures: int, started: float) -> int:
        """Count one WS failure, forgiving the end of a long healthy session.

        The feed serves no history and can stay quiet for minutes, so a session
        that never yielded a snapshot is not evidence of a broken WebSocket —
        only a *short-lived* one is. Without this, three idle-socket recycles
        (token TTL is 2 h) would push a perfectly healthy transport to polling.
        """
        if time.monotonic() - started >= self._healthy_session:
            return 1
        return failures + 1

    def _set_mode(self, mode: str) -> None:
        if mode == self.mode:
            return
        _LOGGER.info("Transport mode: %s -> %s", self.mode, mode)
        self.mode = mode
        if mode == MODE_POLL and self._poll_task is None:
            self._poll_task = self._task_factory(self._poll_loop(), "poll-fallback")
        elif mode == MODE_WS and self._poll_task is not None:
            self._poll_task.cancel()
            self._poll_task = None
        if self._mode_listener is not None:
            self._mode_listener(mode)

    async def _poll_loop(self) -> None:
        self._poll_failures = 0
        while True:
            revision = self.snapshot_revision
            started = time.monotonic()
            snap = await self._fetch_poll("Poll fallback failed")
            if snap is not None:
                self._poll_failures = 0
                self._emit_if_current(snap, revision)
            elif revision != self.snapshot_revision:
                self._poll_failures = 0  # Another reader has just taken a map.
            elif self._unreachable:
                # Without a network no server needs sparing: keep the pace, so an
                # alert from the outage is seen soon after the network is back.
                self._poll_failures = 1
            else:
                self._poll_failures += 1
            delay = (
                self._poll_interval
                if not self._poll_failures
                else min(
                    self._poll_interval
                    * 2 ** min(self._poll_failures - 1, 4)
                    * (1 + _RNG.random() * 0.2),
                    # Two sources that time out take a minute of the five.
                    max(300.0 - (time.monotonic() - started), self._poll_interval),
                )
            )
            await asyncio.sleep(max(delay, self._poll_retry_after))

    @property
    def poll_source(self) -> str:
        """Which HTTP source the fallback uses now."""
        return getattr(self._poll, "source", MODE_POLL)

    @property
    def seconds_since_snapshot(self) -> float | None:
        """Age of the last accepted snapshot, or None if none arrived yet."""
        if self._last_success is None:
            return None
        return time.monotonic() - self._last_success

    @property
    def seconds_since_check(self) -> float | None:
        """Age of the last watchdog cross-check attempt, successful or not."""
        if self._last_check is None:
            return None
        return time.monotonic() - self._last_check

    async def _watchdog(self) -> None:
        """Cross-check a silent transport against the polling endpoint.

        A WebSocket can stay open at the TCP level and simply stop publishing;
        nothing else in the loop notices, so the integration would serve a
        frozen alert map forever. But silence is ambiguous — the feed only
        publishes on change, so a calm country looks exactly like a dead
        socket. The poll endpoint settles it: if it agrees with the last push
        the stream is fine, and if it does not (or fails outright) the socket
        is dropped, which makes `stream()` raise and sends `_run` through its
        normal reconnect/degrade path.
        """
        while True:
            await asyncio.sleep(self._watchdog_interval)
            now = time.monotonic()
            reference = (
                self._last_success
                if self._last_success is not None
                else self._started_at
            )
            if reference is None:
                reference = now
            age = now - reference
            threshold = self.cross_check_after(now)
            if age < threshold:
                continue
            # One check (and one warning) per window for a permanently dead
            # feed — without pretending that the attempt delivered data.
            if self._last_check is not None and now - self._last_check < threshold:
                continue
            self._last_check = now
            if self._last_success is None:
                # The seed task retries on its own; with no data at all there
                # is nothing a cross-check could prove the WS missed.
                _LOGGER.warning(
                    "No alert data for %.0fs since the integration started", age
                )
                continue
            if self.mode != MODE_WS:
                # The poll loop retries on its own schedule and owns no socket
                # to drop — closing the WS here would fix nothing.
                _LOGGER.warning(
                    "No alert data for %.0fs while polling — the feed itself "
                    "looks unavailable",
                    age,
                )
                continue
            previous = self._last_snap
            revision = self.snapshot_revision
            snap = await self._fetch_poll("Watchdog cross-check failed")
            if revision != self.snapshot_revision:
                # The WS delivered while we waited: it is demonstrably alive,
                # and the older answer must not replace what it sent.
                _LOGGER.debug("Watchdog cross-check superseded by a newer push")
                continue
            if snap is not None:
                if not self._emit_if_current(snap, revision):
                    continue
                if previous is not None and snap.signature == previous.signature:
                    _LOGGER.debug(
                        "No alert data for %.0fs, but the feed agrees with the "
                        "last push — the alert map simply did not change",
                        age,
                    )
                    continue
                _LOGGER.warning(
                    "The WebSocket missed alert updates for %.0fs — polling "
                    "until it publishes again",
                    age,
                )
                # A reconnect alone can land on another silent socket, leaving
                # the map refreshed only by this check (2026-10-18: three in a
                # row). Poll now; the first WS publication makes it primary again.
                self._set_mode(MODE_POLL)
            else:
                _LOGGER.warning(
                    "No alert data for %.0fs and the fallback is unreachable — "
                    "reconnecting the WebSocket",
                    age,
                )
            try:
                await self._ws.close()
            except Exception:  # the watchdog must never die
                _LOGGER.exception("Failed to restart the WS transport")
