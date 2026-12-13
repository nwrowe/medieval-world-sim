"""Combat stamina is paid once per offensive fight; defensive reactions are free."""
from realm_fixtures import CapitalStartFixture
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from medieval_world_sim.errors import ActionError
from medieval_world_sim.web.session import GameSession
from medieval_world_sim.core.engine import WorldEngine
from medieval_world_sim.core.entities import Actor


class WeaponStaminaTests(CapitalStartFixture, unittest.TestCase):
    def setUp(self):
        rolls = patch("medieval_world_sim.systems.combat.CombatSystem._duel_rolls",
                      return_value=(50, 50, 100))
        rolls.start()
        self.addCleanup(rolls.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "save.json"
        self.game = GameSession(self.path)
        self.game.create("Rowan")

    def tearDown(self):
        self.tmp.cleanup()

    def action(self, name, params, ident):
        return self.game.action(name, params, "swing-" + ident)

    def foe(self):
        return next(person["id"] for person in self.game.snapshot()["users"]
                    if person["can_attack"])

    def test_free_duel_preview_opening_cost_and_free_counterattack(self):
        start = self.action("start_duel", {"defender_id": self.foe()}, "begin")
        self.assertEqual(start["stamina_spent"], 0)
        self.assertEqual(self.game.snapshot()["player"]["stamina"], 100)
        turn = self.action("duel_turn", {"move": "fists", "node_id": ""}, "punch")
        self.assertEqual(turn["stamina_spent"], 20)
        self.assertEqual(self.game.snapshot()["player"]["stamina"], 80)
        self.assertGreater(turn["retaliation"], 0)
        self.assertEqual(GameSession(self.path).snapshot(), self.game.snapshot())

    def test_weapon_and_dagger_share_entry_cost_and_slot_catalog(self):
        # New players begin at Crownreach, where starter gear is sold.
        self.assertEqual(self.game.snapshot()["player"]["city"], "crownreach")
        owned = {}
        for kind in ("sword", "dagger", "iron_helm", "iron_boots",
                     "iron_greaves", "iron_gauntlets"):
            owned[kind] = self.action("buy_starter_gear", {"kind": kind}, kind)
            self.action("equip", {"gear_id": owned[kind]}, "equip-" + kind)
        view = self.game.snapshot()
        self.assertEqual(view["equipped"]["secondary"], owned["dagger"])
        for key in ("helm", "boots", "greaves", "gloves"):
            self.assertIn(key, view["equipped"])
        self.assertEqual({m["move"]: m["stamina"] for m in view["combat_moves"]},
                         {"strike": 20, "dagger": 20, "fists": 20})
        self.action("start_duel", {"defender_id": self.foe()}, "start")
        for move, cost in (("fists", 20), ("dagger", 0), ("strike", 0)):
            before = self.game.snapshot()["player"]["stamina"]
            result = self.action("duel_turn", {"move": move, "node_id": ""}, "hit-" + move)
            self.assertEqual(result["stamina_spent"], cost)
            self.assertEqual(self.game.snapshot()["player"]["stamina"], before - cost)
        self.assertEqual(GameSession(self.path).snapshot(), self.game.snapshot())

    def test_opening_guard_pays_entry_fee_and_invalid_weapon_rejects(self):
        self.action("start_duel", {"defender_id": self.foe()}, "start")
        # The world is loaded from an action journal. Set up 1 stamina in a standalone
        # engine test below rather than introduce an undocumented save mutation.
        before = self.game.snapshot()["player"]["stamina"]
        guarded = self.action("duel_turn", {"move": "guard", "node_id": ""}, "guard")
        self.assertEqual(self.game.snapshot()["player"]["stamina"], before - 20)
        self.assertEqual(guarded["retaliation"], 0)
        with self.assertRaises(ActionError):
            self.action("duel_turn", {"move": "dagger", "node_id": ""}, "no-dagger")

    def test_exhausted_sword_swing_is_rejected_and_defender_stays_fresh(self):
        world = WorldEngine([
            Actor("hero", "human", city="crownreach", gold=70),
            Actor("foe", "npc", city="crownreach", gold=70),
        ])
        sword = world.buy_starter_gear("hero", "sword")
        world.equip("hero", sword)
        world.start_duel("hero", "foe")
        defender = world.actors["foe"]
        attacker = world.actors["hero"]
        attacker.stamina = 19
        defender.stamina = 0
        before_hp = defender.hp
        before_round = world.state.duels["hero"].round
        with self.assertRaises(ActionError):
            world.duel_turn("hero", "strike", "")
        # Rejected atomic actions restore the entire state snapshot. Always
        # read actors back from the engine, not a stale pre-rollback reference.
        self.assertEqual(world.actors["hero"].stamina, 19)
        self.assertEqual(world.actors["foe"].hp, before_hp)
        self.assertEqual(world.state.duels["hero"].round, before_round)
        world.actors["hero"].stamina = 20
        world.duel_turn("hero", "fists", "")
        self.assertEqual(world.actors["hero"].stamina, 0)
        second = world.duel_turn("hero", "strike", "")
        self.assertEqual(second["stamina_spent"], 0)
        self.assertEqual(world.actors["hero"].stamina, 0)
        self.assertEqual(world.actors["foe"].stamina, 0)
        world.assert_invariants()

    def test_armor_protects_only_the_hit_region(self):
        def opening_damage(armor, region):
            world = WorldEngine([
                Actor("hero", "human", city="crownreach", gold=70),
                Actor("foe", "npc", city="crownreach", gold=70),
            ])
            if armor:
                ident = world.buy_starter_gear("foe", armor)
                world.equip("foe", ident)
            world.start_duel("hero", "foe")
            with patch.object(world.combat, "region_for", return_value=region):
                outcome = world.duel_turn("hero", "fists", "")
            event = next(e for e in world.events if e.kind == "duel_round")
            self.assertEqual(event.data["physical_impacts"][0]["region"], region)
            log = world.state.duels["hero"].log[-1]
            self.assertIn("in the " + region.replace("_", " "), log)
            self.assertIn("(Fists)", log)
            if armor:
                self.assertEqual(world.state.gear_wear.get(ident, 0), int(region == "head"))
            return outcome["damage"]
        self.assertGreater(opening_damage(None, "head"), opening_damage("iron_helm", "head"))
        self.assertEqual(opening_damage(None, "chest"), opening_damage("iron_helm", "chest"))

    def test_current_free_duel_start_survives_replay(self):
        foe = self.foe()
        result = self.action("start_duel", {"defender_id": foe}, "start")
        self.assertEqual(result["stamina_spent"], 0)
        recovered = GameSession(self.path)
        self.assertEqual(recovered.snapshot()["player"]["stamina"], 100)
        self.assertIsNotNone(recovered.snapshot()["duel"])
        self.assertEqual(recovered.snapshot(), self.game.snapshot())

    def test_old_checkpoint_distinguishes_paid_moves_from_flee_attempts(self):
        from medieval_world_sim.core.entities import DuelState
        from medieval_world_sim.web.checkpoint import _encode, _decode
        for line, expected in (("Round 1: Hero braced for the next attack (2 stamina).", True),
                               ("Round 1: Hero failed to escape. Foe hit Hero.", False)):
            old = _encode(DuelState("hero","foe",round=1,log=[line]))
            del old["values"]["stamina_paid"]
            self.assertIs(_decode(old).stamina_paid,expected)

    def test_legacy_journal_keeps_prior_paid_move_without_second_charge(self):
        self.game.world.combat.legacy_swing_stamina = True
        self.action("start_duel", {"defender_id": self.foe()}, "legacy-start")
        first = self.action("duel_turn", {"move":"fists","node_id":""}, "legacy-turn")
        self.assertEqual(first["stamina_spent"], 2)
        data = json.loads(self.path.read_text())
        del data["combat_entry_stamina_after"]
        self.path.write_text(json.dumps(data))
        self.game = GameSession(self.path)
        self.assertEqual(self.game.snapshot()["player"]["stamina"],98)
        second=self.action("duel_turn", {"move":"fists","node_id":""}, "new-turn")
        self.assertEqual(second["stamina_spent"],0)
        self.assertEqual(self.game.snapshot()["player"]["stamina"],98)
        self.assertEqual(GameSession(self.path).snapshot(),self.game.snapshot())

if __name__ == "__main__":
    unittest.main()
