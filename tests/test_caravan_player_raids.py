"""Phase 9C.4: physical player raids, shared battles, and conserved payouts."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from medieval_world_sim.core.engine import WorldEngine
from medieval_world_sim.core.entities import Actor
from medieval_world_sim.core.exploration import current_hex
from medieval_world_sim.errors import ActionError
from medieval_world_sim.systems.caravan_combat import SkirmishResult
from medieval_world_sim.systems.caravan_player_raids import fairness, allocate
from medieval_world_sim.web.multiplayer import MultiplayerGame
from medieval_world_sim.web import ledger
from medieval_world_sim.web.projection import activity_projection


class PlayerRaidTests(unittest.TestCase):
    def setup_world(self):
        w = WorldEngine([Actor(a, "human") for a in ("a", "b", "d", "observer")])
        w.caravans.raid_epoch = 10**9
        c = next(c for c in w.caravans.visible(w.actors["a"]) if c["raid"])
        return w, c

    @staticmethod
    def light_strike(actor,target,*args,**kwargs):
        damage=min(target.hp,1)
        target.hp-=damage
        return damage,False

    def test_caravan_commitment_replaces_ordinary_journey(self):
        for kind in ("raid", "escort"):
            with self.subTest(kind=kind):
                w, c = self.setup_world()
                a = w.actors["a"]
                trip = next(t for t in w.caravans.active_trips() if t.id == c["id"])
                original_target = trip.lane.path[2]
                w.explore_hex("a", *original_target)
                w.advance(a.travel.route_durations[0])
                position = current_hex(w, a)
                self.assertNotEqual(position, original_target)
                self.assertIsNotNone(a.destination)
                route = a.travel.route_hexes
                arrival = a.arrival_minute
                gold = w.total_gold
                commit = getattr(w, kind + "_caravan")
                with self.assertRaises(ActionError):
                    commit("a", "unavailable-caravan")
                a = w.actors["a"]
                self.assertEqual(a.travel.route_hexes, route)
                self.assertEqual(a.arrival_minute, arrival)
                contact = next(v for v in w.caravans.visible(a) if v["id"] == c["id"])
                self.assertIsNotNone(contact[kind])
                commit("a", c["id"])
                a = w.actors["a"]
                orders = (w.state.caravan_raid_orders if kind == "raid"
                          else w.state.caravan_escorts)
                self.assertEqual(orders["a"].trip_id, c["id"])
                self.assertEqual(current_hex(w, a), position)
                self.assertIsNone(a.travel.paused_target)
                self.assertNotEqual(a.travel.route_hexes, route)
                self.assertTrue(any(e.kind == "travel_cancelled" for e in w.events))
                other = w.escort_caravan if kind == "raid" else w.raid_caravan
                with self.assertRaises(ActionError):
                    other("a", c["id"])
                self.assertEqual(w.total_gold, gold)
                w.assert_invariants()

    def test_real_group_fight_and_conservation(self):
        w, c = self.setup_world()
        w.caravans.legacy_auto_raids = True
        gold = w.total_gold
        w.escort_caravan("d", c["id"])
        w.raid_caravan("a", c["id"])
        w.raid_caravan("b", c["id"])
        orders = w.state.caravan_raid_orders
        self.assertEqual(orders["a"].rendezvous, orders["b"].rendezvous)
        self.assertEqual(orders["a"].join_minute, orders["b"].join_minute)
        point, moment = orders["a"].rendezvous, orders["a"].join_minute
        self.assertEqual(w.actors["a"].gold, 100)
        self.assertEqual(orders["a"].stake, 0)
        w.advance(moment)
        self.assertFalse(orders)
        reports = [e for e in w.events if e.kind == "caravan_player_battle"]
        self.assertEqual({e.data["actor_id"] for e in reports}, {"a","b","d"})
        self.assertTrue(all(e.minute == moment for e in reports))
        defender = next(e.data for e in reports if e.data["actor_id"] == "d")
        self.assertEqual(defender["stamina"], 0)
        self.assertTrue(any(e.data["stamina"] > 0 for e in reports if e.data["side"] == "raid"))
        self.assertTrue(defender["battle_log"])
        self.assertTrue(all(e.data["battle_log"] == defender["battle_log"] for e in reports))
        for actor in ("a", "b", "d", "observer"):
            events, _, _ = activity_projection(w, actor, actor, {}, {}, {}, True)
            hit_events = [e for e in events if e.get("defensive_hits")]
            expected = [hit for hit in defender["battle_log"] if hit["target"] == "d" and hit["damage"] > 0]
            self.assertEqual(sum(len(e["defensive_hits"]) for e in hit_events),
                             len(expected) if actor == "d" else 0)
        self.assertEqual(current_hex(w,w.actors["a"]),point)
        self.assertEqual(w.total_gold,gold)
        self.assertIn(c["id"],w.state.caravan_player_raid_results)
        with self.assertRaises(ActionError):
            w.raid_caravan("observer",c["id"])
        w.advance(60)
        self.assertEqual(len([e for e in w.events if e.kind=="caravan_player_battle"]),3)
        self.assertEqual(w.total_gold,gold)

    def test_cancel_costs_no_gold_but_prevents_side_switch(self):
        w,c = self.setup_world()
        gold = w.total_gold
        w.raid_caravan("a",c["id"])
        w.abandon_raid("a")
        self.assertEqual(w.actors["a"].gold,100)
        self.assertEqual(w.total_gold,gold)
        with self.assertRaises(ActionError):
            w.escort_caravan("a",c["id"])
        with self.assertRaises(ActionError):
            w.raid_caravan("a",c["id"])
        self.assertFalse(w.state.caravan_raid_orders)

    def test_raid_available_without_any_gold(self):
        w,c = self.setup_world()
        a = w.actors["a"]
        w.cities[a.city].gold += a.gold
        a.gold = 0
        gold = w.total_gold
        visible = next(t for t in w.caravans.visible(a) if t["id"] == c["id"])
        self.assertIsNotNone(visible["raid"])
        w.raid_caravan("a",c["id"])
        self.assertEqual(a.gold,0)
        self.assertEqual(w.state.caravan_raid_orders["a"].stake,0)
        w.abandon_raid("a")
        self.assertEqual(a.gold,0)
        self.assertEqual(w.total_gold,gold)

    def test_defense_bonus_paid_by_treasury_and_legacy_stake_refunded(self):
        w,c = self.setup_world()
        w.caravans.legacy_auto_raids = True
        gold = w.total_gold
        w.escort_caravan("d",c["id"])
        w.caravans.legacy_raid_stakes = True
        w.raid_caravan("a",c["id"])
        self.assertGreater(w.state.caravan_raid_orders["a"].stake,0)
        w.caravans.legacy_raid_stakes = False
        w.raid_caravan("b",c["id"])
        def defense(world,trip,defenders,player_raiders,guard_count):
            for a in player_raiders:
                a.hp = 0
            return SkirmishResult(True,guard_count,0,2,3,{
                a.id:{"damage":10,"taken":0,"stamina":0}
                for a in defenders+player_raiders})
        with patch("medieval_world_sim.systems.caravan_player_raids.resolve_skirmish",side_effect=defense):
            w.advance(c["raid"]["meet_minutes"])
        self.assertEqual(w.actors["a"].gold,100)
        self.assertEqual(w.actors["b"].gold,100)
        report = next(e.data for e in w.events if e.kind=="caravan_player_battle" and e.data["actor_id"]=="d")
        self.assertGreater(report["gold"],0)
        self.assertEqual(w.total_gold,gold)

    def test_destroyed_convoy_shares_actual_treasury(self):
        w,c = self.setup_world()
        w.caravans.legacy_auto_raids = True
        total = w.total_gold
        w.escort_caravan("d",c["id"])
        w.raid_caravan("a",c["id"])
        w.raid_caravan("b",c["id"])
        def victory(world,trip,defenders,player_raiders,guard_count):
            defenders[0].hp=0
            return SkirmishResult(False,0,2,2,3,{
                a.id:{"damage":9 if a.id=="a" else 3,"taken":0,"stamina":5}
                for a in defenders+player_raiders})
        with patch("medieval_world_sim.systems.caravan_player_raids.resolve_skirmish",side_effect=victory):
            w.advance(c["raid"]["meet_minutes"])
        self.assertFalse(w.state.caravan_escorts)
        self.assertFalse(any(t.id==c["id"] for t in w.caravans.active_trips()))
        self.assertGreater(w.actors["a"].gold,w.actors["b"].gold)
        self.assertGreater(w.actors["b"].gold,100)
        self.assertIsNotNone(w.actors["d"].defeated_until)
        self.assertEqual(w.total_gold,total)

    def test_incapacitated_passenger_is_excluded_from_player_raid_and_resumes_travel(self):
        w,c = self.setup_world()
        w.escort_caravan("d",c["id"])
        w.raid_caravan("a",c["id"])
        escort = w.state.caravan_escorts["d"]
        moment = w.state.caravan_raid_orders["a"].join_minute
        if escort.join_minute < moment:
            w.advance(escort.join_minute)
        else:
            # Both commitments rendezvous on the same boundary; set the
            # injury immediately after the escort boards but before combat.
            original = w.caravans._attach
            def attach(actor, contract):
                original(actor, contract)
                if actor.id == "d":
                    actor.hp = 1
                    actor.defeated_until = w.minute + 60
            w.caravans._attach = attach
        if w.state.caravan_escorts["d"].phase == "escorting":
            w.actors["d"].hp = 1
            w.actors["d"].defeated_until = w.minute + 60
        w.advance(moment - w.minute)
        battle = w.state.caravan_battles[c["id"]]
        self.assertNotIn("d",battle["defenders"])
        self.assertEqual(w.state.caravan_escorts["d"].phase,"fighting")
        self.assertIsNone(w.caravans.battle_for("d"))
        w.caravans.finish_draw(battle,"timeout")
        self.assertEqual(w.state.caravan_escorts["d"].phase,"escorting")
        self.assertFalse(w.caravans.can_defend(w.actors["d"]))
        w.assert_invariants()

    def test_interactive_raid_stops_and_resumes_caravan(self):
        w,c = self.setup_world()
        gold = w.total_gold
        w.escort_caravan("d",c["id"])
        w.raid_caravan("a",c["id"])
        moment = w.state.caravan_raid_orders["a"].join_minute
        w.advance(moment)
        battle = w.state.caravan_battles[c["id"]]
        trip = w.caravans._battle_trip(battle)
        initial = trip.position(w.minute)
        self.assertEqual(w.actors["a"].stamina,100)
        self.assertEqual(battle["log"],[])
        self.assertEqual(w.state.caravan_escorts["d"].phase,"fighting")
        self.assertEqual(current_hex(w,w.actors["d"]), initial[0])
        w.advance(3)
        self.assertEqual(w.caravans._battle_trip(battle).position(w.minute),initial)
        self.assertEqual(w.state.caravan_battles[c["id"]]["round"],0)
        visible = next(t for t in w.caravans.visible(w.actors["a"]) if t["id"]==c["id"])
        self.assertIsNone(visible["marker_motion"])
        self.assertTrue(visible["in_battle"])
        with self.assertRaises(ActionError):
            w.caravan_raid_turn("observer","d","fists","")
        # Invalid requests roll back without consuming stamina.
        with self.assertRaises(ActionError):
            w.caravan_raid_turn("a","observer","fists","")
        with patch.object(w.combat,"duel_strike",side_effect=self.light_strike):
            w.caravan_raid_turn("a","d","fists","")
        self.assertLess(w.actors["d"].hp,w.actors["d"].max_hp)
        self.assertEqual(w.actors["d"].stamina,100)
        self.assertEqual(w.actors["a"].stamina,80)
        events, active, _ = activity_projection(w,"d","Defender",{}, {}, {}, True)
        self.assertEqual(sum(len(e.get("defensive_hits",[])) for e in events),1)
        self.assertEqual(w.caravans.battle_view("a",{})["round"],1)
        w._flee_success=True
        w.flee_duel("a")
        self.assertFalse(w.state.caravan_battles)
        self.assertEqual(w.state.caravan_escorts["d"].phase,"escorting")
        trip = w.caravans._trip_for(w.state.caravan_escorts["d"])
        self.assertEqual(trip.position(w.minute),initial)
        self.assertEqual(w.total_gold,gold)
        self.assertTrue(w.merit_system.earned("d","caravan_protect_1"))
        self.assertFalse(w.merit_system.earned("a","caravan_raid_1"))
        events, _, _ = activity_projection(w,"d","Defender",{}, {}, {}, True)
        self.assertEqual(sum(len(e.get("defensive_hits",[])) for e in events),1)
        w.advance(trip.arrival_minute-w.minute)
        self.assertNotIn("d",w.state.caravan_escorts)
        self.assertEqual(w.total_gold,gold)

    def test_raid_physical_impacts_follow_selected_target_and_final_hit(self):
        w, c = self.setup_world()
        w.raid_caravan("a", c["id"])
        w.advance(w.state.caravan_raid_orders["a"].join_minute)
        battle = w.state.caravan_battles[c["id"]]
        guard = next(iter(battle["guards"]))
        with patch.object(w.combat, "duel_strike", side_effect=lambda a,t,*args,**kw: (0,False) if a.id=="a" else self.light_strike(a,t)):
            w.caravan_raid_turn("a", guard, "fists", "")
        view = w.caravans.battle_view("a", {})
        self.assertEqual(view["last_target_id"], guard)
        self.assertEqual(len(view["impacts"]), 1 + len(battle["guards"]))
        self.assertEqual(view["impacts"][0]["region"], None)
        self.assertEqual(view["impacts"][0]["outcome"], "miss")
        self.assertEqual(view["impacts"][1]["target"], "a")
        self.assertEqual(view["impacts"][1]["outcome"], "hit")
        for target in battle["guards"]:
            battle["guards"][target] = 1 if target == guard else 0
        with patch.object(w.combat, "_duel_rolls", return_value=(99, 99, 100)):
            w.caravan_raid_turn("a", guard, "fists", "")
        self.assertFalse(w.state.caravan_battles)
        report = w.state.last_duels["a"]
        self.assertEqual(report["outcome"], "won")
        self.assertEqual(report["last_target_id"], guard)
        self.assertEqual(report["impacts"][0]["damage"], 1)
        self.assertEqual(report["impacts"][0]["outcome"], "hit")
        self.assertEqual(next(t["hp"] for t in report["targets"] if t["id"] == guard), 0)

    def test_raid_party_member_can_flee_without_stopping_others(self):
        w,c = self.setup_world()
        w.raid_caravan("a",c["id"])
        w.raid_caravan("b",c["id"])
        w.advance(c["raid"]["meet_minutes"])
        w._flee_success=True
        w.flee_duel("a")
        self.assertIsNone(w.caravans.battle_for("a"))
        self.assertIsNotNone(w.caravans.battle_for("b"))
        self.assertEqual(w.state.last_duels["a"]["outcome"],"fled")
        w.flee_duel("b")
        self.assertFalse(w.state.caravan_battles)
        self.assertFalse(w.merit_system.earned("a","caravan_raid_1"))

    def test_raid_waits_for_next_move_even_across_departure_periods(self):
        w,c = self.setup_world()
        w.escort_caravan("d",c["id"])
        w.raid_caravan("a",c["id"])
        w.advance(c["raid"]["meet_minutes"])
        battle = w.state.caravan_battles[c["id"]]
        hp = w.actors["a"].hp
        self.assertEqual(hp, w.actors["a"].max_hp)
        self.assertEqual(battle["round"],0)
        self.assertEqual(battle["log"],[])
        trip = w.caravans._battle_trip(battle)
        position = trip.position(w.minute)
        target = next(iter(battle["guards"]))
        with patch.object(w.combat,"duel_strike",side_effect=self.light_strike):
            w.caravan_raid_turn("a",target,"fists","")
            hits = list(battle["log"])
            hp = w.actors["a"].hp
            w.advance(trip.lane.period*3)
            self.assertEqual(w.actors["a"].hp,hp)
            self.assertEqual(battle["log"],hits)
            self.assertEqual(battle["round"],1)
            self.assertEqual(w.caravans._battle_trip(battle).position(w.minute),position)
            self.assertIn(c["id"],[t.id for t in w.caravans.active_trips()])
            w.caravan_raid_turn("a",target,"fists","")
        self.assertEqual(battle["round"],2)
        w._flee_success=True
        w.flee_duel("a")
        self.assertFalse(w.state.caravan_battles)
        w.assert_invariants()

    def test_wall_clock_raid_draw_releases_caravan_and_preserves_gold(self):
        w,c = self.setup_world()
        w.escort_caravan("d",c["id"])
        w.raid_caravan("a",c["id"])
        w.combat.command_time = 1_000_000
        w.advance(c["raid"]["meet_minutes"])
        battle = w.caravans.battle_for("a")
        self.assertEqual(battle["deadline_at"],1_180_000)
        start_gold = w.total_gold
        initial = w.caravans._battle_trip(battle).position(w.minute)
        w.combat.resolve_clock(1_179_999)
        self.assertIsNotNone(w.caravans.battle_for("a"))
        w.advance(30)
        w.combat.resolve_clock(1_180_000)
        self.assertIsNone(w.caravans.battle_for("a"))
        self.assertEqual(w.state.last_duels["a"]["outcome"],"draw")
        self.assertEqual(w.state.last_duels["a"]["draw_reason"],"timeout")
        self.assertEqual(w.state.last_duels["a"]["gold"],0)
        self.assertEqual(w.total_gold,start_gold)
        trip = w.caravans._trip_for(w.state.caravan_escorts["d"])
        self.assertEqual(trip.position(w.minute),initial)
        self.assertEqual(w.state.caravan_escorts["d"].phase,"escorting")
        w.assert_invariants()

    def test_fifteen_rounds_against_one_guard_draw(self):
        w,c = self.setup_world()
        w.raid_caravan("a",c["id"])
        w.advance(c["raid"]["meet_minutes"])
        battle = w.caravans.battle_for("a")
        target = next(iter(battle["guards"]))
        with patch.object(w.combat,"_duel_rolls",return_value=(0,99,100)):
            for n in range(15):
                result = w.caravan_raid_turn("a",target,"fists","")
                self.assertEqual(result["outcome"],"draw" if n==14 else "ongoing")
        self.assertEqual(w.state.last_duels["a"]["draw_reason"],"round_limit")
        self.assertFalse(w.state.caravan_battles)

    def test_solo_all_living_guards_counter_once_and_stop_on_defeat(self):
        w,c = self.setup_world()
        w.raid_caravan("a",c["id"])
        w.advance(c["raid"]["meet_minutes"])
        battle = w.caravans.battle_for("a")
        guards = list(battle["guards"])
        self.assertGreater(len(guards), 1)
        def strike(actor,target,slot,**kwargs):
            if actor.id == "a":
                damage = target.hp
            else:
                damage = min(target.hp, 1)
            target.hp -= damage
            return damage,False
        with patch.object(w.combat,"duel_strike",side_effect=strike):
            w.caravan_raid_turn("a",guards[0],"fists","")
        log = battle["log"]
        self.assertEqual(log[0]["attacker"],"a")
        self.assertEqual(log[0]["target"],guards[0])
        self.assertEqual([s["attacker"] for s in log[1:]],guards[1:])
        self.assertTrue(all(s["round"]==1 and s["stamina"]==0 for s in log[1:]))
        self.assertEqual(w.actors["a"].hp,w.actors["a"].max_hp-len(guards)+1)
        self.assertEqual(w.caravans.battle_view("a",{})["strikes"][0]["id"],c["id"]+":0")
        w.actors["a"].hp=1
        with patch.object(w.combat,"duel_strike",side_effect=lambda a,t,*args,**kw: (0,False) if a.id=="a" else strike(a,t,None)):
            result=w.caravan_raid_turn("a",guards[1],"fists","")
        self.assertEqual(result["outcome"],"lost")
        self.assertEqual(len([s for s in log if s["round"]==2]),2)
        self.assertEqual(w.actors["a"].hp,0)
        self.assertIsNotNone(w.actors["a"].defeated_until)

    def test_group_round_waits_for_each_raider_and_spends_guard_reserve_once(self):
        w,c = self.setup_world()
        w.raid_caravan("a",c["id"])
        w.raid_caravan("b",c["id"])
        w.advance(c["raid"]["meet_minutes"])
        battle=w.caravans.battle_for("a")
        guards=list(battle["guards"])
        def strike(actor,target,slot,**kwargs):
            if actor.id in ("a","b"):
                return 0,False
            target.hp -= 4
            return 4,False
        with patch.object(w.combat,"duel_strike",side_effect=strike):
            w.caravan_raid_turn("a",guards[0],"guard","")
            self.assertEqual(len(battle["log"]),1)
            self.assertTrue(w.caravans.battle_view("a",{})["waiting_for_party"])
            self.assertFalse(w.caravans.battle_view("b",{})["waiting_for_party"])
            with self.assertRaises(ActionError):
                w.caravan_raid_turn("a",guards[0],"fists","")
            battle=w.caravans.battle_for("a")
            w.caravan_raid_turn("b",guards[0],"fists","")
        self.assertEqual(battle["round"],1)
        self.assertEqual(battle["turns"],{"a":1,"b":1})
        self.assertEqual([s["attacker"] for s in battle["log"][2:]],guards)
        self.assertEqual([s["target"] for s in battle["log"][2:]],["a","b"]*(len(guards)//2)+(["a"] if len(guards)%2 else []))
        received=[s["damage"] for s in battle["log"][2:] if s["target"]=="a"]
        self.assertEqual(sum(received),max(0,4*len(received)-6))
        self.assertEqual(w.caravans.target_rounds(battle,"a",guards[0]),1)
        self.assertFalse(w.caravans.battle_view("a",{})["waiting_for_party"])
        w.assert_invariants()

    def test_each_raider_prepays_only_once_across_targets(self):
        w,c=self.setup_world()
        w.raid_caravan("a",c["id"])
        w.raid_caravan("b",c["id"])
        w.advance(c["raid"]["meet_minutes"])
        battle=w.caravans.battle_for("a")
        guards=list(battle["guards"])
        for aid in ("a","b"):
            w.actors[aid].stamina=20
            self.assertEqual(w.caravans.battle_view(aid,{})["entry_stamina"],20)
        with patch.object(w.combat,"duel_strike",return_value=(0,False)):
            w.caravan_raid_turn("a",guards[0],"fists","")
            self.assertEqual(w.actors["a"].stamina,0)
            self.assertEqual(w.actors["b"].stamina,20)
            w.caravan_raid_turn("b",guards[0],"guard","")
            self.assertEqual(w.actors["b"].stamina,0)
            for aid in ("a","b"):
                self.assertEqual(w.caravans.battle_view(aid,{})["entry_stamina"],0)
                w.caravan_raid_turn(aid,guards[-1],"fists","")
                self.assertEqual(w.actors[aid].stamina,0)
                self.assertEqual(battle["contributions"][aid]["stamina"],20)
        w.assert_invariants()

    def test_failed_flee_is_group_action(self):
        w,c=self.setup_world()
        w.raid_caravan("a",c["id"])
        w.advance(c["raid"]["meet_minutes"])
        battle=w.caravans.battle_for("a")
        w._flee_success=False
        with patch.object(w.combat,"_duel_rolls",return_value=(0,99,100)):
            result=w.flee_duel("a")
        self.assertFalse(result["escaped"])
        self.assertEqual(battle["log"][0]["outcome"],"flee_failed")
        self.assertEqual(len(battle["log"]),1+len(battle["guards"]))

    def test_historical_timed_battle_still_replays(self):
        w,c = self.setup_world()
        w.caravans.use_legacy_battle_rules(True)
        w.raid_caravan("a",c["id"])
        w.advance(c["raid"]["meet_minutes"]+60)
        self.assertFalse(w.state.caravan_battles)

    def test_interactive_victory(self):
        w,c = self.setup_world()
        total = w.total_gold
        w.raid_caravan("a",c["id"])
        w.advance(c["raid"]["meet_minutes"])
        battle = w.state.caravan_battles[c["id"]]
        targets = list(battle["guards"])
        def strike(actor,target,slot,**kwargs):
            if actor.id != "a":
                return 0,False
            before=target.hp
            target.hp=0
            return before,False
        with patch.object(w.combat,"duel_strike",side_effect=strike):
            for target in targets:
                outcome=w.caravan_raid_turn("a",target,"fists","")
        self.assertEqual(outcome["outcome"],"won")
        self.assertFalse(w.state.caravan_battles)
        self.assertFalse(any(t.id==c["id"] for t in w.caravans.active_trips()))
        self.assertTrue(w.merit_system.earned("a","caravan_raid_1"))
        self.assertFalse(w.merit_system.earned("a","caravan_raid_10"))
        self.assertEqual(w.total_gold,total)

    def test_fairness_and_contribution(self):
        self.assertEqual(fairness(100,50),100)
        self.assertEqual(fairness(100,200),50)
        w,_ = self.setup_world()
        a,b,d = (w.actors[x] for x in ("a","b","d"))
        d.hp=0
        self.assertEqual(allocate(11,[a,b,d],{"a":{"damage":3},"b":{"damage":1},"d":{"damage":100}}),{"a":8,"b":3})

    def test_checkpoint_and_tail_replay(self):
        with TemporaryDirectory() as tmp:
            db=Path(tmp)/"raid.sqlite"
            game=MultiplayerGame(db,require_invites=False,dev_fast_forward=True)
            aid=game.register("raider","secure passphrase 123","Raid Test")
            for i in range(12):
                c=next((c for c in game.world.caravans.visible(game.world.actors[aid]) if c["raid"]),None)
                if c:
                    break
                game.advance(aid,10,f"wait-{i}")
            self.assertIsNotNone(c)
            game.action(aid,"raid_caravan",{"caravan_id":c["id"]},"commit")
            rows=ledger.current_rows(game.world)
            game.create_checkpoint()
            game.close()
            game=MultiplayerGame(db,require_invites=False,dev_fast_forward=True)
            self.assertEqual(ledger.current_rows(game.world),rows)
            self.assertEqual(game.snapshot(aid)["world_map"]["raid"]["id"],c["id"])
            game.advance(aid,c["raid"]["meet_minutes"],"battle")
            self.assertTrue(game.snapshot(aid)["duel"]["caravan"])
            target = game.snapshot(aid)["duel"]["targets"][0]["id"]
            game.action(aid,"caravan_raid_turn",{"target_id":target,"move":"fists","node_id":""},"first-hit")
            active = game.snapshot(aid)["duel"]
            self.assertTrue(active["log"])
            game.create_checkpoint()
            game.close()
            game=MultiplayerGame(db,require_invites=False,dev_fast_forward=True)
            self.assertEqual(game.snapshot(aid)["duel"],active)
            game.db.execute("DELETE FROM world_checkpoints")
            game.close()
            game=MultiplayerGame(db,require_invites=False,dev_fast_forward=True)
            self.assertEqual(game.snapshot(aid)["duel"],active)
            game.advance(aid,500,"wait-for-turn")
            self.assertIsNotNone(game.snapshot(aid)["duel"])
            with patch("medieval_world_sim.web.multiplayer.secrets.randbits", return_value=1):
                game.action(aid,"flee_duel",{},"withdraw")
            reports=[e.data for e in game.world.events if e.kind=="caravan_player_battle"]
            self.assertEqual(len(reports),1)
            rows=ledger.current_rows(game.world)
            game.close()
            game=MultiplayerGame(db,require_invites=False,dev_fast_forward=True)
            self.assertEqual(ledger.current_rows(game.world),rows)
            self.assertEqual([e.data for e in game.world.events if e.kind=="caravan_player_battle"],reports)
            self.assertIsNone(game.snapshot(aid)["world_map"]["raid"])
            game.close()

    def test_group_round_checkpoint_and_journal_waiting_state(self):
        with TemporaryDirectory() as tmp:
            db=Path(tmp)/"party.sqlite"
            opts=dict(require_invites=False,dev_fast_forward=True)
            game=MultiplayerGame(db,**opts)
            try:
                aid=game.register("raider_a","secure passphrase 123","Raid A")
                bid=game.register("raider_b","secure passphrase 123","Raid B")
                for i in range(12):
                    c=next((c for c in game.world.caravans.visible(game.world.actors[aid]) if c["raid"]),None)
                    if c: break
                    game.advance(aid,10,f"wait-{i}")
                self.assertIsNotNone(c)
                game.action(aid,"raid_caravan",{"caravan_id":c["id"]},"commit-a")
                game.action(bid,"raid_caravan",{"caravan_id":c["id"]},"commit-b")
                game.advance(aid,c["raid"]["meet_minutes"],"battle")
                target=game.snapshot(aid)["duel"]["targets"][0]["id"]
                game.action(aid,"caravan_raid_turn",{"target_id":target,"move":"guard","node_id":""},"guard")
                waiting=game.snapshot(aid)["duel"]
                self.assertTrue(waiting["waiting_for_party"])
                self.assertEqual(len(waiting["strikes"]),1)
                game.create_checkpoint()
            finally:
                game.close()
            game=MultiplayerGame(db,**opts)
            try:
                self.assertEqual(game.snapshot(aid)["duel"],waiting)
                game.action(bid,"caravan_raid_turn",{"target_id":target,"move":"guard","node_id":""},"guard-b")
                report=game.snapshot(aid)
                result=report["duel"] or report["last_duel"]
                self.assertEqual(len([s for s in result["strikes"] if s["attacker"] in (aid,bid)]),2)
                self.assertEqual(len({s["attacker"] for s in result["strikes"][2:]}),len(result["strikes"][2:]))
                game.db.execute("DELETE FROM world_checkpoints")
            finally:
                game.close()
            game=MultiplayerGame(db,**opts)
            try:
                report=game.snapshot(aid)
                self.assertEqual(report["duel"] or report["last_duel"],result)
            finally:
                game.close()

    def test_offline_live_clock_expires_raid_at_three_minutes_and_replays(self):
        with TemporaryDirectory() as tmp:
            db=Path(tmp)/"live-raid.sqlite"
            start=2_000_000_000
            opts=dict(require_invites=False,dev_fast_forward=True,dev_travel_seconds=True,dev_live_caravans=True)
            with patch("medieval_world_sim.web.multiplayer.time.time",return_value=start):
                game=MultiplayerGame(db,**opts)
                aid=game.register("raider","secure passphrase 123","Raid Test")
                for i in range(12):
                    c=next((c for c in game.world.caravans.visible(game.world.actors[aid]) if c["raid"]),None)
                    if c: break
                    game.advance(aid,10,f"wait-{i}")
                self.assertIsNotNone(c)
                game.action(aid,"raid_caravan",{"caravan_id":c["id"]},"commit")
                game.advance(aid,c["raid"]["meet_minutes"],"battle")
                battle=game.world.caravans.battle_for(aid)
                self.assertEqual(battle["deadline_at"],(start+180)*1000)
                minute=game.world.minute
            with patch("medieval_world_sim.web.multiplayer.time.time",return_value=start+185):
                snapshot=game.snapshot(aid)
                self.assertEqual(snapshot["last_duel"]["outcome"],"draw")
                self.assertEqual(snapshot["last_duel"]["draw_reason"],"timeout")
                self.assertEqual(snapshot["minute"],minute+185)
                delay=game.world.state.caravan_delays.get(c["id"])
                if delay:
                    self.assertEqual(delay[1]-delay[0],180)
                notice=next(n for n in snapshot["caravan_notices"] if n["kind"]=="caravan_player_battle")
                self.assertIn("Time expired",notice["notice_summary"])
                game.db.execute("DELETE FROM world_checkpoints")
                game.close()
                game=MultiplayerGame(db,**opts)
                self.assertEqual(game.snapshot(aid)["last_duel"]["draw_reason"],"timeout")
                game.close()

    def test_upgrade_keeps_existing_timed_raid_open(self):
        with TemporaryDirectory() as tmp:
            db=Path(tmp)/"old-timed.sqlite"
            game=MultiplayerGame(db,require_invites=False,dev_fast_forward=True)
            # Historical replay fixture must use the historical start map,
            # not the current tutorial's restricted starting exploration.
            with patch("medieval_world_sim.web.accounts.NEW_VILLAGE_STORY_ID", "fallen_star_v4"):
                aid=game.register("raider","secure passphrase 123","Raid Test")
            game.world.caravans.use_legacy_battle_rules(True)
            game.world.caravans.legacy_group_rounds = True
            for i in range(12):
                c=next((c for c in game.world.caravans.visible(game.world.actors[aid]) if c["raid"]),None)
                if c:
                    break
                game.advance(aid,10,f"wait-{i}")
            self.assertIsNotNone(c)
            game.action(aid,"raid_caravan",{"caravan_id":c["id"]},"commit")
            game.advance(aid,c["raid"]["meet_minutes"],"battle")
            self.assertIsNotNone(game.world.caravans.battle_for(aid)["deadline"])
            target=game.snapshot(aid)["duel"]["targets"][0]["id"]
            game.action(aid,"caravan_raid_turn",{"target_id":target,"move":"fists","node_id":""},"first-hit")
            before=game.world.caravans.battle_for(aid)["log"].copy()
            game.db.execute("DELETE FROM world_checkpoints")
            game.db.execute("DELETE FROM world_meta WHERE name='combat_rules_after'")
            game.db.execute("DELETE FROM world_meta WHERE name='caravan_group_rounds_after'")
            game.close()
            game=MultiplayerGame(db,require_invites=False,dev_fast_forward=True)
            self.assertIsNone(game.world.caravans.battle_for(aid)["deadline"])
            self.assertEqual(game.world.caravans.battle_for(aid)["log"],before)
            game.advance(aid,500,"wait")
            self.assertEqual(game.world.caravans.battle_for(aid)["log"],before)
            game.close()
            game=MultiplayerGame(db,require_invites=False,dev_fast_forward=True)
            self.assertEqual(game.world.caravans.battle_for(aid)["log"],before)
            game.close()

    def test_historical_automatic_battle_replays_without_new_interaction(self):
        with TemporaryDirectory() as tmp:
            db=Path(tmp)/"old-auto.sqlite"
            game=MultiplayerGame(db,require_invites=False,dev_fast_forward=True)
            aid=game.register("raider","secure passphrase 123","Raid Test")
            game.world.caravans.legacy_auto_raids=True
            for i in range(12):
                c=next((c for c in game.world.caravans.visible(game.world.actors[aid]) if c["raid"]),None)
                if c:
                    break
                game.advance(aid,10,f"wait-{i}")
            self.assertIsNotNone(c)
            game.action(aid,"raid_caravan",{"caravan_id":c["id"]},"commit")
            game.advance(aid,c["raid"]["meet_minutes"],"battle")
            reports=[e.data for e in game.world.events if e.kind=="caravan_player_battle"]
            self.assertEqual(len(reports),1)
            rows=ledger.current_rows(game.world)
            game.db.execute("DELETE FROM world_checkpoints")
            game.db.execute("DELETE FROM world_meta WHERE name='caravan_interactive_after'")
            game.close()
            game=MultiplayerGame(db,require_invites=False,dev_fast_forward=True)
            self.assertEqual(ledger.current_rows(game.world),rows)
            self.assertEqual([e.data for e in game.world.events if e.kind=="caravan_player_battle"],reports)
            self.assertFalse(game.world.caravans.legacy_auto_raids)
            self.assertFalse(game.world.state.caravan_battles)
            game.close()

    def test_upgrade_preserves_legacy_commitment_and_replays_free_settlement(self):
        with TemporaryDirectory() as tmp:
            db=Path(tmp)/"legacy-raid.sqlite"
            game=MultiplayerGame(db,require_invites=False,dev_fast_forward=True)
            with patch("medieval_world_sim.web.accounts.NEW_VILLAGE_STORY_ID", "fallen_star_v2"):
                aid=game.register("raider","secure passphrase 123","Raid Test")
            game.world.caravans.legacy_raid_stakes = True
            for i in range(12):
                c=next((c for c in game.world.caravans.visible(game.world.actors[aid]) if c["raid"]),None)
                if c:
                    break
                game.advance(aid,10,f"wait-{i}")
            self.assertIsNotNone(c)
            game.action(aid,"raid_caravan",{"caravan_id":c["id"]},"commit")
            self.assertGreater(game.world.state.caravan_raid_orders[aid].stake,0)
            rows=ledger.current_rows(game.world)
            game.db.execute("DELETE FROM world_checkpoints")
            game.db.execute("DELETE FROM world_meta WHERE name='caravan_free_raids_after'")
            game.close()
            game=MultiplayerGame(db,require_invites=False,dev_fast_forward=True)
            self.assertEqual(ledger.current_rows(game.world),rows)
            self.assertFalse(game.world.caravans.legacy_raid_stakes)
            game.advance(aid,c["raid"]["meet_minutes"],"battle")
            self.assertTrue(game.snapshot(aid)["duel"]["caravan"])
            game.advance(aid,500,"wait-for-turn")
            self.assertIsNotNone(game.snapshot(aid)["duel"])
            with patch("medieval_world_sim.web.multiplayer.secrets.randbits", return_value=1):
                game.action(aid,"flee_duel",{},"withdraw")
            reports=[e.data for e in game.world.events if e.kind=="caravan_player_battle"]
            rows=ledger.current_rows(game.world)
            game.db.execute("DELETE FROM world_checkpoints")
            game.close()
            game=MultiplayerGame(db,require_invites=False,dev_fast_forward=True)
            self.assertEqual(ledger.current_rows(game.world),rows)
            self.assertEqual([e.data for e in game.world.events if e.kind=="caravan_player_battle"],reports)
            self.assertFalse(game.world.state.caravan_raid_orders)
            game.close()


if __name__=="__main__":
    unittest.main()
