"""Quality-bearing gear instances and equipment value/formula utilities."""
from __future__ import annotations
from dataclasses import dataclass
from hashlib import sha256
from .content.equipment_specs import GearSpec, GEAR, STARTER_KINDS, LINEN_ARMOR

# Each starter gear type is purchasable as a weak quality-10 version
# in the capital; regional settlements carry subsets. Gold goes to an explicit sink; gear creation is logged.
STARTER_QUALITY = 10
STARTER_PRICES = {kind: GEAR[kind].base_value for kind in STARTER_KINDS}

def regional_starter_prices(city, deposits):
    """Available basic gear by city. Premium gear is always manufactured."""
    if city == "crownreach":
        return dict(STARTER_PRICES)
    common = {"sword", "dagger", "shield", "leather_armor", "leather_cap",
              "leather_boots", "pickaxe", "linen_robe", "linen_hood"}
    if deposits.get("iron_ore", 0) or deposits.get("coal", 0):
        common.update(("axe","plate_armor","iron_helm","iron_boots","iron_gauntlets","iron_greaves"))
    if deposits.get("timber", 0):
        common.add("bow")
    if deposits.get("hides", 0):
        common.update(("leather_gloves","leather_greaves"))
    if deposits.get("grain", 0) or deposits.get("vegetables",0):
        common.update(LINEN_ARMOR)
    return {kind: (STARTER_PRICES[kind]*115+99)//100
            for kind in STARTER_KINDS if kind in common}

def repair_price(item):
    missing = item.max_durability - item.durability
    if not missing:
        return 0
    # Pay proportional restoration of base production cost plus workmanship.
    return max(1, (GEAR[item.kind].base_value * missing * (100 + item.quality)
                   + 250 * item.max_durability - 1) // (250 * item.max_durability))


@dataclass
class GearItem:
    id: int
    kind: str
    quality: int
    durability: int
    max_durability: int
    origin: str

    def __post_init__(self) -> None:
        if self.kind not in GEAR or not 1 <= self.quality <= 100:
            raise ValueError("Unknown gear type or invalid quality")
        if not 0 < self.durability <= self.max_durability:
            raise ValueError("Invalid gear durability")


def rarity(quality: int) -> str:
    if not 1 <= quality <= 100:
        raise ValueError("Quality must be between 1 and 100")
    if quality >= 95:
        return "legendary"
    if quality >= 80:
        return "masterwork"
    if quality >= 60:
        return "superior"
    if quality >= 40:
        return "fine"
    if quality >= 20:
        return "common"
    return "rough"


def crafted_quality(seed: int, worker_id: str, company_id: str, minute: int, serial: int) -> int:
    """Repeatable, quality-skewed roll: 20-100; exceptional items uncommon."""
    key = f"{seed}:{worker_id}:{company_id}:{minute}:{serial}".encode()
    fraction = int.from_bytes(sha256(key).digest()[:8], "big") / (2**64)
    return 20 + int(80 * (1.0 - fraction) ** 3)


def suggested_value(item: GearItem) -> int:
    """Indicative value only. Markets may set any nonnegative asking price."""
    base = GEAR[item.kind].base_value
    quality_multiplier = 1 + (item.quality / 35) ** 2
    condition = item.durability / item.max_durability
    return max(1, round(base * quality_multiplier * condition))


def effective_attack(item: GearItem) -> int:
    return round(GEAR[item.kind].attack * (0.75 + item.quality / 100))


def effective_defense(item: GearItem) -> int:
    return round(GEAR[item.kind].defense * (0.75 + item.quality / 100))
