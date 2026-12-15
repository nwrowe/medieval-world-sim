from __future__ import annotations

import heapq
from collections import OrderedDict
from ..catalog import CITIES
from ..combat import STAMINA_REGEN_MINUTES
from ..content.magic_tree import MANA_REGEN_MINUTES
from .tavern import bonus_ticks
from .merits import roadcraft_minutes
from ..errors import ActionError
from ..core.exploration import reveal_travel_progress, reveal, current_hex, sight_radius
from ..worldgen.hexgrid import hex_distance, neighbors

HOUR = 60
HEALTH_REGEN_MINUTES = 5  # Cumulative six percent of max health per five minutes.
DEPOSIT_CAP = 24
TRAVEL_CARGO_LIMIT = 12  # Stricter than the 20-unit in-city inventory limit.
ROAD_SPEED_FACTOR = 3  # Generated road edges are approximately threefold faster.
ROUTE_CACHE_LIMIT = 16  # Bounded full-source trees, never exposes fog.


class TravelSystem:
    def __init__(self, world):
        self.world = world
        self._road_world = None
        self._road_edges = frozenset()
        self._route_cache = OrderedDict()

    @staticmethod
    def _edge(a, b):
        return (a, b) if a < b else (b, a)

    def road_edges(self):
        """Only valid neighboring edges from the generated road network."""
        geography = self.world.geography
        if self._road_world is not geography:
            edges = set()
            for road in geography.roads:
                for a, b in zip(road.path, road.path[1:]):
                    if hex_distance(a, b) == 1:
                        edges.add(self._edge(a, b))
            self._road_edges = frozenset(edges)
            self._road_world = geography
            self._route_cache.clear()
        return self._road_edges

    def edge_minutes(self, actor, source, destination):
        """Directed hex cost; genuine road edges receive a speed advantage."""
        base = self.hex_minutes(actor, *destination)
        if self._edge(source, destination) in self.road_edges():
            return max(1, (base + ROAD_SPEED_FACTOR - 1) // ROAD_SPEED_FACTOR)
        return base

    def travel_route(self, origin: str, destination: str):
        """Unrestricted terrain route for world simulation and NPC estimates."""
        if origin not in CITIES or destination not in CITIES:
            raise ActionError("Unknown city")
        home = self.world.geography_settlements[origin]
        town = self.world.geography_settlements[destination]
        start, target = (home.x, home.y), (town.x, town.y)
        costs, previous = self.terrain_routes(None, start=start)
        if target not in costs:
            raise ActionError("No safe land route to destination")
        return costs[target], self._path(start, target, previous)

    def travel_minutes(self, origin: str, destination: str) -> int:
        return self.travel_route(origin, destination)[0]

    def available_destinations(self, actor) -> set[str]:
        if actor.kind == "npc":
            return set(CITIES) - {actor.city}
        start = current_hex(self.world, actor)
        towns = {town.id: (town.x, town.y) for town in self.world.geography.settlements
                 if (town.x, town.y) != start
                 and town.y * self.world.geography.width + town.x in actor.explored_hexes}
        if not towns:
            return set()
        costs, _ = self.terrain_routes(actor, set(towns.values()), known_only=True)
        return {key for key, point in towns.items() if point in costs}

    def hex_minutes(self, actor, x: int, y: int) -> int:
        """A one-hex hike costs terrain-dependent simulated minutes.

        Normal play uses 3–12 minutes; one simulated minute is one real
        second in the explicit accelerated playtest mode. Quoting duration
        does not reveal any unvisited deposit or named landmark.
        """
        tile = self.world.geography.tile(x, y)
        difficulty = tile.travel_difficulty
        return max(3, min(12, 3 + int(difficulty) // 10))

    def terrain_routes(self, actor, goals=None, *, start=None, known_only=False):
        """Shortest dry-land routes, optionally ending once all goals are reached.

        Quoting a two-hex view should not traverse the entire 5,120-cell
        world. A requested distant site still uses exact shortest-path costs.
        Passing no goals retains exhaustive paths for diagnostics and tests.
        """
        start = start if start is not None else current_hex(self.world, actor)
        known = frozenset(actor.explored_hexes) if known_only else None
        key = (start, known)
        width, height = self.world.geography.width, self.world.geography.height
        # Share a one-source shortest-path tree for distant multi-goal quotes.
        full = (goals is None or
                (len(goals) >= 5 and any(hex_distance(start, g) > 8
                                        for g in goals)))
        if full:
            self.road_edges()  # Invalidate when geography is replaced.
            if key in self._route_cache:
                self._route_cache.move_to_end(key)
                return self._route_cache[key]
        costs = {start: 0}
        previous = {}
        queue = [(0, start)]
        remaining = None if full else set(goals) if goals is not None else None
        while queue:
            cost, point = heapq.heappop(queue)
            if cost != costs[point]:
                continue
            if remaining is not None:
                remaining.discard(point)
                if not remaining:
                    break
            for nx, ny in neighbors(*point, width, height):
                if known is not None and ny * width + nx not in known:
                    continue
                tile = self.world.geography.tile(nx, ny)
                if tile.elevation_m <= 0 or tile.waterbody in ("sea", "lake"):
                    continue
                target = (nx, ny)
                total = cost + self.edge_minutes(actor, point, target)
                if total < costs.get(target, float("inf")):
                    costs[target] = total
                    previous[target] = point
                    heapq.heappush(queue, (total, target))
        if full:
            self._route_cache[key] = (costs, previous)
            while len(self._route_cache) > ROUTE_CACHE_LIMIT:
                self._route_cache.popitem(last=False)
        return costs, previous

    def selectable_hexes(self, actor):
        """Visible nearby land plus permanently discovered towns and sites."""
        start = current_hex(self.world, actor)
        sight = sight_radius(self.world, actor)
        width, height = self.world.geography.width, self.world.geography.height
        target_positions = set()
        for y in range(max(0, start[1] - sight),
                       min(height, start[1] + sight + 1)):
            for x in range(max(0, start[0] - sight),
                           min(width, start[0] + sight + 1)):
                if hex_distance(start, (x, y)) <= sight:
                    if y * width + x not in actor.explored_hexes:
                        continue
                    tile = self.world.geography.tile(x, y)
                    if tile.elevation_m > 0 and tile.waterbody not in ("sea", "lake"):
                        target_positions.add((x, y))
        for site in (*self.world.geography.sites,
                     *self.world.geography.landmarks,
                     *self.world.geography.settlements):
            if site.y * width + site.x in actor.explored_hexes:
                tile = self.world.geography.tile(site.x, site.y)
                if tile.elevation_m > 0 and tile.waterbody not in ("sea", "lake"):
                    target_positions.add((site.x, site.y))
        if actor.travel.paused_target is not None:
            target_positions.add(actor.travel.paused_target)
        return target_positions - {start}

    def quote_hex_routes(self, actor):
        """Publicly selectable destinations and precise authoritative costs."""
        if actor.destination is not None or actor.hp <= 0 or actor.defeated_until is not None:
            return []
        if any(actor.id in (d.attacker_id, d.defender_id, *d.assistants)
               for d in self.world.state.duels.values()):
            return []
        destinations = self.selectable_hexes(actor)
        costs, previous = self.terrain_routes(actor, destinations, known_only=True)
        start = current_hex(self.world, actor)
        return [{"x": x, "y": y, "minutes": sum(self.durations(actor, self._path(start, (x, y), previous))),
                 "label": self.label((x, y))}
                for x, y in sorted(destinations) if (x, y) in costs]

    def label(self, target):
        for place in (*self.world.geography.settlements,
                      *self.world.geography.sites, *self.world.geography.landmarks):
            if (place.x, place.y) == target:
                if self.world.state.combat_attributes_v2 and place in self.world.geography.sites:
                    from ..content.encounters import site_name
                    return site_name(self.world, place)
                return place.name
        return f"({target[0]}, {target[1]})"

    @staticmethod
    def _path(start, target, previous):
        route = [target]
        while route[-1] != start:
            route.append(previous[route[-1]])
        return tuple(reversed(route))

    def durations(self, actor, route):
        """Apply speed bonuses to the same edges for quote and execution."""
        base = [self.edge_minutes(actor, a, b) for a, b in zip(route, route[1:])]
        if not base:
            return ()
        total = sum(base)
        adjusted = self.world.housing_system.road_minutes(actor, total)
        adjusted = roadcraft_minutes(adjusted, self.world.state.merit_upgrades.get(actor.id, set()))
        adjusted = (adjusted * (100 - actor.magic.road_charm) + 99) // 100
        # One simulated minute per edge at minimum; dev clock already runs
        # one simulated minute per real second, for all journey types.
        extra = max(0, adjusted - len(base))
        elapsed = 0
        result = []
        for cost in base:
            result.append(1 + (elapsed + cost) * extra // total - elapsed * extra // total)
            elapsed += cost
        return tuple(result) if adjusted != total else tuple(base)

    def plan_hex_journey(self, actor, target):
        start = current_hex(self.world, actor)
        if target == start:
            raise ActionError("Already at destination")
        known = actor.kind != "npc"
        if known and target[1] * self.world.geography.width + target[0] not in actor.explored_hexes:
            raise ActionError("Destination has not been explored")
        costs, previous = self.terrain_routes(actor, {target} if known else None, known_only=known)
        if target not in costs:
            raise ActionError("No safe route through explored terrain")
        route = self._path(start, target, previous)
        return sum(self.durations(actor, route)), route

    def estimate(self, actor, destination):
        if destination not in CITIES:
            raise ActionError("Unknown city")
        town = self.world.geography_settlements[destination]
        target = (town.x, town.y)
        if target == current_hex(self.world, actor):
            return 0
        return self.plan_hex_journey(actor, target)[0]

    def ensure_available(self, actor, *, allow_travel=False):
        if actor.id in self.world.state.gauntlets:
            raise ActionError("Finish your Gauntlet before traveling")
        if self.world.caravans.battle_for(actor.id) or ((contract := self.world.state.caravan_escorts.get(actor.id)) and contract.phase == "fighting"):
            raise ActionError("Finish the caravan battle before traveling")
        if actor.destination is not None and not allow_travel:
            raise ActionError("Stop or finish your current journey first")
        if actor.hp <= 0 or actor.defeated_until is not None:
            raise ActionError("Cannot travel while recovering")
        if any(actor.id in (d.attacker_id, d.defender_id, *d.assistants)
               for d in self.world.state.duels.values()):
            raise ActionError("Finish your duel before traveling")
        load = sum(actor.inventory.values()) + len(actor.gear_ids)
        capacity = self.world.housing_system.travel_cargo_limit(actor)
        if load > capacity:
            raise ActionError(f"Travel cargo limit is {capacity} units; carrying {load}")

    def _start(self, actor, target, city=None, *, wait=0):
        self.ensure_available(actor)
        time, path = self.plan_hex_journey(actor, target)
        durations = self.durations(actor, path)
        if wait:
            path += (target,)
            durations += (wait,)
            time += wait
        if any(actor.id in war.present and war.status == "live"
               for war in self.world.state.wars.values()):
            self.world.war_system.leave(actor.id, walking=True)
        actor.magic.road_charm = 0
        actor.travel.departure_minute = self.world.minute
        actor.travel.route_hexes = path
        actor.travel.route_durations = durations
        actor.travel.route_revealed_index = 0
        actor.travel.hex_target = None if city else target
        actor.travel.paused_target = None
        actor.travel.paused_city = None
        actor.destination = city or actor.city
        actor.arrival_minute = self.world.minute + time
        reveal(self.world, actor, path[0])
        if city:
            self.world._emit("travel_started", actor.id, actor.city, city, actor.arrival_minute)
        else:
            self.world._emit("hex_journey_started", actor.id, *target, actor.arrival_minute)
        return time

    def start_hex(self, actor_id, x, y):
        if type(x) is not int or type(y) is not int:
            raise ActionError("Hex coordinates must be integers")
        if not 0 <= x < self.world.geography.width or not 0 <= y < self.world.geography.height:
            raise ActionError("Target hex is outside the world")
        actor = self.world._actor(actor_id)
        city = next((town.id for town in self.world.geography.settlements
                     if (town.x, town.y) == (x, y)), None)
        time = self._start(actor, (x, y), city)
        return {"x": x, "y": y, "minutes": time, "arrival_minute": actor.arrival_minute}

    def start_travel(self, actor_id: str, destination: str) -> int:
        actor = self.world._actor(actor_id)
        if destination not in CITIES:
            raise ActionError("Unknown city")
        town = self.world.geography_settlements[destination]
        return self._start(actor, (town.x, town.y), destination)

    def stop(self, actor_id):
        if (contract := self.world.state.caravan_escorts.get(actor_id)) and contract.phase != "reserved":
            return self.world.caravans.abandon(actor_id)
        if actor_id in self.world.state.caravan_raid_orders:
            return self.world.caravans.abandon_player_raid(actor_id)
        return self._stop(actor_id)

    def _stop(self, actor_id):
        actor = self.world._actor(actor_id)
        if actor.destination is None:
            raise ActionError("No journey to stop")
        reveal_travel_progress(self.world, actor)
        position = current_hex(self.world, actor)
        travel = actor.travel
        travel.paused_target = travel.route_hexes[-1]
        travel.paused_city = actor.destination if travel.hex_target is None else None
        actor.wilderness_hex = position
        for town in self.world.geography.settlements:
            if (town.x, town.y) == position:
                actor.city = town.id
                actor.wilderness_hex = None
                actor.discovered_cities.add(town.id)
                break
        actor.destination = actor.arrival_minute = None
        travel.departure_minute = travel.hex_target = None
        travel.route_hexes = travel.route_durations = ()
        travel.route_revealed_index = 0
        self.world._emit("travel_stopped", actor.id, *position)
        return {"position": position}

    def resume(self, actor_id):
        actor = self.world._actor(actor_id)
        if actor.travel.paused_target is None:
            raise ActionError("No interrupted journey to resume")
        return self._start(actor, actor.travel.paused_target, actor.travel.paused_city)

    def cancel(self, actor_id):
        """Abandon an interrupted journey without changing the stopped position."""
        actor = self.world._actor(actor_id)
        if actor.destination is not None or actor.travel.paused_target is None:
            raise ActionError("No interrupted journey to cancel")
        actor.travel.paused_target = None
        actor.travel.paused_city = None
        self.world._emit("travel_cancelled", actor.id, *current_hex(self.world, actor))

    def advance(self, minutes: int) -> None:
        self.world._nonnegative(minutes, "minutes")
        end = self.world.minute + minutes
        # Interactive encounters change arrival boundaries. Split only at
        # starts and timeouts to recompute the remaining journey schedule.
        if self.world.caravans.legacy_auto_raids:
            return self._advance_segment(minutes)
        while self.world.minute < end:
            cut = min([end, *self.world.caravans.player_raid_boundaries(self.world.minute, end),
                       *(b["deadline"] for b in self.world.state.caravan_battles.values()
                         if b["deadline"] is not None and self.world.minute < b["deadline"] <= end)])
            self.world.caravans.extend_battle_pauses(cut)
            self._advance_segment(cut-self.world.minute)
        if minutes == 0:
            self._advance_segment(0)

    def _advance_segment(self, minutes: int) -> None:
        start_minute = self.world.minute
        end = self.world.minute + minutes
        # Refill each hourly boundary; record arrivals at their actual times.
        arrivals = sorted(
            (a.arrival_minute, a.id)
            for a in self.world.actors.values() if a.arrival_minute is not None and a.arrival_minute <= end
        )
        boundaries = set(range((self.world.minute // HOUR + 1) * HOUR, end + 1, HOUR))
        boundaries.update(time for time, _ in arrivals)
        raid_moments = self.world.caravans.pending_raids(start_minute, end)
        player_raid_moments = self.world.caravans.player_raid_boundaries(start_minute,end)
        boundaries.update(raid_moments | player_raid_moments)
        boundaries.update(self.world.caravans.boundaries(start_minute, end))
        regen_start = start_minute
        boundaries.update(record[2] for record in self.world.state.active_contracts.values()
                          if start_minute < record[2] <= end)
        boundaries.update(record[3] for record in self.world.state.bounties.values()
                          if start_minute < record[3] <= end)
        boundaries.update(run["break_until"] for run in self.world.state.gauntlets.values()
                          if run["break_until"] is not None and start_minute < run["break_until"] <= end)
        for moment in sorted(boundaries):
            self.world.minute = moment
            if moment % 1440 == 0:
                self.world.daily_missions.settle()
                for actor in self.world.actors.values():
                    actor.vitals.hunger = min(3, actor.vitals.hunger + 1)
                self.world.city_demand.settle_day(moment // 1440)
                self.world.regional_trade.replenish_daily()
            if moment % HOUR == 0:
                for city, spec in CITIES.items():
                    for item, rate in spec.deposits.items():
                        self.world.deposits[city][item] = min(DEPOSIT_CAP, self.world.deposits[city][item] + rate)
            self.world.city_contracts.settle(moment)
            self.world.encounters.settle()
            if any(run["break_until"] is not None and run["break_until"] <= moment for run in self.world.state.gauntlets.values()):
                self._regenerate(regen_start, moment)
                regen_start = moment
                self.world.arena_system.settle()
            for a in self.world.actors.values():
                if a.destination is not None:
                    reveal_travel_progress(self.world, a)
            for actor_id, a in sorted(self.world.actors.items()):
                if a.arrival_minute == moment:
                    if a.travel.hex_target is not None:
                        target = a.travel.hex_target
                        a.wilderness_hex = target
                        for town in self.world.geography.settlements:
                            if (town.x, town.y) == target:
                                a.city = town.id
                                a.wilderness_hex = None
                                a.discovered_cities.add(town.id)
                                break
                        self.world._emit("hex_arrived", actor_id, *target)
                    else:
                        a.city = a.destination  # type: ignore[assignment]
                        a.wilderness_hex = None
                        a.discovered_cities.add(a.city)
                        self.world._emit("arrived", actor_id, a.city)
                    a.destination = None
                    a.arrival_minute = None
                    a.travel.departure_minute = None
                    a.travel.route_hexes = ()
                    a.travel.route_durations = ()
                    a.travel.route_revealed_index = 0
                    a.travel.hex_target = None
            if not self.world.caravans.legacy_escort_rules and any(c.phase == "reserved" and c.join_minute == moment for c in self.world.state.caravan_escorts.values()):
                self._regenerate(regen_start, moment)
                regen_start = moment
            self.world.caravans.settle(moment)
            if moment in raid_moments or moment in player_raid_moments:
                # Recover only up to the battle, then apply its damage and
                # stamina cost before recovering the rest of this time advance.
                self._regenerate(regen_start, moment)
                regen_start = moment
                if moment in player_raid_moments:
                    self.world.caravans.resolve_player_raids(moment)
                if moment in raid_moments:
                    self.world.caravans.resolve_raids(moment)
        self.world.minute = end
        for actor in self.world.actors.values():
            if actor.destination is not None:
                reveal_travel_progress(self.world, actor)
        self.world.curriculum_system.settle(end)
        self.world.encounters.settle()
        self._regenerate(regen_start, end)
        self.world.caravans.resolve_battle_timeouts()
        self.world.caravans.prune_raids(end)
        self.world.caravans.prune_player_raids(end)
        self.world.war_system.settle(start_minute, end)
        self.world.assert_invariants()

    def _regenerate(self, start_minute, end):
        # Regeneration is computed from elapsed discrete world-minute boundaries
        # and is independent of whether time is advanced in one or many steps.
        regen_ticks = end // STAMINA_REGEN_MINUTES - start_minute // STAMINA_REGEN_MINUTES
        mana_ticks = end // MANA_REGEN_MINUTES - start_minute // MANA_REGEN_MINUTES
        # Health recovers even during hospitalization; the lock has its own timer.
        interval = HEALTH_REGEN_MINUTES
        health_ticks = end // interval - start_minute // interval
        for actor in self.world.actors.values():
            if actor.id.startswith(("pve:", "arena:")) or actor.id in self.world.state.gauntlets or self.world.caravans.battle_for(actor.id):
                continue
            until = self.world.state.tavern_room_until.get(actor.id, 0)
            extra_stamina = bonus_ticks(start_minute, end, max(until, actor.housing.home_recovery_until), STAMINA_REGEN_MINUTES)
            extra_mana = bonus_ticks(start_minute, end, max(until, actor.housing.home_mana_until), MANA_REGEN_MINUTES)
            until = max(until, actor.housing.home_health_until)
            actor.stamina = min(actor.max_stamina, actor.stamina + regen_ticks + extra_stamina)
            actor.magic.mana = min(actor.magic.max_mana, actor.magic.mana + mana_ticks + extra_mana)
            if health_ticks or bonus_ticks(start_minute, end, until, interval):
                gain = ((end // interval) * actor.max_hp * 6 // 100 -
                        (start_minute // interval) * actor.max_hp * 6 // 100)
                cutoff = min(end, until)
                extra_health = (cutoff // interval * actor.max_hp * 6 // 100 -
                                start_minute // interval * actor.max_hp * 6 // 100
                                if cutoff > start_minute else 0)
                actor.hp = min(actor.max_hp, actor.hp + gain + extra_health)
            if actor.defeated_until is not None and actor.defeated_until <= end:
                actor.defeated_until = None
                self.world._emit("recovered", actor.id)
