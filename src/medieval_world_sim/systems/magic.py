"""Authoritative mana, XP, unlocks and specialization state for six magic schools.

World effects and paid magic contracts deliberately belong to later systems.
Here, practicing a learned node consumes stamina and trains that school only.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import hmac

from ..content.magic_tree import (
    NODES, ROOT_ID, SCHOOLS, MAX_ACTIVE_SPECIALIZATIONS,
    ATTUNEMENT_COOLDOWN_MINUTES, TIER_PRACTICE_STAMINA_COST,
    PRACTICE_XP_CEILING, MAX_MANA, STARTING_MANA,
    MANA_PER_LEVEL, MAGIC_XP_PER_MANA, branch_for,
)
from ..errors import ActionError
from ..content.lineages import magic_experience_bonus


@dataclass(frozen=True)
class MagicNodeStatus:
    node_id: str
    school: str
    title: str
    tier: int
    prerequisites: tuple[str, ...]
    school_xp: int
    required_xp: int
    description: str
    mana_cost: int
    role: str
    unlocked: bool
    eligible: bool
    active: bool
    mastered: bool = False
    can_practice: bool = False
    practice_ready_minute: int = 0
    castable: bool = False
    practice_stamina_cost: int = 0


@dataclass(frozen=True)
class MagicPracticeResult:
    actor_id: str
    node_id: str
    success: bool
    roll: int
    chance: int
    mana_spent: int
    xp_gained: int
    school_xp: int
    learned_spells: tuple[str, ...] = ()
    level_xp_gained: int = 0
    levels_gained: int = 0
    stamina_spent: int = 0


def earned_mana_capacity(actor) -> int:
    """Capacity derived from character level and practiced magic experience."""
    return min(MAX_MANA, STARTING_MANA +
               MANA_PER_LEVEL * max(0, actor.level - 1) +
               sum(actor.magic.school_xp.values()) // MAGIC_XP_PER_MANA)


def grow_mana_capacity(actor) -> int:
    """Raise earned capacity, preserving legacy 100-mana playtest characters."""
    magic = actor.magic
    new_cap = max(magic.max_mana, earned_mana_capacity(actor))
    increase = new_cap - magic.max_mana
    magic.max_mana = new_cap
    magic.mana = min(new_cap, magic.mana + increase)
    return increase


class MagicSystem:
    def __init__(self, world):
        self.world = world
        self.legacy_mana_practice = False

    @staticmethod
    def _node(node_id: str):
        if not isinstance(node_id, str) or node_id not in NODES:
            raise ActionError("Unknown magic node")
        return NODES[node_id]

    @staticmethod
    def _required_xp(node) -> int:
        return 0 if node.tier <= 1 else PRACTICE_XP_CEILING[node.tier - 1]

    def _eligible(self, actor, node) -> bool:
        state = actor.magic
        required_xp = self._required_xp(node)
        return (node.id != ROOT_ID and node.id not in state.unlocked
                and state.school_xp.get(node.school, 0) >= required_xp
                and all(pre in state.unlocked for pre in node.prerequisites))

    @staticmethod
    def _active(actor, node) -> bool:
        return (node.id in actor.magic.unlocked
                and (node.tier < 3 or branch_for(node.id) in actor.magic.attuned_paths))

    @staticmethod
    def _mastered(actor, node) -> bool:
        """Practice mastery is a server rule, shared by clients and NPCs.

        Spell *casting* remains available after training mastery. Lower-tier
        practice stops only at that tier's actual XP ceiling (100/100),
        regardless of whether the next tier was unlocked early.
        """
        # Learning the next tier early must not prematurely claim that the
        # current spell has reached 100/100 or stop its remaining practice.
        return (actor.magic.school_xp.get(node.school, 0) >=
                PRACTICE_XP_CEILING.get(node.tier, 0))

    @staticmethod
    def _castable(actor, node) -> bool:
        """A spell is castable only at 100/100 for its tier, and while active.

        Unlocking starts the study of a tier; it does not grant its effect.
        A previously mastered lower-tier spell stays available after
        advancement to higher tiers.
        """
        return (node.tier > 0 and MagicSystem._active(actor, node)
                and actor.magic.school_xp.get(node.school, 0) >=
                PRACTICE_XP_CEILING[node.tier])

    def tree(self, actor_id: str, school: str | None = None) -> tuple[MagicNodeStatus, ...]:
        """Return stable, detached UI-ready values (no writable references)."""
        actor = self.world._actor(actor_id)
        if school is not None and school not in SCHOOLS:
            raise ActionError("Unknown magic school")
        return tuple(
            MagicNodeStatus(node.id, node.school, node.title, node.tier,
                            node.prerequisites, actor.magic.school_xp.get(node.school, 0),
                            self._required_xp(node), node.description, node.mana_cost, node.role,
                            node.id in actor.magic.unlocked, self._eligible(actor, node),
                            self._active(actor, node),
                            node.id in actor.magic.unlocked and self._mastered(actor, node) if node.tier > 0 else False,
                            node.tier > 0 and self._active(actor, node)
                            and not self._mastered(actor, node),
                            0, self._castable(actor, node), TIER_PRACTICE_STAMINA_COST.get(node.tier, 0))
            for node in NODES.values() if school is None or node.school == school
        )

    def unlock(self, actor_id: str, node_id: str) -> None:
        actor = self.world._actor(actor_id)
        self.world._at_city(actor)
        node = self._node(node_id)
        if not self._eligible(actor, node):
            raise ActionError("Master the previous magic tier to 100/100 and meet its prerequisites")
        actor.magic.unlocked.add(node.id)
        self.world._emit("magic_unlocked", actor.id, node.id, node.school,
                         node.tier)

    def attune(self, actor_id: str, paths: tuple[str, ...]) -> None:
        actor = self.world._actor(actor_id)
        self.world._at_city(actor)
        if not isinstance(paths, (tuple, list)) or any(not isinstance(p, str) for p in paths):
            raise ActionError("Specializations must be a sequence of node IDs")
        if len(paths) > MAX_ACTIVE_SPECIALIZATIONS or len(set(paths)) != len(paths):
            raise ActionError("Too many or duplicate active magic specializations")
        for path in paths:
            node = self._node(path)
            if node.tier != 3 or node.id not in actor.magic.unlocked:
                raise ActionError("Only unlocked tier-three branches may be attuned")
        ordered = tuple(sorted(paths))
        state = actor.magic
        if ordered == state.attuned_paths:
            return
        if (state.last_attunement_minute is not None and
                self.world.minute - state.last_attunement_minute < ATTUNEMENT_COOLDOWN_MINUTES):
            raise ActionError("Specialization switching is on cooldown")
        state.attuned_paths = ordered
        state.last_attunement_minute = self.world.minute
        self.world._emit("magic_attuned", actor.id, ordered)

    def practice(self, actor_id: str, node_id: str) -> MagicPracticeResult:
        actor = self.world._actor(actor_id)
        self.world._at_city(actor)
        node = self._node(node_id)
        state = actor.magic
        if node.tier == 0 or not self._active(actor, node):
            raise ActionError("Magic node is not unlocked or active")
        if self._mastered(actor, node):
            raise ActionError("This school tier is mastered; practice a higher tier")
        mana_cost = node.mana_cost if self.legacy_mana_practice else 0
        stamina_cost = 0 if self.legacy_mana_practice else TIER_PRACTICE_STAMINA_COST[node.tier]
        if state.mana < mana_cost:
            raise ActionError("Insufficient mana")
        if actor.stamina < stamina_cost:
            raise ActionError("Insufficient stamina")
        # Hash-based roll has NO external RNG state to leak or desynchronize.
        # It varies by attempt even if a character practices twice in one minute.
        payload = f"{self.world.seed}|{actor_id}|{node_id}|{state.attempts}|{self.world.minute}"
        private_key = getattr(self.world, "_private_rng_key", None)
        digest = (hmac.digest(private_key, payload.encode(), "sha256")
                  if private_key is not None else sha256(payload.encode()).digest())
        roll = (int.from_bytes(digest[:8], "big") % 100) + 1
        skill = state.school_xp.get(node.school, 0)
        chance = max(90, min(98, 95 - node.difficulty // 12 + min(3, skill // 150)))
        success = roll <= chance
        state.attempts += 1
        state.mana -= mana_cost
        actor.stamina -= stamina_cost
        # One base school XP, with housing and lineage bonuses up to mastery.
        ceiling = PRACTICE_XP_CEILING[node.tier]
        awarded = min(1, max(0, ceiling - skill))
        if awarded:
            awarded = min(self.world.housing_system.training_xp(
                actor, awarded, f"magic:{node.school}") + magic_experience_bonus(actor),
                max(0, ceiling - skill))
        state.school_xp[node.school] = skill + awarded
        grow_mana_capacity(actor)
        # A school shares XP between its branches. Report exactly the unlocked
        # spells newly mastered by this particular practice, even if two
        # specialist spells reach their shared threshold together.
        learned = tuple(n.id for n in NODES.values()
                        if n.school == node.school and n.tier > 0
                        and n.id in state.unlocked
                        and skill < PRACTICE_XP_CEILING[n.tier] <= state.school_xp[node.school])
        # At most half-rate character XP from low-risk school training.
        level_gain = max(1, awarded // 2) if awarded > 0 else 0
        levels = self.world.combat._award_level_xp(actor, level_gain)
        self.world._emit("magic_practiced", actor.id, node.id, node.school,
                         success, roll, chance, mana_cost,
                         awarded, state.school_xp[node.school],
                         *(() if self.legacy_mana_practice else ("stamina", stamina_cost)))
        return MagicPracticeResult(actor.id, node.id, success, roll, chance,
                                   mana_cost, awarded,
                                   state.school_xp[node.school], learned,
                                   level_gain, levels, stamina_cost)

    @staticmethod
    def assert_valid(actor, minute: int) -> None:
        """Enforce the same progression invariants for humans and NPCs."""
        state = actor.magic
        if (type(state.max_mana) is not int
                or state.max_mana not in (earned_mana_capacity(actor), MAX_MANA)
                or type(state.mana) is not int or not 0 <= state.mana <= state.max_mana
                or type(state.attempts) is not int or state.attempts < 0
                or type(state.road_charm) is not int or not 0 <= state.road_charm <= 40
                or type(state.ward_charge) is not int or not 0 <= state.ward_charge <= 20):
            raise AssertionError("Invalid mana or magic balances")
        if (not isinstance(state.school_xp, dict)
                or any(s not in SCHOOLS or type(xp) is not int or xp < 0
                       for s, xp in state.school_xp.items())):
            raise AssertionError("Invalid magic-school experience")
        if not isinstance(state.unlocked, set) or ROOT_ID not in state.unlocked:
            raise AssertionError("Arcane Fundamentals must remain unlocked")
        if any(node not in NODES for node in state.unlocked):
            raise AssertionError("Unknown unlocked magic node")
        for key in state.unlocked:
            node = NODES[key]
            if (any(parent not in state.unlocked for parent in node.prerequisites)
                    or state.school_xp.get(node.school, 0) < node.xp_required):
                raise AssertionError("Magic unlock without prerequisite or XP")
        if (not isinstance(state.attuned_paths, tuple)
                or len(state.attuned_paths) > MAX_ACTIVE_SPECIALIZATIONS
                or state.attuned_paths != tuple(sorted(set(state.attuned_paths)))):
            raise AssertionError("Invalid magic attunement count")
        if any(key not in state.unlocked or NODES[key].tier != 3
               for key in state.attuned_paths):
            raise AssertionError("Attuned path not unlocked")
        if (state.last_attunement_minute is not None
                and (type(state.last_attunement_minute) is not int
                     or not 0 <= state.last_attunement_minute <= minute)):
            raise AssertionError("Invalid attunement timestamp")
