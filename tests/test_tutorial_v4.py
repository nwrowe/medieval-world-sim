"""Revised Alderwick opening: authoritative dialogue, overnight rest and debt."""
import tempfile
import unittest
from pathlib import Path

from medieval_world_sim.content.combat_attributes import STARTING_STATS
from medieval_world_sim.content.tutorial import TUTORIAL_ID
from medieval_world_sim.errors import ActionError
from medieval_world_sim.web.session import GameSession


class TutorialV4Tests(unittest.TestCase):
    def test_both_dialogue_paths_and_four_timber_quest(self):
        for ask_where in (False, True):
            with self.subTest(ask_where=ask_where), tempfile.TemporaryDirectory() as d:
                path = Path(d) / "story.json"
                game = GameSession(path)
                game.create("Wayfarer", "elf" if ask_where else "human")
                serial = 0

                def action(name, **params):
                    nonlocal serial
                    serial += 1
                    return game.action(name, params, str(serial))

                def player():
                    return game.snapshot()["player"]

                def story():
                    return player()["story"]

                def quest(op, q):
                    return action(op + "_quest", quest_id=q)

                def dialogue(choice):
                    return action("quest_dialogue", choice=choice)

                def travel(x, y):
                    game.advance(action("explore_hex", x=x, y=y)["minutes"])

                self.assertEqual(story()["version"], TUTORIAL_ID)
                self.assertEqual(len(story()["opening_scenes"]), 3)
                self.assertEqual(story()["current"]["title"], "A Stranger at Dusk")
                self.assertEqual(story()["current"]["objectives"][0]["label"], "Speak with the tavern innkeeper")
                self.assertTrue(story()["opening_scenes"][0].startswith("You awaken to the smell of cookfires"))
                self.assertTrue(story()["opening_scenes"][1].startswith("You approach the small village"))
                self.assertIn("only stone building in the village", story()["opening_scenes"][2])
                self.assertEqual(player()["gold"], 0)
                self.assertEqual(player()["hp"], player()["max_hp"] // 2)
                self.assertEqual(player()["stamina"], player()["max_stamina"] // 2)
                self.assertEqual(player()["mana"], 0)
                action("allocate_combat_stats", stats=STARTING_STATS)
                with self.assertRaises(ActionError):
                    dialogue("speak")
                quest("accept", "shelter")
                self.assertEqual(story()["dialogue"]["node"], "unopened")
                self.assertEqual(story()["current"]["guide"], "tavern")
                with self.assertRaises(ActionError):
                    quest("complete", "shelter")
                with self.assertRaises(ActionError):
                    quest("interact", "shelter")
                dialogue("speak")
                self.assertEqual([o["id"] for o in story()["dialogue"]["options"]], ["no_coin", "where"])
                if ask_where:
                    dialogue("where")
                    self.assertIn("Aurelian Empire", story()["dialogue"]["text"])
                    # Reload mid-conversation: do not lose the branch.
                    game = GameSession(path)
                    self.assertEqual(story()["dialogue"]["node"], "where")
                dialogue("no_coin")
                self.assertEqual(story()["dialogue"]["node"], "work_after_where" if ask_where else "work")
                dialogue("yes")
                self.assertEqual(story()["dialogue"]["node"], "welcome")
                self.assertFalse(story()["dialogue"]["options"])
                with self.assertRaises(ActionError):
                    dialogue("yes")
                minute = game.world.minute
                mana = player()["mana"]
                quest("complete", "shelter")
                self.assertEqual(game.world.minute, minute)
                self.assertEqual(player()["hp"], player()["max_hp"])
                self.assertEqual(player()["stamina"], player()["max_stamina"])
                self.assertEqual(player()["mana"], mana)
                self.assertEqual(player()["gold"], 0)
                self.assertEqual(story()["current"]["guide"], "tavern")
                self.assertEqual(story()["current"]["objectives"][0]["target"], 4)
                self.assertIn("four bundles of dry timber", story()["current"]["text"])
                with self.assertRaises(ActionError):
                    quest("complete", "shelter")
                quest("accept", "firewood")
                with self.assertRaises(ActionError):
                    action("wilderness_gather", item="timber", quantity=1)
                travel(19, 22)
                for _ in range(3):
                    action("wilderness_gather", item="timber", quantity=1)
                travel(18, 22)
                self.assertFalse(story()["current"]["ready"])
                with self.assertRaises(ActionError):
                    quest("complete", "firewood")
                travel(19, 22)
                action("wilderness_gather", item="timber", quantity=1)
                self.assertFalse(story()["current"]["ready"])
                travel(18, 22)
                self.assertTrue(story()["current"]["ready"])
                quest("complete", "firewood")
                self.assertEqual(game.world.actors["hero"].inventory.get("timber", 0), 0)
                self.assertEqual(player()["gold"], 0)
                self.assertEqual(story()["current"]["id"], "thief")
                self.assertEqual(game.world.total_gold, game.world.initial_gold)
                restored = GameSession(path)
                self.assertEqual(restored.snapshot()["player"]["story"], story())
                self.assertEqual(restored.world.total_gold, game.world.total_gold)
                # Verify the unpaid firewood quest still leaves enough coin
                # for the later paid lodging quest and no progression dead-end.
                if ask_where:
                    quest("accept", "thief")
                    actor = game.world.actors["hero"]
                    action("equip", gear_id=actor.gear_ids[0])
                    travel(19, 22)
                    action("start_encounter", site_id="alderwick-thief")
                    for _ in range(15):
                        if not game.world.state.duels:
                            break
                        action("duel_turn", move="dagger", node_id="")
                    self.assertEqual(game.world.state.last_duels["hero"]["outcome"], "won")
                    travel(18, 22)
                    quest("complete", "thief")
                    self.assertEqual(player()["gold"], 12)
                    self.assertEqual(story()["available_count"], 3)
                    quest("accept", "rest")
                    action("rent_tavern_room")
                    quest("complete", "rest")
                    self.assertEqual(player()["gold"], 0)
                    self.assertEqual(game.world.total_gold, game.world.initial_gold)

    def test_multiplayer_dialogue_resume_does_not_restore_other_players(self):
        from medieval_world_sim.web.multiplayer import MultiplayerGame
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "realm.db"
            game = MultiplayerGame(path, require_invites=False, dev_fast_forward=True)
            try:
                a = game.register("tester", "safe passphrase for tests", "Testing Human")
                b = game.register("other", "safe passphrase for tests", "Testing Elf", lineage="elf")
                game.action(a, "allocate_combat_stats", {"stats": STARTING_STATS}, "stats")
                game.action(a, "accept_quest", {"quest_id": "shelter"}, "accept")
                game.action(a, "quest_dialogue", {"choice": "speak"}, "speak")
                game.action(a, "quest_dialogue", {"choice": "where"}, "where")
                self.assertEqual(game.snapshot(a)["player"]["story"]["dialogue"]["node"], "where")
                self.assertIsNone(game.snapshot(b)["player"]["story"]["dialogue"])
            finally:
                game.close()
            game = MultiplayerGame(path, require_invites=False, dev_fast_forward=True)
            try:
                self.assertEqual(game.snapshot(a)["player"]["story"]["dialogue"]["node"], "where")
                other_before = game.snapshot(b)["player"]
                game.action(a, "quest_dialogue", {"choice": "no_coin"}, "no-coin")
                game.action(a, "quest_dialogue", {"choice": "yes"}, "yes")
                game.action(a, "complete_quest", {"quest_id": "shelter"}, "rest")
                after = game.snapshot(a)["player"]
                self.assertEqual(after["hp"], after["max_hp"])
                self.assertEqual(after["stamina"], after["max_stamina"])
                self.assertEqual(after["story"]["current"]["id"], "firewood")
                for key in ("hp", "stamina", "mana", "story"):
                    self.assertEqual(game.snapshot(b)["player"][key], other_before[key])
                self.assertEqual(game.world.total_gold, game.world.initial_gold)
            finally:
                game.close()
