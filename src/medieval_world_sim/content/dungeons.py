"""Authored solo dungeon definitions; separate from ordinary bounty encounters."""
from dataclasses import dataclass
from .encounters import Encounter


@dataclass(frozen=True)
class Room:
    name: str
    enemy: str
    level: int
    base_stat: int
    archetype: str = "undead"
    weapon: str = "rusted sword"
    attack: int = 3

    def encounter(self, dungeon):
        return Encounter(dungeon, self.enemy, 1, self.archetype, self.weapon, self.attack)


@dataclass(frozen=True)
class Dungeon:
    name: str
    rooms: tuple[Room, ...]
    loot_table: str


DUNGEONS = {
    "site-030": Dungeon("Hollowmere Crypt", (
        Room("Entrance passage", "Restless Sentry", 1, 8),
        Room("Burial chamber", "Crypt Revenant", 1, 10),
        Room("Inner sanctum", "Hollowmere Guardian", 2, 15),
    ), "hollowmere_v1"),
}


def definition(site):
    # IDs are authored against the canonical realm; do not install the crypt
    # at an unrelated site in an alternate map.
    from .catalog import WORLD_SEED
    return DUNGEONS.get(site.id) if WORLD_SEED == 7 and site.kind == "sunken_crypt" else None


def enemy_id(site_id, stage, actor_id):
    # Retain the existing private PvE namespace and include a room number for
    # stable battle-report names even after the transient enemy is removed.
    return f"pve:{site_id}~{stage}:{actor_id}"


def enemy_room(identifier):
    if not isinstance(identifier, str) or not identifier.startswith("pve:"):
        return None
    parts = identifier.split(":", 2)
    if len(parts) != 3:
        return None
    site_id, sep, stage = parts[1].partition("~")
    if not sep or site_id not in DUNGEONS or not stage.isascii() or not stage.isdigit() or len(stage) != 1:
        return None
    dungeon = DUNGEONS[site_id]
    stage = int(stage)
    if not 1 <= stage <= len(dungeon.rooms):
        return None
    return site_id, stage, dungeon.rooms[stage - 1]
