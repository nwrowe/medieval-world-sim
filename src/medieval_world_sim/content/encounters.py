"""Encounter identities and regional difficulty, separate from terrain geometry."""
from dataclasses import dataclass
from .tutorial import THIEF_SITE_ID, ROUTE_VERSIONS, TUTORIAL_ID, STOLEN_POUCH, thief_hex
from types import SimpleNamespace

@dataclass(frozen=True)
class Encounter:
    name: str
    enemy: str
    tier: int
    archetype: str
    weapon: str
    attack: int
    quest_drops: tuple[str, ...] = ()

# Authored sites in the reviewed seed-7 map. The IDs and coordinates stay
# unchanged so existing exploration saves and caravan identities remain valid.
AUTHORED = {
    "site-020": ("Briarwatch Camp", "Briarwatch Cutpurse", 1, "bandit"),
    "site-030": ("Hollowmere Crypt", "Restless Sentry", 1, "undead"),
    "site-018": ("Greyfen Crypt", "Crypt Warden", 1, "undead"),
    "site-015": ("Foxglove Cavern", "Cave Brigand", 1, "bandit"),
    "site-033": ("Ashen Barrow", "Barrow Sentinel", 1, "undead"),
    "site-012": ("Northwood Cavern", "Northwood Outlaw", 2, "bandit"),
    "site-013": ("Blackthorn Hideout", "Blackthorn Raider", 2, "bandit"),
    "site-007": ("Flintdeep Cavern", "Flintdeep Marauder", 2, "bandit"),
    "site-021": ("Mournwood Shrine", "Exiled Acolyte", 2, "mage"),
    "site-027": ("Redleaf Shrine", "Redleaf Renegade", 2, "bandit"),
    "site-032": ("Duskfen Tomb", "Duskfen Revenant", 2, "undead"),
    "site-034": ("Frostveil Barrow", "Frostveil Guardian", 2, "undead"),
    "site-014": ("Lastlight Shrine", "Lastlight Hexer", 2, "mage"),
    "site-036": ("Rillwater Temple", "Rillwater Fanatic", 2, "mage"),
    "site-028": ("Stormglass Observatory", "Stormglass Adept", 3, "mage"),
    "site-025": ("Ironpeak Observatory", "Ironpeak Sentinel", 3, "undead"),
    "site-004": ("Ironvein Mine", "Ironvein Warlord", 3, "bandit"),
    "site-011": ("Duskarrow Mine", "Duskarrow Captain", 3, "bandit"),
    "site-029": ("Shatterpeak Ruins", "Shatterpeak Conjurer", 3, "mage"),
    "site-040": ("Siltstone Temple", "Siltstone Oracle", 3, "mage"),
    "site-041": ("Deepwater Sanctum", "Deepwater Revenant", 3, "undead"),
    "site-017": ("Cinderwood Shrine", "Cinderwood Cultist", 3, "mage"),
    "site-044": ("Grimwatch Tower", "Grimwatch Captain", 3, "bandit"),
    "site-023": ("Skysunder Observatory", "Skysunder Archmage", 4, "mage"),
    "site-006": ("Dreadforge Mine", "Dreadforge Champion", 4, "bandit"),
    "site-024": ("Starfall Observatory", "Starfall Sorcerer", 4, "mage"),
    "site-016": ("Ashveil Shrine", "Ashveil Witch", 4, "mage"),
    "site-037": ("Wraithwater Temple", "Wraithwater Revenant", 4, "undead"),
    "site-038": ("Obsidian Temple", "Obsidian Warlock", 4, "mage"),
    "site-039": ("Sablewater Temple", "Sablewater Warden", 4, "undead"),
    "site-043": ("Ravenwatch Tower", "Ravenwatch Commander", 4, "bandit"),
    "site-045": ("Dawnless Tower", "Dawnless Knight", 4, "undead"),
    "site-001": ("Harrowdeep Cavern", "Harrowdeep Overlord", 4, "bandit"),
    "site-002": ("Ebonfang Cavern", "Ebonfang Marauder", 4, "bandit"),
    "site-010": ("Blackglass Cavern", "Blackglass Revenant", 4, "undead"),
}

def tutorial_thief_site(world, actor_id=None):
    story = world.state.stories.get(actor_id, {})
    version = story.get("version")
    x, y = thief_hex(version)
    return SimpleNamespace(id=THIEF_SITE_ID, x=x, y=y, kind="bandit_camp",
                           name="Northern woods" if version in ROUTE_VERSIONS else "Eastern woods", version=version)

def profile(world, site):
    if site.id == THIEF_SITE_ID:
        if getattr(site, "version", None) == TUTORIAL_ID:
            return Encounter(site.name, "Elin’s Pickpocket", 1, "bandit", "club", 1, (STOLEN_POUCH,))
        return Encounter(site.name, "Elin’s Cutpurse", 1, "bandit", "club", 1)
    if site.kind == "village":
        return None
    from .catalog import WORLD_SEED
    # Generated/private realms use the geography, not seed-7 site coordinates.
    authored = AUTHORED.get(site.id) if WORLD_SEED == 7 else None
    if authored:
        name, enemy, tier, archetype = authored
    else:
        tier = min(4, max(1, 1 + int(site.x / world.geography.width * 4)))
        if site.kind in ("summit_ruin", "river_temple", "forest_shrine"):
            archetype, enemy = "mage", "Rogue Spellcaster"
        elif site.kind == "sunken_crypt":
            archetype, enemy = "undead", "Restless Guardian"
        else:
            archetype, enemy = "bandit", "Outlaw"
        name = site.name
    weapon = {"bandit": "blade", "undead": "rusted sword", "mage": "staff"}[archetype]
    return Encounter(name, enemy, tier, archetype, weapon, (3, 5, 7, 9)[tier-1])

def site_name(world, site):
    spec = profile(world, site)
    return spec.name if spec else site.name

def enemy_id(site_id, actor_id):
    return "pve:" + site_id + ":" + actor_id

def enemy_site(identifier):
    return identifier.split(":", 2)[1] if isinstance(identifier, str) and identifier.startswith("pve:") and identifier.count(":") >= 2 else None

def enemy_name(world, identifier):
    site_id = enemy_site(identifier)
    site = tutorial_thief_site(world, identifier.split(":", 2)[2]) if site_id == THIEF_SITE_ID else next((s for s in world.geography.sites if s.id == site_id), None)
    spec = profile(world, site) if site else None
    return spec.enemy if spec else None
