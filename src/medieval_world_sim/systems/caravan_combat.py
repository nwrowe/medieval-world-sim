"""Deterministic, simultaneous-party road battles.

NPC combatants are temporary entities, not world accounts or assets.
Player attacks use the same weapon, armor, lineage and durability rules as
ordinary combat. One automatic swing per living combatant per round.
"""
from dataclasses import dataclass
from hashlib import blake2b

from ..core.entities import Actor
from .combat import ATTACK_STAMINA_COST, SWING_STAMINA
from ..content.combat_attributes import guard_attributes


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
    log: tuple = ()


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
        if world.state.combat_attributes_v2:
            guard_attributes(a, trip.tier, raider=role == "raider")
        return a
    tier = trip.tier
    guards = [npc("guard", i, 2+tier, 2+tier, 14+4*tier) for i in range(trip.guards if guard_count is None else guard_count)]
    raiders = [npc("raider", i, 2+tier, 1+tier, 14+4*tier) for i in range(count)] if player_raiders is None else sorted(player_raiders, key=lambda a: a.id)
    players = sorted(escorts, key=lambda a: a.id)
    sides = [guards + players, raiders]
    human_fighters = players if player_raiders is None else players + raiders
    contributions = {a.id: {"damage": 0, "taken": 0, "stamina": 0} for a in human_fighters}
    modern = world.minute > world.caravans.defense_epoch
    log = []
    def record(actor, target, round_no, label, cost, outcome, damage=0, critical=False):
        if modern and human_fighters:
            log.append({"round": round_no, "attacker": actor.id, "target": target.id,
                        "weapon": label, "outcome": outcome, "damage": damage,
                        "critical": critical, "remaining_hp": target.hp, "max_hp": target.max_hp, "stamina": cost,
                        **({"region": world.combat.region_for(actor, target, round_no) if damage else None}
                           if not world.combat.legacy_global_armor else {})})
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
            slot, label, cost = "weapon", "Fists", 0
            if actor.id in contributions:
                label, slot, cost = world.combat.melee_option(actor, "strike")
                # Escorted players did not initiate the encounter. They may
                # counterattack with their actual weapon even at zero stamina.
                if not world.combat.legacy_swing_stamina:
                    cost = 0 if side == 0 or contributions[actor.id]["stamina"] else ATTACK_STAMINA_COST
                    if actor.stamina < cost:
                        record(actor, target, round_no, label, 0, "exhausted")
                        continue
                elif modern and side == 0:
                    cost = 0
                else:
                    if actor.stamina < cost:
                        label, slot, cost = "Fists", None, SWING_STAMINA["fists"]
                    if actor.stamina < cost:
                        record(actor, target, round_no, label, 0, "exhausted")
                        continue
                actor.stamina -= cost
                contributions[actor.id]["stamina"] += cost
            roll = battle_roll(key, round_no, actor.id, target.id, "strike")
            if not world.combat.hit_succeeds(actor, target, roll % 100):
                record(actor, target, round_no, label, cost, "miss")
                continue
            before = target.hp
            critical = (roll//4100)%100 < world.combat.critical_rate(actor)
            world.combat._strike(actor, target, slot, damage_percent=80+(roll//100)%41,
                                 critical=critical, region=world.combat.region_for(actor, target, round_no))
            damage = before - target.hp
            record(actor, target, round_no, label, cost, "hit", damage, critical)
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
                          sum(a.hp > 0 for a in raiders), len(raiders), rounds, contributions, tuple(log))
