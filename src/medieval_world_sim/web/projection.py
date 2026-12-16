"""Read-only player-authorized projection of authoritative world state.

This is the sole single- and multi-account browser snapshot composer.
Never include another player's private economic or account state.
"""
from __future__ import annotations

from dataclasses import asdict
import re
from ..systems.merits import net_worth_estimate

from ..catalog import CAPITAL, CITIES, RAW_RESOURCES, GOODS
from ..core.engine import WorldEngine
from ..core.exploration import map_projection
from ..content.housing import HOMES, HOME_ORDER, FACILITIES, VEHICLES
from ..content.magic_tree import SCHOOLS
from ..content.items import ITEMS
from ..equipment import GEAR, STARTER_PRICES, suggested_value, effective_attack, effective_defense, regional_starter_prices, repair_price
from ..content.equipment_specs import SET_BONUSES
from ..content.industry import INDUSTRY_PRODUCTS
from ..content.combat_attributes import ATTRIBUTES, training_location
from ..systems.consumables import CONSUMABLE_EFFECTS
from ..systems.cooldowns import MAX_COOLDOWN_MINUTES, FOOD_MINUTES, POTION_MINUTES, remaining
from ..systems.track import HORSES
from .chronicle import _friendly_event
from ..core.history import NOTICE_EVENTS, QUEST_EVENTS
from .economy_projection import economy_projection

def _battle_report_log(log: list[str]) -> list[str]:
    """Omit entry-cost annotations in display only, including saved battles."""
    return [re.sub(r" \(\d+ stamina to enter combat\)", "", line) for line in log]


def _named_duel_log(log: list[str], names: dict[str, str]) -> list[str]:
    """Project display names, never raw account UUIDs, into combat reports.

    Keep the authoritative journal and duel-state log unchanged for replay.
    The display-only substitution also fixes reports already saved with
    opaque IDs before this update.
    """
    aliases = sorted(((key, value) for key, value in names.items()
                      if isinstance(key, str) and key and value and key != value),
                     key=lambda pair: len(pair[0]), reverse=True)
    output = []
    def display(marker):
        actor_id = marker.group(1)
        if actor_id.startswith("npc:war:"):
            return "Sparring Guard " + actor_id.rsplit(":", 1)[-1]
        return names.get(actor_id, "Unknown adventurer")

    for line in _battle_report_log(log):
        if "[[" in line:
            shown = re.sub(r"\[\[([^\]]+)\]\]", display, line)
        else:
            shown = line
            for actor_id, label in aliases:
                shown = shown.replace(actor_id, label)
        output.append(shown)
    return output


def duel_impacts(w, actor_id, opponent_id, round_number):
    """Return only the most recent round's physical strikes for this pair."""
    if not round_number:
        return []
    pair = {actor_id, opponent_id}
    for event in w.history_index.duel_events(actor_id):
        if event.kind not in ("duel_round", "duel_flee_attempt", "duel_started"):
            continue
        data = event.data
        if {data.get("attacker_id"), data.get("defender_id")} != pair:
            continue
        if event.kind == "duel_started" or data.get("round") != round_number:
            return []
        return [{**hit, "id": f'{event.event_id}:{i}'}
                for i, hit in enumerate(data.get("physical_impacts", ()))]
    return []


def last_duel_projection(w, actor_id, names):
    result = w.state.last_duels.get(actor_id)
    if not result:
        return None
    if result.get("pve"):
        names = {**names, result["opponent_id"]: result["opponent_name"]}
    projected = {**result, "report_log": _battle_report_log(result["log"]), "log": _named_duel_log(result["log"], names)}
    if result.get("caravan"):
        if "targets" in result:
            projected["targets"] = [{"mana": 0, "max_mana": 0, **t, "name": names.get(t["id"], t["name"])}
                                    for t in result["targets"]]
    else:
        projected["impacts"] = duel_impacts(w, actor_id, result["opponent_id"], result["rounds"])
        pair = {actor_id, result["opponent_id"]}
        # Use the durable resolution event, not a round count or HP value:
        # identical consecutive encounters must still notify independently.
        for event in w.history_index.duel_events(actor_id):
            if event.kind == "duel_finished":
                event_pair = {event.data.get("winner_id"), event.data.get("loser_id")}
            elif event.kind in ("duel_draw", "duel_fled", "duel_defender_fled"):
                event_pair = {event.data.get("attacker_id"), event.data.get("defender_id")}
            else:
                continue
            if event_pair == pair:
                projected["resolution_id"] = event.event_id
                break
    return projected


def activity_projection(w: WorldEngine, actor_id: str, name: str,
                        npc_names: dict[str, str], human_names: dict[str, str],
                        event_times: dict[int, str],
                        multiplayer: bool, caravan_notices=None) -> tuple[list[dict], dict | None, list[dict]]:
    """Only account-visible Chronicle, duel and character summary data.

    This cheaper view is shared by the full page snapshot and SSE updates,
    so live activity never calculates all market quotes, housing or gear prices.
    """
    actor = w.actors[actor_id]
    public_names = {**npc_names, **human_names, actor_id: name}
    now = w.minute
    is_traveling = actor.destination is not None
    gear_kinds = {}
    equipped_kinds = {}
    rendered_events = []
    active_encounters = {}
    encounter_outcomes = {}
    hex_departures = {}
    from ..content.encounters import enemy_id, profile
    from ..systems.arena import enemy_id as arena_enemy_id, GLADIATORS
    public_names.update({arena_enemy_id(i+1, actor_id, legacy=legacy): spec.enemy
                         for legacy in (False, True) for i,spec in enumerate(GLADIATORS)})
    if w.state.combat_attributes_v2:
        public_names.update({enemy_id(s.id, actor_id): profile(w, s).enemy for s in w.geography.sites if profile(w, s)})
        from ..content.dungeons import DUNGEONS, enemy_id as dungeon_enemy_id
        public_names.update({dungeon_enemy_id(site_id, i+1, actor_id): room.enemy
                             for site_id, spec in DUNGEONS.items() for i, room in enumerate(spec.rooms)})
        from ..content.encounters import tutorial_thief_site
        thief = tutorial_thief_site(w, actor_id)
        public_names[enemy_id(thief.id, actor_id)] = profile(w, thief).enemy
    for recent, event in w.history_index.chronicle(actor_id, multiplayer, caravan_notices is not None):
        notice = (caravan_notices is not None and event.kind in NOTICE_EVENTS
                  and event.data.get("actor_id") == actor_id)
        render_event = recent or notice
        info = event.data
        # Keep the journal intact; only completed hex journeys enter the Chronicle.
        # Match the scheduled arrival to avoid pairing a cancelled trip with a later visit.
        if event.kind == "hex_journey_started":
            hex_departures[info.get("actor_id")] = (
                info.get("x"), info.get("y"), info.get("arrival_minute"), event.minute)
            continue
        if event.kind in ("travel_started", "travel_stopped"):
            hex_departures.pop(info.get("actor_id"), None)
        if event.kind in ("starter_purchase", "gear_created"):
            gear_kinds[info.get("gear_id")] = info.get("item")
        rendered = (_friendly_event(
            event, gear_kinds=gear_kinds, equipped_kinds=equipped_kinds,
            recorded_at=event_times.get(event.event_id), human_names=public_names)
            if render_event else {})
        if event.kind == "equipped":
            prior_slot = info.get("slot")
            equipped_kinds[prior_slot] = gear_kinds.get(info.get("gear_id"), prior_slot)
        elif event.kind == "unequipped":
            equipped_kinds.pop(info.get("slot"), None)
        # Gate notices are based on actual, account-scoped arrivals, including
        # journeys made by clicking a settlement on the hex map.
        if render_event and info.get("actor_id") == actor_id and event.kind in ("arrived", "hex_arrived"):
            town = (w.geography_settlements.get(info.get("city")) if event.kind == "arrived"
                    else next((s for s in w.geography.settlements
                               if (s.x, s.y) == (info.get("x"), info.get("y"))), None))
            if town:
                rendered["arrival_city"] = town.id
                rendered["arrival_city_name"] = town.name
        if event.kind == "hex_arrived":
            x, y = info.get("x"), info.get("y")
            departure = hex_departures.pop(info.get("actor_id"), None)
            rendered["text"] = f"Arrived at ({x}, {y})"
            if departure and departure[:3] == (x, y, event.minute):
                elapsed = event.minute - departure[3]
                if elapsed >= 0:
                    seconds = elapsed * (1 if w.dev_travel_seconds else 60)
                    unit = "second" if seconds == 1 else "seconds"
                    rendered["text"] += f" after {seconds} {unit}"
        # A duel's starting event ID is its durable presentation identifier.
        # Pair indexing supports interleaved duels between different players;
        # only events visible to this actor are annotated.
        if event.kind.startswith("duel_"):
            if event.kind == "duel_finished":
                left, right = info.get("winner_id"), info.get("loser_id")
            else:
                left, right = info.get("attacker_id"), info.get("defender_id")
            if isinstance(left, str) and isinstance(right, str):
                pair = tuple(sorted((left, right)))
                if event.kind == "duel_started":
                    active_encounters[pair] = (event.event_id, left, right)
                encounter = active_encounters.get(pair)
                if encounter:
                    identifier, attacker, defender = encounter
                    rendered["encounter_id"] = identifier
                    rendered["encounter_attacker"] = public_names.get(
                        attacker, "Unknown adventurer")
                    rendered["encounter_defender"] = public_names.get(
                        defender, "Unknown adventurer")
                    outcome = (
                        public_names.get(info.get("winner_id"), "Unknown adventurer") +
                        " won" if event.kind == "duel_finished" else
                        "Draw" if event.kind == "duel_draw" else
                        "Attacker retreated" if event.kind == "duel_fled" else
                        "Defender retreated" if event.kind == "duel_defender_fled" else None
                    )
                    if outcome:
                        encounter_outcomes[identifier] = outcome
                        del active_encounters[pair]
        if not render_event:
            continue
        # Only the targeted, auto-defending account receives private HUD
        # playback samples. The latest server snapshot stays authoritative.
        hits = ()
        if event.kind in ("caravan_raid", "caravan_player_battle"):
            if not info.get("interactive") and info.get("actor_id") == actor_id and info.get("side", "escort") == "escort":
                hits = [strike for strike in info.get("battle_log", ())
                        if strike["target"] == actor_id and strike["damage"] > 0]
        elif event.kind == "caravan_defensive_hit" and info.get("actor_id") == actor_id:
            hits = [info["strike"]]
        elif event.kind in ("duel_round", "duel_flee_attempt") and info.get("defender_id") == actor_id:
            hits = info.get("defender_hits", ())
        if hits:
            rendered["defensive_hits"] = [
                {"damage": hit["damage"], "remaining_hp": hit["remaining_hp"],
                 **({"max_hp": hit["max_hp"]} if "max_hp" in hit else {})}
                for hit in hits if hit["damage"] > 0]
        if event.kind == "arena_race_completed" and info.get("actor_id") == actor_id:
            replay = w.state.race_history.get((actor_id, event.event_id))
            if replay is None:
                last = w.state.race_results.get(actor_id)
                if last and last.get("race_id") == event.event_id:
                    replay = last
            if replay and replay.get("furlongs"):
                rendered["race_replay"] = replay
        if recent:
            rendered_events.append(rendered)
        if notice:
            caravan_notices.append(rendered)
    for item in rendered_events:
        if "encounter_id" in item:
            item["encounter_outcome"] = encounter_outcomes.get(
                item["encounter_id"], "In progress")
    duel = w.state.duels.get(actor_id)
    duel_role = "attacker" if duel else None
    if multiplayer and not duel:
        duel = next((d for d in w.state.duels.values()
                     if d.defender_id == actor_id), None)
        if duel:
            duel_role = "defender"
    active_duel = None
    if duel:
        opponent_id = (duel.defender_id if duel_role == "attacker"
                       else duel.attacker_id)
        foe = w.actors[opponent_id]
        spec = w.encounters.spec_for_enemy(foe.id)
        from ..content.dungeons import enemy_room, DUNGEONS
        dungeon = enemy_room(foe.id)
        active_duel = {
            **({"dungeon": {"name": DUNGEONS[dungeon[0]].name, "stage": dungeon[1],
                            "total": len(DUNGEONS[dungeon[0]].rooms)}} if dungeon else {}),
            **({"pve": True} if spec else {}),
            **({"arena": True, "stage": w.state.gauntlets[actor_id]["cleared"]+1} if foe.id.startswith("arena:") else {}),
            "opponent_id": foe.id,
            "opponent_name": public_names.get(foe.id, foe.id),
            "opponent_hp": foe.hp, "opponent_max_hp": foe.max_hp,
            "opponent_mana": 0 if spec and spec.archetype != "mage" else foe.magic.mana,
            "opponent_max_mana": 0 if spec and spec.archetype != "mage" else foe.magic.max_mana,
            "round": duel.round,
            "impacts": duel_impacts(w, actor_id, foe.id, duel.round),
            "log": _named_duel_log(duel.log, public_names), "report_log": _battle_report_log(duel.log),
            "attack_started": duel.first_attack,
            "entry_stamina": w.combat.duel_entry_cost(duel) if duel_role == "attacker" else 0,
            "pending_ward": duel.pending_ward if duel_role == "attacker" else 0,
            "role": duel_role,
            "max_rounds": 15 if not w.combat.legacy_combat_limits else 10 if w.actors[duel.defender_id].kind == "human" else None,
            "deadline_at": duel.deadline_at,
        }
    if active_duel is None:
        active_duel = w.caravans.battle_view(actor_id, public_names)
        if active_duel:
            active_duel["report_log"] = _battle_report_log(active_duel["log"])
            active_duel["log"] = _named_duel_log(active_duel["log"], public_names)
    def visual_profile(character):
        return {"lineage": character.lineage, "appearance": appearance_for(character),
                "worn": {slot: w.gear[gid].kind for slot, gid in character.equipped.items()
                         if slot in ("helm", "body", "gloves", "greaves", "boots") and gid in w.gear}}
    characters = [{
        "visual": visual_profile(actor),
        "id": actor_id, "name": name, "city": actor.city,
        "destination": ("caravan" if actor.destination is not None and ((actor.id in w.state.caravan_escorts and w.state.caravan_escorts[actor.id].phase != "reserved") or actor.id in w.state.caravan_raid_orders) else actor.destination), "level": actor.level,
        "kind": "human", "hp": actor.hp, "max_hp": actor.max_hp, "mana": actor.magic.mana, "max_mana": actor.magic.max_mana,
        "can_attack": False, "recovering_minutes": max(0, (actor.defeated_until or 0) - now),
    }]
    for npc_id, npc_name in npc_names.items():
        npc = w.actors[npc_id]
        characters.append({
            "visual": visual_profile(npc),
            "id": npc.id, "name": npc_name, "city": npc.city,
            "destination": npc.destination,
            "level": npc.level, "kind": "npc", "hp": npc.hp, "max_hp": npc.max_hp, "mana": npc.magic.mana, "max_mana": npc.magic.max_mana,
            "can_attack": (
                npc.city == actor.city and actor.wilderness_hex is None
                and npc.wilderness_hex is None and npc.destination is None
                and npc.hp > 0 and npc.defeated_until is None
                and actor.hp > 0 and actor.defeated_until is None and not is_traveling
                and active_duel is None and actor_id not in w.state.gauntlets and not any(
                    npc.id in (d.attacker_id, d.defender_id)
                    for d in w.state.duels.values())
            ),
            "recovering_minutes": max(0, (npc.defeated_until or 0) - now),
        })
    if multiplayer:
        for human_id, human_name in human_names.items():
            if human_id == actor_id:
                continue
            other = w.actors[human_id]
            characters.append({
                "visual": visual_profile(other),
                "id": other.id, "name": human_name, "city": other.city,
                "destination": ("caravan" if other.destination is not None and ((other.id in w.state.caravan_escorts and w.state.caravan_escorts[other.id].phase != "reserved") or other.id in w.state.caravan_raid_orders) else other.destination),
                "level": other.level, "kind": "human",
                "hp": other.hp, "max_hp": other.max_hp, "mana": other.magic.mana, "max_mana": other.magic.max_mana,
                "can_attack": (
                    other.city == actor.city and actor.wilderness_hex is None
                    and other.wilderness_hex is None and other.destination is None
                    and other.hp > 0 and other.defeated_until is None
                and actor.hp > 0 and actor.defeated_until is None and not is_traveling
                    and active_duel is None and actor_id not in w.state.gauntlets and other.id not in w.state.gauntlets and not any(
                        other.id in (d.attacker_id, d.defender_id)
                        for d in w.state.duels.values())
                ),
                "recovering_minutes": max(0, (other.defeated_until or 0) - now),
            })
    if caravan_notices is not None:
        # Include caravan news independently of the ordinary 500-event view.
        caravan_notices.reverse()
    # Accepted quest instructions remain reviewable even after 500 newer events.
    retained = [e for e in rendered_events[:-500] if e["kind"] in QUEST_EVENTS]
    return (retained + rendered_events[-500:])[::-1], active_duel, characters


from ..content.lineages import LINEAGES, active_trait
from ..content.appearance import appearance_for


def player_projection(w, actor_id, age_days=0, housing=None):
    actor = w.actors[actor_id]
    now = w.minute
    housing = w.housing_view(actor_id) if housing is None else housing
    cargo = sum(actor.inventory.values()) + len(actor.gear_ids)
    story = w.story_system.view(actor_id)
    modifiers, active_sets = w.combat.loadout_modifiers(actor)
    return {
        "lineage": actor.lineage, "lineage_selected": actor.lineage_selected,
        "appearance": appearance_for(actor),
        "lineage_trait_unlocked": active_trait(actor),
        "discovered_cities": sorted(actor.discovered_cities),
        "city": actor.city, "destination": ("caravan" if actor.destination is not None and ((actor.id in w.state.caravan_escorts and w.state.caravan_escorts[actor.id].phase != "reserved") or actor.id in w.state.caravan_raid_orders) else actor.destination),
        "arrival_minute": actor.arrival_minute,
        "hex_target": (list(actor.travel.hex_target)
                       if actor.travel.hex_target is not None else None),
        "gold": actor.gold, "hp": actor.hp, "max_hp": actor.max_hp,
        "stamina": actor.stamina, "max_stamina": actor.max_stamina,
        "hunger": actor.vitals.hunger, "level": actor.level,
        "age_days": age_days,
        "combat_xp": actor.combat_xp,
        "level_xp": actor.level_xp,
        **{key: getattr(actor.progression, key) for key in ATTRIBUTES},
        "rested": w.housing_system.rest_view(actor),
        "story": story,
        "daily_missions": w.daily_missions.view(actor_id, story["status"]),
        "combat_allocated": actor.progression.combat_allocated,
        "combat_training_location": training_location(w, actor),
        "effective_combat_stats": {key: round(w.combat.effective_attribute(actor,key), 2) for key in ATTRIBUTES},
        "critical_rate": w.combat.critical_rate(actor),
        "equipment_modifiers": modifiers,
        "active_equipment_sets": active_sets,
        "work": {
            "manual": actor.work.manual,
            "intelligence": actor.work.intelligence,
            "endurance": actor.work.endurance,
            "shifts": actor.work.shifts,
            "experience": dict(actor.work.experience),
            "role_experience": dict(actor.work.role_experience),
        },
        "mana": actor.magic.mana, "max_mana": actor.magic.max_mana,
        "school_xp": dict(actor.magic.school_xp),
        "attuned_paths": list(actor.magic.attuned_paths),
        "inventory": dict(actor.inventory),
        "quest_items": w.story_system.tutorial.quest_items(actor.id),
        "stored_here": dict(actor.storage.get(actor.city, {})),
        "stored_gear_cities": {
            city: len(ids) for city, ids in actor.stored_gear.items()
        },
        "storage_cities": {
            city: sum(contents.values())
            for city, contents in actor.storage.items()
        },
        "cargo": cargo, "cargo_limit": housing.travel_cargo_limit,
        "ready_minute": actor.ready_minute,
        "cooldowns": {
            kind: {
                "remaining_minutes": remaining(actor, kind, now),
                "max_minutes": MAX_COOLDOWN_MINUTES,
            }
            for kind in ("job", "food", "potion")
        },
        "consumables": [
            {"item": item, "quantity": actor.inventory.get(item, 0),
             "effects": asdict(CONSUMABLE_EFFECTS[item]),
             "channel": ("food" if item in FOOD_MINUTES else "potion"),
             "cooldown_minutes": FOOD_MINUTES.get(item, POTION_MINUTES.get(item, 0))}
            for item in (*FOOD_MINUTES, *POTION_MINUTES)
        ],
        "defeated_until": actor.defeated_until,
        "road_charm": actor.magic.road_charm,
        "ward_charge": actor.magic.ward_charge,
        # Durations are whole simulation minutes. The multiplayer client
        # subtracts the trusted server clock's partial minute for tooltips.
        "stamina_next_sim_seconds": (
            (5 - now % 5) * 60 if actor.stamina < actor.max_stamina else None),
        "mana_next_sim_seconds": (
            (10 - now % 10) * 60 if actor.magic.mana < actor.magic.max_mana else None),
        "health_next_sim_seconds": (
            (5 - now % 5) * 60 if actor.hp < actor.max_hp else None),

    }


def magic_projection(w, actor_id):
    return [{**asdict(node), "prerequisites": list(node.prerequisites)}
            for node in w.magic_tree(actor_id)]


def combat_projection(w, actor_id, active_duel):
    actor = w.actors[actor_id]
    combat_moves = []
    from ..systems.combat import ATTACK_STAMINA_COST
    entry_cost = active_duel.get("entry_stamina", ATTACK_STAMINA_COST) if active_duel else ATTACK_STAMINA_COST
    for move in ("strike", "dagger", "fists"):
        if move == "strike" and "weapon" not in actor.equipped:
            continue
        if move == "dagger" and "secondary" not in actor.equipped:
            continue
        label, _, _ = w.combat.melee_option(actor, move)
        cost = entry_cost
        combat_moves.append({
            "move": move, "label": "Primary: " + label if move == "strike" else label,
            "stamina": cost, "available": actor.stamina >= cost,
        })
    return {
        "combat_stamina_cost": entry_cost,
        "guard_stamina_cost": entry_cost,
        "magic_stamina_cost": entry_cost,
        "combat_moves": combat_moves,
    }


def world_snapshot(w: WorldEngine | None, actor_id: str, name: str,
                   npc_names: dict[str, str], human_names: dict[str, str],
                   event_times: dict[int, str], multiplayer: bool,
                   age_days: int = 0, *, ongoing_duel_base: dict | None = None) -> dict:
    """Present one player's authorized view from a shared or single-player world.

    Never serialize another player's inventory, gold, work/battle stats or
    private Chronicle events into this response. Both modes use one projection
    to avoid duplicating gameplay/UI calculations.
    """
    if w is None:
        return {"started": False}
    actor = w.actors[actor_id]
    housing = w.housing_view(actor_id)
    is_traveling = actor.destination is not None
    now = w.minute
    # An ongoing ordinary duel cannot move the actor, discover terrain, or
    # change city prices. Travel is locked until the duel ends. Refresh the
    # caravan controls (which depend on player resources) even on this path.
    if ongoing_duel_base is not None:
        atlas = {**ongoing_duel_base["world_map"],
                 "caravans": w.caravans.visible(actor),
                 "escort": w.caravans.assignment(actor),
                 "raid": w.caravans.raid_assignment(actor),
                 "departures": w.caravans.upcoming(actor)}
        places = ongoing_duel_base["cities"]
        quote_list = ongoing_duel_base["quotes"]
    else:
        # Advertise only discovered cities and known connected routes.
        atlas = map_projection(w, actor)
        route_quotes = {(step["x"], step["y"]): step for step in atlas["steps"]}
        places = []
        for town in atlas["towns"]:
            quote = route_quotes.get((town["x"], town["y"]))
            places.append({"id": town["id"], "name": town["name"],
                           "discovered": True, "is_current": town["current"],
                           "minutes": quote["minutes"] if quote else None,
                           "reachable": quote is not None})
        quote_list = [
            {**asdict(w.regional_quote(actor.city, item)),
             "locally_produced": item in CITIES[actor.city].deposits}
            for item in RAW_RESOURCES
        ]
    magic_nodes = magic_projection(w, actor_id)
    def gear_details(spec):
        return {"material": spec.material, "armor_class": spec.armor_class,
                "family": spec.family, "set_id": spec.set_id,
                "modifiers": dict(spec.modifiers),
                "set_bonus": dict(SET_BONUSES.get(spec.set_id, ()))}
    local_prices = regional_starter_prices(actor.city, CITIES[actor.city].deposits)
    owned_gear = [
        {
            "id": gid, "kind": w.gear[gid].kind,
            "slot": GEAR[w.gear[gid].kind].slot,
            "quality": w.gear[gid].quality,
            "durability": w.gear[gid].durability,
            "max_durability": w.gear[gid].max_durability,
            "attack": effective_attack(w.gear[gid]),
            "defense": effective_defense(w.gear[gid]),
            "value": suggested_value(w.gear[gid]),
            "repair_price": repair_price(w.gear[gid]),
            **gear_details(GEAR[w.gear[gid].kind]),
        }
        for gid in actor.gear_ids
    ]
    stored_gear_here = [
        {
            "id": gid, "kind": w.gear[gid].kind,
            "slot": GEAR[w.gear[gid].kind].slot,
            "quality": w.gear[gid].quality,
            "durability": w.gear[gid].durability,
        }
        for gid in sorted(actor.stored_gear.get(actor.city, []))
    ]
    gear_catalog = [
        {"kind": kind, "slot": spec.slot, "price": local_prices[kind],
         **gear_details(spec),
         "attack": round(spec.attack * 0.85),
         "defense": round(spec.defense * 0.85),
         "durability": max(5, spec.max_durability // 2),
         "quality": 10}
        for kind, spec in GEAR.items() if kind in local_prices
    ]
    # Display all catalogued goods, not only currently stocked market items.
    # Unlisted crafted/consumable products have no merchant price; do not
    # invent supply or imply that NPC/player markets are live.
    if ongoing_duel_base is not None:
        world_items = ongoing_duel_base["world_items"]
    else:
        world_items = []
        history = w.history_index
        # Household purchases can close escrow without an offer_filled event.
        # All events are synced first; discard obsolete listing metadata.
        history.market_open = {key: value for key, value in history.market_open.items() if key in w.offers}
        asks = {}
        for offer in w.offers.values():
            if offer.city not in actor.discovered_cities or offer.gear_id is not None:
                continue
            previous = asks.get(offer.item)
            candidate = (offer.unit_price, offer.city)
            if previous is None or candidate < previous:
                asks[offer.item] = candidate
        armory_quotes = {}
        for city in sorted(actor.discovered_cities):
            for kind, price in regional_starter_prices(city, CITIES[city].deposits).items():
                candidate = (price, city)
                if kind not in armory_quotes or candidate < armory_quotes[kind]:
                    armory_quotes[kind] = candidate
        manufacturers = {}
        for industry, products in INDUSTRY_PRODUCTS.items():
            for kind in products.keys() & GEAR.keys():
                manufacturers.setdefault(kind, []).append(industry.replace("_", " "))
        for item in sorted(GOODS | set(GEAR)):
            if item in RAW_RESOURCES:
                quotes = [w.regional_quote(city, item)
                          for city in sorted(actor.discovered_cities)]
                buys = [q for q in quotes if q.sell_capacity > 0]
                sells = [q for q in quotes if q.buy_capacity > 0
                         and w.cities[q.city].gold >= q.player_sell_price]
                cheapest = min(buys, key=lambda q: (q.player_buy_price, q.city)) if buys else None
                highest = max(sells, key=lambda q: (q.player_sell_price, q.city)) if sells else None
                buy_data = ({"city": cheapest.city, "price": cheapest.player_buy_price}
                            if cheapest else None)
                sell_data = ({"city": highest.city, "price": highest.player_sell_price}
                             if highest else None)
            elif item in armory_quotes:
                price, city = armory_quotes[item]
                buy_data = {"city": city, "price": price}
                sell_data = None
            else:
                buy_data = sell_data = None
            spec = ITEMS.get(item)
            sales = history.market_sales.get(item, ()) if item in GOODS else ()
            volume = sum(quantity for quantity, _ in sales)
            ask = asks.get(item)
            world_items.append({"id": item, "category": spec.category if spec else "Equipment",
                "description": spec.description if spec else " · ".join(filter(None, (GEAR[item].material, GEAR[item].armor_class or GEAR[item].family, "Individual equipment with quality and durability."))),
                "source": spec.source if spec else ("; ".join((["Regional armories"] if item in STARTER_PRICES else []) + ["Manufactured by " + ", ".join(manufacturers[item])]) if item in manufacturers else "Special equipment; availability varies"),
                "use": spec.use if spec else "Equip in the " + GEAR[item].slot + " slot",
                "lowest_buy": buy_data, "highest_sell": sell_data,
                "market_ask": {"price": ask[0], "city": ask[1]} if ask else None,
                "market_value": round(sum(total for _, total in sales) / volume, 2) if volume else None,
                "market_sales": len(sales), "market_volume": volume})
    resale_prices = {q["item"]: q["player_sell_price"] for q in quote_list}
    net_worth = net_worth_estimate(w, actor, resale_prices)
    housing_data = {
        **asdict(housing),
        "facilities": list(housing.facilities),
        "vehicles": list(housing.vehicles),
    }
    caravan_notices = []
    rendered_events, active_duel, characters = activity_projection(
        w, actor_id, name, npc_names, human_names, event_times, multiplayer, caravan_notices)
    combat = combat_projection(w, actor_id, active_duel)
    guild_view = w.guild_system.view(actor_id)
    if guild_view["my_guild"]:
        guild_view["my_guild"]["member_names"] = {
            member_id: ({**human_names, actor_id: name}).get(member_id, "Unknown adventurer")
            for member_id in guild_view["my_guild"]["members"]
        }
    return {
        "started": True, "name": name,
        "lineage_options": [
            {"id": key, "name": spec.title, "description": spec.description,
             "work": {"manual": spec.work[0], "intelligence": spec.work[1],
                      "endurance": spec.work[2]},
             "attack": spec.attack, "defense": spec.defense,
             "trait": spec.trait, "trait_description": spec.trait_description,
             "trait_level": spec.trait_level}
            for key, spec in LINEAGES.items()
        ],
        "minute": now, "day": now // 1440 + 1,
        "days_played": now // 1440,
        "net_worth_estimate": net_worth,
        "net_worth_basis": "Gold plus purchase prices of property and vehicles, "
                           "local raw-goods resale quotes (including city storage), "
                           "and estimated equipment value",
        "gear": owned_gear,
        "stored_gear_here": stored_gear_here,
        "equipment_catalog": gear_catalog,
        "world_items": world_items,
        "world_map": atlas,
        "wilderness": w.wilderness.view(actor_id),
        "dev_travel_seconds": w.dev_travel_seconds,
        "guilds": guild_view,
        "merits": w.merit_system.view(actor_id, net_worth),
        "training_hall": w.curriculum_system.view(actor_id),
        "chat": w.chat_system.view(actor_id),
        "equipped": dict(actor.equipped),
        "player": player_projection(w, actor_id, age_days, housing),
        "cities": places,
        "contracts": w.city_contracts.view(actor_id),
        "active_contract": w.city_contracts.active(actor_id),
        "users": characters,
        "multiplayer": multiplayer,
        "duel": active_duel,
        "last_duel": last_duel_projection(w, actor_id, {**npc_names, **human_names, actor_id: name}),
        **combat,
        "church": {"price": 20, "available": (
            actor.hp > 0 and actor.defeated_until is None
            and actor.hp < actor.max_hp and
            w.state.church_healed_day.get(actor_id) != now // 1440),
            "used_today": w.state.church_healed_day.get(actor_id) == now // 1440},
        "tavern": w.tavern_system.view(actor_id),
        "bounties": w.encounters.view(actor_id),
        "arena": w.arena_system.view(actor_id, human_names),
        "track": {"horses": [
            {"id": breed, "name": spec["name"], "price": spec["price"],
             "speed": spec["speed"], "stamina": spec["stamina"],
             "owned": breed in w.state.horses.get(actor_id, [])}
            for breed, spec in HORSES.items()
        ], "riding_xp": w.state.riding_xp.get(actor_id, 0),
           "last_result": w.state.race_results.get(actor_id),
           "race_cost": 0, "entry_fee": 0,
           "cooldown_remaining": 0},
        "gatherable": (dict(w.cities[actor.city].deposits)
                       if actor.wilderness_hex is None else {}),
        "quotes": quote_list,
        "economy": economy_projection(
            w, actor_id, {**npc_names, **human_names, actor_id: name}),
        "housing": housing_data,
        "homes": [
            {"id": kind, **asdict(HOMES[kind])} for kind in HOME_ORDER
        ],
        "facilities": [
            {"id": kind, **asdict(spec)} for kind, spec in FACILITIES.items()
        ],
        "vehicles": [
            {"id": kind, **asdict(spec)} for kind, spec in VEHICLES.items()
        ],
        "magic_schools": list(SCHOOLS),
        "magic_nodes": magic_nodes,
        "events": rendered_events,
        "caravan_notices": caravan_notices,
    }
