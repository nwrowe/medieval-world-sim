"""Chronicle event classification and player-safe display text.

Pure presentation: no account mutation, storage access or replay state.
"""
from __future__ import annotations

from ..content.catalog import CITIES

from ..core.history import TRADE_EVENTS, COMBAT_EVENTS
UNIVERSITY_EVENTS = {"course_started", "course_tuition_paid", "course_completed",
                     "school_graduated", "school_capstone_perk", "school_martial_perk"}
TRAVEL_EVENTS = {"travel_started", "arrived", "hex_explored",
                 "hex_journey_started", "hex_arrived", "travel_stopped", "travel_cancelled",
                 "site_investigated",
                 "caravan_escort_accepted", "caravan_escort_joined",
                 "caravan_escort_completed", "caravan_escort_abandoned", "caravan_escort_failed", "caravan_raid_committed", "caravan_raid_cancelled"}
GUILD_EVENTS = {"guild_founded", "guild_invited", "guild_joined",
                "guild_role_changed", "guild_left"}
EQUIPMENT_EVENTS = {"gear_created", "gear_broken", "starter_purchase",
                    "equipped", "unequipped", "equipment_offered", "gear_repaired"}
PROPERTY_EVENTS = {"home_purchased", "home_upgraded", "home_replaced", "home_rested", "home_renamed", "home_facility_built",
                   "vehicle_purchased", "vehicle_selected"}
MAGIC_EVENTS = {"magic_unlocked", "magic_practiced", "magic_attuned"}
HEALTH_EVENTS = {"recovered", "consumed", "church_healed",
                 "tavern_room_rented", "tavern_mead_bought", "mana_restored"}
RACING_EVENTS = {"archery_started", "archery_finished", "archery_match_created", "archery_match_joined", "archery_match_cancelled", "archery_match_finished", "horse_sold", "arena_race_scheduled", "horse_purchased", "horse_raced", "horse_trained", "stable_training_booked", "stable_training_cancelled", "stable_training_completed", "arena_race_completed", "gauntlet_started", "gauntlet_bout_won", "gauntlet_finished"}
TRAINING_EVENTS = {"combat_trained"}
QUEST_EVENTS = {"quest_item_received", "quest_item_returned", "quest_accepted", "quest_completed", "story_begun", "story_chapter_completed", "daily_mission_accepted", "daily_mission_completed"}
PROGRESSION_EVENTS = {"dungeon_started", "dungeon_room_cleared", "dungeon_finished", "dungeon_loot_claimed", "bounty_accepted", "bounty_cancelled", "bounty_expired", "bounty_completed", "encounter_finished", "level_up", "merit_claimed", "merit_upgrade", "combat_attributes_allocated", "lineage_chosen"}
GATHERING_EVENTS = {"gathered", "wilderness_gathered"}
ECONOMY_EVENTS = {"regional_bought", "regional_sold",
                  "goods_stored", "goods_retrieved", "goods_discarded",
                   "gear_discarded", "city_contract_started", "city_contract_completed",
                  "offer_posted", "offer_filled", "offer_canceled", "city_sale",
                  "company_founded", "company_funded", "company_withdrawn",
                  "company_hiring_changed", "company_applied",
                  "company_application_withdrawn", "company_listed",
                  "company_sold", "company_dissolved",
                  "company_stocked", "company_unstocked", "company_product_selected",
                  "company_gear_stocked", "company_gear_withdrawn", "company_role_changed", "company_worker_dismissed", "company_offer_revoked", "stable_price_changed",
                  "hired", "shift_completed", "job_offered",
                  "wage_changed", "worker_left", "perks_changed",
                  "facility_upgraded", "training_paid", "perk_awarded"}


def event_category(kind: str) -> str:
    """Stable Chronicle categories shared by single- and multi-player views."""
    for label, events in (
        ("Trade", TRADE_EVENTS), ("Combat", COMBAT_EVENTS),
        ("Travel", TRAVEL_EVENTS), ("Gathering", GATHERING_EVENTS), ("University", UNIVERSITY_EVENTS),
        ("Guild", GUILD_EVENTS), ("Equipment", EQUIPMENT_EVENTS),
        ("Property", PROPERTY_EVENTS), ("Magic", MAGIC_EVENTS),
        ("Health", HEALTH_EVENTS), ("Racing", RACING_EVENTS),
        ("Training", TRAINING_EVENTS), ("Quests", QUEST_EVENTS), ("Progression", PROGRESSION_EVENTS), ("Economy", ECONOMY_EVENTS),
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
        resource = "stamina" if "stamina_spent" in info else "mana"
        text = (
            f"Practiced {str(info.get('node_id', '')).replace('_', ' ').replace('.', ' / ')} "
            f"— {'succeeded' if info.get('success') else 'attempted'} "
            f"(+{info.get('xp_gained', 0)} XP, -{info.get(resource + '_spent', 0)} {resource})"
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
    # Format only the matching event; most templates are irrelevant.
    match event.kind:
        case 'bounty_accepted':
            text = (f"Bounty accepted{bounty_origin}: {info.get('name')} · {info.get('reward')}g")
        case 'bounty_cancelled':
            text = (f"Bounty cancelled: {info.get('name')}")
        case 'bounty_expired':
            text = (f"Bounty expired: {info.get('name')}")
        case 'bounty_completed':
            text = (f"Bounty completed: {info.get('name')} · +{info.get('reward')}g")
        case 'dungeon_started':
            text = f"Entered {info['name']}"
        case 'dungeon_room_cleared':
            text = f"{info['name']}: defeated {info['enemy']}"
        case 'dungeon_finished':
            text = f"{info['name']}: {info['outcome']}"
        case 'dungeon_loot_claimed':
            text = f"Recovered {info['quantity']} {info['item'].replace('_', ' ')} from {info['name']}"
        case 'encounter_finished':
            text = (f"{info.get('name')} · encounter {info.get('outcome')}")
        case 'trade_proposed':
            text = (f"Trade #{info.get('trade_id')}: "
            f"{who(info.get('maker_id'))} offered to {who(info.get('recipient_id'))}: "
            f"offered {_trade_assets_text(info.get('offer'))}; "
            f"requested {_trade_assets_text(info.get('request'))}")
        case 'trade_settled':
            text = (f"Trade #{info.get('trade_id')} completed: "
            f"{who(info.get('maker_id'))} offered {_trade_assets_text(info.get('offer'))}; "
            f"{who(info.get('recipient_id'))} provided {_trade_assets_text(info.get('request'))}")
        case 'trade_closed':
            text = (f"Trade #{info.get('trade_id')} canceled by {who(info.get('actor_id'))}: "
            f"escrow returned to {who(info.get('maker_id'))}")
        case 'recovered':
            text = ("Recovered from injuries")
        case 'level_up':
            text = (f"Reached level {info.get('level')}")
        case 'combat_attributes_allocated':
            text = ("Allocated starting combat attributes")
        case 'combat_trained':
            text = (f"Trained {info.get('attribute', '').title()} · +{info.get('gain')} · {info.get('stamina')} stamina spent")
        case 'gear_broken':
            text = (f"{info.get('item')} broke")
        case 'gathered' | 'wilderness_gathered':
            item = str(info.get("item", "")).replace("_", " ")
            text = f"Gathered {info.get('quantity')} {item}"
        case 'lineage_chosen':
            text = f"You selected {info.get('lineage')} as your character lineage"
        case 'caravan_escort_accepted':
            text = (f"Accepted caravan escort · payment {info.get('reward')}g on delivery")
        case 'caravan_escort_joined':
            text = ("Rendezvoused with caravan and began escorting")
        case 'caravan_escort_completed':
            text = (f"Safely delivered caravan · earned {info.get('reward')}g")
        case 'caravan_escort_abandoned':
            text = ("Abandoned caravan escort · payment forfeited")
        case 'caravan_escort_failed':
            text = ("Caravan escort failed · " + ("defeated in battle" if info.get("reason") == "defeated"
                                       else "rendezvous interrupted by raid" if info.get("reason") == "raid interrupted rendezvous"
                                       else "missed departure" if info.get("reason") == "missed departure"
                                       else "convoy destroyed") + " · payment forfeited")
        case 'caravan_defensive_hit':
            text = (f"Caravan defense · {info.get('strike', {}).get('damage', 0)} damage taken")
        case 'caravan_raid_move':
            text = (f"Caravan raid · Round {info.get('round')} · {info.get('move')}")
        case 'caravan_raid_committed':
            text = ("Committed to a caravan raid")
        case 'caravan_raid_cancelled':
            text = (f"Raid cancelled ({info.get('reason')})")
        case 'caravan_player_battle':
            text = (f"{info.get('name')} · {'Raider' if info.get('side') == 'raid' else 'Defender'} · "
            + ("convoy defended" if info.get("survived") else "convoy seized")
            + (" · draw: time expired" if info.get("draw_reason") == "timeout" else " · draw: round limit reached" if info.get("draw_reason") else "")
            + (" · you were defeated" if info.get("defeated") else "")
            + f" · {info.get('attackers')} raiders vs {info.get('escorts')} escorts and "
              f"{info.get('guards_before')} guards · {info.get('rounds')} rounds · "
              f"{info.get('damage')} damage dealt, {info.get('taken')} taken, "
              f"{info.get('stamina')} stamina spent · {info.get('gold')}g reward "
              f"({info.get('fairness')}% difficulty multiplier)"
            + (" · repeat-opponent reward reduced" if info.get("repeated") else ""))
        case 'caravan_raid':
            text = (f"{info.get('name')} ambushed · "
            + ("caravan defended" if info.get("survived") else "caravan destroyed")
            + (" · you were defeated" if info.get("defeated") else "")
            + f" · {info.get('escorts')} player escorts, {info.get('rounds')} rounds · "
              f"{info.get('guards')}/{info.get('guards_before')} guards survived · "
              f"{info.get('raiders_before', 0) - info.get('raiders', 0)}/{info.get('raiders_before')} raiders defeated · "
              f"{info.get('damage')} damage dealt, {info.get('taken')} taken, "
              f"{info.get('stamina')} stamina spent")
        case 'travel_started':
            text = (f"Departed for {info.get('destination')}")
        case 'arrived':
            text = (f"Arrived in {info.get('city')}")
        case 'hex_explored':
            text = (f"Explored region ({info.get('x')}, {info.get('y')})")
        case 'hex_journey_started':
            text = (f"Began traveling to ({info.get('x')}, {info.get('y')})")
        case 'travel_cancelled':
            text = ("Cancelled interrupted journey")
        case 'travel_stopped':
            text = (f"Stopped traveling at ({info.get('x')}, {info.get('y')})")
        case 'hex_arrived':
            text = (f"Arrived at ({info.get('x')}, {info.get('y')})")
        case 'regional_bought':
            text = (f"Bought {info.get('quantity')} {info.get('item')} for {info.get('total')}g")
        case 'regional_sold':
            text = (f"Sold {info.get('quantity')} {info.get('item')} for {info.get('total')}g")
        case 'quest_item_received':
            text = f"Received {info.get('name')}"
        case 'quest_item_returned':
            text = f"The {info.get('name')} was removed from your inventory."
        case 'quest_accepted':
            text = f"Accepted quest: {info.get('title')}"
        case 'quest_completed':
            text = f"Completed quest: {info.get('title')}"
        case 'daily_mission_accepted':
            text = f"Accepted daily mission: {info.get('title')}"
        case 'daily_mission_completed':
            text = f"Completed daily mission: {info.get('title')} · +{info.get('gold')}g"
        case 'story_begun':
            text = 'Began The Fallen Star'
        case 'story_chapter_completed':
            text = f"Completed story chapter: {info.get('title')}"
        case 'home_purchased':
            text = (f"Purchased a {info.get('tier')}")
        case 'home_upgraded':
            text = (f"Upgraded home to {info.get('tier')}")
        case 'home_replaced':
            text = f"Replaced home with a {info.get('tier')} in {info.get('city')}"
        case 'home_rested':
            text = f"Rested at home · +{info.get('bonus_pct')}% training"
        case 'home_renamed':
            text = f"Renamed home: {info.get('name') or 'default name'}"
        case 'home_facility_built':
            text = (f"Built {info.get('facility')}")
        case 'vehicle_purchased':
            text = (f"Purchased {info.get('vehicle')}")
        case 'vehicle_selected':
            text = (f"Travel vehicle: {info.get('vehicle') or 'walking'}")
        case 'magic_unlocked':
            text = (f"Began studying {str(info.get('node_id', '')).replace('_', ' ').replace('.', ' / ')}")
        case 'magic_attuned':
            text = ("Updated advanced magic specializations")
        case 'consumed':
            text = (f"Used {info.get('item')}")
        case 'starter_purchase':
            text = (f"Purchased {str(info.get('item', 'equipment')).replace('_', ' ')} for {info.get('price', 0)}g")
        case 'gear_repaired':
            text = f"Repaired {str(info.get('item', 'equipment')).replace('_', ' ')} for {info.get('price', 0)}g"
        case 'equipped':
            text = (f"Equipped {str(gear_kind or info.get('slot', 'gear')).replace('_', ' ')}")
        case 'unequipped':
            text = (f"Unequipped {str(equipped_kinds.get(info.get('slot')) or info.get('slot') or 'gear').replace('_', ' ')}")
        case 'goods_stored':
            text = (f"Stored {info.get('quantity')} {str(info.get('item')).replace('_',' ')} in {info.get('city')}")
        case 'tavern_room_rented':
            text = (f"Rented room for {info.get('gold')}g")
        case 'tavern_mead_bought':
            text = (f"Bought mead for {info.get('gold')}g")
        case 'goods_discarded':
            text = (f"Discarded {info.get('quantity')} {str(info.get('item')).replace('_',' ')}")
        case 'gear_discarded':
            text = (f"Discarded {str(info.get('item')).replace('_',' ')} #{info.get('gear_id')}")
        case 'goods_retrieved':
            text = (f"Retrieved {info.get('quantity')} {str(info.get('item')).replace('_',' ')} from {info.get('city')}")
        case 'guild_founded':
            text = (f"Founded the guild {info.get('name')}")
        case 'guild_invited':
            text = (f"Guild invitation sent to {info.get('candidate_id')}")
        case 'guild_joined':
            text = (f"Joined guild {info.get('guild_id')}")
        case 'guild_role_changed':
            text = (f"Appointed {info.get('member_id')} as {info.get('role')}")
        case 'guild_left':
            text = (f"Left guild {info.get('guild_id')}")
        case 'course_tuition_paid':
            text = (f"Paid {info.get('gold')} gold to study {info.get('school')}")
        case 'course_started':
            text = (f"Enrolled in {info.get('school')} course #{info.get('course_index', 0) + 1}")
        case 'course_completed':
            text = (f"Finished {info.get('school')} course; +{info.get('bonus')} {info.get('stat')}")
        case 'school_graduated':
            text = (f"Graduated from {info.get('school')}")
        case 'school_capstone_perk':
            text = (f"{info.get('school')} capstone: +{info.get('bonus')} {info.get('stat')}")
        case 'school_martial_perk':
            text = (f"{info.get('school')} martial training: +{info.get('bonus')} {info.get('stat')}")
        case 'merit_claimed':
            text = (f"Renown earned: {info.get('achievement')}")
        case 'merit_upgrade':
            text = (f"Renown improvement purchased: {info.get('perk')}")
        case 'church_healed':
            text = (f"Church healing restored {info.get('health_restored')} HP for {info.get('gold')} gold")
        case 'archery_started':
            text = ("Entered the archery contest")
        case 'archery_finished':
            text = (f"Archery contest · {info.get('score')} points")
        case 'archery_match_created':
            text = ("Opened a two-player archery match")
        case 'archery_match_joined':
            text = ("Joined a two-player archery match")
        case 'archery_match_cancelled':
            text = ("Cancelled the waiting archery match")
        case 'archery_match_finished':
            text = (f"Archery match · {str(info.get('outcome')).title()} · {info.get('score')}–{info.get('opponent_score')} points" + (" (forfeit)" if info.get("reason") == "forfeit" else ""))
        case 'stable_training_booked':
            text = f"Booked training for {str(info.get('breed')).replace('_', ' ')} · {info.get('price')}g payable on completion"
        case 'stable_training_cancelled':
            text = f"Cancelled training for {str(info.get('breed')).replace('_', ' ')}"
        case 'stable_training_completed':
            text = f"Horse training completed: {str(info.get('breed')).replace('_', ' ')} gained {info.get('xp')} XP · {info.get('price')}g"
        case 'company_worker_dismissed':
            text = f"Employment ended at {str(info.get('company_id')).replace('_', ' ')}: {who(info.get('worker_id'))}"
        case 'company_offer_revoked':
            text = f"Employment offer withdrawn for {who(info.get('worker_id'))}"
        case 'company_role_changed':
            text = f"{who(info.get('worker_id'))} reassigned to {info.get('position')}"
        case 'stable_price_changed':
            text = f"Horse training fee changed to {info.get('price')}g"
        case 'shift_completed':
            text = f"Completed a shift at {str(info.get('company_id')).replace('_', ' ')}"
            if info.get("gold"):
                text += f" · {info['gold']}g wages"
        case 'horse_sold':
            text = (f"Sold {str(info.get('breed')).replace('_', ' ')} for {info.get('gold')} gold")
        case 'arena_race_scheduled':
            text = (f"Entered the {str(info.get('course')).title()} race")
        case 'horse_purchased':
            text = (f"Purchased {info.get('breed')} racehorse for {info.get('gold')} gold")
        case 'horse_trained':
            text = (f"Trained {info.get('breed')} · +{info.get('gain')} {info.get('attribute')} · {info.get('stamina')} stamina")
        case 'arena_race_completed':
            text = (f"{str(info.get('course') or '').title()} race · {info.get('breed')} placed #{info.get('placing')} · +{info.get('xp')} riding XP" + (f" · {info.get('prize')}g" if info.get('prize') else ""))
        case 'gauntlet_started':
            text = (f"Entered the Gauntlet in {CITIES[info['city']].name if event.kind == 'gauntlet_started' else ''}")
        case 'gauntlet_bout_won':
            text = (f"Gauntlet · defeated {info.get('name')} ({info.get('stage')}/10)")
        case 'gauntlet_finished':
            text = (f"Gauntlet {info.get('status')} · {info.get('cleared')}/10 opponents · {info.get('prize')}g")
        case 'horse_raced':
            text = (f"Raced {info.get('breed')}: place {info.get('placing')}, earned {info.get('xp')} riding XP and {info.get('prize')} gold")
        case 'duel_started':
            text = (f"Challenge begun against {who(info.get('defender_id'))}")
        case 'duel_round':
            text = (f"Combat round {info.get('round')}: {info.get('move')} "
            f"({info.get('damage')} damage, {info.get('retaliation')} returned)")
        case 'duel_finished':
            text = (f"{who(info.get('winner_id'))} defeated {who(info.get('loser_id'))} "
            f"and claimed {info.get('gold')} gold")
        case 'duel_flee_attempt':
            text = (f"{'Successful' if info.get('success') else 'Failed'} escape attempt "
            f"in combat round {info.get('round')}")
        case 'duel_fled':
            text = ("Attacker retreated from combat")
        case 'duel_defender_fled':
            text = ("Defending player withdrew from combat")
        case 'duel_draw':
            text = ("Combat ended in a draw · Time expired" if info.get("draw_reason") == "timeout" else f"Combat ended in a draw after {info.get('round')} rounds")
        case 'spell_cast':
            text = (f"Cast {info.get('node_id')}: {info.get('message')}")
        case 'city_contract_started':
            text = (f"Started assignment {str(info.get('contract_id')).replace('_',' ')}")
        case 'city_contract_completed':
            text = (f"Completed {str(info.get('contract_id', '')).replace('_', ' ')} "
            f"(+{info.get('gold')}g, +{info.get('xp')} XP)")
        case _:
            text = event.kind
    projected = {
        "id": event.event_id,
        "kind": event.kind,
        "category": event_category(event.kind),
        "minute": event.minute,
        "text": text,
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
