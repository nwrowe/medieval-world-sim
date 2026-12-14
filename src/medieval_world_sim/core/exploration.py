"""Authoritative, durable hex discovery and fog-of-war projections.

All sensitive locations and terrain resources are filtered by the server
before delivery to any client. Only coarse gray relief is public to everyone.
"""
from __future__ import annotations

from . import entities
from ..worldgen.hexgrid import hex_distance
from ..worldgen.society import _crossing_kind

BASE_SIGHT = 2
MAX_SIGHT = 7


def sight_radius(world, actor: entities.Actor) -> int:
    upgrades = world.state.merit_upgrades.get(actor.id, set())
    from ..systems.merits import perk_level
    return BASE_SIGHT + perk_level(upgrades, "awareness")


def travel_progress_index(actor: entities.Actor, now: int) -> int:
    """Index of the last completed route hex; honor actual terrain costs."""
    path = actor.travel.route_hexes
    start = actor.travel.departure_minute
    end = actor.arrival_minute
    if not path or start is None or end is None:
        return 0
    duration = max(1, end - start)
    elapsed = max(0, min(duration, now - start))
    durations = actor.travel.route_durations
    if durations:
        total = 0
        index = 0
        for step in durations:
            total += step
            if elapsed < total:
                break
            index += 1
        return min(index, len(path) - 1)
    return min(len(path) - 1, elapsed * (len(path) - 1) // duration)


def current_hex(world, actor: entities.Actor) -> tuple[int, int]:
    path = actor.travel.route_hexes
    if actor.destination is not None and path:
        return path[travel_progress_index(actor, world.minute)]
    if actor.wilderness_hex is not None:
        return actor.wilderness_hex
    settlement = world.geography_settlements[actor.city]
    return (settlement.x, settlement.y)


def nearby_indices(geography, x: int, y: int, radius: int) -> set[int]:
    """Exact six-way hex neighborhood, clipped to world bounds."""
    found = set()
    for ny in range(max(0, y - radius), min(geography.height, y + radius + 1)):
        for nx in range(max(0, x - radius), min(geography.width, x + radius + 1)):
            if hex_distance((x, y), (nx, ny)) <= radius:
                found.add(ny * geography.width + nx)
    return found


def reveal(world, actor: entities.Actor, point: tuple[int, int]) -> None:
    """Called on spawn, a traveled hex, or an Awareness purchase—not by a read."""
    x, y = point
    actor.explored_hexes.update(nearby_indices(world.geography, x, y,
                                               sight_radius(world, actor)))
    for town in world.geography.settlements:
        if hex_distance(point, (town.x, town.y)) <= sight_radius(world, actor):
            actor.discovered_cities.add(town.id)


def reveal_route_to_city(world, actor, city_id):
    """Share a route map, without discovering the surrounding countryside."""
    town = world.geography_settlements[city_id]
    target = (town.x, town.y)
    start = current_hex(world, actor)
    _, previous = world.travel.terrain_routes(actor, {target})
    route = world.travel._path(start, target, previous)
    actor.explored_hexes.update(y * world.geography.width + x for x, y in route)


def reveal_travel_progress(world, actor: entities.Actor) -> None:
    """Reveal every traversed hex exactly once, even for large time jumps."""
    path = actor.travel.route_hexes
    if not path or actor.arrival_minute is None or actor.travel.departure_minute is None:
        return
    last = travel_progress_index(actor, world.minute)
    for i in range(actor.travel.route_revealed_index + 1, last + 1):
        reveal(world, actor, path[i])
    actor.travel.route_revealed_index = max(last, actor.travel.route_revealed_index)


def public_relief(geography) -> str:
    """A non-secret grayscale surface: water, lowlands, hills, mountains.

    Deliberately excludes resources, roads, towns, ruins, water routes, and
    exact elevations. This is safe to give to an unexplored character.
    """
    def tone(t):
        if t.waterbody in ("sea", "lake"):
            return "0"
        if t.elevation_m >= 1450:
            return "4"
        if t.elevation_m >= 750:
            return "3"
        if t.elevation_m >= 250:
            return "2"
        return "1"
    return "".join(tone(tile) for tile in geography.tiles)


def marker_center(point):
    x, y = point
    return [x + (y % 2) * .5, y]


def player_map_marker(world, actor) -> dict:
    """Presentation only: current marker and the remainder of its known leg.

    The server's integer-minute hex, discovery and arrival rules are unchanged.
    At most one extra already-known leg bridges a delayed clock event.
    """
    contract = world.state.caravan_escorts.get(actor.id)
    if contract and contract.phase == "fighting":
        trip = world.caravans._trip_for(contract)
        point, following, fraction = trip.position(world.minute)
        marker = [a+(b-a)*fraction for a,b in zip(marker_center(point),marker_center(following))]
        return {"marker_position":marker,"marker_motion":None}
    marker = marker_center(current_hex(world, actor))
    motion = None
    travel = actor.travel
    if actor.destination is not None and travel.route_hexes and travel.route_durations:
        index = travel_progress_index(actor, world.minute)
        if index < len(travel.route_hexes) - 1:
            following = travel.route_hexes[index + 1]
            if following[1] * world.geography.width + following[0] in actor.explored_hexes:
                leg_start = travel.departure_minute + sum(travel.route_durations[:index])
                duration = travel.route_durations[index]
                target = marker_center(following)
                fraction = max(0, min(1, (world.minute - leg_start) / duration))
                marker = [a + (b - a) * fraction for a, b in zip(marker, target)]
                motion = {"minute": world.minute, "end_minute": leg_start + duration,
                          "target": target}
                if (index + 2 < len(travel.route_hexes)
                        and travel.route_hexes[index+2][1] * world.geography.width
                        + travel.route_hexes[index+2][0] in actor.explored_hexes):
                    motion["next"] = {"end_minute": leg_start + duration + travel.route_durations[index+1],
                                      "target": marker_center(travel.route_hexes[index+2])}
    return {"marker_position": marker, "marker_motion": motion}


def map_projection(world, actor: entities.Actor) -> dict:
    """Only reveal information within the actor's *durable* explored set."""
    geography = world.geography
    pos = current_hex(world, actor)
    visible = nearby_indices(geography, *pos, sight_radius(world, actor))
    observed = actor.explored_hexes
    # A never-seen hex is public relief only; no resource, exact elevation,
    # settlement position/name or site data is included in this response.
    roads = set()
    edges = set()
    paved = set()
    crossings = set()
    for road in geography.roads:
        for a, b in zip(road.path, road.path[1:]):
            ia = a[1] * geography.width + a[0]
            ib = b[1] * geography.width + b[0]
            if ia in observed and ib in observed:
                edge = (ia, ib) if ia < ib else (ib, ia)
                edges.add(edge)
                if road.surface == "cobblestone":
                    paved.add(edge)
                roads.update((ia, ib))
                # Preserve the surveyed approach direction for bridge rails.
                # The direction is disclosed only when both cells are known.
                kind = _crossing_kind(geography.tiles[ia], geography.tiles[ib])
                if kind:
                    crossings.add((ia, ib, kind))
    landmarks = {}
    for site in geography.sites:
        index = site.y * geography.width + site.x
        if index in observed:
            from ..content.encounters import profile
            spec = profile(world, site) if world.state.combat_attributes_v2 else None
            landmarks.setdefault(index, []).append({"name":spec.name if spec else site.name,"kind":site.kind,
                **({"tier": spec.tier} if spec else {})})
    for mark in geography.landmarks:
        index = mark.y * geography.width + mark.x
        if index in observed:
            landmarks.setdefault(index, []).append({"name":mark.name,"kind":mark.kind})
    details = []
    rivers = []
    for index in sorted(observed):
        tile = geography.tiles[index]
        if tile.river and tile.drains_to is not None:
            dx, dy = tile.drains_to
            downstream = dy * geography.width + dx
            if downstream in observed:
                rivers.append([index, downstream, tile.flow])
        details.append({
            "i": index, "biome": tile.biome,
            "elevation_m": tile.elevation_m,
            "road": index in roads,
            "resources": dict(tile.resources),
            "sites": landmarks.get(index, []),
            "visible": index in visible,
        })
    towns = [{
        "id": town.id, "name": town.name, "x": town.x, "y": town.y,
        "current": (town.x, town.y) == pos and actor.destination is None,
    } for town in geography.settlements
        if town.y * geography.width + town.x in observed]
    steps = world.travel.quote_hex_routes(actor)
    journey = None
    travel = actor.travel
    player_marker = player_map_marker(world, actor)
    if actor.destination is not None and travel.route_hexes:
        route = travel.route_hexes
        elapsed = max(0, world.minute - travel.departure_minute)
        duration = actor.arrival_minute - travel.departure_minute
        journey = {
            "label": world.travel.label(route[-1]) if
                route[-1][1] * geography.width + route[-1][0] in observed else "Destination",
            "elapsed": elapsed,
            "duration": duration,
        }
    elif travel.paused_target is not None:
        target = travel.paused_target
        if target[1] * geography.width + target[0] in observed:
            journey = {"paused": True, "label": world.travel.label(target),
                       "target": list(target),
                       "reachable": any((step["x"], step["y"]) == target for step in steps)}
    explored_percent = round(100 * len(observed) / len(geography.tiles), 1)
    return {
        "steps": steps, "journey": journey,
        "caravans": world.caravans.visible(actor, visible),
        "escort": world.caravans.assignment(actor),
        "raid": world.caravans.raid_assignment(actor),
        "departures": world.caravans.upcoming(actor),
        "explored_percent": explored_percent,
        "width": geography.width, "height": geography.height, "cell_km": geography.cell_km,
        "relief": public_relief(geography),
        "tiles": details,
        "roads": [list(edge) for edge in sorted(edges)],
        "paved_edges": [list(edge) for edge in sorted(paved)],
        "rivers": rivers,
        "crossings": [list(edge) for edge in sorted(crossings)],
        "towns": towns, "position": list(pos), **player_marker,
        "in_wilderness": actor.wilderness_hex is not None,
        "sight_radius": sight_radius(world, actor),
        "explored_count": len(observed), "total_hexes": len(geography.tiles),
    }
