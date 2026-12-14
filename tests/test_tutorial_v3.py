"""Innkeeper-led onboarding, actual actions and private quest progress."""
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from medieval_world_sim.content.combat_attributes import STARTING_STATS
from medieval_world_sim.content.tutorial import LEGACY_TUTORIAL_ID as TUTORIAL_ID
from medieval_world_sim.errors import ActionError
from medieval_world_sim.web.session import GameSession


class TutorialV3Tests(unittest.TestCase):
    def setUp(self):
        for module in ("session", "accounts"):
            fixture = patch(f"medieval_world_sim.web.{module}.NEW_VILLAGE_STORY_ID", TUTORIAL_ID)
            fixture.start()
            self.addCleanup(fixture.stop)

    def test_real_quest_actions_and_replay(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "tutorial.json"
            game = GameSession(path)
            game.create("Wayfarer")
            serial = 0

            def action(name, **params):
                nonlocal serial
                serial += 1
                return game.action(name, params, str(serial))

            def story():
                return game.snapshot()["player"]["story"]

            def quest(op, q):
                return action(op + "_quest", quest_id=q)

            def travel(x, y):
                game.advance(action("explore_hex", x=x, y=y)["minutes"])

            self.assertEqual(story()["version"], TUTORIAL_ID)
            self.assertEqual(game.snapshot()["player"]["gold"], 0)
            self.assertEqual(set(story()["hidden_pages"]), {"magic", "guilds", "training-yard"})
            self.assertEqual(story()["available_count"], 1)
            action("allocate_combat_stats", stats=STARTING_STATS)
            with self.assertRaises(ActionError):
                quest("complete", "shelter")
            quest("accept", "shelter")
            self.assertEqual((story()["available_count"], story()["active_count"]), (0, 1))
            self.assertTrue(any(e["kind"] == "quest_accepted" for e in game.snapshot()["events"]))
            with self.assertRaises(ActionError):
                quest("complete", "shelter")
            quest("interact", "shelter")
            quest("complete", "shelter")
            quest("accept", "firewood")
            with self.assertRaises(ActionError):
                action("wilderness_gather", item="timber", quantity=1)
            travel(19, 22)
            action("wilderness_gather", item="timber", quantity=1)
            action("wilderness_gather", item="timber", quantity=1)
            with self.assertRaises(ActionError):
                quest("complete", "firewood")
            travel(18, 22)
            quest("complete", "firewood")
            self.assertEqual(game.world.actors["hero"].gold, 24)
            with self.assertRaises(ActionError):
                quest("complete", "firewood")
            quest("accept", "thief")
            actor = game.world.actors["hero"]
            action("equip", gear_id=actor.gear_ids[0])
            travel(19, 22)
            self.assertTrue(story()["current"]["can_fight"])
            action("start_encounter", site_id="alderwick-thief")
            for _ in range(15):
                if not game.world.state.duels:
                    break
                action("duel_turn", move="dagger", node_id="")
            self.assertEqual(game.world.state.last_duels["hero"]["outcome"], "won")
            travel(18, 22)
            quest("complete", "thief")
            self.assertEqual(actor.gold, 36)
            self.assertEqual(story()["available_count"], 3)
            self.assertEqual(set(story()["hidden_pages"]), {"magic", "guilds"})
            quest("accept", "training")
            self.assertEqual((story()["available_count"], story()["active_count"]), (2, 1))
            action("train_combat", attribute="strength", stamina=10)
            quest("complete", "training")
            quest("accept", "rest")
            action("rent_tavern_room")
            quest("complete", "rest")
            quest("accept", "letter")
            quest("interact", "letter")
            quest("complete", "letter")
            quest("accept", "road")
            game.advance(action("travel", destination="crownreach"))
            quest("complete", "road")
            self.assertEqual(story()["available_count"], 3)
            self.assertEqual(story()["hidden_pages"], [])
            for q in ("armory", "magic", "guilds"):
                quest("accept", q)
            for q in ("armory", "guilds"):
                quest("interact", q)
                quest("complete", q)
            action("unlock_magic", node_id="divination.read_omens")
            action("practice_magic", node_id="divination.read_omens")
            quest("complete", "magic")
            quest("accept", "oath")
            quest("complete", "oath")
            self.assertEqual(story()["status"], "complete")
            self.assertEqual(game.world.total_gold, game.world.initial_gold)
            restored = GameSession(path)
            self.assertEqual(restored.snapshot()["player"]["story"], story())

    def test_multiplayer_quest_private_and_durable(self):
        from medieval_world_sim.web.multiplayer import MultiplayerGame
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "realm.db"
            game = MultiplayerGame(path, require_invites=False, dev_fast_forward=True)
            try:
                a = game.register("tester", "safe passphrase for tests", "Testing Human")
                b = game.register("other", "safe passphrase for tests", "Testing Elf", lineage="elf")
                self.assertEqual(game.snapshot(a)["player"]["gold"], 0)
                game.action(a, "allocate_combat_stats", {"stats": STARTING_STATS}, "stats")
                game.action(a, "accept_quest", {"quest_id": "shelter"}, "accept")
                self.assertEqual(game.snapshot(a)["player"]["story"]["active_count"], 1)
                self.assertNotIn("quest_accepted", [e["kind"] for e in game.snapshot(b)["events"]])
                self.assertEqual(game.world.total_gold, game.world.initial_gold)
            finally:
                game.close()
            game = MultiplayerGame(path, require_invites=False, dev_fast_forward=True)
            try:
                self.assertEqual(game.snapshot(a)["player"]["story"]["active_count"], 1)
                self.assertEqual(game.snapshot(b)["player"]["story"]["available_count"], 1)
                self.assertEqual(game.world.total_gold, game.world.initial_gold)
            finally:
                game.close()
