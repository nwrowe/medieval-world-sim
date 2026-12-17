"""Chapter 2 must work independently of world stock and gathering location."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from medieval_world_sim.content.combat_attributes import STARTING_STATS
from medieval_world_sim.content.tutorial import FIREWOOD_HEX, TUTORIAL_ID
from medieval_world_sim.core.engine import WorldEngine
from medieval_world_sim.core.entities import Actor
from medieval_world_sim.core.exploration import reveal
from medieval_world_sim.errors import ActionError
from medieval_world_sim.web.multiplayer import MultiplayerGame
from medieval_world_sim.web.session import GameSession
from medieval_world_sim.web.spawn import spawn_at_village


def enter_chapter_two(action, *, accept=True, allocate=True):
    if allocate:
        action("allocate_combat_stats", stats=STARTING_STATS)
    action("accept_quest", quest_id="shelter")
    for choice in ("speak", "no_coin", "yes"):
        action("quest_dialogue", choice=choice)
    action("complete_quest", quest_id="shelter")
    if accept:
        action("accept_quest", quest_id="firewood")


def stock(world, actor):
    return next((r for r in world.wilderness.view(actor)["resources"]
                 if r["item"] == "timber"), None)


class FirewoodTests(TestCase):
    def test_depleted_stock_is_private_and_bounded_for_each_new_player(self):
        w = WorldEngine([Actor(aid, "human") for aid in ("first", "second", "outsider")],
                        modern_combat=True)
        tutorial = w.story_system.tutorial
        for aid in ("first", "second", "outsider"):
            actor = w.actors[aid]
            spawn_at_village(w, actor)
            tutorial.enroll(aid, TUTORIAL_ID)
            # Use the actual quest progression before arranging the visit.
            enter_chapter_two(lambda name, **params: w.execute(aid, name, params,
                                                               f"{aid}-{name}-{params}"),
                              accept=aid != "outsider", allocate=False)
            actor.wilderness_hex = FIREWOOD_HEX
            reveal(w, actor, FIREWOOD_HEX)

        x, y = FIREWOOD_HEX
        tile = w.geography.tile(x, y)
        shared = w.wilderness._available(tile, "timber")
        for _ in range(shared):
            w.wilderness_gather("outsider", "timber", 1)
        self.assertEqual(stock(w, "outsider")["available"], 0)
        for aid in ("first", "second"):
            self.assertEqual(stock(w, aid)["available"], 4)
            self.assertTrue(stock(w, aid)["quest_supply"])
            stamina = w.actors[aid].stamina
            for remaining in (3, 2, 1, 0):
                self.assertEqual(w.wilderness_gather(aid, "timber", 1)["remaining"], remaining)
                self.assertEqual(stock(w, aid)["available"], remaining)
            self.assertEqual(w.actors[aid].stamina, stamina - 20)
            self.assertEqual(w.actors[aid].inventory["timber"], 4)
            self.assertEqual(stock(w, "outsider")["available"], 0)
            with self.assertRaises(ActionError):
                w.wilderness_gather(aid, "timber", 1)
            w.actors[aid].wilderness_hex = (18, 22)
            w.complete_quest(aid, "firewood")
            self.assertNotIn("timber", w.actors[aid].inventory)
        self.assertEqual(w.wilderness._available(tile, "timber"), 0)
        w.assert_invariants()

    def test_missing_natural_timber_still_has_quest_supply(self):
        with TemporaryDirectory() as d:
            game = GameSession(Path(d) / "save.json")
            game.create("Wayfarer")
            serial = 0

            def action(name, **params):
                nonlocal serial
                serial += 1
                return game.action(name, params, str(serial))

            enter_chapter_two(action)
            game.advance(action("explore_hex", x=20, y=22)["minutes"])
            w = game.world
            tile = w.geography.tile(*FIREWOOD_HEX)
            with patch.dict(tile.resources, clear=True):
                self.assertEqual(stock(w, "hero")["available"], 4)
                for _ in range(4):
                    action("wilderness_gather", item="timber", quantity=1)
                self.assertIsNone(stock(w, "hero"))
                self.assertFalse(any(k[1] == "timber" for k in w.state.wilderness_stock))
                with self.assertRaises(ActionError):
                    action("wilderness_gather", item="timber", quantity=1)
                w.assert_invariants()

    def test_local_legacy_save_repairs_earlier_offsite_gathering(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "save.json"
            game = GameSession(path)
            game.create("Wayfarer")
            serial = 0

            def action(name, **params):
                nonlocal serial
                serial += 1
                return game.action(name, params, str(serial))

            def travel(x, y):
                game.advance(action("explore_hex", x=x, y=y)["minutes"])

            game.world.story_system.tutorial.legacy_gathering = True
            enter_chapter_two(action, accept=False)
            travel(19, 22)
            action("wilderness_gather", item="timber", quantity=1)
            travel(18, 22)
            action("accept_quest", quest_id="firewood")
            travel(19, 22)
            action("wilderness_gather", item="timber", quantity=1)
            action("wilderness_gather", item="herbs", quantity=1)
            action("wilderness_gather", item="timber", quantity=1)
            self.assertEqual(game.world.story_system.tutorial.view("hero")["current"]["objectives"][0]["progress"], 0)
            data = json.loads(path.read_text())
            del data["tutorial_gathering_after"]
            path.write_text(json.dumps(data))
            game = GameSession(path)
            self.assertEqual(game.world.story_system.tutorial.view("hero")["current"]["objectives"][0]["progress"], 2)
            self.assertEqual(game.world.actors["hero"].inventory["timber"], 3)
            travel(20, 22)
            for _ in range(2):
                action("wilderness_gather", item="timber", quantity=1)
            travel(18, 22)
            action("complete_quest", quest_id="firewood")
            self.assertEqual(game.world.actors["hero"].inventory["timber"], 1)
            restored = GameSession(path)
            self.assertEqual(restored.world.state.stories, game.world.state.stories)
            self.assertEqual(restored.world.actors["hero"].inventory, game.world.actors["hero"].inventory)

    def test_depleted_location_reserve_replays_after_partial_collection(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "save.json"
            game = GameSession(path)
            game.create("Wayfarer")
            serial = 0

            def action(name, **params):
                nonlocal serial
                serial += 1
                return game.action(name, params, str(serial))

            def travel(x, y):
                game.advance(action("explore_hex", x=x, y=y)["minutes"])

            def gather():
                action("wilderness_gather", item="timber", quantity=1)

            enter_chapter_two(action, accept=False)
            travel(*FIREWOOD_HEX)
            for _ in range(4):
                gather()
            self.assertEqual(stock(game.world, "hero")["available"], 0)
            travel(18, 22)
            action("accept_quest", quest_id="firewood")
            travel(*FIREWOOD_HEX)
            self.assertEqual(stock(game.world, "hero")["available"], 4)
            gather()
            gather()
            game = GameSession(path)
            self.assertEqual(stock(game.world, "hero")["available"], 2)
            self.assertEqual(game.world.story_system.tutorial.view("hero")["current"]["objectives"][0]["progress"], 2)
            gather()
            gather()
            with self.assertRaises(ActionError):
                gather()
            travel(18, 22)
            action("complete_quest", quest_id="firewood")
            restored = GameSession(path)
            self.assertEqual(restored.world.state.stories, game.world.state.stories)
            self.assertEqual(restored.world.state.wilderness_stock, game.world.state.wilderness_stock)
            self.assertEqual(restored.world.actors["hero"].inventory["timber"], 4)

    def test_multiplayer_old_checkpoint_repair_and_replay(self):
        for use_checkpoint in (False, True):
            with self.subTest(checkpoint=use_checkpoint), TemporaryDirectory() as d:
                path = Path(d) / "realm.db"
                game = MultiplayerGame(path, require_invites=False, dev_fast_forward=True)
                try:
                    aid = game.register("traveler", "safe passphrase for tests", "Traveler")
                    serial = 0

                    def action(name, **params):
                        nonlocal serial
                        serial += 1
                        return game.action(aid, name, params, str(serial))

                    def travel(x, y):
                        nonlocal serial
                        duration = action("explore_hex", x=x, y=y)["minutes"]
                        serial += 1
                        game.advance(aid, duration, str(serial))

                    game.world.story_system.tutorial.legacy_gathering = True
                    enter_chapter_two(action)
                    travel(19, 22)
                    for _ in range(4):
                        action("wilderness_gather", item="timber", quantity=1)
                    travel(18, 22)
                    self.assertFalse(game.world.story_system.tutorial.view(aid)["current"]["ready"])
                    if use_checkpoint:
                        game.create_checkpoint()
                    game.db.execute("DELETE FROM world_meta WHERE name='tutorial_gathering_after'")
                    game.db.commit()
                    game.close()
                    game = MultiplayerGame(path, require_invites=False, dev_fast_forward=True)
                    self.assertTrue(game.world.story_system.tutorial.view(aid)["current"]["ready"])
                    self.assertEqual(game.world.actors[aid].inventory["timber"], 4)
                    action("complete_quest", quest_id="firewood")
                    expected = game.world.state.stories[aid].copy()
                    if use_checkpoint:
                        game.create_checkpoint()
                    game.close()
                    game = MultiplayerGame(path, require_invites=False, dev_fast_forward=True)
                    self.assertEqual(game.world.state.stories[aid], expected)
                    self.assertNotIn("timber", game.world.actors[aid].inventory)
                    game.world.assert_invariants()
                finally:
                    game.close()
