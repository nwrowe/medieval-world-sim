"""Authenticated social view and ephemeral presence projections.

All social payloads are derived per requested actor. Never return another
account's unoffered gear, private inventory, gold or internal identifiers.
The owning MultiplayerGame holds the lock and mutable presence dictionaries;
this module only applies scoped social policies and projection formatting.
"""
from __future__ import annotations
from ..content.combat_attributes import ATTRIBUTES, training_location

import time
from typing import TYPE_CHECKING

from ..systems.cooldowns import remaining
from ..core.exploration import player_map_marker
from .projection import activity_projection, last_duel_projection
from .economy_projection import incoming_job_offers

MAX_ACTIVITY_CACHE = 32


def cached_activity(game: MultiplayerGame, actor_id: str) -> dict:
    """Return an actor's scoped Chronicle, roster and duel at journal revision.

    Only committed world changes invalidate the data. Ephemeral presence
    changes use a copy-on-projection overlay rather than rebuilding Chronicle
    history or mutating entries other clients might later receive.

    Call only while holding MultiplayerGame's shared lock.
    """
    cached = game._live_activity_cache.get(actor_id)
    if cached is None or cached[0] != game._journal_count:
        caravan_notices = []
        events, duel, users = activity_projection(
            game.world, actor_id, game.names[actor_id], game.npc_names,
            game.names, game.event_times, True, caravan_notices)
        fresh = {
            "events": events, "caravan_notices": caravan_notices, "duel": duel,
            "last_duel": last_duel_projection(game.world, actor_id, {**game.npc_names, **game.names}),
            "users": users,
        }
        game._live_activity_cache[actor_id] = (game._journal_count, fresh)
        if len(game._live_activity_cache) > MAX_ACTIVITY_CACHE:
            game._live_activity_cache.pop(next(iter(game._live_activity_cache)))
        return fresh
    return cached[1]


if TYPE_CHECKING:
    from .multiplayer import MultiplayerGame


def presence_state(game: MultiplayerGame, actor_id: str, now: float) -> str:
    entry = game._presence.get(actor_id)
    if entry is None or now - entry[0] >= 90:
        return "offline"
    return "active" if entry[1] else "away"

def refresh_presence(game: MultiplayerGame) -> None:
    now = time.monotonic()
    changed = False
    for actor_id in game.names:
        current = game._presence_state(actor_id, now)
        if game._presence_status.get(actor_id, "offline") != current:
            game._presence_status[actor_id] = current
            changed = True
    if changed:
        game._revision += 1
        game._activity_changed.notify_all()

def annotate_presence(game: MultiplayerGame, projection: dict) -> None:
    game._refresh_presence()
    for user in projection["users"]:
        if user["kind"] == "human":
            user["presence"] = game._presence_status.get(user["id"], "offline")

def chat_projection(game, actor_id, chat=None):
    if chat is None:
        chat = game.world.chat_system.view(actor_id)
    for channel in chat["channels"]:
        if channel["kind"] == "direct":
            channel["label"] = game.names.get(channel["target"], "Player")
    for message in chat["messages"]:
        message["sender_name"] = game.names.get(
            message["sender"], message["sender"])
    return chat


def account_social(game: MultiplayerGame, actor_id: str, projection: dict) -> tuple[dict, list]:
    """Only the social additions missing from a full world snapshot."""
    game._annotate_presence(projection)
    chat = chat_projection(game, actor_id, projection.get("chat"))
    trades = game.world.trades_system.list_for(actor_id)
    for proposal in trades:
        proposal["maker_name"] = game.names.get(proposal["maker"], "Player")
        proposal["recipient_name"] = game.names.get(proposal["recipient"], "Player")
        for side in ("offer", "request"):
            # Offered equipment is visible to the recipient; requested
            # equipment details belong only to the requested owner.
            # A maker must not probe other people's gear by guessing IDs.
            can_inspect = side == "offer" or actor_id == proposal["recipient"]
            proposal[side + "_gear"] = [
                {"id": gid, "kind": game.world.gear[gid].kind,
                 "quality": game.world.gear[gid].quality,
                 "durability": game.world.gear[gid].durability}
                for gid in proposal[side]["gear_ids"]
                if can_inspect and gid in game.world.gear
            ]
    return chat, trades


def social_view(game: MultiplayerGame, actor_id: str,
                projection: dict | None = None) -> dict:
    """Account-scoped streaming data; never broadcast raw world state."""
    if projection is None:
        activity = cached_activity(game, actor_id)
        actor_state = game.world.actors[actor_id]
        now = game.world.minute
        projection = {
            "users": [dict(user) for user in activity["users"]],
            "events": list(activity["events"]),
            "caravan_notices": activity["caravan_notices"],
            "duel": activity["duel"],
            "last_duel": activity["last_duel"],
            "player": {
                "health_next_sim_seconds": (
                    (5 - now % 5) * 60 if actor_state.hp < actor_state.max_hp else None),
                "stamina_next_sim_seconds": (
                    (5 - now % 5) * 60 if actor_state.stamina < actor_state.max_stamina else None),
                "mana_next_sim_seconds": (
                    (10 - now % 10) * 60 if actor_state.magic.mana < actor_state.magic.max_mana
                    else None),
            },
        }
    actor = game.world._actor(actor_id)
    chat, trades = account_social(game, actor_id, projection)
    return {
        "actor_id": actor_id, "revision": game._revision,
        "chat": chat, "trades": trades, "minute": game.world.minute,
        "caravans": (projection["world_map"]["caravans"] if "world_map" in projection
                     else game.world.caravans.visible(actor)),
        "caravan_escort": game.world.caravans.assignment(actor),
        "caravan_raid_order": game.world.caravans.raid_assignment(actor),
        "caravan_departures": (projection["world_map"]["departures"] if "world_map" in projection
                               else game.world.caravans.upcoming(actor)),
        "employment_offers": incoming_job_offers(game.world, actor_id, game.names),
        "active_contract": game.world.city_contracts.active(actor_id),
        "tavern": game.world.tavern_system.view(actor_id),
        "bounties": game.world.encounters.view(actor_id),
        "arena": game.world.arena_system.view(actor_id, game.names),
        "wilderness": game.world.wilderness.view(actor_id),
        "next_world_tick_seconds": game._next_world_tick_seconds(),
        "map_clock": game._map_clock(),
        "player_map_marker": player_map_marker(game.world, actor),
        "users": projection["users"], "events": projection["events"],
        "caravan_notices": projection.get("caravan_notices", []),
        "duel": projection["duel"], "last_duel": projection["last_duel"],
        "course_active": game.world.curriculum_system.view(actor_id)["active"],
        "story": game.world.story_system.view(actor_id),
        "player_status": {
            **{key: getattr(actor.progression, key) for key in ATTRIBUTES},
            "combat_allocated": actor.progression.combat_allocated,
            "combat_training_location": training_location(game.world, actor),
            "effective_combat_stats": {key: round(game.world.combat.effective_attribute(actor, key), 2) for key in ATTRIBUTES},
            "critical_rate": game.world.combat.critical_rate(actor),
            "hp": actor.hp, "max_hp": actor.max_hp,
            "stamina": actor.stamina, "max_stamina": actor.max_stamina,
            "mana": actor.magic.mana, "max_mana": actor.magic.max_mana,
            "gold": actor.gold, "city": actor.city,
            "defeated_until": actor.defeated_until,
            "health_next_sim_seconds": projection["player"]["health_next_sim_seconds"],
            "stamina_next_sim_seconds": projection["player"]["stamina_next_sim_seconds"],
            "mana_next_sim_seconds": projection["player"]["mana_next_sim_seconds"],
            "destination": ("caravan" if actor.destination is not None and ((actor.id in game.world.state.caravan_escorts and game.world.state.caravan_escorts[actor.id].phase != "reserved") or actor.id in game.world.state.caravan_raid_orders) else actor.destination),
            "arrival_minute": actor.arrival_minute,
            "hex_target": list(actor.travel.hex_target) if actor.travel.hex_target is not None else None,
            "cooldowns": {
                name: {"remaining_minutes": remaining(
                    actor, name, game.world.minute), "max_minutes": 1440}
                for name in ("job", "food", "potion")
            },
        },
    }
