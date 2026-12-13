"""Data-only equipment specifications and Phase II manufacturing definitions.

Material/armor class describe function, not a prescribed rarity or market price.
Existing item IDs, base stats, durability and historical prices are retained.
"""
from dataclasses import dataclass, replace

@dataclass(frozen=True)
class GearSpec:
    slot: str
    attack: int
    defense: int
    base_value: int
    max_durability: int
    material: str = ""
    armor_class: str = ""
    set_id: str = ""
    modifiers: tuple[tuple[str, int], ...] = ()
    family: str = ""

GEAR: dict[str, GearSpec] = {
    "sword": GearSpec("weapon", 7, 0, 16, 35, "Steel", family="Sword"),
    "axe": GearSpec("weapon", 8, 0, 18, 32, "Steel", family="Axe"),
    "bow": GearSpec("weapon", 6, 0, 15, 30, "Wood", family="Bow"),
    "shield": GearSpec("offhand", 0, 5, 14, 50, "Wood and steel", family="Shield"),
    "plate_armor": GearSpec("body", 0, 10, 45, 65),
    "leather_armor": GearSpec("body", 0, 5, 20, 40),
    "pickaxe": GearSpec("tool", 0, 1, 12, 35, "Steel", family="Tool"),
    "dagger": GearSpec("secondary", 5, 0, 12, 45, "Steel", family="Dagger"),
    "iron_helm": GearSpec("helm", 0, 3, 18, 45),
    "leather_cap": GearSpec("helm", 0, 2, 10, 38),
    "iron_boots": GearSpec("boots", 0, 2, 16, 48),
    "leather_boots": GearSpec("boots", 0, 1, 10, 37),
    "iron_greaves": GearSpec("greaves", 0, 3, 19, 50),
    "leather_greaves": GearSpec("greaves", 0, 2, 13, 42),
    "iron_gauntlets": GearSpec("gloves", 0, 2, 15, 45),
    "leather_gloves": GearSpec("gloves", 0, 1, 9, 35),
}

# The permanent quality-10 vendor floor only covers entry equipment.
LEGACY_STARTER_KINDS = tuple(GEAR)
ARMOR_SLOTS = ("helm", "body", "gloves", "greaves", "boots")
STEEL_ARMOR = ("iron_helm", "plate_armor", "iron_gauntlets", "iron_greaves", "iron_boots")
LEATHER_ARMOR = ("leather_cap", "leather_armor", "leather_gloves", "leather_greaves", "leather_boots")
OATHBOUND_ARMOR = ("oathbound_helm", "oathbound_armor", "oathbound_gauntlets",
                   "oathbound_greaves", "oathbound_boots")
GEAR.update({kind: GEAR[steel] for kind, steel in zip(OATHBOUND_ARMOR, STEEL_ARMOR)})

# Each piece contributes a small percentage modifier. Full matching five-piece
# sets give an additional effect; mixing is viable, rather than compulsory.
CLASS_MODIFIERS = {
    "Cloth": (("focus", 2), ("resolve", 1)),
    "Light": (("agility", 2),),
    "Medium": (("precision", 1), ("resolve", 1)),
    "Heavy": (("defense", 2), ("agility", -1)),
}
SET_BONUSES = {
    "leather": (("agility", 5),),
    "steel_plate": (("defense", 5),),
    "oathbound": (("resolve", 8), ("focus", 4)),
    "linen": (("focus", 5),),
    "wool": (("resolve", 5),),
    "studded_leather": (("agility", 5), ("precision", 3)),
    "bronze_scale": (("resolve", 5),),
    "riveted_mail": (("precision", 5),),
    "tempered_plate": (("defense", 5), ("strength", 3)),
}

def _decorate(kinds, material, armor_class, set_id):
    for kind in kinds:
        GEAR[kind] = replace(GEAR[kind], material=material, armor_class=armor_class,
                             set_id=set_id, modifiers=CLASS_MODIFIERS[armor_class])

_decorate(LEATHER_ARMOR, "Leather", "Light", "leather")
_decorate(STEEL_ARMOR, "Steel plate", "Heavy", "steel_plate")
_decorate(OATHBOUND_ARMOR, "Oathbound steel", "Heavy", "oathbound")

# (industry, gear ID, ingredient quantities). Each recipe produces one unique
# gear instance through the existing company quality/ownership system.
GEAR_RECIPES = []

def _armor(set_id, material, armor_class, suffixes, defenses, values, durability,
           industry, ingredients, component=None):
    """Five pieces with region-specific protection and explicit recipes."""
    kinds = []
    for i, (slot, suffix) in enumerate(zip(ARMOR_SLOTS, suffixes)):
        kind = f"{set_id}_{suffix}"
        GEAR[kind] = GearSpec(slot, 0, defenses[i], values[i], durability[i],
                              material, armor_class, set_id, CLASS_MODIFIERS[armor_class])
        inputs = {key: amount * (2 if slot == "body" else 1) for key, amount in ingredients.items()}
        if component:
            inputs[component] = 1
        GEAR_RECIPES.append((industry, kind, inputs))
        kinds.append(kind)
    return tuple(kinds)

LINEN_ARMOR = _armor("linen", "Linen", "Cloth", ("hood","robe","wraps","leggings","shoes"),
                     (1,3,1,1,1),(10,24,9,12,10),(34,42,34,36,34),
                     "leatherworker", {"linen_cloth":1}, "linen_thread")
_armor("wool", "Wool", "Cloth", ("hood","robe","wraps","leggings","shoes"),
       (2,4,1,2,1),(18,38,14,20,16),(40,48,38,42,40),
       "leatherworker", {"wool_cloth":1}, "linen_thread")
_armor("studded_leather", "Studded leather", "Light", ("cap","armor","gloves","greaves","boots"),
       (3,7,2,3,2),(28,60,23,32,26),(48,62,45,50,48),
       "leatherworker", {"leather":1}, "iron_fittings")
_armor("bronze_scale", "Bronze", "Medium", ("helm","armor","gauntlets","greaves","boots"),
       (3,7,2,3,2),(30,64,25,35,29),(50,65,48,54,52),
       "armorer", {"bronze_ingot":1}, "leather")
_armor("riveted_mail", "Steel mail", "Medium", ("coif","armor","gloves","greaves","boots"),
       (4,8,3,4,3),(43,85,35,48,40),(60,74,55,64,58),
       "armorer", {"steel":1}, "iron_fittings")
_armor("tempered_plate", "Tempered steel", "Heavy", ("helm","armor","gauntlets","greaves","boots"),
       (5,13,4,5,4),(70,145,58,80,65),(80,105,75,90,80),
       "armorer", {"steel":2,"coal":1}, "leather")

# Oathbound has a distinct high-magic-resistance set effect, but preserves its
# approved art and old physical base statistics. Obtained via skilled crafting,
# not a permanent starter shop. Phase I discoveries feed the commissioned set.
for kind, slot in zip(OATHBOUND_ARMOR, ARMOR_SLOTS):
    GEAR_RECIPES.append(("armorer", kind,
                         {"steel":4 if slot=="body" else 2,"leather":1,"star_shard":1}))

def _gear(kind, slot, attack, defense, value, durability, material, family,
          industry, inputs, modifiers=()):
    GEAR[kind] = GearSpec(slot, attack, defense, value, durability, material,
                          modifiers=modifiers, family=family)
    GEAR_RECIPES.append((industry, kind, inputs))

_gear("bronze_sword","weapon",6,0,24,42,"Bronze","Sword","forge",{"bronze_ingot":2,"timber":1},(("precision",3),))
_gear("steel_longsword","weapon",10,0,55,60,"Steel","Sword","weaponsmith",{"steel":2,"leather":1},(("precision",4),))
_gear("steel_war_axe","weapon",12,0,70,58,"Steel","Axe","weaponsmith",{"steel":3,"planks":1},(("strength",4),("precision",-3)))
_gear("steel_mace","weapon",10,0,60,70,"Steel","Mace","forge",{"steel":2,"iron_fittings":1},(("strength",3),))
_gear("steel_spear","weapon",9,0,55,62,"Steel","Spear","forge",{"steel":1,"planks":2},(("precision",5),))
_gear("recurve_bow","weapon",9,0,65,48,"Wood and linen","Bow","bowyer",{"planks":2,"linen_thread":2,"resin":1},(("precision",6),))
_gear("obsidian_dagger","secondary",7,0,60,45,"Obsidian","Dagger","toolmaker",{"obsidian":2,"leather":1},(("precision",3),))
_gear("steel_dagger","secondary",7,0,45,60,"Steel","Dagger","weaponsmith",{"steel":1,"leather":1})
_gear("quartz_staff","weapon",4,0,55,58,"Quartz and wood","Staff","toolmaker",{"polished_quartz":1,"planks":2},(("focus",8),))
_gear("moonleaf_wand","weapon",3,0,65,42,"Wood and moonleaf","Wand","toolmaker",{"moonleaf":1,"planks":1,"silver_ingot":1},(("focus",10),))
_gear("bronze_buckler","offhand",0,4,32,55,"Bronze","Shield","shieldmaker",{"bronze_ingot":1,"planks":1},(("agility",3),))
_gear("steel_kite_shield","offhand",0,8,75,82,"Steel","Shield","shieldmaker",{"steel":2,"planks":2},(("agility",-3),))
# These are distinct gear instances manufactured from existing tradeable
# jewelry goods, never reinterpret existing stackable item IDs as equipment.
_gear("garnet_signet","ring",0,0,65,70,"Silver and garnet","Jewelry","toolmaker",{"silver_ring":1,"iron_fittings":1},(("strength",5),))
_gear("bronze_ward_ring","ring",0,0,42,65,"Bronze","Jewelry","toolmaker",{"bronze_brooch":1,"polished_quartz":1},(("resolve",5),))
_gear("quartz_amulet","amulet",0,0,65,70,"Quartz","Jewelry","toolmaker",{"crystal_pendant":1,"silver_ingot":1},(("focus",5),))
_gear("pearl_amulet","amulet",0,0,75,70,"Pearl","Jewelry","toolmaker",{"pearl_necklace":1,"linen_thread":1},(("agility",5),))

STARTER_KINDS = (*LEGACY_STARTER_KINDS, *LINEN_ARMOR)

def equipment_modifiers(kinds):
    """Bounded additive percentage totals; set bonuses require all five slots."""
    mods = {}
    sets = {}
    for kind in kinds:
        spec = GEAR[kind]
        for attr, pct in spec.modifiers:
            mods[attr] = mods.get(attr, 0) + pct
        if spec.set_id:
            sets.setdefault(spec.set_id,set()).add(spec.slot)
    active = sorted(key for key, slots in sets.items() if set(ARMOR_SLOTS) <= slots)
    for key in active:
        for attr, pct in SET_BONUSES[key]:
            mods[attr] = mods.get(attr, 0) + pct
    return ({key:max(-25,min(25,pct)) for key,pct in mods.items() if pct}, active)
