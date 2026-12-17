"""Single-player, safely replayable JSON action journal for the web prototype.

No pickle, direct actor mutation, or hidden gold injection. The existing world
engine is rebuilt by replaying validated actions. Saves are atomically replaced
after each successful step, with rollback on a storage failure.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import random
import secrets
import threading
import time
import uuid

from ..catalog import CAPITAL, CITIES, GEOGRAPHY_FINGERPRINT
from ..content.catalog import PREVIOUS_GEOGRAPHY_FINGERPRINTS
from ..core.engine import WorldEngine
from ..core.transactions import history_memo
from ..core.commands import SINGLE_PLAYER_ACTIONS
from ..core.entities import Actor
from ..errors import ActionError

# Presentation helpers remain available at their established import locations.
from .chronicle import event_category, _friendly_event, TRADE_EVENTS, COMBAT_EVENTS
from .projection import world_snapshot
from .spawn import START_VILLAGE, START_LOCATIONS, spawn_at_village
from ..content.story import VILLAGE_STORY_ID, STORY_ID
from ..content.tutorial import TUTORIAL_ID, TUTORIAL_VERSIONS, ROUTE_VERSIONS

SAVE_VERSION = 5
PLAYER_ID = "hero"
INITIAL_GOLD = 240
# Historical save/join field name; the current spawn is a village site.
START_CITY = START_VILLAGE
NEW_VILLAGE_STORY_ID = TUTORIAL_ID
MAX_RECORDS = 20000
ADVANCE_LIMIT = 1440
# Browser permissions are defined in the central command registry.
UI_ACTIONS = SINGLE_PLAYER_ACTIONS

# Stable, seed-based test characters. They are NPCs, not authenticated users.
NPC_NAMES = (
    "Aldric Thorn", "Bryn Ashford", "Corin Vale", "Dara Flint",
    "Elowen March", "Fenn Rowan", "Garrick Holt", "Hilda Moor",
    "Ivor Stone", "Jessa Reed", "Kellan Frost", "Liora Fen",
    "Marek Wolf", "Nessa Crow", "Orin Pike", "Petra Moss",
    "Quinn Briar", "Rhea Flint", "Soren West", "Talia Brook",
)


class SaveError(Exception):
    """An I/O or unsupported-save error, not a gameplay validation failure."""



from ..content.lineages import LINEAGES, PLAYABLE_LINEAGES, select_lineage


class GameSession:
    def __init__(self, save_path: str | Path):
        self.save_path = Path(save_path).expanduser()
        self._lock = threading.RLock()
        self.world: WorldEngine | None = None
        self.name = ""
        self.created_at = 0
        self.seed = 42
        self.start_city = START_CITY
        self.lineage: str | None = None
        self.story_enabled = False
        self.story_version = None
        self.npc_names: dict[str, str] = {}
        self.records: list[dict] = []
        self._free_raids_after = 0
        self._interactive_raids_after = 0
        self._group_rounds_after = 0
        self._combat_rules_after = 0
        self._combat_limits_after = 0
        self._escort_rules_after = 0
        self._attributes_after = 0
        self._attributes_at_start = True
        self._scaled_training_after = 0
        self._training_060_after = 0
        self._arena_daily_after = 0
        self._daily_mission_queue_after = 0
        self._tutorial_gathering_after = 0
        self._racing_v2_after = 0
        self._long_races_after = 0
        self._location_rules_after = 0
        self._item_finds_after = 0
        self._equipment_rules_after = 0
        self._career_rules_after = 0
        self._property_rules_after = 0
        self._combat_entry_stamina_after = 0
        self._magic_stamina_after = 0
        self.event_times: dict[int, str] = {}
        if self.save_path.exists():
            self._load()

    @property
    def started(self) -> bool:
        return self.world is not None

    def _new_world(self) -> WorldEngine:
        rng = random.Random(self.seed)
        names = list(NPC_NAMES)
        rng.shuffle(names)
        anchor = CAPITAL if self.start_city == START_VILLAGE else self.start_city
        hero = Actor(PLAYER_ID, "human", city=anchor, gold=0 if self.story_version in TUTORIAL_VERSIONS else INITIAL_GOLD)
        if self.lineage is not None:
            select_lineage(hero, self.lineage)
        actors = [hero]
        self.npc_names = {}
        for city in CITIES:
            for idx in range(3):
                npc_id = f"npc:{city}:{idx}"
                actors.append(Actor(npc_id, "npc", city=city, gold=rng.randint(50, 250)))
                self.npc_names[npc_id] = names.pop() if names else f"Wayfarer {len(self.npc_names) + 1}"
        world = WorldEngine(actors, seed=self.seed)
        if self.start_city == START_VILLAGE:
            spawn_at_village(world, hero, reveal_capital_route=self.story_version not in ROUTE_VERSIONS)
        if self.story_enabled:
            world.story_system.enroll(PLAYER_ID, self.story_version or (VILLAGE_STORY_ID if self.start_city == START_VILLAGE else STORY_ID))
        return world

    def create(self, name: str, lineage: str = "human") -> None:
        with self._lock:
            if self.started or self.save_path.exists():
                raise ActionError("A saved character already exists on this server")
            if not isinstance(name, str):
                raise ActionError("Character name must be text")
            name = name.strip()
            if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_ '’-]{1,27}", name):
                raise ActionError("Use 2–28 letters, numbers, spaces, underscores, hyphens or apostrophes")
            if not isinstance(lineage, str) or lineage not in PLAYABLE_LINEAGES:
                raise ActionError("Choose a valid lineage")
            self.name = name
            self.created_at = int(time.time())
            self.lineage = lineage
            self.story_enabled = True
            self.seed = secrets.randbelow(2**31)
            self.start_city = START_CITY
            self.story_version = NEW_VILLAGE_STORY_ID if self.start_city == START_VILLAGE else STORY_ID
            self.world = self._new_world()
            from ..content.combat_attributes import activate_attributes
            activate_attributes(self.world, pending_hero=True)
            try:
                self._save()
            except Exception:
                self.world = None
                raise

    def _document(self) -> dict:
        return {
            "version": SAVE_VERSION, "name": self.name, "seed": self.seed,
            "created_at": self.created_at,
            "realm_fingerprint": GEOGRAPHY_FINGERPRINT,
            "start_city": self.start_city, "lineage": self.lineage, "story_enabled": self.story_enabled,
            "story_version": self.story_version,
            "caravan_defense_epoch": self.world.caravans.defense_epoch,
            "caravan_free_raids_after": self._free_raids_after,
            "caravan_interactive_after": self._interactive_raids_after,
            "caravan_group_rounds_after": self._group_rounds_after,
            "combat_rules_after": self._combat_rules_after,
            "combat_limits_after": self._combat_limits_after,
            "caravan_escort_rules_after": self._escort_rules_after,
            "combat_attributes_after": self._attributes_after,
            "combat_attributes_at_start": self._attributes_at_start,
            "scaled_training_after": self._scaled_training_after,
            "training_060_after": self._training_060_after,
            "arena_daily_after": self._arena_daily_after,
            "daily_mission_queue_after": self._daily_mission_queue_after,
            "tutorial_gathering_after": self._tutorial_gathering_after,
            "arena_racing_v2_after": self._racing_v2_after,
            "arena_long_races_after": self._long_races_after,
            "location_rules_after": self._location_rules_after,
            "item_finds_after": self._item_finds_after,
            "equipment_rules_after": self._equipment_rules_after,
            "career_rules_after": self._career_rules_after,
            "property_rules_after": self._property_rules_after,
            "combat_entry_stamina_after": self._combat_entry_stamina_after,
            "magic_stamina_after": self._magic_stamina_after,
            "records": self.records,
        }

    def _save(self) -> None:
        path = self.save_path
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
        try:
            with temporary.open("x", encoding="utf-8") as handle:
                json.dump(self._document(), handle, separators=(",", ":"), ensure_ascii=False)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
        except OSError as exc:
            raise SaveError(f"Failed to save game: {exc}") from exc
        finally:
            temporary.unlink(missing_ok=True)

    def _load(self) -> None:
        try:
            with self.save_path.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
            if (type(data) is not dict or data.get("version") != SAVE_VERSION
                    or data.get("realm_fingerprint") not in (GEOGRAPHY_FINGERPRINT, *PREVIOUS_GEOGRAPHY_FINGERPRINTS)
                    or type(data.get("seed")) is not int
                    or type(data.get("name")) is not str
                    or type(data.get("records")) is not list):
                raise ValueError("Unknown save format")
            if len(data["records"]) > MAX_RECORDS:
                raise ValueError("Save journal exceeds prototype limits")
            self.seed = data["seed"]
            self.start_city = data.get("start_city")
            if self.start_city not in START_LOCATIONS:
                raise ValueError("Unknown baseline starting location")
            self.story_enabled = data.get("story_enabled", False)
            if type(self.story_enabled) is not bool:
                raise ValueError("Invalid story enrollment flag")
            self.story_version = data.get("story_version")
            if self.story_version not in (None, STORY_ID, VILLAGE_STORY_ID, *TUTORIAL_VERSIONS) or (self.story_version in TUTORIAL_VERSIONS and (not self.story_enabled or self.start_city != START_VILLAGE)):
                raise ValueError("Invalid story version")
            self.lineage = data.get("lineage")
            if self.lineage not in LINEAGES:
                raise ValueError("Unknown lineage in save")
            self.name = data["name"]
            self.world = self._new_world()
            epoch = data.get("caravan_defense_epoch", sum(
                r["minutes"] for r in data["records"] if r.get("kind") == "advance"))
            if type(epoch) is not int or epoch < -1:
                raise ValueError("Invalid caravan defense epoch")
            self.world.caravans.defense_epoch = epoch
            cutoff = data.get("caravan_free_raids_after", len(data["records"]))
            if type(cutoff) is not int or not 0 <= cutoff <= len(data["records"]):
                raise ValueError("Invalid caravan free raid cutover")
            self._free_raids_after = cutoff
            interactive = data.get("caravan_interactive_after", len(data["records"]))
            if type(interactive) is not int or not 0 <= interactive <= len(data["records"]):
                raise ValueError("Invalid caravan interactive cutover")
            self._interactive_raids_after = interactive
            group = data.get("caravan_group_rounds_after", len(data["records"]))
            if type(group) is not int or not 0 <= group <= len(data["records"]):
                raise ValueError("Invalid caravan group rounds cutover")
            self._group_rounds_after = group
            combat = data.get("combat_rules_after", len(data["records"]))
            if type(combat) is not int or not 0 <= combat <= len(data["records"]):
                raise ValueError("Invalid combat cutover")
            self._combat_rules_after = combat
            limits = data.get("combat_limits_after", len(data["records"]))
            if type(limits) is not int or not 0 <= limits <= len(data["records"]):
                raise ValueError("Invalid combat limits cutover")
            self._combat_limits_after = limits
            escort_rules = data.get("caravan_escort_rules_after", len(data["records"]))
            if type(escort_rules) is not int or not 0 <= escort_rules <= len(data["records"]):
                raise ValueError("Invalid caravan escort cutover")
            self._escort_rules_after = escort_rules
            from ..content.combat_attributes import activate_attributes, TRAINING_EXPONENT, PREVIOUS_TRAINING_EXPONENT
            self._attributes_after = data.get("combat_attributes_after", len(data["records"]))
            self._attributes_at_start = data.get("combat_attributes_at_start", False)
            if type(self._attributes_after) is not int or not 0 <= self._attributes_after <= len(data["records"]) or type(self._attributes_at_start) is not bool:
                raise ValueError("Invalid combat attribute cutover")
            training_cutoff = data.get("scaled_training_after", len(data["records"]))
            if type(training_cutoff) is not int or not 0 <= training_cutoff <= len(data["records"]):
                raise ValueError("Invalid combat training cutover")
            self._scaled_training_after = training_cutoff
            curve_cutoff = data.get("training_060_after", len(data["records"]))
            if type(curve_cutoff) is not int or not training_cutoff <= curve_cutoff <= len(data["records"]):
                raise ValueError("Invalid combat training exponent cutover")
            self._training_060_after = curve_cutoff
            self._arena_daily_after = data.get("arena_daily_after", len(data["records"]))
            if type(self._arena_daily_after) is not int or not 0 <= self._arena_daily_after <= len(data["records"]):
                raise ValueError("Invalid Arena rules cutover")
            self._daily_mission_queue_after = data.get("daily_mission_queue_after", len(data["records"]))
            if type(self._daily_mission_queue_after) is not int or not 0 <= self._daily_mission_queue_after <= len(data["records"]):
                raise ValueError("Invalid daily mission cutover")
            self.world.daily_missions.legacy_rules = True
            self._tutorial_gathering_after = data.get("tutorial_gathering_after", len(data["records"]))
            if type(self._tutorial_gathering_after) is not int or not 0 <= self._tutorial_gathering_after <= len(data["records"]):
                raise ValueError("Invalid tutorial gathering cutover")
            tutorial = self.world.story_system.tutorial
            tutorial.legacy_gathering = True
            self._combat_entry_stamina_after = data.get("combat_entry_stamina_after", len(data["records"]))
            if type(self._combat_entry_stamina_after) is not int or not 0 <= self._combat_entry_stamina_after <= len(data["records"]):
                raise ValueError("Invalid combat stamina cutover")
            self._magic_stamina_after = data.get("magic_stamina_after", len(data["records"]))
            if type(self._magic_stamina_after) is not int or not 0 <= self._magic_stamina_after <= len(data["records"]):
                raise ValueError("Invalid magic practice cutover")
            self._racing_v2_after = data.get("arena_racing_v2_after",len(data["records"]))
            if type(self._racing_v2_after) is not int or not 0 <= self._racing_v2_after <= len(data["records"]):
                raise ValueError("Invalid racing rules cutover")
            self._long_races_after = data.get("arena_long_races_after", len(data["records"]))
            if type(self._long_races_after) is not int or not 0 <= self._long_races_after <= len(data["records"]):
                raise ValueError("Invalid long race rules cutover")
            self._location_rules_after = data.get("location_rules_after", len(data["records"]))
            if type(self._location_rules_after) is not int or not 0 <= self._location_rules_after <= len(data["records"]):
                raise ValueError("Invalid location rules cutover")
            self._item_finds_after = data.get("item_finds_after", len(data["records"]))
            if type(self._item_finds_after) is not int or not 0 <= self._item_finds_after <= len(data["records"]):
                raise ValueError("Invalid item finds rules cutover")
            self._equipment_rules_after = data.get("equipment_rules_after",len(data["records"]))
            if type(self._equipment_rules_after) is not int or not 0 <= self._equipment_rules_after <= len(data["records"]):
                raise ValueError("Invalid equipment rules cutover")
            self._career_rules_after = data.get("career_rules_after", len(data["records"]))
            if type(self._career_rules_after) is not int or not 0 <= self._career_rules_after <= len(data["records"]):
                raise ValueError("Invalid career rules cutover")
            self._property_rules_after = data.get("property_rules_after", len(data["records"]))
            if type(self._property_rules_after) is not int or not 0 <= self._property_rules_after <= len(data["records"]):
                raise ValueError("Invalid property rules cutover")
            for i, record in enumerate(data["records"]):
                self.world.companies_system.legacy_career_rules = i < self._career_rules_after
                self.world.housing_system.legacy_property_rules = i < self._property_rules_after
                self.world.combat.legacy_equipment_rules = i < self._equipment_rules_after
                self.world.wilderness.legacy_item_finds = i < self._item_finds_after
                self.world.wilderness.legacy_rules = i < self._location_rules_after
                self.world.encounters.legacy_rules = i < self._location_rules_after
                self.world.track_system.legacy_scheduled_distance = i < self._long_races_after
                self.world.track_system.legacy_rules = i < self._racing_v2_after
                self.world.city_contracts.legacy_rules = i < self._racing_v2_after
                self.world.combat.legacy_swing_stamina = i < self._combat_entry_stamina_after
                self.world.magic_system.legacy_mana_practice = i < self._magic_stamina_after
                self.world.arena_system.legacy_rules = i < self._arena_daily_after
                self.world.legacy_combat_training = i < training_cutoff
                self.world.training_exponent = PREVIOUS_TRAINING_EXPONENT if i < curve_cutoff else TRAINING_EXPONENT
                if i >= self._attributes_after:
                    activate_attributes(self.world, pending_hero=self._attributes_at_start)
                if i >= self._tutorial_gathering_after and tutorial.legacy_gathering:
                    tutorial.activate_gathering()
                if i >= self._daily_mission_queue_after and self.world.daily_missions.legacy_rules:
                    self.world.daily_missions.activate()
                self.world.caravans.legacy_raid_stakes = i < cutoff
                self.world.caravans.legacy_auto_raids = i < interactive
                self.world.caravans.legacy_group_rounds = i < group
                self.world.caravans.use_legacy_battle_rules(i < combat)
                self.world.combat.legacy_combat_limits = i < limits
                self.world.caravans.legacy_escort_rules = i < escort_rules
                self._replay(record)
            activate_attributes(self.world, pending_hero=self._attributes_at_start)
            self.world.wilderness.legacy_rules = False
            self.world.wilderness.legacy_item_finds = False
            self.world.combat.legacy_equipment_rules = False
            self.world.companies_system.legacy_career_rules = False
            self.world.housing_system.legacy_property_rules = False
            self.world.encounters.legacy_rules = False
            self.world.combat.legacy_swing_stamina = False
            self.world.magic_system.legacy_mana_practice = False
            self.world.track_system.legacy_rules = False
            self.world.track_system.legacy_scheduled_distance = False
            self.world.city_contracts.legacy_rules = False
            self.world.arena_system.legacy_rules = False
            if tutorial.legacy_gathering:
                tutorial.activate_gathering()
            if self.world.daily_missions.legacy_rules:
                self.world.daily_missions.activate()
            self.world.legacy_combat_training = False
            self.world.training_exponent = TRAINING_EXPONENT
            self.world.caravans.legacy_raid_stakes = False
            self.world.caravans.legacy_auto_raids = False
            self.world.caravans.legacy_group_rounds = False
            self.world.caravans.use_legacy_battle_rules(False)
            self.world.combat.legacy_combat_limits = False
            self.world.caravans.legacy_escort_rules = False
            self.world.combat.command_time = None
            self.world.assert_invariants()
            self.records = data["records"]
            # Older local saves don't have a creation timestamp. Use their
            # first recorded action (or file modification time if empty).
            if "created_at" in data:
                self.created_at = data["created_at"]
                if type(self.created_at) is not int or self.created_at < 0:
                    raise ValueError("Invalid character creation timestamp")
            elif self.records:
                self.created_at = int(datetime.fromisoformat(
                    self.records[0]["recorded_at"]).timestamp())
            else:
                self.created_at = int(self.save_path.stat().st_mtime)
        except (OSError, ValueError, TypeError, KeyError, ActionError, AssertionError) as exc:
            self.world = None
            raise SaveError(f"Cannot open saved world at {self.save_path}: {exc}") from exc

    def _replay(self, record: dict) -> None:
        """Replay the current save format, refusing obsolete rule metadata."""
        if type(record) is not dict:
            raise ValueError("Invalid journal record")
        recorded_at = record.get("recorded_at")
        if type(recorded_at) is not str or len(recorded_at) > 40:
            raise ValueError("Invalid event timestamp")
        try:
            timestamp = datetime.fromisoformat(recorded_at)
            if timestamp.tzinfo is None:
                raise ValueError("Missing timestamp timezone")
        except ValueError as exc:
            raise ValueError("Invalid event timestamp") from exc
        before = len(self.world.events)
        self.world.combat.command_time = round(timestamp.timestamp()*1000)
        if record.get("kind") == "combat_clock" and set(record) == {"kind", "recorded_at"} and not self.world.combat.legacy_combat_limits:
            self.world.combat.resolve_clock(self.world.combat.command_time)
        elif record.get("kind") == "advance" and set(record) == {
                "kind", "minutes", "recorded_at"}:
            self._advance_world(record["minutes"])
        elif record.get("kind") == "action":
            expected = {"kind", "name", "params", "id", "recorded_at"}
            name = record.get("name")
            if name == "flee_duel":
                expected.add("flee_success")
                if type(record.get("flee_success")) is not bool:
                    raise ValueError("Invalid saved flee roll")
                self.world._flee_success = record["flee_success"]
            if set(record) != expected or name not in (UI_ACTIONS | {"race_horse","arena_race"} | ({"complete_city_contract","start_city_contract","train_horse"} if self.world.track_system.legacy_rules else set())):
                raise ValueError("Unsupported journal action")
            self.world.wilderness.replaying = True
            try:
                self.world.execute(PLAYER_ID, name, record["params"], record["id"])
            finally:
                self.world._flee_success = None
                self.world.wilderness.replaying = False
        else:
            raise ValueError("Unknown journal record")
        for event in self.world.events[before:]:
            self.event_times[event.event_id] = recorded_at

    def _record(self, record: dict) -> object:
        if self.world is None:
            raise ActionError("Create a character first")
        if len(self.records) >= MAX_RECORDS:
            raise ActionError("Save journal full; snapshotting is not implemented")
        snapshot = deepcopy(self.world.state, history_memo(self.world.state))
        prior_events = len(self.world.events)
        recorded_at = datetime.fromtimestamp(time.time(), timezone.utc).isoformat()
        self.world.combat.command_time = round(datetime.fromisoformat(recorded_at).timestamp()*1000)
        self.world._durable_tx_owns_rollback = True
        try:
            if record["kind"] == "combat_clock":
                result = self.world.combat.resolve_clock(self.world.combat.command_time)
            elif record["kind"] == "advance":
                result = self._advance_world(record["minutes"])
            else:
                if record.get("name") == "flee_duel":
                    self.world._flee_success = bool(secrets.randbits(1))
                try:
                    result = self.world.execute(
                        PLAYER_ID, record["name"], record["params"], record["id"])
                finally:
                    # Store this exact roll in the journal before clearing it.
                    if record.get("name") != "flee_duel":
                        self.world._flee_success = None
            stored_record = {**record, "recorded_at": recorded_at}
            if record.get("name") == "flee_duel":
                stored_record["flee_success"] = bool(self.world._flee_success)
            self.records.append(stored_record)
            try:
                self._save()
            except Exception:
                self.records.pop()
                raise
            for event in self.world.events[prior_events:]:
                self.event_times[event.event_id] = stored_record["recorded_at"]
            self.world._flee_success = None
            return result
        except Exception:
            self.world.state = snapshot
            self.world._flee_success = None
            raise
        finally:
            self.world._durable_tx_owns_rollback = False
            self.world.combat.command_time = None

    def _tick_combat_clock(self):
        if self.world is not None:
            due = self.world.combat.next_deadline()
            if due is not None and due <= int(time.time()*1000):
                self._record({"kind":"combat_clock"})

    def action(self, name: str, params: dict, request_id: str) -> object:
        with self._lock:
            self._tick_combat_clock()
            if name not in UI_ACTIONS:
                raise ActionError("This action is not available in the web prototype")
            if not isinstance(params, dict) or not isinstance(request_id, str) or not (
                1 <= len(request_id) <= 80
            ):
                raise ActionError("Invalid action request")
            if self.world is None:
                raise ActionError("Create a character first")
            # Duplicate request IDs replay their original outcome, never charge twice.
            if request_id in self.world.state.command_receipts:
                return self.world.execute(PLAYER_ID, name, params, request_id)
            return self._record({
                "kind": "action", "name": name, "params": params, "id": request_id,
            })

    def _advance_world(self, minutes: int) -> None:
        if type(minutes) is not int or not 1 <= minutes <= ADVANCE_LIMIT:
            raise ActionError("Time advancement must be 1–1440 minutes")
        if self.world.state.duels:
            raise ActionError("Finish or flee your duel before advancing world time")
        self.world.advance(minutes)

    def advance(self, minutes: int) -> None:
        with self._lock:
            self._tick_combat_clock()
            self._record({"kind": "advance", "minutes": minutes})

    def snapshot(self) -> dict:
        with self._lock:
            self._tick_combat_clock()
            result = world_snapshot(self.world, PLAYER_ID, self.name, self.npc_names,
                                  {PLAYER_ID: self.name}, self.event_times, False,
                                  age_days=max(0, (int(time.time()) - self.created_at) // 86400))
            if self.started:
                result["notice_scope"] = str(self.created_at) + ":" + str(self.seed)
            return result

