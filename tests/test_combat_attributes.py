"""Six independent combat attributes, allocation, training, and durable replay."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from medieval_world_sim.content.combat_attributes import (
    ATTRIBUTES, STARTING_STATS, TRAINING_PRECISION, TRAINING_EXPONENT, PREVIOUS_TRAINING_EXPONENT,
    activate_attributes, training_location, scaled_training,
)
from medieval_world_sim.core.engine import WorldEngine
from medieval_world_sim.core.entities import Actor
from medieval_world_sim.core.exploration import reveal
from medieval_world_sim.errors import ActionError
from medieval_world_sim.web.multiplayer import MultiplayerGame
from medieval_world_sim.web.session import GameSession, PLAYER_ID
from medieval_world_sim.web.checkpoint import _encode, _decode
from medieval_world_sim.core.entities import Progression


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
        self.assertEqual(self.hero.precision, STARTING_STATS["precision"] + 6)
        self.assertEqual(self.hero.progression.training_remainders["precision"], 885580)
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

    def test_scaled_gains_and_batch_equivalence(self):
        self.assertEqual(scaled_training(100, 0, 5), (102, 0))
        self.assertEqual(scaled_training(1000, 0, 5), (1004, 981071))
        self.assertEqual(scaled_training(10000, 0, 5), (10016, 848931))
        peer = self.world.actors["peer"]
        self.hero.strength = peer.strength = 1000
        result = self.world.train_combat("hero", "strength", 50)
        for _ in range(10):
            self.world.train_combat("peer", "strength", 5)
        self.assertEqual(self.hero.strength, peer.strength)
        self.assertEqual(self.hero.progression.training_remainders,
                         peer.progression.training_remainders)
        self.assertEqual(self.hero.stamina, peer.stamina)
        self.assertEqual(result["gain"], self.hero.strength - 1000)
        self.assertGreater(result["gain"], 10)
        self.assertGreater(self.hero.progression.training_remainders["strength"], 0)
        self.assertLess(self.hero.progression.training_remainders["strength"], TRAINING_PRECISION)
        self.world.assert_invariants()

    def test_renown_does_not_change_training_gain(self):
        self.world.claim_merit("hero", "first_steps")
        self.world.buy_merit_upgrade("hero", "strength_1")
        peer = self.world.actors["peer"]
        self.world.train_combat("hero", "strength", 25)
        self.world.train_combat("peer", "strength", 25)
        self.assertEqual(self.hero.strength, peer.strength)
        self.assertEqual(self.hero.progression.training_remainders,
                         peer.progression.training_remainders)

    def test_old_checkpoint_progression_defaults_to_zero_fraction(self):
        old = _encode(Progression(strength=123))
        del old["values"]["training_remainders"]
        restored = _decode(old)
        self.assertEqual(restored.strength, 123)
        self.assertEqual(restored.training_remainders, {})
        for key in ("precision", "agility", "focus", "resolve", "combat_allocated"):
            del old["values"][key]
        self.assertEqual(_decode(old).training_remainders, {})

    def test_solo_training_cutover_and_replay(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            game = GameSession(path)
            game.create("Tester")
            game.action("allocate_combat_stats", {"stats": STARTING_STATS}, "allocate")
            game.world.legacy_combat_training = True
            game.action("train_combat", {"attribute": "agility", "stamina": 25}, "legacy")
            data = json.loads(path.read_text())
            del data["scaled_training_after"]
            del data["training_060_after"]
            path.write_text(json.dumps(data))
            game = GameSession(path)
            hero = game.world.actors[PLAYER_ID]
            self.assertEqual(hero.agility, 22)
            self.assertEqual(hero.progression.training_remainders, {})
            self.assertFalse(game.world.legacy_combat_training)
            game.action("train_combat", {"attribute": "agility", "stamina": 25}, "scaled")
            expected = scaled_training(22, 0, 25)
            reopened = GameSession(path).world.actors[PLAYER_ID]
            self.assertEqual((reopened.agility, reopened.progression.training_remainders["agility"]), expected)

    def test_multiplayer_training_cutover(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "realm.sqlite3"
            def open_game():
                return MultiplayerGame(path, require_invites=False, dev_fast_forward=True)
            game = open_game()
            try:
                # This migration fixture explicitly represents a pre-v4 character.
                with patch("medieval_world_sim.web.accounts.NEW_VILLAGE_STORY_ID", "fallen_star_v3"):
                    actor = game.register("tester", "secure test password", "Tester")
                game.action(actor, "allocate_combat_stats", {"stats": STARTING_STATS}, "allocate")
                game.world.legacy_combat_training = True
                game.action(actor, "train_combat", {"attribute": "strength", "stamina": 25}, "legacy")
                game.db.execute("DELETE FROM world_meta WHERE name IN ('scaled_training_after','training_060_after')")
                game.close()
                game = open_game()
                hero = game.world.actors[actor]
                self.assertEqual(hero.strength, 22)
                self.assertEqual(hero.progression.training_remainders, {})
                self.assertFalse(game.world.legacy_combat_training)
                game.action(actor, "train_combat", {"attribute": "strength", "stamina": 25}, "scaled")
                expected = scaled_training(22, 0, 25)
                game.create_checkpoint()
                game.close()
                game = open_game()
                hero = game.world.actors[actor]
                self.assertEqual((hero.strength, hero.progression.training_remainders["strength"]), expected)
                game.action(actor, "train_combat", {"attribute": "strength", "stamina": 5}, "tail")
                expected = scaled_training(*expected, 5)
                game.close()
                game = open_game()
                hero = game.world.actors[actor]
                self.assertEqual((hero.strength, hero.progression.training_remainders["strength"]), expected)
            finally:
                game.close()

    def test_solo_previous_exponent_cutover_preserves_fractional_progress(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            game = GameSession(path)
            game.create("Tester")
            game.action("allocate_combat_stats", {"stats": STARTING_STATS}, "allocate")
            game.world.training_exponent = PREVIOUS_TRAINING_EXPONENT
            game.action("train_combat", {"attribute": "agility", "stamina": 25}, "old-exponent")
            expected = scaled_training(17, 0, 25, exponent=PREVIOUS_TRAINING_EXPONENT)
            data = json.loads(path.read_text())
            del data["training_060_after"]
            path.write_text(json.dumps(data))
            game = GameSession(path)
            hero = game.world.actors[PLAYER_ID]
            self.assertEqual((hero.agility, hero.progression.training_remainders["agility"]), expected)
            self.assertEqual(game.world.training_exponent, TRAINING_EXPONENT)
            game.action("train_combat", {"attribute": "agility", "stamina": 25}, "new-exponent")
            expected = scaled_training(*expected, 25)
            hero = GameSession(path).world.actors[PLAYER_ID]
            self.assertEqual((hero.agility, hero.progression.training_remainders["agility"]), expected)

    def test_multiplayer_previous_exponent_cutover_and_checkpoint_tail(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "realm.sqlite3"
            def open_game():
                return MultiplayerGame(path, require_invites=False, dev_fast_forward=True)
            game = open_game()
            try:
                actor = game.register("tester", "secure test password", "Tester")
                game.action(actor, "allocate_combat_stats", {"stats": STARTING_STATS}, "allocate")
                game.world.training_exponent = PREVIOUS_TRAINING_EXPONENT
                game.action(actor, "train_combat", {"attribute": "strength", "stamina": 25}, "old-exponent")
                expected = scaled_training(17, 0, 25, exponent=PREVIOUS_TRAINING_EXPONENT)
                game.db.execute("DELETE FROM world_meta WHERE name='training_060_after'")
                game.close()
                game = open_game()
                hero = game.world.actors[actor]
                self.assertEqual((hero.strength, hero.progression.training_remainders["strength"]), expected)
                self.assertEqual(game.world.training_exponent, TRAINING_EXPONENT)
                game.create_checkpoint()
                game.action(actor, "train_combat", {"attribute": "strength", "stamina": 25}, "new-exponent")
                expected = scaled_training(*expected, 25)
                game.close()
                game = open_game()
                hero = game.world.actors[actor]
                self.assertEqual((hero.strength, hero.progression.training_remainders["strength"]), expected)
            finally:
                game.close()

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
                self.assertEqual(game.snapshot(actor)["player"]["agility"], 21)
                self.assertEqual(game.world.actors[actor].progression.training_remainders["agility"], scaled_training(17, 0, 15)[1])
                training = next(e for e in game.snapshot(actor)["events"] if e["kind"] == "combat_trained")
                self.assertEqual(training["category"], "Training")
                tracks = game.snapshot(actor)["merits"]["upgrades"]
                self.assertEqual({r["id"] for r in tracks if r.get("category") == "Training"}, set(ATTRIBUTES))
                game.close()
                game = open_game()
                self.assertEqual(game.snapshot(actor)["player"]["agility"], 21)
                self.assertEqual(game.world.actors[actor].progression.training_remainders["agility"], scaled_training(17, 0, 15)[1])
                self.assertTrue(game.social_snapshot(actor)["player_status"]["combat_allocated"])
                game.create_checkpoint()
                game.close()
                game = open_game()
                self.assertEqual(game.snapshot(actor)["player"]["agility"], 21)
                self.assertEqual(game.world.actors[actor].progression.training_remainders["agility"], scaled_training(17, 0, 15)[1])
            finally:
                game.close()
