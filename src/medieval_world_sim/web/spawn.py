"""Deterministic new-character location, with the old capital spawn replayable."""
from ..catalog import CAPITAL
from ..core.exploration import reveal, reveal_route_to_city

START_VILLAGE = "site-035"  # Alderwick; a wilderness site, not a service city.
START_LOCATIONS = (CAPITAL, START_VILLAGE)


def spawn_at_village(world, actor, *, reveal_capital_route=True):
    """Place a new actor at Alderwick with local sight; older stories also grant a route map."""
    village = next(site for site in world.geography.sites if site.id == START_VILLAGE)
    start = (village.x, village.y)
    actor.wilderness_hex = start
    actor.explored_hexes.clear()
    reveal(world, actor, start)
    if reveal_capital_route:
        # Preserve the starting route granted to prior tutorial versions.
        reveal_route_to_city(world, actor, CAPITAL)
