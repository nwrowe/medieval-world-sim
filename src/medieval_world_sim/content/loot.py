"""Versioned weighted treasure tables; no browser-controlled reward rolls."""
from dataclasses import dataclass
import hashlib
import hmac


@dataclass(frozen=True)
class Drop:
    weight: int
    item: str
    quantity: int = 1
    quality: int = 0  # Nonzero means individually owned equipment.

    def view(self):
        return {"item": self.item, "name": self.item.replace("_", " ").title(),
                "quantity": self.quantity, "quality": self.quality}


# Keep deployed table versions immutable for save/journal replay.
LOOT_TABLES = {
    "hollowmere_v1": (
        Drop(45, "old_coin", 2),
        Drop(35, "grave_moss", 2),
        Drop(15, "sealed_reliquary"),
        Drop(5, "bronze_ward_ring", quality=65),
    ),
}


def roll(table, secret: bytes, identity: str) -> Drop:
    entries = LOOT_TABLES[table]
    digest = hmac.new(secret, ("dungeon_loot:" + table + ":" + identity).encode(), hashlib.sha256).digest()
    point = int.from_bytes(digest, "big") % sum(entry.weight for entry in entries)
    for entry in entries:
        if point < entry.weight:
            return entry
        point -= entry.weight
    raise AssertionError("Invalid loot weights")
