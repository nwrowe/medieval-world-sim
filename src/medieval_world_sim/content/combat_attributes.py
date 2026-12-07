"""Starting allocation and shared combat attribute math (no browser dependencies)."""
from ..errors import ActionError

ATTRIBUTES = ("strength", "defense", "precision", "agility", "focus", "resolve")
STARTING_STATS = dict(zip(ATTRIBUTES, (17, 17, 17, 17, 16, 16)))
STARTING_POINTS = 100

def validate_allocation(stats):
    if (type(stats) is not dict or set(stats) != set(ATTRIBUTES)
            or any(type(v) is not int or v < 1 for v in stats.values())
            or sum(stats.values()) != STARTING_POINTS):
        raise ActionError("Allocate exactly 100 points, with at least 1 in each attribute")
    return {key: stats[key] for key in ATTRIBUTES}

def set_attributes(actor, stats):
    for key in ATTRIBUTES:
        setattr(actor.progression, key, stats[key])

def initialize_actor(actor, *, pending=False):
    # Preserve previously earned Strength/Defense, including martial capstones.
    stats = dict(STARTING_STATS)
    stats["strength"] += actor.strength - 1
    stats["defense"] += actor.defense - 1
    set_attributes(actor, stats)
    actor.progression.combat_allocated = not pending

def activate_attributes(world, *, pending_hero=False):
    if world.state.combat_attributes_v2:
        return
    for actor in world.actors.values():
        initialize_actor(actor, pending=pending_hero and actor.kind == "human")
    world.state.combat_attributes_v2 = True

def hit_probability(precision, agility):
    return .10 + .85 / (1 + (max(1, agility) / (2 * max(1, precision))) ** 1.5)

def damage_multiplier(offense, defense):
    return 2 * max(1, offense) / (max(1, offense) + max(1, defense))

def training_location(world, actor):
    if actor.destination is not None or actor.hp <= 0 or actor.defeated_until is not None:
        return None
    if actor.wilderness_hex is None:
        return actor.city
    # Alderwick is presently a village site, not a full city-service settlement.
    if any(site.name == "Alderwick" and site.kind == "village" and
           (site.x, site.y) == actor.wilderness_hex for site in world.geography.sites):
        return "Alderwick"
    return None

def guard_attributes(actor, tier, *, raider=False):
    value = 13 + 4 * tier
    set_attributes(actor, dict(strength=value, defense=value-(3 if raider else 0),
                               precision=value, agility=value, focus=6+tier,
                               resolve=value))
    actor.progression.combat_allocated = True
