"""Dynamic geographic town fixtures replacing obsolete five-city test IDs.

The names IRONVALE / EMBERFALL / GREENHOLLOW / GOLDMEADOW denote test roles
only; their values are real, distinct generated town IDs selected by actual
resource potential. They are not runtime aliases or extra fictitious cities.
"""
from medieval_world_sim.catalog import CAPITAL, GEOGRAPHY

_available = [s for s in GEOGRAPHY.settlements if s.id != CAPITAL]


def _town(resource: str) -> str:
    global _available
    if not _available:
        raise AssertionError("Not enough geographical settlements for test roles")
    chosen = max(_available,
                 key=lambda s: (s.production.get(resource, 0),
                                s.population, s.id))
    _available.remove(chosen)
    return chosen.id


IRONVALE = _town("iron_ore")
EMBERFALL = _town("coal")
GREENHOLLOW = _town("timber")
GOLDMEADOW = _town("grain")


def charted_world(*args, **kwargs):
    """Non-exploration unit fixtures have already surveyed the realm."""
    from medieval_world_sim.core.engine import WorldEngine
    world = WorldEngine(*args, **kwargs)
    for actor in world.actors.values():
        actor.explored_hexes.update(range(len(world.geography.tiles)))
        actor.discovered_cities.update(world.cities)
    return world


def scout_to(world, actor_id, destination, action, advance):
    """Perform real journalable scouting steps until a named destination is known."""
    from medieval_world_sim.core.exploration import current_hex
    from medieval_world_sim.errors import ActionError
    from medieval_world_sim.worldgen.hexgrid import hex_distance
    town = world.geography_settlements[destination]
    target = (town.x, town.y)
    for n in range(160):
        actor = world.actors[actor_id]
        start = current_hex(world, actor)
        if start == target:
            return
        try:
            world.travel.plan_hex_journey(actor, target)
            return
        except ActionError:
            pass
        costs, previous = world.travel.terrain_routes(actor, {target})
        assert target in costs
        path = world.travel._path(start, target, previous)
        candidates = [p for p in path[1:] if
                      p[1]*world.geography.width+p[0] in actor.explored_hexes]
        # Move along the contiguous explored prefix, revealing the next ring.
        end = start
        for p in path[1:]:
            if p not in candidates:
                break
            end = p
        assert end != start
        quote = world.travel.plan_hex_journey(actor, end)[0]
        action("explore_hex", {"x": end[0], "y": end[1]}, f"scout-{destination}-{n}")
        advance(quote, f"scout-arrive-{destination}-{n}")
    raise AssertionError("Scouting failed to reach destination")


def chart_multiplayer(game, *actor_ids):
    """Pre-surveyed fixtures for unrelated persistence/combat/HTTP tests."""
    from medieval_world_sim.web import checkpoint
    for actor_id in actor_ids:
        actor = game.world.actors[actor_id]
        actor.explored_hexes.update(range(len(game.world.geography.tiles)))
        actor.discovered_cities.update(game.world.cities)
    with game.db:
        checkpoint.save(game, force=True)


def scout_session(game, destination):
    scout_to(game.world, "hero", destination, game.action,
             lambda minutes, request_id: game.advance(minutes))


class CapitalStartFixture:
    """City-service tests explicitly use the replayable pre-village spawn.

    These tests begin at a capital service, not at the tutorial. Patch only
    the spawn selection for the duration of the test, including its setup;
    production registration and the dedicated story tests use Alderwick.
    """
    def run(self, result=None):
        from unittest.mock import patch
        with patch("medieval_world_sim.web.session.START_CITY", CAPITAL), \
             patch("medieval_world_sim.web.accounts.START_CITY", CAPITAL):
            return super().run(result)
