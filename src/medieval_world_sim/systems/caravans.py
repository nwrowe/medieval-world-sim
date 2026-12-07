"""Phase 9C: autonomous merchant traffic, escort commitments and ambushes.

A trip is an immutable consignment with a stable ID, manifest and departure.
The durable world minute determines which trips are active. Paid escort
commitments persist against these trip IDs; no cargo is credited to a market
or player until cargo settlement is implemented.
"""
from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, replace
from hashlib import blake2b
from itertools import accumulate
from collections import OrderedDict

from .caravan_combat import resolve_skirmish
from .caravan_player_raids import PlayerRaidMixin, BATTLE_MINUTES
from .combat import DEFEAT_RECOVERY_MINUTES

from ..catalog import CAPITAL, CITIES, GOODS, GEOGRAPHY_FINGERPRINT
from ..core.entities import EscortContract
from ..errors import ActionError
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
    pause: tuple[int, int, int] | None = None

    def shift(self, minute):
        if self.pause is None:
            return 0
        start, end, _ = self.pause
        return max(0, min(minute, end) - start)

    def traveling_minute(self, minute):
        return minute - self.shift(minute)

    def stopped(self, minute):
        return self.pause is not None and self.pause[0] <= minute < self.pause[1]

    @property
    def arrival_minute(self) -> int:
        return self.departure_minute + self.lane.duration + (self.pause[1]-self.pause[0] if self.pause else 0)

    def position(self, minute: int):
        """Current logical hex and interpolation fraction of the next leg."""
        elapsed = max(0, self.traveling_minute(minute) - self.departure_minute)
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


class CaravanSystem(PlayerRaidMixin):
    def __init__(self, world):
        self.world = world
        self._geography = None
        self._lanes: tuple[CaravanLane, ...] = ()
        self._active_minute: int | None = None
        self._active_pauses = ()
        self._active: tuple[CaravanTrip, ...] = ()
        # Multiplayer records the historical cutover minute in world_meta so
        # replay of a pre-9C.3 realm never retroactively introduces raids.
        self.raid_epoch = 0
        self.defense_epoch = -1
        # Only historical journal replay uses the former raid stake rules.
        self.legacy_raid_stakes = False
        self.legacy_auto_raids = False
        self.legacy_group_rounds = False
        self.legacy_timed_battles = False
        self.legacy_escort_rules = False
        # A private realm key salts raid schedules and swings in multiplayer.
        # Standalone simulations retain deterministic seed-based fixtures.
        self.raid_key = b""
        self._npc_raid_cache = OrderedDict()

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
        self._npc_raid_cache.clear()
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
                           guards, cargo, self.world.state.caravan_delays.get(f"caravan-{identity:016x}"))

    def active_trips(self, minute: int | None = None) -> tuple[CaravanTrip, ...]:
        now = self.world.minute if minute is None else minute
        lanes = self.lanes()
        pauses = tuple(sorted(self.world.state.caravan_delays.items()))
        if now == self._active_minute and pauses == self._active_pauses:
            return self._available_trips(now)
        trips = []
        for lane in lanes:
            if now < lane.phase:
                continue
            departure = lane.phase + (now - lane.phase) // lane.period * lane.period
            if now >= departure+lane.duration and (not pauses or (self.legacy_timed_battles and now >= departure+lane.duration+BATTLE_MINUTES)):
                continue
            trip = self.trip(lane, departure)
            if now < trip.arrival_minute:
                trips.append(trip)
        # Paused consignments can outlive an entire departure period.
        if not self.legacy_timed_battles:
            present = {t.id for t in trips}
            for tid, (start, end, base) in pauses:
                if tid in present or not start <= now < base+end-start:
                    continue
                for lane in lanes:
                    departure = base-lane.duration
                    if departure < lane.phase or (departure-lane.phase)%lane.period:
                        continue
                    trip = self.trip(lane, departure)
                    if trip.id == tid:
                        trips.append(trip)
                        break
        self._active_minute, self._active, self._active_pauses = now, tuple(trips), pauses
        return self._available_trips(now)

    def raid_minute(self, trip):
        """At most one NPC ambush per consignment, at an interior hex boundary."""
        key = (self.world.seed, trip.id)
        if self.raid_key:
            key += (self.raid_key,)
        if len(trip.lane.leg_ends) < 2 or _number(*key, "raid-chance") % 100 >= 50 + trip.tier*5:
            return None
        # Avoid the first and final few legs where settlement guards patrol.
        n = len(trip.lane.leg_ends)
        lo, hi = max(0, n//5), min(n-2, max(0, n*4//5))
        index = lo + _number(*key, "raid-location") % (hi-lo+1)
        moment = trip.departure_minute + trip.lane.leg_ends[index]
        # Do not introduce retroactive battles into an existing saved realm.
        return moment if moment > self.raid_epoch else None

    def _npc_raid(self, trip):
        # Bounded per-realm cache, never retains another WorldEngine.
        if trip.id not in self._npc_raid_cache:
            result = resolve_skirmish(self.world, trip, ())
            self._npc_raid_cache[trip.id] = (result.guards, result.survived)
            if len(self._npc_raid_cache) > 256:
                self._npc_raid_cache.popitem(last=False)
        self._npc_raid_cache.move_to_end(trip.id)
        return self._npc_raid_cache[trip.id]

    def raid_status(self, trip, minute):
        battle = self.world.state.caravan_battles.get(trip.id)
        if battle is not None:
            return sum(hp > 0 for hp in battle["guards"].values()), True
        player = self.world.state.caravan_player_raid_results.get(trip.id)
        if player and player[1] <= minute:
            return player[2], player[3]
        moment = self.raid_minute(trip)
        if moment is None or minute < moment:
            return trip.guards, True
        record = self.world.state.caravan_raid_results.get(trip.id)
        return (record[1], record[2]) if record else self._npc_raid(trip)

    def _available_trips(self, minute):
        return tuple(t for t in self._active if self.raid_status(t, minute)[1])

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
            if point != following and not trip.stopped(self.world.minute):
                shift = trip.shift(self.world.minute)
                leg = bisect_right(trip.lane.leg_ends, self.world.minute - shift - trip.departure_minute)
                motion = {"minute": self.world.minute,
                          "end_minute": trip.departure_minute + shift + trip.lane.leg_ends[leg],
                          "target": marker_center(following)}
                # One extra *visible* leg avoids a brief freeze at a hex
                # boundary while the next authoritative event is in flight.
                if leg + 1 < len(trip.lane.leg_ends) and index(trip.lane.path[leg+2]) in seen:
                    motion["next"] = {"end_minute": trip.departure_minute + shift + trip.lane.leg_ends[leg+1],
                                      "target": marker_center(trip.lane.path[leg+2])}
            slots, escort = self._quote(actor, trip, seen)
            raid_minute = self.raid_minute(trip)
            raid_plan = self._raid_plan(actor, trip, seen)
            result.append({
                "raid": raid_plan,
                "raid_party": len(self._raid_orders(trip.id)),
                "player_raid_resolved": trip.id in self.world.state.caravan_player_raid_results,
                "in_battle": trip.id in self.world.state.caravan_battles,
                "slots": slots, "escort": escort,
                "id": trip.id, "name": trip.name, "tier": trip.tier,
                "origin": city_name(trip.lane.origin),
                "destination": city_name(trip.lane.destination),
                "position": list(point), "marker_position": marker, "marker_motion": motion,
                "cargo": dict(trip.cargo), "guards": self.raid_status(trip, self.world.minute)[0],
                "remaining_minutes": trip.arrival_minute - self.world.minute,
                "raid_survived": (trip.id in self.world.state.caravan_player_raid_results or
                                  raid_minute is not None and raid_minute <= self.world.minute),
            })
        return sorted(result, key=lambda item: item["id"])

    # 9C.2: the consignment stays immutable; paid escort assignments are
    # ordinary durable player commitments backed by the origin's actual gold.
    def _trip_for(self, contract):
        lane = next((l for l in self.lanes()
                    if (l.origin, l.destination) == (contract.origin, contract.destination)), None)
        if (lane is None or type(contract.departure) is not int or
                contract.departure < lane.phase or
                (contract.departure - lane.phase) % lane.period):
            raise AssertionError("Invalid caravan lane or departure")
        return self.trip(lane, contract.departure)

    @staticmethod
    def reward(trip, join):
        # Pay for remaining physical distance, not the approach or waiting
        # time. A partial current leg counts proportionally; different terrain
        # speeds do not change the contracted distance rate.
        elapsed = max(0, trip.traveling_minute(join) - trip.departure_minute)
        index = bisect_right(trip.lane.leg_ends, elapsed)
        if index >= len(trip.lane.leg_ends):
            return 0
        start = trip.lane.leg_ends[index-1] if index else 0
        duration = trip.lane.leg_ends[index] - start
        eighths = ((len(trip.lane.leg_ends)-index-1)*duration
                   + trip.lane.leg_ends[index]-elapsed) * (trip.tier+1)
        denominator = 8 * duration
        return (eighths + denominator - 1) // denominator

    def slots(self, trip):
        occupied = sum(c.trip_id == trip.id for c in self.world.state.caravan_escorts.values())
        return max(0, trip.tier + 1 - occupied)

    def _eligible(self, actor):
        if (actor.id in self.world.state.caravan_escorts or
                actor.id in self.world.state.caravan_raid_orders or actor.kind != "human"):
            return False
        try:
            self.world.travel.ensure_available(actor, allow_travel=True)
        except ActionError:
            return False
        return True

    def intercept_plan(self, actor, trip, seen):
        """Earliest physical meeting before a convoy leaves a known sight hex.

        Search only its contiguous currently visible route prefix, and route
        the player exclusively through explored terrain with existing costs.
        The player can head it off and wait instead of chasing stale markers.
        """
        now = self.world.minute
        shift = trip.shift(now)
        index = bisect_right(trip.lane.leg_ends, now - shift - trip.departure_minute)
        width = self.world.geography.width
        candidates = []
        for i in range(index, len(trip.lane.leg_ends)):
            point = trip.lane.path[i]
            if point[1] * width + point[0] not in seen:
                break
            enter = trip.departure_minute + shift + (trip.lane.leg_ends[i-1] if i else 0)
            leave = trip.departure_minute + shift + trip.lane.leg_ends[i]
            candidates.append((point, enter, leave))
        if not candidates:
            return None
        start = current_hex(self.world, actor)
        costs, previous = self.world.travel.terrain_routes(
            actor, {p for p, _, _ in candidates}, known_only=True)
        choices = []
        for point, enter, leave in candidates:
            if point not in costs:
                continue
            route = self.world.travel._path(start, point, previous)
            walk = sum(self.world.travel.durations(actor, route))
            meet = max(now + walk, enter)
            if meet < leave:  # On the departure boundary the convoy is already gone.
                choices.append((meet, walk, point))
        if not choices:
            return None
        meet, walk, point = min(choices)
        return {"target": list(point), "meet_minute": meet,
                "walk_minutes": walk, "meet_minutes": meet - now,
                "reward": self.reward(trip, meet)}

    def _quote(self, actor, trip, seen, *, scheduled=False):
        slots = self.slots(trip)
        plan = None
        if slots and trip.id not in self.world.state.caravan_battles and self._eligible(actor) and self.can_escort_side(actor, trip):
            if scheduled:
                plan = {"target": list(trip.lane.path[0]), "meet_minute": trip.departure_minute,
                        "walk_minutes": 0, "meet_minutes": trip.departure_minute - self.world.minute,
                        "reward": self.reward(trip, trip.departure_minute)}
            else:
                plan = self.intercept_plan(actor, trip, seen)
            if plan and self.world.cities[trip.lane.origin].gold < plan["reward"]:
                plan = None
        return slots, plan

    def _city_name(self, actor, city):
        return CITIES[city].name if city in actor.discovered_cities else "Unknown settlement"

    def upcoming(self, actor):
        """Next departures from the actual settlement; no remote reservation."""
        if actor.wilderness_hex is not None or actor.destination is not None or actor.kind != "human":
            return []
        now = self.world.minute
        result = []
        for lane in self.lanes():
            if lane.origin != actor.city:
                continue
            departure = lane.phase if now < lane.phase else (
                lane.phase + ((now - lane.phase) // lane.period + 1) * lane.period)
            trip = self.trip(lane, departure)
            slots, plan = self._quote(actor, trip, set(), scheduled=True)
            result.append({"id": trip.id, "name": trip.name, "tier": trip.tier,
                           "destination": self._city_name(actor, lane.destination),
                           "departure_minute": departure,
                           "departure_in": departure - now, "duration": lane.duration,
                           "slots": slots, "escort": plan})
        return sorted(result, key=lambda x: (x["departure_minute"], x["id"]))

    def assignment(self, actor):
        c = self.world.state.caravan_escorts.get(actor.id)
        if not c:
            return None
        now = self.world.minute
        trip = self._trip_for(c)
        phase = c.phase
        if phase == "pending":
            phase = "approaching" if now < c.walk_end else "waiting"
        return {"id": c.trip_id, "name": trip.name, "tier": trip.tier,
                "phase": phase, "reward": c.reward,
                "destination": self._city_name(actor, c.destination),
                "origin": self._city_name(actor, c.origin),
                "rendezvous": list(c.rendezvous), "join_minute": c.join_minute,
                "arrival_minute": c.arrival_minute, "walk_end": c.walk_end}

    def accept(self, actor_id, caravan_id):
        world = self.world
        actor = world._actor(actor_id)
        if type(caravan_id) is not str or len(caravan_id) > 64:
            raise ActionError("Invalid caravan")
        if not self._eligible(actor):
            raise ActionError("Finish your current activity before accepting an escort")
        now = world.minute
        seen = nearby_indices(world.geography, *current_hex(world, actor),
                              sight_radius(world, actor)) & actor.explored_hexes
        trip = next((t for t in self.active_trips() if t.id == caravan_id), None)
        scheduled = trip is None and not self.legacy_escort_rules
        if trip:
            point, _, _ = trip.position(now)
            if point[1] * world.geography.width + point[0] not in seen:
                raise ActionError("Caravan is no longer in sight")
            slots, plan = self._quote(actor, trip, seen)
        else:
            departure = next((entry for entry in self.upcoming(actor)
                              if entry["id"] == caravan_id), None)
            if not departure:
                raise ActionError("Caravan is no longer available")
            trip = next(self.trip(lane, departure["departure_minute"]) for lane in self.lanes()
                        if lane.origin == actor.city and
                        self.trip(lane, departure["departure_minute"]).id == caravan_id)
            slots, plan = departure["slots"], departure["escort"]
        if not slots:
            raise ActionError("All escort slots are taken")
        if not plan:
            raise ActionError("No reachable or funded rendezvous; try another caravan")
        meet = plan["meet_minute"]
        point = tuple(plan["target"])
        reward = plan["reward"]
        walk_end = now+plan["walk_minutes"]
        if not scheduled:
            self._approach(actor, point, meet, walk_end)
        world.cities[trip.lane.origin].gold -= reward
        world.state.caravan_escorts[actor.id] = EscortContract(
            trip.id, trip.lane.origin, trip.lane.destination, trip.departure_minute,
            point, meet, walk_end, trip.arrival_minute, reward, "reserved" if scheduled else "pending")
        self._remember_side(actor.id, trip, "escort")
        world._emit("caravan_escort_accepted", actor.id, trip.id, reward, meet)
        if meet == now:
            self._attach(actor, world.state.caravan_escorts[actor.id])
        return self.assignment(actor)

    def _approach(self, actor, point, meet, walk_end):
        world = self.world
        now = world.minute
        # Only a validated caravan commitment replaces ordinary travel.
        # Start at the last completed hex, using the same stop semantics as
        # the map's travel controls. A rejected command leaves travel intact.
        if actor.destination is not None:
            world.travel._stop(actor.id)
            world.travel.cancel(actor.id)
        walk = walk_end-now
        if walk:
            actual = world.travel._start(actor, point, wait=meet-walk_end)
            if actual != meet-now:
                raise AssertionError("Rendezvous route changed during acceptance")
        if meet > walk_end and not walk:
            travel = actor.travel
            if any(actor.id in war.present and war.status == "live"
                   for war in world.state.wars.values()):
                world.war_system.leave(actor.id, walking=True)
            travel.departure_minute = now
            travel.route_hexes = (point, point)
            travel.route_durations = (meet - walk_end,)
            travel.route_revealed_index = 0
            travel.hex_target = point
            travel.paused_target = travel.paused_city = None
            actor.destination = actor.city
            actor.arrival_minute = meet

    def _attach(self, actor, c):
        world = self.world
        trip = self._trip_for(c)
        index = bisect_right(trip.lane.leg_ends, trip.traveling_minute(world.minute) - trip.departure_minute)
        if (index >= len(trip.lane.leg_ends) or actor.destination is not None or
                current_hex(world, actor) != trip.lane.path[index] or not self._eligible_at_join(actor)):
            self.abandon(actor.id)
            return
        self._resume_escort(actor, c, trip)
        world._emit("caravan_escort_joined", actor.id, trip.id)

    def _resume_escort(self, actor, c, trip):
        world = self.world
        shift = trip.shift(world.minute)
        index = bisect_right(trip.lane.leg_ends, world.minute - shift - trip.departure_minute)
        # Follow the actual convoy's current leg and subsequent road legs.
        # No teleport to another hex; prior legs are never revealed.
        if any(actor.id in war.present and war.status == "live"
               for war in world.state.wars.values()):
            world.war_system.leave(actor.id, walking=True)
        start = trip.lane.leg_ends[index-1] if index else 0
        leg_ends = (start, *trip.lane.leg_ends[index:])
        travel = actor.travel
        travel.departure_minute = trip.departure_minute + shift + start
        travel.route_hexes = trip.lane.path[index:]
        travel.route_durations = tuple(b-a for a,b in zip(leg_ends, leg_ends[1:]))
        travel.route_revealed_index = 0
        travel.hex_target = None
        travel.paused_target = travel.paused_city = None
        actor.destination = trip.lane.destination
        actor.arrival_minute = trip.arrival_minute
        world.state.caravan_escorts[actor.id] = replace(c, phase="escorting", arrival_minute=trip.arrival_minute)

    def _eligible_at_join(self, actor):
        try:
            self.world.travel.ensure_available(actor)
        except ActionError:
            return False
        return True

    def abandon(self, actor_id):
        world = self.world
        c = world.state.caravan_escorts.get(actor_id)
        if c is not None and c.phase == "fighting":
            raise ActionError("Finish the caravan battle first")
        if not c:
            raise ActionError("No caravan escort to abandon")
        actor = world._actor(actor_id)
        if c.phase != "reserved":
            if actor.destination is not None:
                world.travel._stop(actor_id)
            actor.travel.paused_city = actor.travel.paused_target = None
        self._remember_side(actor_id,self._trip_for(c),"escort")
        del world.state.caravan_escorts[actor_id]
        world.cities[c.origin].gold += c.reward
        world._emit("caravan_escort_abandoned", actor_id, c.trip_id)
        return {"position": current_hex(world, actor)}

    def pending_raids(self, start, end):
        trips = {}
        for c in (*self.world.state.caravan_escorts.values(), *self.world.state.caravan_raid_orders.values()):
            if c.trip_id not in trips and c.trip_id not in self.world.state.caravan_player_raid_results and c.trip_id not in self.world.state.caravan_battles:
                trips[c.trip_id] = self._trip_for(c)
        return {moment for trip in trips.values()
                if (moment := self.raid_minute(trip)) is not None and start < moment <= end}

    def boundaries(self, start, end):
        return {t for c in self.world.state.caravan_escorts.values()
                for t in (c.join_minute, c.arrival_minute) if start < t <= end}

    def _fail(self, actor_id, reason):
        world = self.world
        c = world.state.caravan_escorts.pop(actor_id)
        actor = world.actors[actor_id]
        if c.phase != "reserved":
            if actor.destination is not None:
                world.travel._stop(actor_id)
            actor.travel.paused_city = actor.travel.paused_target = None
        world.cities[c.origin].gold += c.reward
        world._emit("caravan_escort_failed", actor_id, c.trip_id, reason)

    def resolve_raids(self, minute):
        world = self.world
        groups = {}
        for actor_id, c in sorted(world.state.caravan_escorts.items()):
            trip = self._trip_for(c)
            if self.raid_minute(trip) == minute:
                groups.setdefault(trip, []).append((actor_id, c))
        for c in world.state.caravan_raid_orders.values():
            trip = self._trip_for(c)
            if self.raid_minute(trip) == minute:
                groups.setdefault(trip, [])
        for trip, assignments in sorted(groups.items(), key=lambda item: item[0].id):
            if trip.id in world.state.caravan_raid_results or trip.id in world.state.caravan_player_raid_results or trip.id in world.state.caravan_battles:
                continue
            players = [world.actors[actor_id] for actor_id, c in assignments if c.phase == "escorting"
                       and (self.legacy_escort_rules or self.can_defend(world.actors[actor_id]))]
            result = resolve_skirmish(world, trip, players)
            world.state.caravan_raid_results[trip.id] = (trip.arrival_minute, result.guards, result.survived)
            for actor in players:
                stats = result.contributions[actor.id]
                defeated = actor.hp <= 0
                world._emit("caravan_raid", actor.id, trip.id, trip.name, result.survived,
                            defeated, len(players), trip.guards, result.guards, result.raiders,
                            result.raiders_before, result.rounds, stats["damage"], stats["taken"], stats["stamina"],
                            *((result.log,) if minute > self.defense_epoch else ()))
                if defeated:
                    actor.defeated_until = minute + DEFEAT_RECOVERY_MINUTES
                    if self.legacy_escort_rules or not result.survived:
                        self._fail(actor.id, "defeated")
                elif not result.survived:
                    self._fail(actor.id, "destroyed")
            if not result.survived:
                self._cancel_raid_party(trip.id,"destroyed")
                for actor_id, c in assignments:
                    if actor_id in world.state.caravan_escorts:
                        self._fail(actor_id, "destroyed")

    @staticmethod
    def can_defend(actor):
        return actor.hp > 0 and actor.defeated_until is None

    def settle(self, minute):
        world = self.world
        for actor_id, c in sorted(tuple(world.state.caravan_escorts.items())):
            actor = world.actors[actor_id]
            if c.phase == "reserved" and c.join_minute == minute:
                if actor.city == c.origin and actor.wilderness_hex is None and actor.destination is None and self._eligible_at_join(actor):
                    self._attach(actor, c)
                else:
                    self._fail(actor_id, "missed departure")
            elif c.phase == "pending" and c.join_minute == minute:
                self._attach(actor, c)
            elif c.phase == "escorting" and c.arrival_minute == minute:
                if actor.destination is not None or actor.city != c.destination or actor.wilderness_hex is not None:
                    self.abandon(actor_id)
                    continue
                del world.state.caravan_escorts[actor_id]
                actor.gold += c.reward
                world._emit("caravan_escort_completed", actor_id, c.trip_id, c.reward)

    def prune_raids(self, minute):
        records = self.world.state.caravan_raid_results
        for trip_id, record in tuple(records.items()):
            if record[0] <= minute:
                del records[trip_id]

    def assert_valid(self):
        self.assert_player_raids()
        for trip_id, record in self.world.state.caravan_raid_results.items():
            if (not isinstance(trip_id, str) or not trip_id.startswith("caravan-")
                    or type(record) is not tuple or len(record) != 3
                    or type(record[0]) is not int or record[0] <= self.world.minute
                    or type(record[1]) is not int or not 0 <= record[1] <= 8
                    or type(record[2]) is not bool):
                raise AssertionError("Invalid caravan raid result")
            trip = None
            for lane in self.lanes():
                departure = record[0] - lane.duration
                if departure >= lane.phase and (departure-lane.phase) % lane.period == 0:
                    candidate = self.trip(lane, departure)
                    if candidate.id == trip_id:
                        trip = candidate
                        break
            if (trip is None or (moment := self.raid_minute(trip)) is None
                    or moment > self.world.minute or record[1] > trip.guards):
                raise AssertionError("Raid result does not match an active consignment")
        counts = {}
        for actor_id, c in self.world.state.caravan_escorts.items():
            actor = self.world.actors.get(actor_id)
            if (not actor or not isinstance(c, EscortContract) or actor.kind != "human"
                    or c.phase not in ("reserved", "pending", "escorting", "fighting") or type(c.reward) is not int
                    or c.reward <= 0 or (c.phase != "reserved" and (actor.destination is None) != (c.phase == "fighting"))
                    or c.arrival_minute <= self.world.minute or c.walk_end > c.join_minute
                    or c.join_minute >= c.arrival_minute):
                raise AssertionError("Invalid caravan commitment")
            trip = self._trip_for(c)
            if not self.raid_status(trip, self.world.minute)[1]:
                raise AssertionError("Assignment retained for destroyed caravan")
            if (trip.id != c.trip_id or trip.arrival_minute != c.arrival_minute
                    or self.reward(trip, c.join_minute) != c.reward
                    or not trip.departure_minute <= c.join_minute
                    or trip.position(c.join_minute)[0] != c.rendezvous):
                raise AssertionError("Invalid caravan contract schedule")
            if c.phase == "reserved":
                if c.join_minute <= self.world.minute or c.join_minute != c.departure:
                    raise AssertionError("Invalid scheduled escort")
            elif c.phase == "pending":
                if (c.join_minute <= self.world.minute or actor.arrival_minute != c.join_minute
                        or not actor.travel.route_hexes or actor.travel.route_hexes[-1] != c.rendezvous):
                    raise AssertionError("Invalid rendezvous journey")
            elif c.phase == "fighting":
                if trip.id not in self.world.state.caravan_battles or current_hex(self.world, actor) != trip.position(self.world.minute)[0]:
                    raise AssertionError("Invalid paused caravan escort")
            else:
                # After a battle, attached escorts resume at the paused leg.
                route_minute = max(c.join_minute, trip.pause[1] if trip.pause else c.join_minute)
                index = bisect_right(trip.lane.leg_ends, trip.traveling_minute(route_minute) - c.departure)
                leg_start = trip.lane.leg_ends[index-1] if index else 0
                ends = (leg_start, *trip.lane.leg_ends[index:])
                if (not c.join_minute <= self.world.minute
                        or actor.destination != c.destination
                        or actor.arrival_minute != c.arrival_minute
                        or actor.travel.departure_minute != c.departure + trip.shift(route_minute) + leg_start
                        or actor.travel.route_hexes != trip.lane.path[index:]
                        or actor.travel.route_durations != tuple(b-a for a,b in zip(ends,ends[1:]))
                        or current_hex(self.world, actor) != trip.position(self.world.minute)[0]):
                    raise AssertionError("Escort is not with its caravan")
            counts[c.trip_id] = counts.get(c.trip_id, 0) + 1
            if counts[c.trip_id] > trip.tier + 1:
                raise AssertionError("Caravan escort slots exceeded")
