"""Disposable story-preview clock; ordinary single-player saves stay manual."""
from __future__ import annotations

from time import monotonic

from .session import ADVANCE_LIMIT, PLAYER_ID, GameSession
from ..errors import ActionError


class StoryPreviewSession(GameSession):
    """Advance active journeys at one simulated minute per real second.

    The server owns time. Reconcile on each action or read (including after a
    disconnected browser returns); journal actual advances through GameSession.
    Idle time remains manual so reading dialogue does not silently heal the
    character or consume unrelated cooldowns. No background worker is needed.
    """

    def __init__(self, save_path):
        super().__init__(save_path)
        self._travel_anchor = monotonic()

    def _journey(self):
        if not self.started or self.world.state.duels:
            return None
        actor = self.world.actors[PLAYER_ID]
        if actor.destination is None or actor.arrival_minute is None:
            return None
        return actor.destination, actor.arrival_minute, actor.travel.hex_target

    def _sync_travel(self):
        now = monotonic()
        journey = self._journey()
        if journey is None:
            self._travel_anchor = now
            return
        minutes = min(int(max(0, now - self._travel_anchor)),
                      journey[1] - self.world.minute, ADVANCE_LIMIT)
        if minutes > 0:
            super().advance(minutes)
            self._travel_anchor += minutes
            if self._journey() != journey:
                self._travel_anchor = now

    def action(self, name, params, request_id):
        with self._lock:
            self._sync_travel()
            previous = self._journey()
            result = super().action(name, params, request_id)
            if self._journey() != previous:
                self._travel_anchor = monotonic()
            return result

    def advance(self, minutes):
        if type(minutes) is not int or not 1 <= minutes <= ADVANCE_LIMIT:
            raise ActionError("Time advancement must be 1–1440 minutes")
        with self._lock:
            previous = self._journey()
            self._sync_travel()
            if previous:
                # A manual skip is bounded by the original journey's arrival;
                # elapsed real time and a skip cannot advance it twice.
                minutes = min(minutes, max(0, previous[1] - self.world.minute)) if self._journey() else 0
            if minutes:
                super().advance(minutes)
            self._travel_anchor = monotonic()

    def snapshot(self):
        with self._lock:
            self._sync_travel()
            result = super().snapshot()
            result["dev_travel_seconds"] = True
            # The existing map animation and timer code consumes this clock
            # shape. Never interpolate past a stopped/finished journey.
            journey = self._journey()
            elapsed = max(0, min(999, int((monotonic() - self._travel_anchor) * 1000)))
            result["next_world_tick_seconds"] = 1 if journey else None
            result["map_clock"] = ({"minute": self.world.minute, "tick_ms": 1000,
                                    "elapsed_ms": elapsed} if journey else None)
            return result
