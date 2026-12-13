"""Deterministic new-character location, with the old capital spawn replayable."""
from ..catalog import CAPITAL
from ..core.exploration import reveal

START_VILLAGE = "site-035"  # Alderwick; a wilderness site, not a service city.
START_LOCATIONS = (CAPITAL, START_VILLAGE)


def spawn_at_village(world, actor):
    """Place a new actor at Alderwick and give them a narrow route map."""
    village = next(site for site in world.geography.sites if site.id == START_VILLAGE)
    start = (village.x, village.y)
    actor.wilderness_hex = start
    actor.explored_hexes.clear()
    reveal(world, actor, start)
    # The waykeeper's map marks only the route to Crownreach, not the
    # surrounding wilderness. Use the same traversable path as travel.
    city = world.geography_settlements[CAPITAL]
    target = (city.x, city.y)
    _, previous = world.travel.terrain_routes(actor, {target})
    route = world.travel._path(start, target, previous)
    actor.explored_hexes.update(y * world.geography.width + x for x, y in route)
