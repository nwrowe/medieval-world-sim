"""Deterministic, simultaneous-party road battles.

NPC combatants are temporary entities, not world accounts or assets.
Player attacks use the same weapon, armor, lineage and durability rules as
ordinary combat. One automatic swing per living combatant per round.
"""
from dataclasses import dataclass
from hashlib import blake2b

from ..core.entities import Actor
from .combat import SWING_STAMINA


def battle_roll(*parts):
    return int.from_bytes(blake2b(repr(parts).encode(), digest_size=8).digest(), "big")


@dataclass(frozen=True)
class SkirmishResult:
    survived: bool
    guards: int
    raiders: int
    raiders_before: int
    rounds: int
    contributions: dict


def resolve_skirmish(world, trip, escorts, *, player_raiders=None, guard_count=None):
    """Resolve a single ambush; consumes only player vitals and gear wear.

    Stable initiative and per-swing rolls are scoped to this battle, so the
    amount of world advancement or unrelated journal events cannot reroll it.
    """
    key = (world.seed, trip.id)
    if world.caravans.raid_key:
        key += (world.caravans.raid_key,)
    if player_raiders is not None:
        key += ("player-raid",)
    count = trip.guards + battle_roll(key, "numbers") % 3 - 1
    def npc(role, i, strength, defense, hp):
        a = Actor(f"{trip.id}:{role}:{i}", "npc", gold=0)
        a.strength, a.defense, a.hp, a.max_hp = strength, defense, hp, hp
        return a
    tier = trip.tier
    guards = [npc("guard", i, 2+tier, 2+tier, 14+4*tier) for i in range(trip.guards if guard_count is None else guard_count)]
    raiders = [npc("raider", i, 2+tier, 1+tier, 14+4*tier) for i in range(count)] if player_raiders is None else sorted(player_raiders, key=lambda a: a.id)
    players = sorted(escorts, key=lambda a: a.id)
    sides = [guards + players, raiders]
    human_fighters = players if player_raiders is None else players + raiders
    contributions = {a.id: {"damage": 0, "taken": 0, "stamina": 0} for a in human_fighters}
    rounds = 0
    for round_no in range(1, 11):
        if not all(any(a.hp > 0 for a in team) for team in sides):
            break
        rounds = round_no
        order = sorted(((a, side) for side, team in enumerate(sides) for a in team if a.hp > 0),
                       key=lambda pair: (battle_roll(key, round_no, pair[0].id, "initiative"),
                                         pair[0].id))
        for actor, side in order:
            if actor.hp <= 0:
                continue
            targets = [a for a in sides[1-side] if a.hp > 0]
            if not targets:
                break
            target = min(targets, key=lambda a: (battle_roll(key, round_no, actor.id, a.id, "target"), a.id))
            slot = "weapon"
            if actor.id in contributions:
                _, slot, cost = world.combat.melee_option(actor, "strike")
                if actor.stamina < cost:
                    slot, cost = None, SWING_STAMINA["fists"]
                if actor.stamina < cost:
                    continue
                actor.stamina -= cost
                contributions[actor.id]["stamina"] += cost
            roll = battle_roll(key, round_no, actor.id, target.id, "strike")
            if roll % 100 < 10:
                continue
            before = target.hp
            world.combat._strike(actor, target, slot, damage_percent=80+(roll//100)%41,
                                 critical=(roll//4100)%100 < 10)
            damage = before - target.hp
            if actor.id in contributions:
                contributions[actor.id]["damage"] += damage
            if target.id in contributions:
                contributions[target.id]["taken"] += damage
    # A raid is over after ten rounds. If both groups still have fighters,
    # the healthier surviving force holds the field; ties favor defense.
    # A retreating defense loses the cargo without requiring every guard
    # or player to be knocked unconscious.
    defense_hp, raid_hp = (sum(a.hp for a in team) for team in sides)
    return SkirmishResult(defense_hp > 0 and defense_hp >= raid_hp,
                          sum(a.hp > 0 for a in guards),
                          sum(a.hp > 0 for a in raiders), len(raiders), rounds, contributions)
