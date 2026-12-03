import os
import subprocess
import sys
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase

from medieval_world_sim.content.equipment_specs import STEEL_ARMOR, OATHBOUND_ARMOR
from medieval_world_sim.errors import ActionError
from medieval_world_sim.web.multiplayer import MultiplayerGame, MULTI_ACTIONS
from medieval_world_sim.web.session import UI_ACTIONS
from medieval_world_sim.web import ledger


class TestArmorGrant(TestCase):
    def test_operator_grant_is_private_targeted_and_durable(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "test.sqlite3"
            game = MultiplayerGame(path, require_invites=False, dev_fast_forward=True)
            try:
                actor = game.register("tadersaladd", "secure test password", "Test Knight")
                other = game.register("different", "secure test password", "Other Knight")
                self.assertNotIn("grant_test_armor", MULTI_ACTIONS)
                self.assertNotIn("grant_test_armor", UI_ACTIONS)
                with self.assertRaises(ActionError):
                    game.action(actor, "grant_test_armor", {}, "player-request")
                with self.assertRaises(ActionError):
                    game.action(actor, "grant_test_armor", {}, "__operator__:armor-test-v1")
                with self.assertRaises(ActionError):
                    game.grant_test_armor("missing")
                gold = game.world.actors[actor].gold
                ids = game.grant_test_armor("tadersaladd")
                self.assertEqual(len(ids), 10)
                self.assertEqual(game.world.actors[actor].gold, gold)
                self.assertEqual(game.world.actors[other].gear_ids, [])
                self.assertEqual({game.world.gear[i].kind for i in ids},
                                 set((*STEEL_ARMOR, *OATHBOUND_ARMOR)))
                self.assertEqual(game.grant_test_armor("tadersaladd"), ids)
                self.assertEqual(game.world.actors[actor].gear_ids, ids)
                ledger.verify(game)
            finally:
                game.close()
            game = MultiplayerGame(path, require_invites=False, dev_fast_forward=True)
            try:
                self.assertEqual(game.grant_test_armor("tadersaladd"), ids)
                self.assertEqual(game.world.actors[actor].gear_ids, ids)
                ledger.verify(game)
                game.create_checkpoint()
            finally:
                game.close()


    def test_cli_respects_saved_travel_mode_without_advancing_clock(self):
        repo = Path(__file__).resolve().parents[1]
        script = repo / "tools" / "grant_test_armor.py"
        for accelerated in (False, True):
            with self.subTest(accelerated=accelerated), TemporaryDirectory() as temp:
                path = Path(temp) / "test realm.sqlite3"
                game = MultiplayerGame(path, require_invites=False,
                                        dev_fast_forward=True,
                                        dev_travel_seconds=accelerated)
                try:
                    actor = game.register("tadersaladd", "secure test password", "Test Knight")
                    minute = game.world.minute
                    # Simulate a realm stopped for some time.
                    game.db.execute("UPDATE world_meta SET value=? WHERE name='clock_anchor'", (b"100",))
                finally:
                    game.close()
                env = {**os.environ, "PYTHONPATH": str(repo / "src")}
                for _ in range(2):
                    result = subprocess.run([sys.executable, str(script), "--db", str(path),
                                             "--username", "tadersaladd"],
                                            capture_output=True, text=True, env=env)
                    self.assertEqual(result.returncode, 0, result.stderr)
                game = MultiplayerGame(path, dev_travel_seconds=accelerated)
                try:
                    self.assertEqual(game.world.minute, minute)
                    self.assertEqual(game._clock_anchor, 100)
                    self.assertEqual(len(game.world.actors[actor].gear_ids), 10)
                    ledger.verify(game)
                finally:
                    game.close()
