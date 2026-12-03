"""Content-only equipment specifications. No world mutations or combat logic."""
from dataclasses import dataclass

@dataclass(frozen=True)
class GearSpec:
    slot: str
    attack: int
    defense: int
    base_value: int
    max_durability: int


GEAR: dict[str, GearSpec] = {
    "sword": GearSpec("weapon", 7, 0, 16, 35),
    "axe": GearSpec("weapon", 8, 0, 18, 32),
    "bow": GearSpec("weapon", 6, 0, 15, 30),
    "shield": GearSpec("offhand", 0, 5, 14, 50),
    "plate_armor": GearSpec("body", 0, 10, 45, 65),
    "leather_armor": GearSpec("body", 0, 5, 20, 40),
    "pickaxe": GearSpec("tool", 0, 1, 12, 35),  # Legacy utility gear stays equippable.
    "dagger": GearSpec("secondary", 5, 0, 12, 45),
    "iron_helm": GearSpec("helm", 0, 3, 18, 45),
    "leather_cap": GearSpec("helm", 0, 2, 10, 38),
    "iron_boots": GearSpec("boots", 0, 2, 16, 48),
    "leather_boots": GearSpec("boots", 0, 1, 10, 37),
    "iron_greaves": GearSpec("greaves", 0, 3, 19, 50),
    "leather_greaves": GearSpec("greaves", 0, 2, 13, 42),
    "iron_gauntlets": GearSpec("gloves", 0, 2, 15, 45),
    "leather_gloves": GearSpec("gloves", 0, 1, 9, 35),
}



# Fitted Oathbound pieces share steel test stats until their balance pass.
STEEL_ARMOR = ("iron_helm", "plate_armor", "iron_gauntlets", "iron_greaves", "iron_boots")
OATHBOUND_ARMOR = ("oathbound_helm", "oathbound_armor", "oathbound_gauntlets",
                   "oathbound_greaves", "oathbound_boots")
GEAR.update({kind: GEAR[steel] for kind, steel in zip(OATHBOUND_ARMOR, STEEL_ARMOR)})
