"""Revised Alderwick opening: authoritative dialogue, overnight rest and debt."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from medieval_world_sim.content.combat_attributes import STARTING_STATS
from medieval_world_sim.content.tutorial import DIALOGUE_TUTORIAL_ID, GUIDED_ROUTE_TUTORIAL_ID, ROUTE_VERSIONS, CURRENT_RULE_VERSIONS, PREVIOUS_TUTORIAL_ID, TUTORIAL_ID, TUTORIAL_TEXT, V6_TEXT
from medieval_world_sim.errors import ActionError
from medieval_world_sim.web.session import GameSession


class TutorialV4Tests(unittest.TestCase):
    version = DIALOGUE_TUTORIAL_ID

    def setUp(self):
        for module in ("session", "accounts"):
            fixture = patch(f"medieval_world_sim.web.{module}.NEW_VILLAGE_STORY_ID", self.version)
            fixture.start()
            self.addCleanup(fixture.stop)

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

                self.assertEqual(story()["version"], self.version)
                revised = self.version in ROUTE_VERSIONS
                v6 = self.version in CURRENT_RULE_VERSIONS
                v7 = self.version == TUTORIAL_ID
                wood_hex = (20, 22) if v6 else (19, 22)
                if revised:
                    self.assertEqual(game.snapshot()["world_map"]["towns"], [])
                    self.assertEqual(game.snapshot()["world_map"]["explored_count"], 19)
                    with self.assertRaises(ActionError):
                        action("travel", destination="crownreach")
                self.assertEqual(len(story()["opening_scenes"]), 3)
                text = V6_TEXT if self.version == PREVIOUS_TUTORIAL_ID else TUTORIAL_TEXT
                copy = text["quests"]
                lines = text["elin_dialogue"]
                if v6:
                    self.assertEqual(story()["opening_scenes"], text["opening_scenes"])
                    self.assertEqual(story()["current"]["title"], copy["shelter"]["title"])
                    self.assertEqual(story()["current"]["objectives"][0]["label"], copy["shelter"]["objectives"]["innkeeper"])
                else:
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
                if v6:
                    self.assertEqual(story()["dialogue"]["text"], lines["unopened"]["text"])
                    self.assertEqual(story()["dialogue"]["options"][0]["label"], lines["unopened"]["choices"]["speak"])
                elif revised:
                    self.assertEqual(story()["dialogue"]["text"], "You step towards the inn and open the door.")
                    self.assertEqual(story()["dialogue"]["options"][0]["label"], "Step into the tavern")
                self.assertEqual(story()["current"]["guide"], "tavern")
                with self.assertRaises(ActionError):
                    quest("complete", "shelter")
                with self.assertRaises(ActionError):
                    quest("interact", "shelter")
                dialogue("speak")
                self.assertEqual([o["id"] for o in story()["dialogue"]["options"]], ["no_coin", "where"])
                if ask_where:
                    dialogue("where")
                    if v6:
                        self.assertEqual(story()["dialogue"]["text"], lines["where"]["text"])
                    else:
                        self.assertIn("Aurelian Empire", story()["dialogue"]["text"])
                    # Reload mid-conversation: do not lose the branch.
                    game = GameSession(path)
                    self.assertEqual(story()["dialogue"]["node"], "where")
                dialogue("no_coin")
                self.assertEqual(story()["dialogue"]["node"], "work_after_where" if ask_where else "work")
                if v6:
                    self.assertEqual(story()["dialogue"]["text"], lines[story()["dialogue"]["node"]]["text"])
                elif revised:
                    self.assertIn("She stops, eyeing you suspiciously.", story()["dialogue"]["text"])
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
                if v6:
                    self.assertEqual(story()["current"]["text"], copy["firewood"]["description"])
                else:
                    self.assertIn("four bundles of dry timber", story()["current"]["text"])
                    if revised:
                        self.assertIn("dwindling woodpile", story()["current"]["text"])
                        self.assertIn("room and board is paid", story()["current"]["text"])
                with self.assertRaises(ActionError):
                    quest("complete", "shelter")
                quest("accept", "firewood")
                with self.assertRaises(ActionError):
                    action("wilderness_gather", item="timber", quantity=1)
                self.assertEqual(story()["current"]["map_target"], list(wood_hex))
                if v6:
                    travel(19, 22)
                    action("wilderness_gather", item="timber", quantity=1)
                    self.assertEqual(story()["current"]["objectives"][0]["progress"], 1)
                    self.assertEqual(story()["current"]["guide"], "gathering")
                    self.assertIsNone(story()["current"]["map_target"])
                travel(*wood_hex)
                for _ in range(2 if v6 else 3):
                    action("wilderness_gather", item="timber", quantity=1)
                travel(18, 22)
                self.assertFalse(story()["current"]["ready"])
                with self.assertRaises(ActionError):
                    quest("complete", "firewood")
                travel(*wood_hex)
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
                if ask_where:
                    if revised:
                        if v6:
                            self.assertEqual(story()["current"]["text"], copy["thief"]["description"])
                        else:
                            self.assertIn("north of Alderwick (18, 20)", story()["current"]["text"])
                        self.assertEqual(story()["current"]["gold"], 30)
                    receipt = quest("accept", "thief")
                    actor = game.world.actors["hero"]
                    self.assertEqual(len(actor.gear_ids), 1)
                    if revised:
                        self.assertEqual(receipt["reward_message"], copy["thief"]["reward_message"] if v6 else "You received a rusty dagger.")
                    with self.assertRaises(ActionError):
                        quest("accept", "thief")
                    action("equip", gear_id=actor.gear_ids[0])
                    if revised:
                        self.assertEqual(story()["current"]["map_target"], [18, 20])
                        travel(19, 22)
                        self.assertFalse(story()["current"]["can_fight"])
                        with self.assertRaises(ActionError):
                            action("start_encounter", site_id="alderwick-thief")
                    travel(*((18, 20) if revised else (19, 22)))
                    self.assertTrue(story()["current"]["can_fight"])
                    result = action("start_encounter", site_id="alderwick-thief")
                    foe = game.world.actors[result["opponent_id"]]
                    self.assertEqual(foe.hp, 24 if revised else 8)
                    action("duel_turn", move="dagger", node_id="")
                    if revised:
                        self.assertTrue(game.world.state.duels, "The cutpurse must survive the first blow")
                    for _ in range(14):
                        if not game.world.state.duels:
                            break
                        action("duel_turn", move="dagger", node_id="")
                    self.assertEqual(game.world.state.last_duels["hero"]["outcome"], "won")
                    self.assertFalse(story()["current"]["can_fight"])
                    if v7:
                        self.assertEqual(game.snapshot()["last_duel"]["opponent_name"], "Elin’s Pickpocket")
                        self.assertEqual(player()["quest_items"], {"stolen_coin_pouch": 1})
                        self.assertEqual(game.snapshot()["last_duel"]["item_drops"],
                                         [{"item": "stolen_coin_pouch", "name": "stolen coin pouch", "quantity": 1}])
                        # It is never a tradable or discardable resource.
                        self.assertNotIn("stolen_coin_pouch", player()["inventory"])
                        self.assertEqual(GameSession(path).snapshot()["player"]["quest_items"], player()["quest_items"])
                        with self.assertRaises(ActionError):
                            quest("complete", "thief")
                    else:
                        self.assertEqual(player()["quest_items"], {})
                    travel(18, 22)
                    finished_thief = quest("complete", "thief")
                    if v7:
                        self.assertIn("removed from your inventory", finished_thief["removed_message"])
                        self.assertEqual(player()["quest_items"], {})
                    self.assertEqual(player()["gold"], 30 if revised else 12)
                    self.assertEqual(story()["available_count"], 1 if v6 else 2 if revised else 3)
                    if revised:
                        self.assertNotIn("rest", game.world.state.stories["hero"]["quests"])
                        self.assertEqual(story()["current"]["text"], copy["training"]["description"] if v6 else "A small training yard stands between the houses of Alderwick. Get some training in before venturing out farther.")
                        self.assertFalse(game.snapshot()["world_map"]["towns"])
                        if v6:
                            with self.assertRaises(ActionError):
                                quest("accept", "letter")
                        quest("accept", "training")
                        action("train_combat", attribute="strength", stamina=10)
                        quest("complete", "training")
                        if v6:
                            self.assertEqual(story()["available_count"], 1)
                            self.assertEqual(story()["current"]["text"], copy["letter"]["description"])
                            self.assertEqual(story()["current"]["title"], copy["letter"]["title"])
                        quest("accept", "letter")
                        if v6:
                            self.assertEqual(story()["current"]["interaction"], copy["letter"]["interaction"])
                        quest("interact", "letter")
                        if v6:
                            self.assertTrue(story()["current"]["ready"])
                            self.assertEqual(story()["current"]["interaction"]["response"], copy["letter"]["interaction"]["response"])
                        self.assertFalse(game.snapshot()["world_map"]["towns"])
                        quest("complete", "letter")
                        by_id = {entry["id"]: entry["chapter"] for entry in story()["journal"]}
                        self.assertEqual(by_id["shelter"], 1)
                        self.assertEqual(by_id["firewood"], 2)
                        self.assertEqual(by_id["training"], 4)
                        self.assertEqual(by_id["letter"], 4)
                        self.assertEqual(story()["current"]["id"], "road")
                        self.assertIn("crownreach", [t["id"] for t in game.snapshot()["world_map"]["towns"]])
                        quest("accept", "road")
                        game.advance(action("travel", destination="crownreach"))
                        quest("complete", "road")
                        self.assertEqual(story()["available_count"], 3)
                        self.assertEqual(story()["hidden_pages"], [])
                        self.assertEqual(player()["gold"], 30)
                        if v6:
                            self.assertEqual(story()["journal"][-1]["conclusion"], copy["road"]["conclusion"])
                            quest("accept", "armory")
                            quest("interact", "armory")
                            armory = next(q for q in story()["quests"] if q["id"] == "armory")
                            self.assertTrue(armory["ready"])
                            self.assertEqual(armory["interaction"], copy["armory"]["interaction"])
                            quest("complete", "armory")
                            quest("accept", "magic")
                            magic = next(q for q in story()["quests"] if q["id"] == "magic")
                            self.assertEqual([o["key"] for o in magic["objectives"]], ["study"])
                            action("unlock_magic", node_id="divination.read_omens")
                            quest("complete", "magic")
                            self.assertEqual(player()["school_xp"].get("divination", 0), 0)
                            quest("accept", "guilds")
                            quest("interact", "guilds")
                            quest("complete", "guilds")
                            self.assertEqual(story()["current"]["text"], copy["oath"]["description"])
                            if v7:
                                self.assertTrue(story()["current"]["continue_only"])
                            else:
                                quest("accept", "oath")
                            quest("complete", "oath")
                            self.assertEqual(story()["status"], "complete")
                            self.assertEqual(len(player()["daily_missions"]["missions"]), 1)
                    else:
                        quest("accept", "rest")
                        action("rent_tavern_room")
                        quest("complete", "rest")
                        self.assertEqual(player()["gold"], 0)
                    self.assertEqual(game.world.total_gold, game.world.initial_gold)
                    restored = GameSession(path)
                    self.assertEqual(restored.snapshot()["player"]["story"], story())
                    self.assertEqual(restored.snapshot()["world_map"], game.snapshot()["world_map"])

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


class TutorialV5Tests(TutorialV4Tests):
    version = GUIDED_ROUTE_TUTORIAL_ID


class TutorialV6Tests(TutorialV4Tests):
    version = PREVIOUS_TUTORIAL_ID


class TutorialV7Tests(TutorialV4Tests):
    version = TUTORIAL_ID

    def test_preview_reset_drops_previously_revealed_route(self):
        from medieval_world_sim.web.server import GameHTTPServer
        from medieval_world_sim.core.exploration import reveal_route_to_city
        with GameHTTPServer(("127.0.0.1", 0), None, story_preview=True) as server:
            game = server.game
            hero = game.world.actors["hero"]
            reveal_route_to_city(game.world, hero, "crownreach")
            self.assertIn("crownreach", [t["id"] for t in game.snapshot()["world_map"]["towns"]])
            state = server.reset_story_preview("elf")
            self.assertEqual(state["player"]["story"]["version"], TUTORIAL_ID)
            self.assertEqual(state["world_map"]["explored_count"], 19)
            self.assertFalse(state["world_map"]["towns"])
            self.assertEqual(state["world_map"]["position"], [18, 22])
            self.assertEqual(state["player"]["story"]["available_count"], 1)
