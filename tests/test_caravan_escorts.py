"""9C.2: physical rendezvous, escrow, offline escort travel and slot limits."""
from realm_fixtures import CapitalStartFixture
from pathlib import Path
import tempfile
import unittest

from medieval_world_sim.catalog import CAPITAL
from medieval_world_sim.core.engine import WorldEngine
from medieval_world_sim.core.entities import Actor
from medieval_world_sim.core.exploration import current_hex, map_projection
from medieval_world_sim.errors import ActionError
from medieval_world_sim.web.multiplayer import MultiplayerGame
from medieval_world_sim.web import checkpoint, ledger


class EscortTests(CapitalStartFixture, unittest.TestCase):
    def world(self, count=1):
        return WorldEngine([Actor("hero" if i == 0 else f"peer{i}", "human")
                            for i in range(count)])

    def contact(self, w, actor):
        for c in w.caravans.visible(actor):
            if c["escort"]:
                return c
        self.fail("Expected reachable contact")

    def test_intercept_wait_then_follow_actual_caravan_and_pay_once(self):
        w = self.world()
        w.caravans.raid_epoch = 10**9
        a = w.actors["hero"]
        start = current_hex(w, a)
        # Deterministic approaching caravan: a one-minute walk and one-minute wait.
        w.advance(32)
        c = next(c for c in w.caravans.visible(a) if c["escort"]
                 and c["escort"]["walk_minutes"] > 0
                 and c["escort"]["meet_minutes"] > c["escort"]["walk_minutes"])
        trip = next(t for t in w.caravans.active_trips() if t.id == c["id"])
        quote = c["escort"]
        before = a.gold
        city_before = w.cities[trip.lane.origin].gold
        known = set(a.explored_hexes)
        rec = w.escort_caravan(a.id, c["id"])
        self.assertEqual(rec["phase"], "approaching")
        self.assertEqual(current_hex(w,a),start)
        self.assertTrue(all(y*w.geography.width+x in known for x,y in a.travel.route_hexes))
        self.assertEqual(w.cities[trip.lane.origin].gold,city_before-quote["reward"])
        self.assertEqual(a.gold,before)
        w.advance(quote["walk_minutes"])
        self.assertEqual(w.caravans.assignment(a)["phase"],"waiting")
        self.assertEqual(current_hex(w,a),tuple(quote["target"]))
        w.advance(rec["join_minute"]-w.minute)
        self.assertEqual(w.caravans.assignment(a)["phase"],"escorting")
        self.assertEqual(current_hex(w,a),trip.position(w.minute)[0])
        self.assertEqual(map_projection(w,a)["marker_position"],
                         next(c["marker_position"] for c in w.caravans.visible(a) if c["id"]==trip.id))
        w.advance(3)
        self.assertEqual(current_hex(w,a),trip.position(w.minute)[0])
        w.advance(rec["arrival_minute"]-w.minute)
        self.assertEqual(a.city,trip.lane.destination)
        self.assertIsNone(a.destination)
        self.assertIsNone(w.caravans.assignment(a))
        self.assertEqual(a.gold,before+quote["reward"])
        w.advance(100)
        self.assertEqual(a.gold,before+quote["reward"])
        w.assert_invariants()

    def test_departure_reservation_slot_limit_and_forfeiture(self):
        w=self.world(7)
        # Exercise the peaceful delivery/slot accounting in isolation.
        w.caravans.raid_epoch = 10**9
        hero=w.actors["hero"]
        dep=w.caravans.upcoming(hero)[0]
        trip_id=dep["id"]
        treasury=w.cities[CAPITAL].gold
        for actor_id in list(w.actors)[:dep["slots"]]:
            rec=w.escort_caravan(actor_id,trip_id)
            self.assertEqual(rec["phase"],"reserved")
        last=list(w.actors)[-1]
        with self.assertRaisesRegex(ActionError,"slots"):
            w.escort_caravan(last,trip_id)
        self.assertEqual(w.cities[CAPITAL].gold,treasury-dep["slots"]*dep["escort"]["reward"])
        w.abandon_escort("hero")
        hero=w.actors["hero"]
        self.assertIsNone(hero.destination)
        self.assertIsNone(hero.travel.paused_target)
        self.assertEqual(w.cities[CAPITAL].gold,treasury-(dep["slots"]-1)*dep["escort"]["reward"])
        w.escort_caravan(last,trip_id)
        # The same command can settle departure and arrival in one large step.
        w.advance(dep["departure_in"]+dep["duration"])
        self.assertEqual(hero.gold,100)
        self.assertEqual(w.actors[last].gold,100+dep["escort"]["reward"])
        self.assertEqual(w.state.caravan_escorts,{})
        w.assert_invariants()

    def test_reservation_leaves_player_free_to_travel_and_missed_departure_does_not_stop_trip(self):
        w = self.world()
        w.caravans.raid_epoch = 10**9
        hero = w.actors["hero"]
        dep = w.caravans.upcoming(hero)[-1]
        treasury = w.cities[hero.city].gold
        w.escort_caravan(hero.id, dep["id"])
        self.assertIsNone(hero.destination)
        trip = w.caravans._trip_for(w.state.caravan_escorts[hero.id])
        w.explore_hex(hero.id, *trip.lane.path[1])
        w.stop_travel(hero.id)
        self.assertEqual(w.caravans.assignment(hero)["phase"], "reserved")
        w.explore_hex(hero.id, *trip.lane.path[1])
        w.advance(dep["departure_in"])
        self.assertIsNone(w.caravans.assignment(hero))
        self.assertEqual(w.cities[trip.lane.origin].gold, treasury)
        self.assertTrue(any(e.kind == "caravan_escort_failed" and e.data["reason"] == "missed departure" for e in w.events))
        self.assertEqual(current_hex(w, hero), trip.lane.path[1])

    def test_reservation_can_depart_after_returning_to_city(self):
        w = self.world()
        w.caravans.raid_epoch = 10**9
        hero = w.actors["hero"]
        dep = w.caravans.upcoming(hero)[-1]
        w.escort_caravan(hero.id, dep["id"])
        trip = w.caravans._trip_for(w.state.caravan_escorts[hero.id])
        w.explore_hex(hero.id, *trip.lane.path[1])
        w.advance(hero.arrival_minute - w.minute)
        w.explore_hex(hero.id, *trip.lane.path[0])
        w.advance(hero.arrival_minute - w.minute)
        w.advance(dep["departure_minute"] - w.minute)
        self.assertEqual(w.caravans.assignment(hero)["phase"], "escorting")

    def test_mid_escort_stop_does_not_leave_hidden_resume_route(self):
        w=self.world()
        c=self.contact(w,w.actors["hero"])
        rec=w.escort_caravan("hero",c["id"])
        w.advance(3)
        expected=current_hex(w,w.actors["hero"])
        w.stop_travel("hero")
        a=w.actors["hero"]
        self.assertEqual(current_hex(w,a),expected)
        self.assertIsNone(a.destination)
        self.assertIsNone(a.travel.paused_target)
        self.assertIsNone(w.caravans.assignment(a))
        self.assertEqual(a.gold,100)

    def test_unseen_or_unreachable_contact_cannot_be_accepted(self):
        w=self.world()
        a=w.actors["hero"]
        visible={c["id"] for c in w.caravans.visible(a)}
        hidden=next(t for t in w.caravans.active_trips() if t.id not in visible)
        with self.assertRaisesRegex(ActionError,"sight"):
            w.escort_caravan("hero",hidden.id)
        w.advance(3)
        a=w.actors["hero"]
        contact=self.contact(w,a)
        a.explored_hexes.intersection_update({current_hex(w,a)[1]*w.geography.width+current_hex(w,a)[0]})
        # An active caravan outside this single known hex cannot be intercepted;
        # upcoming local departures are a separately authorized operation.
        if tuple(contact["position"]) != current_hex(w,a):
            with self.assertRaisesRegex(ActionError,"sight"):
                w.escort_caravan("hero",contact["id"])

    def test_full_and_remaining_pay(self):
        w=self.world()
        trip=next(t for t in w.caravans.active_trips() if t.lane.origin==CAPITAL)
        full=w.caravans.reward(trip,trip.departure_minute)
        half=w.caravans.reward(trip,trip.departure_minute+trip.lane.duration//2)
        self.assertGreater(full,half)
        self.assertGreaterEqual(half,1)
        self.assertEqual(w.caravans.reward(trip,trip.arrival_minute),0)
        # Distance, not terrain-weighted time, determines the rate.
        from dataclasses import replace
        from math import ceil
        stretched=replace(trip,lane=replace(trip.lane,
            leg_ends=tuple(t*3 for t in trip.lane.leg_ends)))
        self.assertEqual(full,ceil(len(trip.lane.leg_ends)*(trip.tier+1)/8))
        self.assertEqual(w.caravans.reward(stretched,trip.departure_minute),full)
        self.assertEqual(w.caravans.reward(stretched,trip.departure_minute+3*trip.lane.leg_ends[0]),
                         w.caravans.reward(trip,trip.departure_minute+trip.lane.leg_ends[0]))

    def test_checkpoint_restart_escrow_and_offline_delivery(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"escort.sqlite"
            game=MultiplayerGame(path,require_invites=False,npc_enabled=False,dev_fast_forward=True)
            game.world.caravans.raid_epoch = 10**9
            game.db.execute("UPDATE world_meta SET value=? WHERE name='caravan_raid_epoch'", (b"1000000000",))
            actor=game.register("walker","secure password 123","Walker River")
            initial=game.snapshot(actor)
            dep=initial["world_map"]["departures"][0]
            rec=game.action(actor,"escort_caravan",{"caravan_id":dep["id"]},"escort-1")
            # Deal with action result idempotently through the durable journal.
            self.assertEqual(game.action(actor,"escort_caravan",{"caravan_id":dep["id"]},"escort-1"),rec)
            view=game.snapshot(actor)["world_map"]["escort"]
            self.assertEqual(view["phase"],"reserved")
            self.assertTrue(any(row[0]=="escrow" and row[1]=="caravan:"+dep["id"]
                                for row in ledger.current_rows(game.world)))
            game.create_checkpoint()
            game.close()
            game=MultiplayerGame(path,require_invites=False,npc_enabled=False,dev_fast_forward=True)
            self.assertEqual(game.snapshot(actor)["world_map"]["escort"],view)
            self.assertEqual(game.social_snapshot(actor)["caravan_escort"],view)
            game.advance(actor,dep["departure_in"],"depart")
            attached=game.snapshot(actor)
            self.assertEqual(attached["world_map"]["escort"]["phase"],"escorting")
            self.assertEqual(attached["player"]["destination"],"caravan")
            self.assertIsNone(attached["player"]["hex_target"])
            self.assertEqual(game.social_snapshot(actor)["player_status"]["destination"],"caravan")
            game.create_checkpoint()
            game.close()
            game=MultiplayerGame(path,require_invites=False,npc_enabled=False,dev_fast_forward=True)
            game.advance(actor,dep["duration"],"finish")
            final=game.snapshot(actor)
            self.assertIsNone(final["world_map"]["escort"])
            self.assertEqual(final["player"]["gold"],initial["player"]["gold"]+dep["escort"]["reward"])
            game.close()

    def test_prior_checkpoint_empty_contract_migration(self):
        w=self.world()
        data=checkpoint._encode(w.state)
        data["values"].pop("caravan_escorts")
        restored=checkpoint._decode(data)
        self.assertEqual(restored.caravan_escorts,{})


if __name__=="__main__":
    unittest.main()
