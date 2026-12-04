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

    def test_real_group_fight_and_conservation(self):
        w, c = self.setup_world()
        gold = w.total_gold
        w.escort_caravan("d", c["id"])
        w.raid_caravan("a", c["id"])
        w.raid_caravan("b", c["id"])
        orders = w.state.caravan_raid_orders
        self.assertEqual(orders["a"].rendezvous, orders["b"].rendezvous)
        self.assertEqual(orders["a"].join_minute, orders["b"].join_minute)
        point, moment = orders["a"].rendezvous, orders["a"].join_minute
        self.assertEqual(w.actors["a"].gold, 100-c["raid"]["stake"])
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

    def test_cancel_refunds_stake_but_prevents_side_switch(self):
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

    def test_destroyed_convoy_shares_actual_treasury(self):
        w,c = self.setup_world()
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
            reports=[e.data for e in game.world.events if e.kind=="caravan_player_battle"]
            self.assertEqual(len(reports),1)
            rows=ledger.current_rows(game.world)
            game.close()
            game=MultiplayerGame(db,require_invites=False,dev_fast_forward=True)
            self.assertEqual(ledger.current_rows(game.world),rows)
            self.assertEqual([e.data for e in game.world.events if e.kind=="caravan_player_battle"],reports)
            self.assertIsNone(game.snapshot(aid)["world_map"]["raid"])
            game.close()


if __name__=="__main__":
    unittest.main()
