"""Daily mission credit, escrow, privacy, UTC-independent reset, and checkpoint migration."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from medieval_world_sim.content.combat_attributes import STARTING_STATS
from medieval_world_sim.content.magic_tree import NODES, PRACTICE_XP_CEILING
from medieval_world_sim.content.tutorial import THIEF_SITE_ID, TUTORIAL_ID
from medieval_world_sim.core.engine import WorldEngine
from medieval_world_sim.core.entities import Actor
from medieval_world_sim.core.exploration import reveal
from medieval_world_sim.errors import ActionError
from medieval_world_sim.systems.magic import grow_mana_capacity
from medieval_world_sim.web.checkpoint import _encode, _decode
from medieval_world_sim.web.chronicle import _friendly_event
from medieval_world_sim.web.ledger import current_rows
from medieval_world_sim.web.multiplayer import MultiplayerGame
from realm_fixtures import CapitalStartFixture


class DailyMissionTests(TestCase):
    def setUp(self):
        self.w = WorldEngine([Actor("hero", "human"), Actor("peer", "human")], modern_combat=True)
        self.w.daily_missions.legacy_rules = True
        for actor_id in ("hero", "peer"):
            self.w.choose_lineage(actor_id, "human")

    def mission(self, actor_id="hero"):
        return self.w.daily_missions.view(actor_id)

    def win(self, offer, spell=""):
        actor = self.w.actors["hero"]
        actor.wilderness_hex = None
        self.w.accept_bounty("hero", offer["site_id"])
        actor.wilderness_hex = (offer["x"], offer["y"])
        reveal(self.w, actor, actor.wilderness_hex)
        enemy = self.w.start_encounter("hero", offer["site_id"])["opponent_id"]
        self.w.actors[enemy].hp = 1
        with patch.object(self.w.combat, "_duel_rolls", return_value=(99, 99, 100)):
            result = self.w.duel_turn("hero", "cast" if spell else "fists", spell)
        self.assertEqual(result["outcome"], "won")

    def test_patrol_real_encounter_progress_once_daily_and_exact_gold(self):
        w = self.w
        actor = w.actors["hero"]
        offers = w.encounters.view("hero")["offers"]
        city = actor.city
        before = actor.gold
        city_gold = w.cities[city].gold
        self.assertEqual(self.mission()["status"], "available")
        w.accept_daily_mission("hero", "patrol", 0)
        self.assertEqual(w.cities[city].gold, city_gold - 30)
        self.assertIn(("escrow", "daily-mission:" + city, "hero", "gold", "gold", 30), current_rows(w))
        self.assertEqual(self.mission("peer")["status"], "available")
        with self.assertRaises(ActionError):
            w.accept_daily_mission("hero", "arcane", 0)
        with self.assertRaises(ActionError):
            w.claim_daily_mission("hero", 0)
        w._emit("encounter_finished", "peer", offers[0]["site_id"], "Enemy", "won", 0)
        w._emit("encounter_finished", "hero", THIEF_SITE_ID, "Thief", "won", 0)
        w._emit("encounter_finished", "hero", offers[0]["site_id"], "Enemy", "lost", 0)
        self.assertEqual(self.mission()["progress"], 0)
        self.win(offers[0])
        self.assertEqual(self.mission()["progress"], 1)
        self.win(offers[1])
        self.assertEqual(self.mission()["status"], "ready")
        result = w.execute("hero", "claim_daily_mission", {"day": 0}, "claim")
        self.assertEqual(w.execute("hero", "claim_daily_mission", {"day": 0}, "claim"), result)
        self.assertEqual(w.actors["hero"].gold, before + 30 + offers[0]["reward"] + offers[1]["reward"])
        self.assertEqual(self.mission()["status"], "claimed")
        with self.assertRaises(ActionError):
            w.claim_daily_mission("hero", 0)
        w.assert_invariants()

    def test_arcane_requires_mastery_and_damage_in_same_won_encounter(self):
        w = self.w
        self.assertFalse(self.mission()["offers"][1]["available"])
        with self.assertRaises(ActionError):
            w.accept_daily_mission("hero", "arcane", 0)
        actor = w.actors["hero"]
        spell = next(n for n in NODES.values() if n.school == "elemental" and n.tier == 1)
        actor.magic.unlocked.add(spell.id)
        actor.magic.school_xp[spell.school] = PRACTICE_XP_CEILING[spell.tier]
        grow_mana_capacity(actor)
        offers = w.encounters.view("hero")["offers"]
        w.accept_daily_mission("hero", "arcane", 0)
        self.win(offers[0])
        self.assertEqual(self.mission()["progress"], 0)
        # Spell damage during a lost encounter must not qualify a later victory.
        w._emit("duel_started", "hero", "pve:example:hero", 0)
        w._emit("duel_round", "hero", "pve:example:hero", 1, "cast", 1, 0)
        w._emit("encounter_finished", "hero", "example", "Enemy", "lost", 0)
        self.assertEqual(self.mission()["progress"], 0)
        self.win(offers[1], spell.id)
        self.assertEqual(self.mission()["status"], "ready")
        w.claim_daily_mission("hero", 0)
        w.assert_invariants()

    def test_arena_mission_uses_real_gauntlet_wins(self):
        w = self.w
        w.accept_daily_mission("hero", "arena", 0)
        self.assertEqual(self.mission()["progress"], 0)
        result = w.start_gauntlet("hero")
        for stage in range(1, 4):
            w.actors[result["opponent_id"]].hp = 1
            with patch.object(w.combat, "_duel_rolls", return_value=(99, 99, 100)):
                w.duel_turn("hero", "fists", "")
            self.assertEqual(self.mission()["progress"], stage)
            if stage < 3:
                result = w.continue_gauntlet("hero")
        w.claim_gauntlet("hero")
        self.assertEqual(self.mission()["status"], "ready")
        w.claim_daily_mission("hero", 0)
        self.assertEqual(self.mission()["status"], "claimed")
        w.assert_invariants()

    def test_midnight_refunds_unclaimed_escrow_and_rejects_stale_day(self):
        w = self.w
        w.minute = 1439
        city = w.actors["hero"].city
        initial = w.cities[city].gold
        w.accept_daily_mission("hero", "patrol", 0)
        # Isolate daily city spending to verify the exact escrow refund.
        with patch.object(w.city_demand, "settle_day"):
            w.advance(1)
        self.assertEqual(w.cities[city].gold, initial)
        self.assertEqual(self.mission()["status"], "available")
        self.assertNotIn("hero", w.state.daily_missions)
        with self.assertRaises(ActionError):
            w.accept_daily_mission("hero", "patrol", 0)
        w.accept_daily_mission("hero", "patrol", 1)
        self.assertEqual(self.mission()["day"], 1)

    def test_tutorial_lock_and_additive_checkpoint_migration(self):
        w = self.w
        w.story_system.enroll("hero", TUTORIAL_ID)
        self.assertEqual(self.mission()["status"], "locked")
        with self.assertRaises(ActionError):
            w.accept_daily_mission("hero", "patrol", 0)
        encoded = _encode(w.state)
        del encoded["values"]["daily_missions"]
        restored = _decode(encoded)
        self.assertEqual(restored.daily_missions, {})

    def test_chronicle_presentation(self):
        w = self.w
        cases = [
            ("quest_accepted", ("hero", "steel", "Steel and Resolve", "Long text", ["Objective"]), "Quests", "Accepted quest: Steel and Resolve"),
            ("quest_completed", ("hero", "steel", "Steel and Resolve", "Long conclusion", 20), "Quests", "Completed quest: Steel and Resolve"),
            ("wilderness_gathered", ("hero", 12, 12, "iron_ore", 3, 15, 4), "Gathering", "Gathered 3 iron ore"),
            ("lineage_chosen", ("hero", "human"), "Progression", "You selected human as your character lineage"),
        ]
        for kind, payload, category, expected in cases:
            w._emit(kind, *payload)
            event = _friendly_event(w.events[-1])
            self.assertEqual((event["category"], event["text"]), (category, expected))


class DailyMissionCheckpointTests(CapitalStartFixture, TestCase):
    def test_private_acceptance_and_escrow_survive_restart(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "realm.sqlite3"
            game = MultiplayerGame(path, require_invites=False, dev_fast_forward=True)
            try:
                a = game.register("alice", "secure test password", "Alice", lineage="human")
                b = game.register("bobby", "secure test password", "Bob", lineage="human")
                for actor in (a, b):
                    game.action(actor, "allocate_combat_stats", {"stats": STARTING_STATS}, "allocate")
                game.action(a, "accept_daily_mission", {"mission_id": "frontier", "day": 0}, "mission")
                prior = game.snapshot(a)["player"]["daily_missions"]
                self.assertEqual(prior["missions"][0]["status"], "active")
                self.assertEqual(game.snapshot(b)["player"]["daily_missions"]["missions"][0]["status"], "available")
                game.create_checkpoint()
            finally:
                game.close()
            game = MultiplayerGame(path, require_invites=False, dev_fast_forward=True)
            try:
                self.assertEqual(game.snapshot(a)["player"]["daily_missions"], prior)
                self.assertEqual(game.world.state.daily_missions[a]["entries"][0]["escrow"], 30)
                game.world.assert_invariants()
            finally:
                game.close()


class DailyMissionQueueTests(TestCase):
    def setUp(self):
        self.w = WorldEngine([Actor("hero", "human"), Actor("peer", "human")], modern_combat=True)
        for actor_id in ("hero", "peer"):
            self.w.choose_lineage(actor_id, "human")

    def cards(self, actor="hero"):
        return self.w.daily_missions.view(actor)["missions"]

    def midnight(self, day):
        # Advance via the real nightly mission scheduler.
        self.w.advance(day * 1440 - self.w.minute)

    def test_backlog_capacity_and_no_same_day_refill(self):
        w = self.w
        self.assertEqual([(m["day"], m["id"]) for m in self.cards()], [(0, "frontier")])
        self.midnight(1)
        self.midnight(2)
        self.assertEqual([m["day"] for m in self.cards()], [0, 1, 2])
        self.midnight(3)
        self.midnight(4)
        self.assertEqual([m["day"] for m in self.cards()], [0, 1, 2])
        w.accept_daily_mission("hero", "frontier", 0)
        w._emit("gauntlet_bout_won", "hero", 1, 0)
        w._emit("gauntlet_bout_won", "hero", 2, 0)
        self.assertEqual(self.cards()[0]["status"], "ready")
        w.claim_daily_mission("hero", 0)
        self.assertEqual([m["day"] for m in self.cards()], [1, 2])
        self.midnight(5)
        self.assertEqual([m["day"] for m in self.cards()], [1, 2, 5])
        self.assertEqual([m["day"] for m in self.cards("peer")], [0, 1, 2])
        self.assertEqual(self.cards()[-1]["id"], "frontier")
        w.assert_invariants()

    def test_all_three_concurrent_missions_and_escrow(self):
        w = self.w
        self.midnight(2)
        actor = w.actors["hero"]
        for entry in self.cards():
            w.accept_daily_mission("hero", entry["id"], entry["day"])
        with self.assertRaises(ActionError):
            w.accept_daily_mission("hero", "supplies", 1)
        with self.assertRaises(ActionError):
            w.claim_daily_mission("hero", 1)
        self.assertIn(("escrow", "daily-mission:" + actor.city, "hero", "gold", "gold", 90),
                      current_rows(w))
        self.midnight(3)
        self.assertIn(("escrow", "daily-mission:" + actor.city, "hero", "gold", "gold", 90),
                      current_rows(w))
        w._emit("wilderness_gathered", "peer", 12, 12, "timber", 3, 5, 0)
        w._emit("wilderness_gathered", "hero", 12, 12, "timber", 3, 5, 0)
        self.assertEqual(self.cards()[1]["progress"], 3)
        result = w.start_gauntlet("hero")
        for stage in range(1, 4):
            w.actors[result["opponent_id"]].hp = 1
            with patch.object(w.combat, "_duel_rolls", return_value=(99, 99, 100)):
                w.duel_turn("hero", "fists", "")
            if stage < 3:
                result = w.continue_gauntlet("hero")
        w.claim_gauntlet("hero")
        self.assertEqual([m["status"] for m in self.cards()], ["ready", "active", "ready"])
        w._emit("wilderness_gathered", "hero", 12, 12, "iron_ore", 3, 5, 0)
        self.assertEqual(self.cards()[1]["progress"], 4)
        before_claims = w.actors["hero"].gold
        for day in (2, 0, 1):
            w.claim_daily_mission("hero", day)
        self.assertEqual(w.actors["hero"].gold, before_claims + 90)
        self.assertEqual(self.cards(), [])
        self.assertEqual(len(self.cards("peer")), 3)
        with self.assertRaises(ActionError):
            w.claim_daily_mission("hero", 0)
        w.assert_invariants()

    def test_gather_mission_credits_real_harvest_only_after_acceptance(self):
        w = self.w
        self.midnight(1)
        actor = w.actors["hero"]
        villages = {(site.x, site.y) for site in w.geography.sites if site.kind == "village"}
        tile, item = next((tile, item) for tile in w.geography.tiles
                          if (tile.x, tile.y) not in villages
                          for item in tile.resources if w.wilderness._available(tile, item) >= 4)
        actor.wilderness_hex = (tile.x, tile.y)
        reveal(w, actor, actor.wilderness_hex)
        w.wilderness_gather("hero", item, 1)
        self.assertEqual(self.cards()[1]["progress"], 0)
        w.accept_daily_mission("hero", "supplies", 1)
        for _ in range(3):
            w.wilderness_gather("hero", item, 1)
        self.assertEqual(self.cards()[1]["progress"], 3)
        w.assert_invariants()

    def test_frontier_counts_melee_or_magic_bounty_victories(self):
        w = self.w
        actor = w.actors["hero"]
        spell = next(n for n in NODES.values() if n.school == "elemental" and n.tier == 1)
        actor.magic.unlocked.add(spell.id)
        actor.magic.school_xp[spell.school] = PRACTICE_XP_CEILING[spell.tier]
        grow_mana_capacity(actor)
        offers = w.encounters.view("hero")["offers"]
        w.accept_daily_mission("hero", "frontier", 0)
        DailyMissionTests.win(self, offers[0])
        self.assertEqual(self.cards()[0]["progress"], 1)
        DailyMissionTests.win(self, offers[1], spell.id)
        self.assertEqual(self.cards()[0]["status"], "ready")
        w.assert_invariants()

    def test_legacy_migration_retains_old_progress_and_reward(self):
        w = self.w
        w.state.daily_missions.clear()
        w.daily_missions.legacy_rules = True
        w.accept_daily_mission("hero", "patrol", 0)
        w._emit("encounter_finished", "hero", "example", "Enemy", "won", 0)
        gold = w.total_gold
        prior_ledger = current_rows(w)
        w.daily_missions.activate()
        self.assertEqual(current_rows(w), prior_ledger)
        self.assertEqual(w.total_gold, gold)
        self.assertEqual(self.cards()[0]["progress"], 1)
        self.assertEqual(self.cards()[0]["id"], "patrol")
        self.midnight(1)
        self.assertEqual([m["day"] for m in self.cards()], [0, 1])
        w._emit("encounter_finished", "hero", "another", "Enemy", "won", 0)
        w.claim_daily_mission("hero", 0)
        self.assertEqual(len(self.cards()), 1)
        w.assert_invariants()


class DailyMissionQueueReplayTests(CapitalStartFixture, TestCase):
    def test_upgrade_old_journal_and_replay_new_commands(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "realm.sqlite3"
            game = MultiplayerGame(path, require_invites=False, dev_fast_forward=True)
            try:
                game.world.daily_missions.legacy_rules = True
                actor = game.register("alice", "secure test password", "Alice", lineage="human")
                game.action(actor, "allocate_combat_stats", {"stats": STARTING_STATS}, "allocate")
                game.action(actor, "accept_daily_mission", {"mission_id": "patrol", "day": 0}, "old")
                game.db.execute("DELETE FROM world_meta WHERE name='daily_mission_queue_after'")
                game.create_checkpoint()
            finally:
                game.close()
            game = MultiplayerGame(path, require_invites=False, dev_fast_forward=True)
            try:
                self.assertEqual(game.snapshot(actor)["player"]["daily_missions"]["missions"][0]["id"], "patrol")
                game.advance(actor, 1440, "midnight")
                game.action(actor, "accept_daily_mission", {"mission_id": "frontier", "day": 1}, "new")
                expected = game.snapshot(actor)["player"]["daily_missions"]
                holdings = current_rows(game.world)
                game.db.execute("DELETE FROM world_checkpoints")
            finally:
                game.close()
            game = MultiplayerGame(path, require_invites=False, dev_fast_forward=True)
            try:
                self.assertEqual(game.snapshot(actor)["player"]["daily_missions"], expected)
                self.assertEqual(current_rows(game.world), holdings)
                game.world.assert_invariants()
            finally:
                game.close()
