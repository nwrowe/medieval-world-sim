"""Autonomous caravan traffic shares the authoritative game clock and fog."""
from realm_fixtures import CapitalStartFixture
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from medieval_world_sim.catalog import CAPITAL, CITIES, GOODS
from medieval_world_sim.core.engine import WorldEngine
from medieval_world_sim.core.entities import Actor
from medieval_world_sim.core.exploration import map_projection, nearby_indices, sight_radius, current_hex, marker_center
from medieval_world_sim.web.multiplayer import MultiplayerGame
from medieval_world_sim.web.live_delta import activity_delta, apply_activity_delta
from medieval_world_sim.worldgen.hexgrid import hex_distance


class CaravanNetworkTests(CapitalStartFixture, unittest.TestCase):
    def setUp(self):
        self.world = WorldEngine([Actor("hero", "human"), Actor("remote", "human",
            city=next(city for city in CITIES if city != CAPITAL))])

    def test_network_has_stable_bounded_routes_and_manifests(self):
        w = self.world
        lanes = w.caravans.lanes()
        directions = {(r.a, r.b) for r in w.geography.roads}
        directions |= {(b, a) for a, b in directions}
        self.assertEqual({(l.origin, l.destination) for l in lanes}, directions)
        tiers = set()
        for lane in lanes:
            origin, dest = (w.geography_settlements[c] for c in (lane.origin, lane.destination))
            self.assertEqual(lane.path[0], (origin.x, origin.y))
            self.assertEqual(lane.path[-1], (dest.x, dest.y))
            self.assertTrue(all(hex_distance(a,b) == 1 for a,b in zip(lane.path, lane.path[1:])))
            expected = sum(w.travel.edge_minutes(None,a,b) for a,b in zip(lane.path,lane.path[1:]))
            self.assertEqual(lane.duration, 2*expected)
            self.assertGreater(lane.period,lane.duration)
            for k in range(10):
                departure = lane.phase + k*lane.period
                trip = w.caravans.trip(lane, departure)
                self.assertEqual(trip,w.caravans.trip(lane,departure))
                self.assertGreater(trip.guards,0)
                self.assertTrue(all(item in GOODS and qty > 0 for item,qty in trip.cargo))
                self.assertNotEqual(trip.id,w.caravans.trip(lane,departure+lane.period).id)
                tiers.add(trip.tier)
        self.assertEqual(tiers,{1,2,3,4})
        for minute in (0,1,60,180,1440,100000):
            trips = w.caravans.active_trips(minute)
            self.assertLessEqual(len(trips),len(lanes))
            self.assertEqual(len(trips),len({t.id for t in trips}))
            self.assertTrue(all(t.departure_minute <= minute < t.arrival_minute for t in trips))

    def test_departure_motion_arrival_and_new_consignment(self):
        w = self.world
        lane = next(l for l in w.caravans.lanes() if l.origin == CAPITAL and l.phase == 0)
        first = w.caravans.trip(lane,0)
        self.assertIn(first,w.caravans.active_trips(0))
        p, following, fraction = first.position(1)
        self.assertEqual(p,lane.path[0])
        self.assertEqual(following,lane.path[1])
        self.assertGreater(fraction,0)
        self.assertLess(fraction,1)
        self.assertNotIn(first,w.caravans.active_trips(first.arrival_minute))
        self.assertFalse(any(t.lane == lane for t in w.caravans.active_trips(first.arrival_minute)))
        self.assertNotEqual(first.id, next(t.id for t in w.caravans.active_trips(lane.period)
                                          if t.lane == lane))

    def test_fog_filters_live_contacts_even_if_every_hex_was_discovered(self):
        w = self.world
        hero = w.actors["hero"]
        remote = w.actors["remote"]
        hero.explored_hexes.update(range(len(w.geography.tiles)))
        hero.discovered_cities.update(CITIES)
        local = w.caravans.visible(hero)
        self.assertTrue(local)
        visible = nearby_indices(w.geography,*current_hex(w,hero),sight_radius(w,hero))
        for contact in local:
            x,y = contact["position"]
            self.assertIn(y*w.geography.width+x,visible)
            self.assertNotIn("path",contact)
            self.assertNotIn("route",contact)
        self.assertEqual(map_projection(w,hero)["caravans"],local)
        self.assertFalse({c["id"] for c in local} & {c["id"] for c in w.caravans.visible(remote)})
        hero.explored_hexes.clear()
        self.assertEqual(w.caravans.visible(hero),[])

    def test_motion_exposes_only_current_leg_in_sight(self):
        w = self.world
        actor = w.actors["hero"]
        trip = next(t for t in w.caravans.active_trips() if t.lane.origin == CAPITAL)
        point, following, _ = trip.position(w.minute)
        contact = next(c for c in w.caravans.visible(actor) if c["id"] == trip.id)
        self.assertEqual(contact["marker_motion"]["target"], marker_center(following))
        self.assertEqual(contact["marker_motion"]["end_minute"], trip.lane.leg_ends[0])
        # The next tile must be both currently visible and discovered.
        hidden = following[1]*w.geography.width+following[0]
        actor.explored_hexes.discard(hidden)
        contact = next(c for c in w.caravans.visible(actor) if c["id"] == trip.id)
        self.assertIsNone(contact["marker_motion"])
        self.assertEqual(contact["marker_position"], marker_center(point))

    def test_real_time_clock_exposes_fraction_without_advancing_world(self):
        with tempfile.TemporaryDirectory() as tmp, patch(
            "medieval_world_sim.web.multiplayer.time.time"
        ) as clock:
            clock.return_value = 1_700_000_000
            game = MultiplayerGame(Path(tmp)/"normal.sqlite", require_invites=False,
                                   npc_enabled=False)
            actor = game.register("walker","testing-password-123","Journey Walker")
            initial = game.snapshot(actor)
            clock.return_value += 25.5
            next_frame = game.social_snapshot(actor)
            self.assertEqual(next_frame["minute"], initial["minute"])
            self.assertEqual(next_frame["caravans"], initial["world_map"]["caravans"])
            self.assertEqual(next_frame["map_clock"],
                {"minute": initial["minute"], "tick_ms": 60000, "elapsed_ms": 25500})
            clock.return_value += 34.5
            tick = game.social_snapshot(actor)
            self.assertEqual(tick["minute"], initial["minute"] + 1)
            self.assertEqual(tick["map_clock"]["elapsed_ms"], 0)
            game.close()

    def test_standalone_clock_is_partition_independent(self):
        w = self.world
        other = WorldEngine([Actor("hero","human"), Actor("remote","human",
            city=next(city for city in CITIES if city != CAPITAL))])
        w.advance(120)
        for _ in range(12):
            other.advance(10)
        self.assertEqual(w.caravans.active_trips(),other.caravans.active_trips())
        self.assertEqual(w.caravans.visible(w.actors["hero"]),other.caravans.visible(other.actors["hero"]))

    def test_stationary_multiplayer_clock_streams_contacts_and_survives_restart(self):
        with tempfile.TemporaryDirectory() as tmp, patch(
            "medieval_world_sim.web.multiplayer.time.time"
        ) as clock:
            clock.return_value = 1_700_000_000
            path = Path(tmp)/"caravans.sqlite"
            game = MultiplayerGame(path,require_invites=False,npc_enabled=False,
                                   dev_travel_seconds=True)
            actor = game.register("walker","testing-password-123","Journey Walker")
            initial = game.social_snapshot(actor)
            self.assertTrue(initial["caravans"])
            self.assertEqual(initial["map_clock"]["tick_ms"],1000)
            self.assertEqual(initial["caravans"],game.snapshot(actor)["world_map"]["caravans"])
            self.assertIsNone(initial["player_status"]["destination"])
            clock.return_value += 1
            during = game.social_snapshot(actor)
            self.assertGreater(during["minute"],initial["minute"])
            self.assertNotEqual(initial["caravans"][0]["marker_position"],
                                during["caravans"][0]["marker_position"])
            delta = activity_delta(initial,during)
            self.assertIn("caravans",delta)
            self.assertEqual(apply_activity_delta(initial,delta),during)
            game.close()
            game = MultiplayerGame(path,require_invites=False,npc_enabled=False,
                                   dev_travel_seconds=True)
            self.assertEqual(game.snapshot(actor)["world_map"]["caravans"],during["caravans"])
            game.close()

    def test_live_playtest_clock_preserves_manual_controls_and_no_offline_catchup(self):
        with tempfile.TemporaryDirectory() as tmp, patch(
            "medieval_world_sim.web.multiplayer.time.time"
        ) as clock:
            clock.return_value = 1_700_000_000
            path = Path(tmp)/"caravans.sqlite"
            game = MultiplayerGame(path,require_invites=False,npc_enabled=False,
                                   dev_fast_forward=True,dev_travel_seconds=True)
            actor = game.register("walker","testing-password-123","Journey Walker")
            before = game.snapshot(actor)
            game.close()
            clock.return_value += 3600
            game = MultiplayerGame(path,require_invites=False,npc_enabled=False,
                                   dev_fast_forward=True,dev_travel_seconds=True,
                                   dev_live_caravans=True)
            self.assertEqual(game.snapshot(actor)["minute"],before["minute"])
            clock.return_value += 1
            active = game.snapshot(actor)
            self.assertEqual(active["minute"],before["minute"]+1)
            self.assertNotEqual(active["world_map"]["caravans"],before["world_map"]["caravans"])
            game.advance(actor,5,"manual")
            self.assertEqual(game.snapshot(actor)["minute"],active["minute"]+5)
            game.close()
