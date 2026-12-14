"""Practice switches resources at the save boundary, not retroactively."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from realm_fixtures import CapitalStartFixture
from medieval_world_sim.web import checkpoint
from medieval_world_sim.web.multiplayer import MultiplayerGame
from medieval_world_sim.web.session import GameSession

NODE = {"node_id": "restoration.soothe_wounds"}


class MagicStaminaReplayTests(CapitalStartFixture, TestCase):
    def test_singleplayer_mixed_practice_journal(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "save.json"
            game = GameSession(path)
            game.create("Mage")
            game.action("unlock_magic", NODE, "study")
            game.world.magic_system.legacy_mana_practice = True
            old = game.action("practice_magic", NODE, "old")
            self.assertEqual((old.mana_spent, old.stamina_spent), (8, 0))
            data = json.loads(path.read_text())
            del data["magic_stamina_after"]
            path.write_text(json.dumps(data))
            game = GameSession(path)
            before = game.snapshot()["player"]
            self.assertEqual(before["mana"], 2)
            self.assertEqual(before["stamina"], before["max_stamina"])
            new = game.action("practice_magic", NODE, "new")
            self.assertEqual((new.mana_spent, new.stamina_spent), (0, 8))
            self.assertEqual(game.action("practice_magic", NODE, "old"), old)
            after = game.snapshot()
            self.assertEqual(after["player"]["stamina"], before["stamina"] - 8)
            self.assertEqual(after["player"]["mana"], before["mana"])
            self.assertTrue(any("-8 mana" in e["text"] for e in after["events"]))
            self.assertTrue(any("-8 stamina" in e["text"] for e in after["events"]))
            self.assertEqual(GameSession(path).snapshot(), after)

    def test_multiplayer_old_checkpoint_and_mixed_journal(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "realm.sqlite3"

            def open_game():
                return MultiplayerGame(path, require_invites=False, dev_fast_forward=True, npc_enabled=False)

            game = open_game()
            try:
                player = game.register("mage", "secure test password", "Mage")
                game.action(player, "unlock_magic", NODE, "study")
                game.world.magic_system.legacy_mana_practice = True
                old = game.action(player, "practice_magic", NODE, "old")
                self.assertEqual((old["mana_spent"], old["stamina_spent"]), (8, 0))
                with game.db:
                    checkpoint.save(game, force=True)
                    game.db.execute("DELETE FROM world_meta WHERE name='magic_stamina_after'")
            finally:
                game.close()
            game = open_game()
            try:
                before = game.snapshot(player)["player"]
                self.assertEqual(before["mana"], 2)
                self.assertEqual(before["stamina"], before["max_stamina"])
                self.assertFalse(game.world.magic_system.legacy_mana_practice)
                new = game.action(player, "practice_magic", NODE, "new")
                self.assertEqual((new["mana_spent"], new["stamina_spent"]), (0, 8))
                self.assertEqual(game.action(player, "practice_magic", NODE, "old"), old)
                after = game.snapshot(player)
                self.assertEqual(after["player"]["stamina"], before["stamina"] - 8)
                self.assertEqual(after["player"]["mana"], before["mana"])
                self.assertTrue(any("-8 mana" in e["text"] for e in after["events"]))
                self.assertTrue(any("-8 stamina" in e["text"] for e in after["events"]))
            finally:
                game.close()
            # Exercise pure journal replay independently of checkpoint loading.
            import sqlite3
            with sqlite3.connect(path) as db:
                db.execute("DELETE FROM world_checkpoints")
            game = open_game()
            try:
                actual = game.snapshot(player)
                for key in ("mana", "stamina", "school_xp"):
                    self.assertEqual(actual["player"][key], after["player"][key])
                self.assertEqual(actual["events"], after["events"])
                self.assertEqual(game.action(player, "practice_magic", NODE, "new"), new)
            finally:
                game.close()
