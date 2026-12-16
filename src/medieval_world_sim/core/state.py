"""Single owned mutable state aggregate for the generated realm engine."""
from dataclasses import dataclass, field

from .entities import Actor, Company, Offer, WorldEvent, DuelState, EscortContract, CaravanRaidOrder
from .cities import CityState
from ..equipment import GearItem
from ..systems.curriculum import CourseEnrollment
from ..systems.guilds import Guild, WarRecord
from ..systems.chat import ChatMessage, ChatRoom
from ..systems.trades import TradeProposal


@dataclass
class WorldState:
    actors: dict[str, Actor]
    cities: dict[str, CityState]
    companies: dict[str, Company] = field(default_factory=dict)
    offers: dict[int, Offer] = field(default_factory=dict)
    gear: dict[int, GearItem] = field(default_factory=dict)
    minute: int = 0
    seed: int = 42
    next_gear_id: int = 1
    next_offer_id: int = 1
    crown_gold: int = 0
    initial_gold: int = 0
    events: list[WorldEvent] = field(default_factory=list)
    command_receipts: dict[str, tuple] = field(default_factory=dict)
    duels: dict[str, DuelState] = field(default_factory=dict)
    last_duels: dict[str, dict] = field(default_factory=dict)
    church_healed_day: dict[str, int] = field(default_factory=dict)
    horses: dict[str, list[str]] = field(default_factory=dict)
    riding_xp: dict[str, int] = field(default_factory=dict)
    last_race_minute: dict[str, int] = field(default_factory=dict)
    race_results: dict[str, dict] = field(default_factory=dict)
    active_racehorses: dict[str, str] = field(default_factory=dict)
    pending_races: dict[str, dict] = field(default_factory=dict)
    race_history: dict[tuple[str, int], dict] = field(default_factory=dict)
    archery: dict[str, dict] = field(default_factory=dict)
    archery_matches: dict[int, dict] = field(default_factory=dict)
    archery_match_results: dict[str, dict] = field(default_factory=dict)
    horse_training: dict[tuple[str, str], dict[str, int]] = field(default_factory=dict)
    horse_xp: dict[tuple[str, str], int] = field(default_factory=dict)
    # Client -> (company, breed, agreed price, requested minute).
    stable_orders: dict[str, tuple[str, str, int, int]] = field(default_factory=dict)
    stable_last_training: dict[str, int] = field(default_factory=dict)
    gauntlets: dict[str, dict] = field(default_factory=dict)
    gauntlet_cooldowns: dict[str, int] = field(default_factory=dict)
    gauntlet_results: dict[str, dict] = field(default_factory=dict)
    gauntlet_best_results: dict[str, dict] = field(default_factory=dict)
    guilds: dict[str, Guild] = field(default_factory=dict)
    next_guild_id: int = 1
    wars: dict[str, WarRecord] = field(default_factory=dict)
    merit_claims: dict[str, set[str]] = field(default_factory=dict)
    merit_balance: dict[str, int] = field(default_factory=dict)
    merit_upgrades: dict[str, set[str]] = field(default_factory=dict)
    active_courses: dict[str, CourseEnrollment] = field(default_factory=dict)
    chosen_courses: dict[str, dict[str, set[int]]] = field(default_factory=dict)
    gear_wear: dict[int, int] = field(default_factory=dict)
    chat_messages: list[ChatMessage] = field(default_factory=list)
    next_chat_id: int = 1
    chat_rooms: dict[str, ChatRoom] = field(default_factory=dict)
    next_chat_room_id: int = 1
    trades: dict[int, TradeProposal] = field(default_factory=dict)
    next_trade_id: int = 1
    # Per-hex replenishing physical stock; (tile index, good) -> (remaining, day).
    wilderness_stock: dict[tuple[int, str], tuple[int, int]] = field(default_factory=dict)
    # One immutable decision per site per actor; no refresh/retry rerolls.
    bounties: dict[str, tuple[str, str, int, int]] = field(default_factory=dict)
    pve_cooldowns: dict[tuple[str, str], int] = field(default_factory=dict)
    dungeon_runs: dict[tuple[str, str], dict] = field(default_factory=dict)
    site_attempts: dict[str, dict[str, tuple[str, bool, str, int, int]]] = field(default_factory=dict)
    tavern_last_room: dict[str, int] = field(default_factory=dict)
    tavern_room_until: dict[str, int] = field(default_factory=dict)
    tavern_mead: dict[str, tuple[int, int]] = field(default_factory=dict)
    active_contracts: dict[str, tuple[str, str, int, int]] = field(default_factory=dict)
    contract_last_started: dict[str, dict[str, int]] = field(default_factory=dict)
    contract_escrow_gold: int = 0
    caravan_escorts: dict[str, EscortContract] = field(default_factory=dict)

    # Temporary authoritative outcomes of ambushes involving player contracts:
    # trip id -> (scheduled arrival, surviving NPC guards, convoy survived).
    caravan_raid_results: dict[str, tuple[int, int, bool]] = field(default_factory=dict)
    caravan_raid_orders: dict[str, CaravanRaidOrder] = field(default_factory=dict)
    # Result: scheduled voyage end, battle minute, remaining guards, survived.
    caravan_player_raid_results: dict[str, tuple[int, int, int, bool]] = field(default_factory=dict)
    # Side history prevents switching sides within one consignment.
    caravan_sides: dict[str, tuple[int, dict[str, str]]] = field(default_factory=dict)
    caravan_raid_cooldowns: dict[str, int] = field(default_factory=dict)
    caravan_pvp_pairs: dict[tuple[str, str], int] = field(default_factory=dict)
    caravan_battles: dict[str, dict] = field(default_factory=dict)
    # Stable consignment ID -> pause start, end, original arrival.
    caravan_delays: dict[str, tuple[int, int, int]] = field(default_factory=dict)
    combat_attributes_v2: bool = False
    stories: dict[str, dict] = field(default_factory=dict)
    daily_missions: dict[str, dict] = field(default_factory=dict)
