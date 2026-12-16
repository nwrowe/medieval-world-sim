"""Private dungeon progression, loot, cooldowns, and restart-safe ownership."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from medieval_world_sim.content.combat_attributes import STARTING_STATS
from medieval_world_sim.content.dungeons import DUNGEONS
from medieval_world_sim.content.loot import LOOT_TABLES, roll
from medieval_world_sim.content.tutorial import TUTORIAL_ID
from medieval_world_sim.core.engine import WorldEngine
from medieval_world_sim.core.entities import Actor
from medieval_world_sim.core.exploration import reveal
from medieval_world_sim.errors import ActionError
from medieval_world_sim.web.checkpoint import _encode, _decode
from medieval_world_sim.web.ledger import current_rows
from medieval_world_sim.web.multiplayer import MultiplayerGame
from medieval_world_sim.web.projection import last_duel_projection
from realm_fixtures import CapitalStartFixture, chart_multiplayer

SITE = "site-030"


class DungeonTests(TestCase):
    def setUp(self):
        self.w = WorldEngine([Actor("hero", "human"), Actor("peer", "human")], modern_combat=True)
        for actor_id in ("hero", "peer"):
            self.w.choose_lineage(actor_id, "human")
        self.site = self.w.encounters.site(SITE)

    def arrive(self, actor_id="hero"):
        actor = self.w.actors[actor_id]
        actor.wilderness_hex = (self.site.x, self.site.y)
        reveal(self.w, actor, actor.wilderness_hex)

    def view(self, actor_id="hero"):
        return self.w.dungeons.view(actor_id, self.site)

    def win(self, actor_id="hero"):
        w = self.w
        opponent = w.fight_dungeon(actor_id, SITE)["opponent_id"]
        w.actors[opponent].hp = 1
        with patch.object(w.combat, "_duel_rolls", return_value=(99,99,100)):
            result = w.duel_turn(actor_id, "fists", "")
        self.assertEqual(result["outcome"], "won")
        self.assertEqual(result["gold"], 0)
        self.assertNotIn(opponent, w.actors)
        return result

    def test_three_rooms_and_one_claim_preserve_gold(self):
        w = self.w
        with self.assertRaisesRegex(ActionError, "Travel"):
            w.fight_dungeon("hero", SITE)
        self.arrive()
        self.arrive("peer")
        before = w.total_gold
        stamina = w.actors["hero"].stamina
        for i in range(3):
            result = self.win()
            self.assertEqual(result["opponent_name"], DUNGEONS[SITE].rooms[i].enemy)
            self.assertEqual(self.view()["cleared"], i + 1)
            self.assertEqual(self.view("peer")["cleared"], 0)
        self.assertEqual(w.actors["hero"].stamina, stamina - 60)
        self.assertEqual(self.view()["status"], "ready")
        expected = self.view()["loot"]
        recorded = last_duel_projection(w, "hero", {"hero":"Hero"})
        self.assertEqual(recorded["opponent_name"], "Hollowmere Guardian")
        self.assertEqual(recorded["dungeon"]["status"], "ready")
        with self.assertRaises(ActionError):
            w.fight_dungeon("hero", SITE)
        result = w.execute("hero", "claim_dungeon_loot", {"site_id":SITE}, "claim")
        self.assertEqual(result["item"], expected["item"])
        self.assertEqual(w.execute("hero", "claim_dungeon_loot", {"site_id":SITE}, "claim"), result)
        with self.assertRaises(ActionError):
            w.claim_dungeon_loot("hero", SITE)
        self.assertEqual(self.view()["status"], "claimed")
        self.assertEqual(w.total_gold, before)
        w.advance(1440)
        self.assertEqual(self.view()["status"], "available")
        w.assert_invariants()

    def test_bounty_stays_separate_and_flee_ends_run(self):
        w = self.w
        with patch.object(w.encounters, "offers", return_value=[self.site]):
            w.accept_bounty("hero", SITE)
        self.arrive()
        self.win()
        self.assertEqual(w.state.bounties["hero"][1], SITE)
        w.fight_dungeon("hero", SITE)
        w._flee_success = True
        self.assertEqual(w.flee_duel("hero")["outcome"], "fled")
        self.assertEqual(self.view()["status"], "failed")
        self.assertEqual(self.view()["cleared"], 1)
        with self.assertRaises(ActionError):
            w.claim_dungeon_loot("hero", SITE)
        with self.assertRaises(ActionError):
            w.fight_dungeon("hero", SITE)
        # Standard bounty still exists and has its own independent cooldown.
        w.start_encounter("hero", SITE)
        w._flee_success = True
        w.flee_duel("hero")
        w.assert_invariants()

    def test_tutorial_lock_and_old_checkpoint(self):
        w = self.w
        w.story_system.enroll("hero", TUTORIAL_ID)
        self.arrive()
        self.assertIsNone(self.view())
        with self.assertRaisesRegex(ActionError, "introductory"):
            w.fight_dungeon("hero", SITE)
        encoded = _encode(w.state)
        del encoded["values"]["dungeon_runs"]
        self.assertEqual(_decode(encoded).dungeon_runs, {})

    def test_rare_gear_and_full_inventory_do_not_reroll(self):
        w = self.w
        self.arrive()
        rare = LOOT_TABLES["hollowmere_v1"][-1]
        with patch("medieval_world_sim.systems.dungeons.roll", return_value=rare):
            for _ in range(3):
                self.win()
        self.assertEqual(self.view()["loot"]["item"], rare.item)
        actor = w.actors["hero"]
        actor.inventory["timber"] = w.housing_system.travel_cargo_limit(actor)
        self.assertTrue(self.view()["cargo_full"])
        with self.assertRaisesRegex(ActionError, "Make room"):
            w.claim_dungeon_loot("hero", SITE)
        self.assertEqual(self.view()["loot"]["item"], rare.item)
        w.actors["hero"].inventory.clear()
        result = w.claim_dungeon_loot("hero", SITE)
        gear = w.gear[result["gear_id"]]
        self.assertEqual((gear.kind, gear.quality, gear.origin), (rare.item, rare.quality, "dungeon"))
        self.assertIn(("actor","hero","","gear",str(gear.id),1), current_rows(w))
        w.assert_invariants()

    def test_weighted_loot_is_stable_and_catalogued(self):
        from collections import Counter
        from medieval_world_sim.content.catalog import GOODS
        from medieval_world_sim.content.equipment_specs import GEAR
        counts = Counter(roll("hollowmere_v1", b"test-key", str(i)) for i in range(2000))
        self.assertEqual(set(counts), set(LOOT_TABLES["hollowmere_v1"]))
        for drop in counts:
            self.assertIn(drop.item, GEAR if drop.quality else GOODS)
            self.assertAlmostEqual(counts[drop]/2000, drop.weight/100, delta=.04)
        self.assertEqual(roll("hollowmere_v1", b"test-key", "test"), roll("hollowmere_v1", b"test-key", "test"))


class DungeonRestartTests(CapitalStartFixture, TestCase):
    def test_checkpoint_active_room_and_replay_loot(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "realm.sqlite3"
            game = MultiplayerGame(path, require_invites=False, dev_fast_forward=True)
            try:
                aid = game.register("tester", "secure test password", "Tester", lineage="human")
                peer = game.register("peer", "secure test password", "Peer", lineage="human")
                game.action(aid, "allocate_combat_stats", {"stats": STARTING_STATS}, "allocate")
                game.action(peer, "allocate_combat_stats", {"stats": STARTING_STATS}, "allocate")
                # A trained fixture keeps the restart test independent of gameplay tuning.
                a = game.world.actors[aid]
                for stat in STARTING_STATS:
                    setattr(a.progression, stat, 500)
                chart_multiplayer(game, aid, peer)
                site = game.world.encounters.site(SITE)
                for actor in (aid, peer):
                    game.action(actor, "explore_hex", {"x":site.x,"y":site.y}, "travel")
                    arrival = game.world.actors[actor].arrival_minute
                    game.advance(actor, arrival-game.world.minute, "arrive")
                game.action(aid, "fight_dungeon", {"site_id": SITE}, "fight1")
                self.assertEqual(game.snapshot(aid)["duel"]["dungeon"]["stage"], 1)
                self.assertIsNone(game.snapshot(peer)["duel"])
                self.assertEqual(game.snapshot(peer)["wilderness"]["sites"][0]["dungeon"]["status"], "available")
                game.create_checkpoint()
            finally:
                game.close()
            game = MultiplayerGame(path, require_invites=False, dev_fast_forward=True)
            try:
                self.assertEqual(game.snapshot(aid)["duel"]["opponent_name"], "Restless Sentry")
                for room in range(1, 4):
                    if room > 1:
                        game.action(aid, "fight_dungeon", {"site_id":SITE}, f"fight{room}")
                    for round_num in range(15):
                        result = game.action(aid, "duel_turn", {"move":"fists","node_id":""}, f"room{room}-round{round_num}")
                        if result["outcome"] != "ongoing":
                            break
                    self.assertEqual(result["outcome"], "won")
                expected = game.snapshot(aid)["wilderness"]["sites"][0]["dungeon"]["loot"]
                result = game.action(aid, "claim_dungeon_loot", {"site_id":SITE}, "claim")
                self.assertEqual(result["item"], expected["item"])
                holdings = current_rows(game.world)
            finally:
                game.close()
            game = MultiplayerGame(path, require_invites=False, dev_fast_forward=True)
            try:
                self.assertEqual(current_rows(game.world), holdings)
                self.assertEqual(game.action(aid, "claim_dungeon_loot", {"site_id":SITE}, "claim"), result)
                self.assertEqual(game.snapshot(aid)["wilderness"]["sites"][0]["dungeon"]["status"], "claimed")
                game.world.assert_invariants()
            finally:
                game.close()
