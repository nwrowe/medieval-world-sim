"""9B journey rules: shared road-aware path, fog, interruption and persistence."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from medieval_world_sim.catalog import CAPITAL
from medieval_world_sim.core.engine import WorldEngine
from medieval_world_sim.core.entities import Actor
from medieval_world_sim.core.exploration import current_hex, map_projection, marker_center
from medieval_world_sim.errors import ActionError
from medieval_world_sim.web.session import GameSession
from medieval_world_sim.web.multiplayer import MultiplayerGame


class JourneyTests(unittest.TestCase):
    def setUp(self):
        self.world = WorldEngine([Actor("hero", "human", gold=240), Actor("other", "human")])

    def option(self):
        return max(map_projection(self.world, self.world.actors["hero"])["steps"],
                   key=lambda s: (len(self.world.travel.plan_hex_journey(
                       self.world.actors["hero"], (s["x"], s["y"]))[1]), s["minutes"]))

    def test_preview_progress_stop_and_resume(self):
        w = self.world
        quote = self.option()
        expected = w.travel.plan_hex_journey(w.actors["hero"], (quote["x"], quote["y"]))[1]
        self.assertNotIn("path", quote)
        observed = set(w.actors["hero"].explored_hexes)
        result = w.explore_hex("hero", quote["x"], quote["y"])
        self.assertEqual(result["minutes"], quote["minutes"])
        a = w.actors["hero"]
        self.assertEqual(a.travel.route_hexes, expected)
        self.assertTrue(all(y*w.geography.width+x in observed for x,y in expected))
        self.assertGreater(len(expected), 2)
        first_leg = a.travel.route_durations[0]
        before = map_projection(w, a)
        self.assertEqual(before["marker_motion"]["target"], marker_center(expected[1]))
        self.assertEqual(before["marker_motion"]["end_minute"], w.minute + first_leg)
        if first_leg > 1:
            w.advance(1)
            during = map_projection(w, a)
            self.assertEqual(during["position"], before["position"])
            self.assertNotEqual(during["marker_position"], before["marker_position"])
            w.advance(first_leg - 1)
        else:
            w.advance(first_leg)
        self.assertEqual(current_hex(w, a), expected[1])
        view = map_projection(w, a)["journey"]
        self.assertNotIn("completed", view)
        self.assertNotIn("remaining", view)
        self.assertEqual(view["elapsed"], first_leg)
        w.stop_travel("hero")
        a = w.actors["hero"]
        self.assertIsNone(a.destination)
        self.assertEqual(current_hex(w, a), expected[1])
        self.assertEqual(a.travel.paused_target, expected[-1])
        self.assertTrue(map_projection(w,a)["journey"]["reachable"])
        self.assertIsNone(map_projection(w,a)["marker_motion"])
        w.advance(10)
        self.assertEqual(current_hex(w,a), expected[1])
        length = w.resume_travel("hero")
        w.advance(length)
        self.assertEqual(current_hex(w,a), expected[-1])
        self.assertIsNone(a.travel.paused_target)
        self.assertIsNone(a.destination)
        w.assert_invariants()

    def test_disconnected_known_destination_cannot_use_fog_or_cached_route(self):
        w = self.world
        a = w.actors["hero"]
        town = max(w.geography.settlements, key=lambda t:
                   w.travel.travel_minutes(CAPITAL,t.id))
        target = (town.x,town.y)
        # Warm unrestricted path cache, then reveal only the isolated endpoint.
        w.travel.terrain_routes(a)
        a.explored_hexes.add(town.y*w.geography.width+town.x)
        a.discovered_cities.add(town.id)
        self.assertNotIn(target, {(s["x"],s["y"]) for s in map_projection(w,a)["steps"]})
        for action in (lambda: w.start_travel("hero",town.id),
                       lambda: w.explore_hex("hero",*target)):
            with self.assertRaises(ActionError):
                action()
        # Different player's full discovery never grants this actor a route.
        b = w.actors["other"]
        b.explored_hexes.update(range(len(w.geography.tiles)))
        w.travel.terrain_routes(b, known_only=True)
        with self.assertRaises(ActionError):
            w.start_travel("hero",town.id)

    def test_shared_city_route_and_hex_quote(self):
        w = self.world
        a = w.actors["hero"]
        a.explored_hexes.update(range(len(w.geography.tiles)))
        town = next(t for t in w.geography.settlements if t.id != CAPITAL)
        expected = next(s for s in map_projection(w,a)["steps"] if (s["x"],s["y"]) == (town.x,town.y))
        self.assertEqual(w.estimated_travel_minutes("hero",town.id),expected["minutes"])
        route = w.travel.plan_hex_journey(a, (town.x, town.y))[1]
        self.assertEqual(w.start_travel("hero",town.id),expected["minutes"])
        self.assertEqual(a.travel.route_hexes,route)
        w.advance(a.travel.route_durations[0])
        w.stop_travel("hero")
        duration = w.resume_travel("hero")
        w.advance(duration)
        self.assertEqual(w.actors["hero"].city,town.id)
        self.assertIsNone(w.actors["hero"].wilderness_hex)

    def test_personal_actions_and_magic_training_guard(self):
        w = self.world
        a = w.actors["hero"]
        gear = w.buy_starter_gear("hero","dagger")
        a = w.actors["hero"]
        from medieval_world_sim.systems.magic import grow_mana_capacity
        w.unlock_magic("hero", "restoration.soothe_wounds")
        a.magic.school_xp["restoration"] = 80
        grow_mana_capacity(a)
        a.magic.mana = a.magic.max_mana
        a.magic.insight_earned = 1
        a.magic.insight = 1
        a.hp = a.max_hp - 10
        quote = self.option()
        w.explore_hex("hero",quote["x"],quote["y"])
        w.equip("hero",gear)
        w.unequip("hero","secondary")
        w.cast_spell("hero","restoration.soothe_wounds")
        for action in (lambda: w.practice_magic("hero","restoration.soothe_wounds"),
                       lambda: w.unlock_magic("hero","restoration.soothe_wounds"),
                       lambda: w.attune_magic("hero",[]),
                       lambda: w.gather("hero","grain")):
            with self.assertRaises(ActionError):
                action()
        self.assertIsNotNone(w.actors["hero"].destination)

    def test_interrupted_trip_persists_in_single_player_journal(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"game.json"
            game = GameSession(path)
            game.create("Journey Walker")
            quote = max(game.snapshot()["world_map"]["steps"],key=lambda s:s["minutes"])
            game.action("explore_hex",{"x":quote["x"],"y":quote["y"]},"depart")
            game.action("stop_travel",{},"stop")
            before = game.snapshot()["world_map"]["journey"]
            game = GameSession(path)
            self.assertEqual(game.snapshot()["world_map"]["journey"],before)
            game.action("resume_travel",{},"resume")
            self.assertIsNotNone(game.snapshot()["player"]["destination"])

    def test_multiplayer_stop_survives_checkpoint_and_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"game.sqlite"
            game=MultiplayerGame(path,require_invites=False,npc_enabled=False,dev_fast_forward=True)
            token,_=game.register_and_login("walker","test-pw-1234","Journey Walker")
            actor=game.identity(token).actor_id
            q=max(game.snapshot(actor)["world_map"]["steps"],key=lambda s:s["minutes"])
            game.action(actor,"explore_hex",{"x":q["x"],"y":q["y"]},"depart")
            game.action(actor,"stop_travel",{},"stop")
            expected=game.snapshot(actor)["world_map"]["journey"]
            game.close()
            game=MultiplayerGame(path,require_invites=False,npc_enabled=False,dev_fast_forward=True)
            self.assertEqual(game.snapshot(actor)["world_map"]["journey"],expected)
            game.action(actor,"resume_travel",{},"resume")
            self.assertIsNotNone(game.snapshot(actor)["player"]["destination"])
            game.close()

    def test_combined_development_clock_moves_and_arrives_automatically(self):
        with tempfile.TemporaryDirectory() as tmp, patch(
            "medieval_world_sim.web.multiplayer.time.time"
        ) as clock:
            clock.return_value = 1_700_000_000
            path = Path(tmp) / "game.sqlite"
            game = MultiplayerGame(path, require_invites=False, npc_enabled=False,
                                   dev_fast_forward=True, dev_travel_seconds=True)
            actor = game.register("walker", "test-pw-1234", "Journey Walker")
            initial = game.snapshot(actor)
            clock.return_value += 30
            self.assertEqual(game.snapshot(actor)["minute"], initial["minute"])
            q = max(initial["world_map"]["steps"], key=lambda s: s["minutes"])
            game.action(actor, "explore_hex", {"x": q["x"], "y": q["y"]}, "depart")
            before = game.snapshot(actor)
            clock.return_value += 1
            during = game.snapshot(actor)
            self.assertEqual(during["minute"], before["minute"] + 1)
            self.assertEqual(during["world_map"]["journey"]["elapsed"], 1)
            self.assertNotEqual(during["world_map"]["marker_position"],
                                before["world_map"]["marker_position"])
            clock.return_value += q["minutes"] + 20
            after = game.snapshot(actor)
            self.assertIsNone(after["player"]["destination"])
            self.assertEqual(after["world_map"]["position"], [q["x"], q["y"]])
            self.assertEqual(after["minute"], before["minute"] + q["minutes"])
            clock.return_value += 60
            self.assertEqual(game.snapshot(actor)["minute"], after["minute"])
            game.close()

    def test_cancel_interrupted_journey_is_persistent(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "game.sqlite"
            game = MultiplayerGame(path, require_invites=False, npc_enabled=False,
                                   dev_fast_forward=True)
            actor = game.register("walker", "test-pw-1234", "Journey Walker")
            quote = max(game.snapshot(actor)["world_map"]["steps"], key=lambda s: s["minutes"])
            game.action(actor, "explore_hex", {"x": quote["x"], "y": quote["y"]}, "depart")
            with self.assertRaises(ActionError):
                game.action(actor, "cancel_travel", {}, "active-cancel")
            game.action(actor, "stop_travel", {}, "stop")
            position = game.snapshot(actor)["world_map"]["position"]
            game.action(actor, "cancel_travel", {}, "cancel")
            game.close()
            game = MultiplayerGame(path, require_invites=False, npc_enabled=False,
                                   dev_fast_forward=True)
            snapshot = game.snapshot(actor)
            self.assertFalse(snapshot["world_map"].get("journey"))
            self.assertEqual(snapshot["world_map"]["position"], position)
            with self.assertRaises(ActionError):
                game.action(actor, "resume_travel", {}, "resume")
            game.close()
