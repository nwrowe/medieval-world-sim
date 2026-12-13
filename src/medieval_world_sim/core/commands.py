"""Single typed command registry for the authoritative game engine.

Each entry specifies its target WorldEngine method, exact parameter names, and
the web modes allowed to submit it. Exposure does not bypass authenticated
identity, per-action validation, replay controls or engine authorization.
"""
from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Mapping


@dataclass(frozen=True, slots=True)
class CommandSpec:
    method: str
    fields: tuple[str, ...]
    web_modes: frozenset[str] = frozenset()


_BOTH: Final = frozenset({"single", "multi"})
_MULTI: Final = frozenset({"multi"})

COMMAND_SPECS: Final[Mapping[str, CommandSpec]] = MappingProxyType({
    "grant_test_armor": CommandSpec("grant_test_armor", ()),
    "change_appearance": CommandSpec("change_appearance", ("appearance",), _BOTH),
    "begin_story": CommandSpec("begin_story", (), _BOTH),
    "advance_story": CommandSpec("advance_story", ("chapter_id",), _BOTH),
    "choose_lineage": CommandSpec("choose_lineage", ("lineage",), _BOTH),
    "allocate_combat_stats": CommandSpec("allocate_combat_stats", ("stats",), _BOTH),
    "train_combat": CommandSpec("train_combat", ("attribute", "stamina"), _BOTH),
    "travel": CommandSpec("start_travel", ("destination",), _BOTH),
    "stop_travel": CommandSpec("stop_travel", (), _BOTH),
    "cancel_travel": CommandSpec("cancel_travel", (), _BOTH),
    "resume_travel": CommandSpec("resume_travel", (), _BOTH),
    "escort_caravan": CommandSpec("escort_caravan", ("caravan_id",), _BOTH),
    "abandon_escort": CommandSpec("abandon_escort", (), _BOTH),
    "raid_caravan": CommandSpec("raid_caravan", ("caravan_id",), _BOTH),
    "abandon_raid": CommandSpec("abandon_raid", (), _BOTH),
    "caravan_raid_turn": CommandSpec("caravan_raid_turn", ("target_id", "move", "node_id"), _BOTH),
    "explore_hex": CommandSpec("explore_hex", ("x", "y"), _BOTH),
    "gather": CommandSpec("gather", ("item", "quantity"), _BOTH),
    "wilderness_gather": CommandSpec("wilderness_gather", ("item", "quantity"), _BOTH),
    "investigate_site": CommandSpec("investigate_site", ("site_id", "approach"), _BOTH),
    "store_goods": CommandSpec("store_goods", ("item", "quantity"), _BOTH),
    "discard_goods": CommandSpec("discard_goods", ("item", "quantity"), _BOTH),
    "discard_gear": CommandSpec("discard_gear", ("gear_id",), _BOTH),
    "retrieve_goods": CommandSpec("retrieve_goods", ("item", "quantity"), _BOTH),
    "store_gear": CommandSpec("store_gear", ("gear_id",), _BOTH),
    "retrieve_gear": CommandSpec("retrieve_gear", ("gear_id",), _BOTH),
    "regional_buy": CommandSpec("regional_buy", ("item", "quantity"), _BOTH),
    "regional_sell": CommandSpec("regional_sell", ("item", "quantity"), _BOTH),
    "unlock_magic": CommandSpec("unlock_magic", ("node_id",), _BOTH),
    "attune_magic": CommandSpec("attune_magic", ("paths",), _BOTH),
    "practice_magic": CommandSpec("practice_magic", ("node_id",), _BOTH),
    "buy_home": CommandSpec("buy_home", ("tier",), _BOTH),
    "upgrade_home": CommandSpec("upgrade_home", ("tier",), _BOTH),
    "build_home_facility": CommandSpec("build_home_facility", ("facility",), _BOTH),
    "rest_at_home": CommandSpec("rest_at_home", (), _BOTH),
    "rename_home": CommandSpec("rename_home", ("name",), _BOTH),
    "buy_vehicle": CommandSpec("buy_vehicle", ("vehicle",), _BOTH),
    "select_vehicle": CommandSpec("select_vehicle", ("vehicle",), _BOTH),
    "found_company": CommandSpec("found_company", ("company_id", "industry", "investment"), _BOTH),
    "found_named_company": CommandSpec("found_named_company", ("name", "industry", "investment"), _BOTH),
    "company_set_hiring": CommandSpec("company_set_hiring", ("company_id", "hiring"), _BOTH),
    "company_apply": CommandSpec("company_apply", ("company_id",), _BOTH),
    "company_withdraw_application": CommandSpec("company_withdraw_application", ("company_id",), _BOTH),
    "company_apply_role": CommandSpec("company_apply_role", ("company_id", "position_id"), _BOTH),
    "company_accept_applicant": CommandSpec("company_accept_applicant", ("company_id", "worker_id", "gold", "position_id"), _BOTH),
    "company_list_for_sale": CommandSpec("company_list_for_sale", ("company_id", "price"), _BOTH),
    "company_buy": CommandSpec("company_buy", ("company_id",), _BOTH),
    "company_dissolve": CommandSpec("company_dissolve", ("company_id",), _BOTH),
    "company_set_product": CommandSpec("company_set_product", ("company_id", "product"), _BOTH),
    "company_deposit_gold": CommandSpec("company_deposit_gold", ("company_id", "amount"), _BOTH),
    "company_withdraw_gold": CommandSpec("company_withdraw_gold", ("company_id", "amount"), _BOTH),
    "company_deposit_goods": CommandSpec("company_deposit_goods", ("company_id", "item", "quantity"), _BOTH),
    "company_withdraw_goods": CommandSpec("company_withdraw_goods", ("company_id", "item", "quantity"), _BOTH),
    "company_deposit_gear": CommandSpec("company_deposit_gear", ("company_id", "gear_id"), _BOTH),
    "company_withdraw_gear": CommandSpec("company_withdraw_gear", ("company_id", "gear_id"), _BOTH),
    "offer_job": CommandSpec("offer_job", ("company_id", "worker_id", "gold", "item", "quantity"), _BOTH),
    "change_job_wage": CommandSpec("change_job_wage", ("company_id", "worker_id", "gold", "item", "quantity"), _BOTH),
    "offer_job_position": CommandSpec("offer_job_position", ("company_id", "worker_id", "gold", "position_id"), _BOTH),
    "decline_job": CommandSpec("decline_job", ("company_id",), _BOTH),
    "company_owner_shift": CommandSpec("company_owner_shift", ("company_id",), _BOTH),
    "company_dismiss": CommandSpec("company_dismiss", ("company_id", "worker_id"), _BOTH),
    "company_revoke_offer": CommandSpec("company_revoke_offer", ("company_id", "worker_id"), _BOTH),
    "company_promote": CommandSpec("company_promote", ("company_id", "worker_id", "position_id"), _BOTH),
    "stable_set_price": CommandSpec("stable_set_price", ("company_id", "price"), _BOTH),
    "stable_book_training": CommandSpec("stable_book_training", ("company_id", "breed", "price"), _BOTH),
    "stable_cancel_training": CommandSpec("stable_cancel_training", (), _BOTH),
    "shift": CommandSpec("shift", ("company_id",), _BOTH),
    "post_offer": CommandSpec("post_offer", ("seller_id", "item", "quantity", "unit_price"), _BOTH),
    "post_equipment_offer": CommandSpec("post_equipment_offer", ("seller_id", "gear_id", "unit_price"), _BOTH),
    "accept_offer": CommandSpec("accept_offer", ("buyer_id", "offer_id", "quantity"), _BOTH),
    "cancel_offer": CommandSpec("cancel_offer", ("offer_id",), _BOTH),
    "propose_trade": CommandSpec("propose_trade", ("recipient_id", "offer", "request"), _MULTI),
    "accept_trade": CommandSpec("accept_trade", ("trade_id", "terms_hash"), _MULTI),
    "close_trade": CommandSpec("close_trade", ("trade_id",), _MULTI),
    # Old instant contracts are retained only for historical action journal replay.
    "complete_city_contract": CommandSpec("complete_city_contract", ("contract_id",)),
    "start_city_contract": CommandSpec("start_city_contract", ("contract_id",)),
    "buy_starter_gear": CommandSpec("buy_starter_gear", ("kind",), _BOTH),
    "repair_gear": CommandSpec("repair_gear", ("gear_id",), _BOTH),
    "equip": CommandSpec("equip", ("gear_id",), _BOTH),
    "unequip": CommandSpec("unequip", ("slot",), _BOTH),
    "attack": CommandSpec("attack", ("defender_id",)),
    "start_duel": CommandSpec("start_duel", ("defender_id",), _BOTH),
    "engage_duel": CommandSpec("engage_duel", ("defender_id", "move"), _BOTH),
    "accept_bounty": CommandSpec("accept_bounty", ("site_id",), _BOTH),
    "cancel_bounty": CommandSpec("cancel_bounty", (), _BOTH),
    "start_encounter": CommandSpec("start_encounter", ("site_id",), _BOTH),
    "duel_turn": CommandSpec("duel_turn", ("move", "node_id"), _BOTH),
    "flee_duel": CommandSpec("flee_duel", (), _BOTH),
    "cast_spell": CommandSpec("cast_spell", ("node_id",), _BOTH),
    "church_heal": CommandSpec("church_heal", (), _BOTH),
    "rent_tavern_room": CommandSpec("rent_tavern_room", (), _BOTH),
    "buy_tavern_mead": CommandSpec("buy_tavern_mead", (), _BOTH),
    "select_racehorse": CommandSpec("select_racehorse", ("breed",), _BOTH),
    "sell_racehorse": CommandSpec("sell_racehorse", ("breed",), _BOTH),
    "start_race": CommandSpec("start_race", (), _BOTH),
    "start_archery": CommandSpec("start_archery", (), _BOTH),
    "shoot_archery": CommandSpec("shoot_archery", ("distance",), _BOTH),
    "create_archery_match": CommandSpec("create_archery_match", (), _MULTI),
    "join_archery_match": CommandSpec("join_archery_match", ("match_id",), _MULTI),
    "shoot_archery_match": CommandSpec("shoot_archery_match", ("match_id", "turn_number", "distance"), _MULTI),
    "leave_archery_match": CommandSpec("leave_archery_match", ("match_id",), _MULTI),
    "buy_racehorse": CommandSpec("buy_racehorse", ("breed",), _BOTH),
    "race_horse": CommandSpec("race_horse", ("breed",)),
    "arena_race": CommandSpec("arena_race", ("breed", "course")),
    "train_horse": CommandSpec("train_horse", ("breed", "attribute", "stamina")),
    "start_gauntlet": CommandSpec("start_gauntlet", (), _BOTH),
    "continue_gauntlet": CommandSpec("continue_gauntlet", (), _BOTH),
    "claim_gauntlet": CommandSpec("claim_gauntlet", (), _BOTH),
    "found_guild": CommandSpec("found_guild", ("name",), _BOTH),
    "invite_guild": CommandSpec("invite_guild", ("candidate_id",), _BOTH),
    "join_guild": CommandSpec("join_guild", ("guild_id",), _BOTH),
    "set_guild_role": CommandSpec("set_guild_role", ("member_id", "role"), _BOTH),
    "leave_guild": CommandSpec("leave_guild", (), _BOTH),
    "set_guild_right": CommandSpec("set_guild_right", ("member_id", "right", "enabled"), _BOTH),
    "enlist_guild_war": CommandSpec("enlist_guild_war", ("enabled",), _BOTH),
    "start_war_practice": CommandSpec("start_war_practice", (), _BOTH),
    "join_warfront": CommandSpec("join_warfront", (), _BOTH),
    "leave_warfront": CommandSpec("leave_warfront", (), _BOTH),
    "assist_war_attack": CommandSpec("assist_war_attack", ("attacker_id",), _BOTH),
    "use_field_dressing": CommandSpec("use_field_dressing", (), _BOTH),
    "cast_war_restoration": CommandSpec("cast_war_restoration", ("target_id",), _BOTH),
    "activate_war_milestone": CommandSpec("activate_war_milestone", ("power",), _BOTH),
    "claim_merit": CommandSpec("claim_merit", ("achievement",), _BOTH),
    "enroll_course_choice": CommandSpec("enroll_course_choice", ("school", "index"), _BOTH),
    "buy_merit_upgrade": CommandSpec("buy_merit_upgrade", ("perk",), _BOTH),
    "send_chat": CommandSpec("send_chat", ("kind", "target", "message"), _BOTH),
    "create_chat_room": CommandSpec("create_chat_room", ("name", "members"), _BOTH),
    "consume": CommandSpec("consume", ("item",), _BOTH),
    "propose_job": CommandSpec("propose_job", ("company_id", "worker_id", "wage")),
    "accept_job": CommandSpec("accept_job", ("company_id",), _BOTH),
    "leave_job": CommandSpec("leave_job", ("company_id",), _BOTH),
    "set_wage": CommandSpec("set_wage", ("company_id", "worker_id", "wage")),
    "set_perks": CommandSpec("set_perks", ("company_id", "perks"), _BOTH),
    "upgrade_facility": CommandSpec("upgrade_facility", ("company_id",), _BOTH),
})

SINGLE_PLAYER_ACTIONS: Final[frozenset[str]] = frozenset(
    name for name, spec in COMMAND_SPECS.items() if "single" in spec.web_modes
)
MULTIPLAYER_ACTIONS: Final[frozenset[str]] = frozenset(
    name for name, spec in COMMAND_SPECS.items() if "multi" in spec.web_modes
)
