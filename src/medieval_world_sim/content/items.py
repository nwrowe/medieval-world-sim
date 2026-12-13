"""Phase I item definitions: identity and utility, never a declared rarity/price.

New goods use existing inventory/escrow ownership. Geography resource IDs and
legacy recipes stay unchanged; investigation finds and optional recipes expand
supply without changing the atlas or retroactively changing old production.
"""
from dataclasses import dataclass

@dataclass(frozen=True)
class ItemSpec:
    category: str
    description: str
    source: str
    use: str

# (id, category, description, acquisition, practical use)
# The first nine resources retain their original terrain generation.
_BASE = [
    ("iron_ore", "Resource", "Iron-bearing rock.", "Mining and local merchants", "Steel production"),
    ("coal", "Resource", "Combustible mineral fuel.", "Mining and local merchants", "Smelting"),
    ("stone", "Resource", "Unworked building stone.", "Gathering and local merchants", "Stone blocks"),
    ("timber", "Resource", "Rough harvested wood.", "Gathering and local merchants", "Planks, tools and weapons"),
    ("herbs", "Resource", "Common medicinal plants.", "Gathering and local merchants", "Remedies and brewing"),
    ("grain", "Resource", "Cereal grain.", "Gathering and local merchants", "Food and brewing"),
    ("hides", "Resource", "Untreated animal hides.", "Gathering and local merchants", "Leather"),
    ("vegetables", "Resource", "Fresh garden produce.", "Gathering and local merchants", "Meals"),
    ("meat", "Resource", "Fresh butchered meat.", "Gathering and local merchants", "Meals"),
    ("steel", "Processed", "Refined metal for strong implements.", "Steelworks", "Equipment and tools"),
    ("leather", "Processed", "Tanned, durable hide.", "Tannery", "Armor and leather goods"),
    ("planks", "Processed", "Sawn boards.", "Sawmill", "Wooden goods and equipment"),
    ("stone_blocks", "Processed", "Squared masonry stone.", "Stoneworks", "Trade; future construction supplies"),
    ("mead", "Consumable", "Fermented honeyed grain drink.", "Brewery or tavern", "Trade; taverns sell drinks separately"),
    ("bread", "Consumable", "A simple loaf.", "Bakery or provisioner", "Recover stamina and health"),
    ("meal", "Consumable", "A nourishing cooked meal.", "Tavern, bakery or provisioner", "Recover stamina and health"),
    ("healing_potion", "Consumable", "A restorative draught.", "Apothecary", "Recover health"),
    ("mana_tonic", "Consumable", "A restorative magical tonic.", "Apothecary", "Recover mana"),
]
# Find tables have weights, not rarity labels. Each find is an alternative
# to the ordinary investigation reward, never a bonus pile of free resources.
# (site kind, item id, relative weight, description, intended use)
FINDS = {
    "abandoned_mine": (
        ("copper_ore", 35, "Green-streaked metal-bearing ore.", "Copper ingots"),
        ("tin_ore", 25, "Pale metal-bearing ore.", "Tin ingots"),
        ("silver_ore", 9, "Silver-bearing mineral veins.", "Silver ingots"),
        ("rough_garnet", 3, "A deep red uncut gemstone.", "Jewelry and trade"),
    ),
    "cavern": (
        ("rock_salt", 35, "Crystalline rock salt.", "Preserved food"),
        ("sulfur", 15, "Yellow mineral powder.", "Alchemy"),
        ("rough_quartz", 10, "A translucent mineral crystal.", "Polished crystals"),
        ("rough_amethyst", 3, "A violet mineral crystal.", "Jewelry and trade"),
    ),
    "forest_shrine": (
        ("flax_fiber", 32, "Fibrous aromatic flax stems.", "Linen thread"),
        ("wild_berries", 25, "A handful of ripe berries.", "Food and brewing"),
        ("beeswax", 12, "Wax salvaged from wild hives.", "Candles and polish"),
        ("moonleaf", 5, "A silvery nocturnal plant.", "Mana remedies"),
        ("resin", 24, "Sticky tree resin.", "Varnish and torches"),
    ),
    "sunken_crypt": (
        ("grave_moss", 32, "Pale moss growing on old stone.", "Restorative remedies"),
        ("old_coin", 15, "A worn coin from a forgotten reign.", "Collect and trade"),
        ("burial_bead", 8, "A carved bead from a burial ornament.", "Collect and trade"),
        ("sealed_reliquary", 2, "A small ancient sealed vessel.", "Collect and trade"),
    ),
    "summit_ruin": (
        ("mountain_root", 32, "A hardy root from high slopes.", "Stamina remedies"),
        ("obsidian", 18, "Dark volcanic glass.", "Tools and ornaments"),
        ("broken_sigil", 8, "A fragment of an old carved symbol.", "Collect and trade"),
        ("star_shard", 2, "A curious dark metallic fragment.", "Collect and trade"),
    ),
    "ruined_watch": (
        ("scrap_iron", 35, "Recoverable iron fragments.", "Iron fittings"),
        ("charred_parchment", 15, "A damaged handwritten fragment.", "Collect and trade"),
        ("broken_compass", 7, "A damaged directional instrument.", "Collect and trade"),
        ("watchman_badge", 3, "An old insignia from a watchtower.", "Collect and trade"),
        ("wool", 30, "Unspun animal wool.", "Wool yarn"),
        ("bone_dice", 10, "A pair of worn carved dice.", "Collect and trade"),
        ("smuggler_mark", 4, "A brass emblem bearing an unknown mark.", "Collect and trade"),
    ),
    "river_temple": (
        ("river_reed", 35, "Flexible reeds from the riverbank.", "Paper and baskets"),
        ("clay", 25, "Fine workable river clay.", "Pottery"),
        ("river_pearl", 5, "A lustrous freshwater pearl.", "Jewelry and trade"),
        ("temple_medallion", 2, "A small engraved devotional emblem.", "Collect and trade"),
    ),
}

# Recipe entries: industry, output, ingredients, quantity, category, description, use.
# These are alternatives only; no existing factory defaults change.
PRODUCTS = (
    ("steelworks", "copper_ingot", {"copper_ore":2,"coal":1}, 1, "Processed", "Refined copper.", "Bronze and ornaments"),
    ("steelworks", "tin_ingot", {"tin_ore":2,"coal":1}, 1, "Processed", "Refined tin.", "Bronze"),
    ("steelworks", "silver_ingot", {"silver_ore":2,"coal":1}, 1, "Processed", "Refined silver.", "Jewelry and trade"),
    ("steelworks", "bronze_ingot", {"copper_ingot":2,"tin_ingot":1}, 2, "Processed", "A copper-tin alloy.", "Fittings and ornaments"),
    ("forge", "iron_fittings", {"scrap_iron":2,"coal":1}, 2, "Manufactured", "Simple forged hardware.", "Chests and horse tack"),
    ("forge", "horseshoes", {"steel":1}, 2, "Manufactured", "A set of forged horseshoes.", "Trade; future stable services"),
    ("forge", "bronze_brooch", {"bronze_ingot":1}, 1, "Collectible", "An ornamental bronze clasp.", "Collect and trade"),
    ("forge", "silver_ring", {"silver_ingot":1,"rough_garnet":1}, 1, "Collectible", "A silver and garnet ring.", "Collect and trade; future jewelry"),
    ("toolmaker", "polished_quartz", {"rough_quartz":1}, 1, "Processed", "A polished quartz crystal.", "Ornaments and trade"),
    ("toolmaker", "crystal_pendant", {"polished_quartz":1,"linen_thread":1}, 1, "Collectible", "A quartz pendant on a cord.", "Collect and trade"),
    ("toolmaker", "obsidian_charm", {"obsidian":1,"linen_thread":1}, 1, "Collectible", "A polished black-glass charm.", "Collect and trade"),
    ("toolmaker", "amethyst_pendant", {"rough_amethyst":1,"silver_ingot":1}, 1, "Collectible", "A purple crystal in silver.", "Collect and trade"),
    ("toolmaker", "pearl_necklace", {"river_pearl":2,"linen_thread":1}, 1, "Collectible", "A simple pearl necklace.", "Collect and trade"),
    ("leatherworker", "linen_thread", {"flax_fiber":2}, 2, "Processed", "Spun flax thread.", "Textiles and ornaments"),
    ("leatherworker", "wool_yarn", {"wool":2}, 2, "Processed", "Spun wool yarn.", "Weaving"),
    ("leatherworker", "linen_cloth", {"linen_thread":2}, 1, "Processed", "Woven linen.", "Pouches and bandages"),
    ("leatherworker", "wool_cloth", {"wool_yarn":2}, 1, "Processed", "Woven wool.", "Saddle blankets"),
    ("leatherworker", "leather_pouch", {"leather":1,"linen_thread":1}, 1, "Manufactured", "A stitched leather pouch.", "Trade; future crafting"),
    ("leatherworker", "saddle_blanket", {"wool_cloth":1,"linen_thread":1}, 1, "Manufactured", "A thick woven saddle blanket.", "Trade; future stable services"),
    ("leatherworker", "bridle", {"leather":1,"iron_fittings":1}, 1, "Manufactured", "Leather horse tack.", "Trade; future stable services"),
    ("leatherworker", "saddle", {"leather":2,"planks":1,"iron_fittings":1}, 1, "Manufactured", "A fitted riding saddle.", "Trade; future stable services"),
    ("sawmill", "wooden_chest", {"planks":2,"iron_fittings":1}, 1, "Manufactured", "A sturdy storage chest.", "Trade; future property furnishing"),
    ("sawmill", "reed_basket", {"river_reed":2,"linen_thread":1}, 1, "Manufactured", "A woven reed basket.", "Trade; future storage"),
    ("sawmill", "paper", {"river_reed":2}, 2, "Processed", "Thin pressed writing sheets.", "Journals"),
    ("sawmill", "blank_journal", {"paper":2,"leather":1}, 1, "Manufactured", "A bound notebook.", "Trade; future research and quests"),
    ("sawmill", "varnish", {"resin":2}, 1, "Processed", "A protective resin finish.", "Wooden ornaments"),
    ("sawmill", "carved_figurine", {"planks":1,"varnish":1}, 1, "Collectible", "A small polished wooden carving.", "Collect and trade"),
    ("stoneworks", "clay_cup", {"clay":2,"coal":1}, 2, "Manufactured", "A fired earthenware drinking cup.", "Trade; future tavern supplies"),
    ("stoneworks", "clay_urn", {"clay":3,"coal":1}, 1, "Collectible", "A decorated fired urn.", "Collect and trade"),
    ("toolmaker", "wax_candle", {"beeswax":1,"linen_thread":1}, 2, "Manufactured", "A tapered wax candle.", "Trade; future exploration supplies"),
    ("toolmaker", "resin_torch", {"resin":1,"timber":1}, 2, "Manufactured", "A resin-coated wooden torch.", "Trade; future exploration supplies"),
    ("provisioner", "salted_meat", {"meat":2,"rock_salt":1}, 2, "Consumable", "Salt-preserved meat.", "Recover health and stamina"),
    ("bakery", "berry_tart", {"grain":1,"wild_berries":1}, 2, "Consumable", "A sweet berry pastry.", "Recover stamina"),
    ("bakery", "hearty_loaf", {"grain":3}, 2, "Consumable", "A dense whole-grain loaf.", "Recover stamina"),
    ("tavern", "hearty_stew", {"meat":1,"vegetables":2,"rock_salt":1}, 2, "Consumable", "A hearty salted stew.", "Recover health and stamina"),
    ("brewery", "berry_cordial", {"wild_berries":2,"herbs":1}, 2, "Consumable", "A bright restorative cordial.", "Recover stamina"),
    ("apothecary", "bandage", {"linen_cloth":1,"herbs":1}, 2, "Consumable", "A clean medicinal wrapping.", "Recover health"),
    ("apothecary", "restorative_salve", {"grave_moss":1,"beeswax":1}, 1, "Consumable", "A soothing herbal salve.", "Recover health"),
    ("apothecary", "moonleaf_tonic", {"moonleaf":1,"herbs":1}, 1, "Consumable", "A concentrated moonleaf infusion.", "Recover mana"),
    ("apothecary", "root_elixir", {"mountain_root":1,"herbs":1}, 1, "Consumable", "An invigorating mountain-root draught.", "Recover stamina"),
    ("apothecary", "clarity_draught", {"moonleaf":1,"rough_quartz":1}, 1, "Consumable", "A crystalline magical restorative.", "Recover mana"),
    ("apothecary", "mineral_salve", {"sulfur":1,"beeswax":1}, 1, "Consumable", "A mineral-based restorative ointment.", "Recover health"),
)

ITEMS = {key: ItemSpec(cat, desc, source, use) for key, cat, desc, source, use in _BASE}
for site, entries in FINDS.items():
    for key, weight, desc, use in entries:
        category = "Collectible" if use == "Collect and trade" else "Resource"
        ITEMS[key] = ItemSpec(category, desc, "Investigate " + site.replace("_", " ") + " sites", use)
for industry, key, inputs, quantity, cat, desc, use in PRODUCTS:
    ITEMS[key] = ItemSpec(cat, desc, industry.replace("_", " ").title(), use)
NEW_GOODS = frozenset(ITEMS) - frozenset(row[0] for row in _BASE)
