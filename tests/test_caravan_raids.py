"""Phase 9C.3 road battles: shared defense, terminal losses, and durability."""
from realm_fixtures import CapitalStartFixture
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

from medieval_world_sim.core.engine import WorldEngine
from medieval_world_sim.core.entities import Actor
from medieval_world_sim.core.exploration import current_hex
from medieval_world_sim.systems.caravan_combat import SkirmishResult, resolve_skirmish
from medieval_world_sim.web.multiplayer import MultiplayerGame
from medieval_world_sim.web import checkpoint, ledger
from medieval_world_sim.web.projection import activity_projection


def reserved_trip(w, actor):
    for dep in w.caravans.upcoming(actor):
        trip = next(w.caravans.trip(lane, dep["departure_minute"]) for lane in w.caravans.lanes()
                    if lane.origin == actor.city and w.caravans.trip(lane, dep["departure_minute"]).id == dep["id"])
        if w.caravans.raid_minute(trip) is not None:
            return dep, trip
    raise AssertionError("No ambush in upcoming departures")


class CaravanRaidTests(CapitalStartFixture, unittest.TestCase):
    def world(self, *ids):
        return WorldEngine([Actor(a, "human") for a in ids])

    def start(self, w, ids, strong=False):
        hero = w.actors[ids[0]]
        dep, trip = reserved_trip(w, hero)
        for id_ in ids:
            a = w.actors[id_]
            if strong:
                w.combat._award_xp(a, 30000)
            w.escort_caravan(id_, dep["id"])
        return trip, dep

    def test_group_defense_uses_actual_vitals_and_single_shared_outcome(self):
        w = self.world("hero", "peer", "observer")
        trip, dep = self.start(w, ("hero", "peer"), strong=True)
        moment = w.caravans.raid_minute(trip)
        total = w.total_gold
        w.advance(moment - w.minute)
        reports = [e for e in w.events if e.kind == "caravan_raid"]
        self.assertEqual({e.data["actor_id"] for e in reports}, {"hero", "peer"})
        self.assertTrue(all(e.minute == moment and e.data["escorts"] == 2 for e in reports))
        self.assertTrue(all(e.data["survived"] and not e.data["defeated"] for e in reports))
        self.assertTrue(all(e.data["stamina"] == 0 and e.data["damage"] > 0 for e in reports))
        self.assertEqual(reports[0].data["guards"], reports[1].data["guards"])
        log = reports[0].data["battle_log"]
        self.assertEqual(log, reports[1].data["battle_log"])
        for report in reports:
            data = report.data
            aid = data["actor_id"]
            self.assertEqual(data["taken"], sum(x["damage"] for x in log if x["target"] == aid))
            self.assertEqual(data["damage"], sum(x["damage"] for x in log if x["attacker"] == aid))
            self.assertEqual(data["stamina"], sum(x["stamina"] for x in log if x["attacker"] == aid))

        for id_ in ("hero", "peer", "observer"):
            notices = []
            events, _, _ = activity_projection(w, id_, id_, {}, {"hero":"Hero", "peer":"Peer"}, {}, True, notices)
            battle_events = [e for e in events if e["kind"] == "caravan_raid"]
            self.assertEqual(len(battle_events), int(id_ != "observer"))
            self.assertEqual(len(notices), int(id_ != "observer"))
            if battle_events:
                self.assertTrue(battle_events[0]["actions"])
                self.assertTrue(battle_events[0]["defense_succeeded"])
                summary = battle_events[0]["notice_summary"]
                self.assertIn("Successfully defended", summary)
                self.assertIn("damage taken", summary)
                self.assertIn("damage dealt", summary)
                self.assertNotIn("stamina", summary)
                self.assertTrue(any("Round 1" in a["text"] for a in battle_events[0]["actions"]))
                self.assertEqual(battle_events[0], notices[0])
                expected = [{k: hit[k] for k in ("damage", "remaining_hp", "max_hp")}
                            for hit in log if hit["target"] == id_ and hit["damage"] > 0]
                self.assertEqual(battle_events[0].get("defensive_hits", []), expected)
        self.assertEqual(w.state.caravan_raid_results[trip.id][1], reports[0].data["guards"])
        for id_ in ("hero", "peer"):
            a = w.actors[id_]
            self.assertEqual(current_hex(w, a), trip.position(moment)[0])
            self.assertEqual(a.stamina, a.max_stamina)
            contact = next(c for c in w.caravans.visible(a) if c["id"] == trip.id)
            self.assertTrue(contact["raid_survived"])
            self.assertEqual(contact["guards"], reports[0].data["guards"])
        w.advance(trip.arrival_minute - w.minute)
        self.assertEqual(w.state.caravan_escorts, {})
        self.assertNotIn(trip.id, w.state.caravan_raid_results)
        self.assertTrue(all(w.actors[i].gold == 100 + dep["escort"]["reward"] for i in ("hero", "peer")))
        self.assertEqual(w.total_gold, total)
        self.assertEqual(len([e for e in w.events if e.kind == "caravan_raid"]), 2)
        notices = []
        activity_projection(w, "hero", "Hero", {}, {}, {}, True, notices)
        self.assertEqual(notices[0]["kind"], "caravan_escort_completed")
        self.assertIn(f"earned {dep['escort']['reward']}g", notices[0]["text"])

    def test_defeated_escort_and_destroyed_convoy_stop_and_refund(self):
        w = self.world("hero", "peer")
        trip, dep = self.start(w, ("hero", "peer"))
        moment = w.caravans.raid_minute(trip)
        total = w.total_gold
        treasury = w.cities[trip.lane.origin].gold
        # Exercise the terminal transition independently of tuning the fight.
        def loss(world, trip, players):
            players[0].hp = 0
            return SkirmishResult(False, 1, 2, 3, 10,
                                  {a.id: {"damage": 2, "taken": 24 if a.hp == 0 else 0,
                                          "stamina": 2} for a in players})
        with patch("medieval_world_sim.systems.caravans.resolve_skirmish", side_effect=loss):
            w.advance(moment - w.minute)
        self.assertEqual(w.state.caravan_escorts, {})
        self.assertNotIn(trip, w.caravans.active_trips())
        self.assertEqual(w.cities[trip.lane.origin].gold, treasury + 2*dep["escort"]["reward"])
        for a in w.actors.values():
            self.assertIsNone(a.destination)
            self.assertIsNone(a.travel.paused_target)
            self.assertEqual(current_hex(w, a), trip.position(moment)[0])
            self.assertEqual(a.gold, 100)
        self.assertEqual(w.actors["hero"].defeated_until, moment + 60)
        self.assertIsNone(w.actors["peer"].defeated_until)
        w.advance(trip.arrival_minute - w.minute)
        self.assertEqual(w.total_gold, total)
        self.assertNotIn(trip.id, w.state.caravan_raid_results)

    def test_incapacitated_escort_stays_with_successfully_defended_caravan(self):
        w = self.world("hero", "peer")
        trip, dep = self.start(w, ("hero", "peer"))
        moment = w.caravans.raid_minute(trip)
        def defense(world, trip, players):
            players[0].hp = 0
            return SkirmishResult(True, 2, 0, 3, 6,
                                  {a.id: {"damage": 2, "taken": 24 if a.hp == 0 else 0,
                                          "stamina": 2} for a in players})
        with patch("medieval_world_sim.systems.caravans.resolve_skirmish", side_effect=defense):
            w.advance(moment)
        self.assertIn(trip, w.caravans.active_trips())
        self.assertIn("hero", w.state.caravan_escorts)
        self.assertIn("peer", w.state.caravan_escorts)
        self.assertFalse(w.caravans.can_defend(w.actors["hero"]))
        self.assertEqual(current_hex(w, w.actors["hero"]), trip.position(moment)[0])
        self.assertTrue(w.merit_system.earned("hero", "caravan_protect_1"))
        w.advance(trip.arrival_minute - moment)
        self.assertEqual(w.actors["hero"].gold, 100+dep["escort"]["reward"])
        self.assertEqual(w.actors["peer"].gold, 100+dep["escort"]["reward"])
        self.assertEqual(w.state.caravan_escorts, {})

    def test_real_equipment_contributes_and_wears(self):
        w = self.world("hero")
        a = w.actors["hero"]
        sword = w._mint_gear(a, "sword", 70, "crafted")
        w.combat.equip(a.id, sword.id)
        w.combat._award_xp(a, 1000)
        trip, _ = self.start(w, ("hero",))
        moment = w.caravans.raid_minute(trip)
        w.advance(moment)
        event = next(e.data for e in w.events if e.kind == "caravan_raid")
        self.assertGreater(event["damage"], 0)
        self.assertEqual(event["stamina"], 0)
        self.assertGreater(w.state.gear_wear.get(sword.id, 0), 0)
        self.assertEqual(a.stamina, a.max_stamina-event["stamina"])

    def test_zero_stamina_and_mana_escort_still_uses_equipped_weapon(self):
        w = self.world("hero")
        a = w.actors["hero"]
        sword = w._mint_gear(a, "sword", 70, "crafted")
        w.combat.equip(a.id, sword.id)
        w.combat._award_xp(a, 30000)
        _, trip = reserved_trip(w, a)
        a.stamina = a.mana = 0
        result = resolve_skirmish(w, trip, [a])
        swings = [x for x in result.log if x["attacker"] == a.id]
        self.assertTrue(swings)
        self.assertTrue(all(x["weapon"] == "Sword" and x["stamina"] == 0 for x in swings))
        self.assertEqual((a.stamina, a.mana), (0, 0))

    def test_destroyed_convoy_cancels_approach_without_remote_combat(self):
        w = self.world("hero")
        a = w.actors["hero"]
        w.advance(32)
        contact = next(c for c in w.caravans.visible(a) if c["escort"] and c["escort"]["meet_minutes"] > 1)
        moment = w.minute+1
        w.escort_caravan(a.id, contact["id"])
        gold = w.total_gold
        def ambush(trip):
            return moment if trip.id == contact["id"] else None
        def loss(world, trip, players):
            self.assertEqual(players, [], "approaching escorts may not fight remotely")
            return SkirmishResult(False, 0, 2, 3, 10, {})
        with patch.object(w.caravans, "raid_minute", side_effect=ambush), patch(
                "medieval_world_sim.systems.caravans.resolve_skirmish", side_effect=loss):
            w.advance(1)
            self.assertFalse(any(t.id == contact["id"] for t in w.caravans.active_trips()))
        self.assertEqual(w.state.caravan_escorts, {})
        self.assertIsNone(a.destination)
        self.assertEqual(a.hp, a.max_hp)
        self.assertEqual(a.stamina, a.max_stamina)
        self.assertEqual(w.total_gold, gold)
        self.assertTrue(any(e.kind == "caravan_escort_failed" for e in w.events))
        self.assertFalse(any(e.kind == "caravan_raid" for e in w.events))

    def test_clock_chunking_uses_same_battle_and_recovery(self):
        one, many = self.world("hero"), self.world("hero")
        trip, _ = self.start(one, ("hero",))
        self.start(many, ("hero",))
        end = trip.arrival_minute + 65
        one.advance(end)
        for _ in range(end):
            many.advance(1)
        self.assertEqual(one.actors["hero"].vitals, many.actors["hero"].vitals)
        self.assertEqual(one.actors["hero"].gold, many.actors["hero"].gold)
        self.assertEqual([e.data for e in one.events if e.kind == "caravan_raid"],
                         [e.data for e in many.events if e.kind == "caravan_raid"])

    def test_unescorted_raid_is_deterministic_and_read_only(self):
        w = self.world("hero")
        dep, trip = reserved_trip(w, w.actors["hero"])
        moment = w.caravans.raid_minute(trip)
        before = checkpoint._encode(w.state)
        outcome = w.caravans.raid_status(trip, moment)
        self.assertEqual(outcome, w.caravans.raid_status(trip, moment + 1))
        self.assertEqual(outcome[1], trip in w.caravans.active_trips(moment))
        self.assertEqual(before, checkpoint._encode(w.state))

    def test_legacy_defense_cost_and_event_schema_preserved_on_full_replay(self):
        with TemporaryDirectory() as tmp:
            db = Path(tmp)/"legacy-defense.sqlite"
            game = MultiplayerGame(db, require_invites=False, dev_fast_forward=True)
            aid = game.register("legacyguard", "strong pass phrase 123", "Legacy Guard")
            game.world.caravans.defense_epoch = 10**9
            for i in range(8):
                try:
                    _, trip = reserved_trip(game.world, game.world.actors[aid])
                    break
                except AssertionError:
                    game.advance(aid, 60, f"wait-{i}")
            else:
                self.fail("No scheduled raid")
            game.action(aid, "escort_caravan", {"caravan_id": trip.id}, "escort")
            game.advance(aid, game.world.caravans.raid_minute(trip)-game.world.minute, "battle")
            old_report = next(e.data for e in game.world.events if e.kind == "caravan_raid")
            self.assertNotIn("battle_log", old_report)
            old_minute = game.world.minute
            old_vitals = game.world.actors[aid].vitals
            old_rows = ledger.current_rows(game.world)
            game.db.execute("DELETE FROM world_checkpoints")
            game.db.execute("DELETE FROM world_meta WHERE name='caravan_defense_epoch'")
            game.close()
            game = MultiplayerGame(db, require_invites=False, dev_fast_forward=True)
            self.assertEqual(game.world.caravans.defense_epoch, old_minute)
            self.assertEqual(game.world.actors[aid].vitals, old_vitals)
            self.assertEqual(ledger.current_rows(game.world), old_rows)
            self.assertEqual(next(e.data for e in game.world.events if e.kind == "caravan_raid"), old_report)
            game.close()

    def test_durable_raid_restart_and_legacy_replay(self):
        with TemporaryDirectory() as tmp:
            db = Path(tmp)/"raid.sqlite"
            game = MultiplayerGame(db, require_invites=False, dev_fast_forward=True)
            aid = game.register("escort", "strong pass phrase 123", "Escort Test")
            # Select an upcoming route with a real deterministic ambush.
            # Some starting cities have no immediate raid; advance safely to the next one.
            for _ in range(8):
                try:
                    dep, trip = reserved_trip(game.world, game.world.actors[aid])
                    break
                except AssertionError:
                    game.advance(aid, 60, f"wait-{_}")
            else:
                self.fail("No scheduled raid")
            game.action(aid, "escort_caravan", {"caravan_id": trip.id}, "escort")
            moment = game.world.caravans.raid_minute(trip)
            game.advance(aid, moment-game.world.minute, "battle")
            report = [e.data for e in game.world.events if e.kind == "caravan_raid"]
            self.assertEqual(len(report), 1)
            snapshot = game.snapshot(aid)
            notice = next(e for e in snapshot["caravan_notices"] if e["kind"] == "caravan_raid")
            self.assertTrue(notice["actions"])
            self.assertEqual(game.social_snapshot(aid)["caravan_notices"], snapshot["caravan_notices"])
            rows = ledger.current_rows(game.world)
            state = game.world.actors[aid].vitals
            game.create_checkpoint()
            game.close()
            game = MultiplayerGame(db, require_invites=False, dev_fast_forward=True)
            self.assertEqual(game.world.actors[aid].vitals, state)
            self.assertEqual(ledger.current_rows(game.world), rows)
            self.assertEqual([e.data for e in game.world.events if e.kind == "caravan_raid"], report)
            game.advance(aid, trip.arrival_minute-game.world.minute, "finish")
            self.assertEqual(len([e for e in game.world.events if e.kind == "caravan_raid"]), 1)
            game.close()

        # Simulate an upgraded 9C.2 journal: old time is peaceful, including
        # a previously completed escort. Full replay must reconcile its ledger.
        with TemporaryDirectory() as tmp:
            db = Path(tmp)/"old.sqlite"
            game = MultiplayerGame(db, require_invites=False, dev_fast_forward=True)
            aid = game.register("walker", "secure password 123", "Walker Test")
            game.world.caravans.raid_epoch = 10**9
            dep = game.world.caravans.upcoming(game.world.actors[aid])[0]
            game.action(aid, "escort_caravan", {"caravan_id":dep["id"]}, "old-escort")
            game.advance(aid, dep["departure_in"]+dep["duration"], "old-finish")
            old_minute = game.world.minute
            old_rows = ledger.current_rows(game.world)
            game.db.execute("DELETE FROM world_checkpoints")
            game.db.execute("DELETE FROM world_meta WHERE name='caravan_raid_epoch'")
            game.close()
            game = MultiplayerGame(db, require_invites=False, dev_fast_forward=True)
            self.assertEqual(game.world.caravans.raid_epoch, old_minute)
            self.assertEqual(ledger.current_rows(game.world), old_rows)
            self.assertFalse(any(e.kind == "caravan_raid" for e in game.world.events))
            game.close()
