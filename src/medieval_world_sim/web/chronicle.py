"""Chronicle event classification and player-safe display text.

Pure presentation: no account mutation, storage access or replay state.
"""
from __future__ import annotations

from ..content.catalog import CITIES

TRADE_EVENTS = {"trade_proposed", "trade_settled", "trade_closed"}
COMBAT_EVENTS = {"duel_started", "duel_round",
                 "duel_finished", "duel_fled", "duel_defender_fled",
                 "duel_draw", "duel_flee_attempt", "combat", "spell_cast", "caravan_raid", "caravan_player_battle", "caravan_defensive_hit", "caravan_raid_move"}
UNIVERSITY_EVENTS = {"course_started", "course_tuition_paid", "course_completed",
                     "school_graduated", "school_capstone_perk", "school_martial_perk"}
TRAVEL_EVENTS = {"travel_started", "arrived", "hex_explored",
                 "hex_journey_started", "hex_arrived", "travel_stopped", "travel_cancelled",
                 "wilderness_gathered", "site_investigated",
                 "caravan_escort_accepted", "caravan_escort_joined",
                 "caravan_escort_completed", "caravan_escort_abandoned", "caravan_escort_failed", "caravan_raid_committed", "caravan_raid_cancelled"}
GUILD_EVENTS = {"guild_founded", "guild_invited", "guild_joined",
                "guild_role_changed", "guild_left"}
EQUIPMENT_EVENTS = {"gear_created", "gear_broken", "starter_purchase",
                    "equipped", "unequipped", "equipment_offered"}
PROPERTY_EVENTS = {"home_purchased", "home_upgraded", "home_facility_built",
                   "vehicle_purchased", "vehicle_selected"}
MAGIC_EVENTS = {"magic_unlocked", "magic_practiced", "magic_attuned"}
HEALTH_EVENTS = {"recovered", "consumed", "church_healed",
                 "tavern_room_rented", "tavern_mead_bought", "mana_restored"}
RACING_EVENTS = {"archery_started", "archery_finished", "archery_match_created", "archery_match_joined", "archery_match_cancelled", "archery_match_finished", "horse_sold", "arena_race_scheduled", "horse_purchased", "horse_raced", "horse_trained", "arena_race_completed", "gauntlet_started", "gauntlet_bout_won", "gauntlet_finished"}
TRAINING_EVENTS = {"combat_trained"}
PROGRESSION_EVENTS = {"bounty_accepted", "bounty_cancelled", "bounty_expired", "bounty_completed", "encounter_finished", "level_up", "merit_claimed", "merit_upgrade", "combat_attributes_allocated"}
ECONOMY_EVENTS = {"regional_bought", "regional_sold", "gathered",
                  "goods_stored", "goods_retrieved", "goods_discarded",
                   "gear_discarded", "city_contract_started", "city_contract_completed",
                  "offer_posted", "offer_filled", "offer_canceled", "city_sale",
                  "company_founded", "company_funded", "company_withdrawn",
                  "company_hiring_changed", "company_applied",
                  "company_application_withdrawn", "company_listed",
                  "company_sold", "company_dissolved",
                  "company_stocked", "company_unstocked", "company_product_selected",
                  "company_gear_stocked", "company_gear_withdrawn",
                  "hired", "shift_completed", "job_offered",
                  "wage_changed", "worker_left", "perks_changed",
                  "facility_upgraded", "training_paid", "perk_awarded"}


def event_category(kind: str) -> str:
    """Stable Chronicle categories shared by single- and multi-player views."""
    for label, events in (
        ("Trade", TRADE_EVENTS), ("Combat", COMBAT_EVENTS),
        ("Travel", TRAVEL_EVENTS), ("University", UNIVERSITY_EVENTS),
        ("Guild", GUILD_EVENTS), ("Equipment", EQUIPMENT_EVENTS),
        ("Property", PROPERTY_EVENTS), ("Magic", MAGIC_EVENTS),
        ("Health", HEALTH_EVENTS), ("Racing", RACING_EVENTS),
        ("Training", TRAINING_EVENTS), ("Progression", PROGRESSION_EVENTS), ("Economy", ECONOMY_EVENTS),
    ):
        if kind in events:
            return label
    return "Other"


def _trade_assets_text(assets) -> str:
    if not isinstance(assets, dict):
        return "unspecified assets"
    parts = []
    if assets.get("gold"):
        parts.append(f"{assets['gold']}g")
    for entry in assets.get("items", []):
        parts.append(f"{entry.get('quantity')} {entry.get('item')}")
    for gear_id in assets.get("gear_ids", []):
        parts.append(f"equipment #{gear_id}")
    return ", ".join(parts) if parts else "nothing"


def _friendly_event(event, *, gear_kinds=None, equipped_kinds=None,
                    recorded_at=None, human_names=None):
    """Short and safe display labels; the UI never executes event payloads."""
    info = event.data
    # Practice is frequent and has a small, self-contained report. Avoid
    # eagerly formatting the entire event catalog for every training entry.
    if event.kind == "magic_practiced":
        text = (
            f"Practiced {str(info.get('node_id', '')).replace('_', ' ').replace('.', ' / ')} "
            f"— {'succeeded' if info.get('success') else 'attempted'} "
            f"(+{info.get('xp_gained', 0)} XP, -{info.get('mana_spent', 0)} mana)"
        )
        return {"id": event.event_id, "kind": event.kind, "category": "Magic",
                "minute": event.minute, "text": text, "recorded_at": recorded_at}
    gear_kinds = gear_kinds or {}
    equipped_kinds = equipped_kinds or {}
    human_names = human_names or {}
    def who(account_id):
        return human_names.get(account_id, "Unknown adventurer")
    gear_kind = gear_kinds.get(info.get("gear_id"))
    bounty_city = CITIES.get(info.get("city"))
    bounty_origin = f" in {bounty_city.name}" if bounty_city else ""
    readable = {
        "bounty_accepted": f"Bounty accepted{bounty_origin}: {info.get('name')} · {info.get('reward')}g",
        "bounty_cancelled": f"Bounty cancelled: {info.get('name')}",
        "bounty_expired": f"Bounty expired: {info.get('name')}",
        "bounty_completed": f"Bounty completed: {info.get('name')} · +{info.get('reward')}g",
        "encounter_finished": f"{info.get('name')} · encounter {info.get('outcome')}",
        "trade_proposed": (
            f"Trade #{info.get('trade_id')}: "
            f"{who(info.get('maker_id'))} offered to {who(info.get('recipient_id'))}: "
            f"offered {_trade_assets_text(info.get('offer'))}; "
            f"requested {_trade_assets_text(info.get('request'))}"
        ),
        "trade_settled": (
            f"Trade #{info.get('trade_id')} completed: "
            f"{who(info.get('maker_id'))} offered {_trade_assets_text(info.get('offer'))}; "
            f"{who(info.get('recipient_id'))} provided {_trade_assets_text(info.get('request'))}"
        ),
        "trade_closed": (
            f"Trade #{info.get('trade_id')} canceled by {who(info.get('actor_id'))}: "
            f"escrow returned to {who(info.get('maker_id'))}"
        ),
        "recovered": "Recovered from injuries",
        "level_up": f"Reached level {info.get('level')}",
        "combat_attributes_allocated": "Allocated starting combat attributes",
        "combat_trained": f"Trained {info.get('attribute', '').title()} · +{info.get('gain')} · {info.get('stamina')} stamina spent",
        "gear_broken": f"{info.get('item')} broke",
        "gathered": f"Gathered {info.get('quantity')} {info.get('item')}",
        "caravan_escort_accepted": f"Accepted caravan escort · payment {info.get('reward')}g on delivery",
        "caravan_escort_joined": "Rendezvoused with caravan and began escorting",
        "caravan_escort_completed": f"Safely delivered caravan · earned {info.get('reward')}g",
        "caravan_escort_abandoned": "Abandoned caravan escort · payment forfeited",
        "caravan_escort_failed": (
            "Caravan escort failed · " + ("defeated in battle" if info.get("reason") == "defeated"
                                       else "rendezvous interrupted by raid" if info.get("reason") == "raid interrupted rendezvous"
                                       else "missed departure" if info.get("reason") == "missed departure"
                                       else "convoy destroyed") + " · payment forfeited"),
        "caravan_defensive_hit": f"Caravan defense · {info.get('strike', {}).get('damage', 0)} damage taken",
        "caravan_raid_move": f"Caravan raid · Round {info.get('round')} · {info.get('move')}",
        "caravan_raid_committed": "Committed to a caravan raid",
        "caravan_raid_cancelled": f"Raid cancelled ({info.get('reason')})",
        "caravan_player_battle": (
            f"{info.get('name')} · {'Raider' if info.get('side') == 'raid' else 'Defender'} · "
            + ("convoy defended" if info.get("survived") else "convoy seized")
            + (" · draw: time expired" if info.get("draw_reason") == "timeout" else " · draw: round limit reached" if info.get("draw_reason") else "")
            + (" · you were defeated" if info.get("defeated") else "")
            + f" · {info.get('attackers')} raiders vs {info.get('escorts')} escorts and "
              f"{info.get('guards_before')} guards · {info.get('rounds')} rounds · "
              f"{info.get('damage')} damage dealt, {info.get('taken')} taken, "
              f"{info.get('stamina')} stamina spent · {info.get('gold')}g reward "
              f"({info.get('fairness')}% difficulty multiplier)"
            + (" · repeat-opponent reward reduced" if info.get("repeated") else "")),
        "caravan_raid": (
            f"{info.get('name')} ambushed · "
            + ("caravan defended" if info.get("survived") else "caravan destroyed")
            + (" · you were defeated" if info.get("defeated") else "")
            + f" · {info.get('escorts')} player escorts, {info.get('rounds')} rounds · "
              f"{info.get('guards')}/{info.get('guards_before')} guards survived · "
              f"{info.get('raiders_before', 0) - info.get('raiders', 0)}/{info.get('raiders_before')} raiders defeated · "
              f"{info.get('damage')} damage dealt, {info.get('taken')} taken, "
              f"{info.get('stamina')} stamina spent"),
        "travel_started": f"Departed for {info.get('destination')}",
        "arrived": f"Arrived in {info.get('city')}",
        "hex_explored": f"Explored hex {info.get('x')}, {info.get('y')}",
        "hex_journey_started": (
            f"Began exploring hex {info.get('x')}, {info.get('y')}"),
        "travel_cancelled": "Cancelled interrupted journey",
        "travel_stopped": f"Stopped traveling at ({info.get('x')}, {info.get('y')})",
        "hex_arrived": f"Arrived at hex {info.get('x')}, {info.get('y')}",
        "regional_bought": f"Bought {info.get('quantity')} {info.get('item')} for {info.get('total')}g",
        "regional_sold": f"Sold {info.get('quantity')} {info.get('item')} for {info.get('total')}g",
        "home_purchased": f"Purchased a {info.get('tier')}",
        "home_upgraded": f"Upgraded home to {info.get('tier')}",
        "home_facility_built": f"Built {info.get('facility')}",
        "vehicle_purchased": f"Purchased {info.get('vehicle')}",
        "vehicle_selected": f"Travel vehicle: {info.get('vehicle') or 'walking'}",
        "magic_unlocked": f"Began studying {str(info.get('node_id', '')).replace('_', ' ').replace('.', ' / ')}",
        "magic_attuned": "Updated advanced magic specializations",
        "consumed": f"Used {info.get('item')}",
        "starter_purchase": f"Purchased {str(info.get('item', 'equipment')).replace('_', ' ')} for {info.get('price', 0)}g",
        "equipped": f"Equipped {str(gear_kind or info.get('slot', 'gear')).replace('_', ' ')}",
        "unequipped": f"Unequipped {str(equipped_kinds.get(info.get('slot')) or info.get('slot') or 'gear').replace('_', ' ')}",
        "goods_stored": f"Stored {info.get('quantity')} {str(info.get('item')).replace('_',' ')} in {info.get('city')}",
        "tavern_room_rented": f"Rented room for {info.get('gold')}g",
        "tavern_mead_bought": f"Bought mead for {info.get('gold')}g",
        "goods_discarded": f"Discarded {info.get('quantity')} {str(info.get('item')).replace('_',' ')}",
        "gear_discarded": f"Discarded {str(info.get('item')).replace('_',' ')} #{info.get('gear_id')}",
        "goods_retrieved": f"Retrieved {info.get('quantity')} {str(info.get('item')).replace('_',' ')} from {info.get('city')}",
        "guild_founded": f"Founded the guild {info.get('name')}",
        "guild_invited": f"Guild invitation sent to {info.get('candidate_id')}",
        "guild_joined": f"Joined guild {info.get('guild_id')}",
        "guild_role_changed": f"Appointed {info.get('member_id')} as {info.get('role')}",
        "guild_left": f"Left guild {info.get('guild_id')}",
        "course_tuition_paid": f"Paid {info.get('gold')} gold to study {info.get('school')}",
        "course_started": f"Enrolled in {info.get('school')} course #{info.get('course_index', 0) + 1}",
        "course_completed": f"Finished {info.get('school')} course; +{info.get('bonus')} {info.get('stat')}",
        "school_graduated": f"Graduated from {info.get('school')}",
        "school_capstone_perk": f"{info.get('school')} capstone: +{info.get('bonus')} {info.get('stat')}",
        "school_martial_perk": f"{info.get('school')} martial training: +{info.get('bonus')} {info.get('stat')}",
        "merit_claimed": f"Renown earned: {info.get('achievement')}",
        "merit_upgrade": f"Renown improvement purchased: {info.get('perk')}",
        "church_healed": f"Church healing restored {info.get('health_restored')} HP for {info.get('gold')} gold",
        "archery_started": "Entered the archery contest",
        "archery_finished": f"Archery contest · {info.get('score')} points",
        "archery_match_created": "Opened a two-player archery match",
        "archery_match_joined": "Joined a two-player archery match",
        "archery_match_cancelled": "Cancelled the waiting archery match",
        "archery_match_finished": f"Archery match · {str(info.get('outcome')).title()} · {info.get('score')}–{info.get('opponent_score')} points" + (" (forfeit)" if info.get("reason") == "forfeit" else ""),
        "horse_sold": f"Sold {str(info.get('breed')).replace('_', ' ')} for {info.get('gold')} gold",
        "arena_race_scheduled": f"Entered the {str(info.get('course')).title()} race",
        "horse_purchased": f"Purchased {info.get('breed')} racehorse for {info.get('gold')} gold",
        "horse_trained": f"Trained {info.get('breed')} · +{info.get('gain')} {info.get('attribute')} · {info.get('stamina')} stamina",
        "arena_race_completed": f"{str(info.get('course') or '').title()} race · {info.get('breed')} placed #{info.get('placing')} · +{info.get('xp')} riding XP" + (f" · {info.get('prize')}g" if info.get('prize') else ""),
        "gauntlet_started": f"Entered the Gauntlet in {CITIES[info['city']].name if event.kind == 'gauntlet_started' else ''}",
        "gauntlet_bout_won": f"Gauntlet · defeated {info.get('name')} ({info.get('stage')}/10)",
        "gauntlet_finished": f"Gauntlet {info.get('status')} · {info.get('cleared')}/10 opponents · {info.get('prize')}g",
        "horse_raced": f"Raced {info.get('breed')}: place {info.get('placing')}, earned {info.get('xp')} riding XP and {info.get('prize')} gold",
        "duel_started": f"Challenge begun against {who(info.get('defender_id'))}",
        "duel_round": (
            f"Combat round {info.get('round')}: {info.get('move')} "
            f"({info.get('damage')} damage, {info.get('retaliation')} returned)"
        ),
        "duel_finished": (
            f"{who(info.get('winner_id'))} defeated {who(info.get('loser_id'))} "
            f"and claimed {info.get('gold')} gold"
        ),
        "duel_flee_attempt": (
            f"{'Successful' if info.get('success') else 'Failed'} escape attempt "
            f"in combat round {info.get('round')}"
        ),
        "duel_fled": "Attacker retreated from combat",
        "duel_defender_fled": "Defending player withdrew from combat",
        "duel_draw": ("Combat ended in a draw · Time expired" if info.get("draw_reason") == "timeout" else f"Combat ended in a draw after {info.get('round')} rounds"),
        "spell_cast": f"Cast {info.get('node_id')}: {info.get('message')}",
        "city_contract_started": f"Started assignment {str(info.get('contract_id')).replace('_',' ')}",
        "city_contract_completed": (
            f"Completed {str(info.get('contract_id', '')).replace('_', ' ')} "
            f"(+{info.get('gold')}g, +{info.get('xp')} XP)"
        ),
    }
    projected = {
        "id": event.event_id,
        "kind": event.kind,
        "category": event_category(event.kind),
        "minute": event.minute,
        "text": readable.get(event.kind, event.kind),
        # Legacy records have no wall-time metadata. Never invent timestamps.
        "recorded_at": recorded_at,
    }
    if event.kind in ("caravan_raid", "caravan_player_battle"):
        projected["damage_taken"] = info.get("taken", 0)
        projected["side"] = info.get("side", "escort")
        projected["defeated"] = info.get("defeated", False)
        projected["draw_reason"] = info.get("draw_reason")
        projected["defense_succeeded"] = (projected["side"] == "escort" and info.get("survived", False)
                                           and not info.get("draw_reason"))
        if projected["side"] == "escort":
            outcome = "Draw" if projected["draw_reason"] else "Successfully defended" if projected["defense_succeeded"] else "Defense failed"
            projected["notice_summary"] = (f'{info["name"]} · {outcome} · '
                                           f'{info.get("taken",0)} damage taken · {info.get("damage",0)} damage dealt')
            if projected["draw_reason"]:
                projected["notice_summary"] += " · Time expired" if projected["draw_reason"] == "timeout" else " · Round limit reached"
        if event.kind == "caravan_player_battle" and info.get("side") == "raid":
            projected["raid_succeeded"] = not info["survived"] and not info.get("defeated") and not info.get("withdrawn")
            projected["notice_summary"] = (f'{info["name"]} · {info["gold"]}g earned'
                                           if projected["raid_succeeded"] else f'{info["name"]} · No spoils')
            if projected["draw_reason"]:
                projected["notice_summary"] = (f'{info["name"]} · ' +
                    ("Time expired" if projected["draw_reason"] == "timeout" else "Round limit reached") + " · No spoils")
        def combatant(identifier):
            prefix = info.get("caravan_id", "") + ":"
            if identifier.startswith(prefix):
                role, _, number = identifier[len(prefix):].partition(":")
                if role in ("guard", "raider") and number.isdigit():
                    return ("Caravan guard" if role == "guard" else "Bandit") + " " + str(int(number)+1)
            return "You" if identifier == info.get("actor_id") else who(identifier)
        actions = []
        for index, strike in enumerate(info.get("battle_log", ())):
            attacker, target = combatant(strike["attacker"]), combatant(strike["target"])
            outcome = strike["outcome"]
            detail = (f"hit {target}" + (f" in the {strike['region'].replace('_', ' ')}" if strike.get("region") else "") + f" for {strike['damage']} damage"
                      + (" (critical)" if strike["critical"] else "")
                      + f" · {target}: {strike['remaining_hp']} HP"
                      if outcome == "hit" else f"missed {target}" if outcome == "miss"
                      else {"guard":"guarded","cast":"cast a spell","fled":"escaped","flee_failed":"failed to escape"}.get(outcome,"was too exhausted to attack"))
            if outcome == "hit" and strike["remaining_hp"] == 0:
                detail += " · defeated"
            actions.append({"id": f"{event.event_id}-{index}", "minute": event.minute,
                            "recorded_at": recorded_at, "category": "Combat",
                            "text": f"Round {strike['round']} · {attacker} ({strike['weapon']}) {detail}"
                                    + (f" · {strike['stamina']} stamina" if strike["stamina"] else "")})
        if actions:
            projected["actions"] = actions
    return projected
