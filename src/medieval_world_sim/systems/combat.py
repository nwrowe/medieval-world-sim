"""Stamina-based, open-world combat with unarmed attacks and progression."""
from dataclasses import dataclass
from hashlib import sha256
from ..equipment import GEAR, STARTER_PRICES, effective_attack, effective_defense, regional_starter_prices, repair_price
from ..content.equipment_specs import equipment_modifiers, LEGACY_STARTER_KINDS
from ..catalog import CITIES
from ..errors import ActionError
from .magic import grow_mana_capacity
from ..content.lineages import combat_modifiers
from ..core.transactions import transfer_gold
from ..content.combat_attributes import ATTRIBUTES, hit_probability, damage_multiplier
from .merits import perk_level

ATTACK_STAMINA_COST = 20
STAMINA_REGEN_MINUTES = 5
MAX_STAMINA = 100
DEFEAT_RECOVERY_MINUTES = 60
MAX_GOLD_LOOT = 10

# Historical per-move prices remain for journal replay. New offensive fights
# charge ATTACK_STAMINA_COST once; defending and Gauntlet bouts are free.
SWING_STAMINA = {"fists": 2, "dagger": 3, "sword": 5, "axe": 7, "bow": 5}
GUARD_STAMINA = 2
WEAR_INTERVAL = 12
DEFAULT_WEAPON_STAMINA = 5
ARMOR_SLOTS = ("body", "offhand", "helm", "boots", "greaves", "gloves")


# A strike's anatomical location is chosen before damage and reused by the
# report and portrait. Only armor covering that location (plus shields) applies.
REGION_ARMOR = {
    "head": ("helm",), "chest": ("body",), "abdomen": ("body",),
    "left_arm": ("gloves",), "right_arm": ("gloves",),
    "left_leg": ("greaves",), "right_leg": ("greaves",),
    "left_foot": ("boots",), "right_foot": ("boots",),
}

def impact_region(attacker, target, round_number, legacy=False):
    key = repr((attacker.id, target.id, round_number)).encode("utf-8")
    regions = ("head", "chest", "chest", "abdomen", "left_arm", "right_arm",
               "left_leg", "right_leg")
    if not legacy:
        regions += ("left_foot", "right_foot")
    return regions[int.from_bytes(sha256(key).digest()[:4], "big") % len(regions)]

def physical_impact(attacker, target, round_number, damage, critical=False, blocked=0, *, region=None):
    region = region or impact_region(attacker, target, round_number, legacy=True)
    return {"attacker": attacker.id, "target": target.id, "round": round_number,
            "damage": damage, "critical": bool(critical and damage),
            "outcome": "hit" if damage else "blocked" if blocked else "miss",
            "region": region if damage or blocked else None}


def xp_to_next_level(level: int) -> int:
    return 10 * level * level

@dataclass(frozen=True)
class CombatOutcome:
    damage: int
    retaliation: int
    xp_gained: int
    gold_looted: int
    opponent_defeated: bool
    attacker_defeated: bool
    levels_gained: int = 0

class CombatSystem:
    def __init__(self, world):
        self.world = world
        self.legacy_global_armor = False
        self.legacy_equipment_rules = False
        # Trusted adapter command timestamps (Unix milliseconds). Stored
        # deadlines and clock-only journal records make replay deterministic.
        self.legacy_combat_limits = False
        self.legacy_swing_stamina = False
        self.command_time = None

    def deadline(self, seconds):
        return (self.command_time + seconds * 1000
                if not self.legacy_combat_limits and self.command_time is not None else None)

    def next_deadline(self):
        if self.legacy_combat_limits:
            return None
        deadlines = [d.deadline_at for d in self.world.state.duels.values() if d.round or d.defender_id.startswith("arena:")]
        deadlines += [b.get("deadline_at") for b in self.world.state.caravan_battles.values()]
        deadlines += [r["finish_at"] for r in self.world.state.pending_races.values()]
        return min((d if d is not None else 0 for d in deadlines), default=None)

    def resolve_clock(self, now):
        if self.legacy_combat_limits:
            return
        w = self.world
        w.track_system.settle(now)
        for duel in list(w.state.duels.values()):
            if not duel.round:
                if duel.defender_id.startswith("arena:"):
                    if duel.deadline_at is None:
                        duel.deadline_at = now + (300_000 if w.arena_system.legacy_rules else 90_000)
                    elif duel.deadline_at <= now:
                        w.duel_system.draw(duel, "timeout")
                continue
            if duel.deadline_at is None:
                duel.deadline_at = now + 90_000
            elif duel.deadline_at <= now:
                w.duel_system.draw(duel, "timeout")
        for battle in list(w.state.caravan_battles.values()):
            if battle.get("deadline_at") is None:
                battle["deadline_at"] = now + 180_000
            elif battle["deadline_at"] <= now:
                w.caravans.finish_draw(battle, "timeout")

    def region_for(self, attacker, target, round_number):
        return impact_region(attacker, target, round_number, self.legacy_global_armor)

    def buy_starter_gear(self, actor_id: str, kind: str) -> int:
        actor = self.world._actor(actor_id)
        city = self.world._at_city(actor)
        if type(kind) is not str or kind not in STARTER_PRICES:
            raise ActionError("Not a starter equipment item")
        if self.legacy_equipment_rules:
            if city != "crownreach" or kind not in LEGACY_STARTER_KINDS:
                raise ActionError("Starter equipment is sold only in the capital")
            price = STARTER_PRICES[kind]
        else:
            price = regional_starter_prices(city, CITIES[city].deposits).get(kind)
            if price is None:
                raise ActionError("This armory does not stock that item")
        if actor.gold < price or not self.world._space_for(actor, kind, 1):
            raise ActionError("Insufficient gold or carrying capacity")
        transfer_gold(self.world, actor, None, price)
        gear = self.world._mint_gear(actor, kind, 10,
                                    "capital_starter_vendor" if city == "crownreach" else "regional_starter_vendor")
        self.world._emit("starter_purchase", actor_id, gear.id, kind, price)
        self.world.assert_invariants()
        return gear.id

    def repair_gear(self, actor_id: str, gear_id: int) -> dict:
        w = self.world
        actor = w._actor(actor_id)
        w._at_city(actor)
        if (actor_id in w.state.gauntlets or w.caravans.battle_for(actor_id) or
                any(actor_id in (d.attacker_id,d.defender_id,*d.assistants) for d in w.state.duels.values())):
            raise ActionError("Finish combat before repairing gear")
        if type(gear_id) is not int or gear_id not in actor.gear_ids:
            raise ActionError("You do not carry that equipment")
        item = w.gear[gear_id]
        cost = repair_price(item)
        if not cost:
            raise ActionError("Equipment is already fully repaired")
        restored = item.max_durability - item.durability
        transfer_gold(w, actor, None, cost)
        item.durability = item.max_durability
        w.state.gear_wear.pop(gear_id, None)
        w._emit("gear_repaired", actor_id, gear_id, item.kind, restored, cost)
        return {"gear_id":gear_id,"restored":restored,"price":cost}

    def equip(self, actor_id: str, gear_id: int) -> None:
        actor = self.world._actor(actor_id)
        if actor.hp <= 0 or actor.defeated_until is not None:
            raise ActionError("Cannot act while recovering")
        if any(actor.id in (d.attacker_id, d.defender_id)
               for d in self.world.state.duels.values()):
            raise ActionError("Finish your duel first")
        if gear_id not in actor.gear_ids:
            raise ActionError("Actor does not own equipment")
        gear = self.world.gear[gear_id]
        if gear.durability <= 0:
            raise ActionError("Broken equipment")
        slot = GEAR[gear.kind].slot
        actor.equipped[slot] = gear_id
        self.world._emit("equipped", actor_id, gear_id, slot)
        self.world.assert_invariants()

    def unequip(self, actor_id: str, slot: str) -> None:
        actor = self.world._actor(actor_id)
        if actor.hp <= 0 or actor.defeated_until is not None:
            raise ActionError("Cannot act while recovering")
        if any(actor.id in (d.attacker_id, d.defender_id)
               for d in self.world.state.duels.values()):
            raise ActionError("Finish your duel first")
        if slot not in actor.equipped:
            raise ActionError("Slot already empty")
        del actor.equipped[slot]
        self.world._emit("unequipped", actor_id, slot)
        self.world.assert_invariants()

    def duel_entry_cost(self, duel):
        """Remaining entrance fee for an offensive duel (not an automatic defense)."""
        if duel and (duel.defender_id.startswith("arena:") or duel.stamina_paid):
            return 0
        return ATTACK_STAMINA_COST

    def duel_move_cost(self, duel, legacy_cost):
        return legacy_cost if self.legacy_swing_stamina else self.duel_entry_cost(duel)

    def raid_move_cost(self, battle, actor_id, legacy_cost):
        if self.legacy_swing_stamina:
            return legacy_cost
        return 0 if battle["contributions"][actor_id]["stamina"] else ATTACK_STAMINA_COST

    def melee_option(self, actor, move: str) -> tuple[str, str | None, int]:
        """Return attack label, equipped slot and stamina cost, without mutation."""
        if move == "fists":
            return "Fists", None, SWING_STAMINA["fists"]
        if move == "dagger":
            gear_id = actor.equipped.get("secondary")
            if gear_id is None or GEAR[self.world.gear[gear_id].kind].family != "Dagger":
                raise ActionError("Equip a dagger in your secondary slot first")
            return self.world.gear[gear_id].kind.replace("_"," ").title(), "secondary", SWING_STAMINA["dagger"]
        if move == "strike":
            gear_id = actor.equipped.get("weapon")
            if gear_id is None:
                return "Fists", None, SWING_STAMINA["fists"]
            kind = self.world.gear[gear_id].kind
            return kind.replace("_", " ").title(), "weapon", SWING_STAMINA.get(
                kind, DEFAULT_WEAPON_STAMINA)
        raise ActionError("Unknown melee attack")

    def _duel_rolls(self, attacker, defender) -> tuple[int, int, int]:
        """Stable per-swing rolls, identical when the command journal replays."""
        material = repr((self.world.seed, len(self.world.events), self.world.minute,
                         attacker.id, defender.id)).encode("utf-8")
        digest = sha256(material).digest()
        return (int.from_bytes(digest[0:4], "big") % 100,
                int.from_bytes(digest[4:8], "big") % 100,
                80 + int.from_bytes(digest[8:12], "big") % 41)

    def loadout_modifiers(self, actor):
        if self.legacy_equipment_rules or not self.world.state.combat_attributes_v2:
            return {}, []
        return equipment_modifiers(self.world.gear[gid].kind for gid in actor.equipped.values())

    def effective_attribute(self, actor, attribute):
        base = getattr(actor.progression, attribute)
        if not self.world.state.combat_attributes_v2:
            return base
        bonus = perk_level(self.world.state.merit_upgrades.get(actor.id, set()), attribute)
        equipment_pct = self.loadout_modifiers(actor)[0].get(attribute, 0)
        effective = base * (100 + 2 * bonus) / 100
        return effective * (100 + equipment_pct) / 100 if equipment_pct else effective

    def critical_rate(self, actor):
        return 10 + (perk_level(self.world.state.merit_upgrades.get(actor.id, set()), "critical_rate")
                     if self.world.state.combat_attributes_v2 else 0)

    def hit_threshold(self, attacker, defender):
        if not self.world.state.combat_attributes_v2:
            return 90
        return 100 * hit_probability(self.effective_attribute(attacker, "precision"), self.effective_attribute(defender, "agility"))

    def hit_succeeds(self, attacker, defender, roll):
        # Preserve old roll orientation and replay; a higher roll is a hit.
        return roll >= 100 - self.hit_threshold(attacker, defender)

    def magic_damage(self, attacker, defender, base):
        if not self.world.state.combat_attributes_v2:
            return min(defender.hp, base)
        return min(defender.hp, max(1, round(base * damage_multiplier(self.effective_attribute(attacker, "focus"), self.effective_attribute(defender, "resolve")))))

    def duel_strike(self, attacker, defender, weapon_slot: str = "weapon", *, region=None):
        """Return (damage, critical). A missed swing still costs offensive stamina."""
        hit_roll, crit_roll, percent = self._duel_rolls(attacker, defender)
        if not self.hit_succeeds(attacker, defender, hit_roll):
            return 0, False
        critical = crit_roll < self.critical_rate(attacker)
        return self._strike(attacker, defender, weapon_slot,
                            damage_percent=percent, critical=critical,
                            region=region or self.region_for(attacker, defender, 1)), critical

    def _strike(self, attacker, defender, weapon_slot: str = "weapon", *,
                damage_percent: int = 100, critical: bool = False, region=None) -> int:
        weapon_id = attacker.equipped.get(weapon_slot)
        # Fists are always available; even an unarmed defender counterattacks.
        base_attack = effective_attack(self.world.gear[weapon_id]) if weapon_id is not None else 3
        if attacker.id.startswith(("pve:", "arena:")):
            base_attack = self.world.encounters.spec_for_enemy(attacker.id).attack
        slots = ARMOR_SLOTS if self.legacy_global_armor or region is None else REGION_ARMOR[region] + ("offhand",)
        armor_ids = [defender.equipped.get(slot) for slot in slots]
        attack_bonus, _ = combat_modifiers(attacker)
        _, defense_bonus = combat_modifiers(defender)
        defense = defender.defense + defense_bonus + sum(
            effective_defense(self.world.gear[g_id]) for g_id in armor_ids if g_id is not None
        )
        if self.world.state.combat_attributes_v2:
            strength = self.effective_attribute(attacker, "strength") + attack_bonus
            toughness = self.effective_attribute(defender, "defense") + defense_bonus
            armor = sum(effective_defense(self.world.gear[g]) for g in armor_ids if g is not None)
            mitigation = min(.70, armor / (armor + 8))
            damage = max(1, round(base_attack * damage_multiplier(strength, toughness) * (1 - mitigation)))
        else:
            damage = max(1, base_attack + attacker.strength + attack_bonus - 1 - defense // 2)
        damage = max(1, (damage * damage_percent + 50) // 100)
        if critical:
            damage = (3 * damage + 1) // 2
        defender.hp = max(0, defender.hp - damage)
        if weapon_id is not None:
            self._wear(attacker, weapon_id)
        for g_id in armor_ids:
            if g_id is not None:
                self._wear(defender, g_id)
        return damage

    def _wear(self, owner, gear_id: int) -> None:
        item = self.world.gear[gear_id]
        count = self.world.state.gear_wear.get(gear_id, 0) + 1
        if count < WEAR_INTERVAL:
            self.world.state.gear_wear[gear_id] = count
            return
        self.world.state.gear_wear.pop(gear_id, None)
        item.durability -= 1
        if item.durability == 0:
            self.world.state.gear_wear.pop(gear_id, None)
            owner.gear_ids.remove(gear_id)
            for slot, equipped_id in list(owner.equipped.items()):
                if equipped_id == gear_id:
                    del owner.equipped[slot]
            del self.world.gear[gear_id]
            self.world._emit("gear_broken", owner.id, gear_id, item.kind)

    def _award_xp(self, actor, amount: int) -> int:
        """Combat training contributes both combat skill and character level."""
        actor.combat_xp += amount
        return self._award_level_xp(actor, amount)

    def _award_level_xp(self, actor, amount: int) -> int:
        """Common character progression; skill-specific XP remains separate."""
        if type(amount) is not int or amount < 0:
            raise ValueError("Level experience must be a nonnegative integer")
        actor.level_xp += amount
        levels = 0
        while actor.level_xp >= xp_to_next_level(actor.level):
            actor.level_xp -= xp_to_next_level(actor.level)
            actor.level += 1
            if not self.world.state.combat_attributes_v2:
                actor.strength += 1
                actor.defense += 1
            else:
                actor.progression.combat_allocated = True
            actor.max_hp += 4
            actor.hp += 4
            grow_mana_capacity(actor)
            levels += 1
            self.world._emit("level_up", actor.id, actor.level, actor.max_hp)
        return levels

    def attack(self, attacker_id: str, defender_id: str) -> CombatOutcome:
        attacker = self.world._actor(attacker_id)
        defender = self.world._actor(defender_id)
        if (attacker_id in self.world.state.gauntlets or defender_id in self.world.state.gauntlets
                or defender_id.startswith("arena:")):
            raise ActionError("Arena competitors cannot be attacked outside their bout")
        if attacker_id == defender_id:
            raise ActionError("Cannot attack yourself")
        if self.world._at_city(attacker) != self.world._at_city(defender):
            raise ActionError("Both participants must be in the same city")
        if attacker.hp <= 0 or defender.hp <= 0:
            raise ActionError("Cannot fight while defeated")
        if attacker.stamina < ATTACK_STAMINA_COST:
            raise ActionError("Insufficient stamina")
        # Attacking anyone is permitted: neither NPC hostility nor PvP consent required.
        attacker.stamina -= ATTACK_STAMINA_COST
        damage = self._strike(attacker, defender)
        xp = 1 + damage // 4
        counter = 0
        looted = 0
        defender_dead = defender.hp == 0
        if defender_dead:
            defender.defeated_until = self.world.minute + DEFEAT_RECOVERY_MINUTES
            looted = min(MAX_GOLD_LOOT, defender.gold)
            transfer_gold(self.world, defender, attacker, looted)
            xp += 5  # Victory bonus, but no repeated reward while target is defeated.
        else:
            counter = self._strike(defender, attacker)
            if attacker.hp == 0:
                attacker.defeated_until = self.world.minute + DEFEAT_RECOVERY_MINUTES
        # A defeated attacker does not level up into an instant resurrection.
        xp = self.world.housing_system.training_xp(attacker, xp, "combat")
        levels = self._award_xp(attacker, xp)
        if attacker.defeated_until is not None:
            attacker.hp = 0
        outcome = CombatOutcome(damage, counter, xp, looted, defender_dead, attacker.hp == 0, levels)
        self.world._emit("combat", attacker_id, defender_id, damage, counter, xp, looted, defender_dead)
        self.world.assert_invariants()
        return outcome
