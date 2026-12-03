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
