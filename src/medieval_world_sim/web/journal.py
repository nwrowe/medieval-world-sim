"""Single current-format SQLite journal and deterministic world recovery.

Old development databases are rejected, not silently migrated. Checkpoints,
durable receipts and the asset ledger remain authoritative for safe restarts.
"""
from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
import json
import secrets
import time

from ..core.commands import MULTIPLAYER_ACTIONS
from ..catalog import GEOGRAPHY_FINGERPRINT
from ..content.catalog import PREVIOUS_GEOGRAPHY_FINGERPRINTS
from .session import ADVANCE_LIMIT
from .spawn import START_LOCATIONS, START_VILLAGE
from ..content.tutorial import TUTORIAL_VERSIONS
from . import ledger, checkpoint, npc_runtime

if TYPE_CHECKING:
    from .multiplayer import MultiplayerGame


# The same command allowlist applies to writes and current-format replay.
MULTI_ACTIONS = MULTIPLAYER_ACTIONS
BASELINE_REVISION = b"2"


def create_schema(game: MultiplayerGame) -> None:
    # Refuse pre-baseline databases before making changes to their schema.
    existing = game.db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='world_journal'"
    ).fetchone()
    if existing:
        meta = game.db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='world_meta'"
        ).fetchone()
        revision = (game.db.execute(
            "SELECT value FROM world_meta WHERE name='baseline_revision'").fetchone()
                    if meta else None)
        if revision is None or revision[0] != BASELINE_REVISION:
            raise ValueError("This multiplayer database uses an older game schema. "
                             "Start a fresh world with a new --multiplayer-db path")
    game.db.executescript("""
        CREATE TABLE IF NOT EXISTS registration_invites(
            digest BLOB PRIMARY KEY,
            expires INTEGER NOT NULL,
            redeemed_by TEXT UNIQUE REFERENCES accounts(actor_id)
        );
        CREATE TABLE IF NOT EXISTS accounts(
            actor_id TEXT PRIMARY KEY,
            username TEXT NOT NULL UNIQUE COLLATE NOCASE,
            display_name TEXT NOT NULL UNIQUE COLLATE NOCASE,
            salt BLOB NOT NULL,
            password_hash BLOB NOT NULL,
            created_at INTEGER NOT NULL,
            birth_minute INTEGER NOT NULL DEFAULT 0 CHECK(birth_minute >= 0),
            failed_logins INTEGER NOT NULL DEFAULT 0,
            blocked_until INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS world_meta(
            name TEXT PRIMARY KEY,
            value BLOB NOT NULL
        );
        CREATE TABLE IF NOT EXISTS sessions(
            digest BLOB PRIMARY KEY,
            actor_id TEXT NOT NULL REFERENCES accounts(actor_id),
            csrf TEXT NOT NULL,
            expires INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS session_expiration ON sessions(expires);
        CREATE TABLE IF NOT EXISTS world_journal(
            seq INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL CHECK(kind IN ('join','action','advance')),
            actor_id TEXT NOT NULL REFERENCES accounts(actor_id),
            action TEXT,
            payload TEXT NOT NULL,
            request_id TEXT,
            result_json TEXT,
            recorded_at TEXT,
            flee_success INTEGER CHECK(flee_success IN (0,1)),
            server_clock INTEGER CHECK(server_clock IN (0,1)),
            UNIQUE(actor_id, request_id)
        );
    """)
    # Add the player-birth clock to active fresh-format realms without
    # changing deterministic world checkpoints or discarding accounts.
    if "birth_minute" not in {
            row[1] for row in game.db.execute("PRAGMA table_info(accounts)")}:
        game.db.execute(
            "ALTER TABLE accounts ADD COLUMN birth_minute INTEGER NOT NULL DEFAULT 0")
    game.db.execute(
        "INSERT OR IGNORE INTO world_meta(name,value) VALUES('baseline_revision',?)",
        (BASELINE_REVISION,))
    # Worlds are intentionally fresh. Never replay an account journal against
    # a silently changed terrain/road/resource snapshot: that can invalidate
    # positions, inventories and player discoveries.
    current = GEOGRAPHY_FINGERPRINT.encode("ascii")
    recorded = game.db.execute(
        "SELECT value FROM world_meta WHERE name='realm_fingerprint'").fetchone()
    if recorded is not None:
        if recorded[0] != current:
            if recorded[0] not in tuple(f.encode("ascii") for f in PREVIOUS_GEOGRAPHY_FINGERPRINTS):
                raise ValueError("Realm geography changed; start a fresh database "
                                 "or explicitly migrate the authoritative world")
            game.db.execute("UPDATE world_meta SET value=? WHERE name='realm_fingerprint'", (current,))
    else:
        active = game.db.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
        journaled = game.db.execute("SELECT COUNT(*) FROM world_journal").fetchone()[0]
        if active or journaled:
            raise ValueError("Existing multiplayer data predates the new geography. "
                             "Use a new database file for the fresh realm.")
        game.db.execute(
            "INSERT INTO world_meta(name,value) VALUES('realm_fingerprint', ?)",
            (current,))
    # A replayed travel command must use the same duration scaling that was
    # active when it committed; otherwise journeys and exploration diverge.
    speed = b"seconds" if game.dev_travel_seconds else b"normal"
    saved_speed = game.db.execute(
        "SELECT value FROM world_meta WHERE name='travel_clock_mode'").fetchone()
    if saved_speed is not None and saved_speed[0] != speed:
        raise ValueError("Travel clock mode changed for this saved realm. "
                         "Use a separate database for --dev-seconds-travel.")
    if saved_speed is None:
        game.db.execute(
            "INSERT INTO world_meta(name,value) VALUES('travel_clock_mode', ?)",
            (speed,))
    rules = game.db.execute(
        "SELECT value FROM world_meta WHERE name='travel_rules'").fetchone()
    if rules is None:
        if game.db.execute("SELECT COUNT(*) FROM world_journal").fetchone()[0]:
            raise ValueError("Travel rules changed; use a new database file. "
                             "The old realm is preserved for explicit migration.")
        game.db.execute("INSERT INTO world_meta(name,value) VALUES('travel_rules', ?)",
                        (b"known-terrain-v1",))
    elif rules[0] != b"known-terrain-v1":
        raise ValueError("Unsupported travel rules; use a fresh realm")
    # Historical commands predate NPC ambushes. Persist the exact old realm
    # minute on upgrade; replay must not retroactively alter those contracts.
    if game.db.execute("SELECT 1 FROM world_meta WHERE name='caravan_raid_epoch'").fetchone() is None:
        epoch = sum(json.loads(row[0])["minutes"] for row in game.db.execute(
            "SELECT payload FROM world_journal WHERE kind='advance'"))
        game.db.execute("INSERT INTO world_meta(name,value) VALUES('caravan_raid_epoch',?)",
                        (str(epoch).encode(),))
    # Preserve old combat costs and exact event payloads during historical replay.
    if game.db.execute("SELECT 1 FROM world_meta WHERE name='caravan_defense_epoch'").fetchone() is None:
        epoch = sum(json.loads(row[0])["minutes"] for row in game.db.execute(
            "SELECT payload FROM world_journal WHERE kind='advance'"))
        game.db.execute("INSERT INTO world_meta(name,value) VALUES('caravan_defense_epoch',?)",
                        (str(epoch).encode(),))
    # The last pre-upgrade sequence identifies historical stake rules even
    # when multiple commitments happen during the same world minute.
    if game.db.execute("SELECT 1 FROM world_meta WHERE name='caravan_free_raids_after'").fetchone() is None:
        cutoff = game.db.execute("SELECT COALESCE(MAX(seq),0) FROM world_journal").fetchone()[0]
        game.db.execute("INSERT INTO world_meta(name,value) VALUES('caravan_free_raids_after',?)",
                        (str(cutoff).encode(),))
    if game.db.execute("SELECT 1 FROM world_meta WHERE name='caravan_interactive_after'").fetchone() is None:
        cutoff = game.db.execute("SELECT COALESCE(MAX(seq),0) FROM world_journal").fetchone()[0]
        game.db.execute("INSERT INTO world_meta(name,value) VALUES('caravan_interactive_after',?)",
                        (str(cutoff).encode(),))
    if game.db.execute("SELECT 1 FROM world_meta WHERE name='caravan_group_rounds_after'").fetchone() is None:
        cutoff = game.db.execute("SELECT COALESCE(MAX(seq),0) FROM world_journal").fetchone()[0]
        game.db.execute("INSERT INTO world_meta(name,value) VALUES('caravan_group_rounds_after',?)", (str(cutoff).encode(),))
    if game.db.execute("SELECT 1 FROM world_meta WHERE name='combat_rules_after'").fetchone() is None:
        cutoff = game.db.execute("SELECT COALESCE(MAX(seq),0) FROM world_journal").fetchone()[0]
        game.db.execute("INSERT INTO world_meta(name,value) VALUES('combat_rules_after',?)",
                        (str(cutoff).encode(),))
    if game.db.execute("SELECT 1 FROM world_meta WHERE name='combat_limits_after'").fetchone() is None:
        cutoff = game.db.execute("SELECT COALESCE(MAX(seq),0) FROM world_journal").fetchone()[0]
        game.db.execute("INSERT INTO world_meta(name,value) VALUES('combat_limits_after',?)",
                        (str(cutoff).encode(),))
    if game.db.execute("SELECT 1 FROM world_meta WHERE name='caravan_escort_rules_after'").fetchone() is None:
        cutoff = game.db.execute("SELECT COALESCE(MAX(seq),0) FROM world_journal").fetchone()[0]
        game.db.execute("INSERT INTO world_meta(name,value) VALUES('caravan_escort_rules_after',?)", (str(cutoff).encode(),))
    if game.db.execute("SELECT 1 FROM world_meta WHERE name='combat_attributes_after'").fetchone() is None:
        cutoff = game.db.execute("SELECT COALESCE(MAX(seq),0) FROM world_journal").fetchone()[0]
        game.db.execute("INSERT INTO world_meta(name,value) VALUES('combat_attributes_after',?)", (str(cutoff).encode(),))
    if game.db.execute("SELECT 1 FROM world_meta WHERE name='scaled_training_after'").fetchone() is None:
        cutoff = game.db.execute("SELECT COALESCE(MAX(seq),0) FROM world_journal").fetchone()[0]
        game.db.execute("INSERT INTO world_meta(name,value) VALUES('scaled_training_after',?)", (str(cutoff).encode(),))
    if game.db.execute("SELECT 1 FROM world_meta WHERE name='training_060_after'").fetchone() is None:
        cutoff = game.db.execute("SELECT COALESCE(MAX(seq),0) FROM world_journal").fetchone()[0]
        game.db.execute("INSERT INTO world_meta(name,value) VALUES('training_060_after',?)", (str(cutoff).encode(),))
    if game.db.execute("SELECT 1 FROM world_meta WHERE name='tutorial_gathering_after'").fetchone() is None:
        cutoff = game.db.execute("SELECT COALESCE(MAX(seq),0) FROM world_journal").fetchone()[0]
        game.db.execute("INSERT INTO world_meta(name,value) VALUES('tutorial_gathering_after',?)", (str(cutoff).encode(),))
    if game.db.execute("SELECT 1 FROM world_meta WHERE name='daily_mission_queue_after'").fetchone() is None:
        cutoff = game.db.execute("SELECT COALESCE(MAX(seq),0) FROM world_journal").fetchone()[0]
        game.db.execute("INSERT INTO world_meta(name,value) VALUES('daily_mission_queue_after',?)", (str(cutoff).encode(),))
    if game.db.execute("SELECT 1 FROM world_meta WHERE name='arena_daily_after'").fetchone() is None:
        cutoff = game.db.execute("SELECT COALESCE(MAX(seq),0) FROM world_journal").fetchone()[0]
        game.db.execute("INSERT INTO world_meta(name,value) VALUES('arena_daily_after',?)", (str(cutoff).encode(),))
    if game.db.execute("SELECT 1 FROM world_meta WHERE name='combat_entry_stamina_after'").fetchone() is None:
        cutoff = game.db.execute("SELECT COALESCE(MAX(seq),0) FROM world_journal").fetchone()[0]
        game.db.execute("INSERT INTO world_meta(name,value) VALUES('combat_entry_stamina_after',?)", (str(cutoff).encode(),))
    if game.db.execute("SELECT 1 FROM world_meta WHERE name='magic_stamina_after'").fetchone() is None:
        cutoff = game.db.execute("SELECT COALESCE(MAX(seq),0) FROM world_journal").fetchone()[0]
        game.db.execute("INSERT INTO world_meta(name,value) VALUES('magic_stamina_after',?)", (str(cutoff).encode(),))
    if game.db.execute("SELECT 1 FROM world_meta WHERE name='arena_racing_v2_after'").fetchone() is None:
        cutoff = game.db.execute("SELECT COALESCE(MAX(seq),0) FROM world_journal").fetchone()[0]
        game.db.execute("INSERT INTO world_meta(name,value) VALUES('arena_racing_v2_after',?)", (str(cutoff).encode(),))
    if game.db.execute("SELECT 1 FROM world_meta WHERE name='arena_long_races_after'").fetchone() is None:
        cutoff = game.db.execute("SELECT COALESCE(MAX(seq),0) FROM world_journal").fetchone()[0]
        game.db.execute("INSERT INTO world_meta(name,value) VALUES('arena_long_races_after',?)", (str(cutoff).encode(),))
    if game.db.execute("SELECT 1 FROM world_meta WHERE name='location_rules_after'").fetchone() is None:
        cutoff = game.db.execute("SELECT COALESCE(MAX(seq),0) FROM world_journal").fetchone()[0]
        game.db.execute("INSERT INTO world_meta(name,value) VALUES('location_rules_after',?)", (str(cutoff).encode(),))
    if game.db.execute("SELECT 1 FROM world_meta WHERE name='item_finds_after'").fetchone() is None:
        cutoff = game.db.execute("SELECT COALESCE(MAX(seq),0) FROM world_journal").fetchone()[0]
        game.db.execute("INSERT INTO world_meta(name,value) VALUES('item_finds_after',?)", (str(cutoff).encode(),))
    if game.db.execute("SELECT 1 FROM world_meta WHERE name='equipment_rules_after'").fetchone() is None:
        cutoff = game.db.execute("SELECT COALESCE(MAX(seq),0) FROM world_journal").fetchone()[0]
        game.db.execute("INSERT INTO world_meta(name,value) VALUES('equipment_rules_after',?)", (str(cutoff).encode(),))
    if game.db.execute("SELECT 1 FROM world_meta WHERE name='career_rules_after'").fetchone() is None:
        cutoff = game.db.execute("SELECT COALESCE(MAX(seq),0) FROM world_journal").fetchone()[0]
        game.db.execute("INSERT INTO world_meta(name,value) VALUES('career_rules_after',?)", (str(cutoff).encode(),))
    if game.db.execute("SELECT 1 FROM world_meta WHERE name='property_rules_after'").fetchone() is None:
        cutoff = game.db.execute("SELECT COALESCE(MAX(seq),0) FROM world_journal").fetchone()[0]
        game.db.execute("INSERT INTO world_meta(name,value) VALUES('property_rules_after',?)", (str(cutoff).encode(),))
    # RNG secrets are never returned to clients or committed to source.
    game.db.execute(
        "INSERT OR IGNORE INTO world_meta(name,value) VALUES('rng_key', ?)",
        (secrets.token_bytes(32),))
    game.db.execute(
        "CREATE INDEX IF NOT EXISTS journal_account_timestamp "
        "ON world_journal(actor_id,recorded_at)")
    game.db.execute(
        "CREATE INDEX IF NOT EXISTS journal_timestamp "
        "ON world_journal(recorded_at)")
    # A compact partial index avoids scanning thousands of automatic clock
    # rows whenever checking the lifetime player-command quota.
    game.db.execute(
        "CREATE INDEX IF NOT EXISTS journal_player_command_budget "
        "ON world_journal(seq) WHERE COALESCE(server_clock,0)=0")
    game.db.execute(
        "CREATE INDEX IF NOT EXISTS journal_player_account_day "
        "ON world_journal(actor_id, recorded_at) "
        "WHERE COALESCE(server_clock,0)=0 AND kind IN ('action','advance')")
    game.db.execute(
        "CREATE INDEX IF NOT EXISTS journal_player_world_day "
        "ON world_journal(recorded_at) "
        "WHERE COALESCE(server_clock,0)=0 AND kind IN ('action','advance')")
    game.db.execute(
        "CREATE INDEX IF NOT EXISTS journal_chat_account_day "
        "ON world_journal(actor_id, recorded_at) WHERE action='send_chat'")
    game._rng_key = game.db.execute(
        "SELECT value FROM world_meta WHERE name='rng_key'").fetchone()[0]
    game.db.execute(
        "INSERT OR IGNORE INTO world_meta(name,value) VALUES('clock_anchor', ?)",
        (str(int(time.time())).encode(),))
    game._clock_anchor = int(game.db.execute(
        "SELECT value FROM world_meta WHERE name='clock_anchor'").fetchone()[0])
    ledger.create_schema(game)
    checkpoint.create_schema(game)
    npc_runtime.create_schema(game)


def load_world(game: MultiplayerGame) -> None:
    game.world = game._seed_world()
    game.world.caravans.raid_key = game._rng_key
    game.world.dungeons.loot_key = game._rng_key
    game.world.caravans.raid_epoch = int(game.db.execute(
        "SELECT value FROM world_meta WHERE name='caravan_raid_epoch'").fetchone()[0])
    game.world.caravans.defense_epoch = int(game.db.execute(
        "SELECT value FROM world_meta WHERE name='caravan_defense_epoch'").fetchone()[0])
    stake_cutoff = int(game.db.execute(
        "SELECT value FROM world_meta WHERE name='caravan_free_raids_after'").fetchone()[0])
    interactive_cutoff = int(game.db.execute("SELECT value FROM world_meta WHERE name='caravan_interactive_after'").fetchone()[0])
    group_cutoff = int(game.db.execute("SELECT value FROM world_meta WHERE name='caravan_group_rounds_after'").fetchone()[0])
    combat_cutoff = int(game.db.execute("SELECT value FROM world_meta WHERE name='combat_rules_after'").fetchone()[0])
    limits_cutoff = int(game.db.execute("SELECT value FROM world_meta WHERE name='combat_limits_after'").fetchone()[0])
    escort_cutoff = int(game.db.execute("SELECT value FROM world_meta WHERE name='caravan_escort_rules_after'").fetchone()[0])
    from ..content.combat_attributes import activate_attributes, TRAINING_EXPONENT, PREVIOUS_TRAINING_EXPONENT
    attributes_cutoff = int(game.db.execute("SELECT value FROM world_meta WHERE name='combat_attributes_after'").fetchone()[0])
    training_cutoff = int(game.db.execute("SELECT value FROM world_meta WHERE name='scaled_training_after'").fetchone()[0])
    curve_cutoff = int(game.db.execute("SELECT value FROM world_meta WHERE name='training_060_after'").fetchone()[0])
    stamina_cutoff = int(game.db.execute("SELECT value FROM world_meta WHERE name='combat_entry_stamina_after'").fetchone()[0])
    magic_stamina_cutoff = int(game.db.execute("SELECT value FROM world_meta WHERE name='magic_stamina_after'").fetchone()[0])
    racing_cutoff = int(game.db.execute("SELECT value FROM world_meta WHERE name='arena_racing_v2_after'").fetchone()[0])
    long_race_cutoff = int(game.db.execute("SELECT value FROM world_meta WHERE name='arena_long_races_after'").fetchone()[0])
    arena_cutoff = int(game.db.execute("SELECT value FROM world_meta WHERE name='arena_daily_after'").fetchone()[0])
    mission_cutoff = int(game.db.execute("SELECT value FROM world_meta WHERE name='daily_mission_queue_after'").fetchone()[0])
    gathering_cutoff = int(game.db.execute("SELECT value FROM world_meta WHERE name='tutorial_gathering_after'").fetchone()[0])
    game.names = {}
    game.event_times = {}
    # A checkpoint restores the owned world and account projection; replay
    # only rows committed after that exact journal sequence.
    location_cutoff = int(game.db.execute("SELECT value FROM world_meta WHERE name='location_rules_after'").fetchone()[0])
    item_cutoff = int(game.db.execute("SELECT value FROM world_meta WHERE name='item_finds_after'").fetchone()[0])
    gear_cutoff = int(game.db.execute("SELECT value FROM world_meta WHERE name='equipment_rules_after'").fetchone()[0])
    career_cutoff = int(game.db.execute("SELECT value FROM world_meta WHERE name='career_rules_after'").fetchone()[0])
    property_cutoff = int(game.db.execute("SELECT value FROM world_meta WHERE name='property_rules_after'").fetchone()[0])
    restored_seq = checkpoint.restore_latest(game)
    tutorial = game.world.story_system.tutorial
    tutorial.legacy_gathering = restored_seq <= gathering_cutoff
    game.world.daily_missions.legacy_rules = True
    registered = set(game.names)
    rows = game.db.execute(
        "SELECT seq, kind, actor_id, action, payload, request_id, recorded_at, "
        "flee_success, server_clock "
        "FROM world_journal WHERE seq>? ORDER BY seq", (restored_seq,)).fetchall()
    for (seq, kind, actor_id, action, payload, request_id, recorded_at,
         flee_success, server_clock) in rows:
        if seq > attributes_cutoff:
            activate_attributes(game.world)
        game.world.wilderness.legacy_rules = seq <= location_cutoff
        game.world.wilderness.legacy_item_finds = seq <= item_cutoff
        game.world.combat.legacy_equipment_rules = seq <= gear_cutoff
        game.world.companies_system.legacy_career_rules = seq <= career_cutoff
        game.world.housing_system.legacy_property_rules = seq <= property_cutoff
        game.world.encounters.legacy_rules = seq <= location_cutoff
        game.world.combat.legacy_swing_stamina = seq <= stamina_cutoff
        game.world.magic_system.legacy_mana_practice = seq <= magic_stamina_cutoff
        game.world.track_system.legacy_rules = seq <= racing_cutoff
        game.world.track_system.legacy_scheduled_distance = seq <= long_race_cutoff
        game.world.city_contracts.legacy_rules = seq <= racing_cutoff
        game.world.arena_system.legacy_rules = seq <= arena_cutoff
        if seq > gathering_cutoff and tutorial.legacy_gathering:
            tutorial.activate_gathering()
        if seq > mission_cutoff and game.world.daily_missions.legacy_rules:
            game.world.daily_missions.activate()
        game.world.legacy_combat_training = seq <= training_cutoff
        game.world.training_exponent = PREVIOUS_TRAINING_EXPONENT if seq <= curve_cutoff else TRAINING_EXPONENT
        game.world.caravans.legacy_raid_stakes = seq <= stake_cutoff
        game.world.caravans.legacy_auto_raids = seq <= interactive_cutoff
        game.world.caravans.legacy_group_rounds = seq <= group_cutoff
        game.world.caravans.use_legacy_battle_rules(seq <= combat_cutoff)
        game.world.combat.legacy_combat_limits = seq <= limits_cutoff
        game.world.caravans.legacy_escort_rules = seq <= escort_cutoff
        game.world.combat.command_time = (round(datetime.fromisoformat(recorded_at).timestamp()*1000)
                                           if recorded_at else None)
        params = json.loads(payload)
        prior_events = len(game.world.events)
        if kind == "join":
            if actor_id in registered:
                raise ValueError("Repeated registered actor")
            account = game.db.execute(
                "SELECT display_name FROM accounts WHERE actor_id=?",
                (actor_id,)).fetchone()
            if account is None:
                raise ValueError("Registered actor has no account")
            city = params.get("city")
            if city not in START_LOCATIONS:
                raise ValueError("Invalid registered starting city")
            if set(params) not in ({"city", "lineage"}, {"city", "lineage", "story"}, {"city", "lineage", "story", "story_version"}) or ("story" in params and params["story"] is not True):
                raise ValueError("Unsupported registration journal format")
            version = params.get("story_version")
            if "story_version" in params and (version not in TUTORIAL_VERSIONS or city != START_VILLAGE):
                raise ValueError("Invalid tutorial registration version")
            game._join_actor(actor_id, city, params["lineage"], story=params.get("story", False), story_version=version)
            game.names[actor_id] = account[0]
            registered.add(actor_id)
        elif actor_id not in registered:
            raise ValueError("Journal command before account registration")
        elif kind == "action":
            if action not in MULTI_ACTIONS and action not in ("race_horse","arena_race") and not (seq <= racing_cutoff and action in ("complete_city_contract","start_city_contract","train_horse")) and not (
                    action == "grant_test_armor" and request_id == "__operator__:armor-test-v1"):
                raise ValueError("Forbidden journal command")
            if action == "flee_duel":
                if flee_success not in (0, 1):
                    raise ValueError("Missing saved flee coin flip")
                game.world._flee_success = bool(flee_success)
            elif flee_success is not None:
                raise ValueError("Unexpected saved flee roll")
            game.world._private_rng_key = (
                game._rng_key if action in ("practice_magic", "race_horse", "arena_race", "start_race", "shoot_archery", "shoot_archery_match", "investigate_site") else None)
            game.world.wilderness.replaying = True
            try:
                game.world.execute(actor_id, action, params, game._engine_id(
                    actor_id, request_id))
            finally:
                game.world._flee_success = None
                game.world._private_rng_key = None
                game.world.wilderness.replaying = False
        elif kind == "advance":
            minutes = params.get("minutes")
            if params == {"minutes": 0, "combat_only": True} and server_clock == 1 and seq > limits_cutoff:
                if game.world.combat.command_time is None:
                    raise ValueError("Missing combat clock timestamp")
                game.world.combat.resolve_clock(game.world.combat.command_time)
            else:
                if (type(minutes) is not int or not 1 <= minutes <= ADVANCE_LIMIT
                        or server_clock not in (None, 0, 1)):
                    raise ValueError("Invalid journal time advancement")
                game.world.advance(minutes)
                npc_runtime.replay(game, seq)
        else:
            raise ValueError("Invalid journal kind")
        if recorded_at is not None:
            try:
                stamp = datetime.fromisoformat(recorded_at)
                if stamp.tzinfo is None:
                    raise ValueError("Timezone required")
            except (TypeError, ValueError) as exc:
                raise ValueError("Invalid saved action timestamp") from exc
            for event in game.world.events[prior_events:]:
                game.event_times[event.event_id] = recorded_at
    activate_attributes(game.world)
    game.world.wilderness.legacy_rules = False
    game.world.wilderness.legacy_item_finds = False
    game.world.combat.legacy_equipment_rules = False
    game.world.companies_system.legacy_career_rules = False
    game.world.housing_system.legacy_property_rules = False
    game.world.encounters.legacy_rules = False
    game.world.combat.legacy_swing_stamina = False
    game.world.magic_system.legacy_mana_practice = False
    game.world.track_system.legacy_rules = False
    game.world.track_system.legacy_scheduled_distance = False
    game.world.city_contracts.legacy_rules = False
    game.world.arena_system.legacy_rules = False
    if tutorial.legacy_gathering:
        tutorial.activate_gathering()
    if game.world.daily_missions.legacy_rules:
        game.world.daily_missions.activate()
    game.world.legacy_combat_training = False
    game.world.training_exponent = TRAINING_EXPONENT
    game.world.caravans.legacy_raid_stakes = False
    game.world.caravans.legacy_auto_raids = False
    game.world.caravans.legacy_group_rounds = False
    game.world.caravans.use_legacy_battle_rules(False)
    game.world.combat.legacy_combat_limits = False
    game.world.caravans.legacy_escort_rules = False
    game.world.combat.command_time = None
    game.world.assert_invariants()
    if game.db.execute("SELECT COUNT(*) FROM accounts").fetchone()[0] != len(registered):
        raise ValueError("Account and world registration journal differ")
    # The stream revision must remain stable after restart, as game
    # snapshots and browser reconnects use it to reject stale updates.
    count = game.db.execute("SELECT COUNT(*) FROM world_journal").fetchone()[0]
    game._journal_count = count
    game._revision = count
    ledger.initialize_or_verify(game)

