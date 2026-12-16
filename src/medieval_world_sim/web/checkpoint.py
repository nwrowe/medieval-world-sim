"""Versioned, non-executable SQLite checkpoints for deterministic world recovery.

Checkpoints are a *derived durability accelerator*, never a replacement for
the committed journal/receipt/asset ledger. A strict allowlist of dataclasses
prevents arbitrary Python object construction from stored payloads.

A checkpoint contains the full world state except in-memory command receipts,
which are independently durable in SQLite. A verified checkpoint is followed
by replay of only its journal tail; the final world must reconcile exactly
against the transactional asset ledger and receipts.
"""
from __future__ import annotations

from dataclasses import dataclass, fields, is_dataclass, replace
from copy import deepcopy
from threading import Condition, Thread
from datetime import datetime, timezone
import hashlib
import json
import logging
import math
from typing import TYPE_CHECKING

from ..content.catalog import CitySpec
from ..core.cities import CityState
from ..core.entities import (Actor, Company, Cooldowns, DuelState, HousingState,
                             MagicState, Offer, Progression, TravelState, Vitals,
                             Wage, WorkStats, WorldEvent, EscortContract, CaravanRaidOrder)
from ..core.state import WorldState
from ..equipment import GearItem
from ..systems.chat import ChatMessage, ChatRoom
from ..systems.curriculum import CourseEnrollment
from ..systems.guilds import Guild, WarRecord
from ..systems.trades import TradeAssets, TradeProposal

if TYPE_CHECKING:
    from .multiplayer import MultiplayerGame

CHECKPOINT_VERSION = 4
CHECKPOINT_INTERVAL = 50
MAX_BYTES = 32 * 1024 * 1024
MAX_DEPTH = 70
LOGGER = logging.getLogger(__name__)


def checkpoint_interval(journal_seq: int, event_count: int) -> int:
    """Amortize full-history serialization as the durable world grows.

    The journal and receipt ledger commit on every action regardless; only
    the optional replay accelerator becomes less frequent.
    """
    size = max(journal_seq, event_count)
    multiplier = 20 if size >= 50_000 else 5 if size >= 10_000 else 1
    return CHECKPOINT_INTERVAL * multiplier

_MODEL_CLASSES = (WorldState, Actor, Company, Cooldowns, DuelState,
                  HousingState, MagicState, Offer, Progression, TravelState,
                  Vitals, Wage, WorkStats, WorldEvent, CitySpec, CityState,
                  GearItem, ChatMessage, ChatRoom, CourseEnrollment, EscortContract, CaravanRaidOrder,
                  Guild, WarRecord, TradeAssets, TradeProposal)
_MODELS = {model.__name__: model for model in _MODEL_CLASSES}
if len(_MODELS) != len(_MODEL_CLASSES):
    raise RuntimeError("Ambiguous world checkpoint model names")


def _encode(value, depth=0):
    if depth > MAX_DEPTH:
        raise ValueError("Checkpoint object nesting exceeds safe depth")
    if value is None or type(value) in (str, bool, int):
        return value
    if type(value) is float:
        if not math.isfinite(value):
            raise ValueError("Checkpoint contains nonfinite number")
        return value
    if is_dataclass(value) and type(value) in _MODEL_CLASSES:
        return {"tag": "model", "name": type(value).__name__,
                "values": {f.name: _encode(getattr(value, f.name), depth + 1)
                           for f in fields(value)}}
    if type(value) is list:
        return {"tag": "list", "items": [_encode(x, depth + 1) for x in value]}
    if type(value) is tuple:
        return {"tag": "tuple", "items": [_encode(x, depth + 1) for x in value]}
    if type(value) in (set, frozenset):
        items = [_encode(x, depth + 1) for x in value]
        items.sort(key=lambda v: json.dumps(v, sort_keys=True, allow_nan=False))
        return {"tag": "set", "items": items}
    if type(value) is dict:
        items = [[_encode(k, depth + 1), _encode(v, depth + 1)]
                 for k, v in value.items()]
        items.sort(key=lambda v: json.dumps(v[0], sort_keys=True, allow_nan=False))
        return {"tag": "dict", "items": items}
    raise ValueError("Checkpoint contains unsupported object type")


def _decode(value, depth=0):
    if depth > MAX_DEPTH:
        raise ValueError("Checkpoint nesting exceeds safe depth")
    if value is None or type(value) in (str, bool, int):
        return value
    if type(value) is float and math.isfinite(value):
        return value
    if type(value) is not dict:
        raise ValueError("Invalid checkpoint node")
    tag = value.get("tag")
    if tag == "model" and set(value) == {"tag", "name", "values"}:
        cls = _MODELS.get(value["name"])
        if cls is None or type(value["values"]) is not dict:
            raise ValueError("Unknown checkpoint class")
        expected = {f.name for f in fields(cls)}
        present = set(value["values"])
        if cls is MagicState and present == expected | {"insight", "insight_earned"}:
            # The former currency has no remaining gameplay effect. Keep XP,
            # unlocked nodes and attunements exactly as they were.
            value = {**value, "values": {name: node for name, node in value["values"].items()
                                         if name in expected}}
            present = expected
        if cls is Progression and "training_remainders" not in present:
            value = {**value, "values": {**value["values"], "training_remainders": {"tag": "dict", "items": []}}}
            present = present | {"training_remainders"}
        if cls is Progression and expected - present == {"precision", "agility", "focus", "resolve", "combat_allocated"}:
            value = {**value, "values": {**value["values"], "precision": 1, "agility": 1, "focus": 1, "resolve": 1, "combat_allocated": False}}
            present = expected
        if cls is WorldState and "combat_attributes_v2" not in present:
            value = {**value, "values": {**value["values"], "combat_attributes_v2": False}}
            present = present | {"combat_attributes_v2"}
        if cls is Actor and present == expected - {"appearance"}:
            # Cosmetic-only addition; older verified checkpoints use lineage defaults.
            value = {**value, "values": {**value["values"], "appearance": {"tag": "dict", "items": []}}}
            present = expected
        if cls is DuelState and "deadline_at" not in present:
            value = {**value, "values": {**value["values"], "deadline_at": None}}
            present = present | {"deadline_at"}
        if cls is DuelState and present == expected - {"stamina_paid"}:
            # Existing paid turns grandfather the entrance fee; flee attempts alone do not.
            logs = _decode(value["values"]["log"], depth + 1)
            paid = value["values"]["first_attack"] or any("failed to escape." not in line and "escaped successfully." not in line for line in logs)
            value = {**value, "values": {**value["values"], "stamina_paid": bool(paid)}}
            present = expected
        if cls is CourseEnrollment and present == expected - {"duration_minutes"}:
            value = {**value, "values": {**value["values"], "duration_minutes": 0}}
            present = expected
        if cls is HousingState and present == {"city", "tier", "facilities", "vehicles", "active_vehicle", "xp_remainders"}:
            from ..content.housing import LEGACY_HOME_PRICES, LEGACY_FACILITY_PRICES
            old = value["values"]
            defaults = HousingState()
            additions = {name: _encode(getattr(defaults, name)) for name in expected - present}
            additions["purchase_value"] = LEGACY_HOME_PRICES.get(old["tier"], 0)
            additions["facility_investments"] = _encode({k: LEGACY_FACILITY_PRICES[k] for k in _decode(old["facilities"], depth + 1)})
            value = {**value, "values": {**old, **additions}}
            present = expected
        if cls is WorkStats and present == expected - {"role_experience"}:
            value = {**value, "values": {**value["values"], "role_experience": {"tag": "dict", "items": []}}}
            present = expected
        if cls is Company and present == expected - {"training_price"}:
            value = {**value, "values": {**value["values"], "training_price": 12}}
            present = expected
        if cls is WorldState and expected - present <=  {"dungeon_runs", "daily_missions", "stories", "bounties", "pve_cooldowns", "caravan_escorts", "caravan_raid_results", "caravan_raid_orders",
                "caravan_player_raid_results", "caravan_sides", "caravan_raid_cooldowns", "caravan_pvp_pairs", "caravan_battles", "caravan_delays", "horse_training", "horse_xp", "stable_orders", "stable_last_training", "gauntlets", "gauntlet_cooldowns", "gauntlet_results", "gauntlet_best_results", "active_racehorses", "pending_races", "race_history", "archery", "archery_matches", "archery_match_results"} and present <= expected:
            # Additive caravan schema migrations; no change to prior assets.
            value = {**value, "values": {**value["values"], **{
                name: {"tag": "dict", "items": []} for name in expected - present}}}
            present = expected
        if present != expected:
            raise ValueError("Checkpoint class schema has changed; "
                             "start a fresh world with a new --multiplayer-db path")
        return cls(**{name: _decode(node, depth + 1)
                      for name, node in value["values"].items()})
    if tag in ("list", "tuple", "set", "dict") and set(value) == {"tag", "items"}:
        if type(value["items"]) is not list:
            raise ValueError("Invalid checkpoint collection")
        items = value["items"]
        if tag == "dict":
            pairs = []
            for pair in items:
                if type(pair) is not list or len(pair) != 2:
                    raise ValueError("Invalid checkpoint mapping item")
                pairs.append((_decode(pair[0], depth + 1),
                              _decode(pair[1], depth + 1)))
            output = dict(pairs)
            if len(output) != len(pairs):
                raise ValueError("Duplicate checkpoint dictionary keys")
            return output
        decoded = [_decode(node, depth + 1) for node in items]
        if tag == "list":
            return decoded
        if tag == "tuple":
            return tuple(decoded)
        if len(set(decoded)) != len(decoded):
            raise ValueError("Duplicate checkpoint set items")
        return set(decoded)
    raise ValueError("Unknown checkpoint node type")


def create_schema(game: MultiplayerGame) -> None:
    game.db.executescript("""
        CREATE TABLE IF NOT EXISTS world_checkpoints(
            journal_seq INTEGER PRIMARY KEY CHECK(journal_seq > 0),
            schema_version INTEGER NOT NULL,
            payload TEXT NOT NULL,
            sha256 TEXT NOT NULL,
            recorded_at TEXT NOT NULL
        );
    """)


def _journal_digest(game: MultiplayerGame, seq: int) -> str:
    """Attest the immutable journal prefix, including join and clock rows.

    This scan is substantially cheaper than applying historic gameplay,
    though a future chained hash index can make it O(1) per checkpoint.
    """
    return _digest_rows(game.db.execute(
        JOURNAL_QUERY + " WHERE seq<=? ORDER BY seq", (seq,)))


JOURNAL_QUERY = ("SELECT seq,kind,actor_id,action,payload,request_id,result_json,"
                 "recorded_at,flee_success,server_clock FROM world_journal")


def _digest_rows(rows, *, separator=b"\n"):
    sha = hashlib.sha256()
    for row in rows:
        sha.update(json.dumps(row, separators=(",", ":"), ensure_ascii=False,
                              allow_nan=False).encode("utf-8"))
        sha.update(separator)
    return sha.hexdigest()


@dataclass(frozen=True)
class CapturedCheckpoint:
    seq: int
    state: WorldState
    event_times: dict


def _capture(game, seq):
    # The journal and chat records are immutable after commit. Copy their
    # containers and live mutable state under the world lock; omit receipts.
    state = replace(game.world.state, command_receipts={})
    isolated = deepcopy(state, {id(state.events): list(state.events),
                                id(state.chat_messages): list(state.chat_messages)})
    return CapturedCheckpoint(seq, isolated, dict(game.event_times))


def _serialize(captured, journal_digest, *, force=False):
    snapshot = {"schema_version": CHECKPOINT_VERSION,
                "seq": captured.seq, "state": _encode(captured.state),
                "event_times": _encode(captured.event_times),
                "journal_digest": journal_digest}
    payload = json.dumps(snapshot, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=False, allow_nan=False)
    encoded = payload.encode("utf-8")
    if len(encoded) > MAX_BYTES:
        if force:
            raise ValueError("World checkpoint exceeds size limit")
        LOGGER.warning("Skipping oversized automatic checkpoint at journal sequence %s",
                       captured.seq)
        return None
    return payload, hashlib.sha256(encoded).hexdigest()


def _store(game, seq, serialized):
    payload, digest = serialized
    game.db.execute(
        "INSERT OR IGNORE INTO world_checkpoints(journal_seq,schema_version,payload,sha256,recorded_at)"
        " VALUES(?,?,?,?,?)",
        (seq, CHECKPOINT_VERSION, payload, digest, datetime.now(timezone.utc).isoformat()))
    game.db.execute(
        "DELETE FROM world_checkpoints WHERE journal_seq NOT IN "
        "(SELECT journal_seq FROM world_checkpoints ORDER BY journal_seq DESC LIMIT 2)")


def save(game: MultiplayerGame, *, force: bool = False) -> int | None:
    """Synchronous operator checkpoint inside an already-open transaction."""
    seq = game.db.execute(
        "SELECT COALESCE(MAX(seq),0) FROM world_journal").fetchone()[0]
    interval = checkpoint_interval(seq, len(game.world.events))
    if seq <= 0 or (not force and seq % interval != 0):
        return None
    if game.db.execute(
            "SELECT 1 FROM world_checkpoints WHERE journal_seq=?", (seq,)).fetchone():
        return seq
    captured = CapturedCheckpoint(seq, replace(game.world.state, command_receipts={}),
                                  game.event_times)
    serialized = _serialize(captured, _journal_digest(game, seq), force=force)
    if serialized is None:
        return None
    _store(game, seq, serialized)
    return seq


class CheckpointWorker:
    """One running job and at most one queued capture (latest wins).

    The world deliberately owns an EXCLUSIVE SQLite connection. Read the
    append-only committed prefix in small batches using that connection
    under its lock; hash and encode outside the lock, then store atomically.
    No background worker ever reads mutable world state.
    """
    def __init__(self, game):
        self.game = game
        self.condition = Condition()
        self.pending = None
        self.running = False
        self.stopping = False
        self.thread = None

    def schedule(self, seq):
        # Caller holds the world lock and has already committed the journal.
        if not seq or seq % checkpoint_interval(seq, len(self.game.world.events)):
            return
        with self.condition:
            if self.stopping:
                return
            self.pending = _capture(self.game, seq)
            if self.thread is None:
                self.thread = Thread(target=self._run, name="oathmere-checkpoint", daemon=True)
                self.thread.start()
            self.condition.notify_all()

    def _rows(self, seq):
        position = 0
        while position < seq:
            with self.game._lock:
                rows = self.game.db.execute(
                    JOURNAL_QUERY + " WHERE seq>? AND seq<=? ORDER BY seq LIMIT 256",
                    (position, seq)).fetchall()
            if not rows:
                raise ValueError("Checkpoint journal prefix is missing")
            yield from rows
            position = rows[-1][0]

    def _write(self, captured):
        game = self.game
        serialized = _serialize(captured, _digest_rows(self._rows(captured.seq)))
        if serialized is None:
            return
        with game._lock:
            latest = game.db.execute(
                "SELECT COALESCE(MAX(journal_seq),0) FROM world_checkpoints").fetchone()[0]
            if latest >= captured.seq:
                return
            game.db.execute("BEGIN IMMEDIATE")
            try:
                _store(game, captured.seq, serialized)
                game.db.execute("COMMIT")
            except BaseException:
                game.db.execute("ROLLBACK")
                raise

    def _run(self):
        while True:
            with self.condition:
                self.condition.wait_for(lambda: self.pending is not None or self.stopping)
                if self.pending is None:
                    return
                captured, self.pending = self.pending, None
                self.running = True
            try:
                self._write(captured)
            except Exception:
                # Checkpoints are derived. Never undo a committed action or
                # stop the clock just because the replay accelerator failed.
                LOGGER.exception("Automatic checkpoint failed at journal sequence %s", captured.seq)
            finally:
                with self.condition:
                    self.running = False
                    self.condition.notify_all()

    def wait_idle(self, timeout=10):
        with self.condition:
            return self.condition.wait_for(lambda: not self.running and self.pending is None,
                                           timeout=timeout)

    def close(self):
        with self.condition:
            self.stopping = True
            self.condition.notify_all()
        if self.thread is not None:
            self.thread.join()


def restore_latest(game: MultiplayerGame) -> int:
    """Restore the latest valid checkpoint, or return zero for full replay.

    An invalid checkpoint does *not* trigger a silent fallback. Corruption
    must be investigated rather than replaying around a missing/tampered row.
    """
    row = game.db.execute(
        "SELECT journal_seq,schema_version,payload,sha256 FROM world_checkpoints "
        "ORDER BY journal_seq DESC LIMIT 1").fetchone()
    if row is None:
        return 0
    seq, version, payload, digest = row
    if version != CHECKPOINT_VERSION or type(payload) is not str:
        raise ValueError("Unsupported world checkpoint version; "
                          "start a fresh world with a new --multiplayer-db path")
    if len(payload.encode("utf-8")) > MAX_BYTES:
        raise ValueError("World checkpoint exceeds size limit")
    if hashlib.sha256(payload.encode("utf-8")).hexdigest() != digest:
        raise ValueError("World checkpoint checksum mismatch")
    stored = json.loads(payload)
    if (type(stored) is not dict or set(stored) !=
            {"schema_version", "seq", "state", "event_times", "journal_digest"} or
            stored["schema_version"] != CHECKPOINT_VERSION or stored["seq"] != seq):
        raise ValueError("World checkpoint metadata mismatch")
    if seq > game.db.execute(
            "SELECT COALESCE(MAX(seq),0) FROM world_journal").fetchone()[0]:
        raise ValueError("Checkpoint is newer than command journal")
    if stored["journal_digest"] != _journal_digest(game, seq):
        # Version 4 checkpoints created before the background worker used
        # a literal backslash + n between canonical journal rows. That
        # format was shipped for months; verify precisely that legacy hash
        # rather than declaring a valid saved world corrupt. Neither format
        # permits changes to any row, or skips the payload checksum.
        legacy = _digest_rows(game.db.execute(
            JOURNAL_QUERY + " WHERE seq<=? ORDER BY seq", (seq,)), separator=b"\\n")
        if stored["journal_digest"] != legacy:
            raise ValueError("Checkpoint journal prefix checksum mismatch")
    state = _decode(stored["state"])
    event_times = _decode(stored["event_times"])
    if not isinstance(state, WorldState) or type(event_times) is not dict:
        raise ValueError("Checkpoint state type mismatch")
    if state.command_receipts:
        raise ValueError("Checkpoint contains untrusted in-memory receipts")
    actors = {actor_id for actor_id, actor in state.actors.items()
              if actor.kind == "human"}
    names = {}
    for actor_id in actors:
        row = game.db.execute(
            "SELECT display_name FROM accounts WHERE actor_id=?",
            (actor_id,)).fetchone()
        if row is None:
            raise ValueError("Checkpoint actor has no registered account")
        names[actor_id] = row[0]
    if len(state.events) and any(event.event_id != i + 1
                                 for i, event in enumerate(state.events)):
        raise ValueError("Checkpoint event IDs are not contiguous")
    game.world.state = state
    game.names = names
    game.event_times = event_times
    game.world.assert_invariants()
    return seq
