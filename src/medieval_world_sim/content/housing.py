"""Property catalogue. Facilities occupy one permanent slot each."""
from dataclasses import dataclass
from types import MappingProxyType


@dataclass(frozen=True)
class HomeSpec:
    name: str
    price: int
    facility_slots: int
    rested_bonus_pct: int
    rested_effort: int


HOME_ORDER = ("room", "cottage", "townhouse", "estate", "manor", "keep", "castle", "palace")
HOMES = MappingProxyType(dict(zip(HOME_ORDER, (
    HomeSpec("Modest Dwelling", 180, 1, 5, 18),
    HomeSpec("Cottage", 800, 2, 5, 22),
    HomeSpec("Townhouse", 3500, 3, 10, 26),
    HomeSpec("Estate", 12000, 4, 10, 30),
    HomeSpec("Manor", 40000, 5, 10, 34),
    HomeSpec("Keep", 125000, 6, 15, 38),
    HomeSpec("Castle", 400000, 7, 15, 42),
    HomeSpec("Palace", 1200000, 8, 15, 46),
))))
LEGACY_HOME_PRICES = dict(zip(HOME_ORDER, (90, 350, 1100, 3600, 10000)))
LEGACY_HOME_BONUSES = dict(zip(HOME_ORDER, (0, 5, 10, 15, 20)))
LEGACY_FACILITY_PRICES = {"stable": 180, "carriage_house": 550}


@dataclass(frozen=True)
class FacilitySpec:
    name: str
    price: int
    min_home_tier: int
    materials: dict[str, int]
    description: str


FACILITIES = MappingProxyType({
    "comfortable_bed": FacilitySpec("Comfortable Bed", 120, 1, {"planks": 4, "linen_cloth": 3}, "Adds 10 rested efforts and 30 minutes of double recovery when resting at home."),
    "study_nook": FacilitySpec("Study Nook", 200, 1, {"planks": 4, "paper": 4}, "+5% magic practice XP in your home city."),
    "workbench": FacilitySpec("Workbench", 180, 1, {"planks": 5, "iron_fittings": 2}, "+5% career experience from work in your home city."),
    "stable": FacilitySpec("Private Stable", 650, 2, {"planks": 12, "iron_fittings": 4, "stone_blocks": 6}, "Supports a road horse and grants extra horse XP from local stable services."),
    "training_courtyard": FacilitySpec("Training Courtyard", 850, 2, {"stone_blocks": 12, "planks": 6}, "+10% attribute gains training in your home city."),
    "infirmary": FacilitySpec("Infirmary", 2000, 3, {"planks": 10, "linen_cloth": 8, "stone_blocks": 12}, "Adds 30 minutes of double health recovery when resting at home."),
    "carriage_house": FacilitySpec("Carriage House", 3000, 4, {"planks": 24, "iron_fittings": 8, "stone_blocks": 16}, "Supports carriage travel and its larger cargo capacity."),
    "library": FacilitySpec("Library", 4500, 4, {"planks": 20, "paper": 25, "stone_blocks": 12}, "University courses begun in your home city take 10% less time."),
    "arcane_study": FacilitySpec("Arcane Study", 12000, 5, {"polished_quartz": 10, "paper": 30, "stone_blocks": 24}, "+10% magic practice XP locally; replaces the Study Nook bonus."),
    "workshop": FacilitySpec("Workshop", 11000, 5, {"planks": 30, "iron_fittings": 16, "steel": 10}, "+10% career experience locally; replaces the Workbench bonus."),
    "enchanted_chamber": FacilitySpec("Enchanted Chamber", 35000, 6, {"polished_quartz": 24, "stone_blocks": 40, "silver_ingot": 8}, "Adds 30 minutes of double mana recovery when resting at home."),
    "grand_hall": FacilitySpec("Grand Hall", 90000, 7, {"stone_blocks": 80, "planks": 50, "linen_cloth": 30}, "Adds 10 rested efforts when resting at home."),
    "private_academy": FacilitySpec("Private Academy", 160000, 8, {"stone_blocks": 100, "paper": 100, "planks": 60}, "University courses begun locally take 15% less time; replaces the Library bonus."),
})


@dataclass(frozen=True)
class VehicleSpec:
    name: str
    price: int
    facility: str
    road_time_percent: int
    travel_cargo_limit: int


VEHICLES = MappingProxyType({
    "horse": VehicleSpec("Horse", 250, "stable", 80, 16),
    "carriage": VehicleSpec("Carriage", 950, "carriage_house", 60, 20),
})
