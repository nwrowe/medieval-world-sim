"""Six independent combat attributes, allocation, training, and durable replay."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from medieval_world_sim.content.combat_attributes import (
    ATTRIBUTES, STARTING_STATS, activate_attributes, training_location,
)
from medieval_world_sim.core.engine import WorldEngine
from medieval_world_sim.core.entities import Actor
from medieval_world_sim.core.exploration import reveal
from medieval_world_sim.errors import ActionError
from medieval_world_sim.web.multiplayer import MultiplayerGame


class CombatAttributeTests(unittest.TestCase):
    def setUp(self):
        self.world = WorldEngine([Actor("hero", "human"), Actor("peer", "human")], modern_combat=True)

    @property
    def hero(self):
        return self.world.actors["hero"]

    def test_exact_starting_allocation(self):
        self.hero.progression.combat_allocated = False
        for invalid in ({}, {**STARTING_STATS, "strength": 18},
                        {**STARTING_STATS, "strength": 0, "defense": 34},
                        {**STARTING_STATS, "strength": True, "defense": 33}):
            with self.assertRaises(ActionError):
                self.world.allocate_combat_stats("hero", invalid)
        allocation = {"strength": 40, "defense": 15, "precision": 20,
                      "agility": 10, "focus": 5, "resolve": 10}
        self.world.allocate_combat_stats("hero", allocation)
        self.assertEqual({key: getattr(self.hero, key) for key in ATTRIBUTES}, allocation)
        with self.assertRaises(ActionError):
            self.world.allocate_combat_stats("hero", STARTING_STATS)

    def test_training_location_cost_and_validation(self):
        before = self.hero.stamina
        for attr, spend in (("strength", 6), ("strength", 0), ("focus", True),
                            ("unknown", 5), ("resolve", before + 5)):
            with self.assertRaises(ActionError):
                self.world.train_combat("hero", attr, spend)
        self.assertEqual(self.hero.stamina, before)
        self.world.train_combat("hero", "precision", 25)
        self.assertEqual(self.hero.precision, STARTING_STATS["precision"] + 5)
        self.assertEqual(self.hero.stamina, before - 25)
        self.hero.wilderness_hex = (18,22)
        reveal(self.world, self.hero, (18,22))
        self.assertEqual(training_location(self.world, self.hero), "Alderwick")
        self.world.train_combat("hero", "resolve", 5)
        self.assertEqual(self.hero.resolve, 17)
        self.hero.wilderness_hex = (18,23)
        reveal(self.world, self.hero, (18,23))
        with self.assertRaises(ActionError):
            self.world.train_combat("hero", "focus", 5)

    def test_combat_math_and_renown(self):
        peer = self.world.actors["peer"]
        combat = self.world.combat
        before = combat.hit_threshold(self.hero, peer)
        self.hero.precision *= 2
        self.assertGreater(combat.hit_threshold(self.hero, peer), before)
        peer.agility *= 4
        self.assertLess(combat.hit_threshold(self.hero, peer), before)
        base = combat.magic_damage(self.hero, peer, 10)
        self.hero.focus *= 2
        self.assertGreater(combat.magic_damage(self.hero, peer, 10), base)
        peer.resolve *= 4
        self.assertLess(combat.magic_damage(self.hero, peer, 10), base)
        self.world.claim_merit("hero", "first_steps")
        self.world.buy_merit_upgrade("hero", "critical_rate_1")
        self.assertEqual(combat.critical_rate(self.hero), 11)
        original = self.hero.strength
        combat._award_level_xp(self.hero, 10)
        self.assertEqual(self.hero.strength, original)
        self.world.claim_merit("hero", "apprentice")
        self.world.buy_merit_upgrade("hero", "strength_1")
        self.assertAlmostEqual(combat.effective_attribute(self.hero, "strength"), original*1.02)
        self.assertEqual(self.hero.strength, original)
        self.world.assert_invariants()

    def test_legacy_progress_is_preserved_on_cutover(self):
        world = WorldEngine([Actor("old", "human")])
        old = world.actors["old"]
        world.combat._award_level_xp(old, 10)
        previous = old.strength
        activate_attributes(world)
        self.assertEqual(old.strength, STARTING_STATS["strength"] + previous - 1)
        self.assertTrue(old.progression.combat_allocated)
        world.assert_invariants()

    def test_registration_training_and_recovery(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "realm.sqlite3"
            def open_game():
                return MultiplayerGame(path, require_invites=False, dev_fast_forward=True)
            game = open_game()
            try:
                actor = game.register("tester", "secure test password", "Tester")
                self.assertFalse(game.snapshot(actor)["player"]["combat_allocated"])
                game.action(actor, "allocate_combat_stats", {"stats": STARTING_STATS}, "allocate")
                game.action(actor, "train_combat", {"attribute": "agility", "stamina": 15}, "train")
                self.assertEqual(game.snapshot(actor)["player"]["agility"], 20)
                game.close()
                game = open_game()
                self.assertEqual(game.snapshot(actor)["player"]["agility"], 20)
                self.assertTrue(game.social_snapshot(actor)["player_status"]["combat_allocated"])
                game.create_checkpoint()
                game.close()
                game = open_game()
                self.assertEqual(game.snapshot(actor)["player"]["agility"], 20)
            finally:
                game.close()
