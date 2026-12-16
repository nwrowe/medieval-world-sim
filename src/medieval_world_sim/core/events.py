"""Schema v1: named event payloads suitable for audit and future persistence.

No persistent event store or replay executor exists yet.
"""
EVENT_FIELDS = {
    "bounty_accepted": ["actor_id", "site_id", "name", "reward"],
    "bounty_cancelled": ["actor_id", "site_id", "name", "reward"],
    "bounty_expired": ["actor_id", "site_id", "name", "reward"],
    "bounty_completed": ["actor_id", "site_id", "name", "reward"],
    "dungeon_started": ["actor_id", "site_id", "name"],
    "dungeon_room_cleared": ["actor_id", "site_id", "name", "stage", "enemy"],
    "dungeon_finished": ["actor_id", "site_id", "name", "outcome", "cleared"],
    "dungeon_loot_claimed": ["actor_id", "site_id", "name", "item", "quantity", "quality"],
    "encounter_finished": ["actor_id", "site_id", "name", "outcome", "reward"],
    "gear_created": [
        "holder_id",
        "gear_id",
        "item",
        "quality",
        "origin"
    ],
    "daily_mission_accepted": ["actor_id", "mission_id", "title", "day"],
    "daily_mission_completed": ["actor_id", "mission_id", "title", "day", "gold"],
    "quest_accepted": ["actor_id", "quest_id", "title", "description", "objectives"],
    "quest_item_received": ["actor_id", "item", "name", "quantity"],
    "quest_item_returned": ["actor_id", "item", "name", "quantity"],
    "quest_completed": ["actor_id", "quest_id", "title", "conclusion", "gold"],
    "story_begun": ["actor_id", "story_id"],
    "story_chapter_completed": ["actor_id", "chapter_id", "title"],
    "lineage_chosen": ["actor_id", "lineage"],
    "combat_attributes_allocated": ["actor_id", "stats"],
    "combat_trained": ["actor_id", "attribute", "stamina", "gain"],
    "appearance_changed": ["actor_id"],
    "travel_started": [
        "actor_id",
        "origin",
        "destination",
        "arrival_minute"
    ],
    "arrived": [
        "actor_id",
        "city"
    ],
    "hex_explored": ["actor_id", "x", "y"],
    "hex_journey_started": ["actor_id", "x", "y", "arrival_minute"],
    "travel_cancelled": ["actor_id", "x", "y"],
    "travel_stopped": ["actor_id", "x", "y"],
    "caravan_escort_accepted": ["actor_id", "caravan_id", "reward", "join_minute"],
    "caravan_escort_joined": ["actor_id", "caravan_id"],
    "caravan_escort_completed": ["actor_id", "caravan_id", "reward"],
    "caravan_escort_abandoned": ["actor_id", "caravan_id"],
    "caravan_escort_failed": ["actor_id", "caravan_id", "reason"],
    "caravan_raid_committed": ["actor_id","caravan_id","stake","join_minute"],
    "caravan_defensive_hit": ["actor_id", "caravan_id", "strike"],
    "caravan_raid_move": ["actor_id", "caravan_id", "round", "move"],
    "caravan_raid_cancelled": ["actor_id","caravan_id","reason"],
    "caravan_player_battle": ["actor_id","caravan_id","name","side","survived","defeated",
                              "attackers","escorts","guards_before","guards","rounds",
                              "damage","taken","stamina","gold","fairness","repeated"],
    "caravan_raid": ["actor_id", "caravan_id", "name", "survived", "defeated",
                     "escorts", "guards_before", "guards", "raiders", "raiders_before", "rounds",
                     "damage", "taken", "stamina"],
    "hex_arrived": ["actor_id", "x", "y"],
    "recovered": [
        "actor_id"
    ],
    "gathered": [
        "actor_id",
        "city",
        "item",
        "quantity"
    ],
    "wilderness_gathered": [
        "actor_id", "x", "y", "item", "quantity",
        "stamina_spent", "remaining"
    ],
    "site_investigated": [
        "actor_id", "site_id", "approach", "success", "roll",
        "chance", "item", "quantity", "stamina_spent", "damage"
    ],
    "company_hiring_changed": ["actor_id", "company_id", "hiring"],
    "job_declined": ["company_id", "worker_id"],
    "company_applied": ["actor_id", "company_id"],
    "company_application_withdrawn": ["actor_id", "company_id"],
    "company_listed": ["actor_id", "company_id", "price"],
    "company_sold": ["seller_id", "buyer_id", "company_id", "price"],
    "company_dissolved": ["actor_id", "company_id"],
    "company_founded": [
        "owner_id",
        "company_id",
        "industry",
        "investment"
    ],
    "company_product_selected": ["actor_id", "company_id", "product"],
    "company_funded": ["actor_id", "company_id", "gold"],
    "company_withdrawn": ["actor_id", "company_id", "gold"],
    "company_stocked": ["actor_id", "company_id", "item", "quantity"],
    "company_unstocked": ["actor_id", "company_id", "item", "quantity"],
    "company_gear_stocked": ["actor_id", "company_id", "gear_id"],
    "company_gear_withdrawn": ["actor_id", "company_id", "gear_id"],
    "hired": [
        "company_id",
        "worker_id",
        "gold",
        "item",
        "quantity"
    ],
    "company_worker_dismissed": ["actor_id", "company_id", "worker_id"],
    "company_offer_revoked": ["actor_id", "company_id", "worker_id"],
    "company_role_changed": ["actor_id", "company_id", "worker_id", "position"],
    "stable_price_changed": ["actor_id", "company_id", "price"],
    "stable_training_booked": ["actor_id", "company_id", "breed", "price"],
    "stable_training_cancelled": ["actor_id", "company_id", "breed"],
    "stable_training_completed": ["actor_id", "company_id", "worker_id", "breed", "xp", "price"],
    "shift_completed": [
        "company_id",
        "worker_id",
        "gold",
        "item",
        "quantity"
    ],
    "offer_posted": [
        "offer_id",
        "seller_id",
        "city",
        "item",
        "quantity",
        "unit_price"
    ],
    "equipment_offered": [
        "offer_id",
        "seller_id",
        "gear_id",
        "quality",
        "unit_price"
    ],
    "offer_filled": [
        "offer_id",
        "buyer_id",
        "quantity",
        "total_price"
    ],
    "trade_proposed": ["maker_id", "recipient_id", "trade_id", "offer", "request"],
    "trade_settled": ["maker_id", "recipient_id", "trade_id", "offer", "request"],
    "trade_closed": ["actor_id", "maker_id", "recipient_id", "trade_id"],
    "offer_canceled": [
        "offer_id"
    ],
    "starter_purchase": [
        "buyer_id",
        "gear_id",
        "item",
        "price"
    ],
    "equipped": [
        "actor_id",
        "gear_id",
        "slot"
    ],
    "unequipped": [
        "actor_id",
        "slot"
    ],
    "gear_repaired": ["actor_id", "gear_id", "item", "restored", "price"],
    "gear_broken": [
        "actor_id",
        "gear_id",
        "item"
    ],
    "level_up": [
        "actor_id",
        "level",
        "max_life"
    ],
    "job_offered": ["company_id", "worker_id", "gold", "item", "quantity"],
    "wage_changed": ["company_id", "worker_id", "gold", "item", "quantity"],
    "worker_left": ["company_id", "worker_id"],
    "perks_changed": ["company_id", "perks"],
    "facility_upgraded": ["company_id", "level", "cost"],
    "training_paid": ["company_id", "worker_id", "gold"],
    "perk_awarded": ["company_id", "worker_id", "item"],
    "home_purchased": ["actor_id", "city", "tier", "gold"],
    "home_upgraded": ["actor_id", "city", "previous_tier", "tier", "gold"],
    "home_replaced": ["actor_id", "old_city", "city", "previous_tier", "tier", "gold"],
    "home_rested": ["actor_id", "city", "bonus_pct", "effort"],
    "home_renamed": ["actor_id", "name"],
    "home_facility_built": ["actor_id", "facility", "gold"],
    "vehicle_purchased": ["actor_id", "vehicle", "gold"],
    "vehicle_selected": ["actor_id", "vehicle"],
    "magic_unlocked": ["actor_id", "node_id", "school", "tier"],
    "magic_attuned": ["actor_id", "paths"],
    "magic_practiced": [
        "actor_id", "node_id", "school", "success", "roll", "chance",
        "mana_spent", "xp_gained", "school_xp"
    ],
    "goods_stored": ["actor_id", "city", "item", "quantity"],
    "tavern_room_rented": ["actor_id", "gold", "boost_until"],
    "tavern_mead_bought": ["actor_id", "gold", "stamina", "health"],
    "goods_discarded": ["actor_id", "item", "quantity"],
    "gear_discarded": ["actor_id", "gear_id", "item"],
    "gear_stored": ["actor_id", "city", "gear_id"],
    "gear_retrieved": ["actor_id", "city", "gear_id"],
    "goods_retrieved": ["actor_id", "city", "item", "quantity"],
    "city_contract_started": ["actor_id", "city", "contract_id", "ends_at", "reward"],
    "city_contract_completed": ["actor_id", "city", "contract_id", "gold", "stamina", "mana", "xp", "material"],
    "regional_bought": ["actor_id", "city", "item", "quantity", "unit_price", "total"],
    "regional_sold": ["actor_id", "city", "item", "quantity", "unit_price", "total"],
    "city_sale": ["city_id", "company_id", "item", "price", "quality_stars", "day"],
    "consumed": ["actor_id", "item", "health_restored", "stamina_restored", "hunger_relieved"],
    "mana_restored": ["actor_id", "item", "mana"],
    "pvp_strike": ["attacker_id", "defender_id", "damage", "retaliation",
                   "stamina_spent", "gold_looted"],
    "duel_started": ["attacker_id", "defender_id", "stamina_spent"],
    "duel_round": ["attacker_id", "defender_id", "round", "move", "damage", "retaliation"],
    "duel_finished": ["winner_id", "loser_id", "gold", "recovery_minutes"],
    "duel_fled": ["attacker_id", "defender_id"],
    "duel_flee_attempt": ["attacker_id", "defender_id", "actor_id", "round", "success"],
    "duel_defender_fled": ["attacker_id", "defender_id"],
    "duel_draw": ["attacker_id", "defender_id", "round"],
    "spell_cast": ["actor_id", "node_id", "context", "amount", "message"],
    "guild_founded": ["actor_id", "guild_id", "name"],
    "guild_invited": ["guild_id", "actor_id", "candidate_id"],
    "guild_joined": ["guild_id", "actor_id"],
    "guild_role_changed": ["guild_id", "member_id", "role"],
    "guild_left": ["guild_id", "actor_id"],
    "guild_right_changed": ["guild_id", "actor_id", "member_id", "right", "enabled"],
    "guild_enlisted": ["guild_id", "actor_id", "enabled"],
    "war_matched": ["war_id", "guild_a", "guild_b", "start"],
    "war_practice_started": ["war_id", "guild_id", "actor_id"],
    "war_finished": ["war_id", "winner_id"],
    "course_started": ["actor_id", "school", "course_index", "ends_at"],
    "course_tuition_paid": ["actor_id", "school", "course_index", "gold"],
    "course_completed": ["actor_id", "school", "course_index", "stat", "bonus"],
    "school_graduated": ["actor_id", "school"],
    "school_capstone_perk": ["actor_id", "school", "stat", "bonus"],
    "school_martial_perk": ["actor_id", "school", "stat", "bonus"],
    "merit_claimed": ["actor_id", "achievement", "amount"],
    "merit_upgrade": ["actor_id", "perk", "cost"],
    "church_healed": ["actor_id", "gold", "health_restored"],
    "horse_sold": ["actor_id", "breed", "gold"],
    "archery_started": ["actor_id"],
    "archery_finished": ["actor_id", "score"],
    "archery_match_created": ["actor_id", "match_id"],
    "archery_match_joined": ["actor_id", "match_id"],
    "archery_match_cancelled": ["actor_id", "match_id"],
    "archery_match_finished": ["actor_id", "match_id", "score", "opponent_score", "outcome", "reason"],
    "arena_race_scheduled": ["actor_id", "breed", "course"],
    "horse_purchased": ["actor_id", "breed", "gold"],
    "horse_raced": ["actor_id", "breed", "placing", "xp", "prize"],
    "horse_trained": ["actor_id", "breed", "attribute", "stamina", "gain"],
    "arena_race_completed": ["actor_id", "breed", "course", "placing", "xp", "prize"],
    "gauntlet_started": ["actor_id", "city"],
    "gauntlet_bout_won": ["actor_id", "stage", "name"],
    "gauntlet_finished": ["actor_id", "city", "status", "cleared", "prize"],
    "combat": [
        "attacker_id",
        "defender_id",
        "damage",
        "retaliation",
        "xp",
        "loot",
        "defender_defeated"
    ]
}

def event_payload(kind: str, details: tuple) -> dict[str, object]:
    labels = EVENT_FIELDS.get(kind)
    # Retain old event IDs and timestamps but discard the retired currency
    # from historical checkpoint events when constructing public payloads.
    if kind in ("magic_unlocked", "magic_practiced") and len(details) == len(labels) + 1:
        details = details[:-1]
    if kind == "magic_practiced" and len(details) == len(labels) + 2:
        labels = [*labels, "practice_resource", "stamina_spent"]
    # New caravan reports carry their complete shared battle log. Historical
    # journal/checkpoint events retain the original payload and event IDs.
    if kind == "encounter_finished" and len(details) == len(labels) + 1:
        labels = [*labels, "tier"]
    if kind == "bounty_accepted" and len(details) == len(labels) + 1:
        labels = [*labels, "city"]
    if kind == "duel_draw" and len(details) == len(labels) + 1:
        labels = [*labels, "draw_reason"]
    if kind == "caravan_player_battle" and len(details) == len(labels) + 4:
        labels = [*labels, "battle_log", "interactive", "withdrawn", "draw_reason"]
    if kind == "caravan_player_battle" and len(details) == len(labels) + 3:
        labels = [*labels, "battle_log", "interactive", "withdrawn"]
    if kind in ("caravan_raid", "caravan_player_battle") and len(details) == len(labels) + 1:
        labels = [*labels, "battle_log"]
    if kind in ("duel_round", "duel_flee_attempt") and len(details) == len(labels) + 2:
        labels = [*labels, "defender_hits", "physical_impacts"]
    if kind in ("duel_round", "duel_flee_attempt") and len(details) == len(labels) + 1:
        labels = [*labels, "defender_hits"]
    if labels is None or len(labels) != len(details):
        raise ValueError(f"Missing or incorrect event schema: {kind}")
    return dict(zip(labels, details))
