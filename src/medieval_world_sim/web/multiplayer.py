"""Single-process, localhost-only multi-account development backend.

Authenticates individual users against SQLite, ties sessions to immutable actor
IDs, and commits a shared-world command journal in the *same* SQLite transaction
as the account operation. This is a development bridge, not an internet-ready
multiplayer host or a substitute for a row-locked production database.
"""
from __future__ import annotations

from copy import deepcopy
from collections import OrderedDict
from dataclasses import asdict, is_dataclass
from datetime import datetime, timezone, timedelta
import hashlib
import json
import logging
import os
from pathlib import Path
import random
import secrets
import sqlite3
import threading
import time

from ..catalog import CITIES, CAPITAL
from ..core.exploration import reveal
from ..core.engine import WorldEngine
from ..core.transactions import history_memo
from ..core.commands import MULTIPLAYER_ACTIONS
from ..core.entities import Actor
from ..errors import ActionError
from ..systems.cooldowns import remaining
from .session import (GameSession, NPC_NAMES, START_CITY, INITIAL_GOLD,
                      ADVANCE_LIMIT, UI_ACTIONS, world_snapshot)
from . import social, accounts, journal, ledger, checkpoint, npc_runtime, state_delta
from .projection import player_projection, magic_projection, combat_projection, activity_projection
from .accounts import (AuthError, Identity, _digest, _password_hash,
                       MAX_ACCOUNTS, INVITE_VALID_SECONDS, MAX_INVITES_PER_BATCH,
                       SESSION_SECONDS, PASSWORD_N, PASSWORD_R, PASSWORD_P,
                       MAX_FAILED_LOGINS, LOGIN_COOLDOWN, MAX_NEW_ACCOUNTS_PER_DAY)

# Deliberately bound player-originated commands; automatic trusted clock
# advances do not consume this budget in a long-running play-test realm.
# Public-server rate limiting and deployment hardening are separate work.
MAX_JOURNAL = 20000
MAX_ACCOUNT_COMMANDS_PER_DAY = 400
MAX_CHAT_COMMANDS_PER_DAY = 100
MAX_GLOBAL_COMMANDS_PER_DAY = 4000
# Real identities, not a shared access code, are necessary but not sufficient
# for public hosting. Keep this entire mode loopback-only.
# Multiplayer exposure is declared per command.
MULTI_ACTIONS = MULTIPLAYER_ACTIONS
# Only explicitly supported commands opt into patches. Combat uses the same
# authoritative full projection composer, with narrow reuse for ongoing duels.
# Quest acceptance can mint equipment, so use the complete projection for quests.
PROJECTION_GROUPS = {
    "unlock_magic": "progression", "practice_magic": "progression",
    "attune_magic": "progression", "train_combat": "progression",
    "send_chat": "chat", "create_chat_room": "chat",
    "quest_dialogue": "quest", "accept_quest": "quest", "interact_quest": "quest",
    **dict.fromkeys(("start_duel", "engage_duel", "duel_turn", "flee_duel",
                     "start_encounter", "fight_dungeon", "claim_dungeon_loot", "start_gauntlet", "continue_gauntlet",
                     "claim_gauntlet", "raid_caravan", "caravan_raid_turn",
                     "abandon_raid", "start_war_practice", "assist_war_attack",
                     "use_field_dressing", "cast_war_restoration"), "combat"),
}
PROGRESSION_FIELDS = ("player", "magic_nodes", "merits", "events", "users", "wilderness",
                      "combat_stamina_cost", "guard_stamina_cost", "magic_stamina_cost", "combat_moves")
MAX_PROJECTION_BASES = 32
# Rough bound on the dominant variable-size cached structure. A fully
# explored map can use the entire tile budget, without retaining 32 copies.
MAX_PROJECTION_TILES = 40_320


def _jsonable(value):
    return asdict(value) if is_dataclass(value) else value


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


class MultiplayerGame:
    def __init__(self, db_path: str | Path, *,
                 require_invites: bool = True,
                 dev_fast_forward: bool = False,
                 dev_travel_seconds: bool = False,
                 dev_live_caravans: bool = False,
                 npc_enabled: bool = False):
        self.require_invites = require_invites
        self.dev_fast_forward = dev_fast_forward
        self.dev_travel_seconds = dev_travel_seconds
        if dev_live_caravans and not (dev_fast_forward and dev_travel_seconds):
            raise ValueError("Live caravan playtesting requires both development clock flags")
        self.dev_live_caravans = dev_live_caravans
        if type(npc_enabled) is not bool:
            raise ValueError("npc_enabled must be a boolean")
        self.npc_enabled = npc_enabled
        self._npc_stop = threading.Event()
        self._npc_thread: threading.Thread | None = None
        self._npc_memories = {}
        self._npc_due = {}
        self._npc_profiles = ()
        self.db_path = Path(db_path).expanduser()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._activity_changed = threading.Condition(self._lock)
        self._revision = 0
        self._projection_epoch = secrets.token_hex(12)
        self._projection_bases = OrderedDict()
        self._journal_count = 0
        self._checkpoint_worker = checkpoint.CheckpointWorker(self)
        # The cache stores strictly actor-scoped activity at a committed
        # journal revision; presence changes are overlaid on fresh row copies.
        # It is non-durable and rebuilt after every process restart.
        self._live_activity_cache = {}
        # Presence is ephemeral: never stored in the replay journal or
        # confused with the game-world clock.
        self._presence = {}
        self._presence_status = {}
        self._event_slots = threading.BoundedSemaphore(20)
        # A single process owns the in-memory simulation. SQLite exclusive
        # locking prevents two processes independently committing stale worlds.
        self.db = sqlite3.connect(str(self.db_path), isolation_level=None,
                                  timeout=2.0, check_same_thread=False)
        try:
            self.db.execute("PRAGMA foreign_keys = ON")
            self.db.execute("PRAGMA locking_mode = EXCLUSIVE")
            self.db.execute("PRAGMA journal_mode = DELETE")
            self.db.execute("PRAGMA synchronous = FULL")
            self._create_schema()
            if os.name != "nt":
                os.chmod(self.db_path, 0o600)
            self._load_world()
            if self.dev_fast_forward:
                # Manual dev sessions do not accrue offline wall time. In the
                # combined seconds mode the trusted clock runs during journeys.
                self._clock_anchor = int(time.time())
                self.db.execute(
                    "UPDATE world_meta SET value=? WHERE name='clock_anchor'",
                    (str(self._clock_anchor).encode(),))
        except Exception:
            self.db.close()
            raise

    def start_npc_loop(self) -> None:
        """Operator-owned clock worker; only the server starts it."""
        if not self.npc_enabled or self.dev_fast_forward:
            return
        with self._lock:
            if self._npc_thread is not None:
                return
            self._npc_stop.clear()
            self._npc_thread = threading.Thread(
                target=self._npc_clock_worker, name="oathmere-npcs", daemon=True)
            self._npc_thread.start()

    def _npc_clock_worker(self) -> None:
        # World time is still strictly the trusted clock, not this thread's
        # wake-up cadence. With no signed-up players the clock stays frozen.
        while not self._npc_stop.wait(15):
            try:
                self._tick_world_clock()
            except Exception:
                # Stop on ledger/journal errors instead of replaying a
                # partially failed operation forever.
                logging.exception("Server NPC clock stopped after an update failure")
                return

    def close(self):
        self._npc_stop.set()
        worker = self._npc_thread
        if worker is not None and worker is not threading.current_thread():
            worker.join(timeout=5)
        self._checkpoint_worker.close()
        with self._lock:
            self.db.close()

    def create_checkpoint(self) -> int | None:
        """Operator-only durable checkpoint; never expose via player HTTP."""
        with self._lock:
            self.world.assert_invariants()
            ledger.verify(self)
            self.db.execute("BEGIN IMMEDIATE")
            try:
                seq = checkpoint.save(self, force=True)
                self.db.execute("COMMIT")
                return seq
            except BaseException:
                self.db.execute("ROLLBACK")
                raise

    def _create_schema(self):
        """Create and migrate the local SQLite journal schema."""
        journal.create_schema(self)

    def _seed_world(self):
        rng = random.Random(42)
        names = list(NPC_NAMES)
        rng.shuffle(names)
        actors = []
        self.npc_names = {}
        for city in CITIES:
            for idx in range(3):
                npc_id = f"npc:{city}:{idx}"
                actors.append(Actor(npc_id, "npc", city=city, gold=rng.randint(50, 250)))
                self.npc_names[npc_id] = names.pop() if names else f"Wayfarer {len(self.npc_names) + 1}"
        world = WorldEngine(actors, seed=42, dev_travel_seconds=self.dev_travel_seconds)
        return world

    def _join_actor(self, actor_id: str, city: str = START_CITY,
                    lineage: str | None = None, *, story: bool = False, story_version=None):
        if actor_id in self.world.actors:
            raise ValueError("Duplicate player registration in world")
        from .spawn import START_VILLAGE, spawn_at_village
        from ..content.story import STORY_ID, VILLAGE_STORY_ID
        from ..content.tutorial import TUTORIAL_VERSIONS, ROUTE_VERSIONS
        village_start = city == START_VILLAGE
        if village_start:
            city = CAPITAL  # Anchor for existing wilderness/location systems.
        gold = 0 if story_version in TUTORIAL_VERSIONS else INITIAL_GOLD
        actor = Actor(actor_id, "human", city=city, gold=gold)
        if self.world.state.combat_attributes_v2:
            from ..content.combat_attributes import initialize_actor
            initialize_actor(actor, pending=True)
        actor.discovered_cities.add(city)
        point = self.world.geography_settlements[city]
        reveal(self.world, actor, (point.x, point.y))
        if lineage is not None:
            from ..content.lineages import select_lineage
            select_lineage(actor, lineage)
        self.world.actors[actor_id] = actor
        self.world.state.initial_gold += gold
        if village_start:
            spawn_at_village(self.world, actor, reveal_capital_route=story_version not in ROUTE_VERSIONS)
        if story:
            self.world.story_system.enroll(actor_id, story_version or (VILLAGE_STORY_ID if village_start else STORY_ID))
        self.world.daily_missions.unlock(actor_id)
        self.world.assert_invariants()

    def _load_world(self):
        """Replay the existing SQLite journal into the authoritative world."""
        journal.load_world(self)
        npc_runtime.load(self)

    @staticmethod
    def _engine_id(actor_id: str, request_id: str) -> str:
        return hashlib.sha256((actor_id + ":" + request_id).encode("utf-8")).hexdigest()

    def _begin(self):
        self.db.execute("BEGIN IMMEDIATE")

    def _tx(self, action):
        """Atomically commit SQL and world state under a single rollback owner.

        Inspect the journal revision BEFORE committing. A post-commit query
        failure must never trigger in-memory rollback of already-durable gold,
        gear or escrow mutations.
        """
        with self._lock:
            previous = deepcopy(self.world.state, history_memo(self.world.state))
            previous_event_times = dict(self.event_times)
            previous_clock_anchor = self._clock_anchor
            previous_npc_memory = (deepcopy(self._npc_memories)
                                   if self.npc_enabled else dict(self._npc_memories))
            previous_npc_due = dict(self._npc_due)
            # Only the outer durable transaction may elide the nested
            # WorldEngine.atomic_action rollback copy. We still restore
            # the complete world on every exception, including SQL errors.
            if getattr(self.world, "_durable_tx_owns_rollback", False):
                raise RuntimeError("Nested multiplayer durable transaction")
            self._begin()
            self.world._durable_tx_owns_rollback = True
            try:
                result = action()
                self.world.assert_invariants()
                # The journal, durable receipts and current asset ownership
                # commit together, or all roll back with the world state.
                ledger.persist(self)
                # No database reads or changes should be needed after COMMIT.
                revision, seq = self.db.execute(
                    "SELECT COUNT(*), COALESCE(MAX(seq),0) FROM world_journal").fetchone()
                self.db.execute("COMMIT")
            except BaseException:
                try:
                    self.db.execute("ROLLBACK")
                finally:
                    # A storage rollback failure must never leave a mutated,
                    # uncommitted world visible to future requests.
                    self.world.state = previous
                    self.event_times = previous_event_times
                    self._clock_anchor = previous_clock_anchor
                    self._npc_memories = previous_npc_memory
                    self._npc_due = previous_npc_due
                raise
            finally:
                self.world._durable_tx_owns_rollback = False
                self.world.combat.command_time = None
            # Notification is deliberately outside the rollback handler:
            # committed SQLite transactions cannot be undone in memory.
            if revision != self._journal_count:
                self._journal_count = revision
                self._revision += 1
                try:
                    self._checkpoint_worker.schedule(seq)
                except Exception:
                    logging.exception("Unable to schedule automatic checkpoint")
                self._activity_changed.notify_all()
            return result

    @staticmethod
    def _validate_registration(username, password, display_name):
        return accounts.validate_registration(username, password, display_name)

    def issue_invites(self, count: int = 1) -> list[str]:
        return accounts.issue_invites(self, count)

    def register(self, username, password, display_name, invite: str | None = None,
                 lineage: str | None = None):
        return accounts.register(self, username, password, display_name, invite,
                                 _canonical, lineage)

    def login(self, username: str, password: str):
        return accounts.login(self, username, password)

    def register_and_login(self, username, password, display_name,
                           invite: str | None = None, lineage: str | None = None):
        return accounts.register_and_login(self, username, password, display_name,
                                           invite, lineage)

    def _issue_session(self, actor_id: str):
        return accounts._issue_session(self, actor_id)

    def identity(self, token: str | None) -> Identity | None:
        return accounts.identity(self, token)

    def logout(self, token: str):
        return accounts.logout(self, token)

    def _count_journal(self):
        """Bound player-originated commands, excluding trusted clock advances.

        The seconds-travel play-test clock may commit a journal advance each
        second. Counting those against a lifetime player-action quota eventually
        breaks every snapshot, including a browser's initial page load.
        """
        count = self.db.execute(
            "SELECT COUNT(*) FROM world_journal "
            "WHERE COALESCE(server_clock,0)=0").fetchone()[0]
        if count >= MAX_JOURNAL:
            raise ActionError("Development command journal is full")

    @staticmethod
    def _receipt_result(name, encoded):
        result = json.loads(encoded)
        if name == "practice_magic" and isinstance(result, dict):
            # Old committed receipts are immutable; omit the retired currency
            # from their public representation without changing replay.
            result.pop("insight_gained", None)
        return result

    def _existing_command(self, actor_id: str, request_id: str, kind: str,
                          action: str | None, payload: str):
        return self.db.execute(
            "SELECT kind, action, payload, result_json FROM durable_receipts "
            "WHERE actor_id=? AND request_id=?", (actor_id, request_id)).fetchone()

    @property
    def automatic_clock(self) -> bool:
        return not self.dev_fast_forward or self.dev_travel_seconds

    def _active_journey_end(self) -> int | None:
        ends = [end for actor_id, actor in self.world.actors.items()
                if actor_id in self.names
                for end in (actor.arrival_minute, actor.defeated_until)
                if end is not None]
        ends.extend(c.join_minute for c in self.world.state.caravan_escorts.values()
                    if c.phase == "reserved")
        return max(ends, default=None)

    def _tick_combat_clock(self, now: int) -> None:
        # This clock stays live even in manual world-time playtests.
        with self._lock:
            if not self.names:
                return
            due = self.world.combat.next_deadline()
            if due is None or due > now:
                return
            timestamp = datetime.fromtimestamp(now/1000, timezone.utc).isoformat()
            def perform():
                prior = len(self.world.events)
                self.world.combat.resolve_clock(now)
                self.db.execute(
                    "INSERT INTO world_journal(kind,actor_id,payload,request_id,result_json,recorded_at,server_clock) "
                    "VALUES('advance',?,?,?,?,?,1)",
                    (next(iter(self.names)), _canonical({"minutes":0,"combat_only":True}),
                     f"__clock__:combat:{self._journal_count+1}", "null", timestamp))
                for event in self.world.events[prior:]:
                    self.event_times[event.event_id] = timestamp
            self._tx(perform)

    def _tick_world_clock(self) -> None:
        """Reconcile real combat deadlines independently of game-time speed.

        Catch up the simulation through each elapsed deadline before releasing
        its caravan, so offline stretches cannot move a contested wagon early.
        """
        with self._lock:
            if not self.names:
                return
            now = int(time.time()*1000)
            due = self.world.combat.next_deadline()
            while due is not None and due <= now:
                boundary = due or now
                self._advance_world_clock_to(boundary)
                self._tick_combat_clock(boundary)
                due = self.world.combat.next_deadline()
            self._advance_world_clock_to(now)

    def _advance_world_clock_to(self, wall_ms: int) -> None:
        """Reconcile trusted server world time in capped replayable increments."""
        if not self.automatic_clock:
            return
        with self._lock:
            if not self.names:
                return
            now = wall_ms // 1000
            # Preserve manual control of idle playtest time, but automatically
            # move travelers in the combined seconds/fast-forward mode.
            manual_idle = self.dev_fast_forward and not self.dev_live_caravans
            active_end = self._active_journey_end() if manual_idle else None
            if manual_idle and active_end is None:
                if now != self._clock_anchor:
                    self.db.execute("UPDATE world_meta SET value=? WHERE name='clock_anchor'",
                                    (str(now).encode(),))
                    self._clock_anchor = now
                return
            tick = 1 if self.dev_travel_seconds else 60
            minutes = min(max(0, now - self._clock_anchor) // tick, ADVANCE_LIMIT)
            if active_end is not None:
                minutes = min(minutes, max(0, active_end - self.world.minute))
            if minutes == 0:
                return
            old_anchor = self._clock_anchor
            new_anchor = old_anchor + minutes * tick
            if active_end is not None and self.world.minute + minutes >= active_end:
                new_anchor = now  # Do not count idle time after the last arrival.
            actor_id = next(iter(self.names))
            prior_events = len(self.world.events)
            timestamp = datetime.fromtimestamp(wall_ms/1000, timezone.utc).isoformat()
            def perform():
                # Trusted clock ticks must continue even when the optional
                # player-command journal quota has been reached.
                self.world.combat.command_time = round(datetime.fromisoformat(timestamp).timestamp()*1000)
                try:
                    self.world.advance(minutes)
                finally:
                    self.world.combat.command_time = None
                row = self.db.execute(
                    "INSERT INTO world_journal(kind,actor_id,payload,request_id,"
                    "result_json,recorded_at,server_clock) "
                    "VALUES('advance',?,?,?,?,?,1)",
                    (actor_id, _canonical({"minutes": minutes}),
                     f"__clock__:{old_anchor}", "null", timestamp))
                npc_runtime.step(self, row.lastrowid)
                self.db.execute(
                    "UPDATE world_meta SET value=? WHERE name='clock_anchor'",
                    (str(new_anchor).encode(),))
                for event in self.world.events[prior_events:]:
                    self.event_times[event.event_id] = timestamp
            self._tx(perform)
            self._clock_anchor = new_anchor

    def _check_journal_budget(self, actor_id: str, name: str | None) -> None:
        """Limit journal exhaustion using server timestamps, not user time."""
        since = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        own = self.db.execute(
            "SELECT COUNT(*) FROM world_journal "
            "WHERE actor_id=? AND recorded_at>=? AND kind IN ('action','advance') "
            "AND COALESCE(server_clock,0)=0",
            (actor_id, since)).fetchone()[0]
        if own >= MAX_ACCOUNT_COMMANDS_PER_DAY:
            raise ActionError("Daily account action limit reached")
        world = self.db.execute(
            "SELECT COUNT(*) FROM world_journal "
            "WHERE recorded_at>=? AND kind IN ('action','advance') "
            "AND COALESCE(server_clock,0)=0", (since,)).fetchone()[0]
        if world >= MAX_GLOBAL_COMMANDS_PER_DAY:
            raise ActionError("Daily shared-world command limit reached")
        if name == "send_chat":
            chat = self.db.execute(
                "SELECT COUNT(*) FROM world_journal WHERE actor_id=? "
                "AND action='send_chat' AND recorded_at>=?",
                (actor_id, since)).fetchone()[0]
            if chat >= MAX_CHAT_COMMANDS_PER_DAY:
                raise ActionError("Daily chat limit reached")

    def _run(self, actor_id: str, kind: str, name: str | None,
             params: dict, request_id: str, *, offline_grant=False):
        if (not isinstance(request_id, str) or not 1 <= len(request_id) <= 80
                or request_id.startswith("__clock__:")
                or (request_id.startswith("__operator__:") and not offline_grant)
                or not isinstance(params, dict)):
            raise ActionError("Invalid command")
        # Offline grants must not advance the clock while the normal server
        # (and its NPC loop) is stopped, or alter its saved clock anchor.
        if not offline_grant:
            self._tick_world_clock()
        if kind == "advance" and not self.dev_fast_forward:
            raise ActionError("World time advances automatically; manual fast-forward is disabled")
        payload = _canonical(params)
        if len(payload) > 8192:
            raise ActionError("Command exceeds size limit")
        # A committed retry is a read-only receipt lookup. Check under the
        # same serialized world lock before allocating a rollback snapshot.
        # The transaction repeats this check, retaining race protection.
        with self._lock:
            if actor_id not in self.names:
                raise AuthError("Unknown player account")
            prior = self._existing_command(actor_id, request_id, kind, name, payload)
            if prior:
                prev_kind, prev_action, prev_payload, prev_result = prior
                if (prev_kind, prev_action, prev_payload) != (kind, name, payload):
                    raise ActionError("Request ID was reused with different parameters")
                return self._receipt_result(name, prev_result)
        def perform():
            if actor_id not in self.names:
                raise AuthError("Unknown player account")
            existing = self._existing_command(actor_id, request_id, kind, name, payload)
            if existing:
                prev_kind, prev_action, prev_payload, prev_result = existing
                if (prev_kind, prev_action, prev_payload) != (kind, name, payload):
                    raise ActionError("Request ID was reused with different parameters")
                return self._receipt_result(name, prev_result)
            self._count_journal()
            self._check_journal_budget(actor_id, name)
            prior_events = len(self.world.events)
            recorded_at = datetime.fromtimestamp(time.time(), timezone.utc).isoformat()
            self.world.combat.command_time = round(datetime.fromisoformat(recorded_at).timestamp()*1000)
            flee_success = None
            if kind == "action":
                if name not in MULTI_ACTIONS and not (offline_grant and name == "grant_test_armor"):
                    raise ActionError("Unavailable multiplayer action")
                if name == "flee_duel":
                    flee_success = secrets.randbits(1)
                    self.world._flee_success = bool(flee_success)
                if name in ("practice_magic", "race_horse", "arena_race", "start_race", "shoot_archery", "shoot_archery_match", "investigate_site"):
                    self.world._private_rng_key = self._rng_key
                try:
                    outcome = self.world.execute(actor_id, name, params,
                                                 self._engine_id(actor_id, request_id))
                finally:
                    self.world._flee_success = None
                    self.world._private_rng_key = None
            elif kind == "advance":
                if type(params.get("minutes")) is not int or set(params) != {"minutes"} or not (
                        1 <= params["minutes"] <= ADVANCE_LIMIT):
                    raise ActionError("Time advancement must be 1–1440 minutes")
                # An attacker must not freeze the entire shared-world clock by
                # opening a PvP duel and going offline. NPC turn-based fights
                # retain their historical time-advance restriction.
                if any(self.world.actors[duel.defender_id].kind == "npc" and not duel.defender_id.startswith("arena:")
                       for duel in self.world.state.duels.values()):
                    raise ActionError("Finish active NPC combat before advancing world time")
                self.world.advance(params["minutes"])
                outcome = None
            else:
                raise ActionError("Unknown command kind")
            encoded_result = _canonical(_jsonable(outcome))
            row = self.db.execute(
                "INSERT INTO world_journal("
                "kind,actor_id,action,payload,request_id,result_json,recorded_at,"
                "flee_success)"
                " VALUES(?,?,?,?,?,?,?,?)",
                (kind, actor_id, name, payload, request_id,
                 encoded_result, recorded_at, flee_success))
            if kind == "advance":
                npc_runtime.step(self, row.lastrowid)
            for event in self.world.events[prior_events:]:
                self.event_times[event.event_id] = recorded_at
            return json.loads(encoded_result)
        with self._lock:
            if not offline_grant:
                self._tick_world_clock()
            return self._tx(perform)

    def grant_test_armor(self, username: str) -> list[int]:
        """Offline operator utility; never exposed by the HTTP action allowlist."""
        with self._lock:
            row = self.db.execute("SELECT actor_id FROM accounts WHERE username=?",
                                  (username,)).fetchone()
            if row is None:
                raise ActionError("No existing account with that username")
            return self._run(row[0], "action", "grant_test_armor", {},
                             "__operator__:armor-test-v1", offline_grant=True)

    def action(self, actor_id: str, name: str, params: dict, request_id: str):
        return self._run(actor_id, "action", name, params, request_id)

    def advance(self, actor_id: str, minutes: int, request_id: str):
        return self._run(actor_id, "advance", None, {"minutes": minutes}, request_id)

    def _presence_state(self, actor_id: str, now: float) -> str:
        return social.presence_state(self, actor_id, now)

    def _refresh_presence(self) -> None:
        social.refresh_presence(self)

    def presence_ping(self, actor_id: str, visible: bool) -> None:
        """A session-verified browser reports foreground/hidden every 25 sec."""
        if type(visible) is not bool:
            raise ActionError("Invalid presence visibility")
        with self._activity_changed:
            if actor_id not in self.names:
                raise AuthError("Unknown account")
            self._presence[actor_id] = (time.monotonic(), visible)
            self._refresh_presence()

    def presence_logout(self, actor_id: str) -> None:
        with self._activity_changed:
            self._presence.pop(actor_id, None)
            self._refresh_presence()

    def _annotate_presence(self, projection: dict) -> None:
        social.annotate_presence(self, projection)

    def _social_view(self, actor_id: str, projection: dict | None = None) -> dict:
        return social.social_view(self, actor_id, projection)

    def _next_world_tick_seconds(self) -> int | None:
        if not self.automatic_clock or (self.dev_fast_forward and not self.dev_live_caravans and
                                        self._active_journey_end() is None):
            return None
        tick = 1 if self.dev_travel_seconds else 60
        return max(1, tick - min(tick - 1, max(0, int(time.time()) - self._clock_anchor)))

    def _map_clock(self) -> dict | None:
        """Sub-minute presentation clock; never advances the simulation."""
        if self._next_world_tick_seconds() is None:
            return None
        tick_ms = 1000 if self.dev_travel_seconds else 60000
        elapsed_ms = max(0, min(tick_ms, (time.time() - self._clock_anchor) * 1000))
        return {"minute": self.world.minute, "tick_ms": tick_ms,
                "elapsed_ms": elapsed_ms}

    def social_snapshot(self, actor_id: str) -> dict:
        self._tick_world_clock()
        with self._lock:
            if actor_id not in self.names:
                raise AuthError("Unknown account")
            return self._social_view(actor_id)

    def next_activity_revision(self, since: int, timeout: float = 12.0) -> int:
        self._tick_world_clock()
        with self._activity_changed:
            self._refresh_presence()
            if since == self._revision:
                # Wake at the next trusted minute boundary, not up to
                # twelve seconds later, so regen and timers feel live.
                next_tick = self._next_world_tick_seconds()
                deadline = self.world.combat.next_deadline()
                if deadline is not None:
                    wait = max(0, deadline/1000 - time.time())
                    next_tick = min(next_tick, wait) if next_tick is not None else wait
                self._activity_changed.wait(
                    timeout=min(timeout, next_tick) if next_tick is not None else timeout)
        self._tick_world_clock()
        with self._activity_changed:
            self._refresh_presence()
            return self._revision

    def acquire_event_slot(self) -> bool:
        return self._event_slots.acquire(blocking=False)

    def release_event_slot(self):
        self._event_slots.release()

    def _projection_base(self, actor_id):
        return f"{self._projection_epoch}:{actor_id}:{self._revision}"

    def _age_days(self, actor_id):
        birth = self.db.execute(
            "SELECT created_at FROM accounts WHERE actor_id=?", (actor_id,)).fetchone()
        return max(0, (int(time.time()) - birth[0]) // 86400)

    def _remember_projection(self, actor_id, token, view, *, changed=None):
        # Only the authorized browser projection, never WorldState. Most
        # projection rows are freshly allocated; detach the handful of
        # sections containing nested references to mutable game records.
        frozen = dict(view)
        for key in ("arena", "track", "guilds", "duel", "last_duel", "bounties",
                    "caravan_notices", "trades", "chat"):
            if key in frozen and (changed is None or key in changed):
                frozen[key] = deepcopy(frozen[key])
        self._projection_bases[actor_id] = (token, frozen)
        self._projection_bases.move_to_end(actor_id)
        while (len(self._projection_bases) > MAX_PROJECTION_BASES or
               sum(len(v["world_map"]["tiles"]) for _, v in self._projection_bases.values())
               > MAX_PROJECTION_TILES):
            self._projection_bases.popitem(last=False)

    def _action_projection(self, actor_id, group):
        if group == "chat":
            return {"chat": social.chat_projection(self, actor_id)}
        w = self.world
        events, duel, users = activity_projection(
            w, actor_id, self.names[actor_id], self.npc_names, self.names,
            self.event_times, True)
        view = {"player": player_projection(w, actor_id, self._age_days(actor_id)),
                "magic_nodes": magic_projection(w, actor_id),
                "merits": w.merit_system.view(actor_id),
                "events": events, "users": users,
                "wilderness": w.wilderness.view(actor_id),
                **combat_projection(w, actor_id, duel)}
        self._annotate_presence(view)
        return view

    def action_response(self, actor_id, name, params, request_id, base_revision=None, *, timing=None, catch_up=False):
        """Opt-in projected response, with full-state recovery for stale bases.

        Hold the existing world lock across base validation, command commit,
        and projection. A clock tick, presence change, concurrent command,
        restart, unsupported action, or retry invalidates the narrow path.
        Capable combat, progression and quest clients holding an independent
        HTTP baseline may catch up after earlier revisions using a complete
        projected diff instead. Narrow projections require a current base.
        """
        group = PROJECTION_GROUPS.get(name) if isinstance(name, str) else None
        with self._lock:
            self._tick_world_clock()
            self._refresh_presence()
            cached = self._projection_bases.get(actor_id)
            reason = None
            # Only an explicitly capable client can patch against an older
            # HTTP projection that has not been mutated by intermediate SSE.
            known_older_base = (catch_up and group in ("combat", "progression", "quest") and
                cached is not None and base_revision == cached[0] and
                base_revision != self._projection_base(actor_id))
            if group is None:
                pass  # Full response by design, not a failed partial response.
            elif base_revision is None:
                reason = "no_base"
            elif actor_id not in self.names or cached is None:
                reason = "base_evicted"
            elif base_revision != cached[0] or (base_revision != self._projection_base(actor_id)
                                               and not known_older_base):
                reason = "stale_base"
            elif cached[1]["player"]["age_days"] != self._age_days(actor_id):
                reason = "age_changed"
            if group is None or reason is not None:
                if timing is not None:
                    if reason is not None:
                        timing.fallback(reason)
                    timing.begin()
                result = self.action(actor_id, name, params, request_id)
                if timing is not None:
                    timing.executed()
                return {"result": result, "state": self.snapshot(actor_id, wire=True)}
            revision, journal_count, minute = self._revision, self._journal_count, self.world.minute
            base = cached[1]
            fields = PROGRESSION_FIELDS if group == "progression" else ("chat",)
            # A known older base may have missed arbitrary changes (not just
            # the fields touched by this action), so catch up the entire view.
            complete_projection = known_older_base or group in ("combat", "quest")
            before = base if complete_projection else {key: base[key] for key in fields}
            if timing is not None:
                timing.mode = "partial"
                timing.begin()
            result = self.action(actor_id, name, params, request_id)
            if timing is not None:
                timing.executed()
            # Any unexpected intervening world change uses the ordinary
            # authoritative snapshot instead of a potentially incomplete patch.
            self._refresh_presence()
            if (self._revision != revision + 1 or self._journal_count != journal_count + 1
                    or self.world.minute != minute):
                if timing is not None:
                    timing.fallback("intervening_change")
                return {"result": result, "state": self.snapshot(actor_id, wire=True)}
            # Reuse only stable map/market sections for a nonterminal ordinary
            # duel turn. Starts, final rounds, caravans and war actions use the
            # complete authoritative projection, still emitting only a patch.
            ongoing = (group == "combat" and not known_older_base and name == "duel_turn"
                       and result.get("outcome") == "ongoing"
                       and base.get("duel") and not base["duel"].get("caravan")
                       and base["duel"].get("role") == "attacker"
                       and base["world_map"]["steps"] == [])
            after = (self._wire_projection(actor_id, ongoing_duel_base=base if ongoing else None)
                     if complete_projection else self._action_projection(actor_id, group))
            if self._revision != revision + 1:
                if timing is not None:
                    timing.fallback("intervening_change")
                return {"result": result, "state": self.snapshot(actor_id, wire=True)}
            token = self._projection_base(actor_id)
            if timing is not None:
                timing.caught_up = known_older_base
            # Merge changes into one shared baseline, so subsequent combat,
            # progression and chat patches all compare against the same view.
            self._remember_projection(actor_id, token, {**base, **after}, changed=after)
            return {"result": result, "patch": state_delta.diff(before, after),
                    "actor_id": actor_id, "base_revision": base_revision,
                    "projection_base": token,
                    "activity_revision": self._revision,
                    "next_world_tick_seconds": self._next_world_tick_seconds(),
                    "map_clock": self._map_clock()}

    def _wire_projection(self, actor_id, *, ongoing_duel_base=None):
        result = world_snapshot(self.world, actor_id, self.names[actor_id],
                                self.npc_names, self.names, self.event_times, True,
                                age_days=self._age_days(actor_id),
                                ongoing_duel_base=ongoing_duel_base)
        result["actor_id"] = actor_id
        result["chat"], result["trades"] = social.account_social(self, actor_id, result)
        return result

    def snapshot(self, actor_id: str, *, wire=False):
        self._tick_world_clock()
        with self._lock:
            if actor_id not in self.names:
                raise AuthError("Unknown account")
            result = self._wire_projection(actor_id)
            if wire:
                token = self._projection_base(actor_id)
                self._remember_projection(actor_id, token, result)
                result["projection_base"] = token
            result["activity_revision"] = self._revision
            result["next_world_tick_seconds"] = self._next_world_tick_seconds()
            result["map_clock"] = self._map_clock()
            return result
