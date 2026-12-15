"""Focused combat RNG, narrative and wealth Renown checks."""
import unittest
from unittest.mock import patch

from medieval_world_sim.core.engine import WorldEngine
from medieval_world_sim.core.entities import Actor
from medieval_world_sim.errors import ActionError
from medieval_world_sim.systems.merits import net_worth_estimate
from medieval_world_sim.web.projection import _named_duel_log, _battle_report_log, activity_projection, last_duel_projection


class CombatVariabilityTests(unittest.TestCase):
    def world(self):
        return WorldEngine([Actor("hero", "human", gold=100),
                            Actor("rival", "human", gold=100)])

    def test_miss_consumes_stamina_and_named_counter_can_crit(self):
        w = self.world()
        w.start_duel("hero", "rival")
        with patch.object(w.combat, "_duel_rolls",
                          side_effect=[(0, 50, 100), (50, 0, 100)]):
            result = w.duel_turn("hero", "fists", "")
        self.assertEqual(result["damage"], 0)
        self.assertEqual(result["stamina_spent"], 20)
        self.assertGreater(result["retaliation"], 0)
        log = _named_duel_log(w.state.duels["hero"].log,
                              {"hero": "Tadersalad", "rival": "Lucille"})[-1]
        self.assertIn("Tadersalad (Fists) missed Lucille", log)
        self.assertIn("Lucille (Fists) critically hit Tadersalad", log)
        self.assertTrue(w.state.duels["hero"].first_attack)

    def test_combat_entry_stamina_is_charged_but_not_displayed(self):
        w = self.world()
        names = {"hero": "Alice", "rival": "Bob"}
        w.start_duel("hero", "rival")
        result = w.duel_turn("hero", "fists", "")
        self.assertEqual(result["stamina_spent"], 20)
        original = list(w.state.duels["hero"].log)
        self.assertIn("20 stamina to enter combat", original[0])
        _, active, _ = activity_projection(w, "hero", "Alice", {}, names, {}, True)
        for log in (active["log"], active["report_log"]):
            self.assertNotIn("stamina to enter combat", log[0])
            self.assertIn("Round 1:", log[0])
        # A display-only transformation preserves the authoritative saved log.
        self.assertEqual(w.state.duels["hero"].log, original)
        w.state.last_duels["hero"] = {"opponent_id": "rival", "rounds": 1, "log": original}
        last = last_duel_projection(w, "hero", names)
        self.assertEqual(last["report_log"], _battle_report_log(original))
        self.assertNotIn("stamina to enter combat", last["log"][0])
        self.assertEqual(w.state.last_duels["hero"]["log"], original)

    def test_variance_and_replay_rolls(self):
        w = self.world()
        a, b = w.actors["hero"], w.actors["rival"]
        self.assertEqual(w.combat._duel_rolls(a, b), self.world().combat._duel_rolls(a, b))
        a.strength = 20
        with patch.object(w.combat, "_duel_rolls", return_value=(50, 50, 80)):
            low, _ = w.combat.duel_strike(a, b, "unarmed")
        b.hp = b.max_hp
        with patch.object(w.combat, "_duel_rolls", return_value=(50, 50, 120)):
            high, _ = w.combat.duel_strike(a, b, "unarmed")
        self.assertGreater(high, low)


class WealthRenownTests(unittest.TestCase):
    def test_threshold_and_one_time_claim(self):
        w = WorldEngine([Actor("hero", "human", gold=5000)])
        self.assertEqual(net_worth_estimate(w, w.actors["hero"]), 5000)
        rows = {row["id"]: row for row in w.merit_system.view("hero")["achievements"]}
        self.assertTrue(rows["wealth_1000"]["eligible"])
        self.assertTrue(rows["wealth_5000"]["eligible"])
        self.assertFalse(rows["wealth_10000"]["eligible"])
        w.merit_system.claim("hero", "wealth_5000")
        with self.assertRaises(ActionError):
            w.merit_system.claim("hero", "wealth_5000")
        self.assertEqual(w.state.merit_balance["hero"], 1)
