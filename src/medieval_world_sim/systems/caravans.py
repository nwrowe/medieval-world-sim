"""Phase 9C.1: autonomous, deterministic merchant traffic.

A trip is an immutable consignment with a stable ID, manifest and departure.
The durable world minute determines which trips are active, so replay and
checkpoints need no new fields yet. Later escort/raid phases can persist
changes against the same trip IDs. No cargo is credited to a market or player
until those mechanics are implemented.
"""
from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from hashlib import blake2b
from itertools import accumulate

from ..catalog import CAPITAL, CITIES, GOODS, GEOGRAPHY_FINGERPRINT
from ..core.exploration import current_hex, nearby_indices, sight_radius, marker_center


TIERS = (
    ("Agricultural wagon", 2, 12),
    ("Merchant caravan", 4, 24),
    ("Mining convoy", 6, 40),
    ("Royal supply convoy", 8, 60),
)


@dataclass(frozen=True)
class CaravanLane:
    origin: str
    destination: str
    path: tuple[tuple[int, int], ...]
    leg_ends: tuple[int, ...]
    period: int
    phase: int

    @property
    def duration(self) -> int:
        return self.leg_ends[-1]


@dataclass(frozen=True)
class CaravanTrip:
    id: str
    lane: CaravanLane
    departure_minute: int
    tier: int
    name: str
    guards: int
    cargo: tuple[tuple[str, int], ...]

    @property
    def arrival_minute(self) -> int:
        return self.departure_minute + self.lane.duration

    def position(self, minute: int):
        """Current logical hex and interpolation fraction of the next leg."""
        elapsed = max(0, minute - self.departure_minute)
        index = min(bisect_right(self.lane.leg_ends, elapsed), len(self.lane.path) - 1)
        point = self.lane.path[index]
        if index == len(self.lane.path) - 1:
            return point, point, 0.0
        start = self.lane.leg_ends[index - 1] if index else 0
        fraction = (elapsed - start) / (self.lane.leg_ends[index] - start)
        return point, self.lane.path[index + 1], fraction


def _number(*parts) -> int:
    return int.from_bytes(blake2b("|".join(map(str, parts)).encode(),
                                 digest_size=8).digest(), "big")


class CaravanSystem:
    def __init__(self, world):
        self.world = world
        self._geography = None
        self._lanes: tuple[CaravanLane, ...] = ()
        self._active_minute: int | None = None
        self._active: tuple[CaravanTrip, ...] = ()

    def lanes(self) -> tuple[CaravanLane, ...]:
        """One traffic lane per direction of each connected settlement road."""
        if self._geography is self.world.geography:
            return self._lanes
        pairs = sorted({(a, b) for road in self.world.geography.roads
                        for a, b in ((road.a, road.b), (road.b, road.a))
                        if a in CITIES and b in CITIES and a != b})
        lanes = []
        capital_departure = False
        for origin, destination in pairs:
            home = self.world.geography_settlements[origin]
            town = self.world.geography_settlements[destination]
            start, target = (home.x, home.y), (town.x, town.y)
            costs, previous = self.world.travel.terrain_routes(None, {target}, start=start)
            if target not in costs:
                continue
            path = self.world.travel._path(start, target, previous)
            # Loaded caravans take twice the ordinary terrain-weighted travel
            # time, regardless of any player's personal vehicle or magic.
            ends = tuple(accumulate(2 * self.world.travel.edge_minutes(None, a, b)
                                    for a, b in zip(path, path[1:])))
            if not ends:
                continue
            period = ends[-1] + 60 + _number(self.world.seed, origin, destination, "period") % 61
            phase = _number(self.world.seed, origin, destination, "phase") % period
            if origin == CAPITAL and not capital_departure:
                phase = 0
                capital_departure = True
            lanes.append(CaravanLane(origin, destination, path, ends, period, phase))
        self._geography = self.world.geography
        self._lanes = tuple(lanes)
        self._active_minute = None
        return self._lanes

    def trip(self, lane: CaravanLane, departure: int) -> CaravanTrip:
        nonce = _number(self.world.seed, lane.origin, lane.destination, departure)
        # Common agricultural/merchant wagons, rarer high-value convoys.
        roll = nonce % 10
        tier = 1 if roll < 4 else 2 if roll < 7 else 3 if roll < 9 else 4
        name, guards, units = TIERS[tier - 1]
        produced = CITIES[lane.origin].deposits
        destination = CITIES[lane.destination].deposits
        supply = [good for good in produced if good in GOODS and produced[good] > 0]
        # Favor goods that are scarce at the receiving settlement.
        goods = sorted(supply, key=lambda good: (destination.get(good, 0),
                                                  -produced[good], good))
        goods = goods[:min(3, len(goods))] or ["grain"]
        if tier == 3 and not any(good in ("iron_ore", "coal", "stone") for good in goods):
            name = "Heavy merchant convoy"
        if tier == 1 and not any(good in ("grain", "vegetables", "meat", "herbs") for good in goods):
            name = "Supply wagon"
        cargo = tuple((good, units // len(goods) + (i < units % len(goods)))
                      for i, good in enumerate(goods))
        identity = _number(GEOGRAPHY_FINGERPRINT, nonce)
        return CaravanTrip(f"caravan-{identity:016x}", lane, departure, tier, name,
                           guards, cargo)

    def active_trips(self, minute: int | None = None) -> tuple[CaravanTrip, ...]:
        now = self.world.minute if minute is None else minute
        lanes = self.lanes()
        if now == self._active_minute:
            return self._active
        trips = []
        for lane in lanes:
            if now < lane.phase:
                continue
            departure = lane.phase + (now - lane.phase) // lane.period * lane.period
            if now < departure + lane.duration:
                trips.append(self.trip(lane, departure))
        self._active_minute, self._active = now, tuple(trips)
        return self._active

    def visible(self, actor, visible_indices=None) -> list[dict]:
        """Only live contacts in current sight; never publish a route or future position."""
        geography = self.world.geography
        if visible_indices is None:
            visible_indices = nearby_indices(geography, *current_hex(self.world, actor),
                                             sight_radius(self.world, actor))
        seen = visible_indices & actor.explored_hexes
        def index(point):
            return point[1] * geography.width + point[0]
        def city_name(city):
            return CITIES[city].name if city in actor.discovered_cities else "Unknown settlement"
        result = []
        for trip in self.active_trips():
            point, following, fraction = trip.position(self.world.minute)
            if index(point) not in seen:
                continue
            # Do not expose even an interpolated direction into unseen land.
            if index(following) not in seen:
                following, fraction = point, 0
            marker = [a + (b - a) * fraction
                      for a, b in zip(marker_center(point), marker_center(following))]
            motion = None
            if point != following:
                leg = bisect_right(trip.lane.leg_ends, self.world.minute - trip.departure_minute)
                motion = {"minute": self.world.minute,
                          "end_minute": trip.departure_minute + trip.lane.leg_ends[leg],
                          "target": marker_center(following)}
            result.append({
                "id": trip.id, "name": trip.name, "tier": trip.tier,
                "origin": city_name(trip.lane.origin),
                "destination": city_name(trip.lane.destination),
                "position": list(point), "marker_position": marker, "marker_motion": motion,
                "cargo": dict(trip.cargo), "guards": trip.guards,
                "remaining_minutes": trip.arrival_minute - self.world.minute,
            })
        return sorted(result, key=lambda item: item["id"])
