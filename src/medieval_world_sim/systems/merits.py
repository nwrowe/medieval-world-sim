"""Finite achievement rewards and one-time merit purchases (no combat inflation)."""
from dataclasses import dataclass
from ..errors import ActionError
from .curriculum import SCHOOLS
from ..catalog import RAW_RESOURCES
from ..content.housing import HOMES, FACILITIES, VEHICLES
from ..equipment import suggested_value

CARAVAN_MILESTONES = (1, 10, 50, 100, 500)
CARAVAN_RANKS = ("I", "II", "III", "IV", "V")

WEALTH_MILESTONES = (1_000, 5_000, 10_000, 25_000, 100_000, 500_000, 1_000_000)


def net_worth_estimate(world, actor, resale_prices=None):
    """One valuation shared by the character page and Renown eligibility."""
    housing = actor.housing
    if resale_prices is None:
        resale_prices = {item: world.regional_quote(actor.city, item).player_sell_price
                         for item in RAW_RESOURCES if actor.inventory.get(item, 0)}
    worth = actor.gold + (HOMES[housing.tier].price if housing.tier else 0)
    worth += sum(FACILITIES[k].price for k in housing.facilities)
    worth += sum(VEHICLES[k].price for k in housing.vehicles)
    worth += sum(n * resale_prices.get(item, 0) for item, n in actor.inventory.items())
    for city, goods in actor.storage.items():
        worth += sum(n * world.regional_quote(city, item).player_sell_price
                     for item, n in goods.items() if n and item in RAW_RESOURCES)
    worth += sum(suggested_value(world.gear[gid]) for gid in actor.gear_ids)
    worth += sum(suggested_value(world.gear[gid])
                 for ids in actor.stored_gear.values() for gid in ids)
    return worth

@dataclass(frozen=True)
class Achievement:
    name: str
    description: str
    award: int = 1
    category: str | None = None

ACHIEVEMENTS = {
    "first_steps": Achievement("First Steps", "Create your character"),
    "apprentice": Achievement("Apprentice", "Reach level 2"),
    "roadfarer": Achievement("Roadfarer", "Complete a journey"),
    "spellbound": Achievement("Spellbound", "Begin studying your first spell"),
    "challenger": Achievement("Challenger", "Win a turn-based duel"),
    "stablehand": Achievement("Stablehand", "Own a racehorse", category="Arena"),
    "rider": Achievement("Rider", "Complete your first race", category="Arena"),
    "run_the_gauntlet": Achievement("Run the Gauntlet", "Defeat all ten Gauntlet opponents in one run", category="Arena"),
    "gauntlet_contender": Achievement("Arena Contender", "Defeat five opponents in a single Gauntlet", category="Arena"),
    "horse_trainer": Achievement("Seasoned Mount", "Earn 50 experience with a horse", category="Arena"),
    **{f"arena_races_{n}": Achievement(f"Race Veteran {CARAVAN_RANKS[i]}", f"Finish {n} races", category="Arena")
       for i,n in enumerate((10, 50, 100, 500))},
    **{f"arena_wins_{n}": Achievement(f"Race Champion {CARAVAN_RANKS[i]}", f"Win {n} race" + ("s" if n!=1 else ""), category="Arena")
       for i,n in enumerate((1, 10, 50, 100, 500))},
    **{f"arena_gauntlets_{n}": Achievement(f"Gladiator {CARAVAN_RANKS[i]}", f"Complete {n} full Gauntlets", category="Arena")
       for i,n in enumerate((5, 25, 100))},
    "guild_founder": Achievement("Banner Bearer", "Found a guild"),
    "explore_25": Achievement("Cartographer I", "Explore 25% of the world"),
    "explore_50": Achievement("Cartographer II", "Explore 50% of the world"),
    "explore_75": Achievement("Cartographer III", "Explore 75% of the world"),
    "explore_100": Achievement("Master Cartographer", "Explore 100% of the world"),
    **{f"caravan_raid_{n}": Achievement(f"Road Reaver {CARAVAN_RANKS[i]}", f"Defeat {n} caravan" + ("s" if n != 1 else ""))
       for i, n in enumerate(CARAVAN_MILESTONES)},
    **{f"caravan_protect_{n}": Achievement(f"Road Guardian {CARAVAN_RANKS[i]}", f"Protect {n} caravan" + ("s" if n != 1 else "") + " from attack")
       for i, n in enumerate(CARAVAN_MILESTONES)},
    **{f"pve_victories_{n}": Achievement(
        f"Monster Hunter {CARAVAN_RANKS[i]}", f"Win {n} PvE encounter" + ("s" if n != 1 else ""), category="PvE")
       for i, n in enumerate((1, 10, 50, 100, 500))},
    **{f"pve_bounties_{n}": Achievement(
        f"Bounty Hunter {CARAVAN_RANKS[i]}", f"Complete {n} bounty contract" + ("s" if n != 1 else ""), category="PvE")
       for i, n in enumerate((1, 10, 50, 100, 250))},
    **{f"pve_sites_{n}": Achievement(
        f"Dungeon Delver {CARAVAN_RANKS[i]}", f"Win encounters at {n} distinct sites", category="PvE")
       for i, n in enumerate((5, 15, 30))},
    **{f"pve_tier_{tier}": Achievement(name, f"Defeat a Tier {tier} encounter", category="PvE")
       for tier, name in ((2, "Seasoned Adventurer"), (3, "Veteran Slayer"), (4, "Dreadbane"))},
    **{f"wealth_{threshold}": Achievement(
        f"Fortune {index + 1}", f"Reach an estimated net worth of {threshold:,} gold")
       for index, threshold in enumerate(WEALTH_MILESTONES)},
    **{"school:" + school: Achievement(
        name + " Scholar", "Complete all eight courses in " + name)
       for school, (name, _, _, _) in SCHOOLS.items()},
}
from ..content.combat_attributes import ATTRIBUTES

MAX_PERK_LEVEL = 5
PERK_TRACKS = {
    "horsemanship": ("Horsemanship", lambda level: f"+{2 * level} to your horse-race score"),
    "awareness": ("Awareness", lambda level: f"See and explore within {2 + level} hexes"),
    "roadcraft": ("Roadcraft", lambda level: f"{5 * level}% shorter road journeys"),
    "critical_rate": ("Critical Rate", lambda level: f"+{level}% critical hit chance"),
    **{attribute: (attribute.title(), lambda level, attr=attribute: f"+{2 * level}% {attr.title()}") for attribute in ATTRIBUTES},
}
MERIT_UPGRADES = {
    f"{track}_{level}": {
        "name": name, "track": track, "level": level, "cost": level,
        "description": describe(level),
    }
    for track, (name, describe) in PERK_TRACKS.items()
    for level in range(1, MAX_PERK_LEVEL + 1)
}


def perk_level(owned, track):
    """Return the contiguous purchased level, never skipping a prerequisite."""
    level = 0
    while level < MAX_PERK_LEVEL and f"{track}_{level + 1}" in owned:
        level += 1
    return level


def roadcraft_minutes(minutes, owned):
    return max(1, (minutes * (100 - 5 * perk_level(owned, "roadcraft")) + 99) // 100)


def pve_progress(world, actor_id):
    """Derive lifetime credit from authoritative completed encounters, not starts."""
    from ..content.encounters import profile
    wins, bounties, sites, tiers = 0, 0, set(), set()
    legacy_tiers = None
    for event in world.events:
        data = event.data
        if data.get("actor_id") != actor_id:
            continue
        if event.kind == "bounty_completed":
            bounties += 1
        elif event.kind == "encounter_finished" and data.get("outcome") == "won":
            wins += 1
            site_id = data["site_id"]
            sites.add(site_id)
            tier = data.get("tier")
            if tier is None:
                # Old journals didn't record the tier. Use their site catalog.
                if legacy_tiers is None:
                    legacy_tiers = {site.id: spec.tier for site in world.geography.sites
                                    if (spec := profile(world, site))}
                tier = legacy_tiers.get(site_id)
            if tier is not None:
                tiers.add(tier)
    return {"victories": wins, "bounties": bounties, "sites": len(sites), "tier": tiers}


class MeritSystem:
    def __init__(self, world):
        self.world = world

    def earned(self, actor_id: str, key: str, net_worth=None, pve_counts=None, events=None) -> bool:
        actor = self.world._actor(actor_id)
        events = self.world.events if events is None else events
        if key.startswith(("caravan_raid_", "caravan_protect_")):
            raid = key.startswith("caravan_raid_")
            threshold = int(key.rsplit("_", 1)[1])
            # Count distinct consignments, not rounds or repeat event projections.
            trips = {e.data["caravan_id"] for e in events
                     if e.kind in ("caravan_raid", "caravan_player_battle")
                     and e.data.get("actor_id") == actor_id
                     and not e.data.get("draw_reason") and not e.data.get("withdrawn")
                     and (not e.data.get("defeated") or (not raid and not self.world.caravans.legacy_escort_rules))
                     and (e.data.get("damage", 0) > 0 or (not raid and not self.world.caravans.legacy_escort_rules and e.data.get("taken", 0) > 0))
                     and ((raid and e.data.get("side") == "raid" and not e.data.get("survived"))
                          or (not raid and e.data.get("side", "escort") == "escort" and e.data.get("survived")))}
            return len(trips) >= threshold
        if key.startswith("pve_"):
            _, metric, threshold = key.split("_")
            progress = pve_counts if pve_counts is not None else pve_progress(self.world, actor_id)
            count = progress[metric]
            return int(threshold) in count if metric == "tier" else count >= int(threshold)
        if key == "run_the_gauntlet" or key.startswith("arena_gauntlets_"):
            count = sum(e.kind == "gauntlet_finished" and e.data.get("actor_id") == actor_id
                        and e.data.get("status") == "completed" and e.data.get("cleared") == 10 for e in events)
            return count >= (1 if key == "run_the_gauntlet" else int(key.rsplit("_",1)[1]))
        if key == "gauntlet_contender":
            return any(e.kind == "gauntlet_bout_won" and e.data.get("actor_id") == actor_id
                       and e.data.get("stage") >= 5 for e in events)
        if key == "horse_trainer":
            return (any(aid == actor_id and xp >= 50 for (aid,_),xp in self.world.state.horse_xp.items())
                    or any(aid == actor_id for aid,_ in self.world.state.horse_training))
        if key.startswith(("arena_races_", "arena_wins_")):
            wins = key.startswith("arena_wins_")
            return sum(e.kind in ("horse_raced","arena_race_completed") and e.data.get("actor_id") == actor_id
                       and (not wins or e.data.get("placing") == 1) for e in events) >= int(key.rsplit("_",1)[1])
        if key.startswith("wealth_"):
            if net_worth is None:
                net_worth = net_worth_estimate(self.world, actor)
            return net_worth >= int(key.split("_", 1)[1])
        if key.startswith("school:"):
            return len(self.world.curriculum_system.completed_indices(actor_id, key[7:])) == 8
        if key.startswith("explore_"):
            threshold = int(key.split("_", 1)[1])
            observed = len(actor.explored_hexes)
            total = len(self.world.geography.tiles)
            return observed * 100 >= threshold * total
        if key == "first_steps": return True
        if key == "apprentice": return actor.level >= 2
        if key == "roadfarer": return any(e.kind == "arrived" and e.data.get("actor_id") == actor_id for e in events)
        if key == "spellbound": return any(node != "arcane_fundamentals" for node in actor.magic.unlocked)
        if key == "challenger": return any(e.kind == "duel_finished" and e.data.get("winner_id") == actor_id for e in events)
        if key == "stablehand": return bool(self.world.state.horses.get(actor_id))
        if key == "rider": return self.world.state.riding_xp.get(actor_id, 0) > 0
        if key == "guild_founder": return any(e.kind == "guild_founded" and e.data.get("actor_id") == actor_id for e in events)
        return False

    def claim(self, actor_id: str, key: str) -> dict:
        self.world._actor(actor_id)
        if key not in ACHIEVEMENTS:
            raise ActionError("Unknown achievement")
        claimed = self.world.state.merit_claims.setdefault(actor_id, set())
        if key in claimed:
            raise ActionError("Achievement already claimed")
        if not self.earned(actor_id, key):
            raise ActionError("Achievement requirements not yet met")
        claimed.add(key)
        self.world.state.merit_balance[actor_id] = self.world.state.merit_balance.get(actor_id, 0) + ACHIEVEMENTS[key].award
        self.world._emit("merit_claimed", actor_id, key, ACHIEVEMENTS[key].award)
        return {"achievement": key, "awarded": ACHIEVEMENTS[key].award}

    def purchase(self, actor_id: str, perk: str) -> dict:
        self.world._actor(actor_id)
        if perk not in MERIT_UPGRADES:
            raise ActionError("Unknown Renown improvement")
        owned = self.world.state.merit_upgrades.setdefault(actor_id, set())
        if perk in owned:
            raise ActionError("Upgrade already purchased")
        spec = MERIT_UPGRADES[perk]
        if spec["level"] != perk_level(owned, spec["track"]) + 1:
            raise ActionError("Purchase the preceding Renown level first")
        cost = spec["cost"]
        balance = self.world.state.merit_balance.get(actor_id, 0)
        if balance < cost:
            raise ActionError("Insufficient Renown")
        self.world.state.merit_balance[actor_id] = balance - cost
        owned.add(perk)
        if spec["track"] == "awareness":
            from ..core.exploration import current_hex, reveal
            reveal(self.world, self.world._actor(actor_id),
                   current_hex(self.world, self.world._actor(actor_id)))
        self.world._emit("merit_upgrade", actor_id, perk, cost)
        return {"perk": perk, "cost": cost}

    def view(self, actor_id: str, net_worth=None) -> dict:
        if net_worth is None:
            net_worth = net_worth_estimate(self.world, self.world._actor(actor_id))
        claimed = self.world.state.merit_claims.get(actor_id, set())
        upgrades = self.world.state.merit_upgrades.get(actor_id, set())
        pve_counts = pve_progress(self.world, actor_id)
        # The merit grid evaluates many event-based achievements on every
        # action response. Select the actor's relevant event types once,
        # rather than scanning the entire realm journal for each threshold.
        relevant_kinds = {"caravan_raid", "caravan_player_battle",
                          "gauntlet_finished", "gauntlet_bout_won",
                          "horse_raced", "arena_race_completed", "arrived",
                          "duel_finished", "guild_founded"}
        merit_events = tuple(e for e in self.world.events if e.kind in relevant_kinds
                             and (e.data.get("actor_id") == actor_id
                                  or e.data.get("winner_id") == actor_id))
        return {"balance": self.world.state.merit_balance.get(actor_id, 0),
                "total_earned": sum(ACHIEVEMENTS[k].award for k in claimed),
                "achievements": [{
                    "id": k, "name": spec.name, "description": spec.description,
                    "claimed": k in claimed, "eligible": k in claimed or self.earned(actor_id, k, net_worth, pve_counts, merit_events),
                    **({"category": spec.category} if spec.category else {}),
                    "award": spec.award} for k, spec in ACHIEVEMENTS.items()
                    ],
                "upgrades": [
                    {"id": track, "name": name, "level": level,
                     **({"category": "Training"} if track in ATTRIBUTES else {"category": "Arena"} if track == "horsemanship" else {}),
                     "max_level": MAX_PERK_LEVEL,
                     "description": describe(level),
                     "next_description": describe(level + 1) if level < MAX_PERK_LEVEL else None,
                     "next_id": f"{track}_{level + 1}" if level < MAX_PERK_LEVEL else None,
                     "cost": level + 1 if level < MAX_PERK_LEVEL else None}
                    for track, (name, describe) in PERK_TRACKS.items()
                    for level in [perk_level(upgrades, track)]]}
