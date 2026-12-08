"""Arena progression, real combat checkpoints, privacy, escrow and durable replay."""
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from medieval_world_sim.core.engine import WorldEngine
from medieval_world_sim.core.entities import Actor
from medieval_world_sim.errors import ActionError
from medieval_world_sim.systems.arena import GLADIATORS, GAUNTLET_PURSE
from medieval_world_sim.web.ledger import current_rows
from medieval_world_sim.web.multiplayer import MultiplayerGame
from medieval_world_sim.web.projection import last_duel_projection
from medieval_world_sim.web.chronicle import _friendly_event


class ArenaTests(TestCase):
    def setUp(self):
        self.w = WorldEngine([Actor("hero","human"),Actor("peer","human")], modern_combat=True)

    def win(self):
        w = self.w
        w.actors[w.state.duels["hero"].defender_id].hp = 1
        with patch.object(w.combat,"_duel_rolls",return_value=(99,99,100)):
            return w.duel_turn("hero","fists","")

    def test_all_ten_bouts_purse_and_renown(self):
        w = self.w
        initial = w.actors["hero"].gold
        total = w.total_gold
        start = w.start_gauntlet("hero")
        self.assertEqual(start["stage"],1)
        self.assertEqual(w.state.duels["hero"].round,0)
        self.assertEqual(w.actors["hero"].hp,24)
        self.assertEqual(w.total_gold,total)
        self.assertTrue(any(row[-1]==GAUNTLET_PURSE and row[0]=="escrow" for row in current_rows(w)))
        self.assertFalse(w.merit_system.earned("hero","run_the_gauntlet"))
        for stage, spec in enumerate(GLADIATORS,1):
            enemy = w.actors[w.state.duels["hero"].defender_id]
            self.assertEqual(enemy.max_hp,spec.hp)
            self.assertEqual(enemy.strength, spec.value if spec.archetype!="mage" else spec.value//2)
            result = self.win()
            self.assertEqual(result["gauntlet"]["cleared"],stage)
            self.assertEqual(w.total_gold,total)
            self.assertNotIn(enemy.id,w.actors)
            self.assertEqual(last_duel_projection(w,"hero",{"hero":"Hero"})["opponent_name"],spec.enemy)
            if stage<10:
                a = w.actors["hero"]
                resources = (a.hp,a.stamina,a.magic.mana)
                w.advance(1)
                self.assertEqual((a.hp,a.stamina,a.magic.mana),resources)
                self.assertEqual(w.continue_gauntlet("hero")["stage"],stage+1)
        self.assertEqual(w.actors["hero"].gold,initial+GAUNTLET_PURSE)
        self.assertTrue(w.merit_system.earned("hero","run_the_gauntlet"))
        self.assertTrue(w.merit_system.earned("hero","gauntlet_contender"))
        self.assertNotIn("hero",w.state.gauntlets)
        self.assertEqual(w.arena_system.view("hero")["gauntlet"]["last_result"]["status"],"completed")
        with self.assertRaises(ActionError):
            w.start_gauntlet("hero")

    def test_checkpoint_claim_and_timeout(self):
        w=self.w
        initial=w.actors["hero"].gold
        w.start_gauntlet("hero")
        self.win()
        with self.assertRaises(ActionError):
            w.execute("hero","buy_racehorse",{"breed":"moor_pony"},"locked")
        with self.assertRaises(ActionError):
            w.start_duel("peer","hero")
        w.advance(30)
        self.assertEqual(w.actors["hero"].gold,initial+5)
        self.assertEqual(w.state.gauntlet_results["hero"]["status"],"claimed")
        w.advance(60)
        w.combat.command_time=123000
        w.start_gauntlet("hero")
        w.combat.resolve_clock(423000)
        self.assertEqual(w.state.gauntlet_results["hero"]["status"],"draw")
        self.assertEqual(w.state.gauntlet_results["hero"]["gold"],0)
        self.assertEqual(w.actors["hero"].gold,initial+5)
        w.assert_invariants()

    def test_races_train_and_persist(self):
        w=self.w
        total=w.total_gold
        w.buy_racehorse("hero","moor_pony")
        t=w.train_horse("hero","moor_pony","speed",10)
        self.assertEqual(t["gain"],2)
        with self.assertRaises(ActionError):
            w.train_horse("hero","moor_pony","endurance",85)
        race=w.arena_race("hero","moor_pony","endurance")
        self.assertEqual(len(race["standings"]),6)
        self.assertEqual([e["time_ms"] for e in race["standings"]],sorted(e["time_ms"] for e in race["standings"]))
        for e in race["standings"]:
            self.assertEqual(len(e["splits_ms"]),3)
            self.assertEqual(sum(e["splits_ms"]),e["time_ms"])
        self.assertEqual(race["standings"][race["placing"]-1]["id"],"player")
        self.assertEqual(w.total_gold,total)
        self.assertEqual(w.arena_system.view("hero")["horses"][0]["attributes"]["speed"],48)
        self.assertTrue(w.merit_system.earned("hero","horse_trainer"))
        self.assertIn("Endurance race",_friendly_event(w.events[-1])["text"])
        with self.assertRaises(ActionError):
            w.arena_race("hero","moor_pony","sprint")

    def test_private_target_and_forfeit(self):
        w=self.w
        initial=w.actors["hero"].gold
        enemy=w.start_gauntlet("hero")["opponent_id"]
        with self.assertRaises(ActionError):
            w.start_duel("peer",enemy)
        self.win()
        w.continue_gauntlet("hero")
        w.duel_system.draw(w.state.duels["hero"],"round_limit")
        self.assertEqual(w.state.gauntlet_results["hero"]["cleared"],1)
        self.assertEqual(w.actors["hero"].gold,initial)
        w.assert_invariants()

    def test_multiplayer_checkpoint_and_journal_replay(self):
        from medieval_world_sim.content.combat_attributes import STARTING_STATS
        with TemporaryDirectory() as directory:
            path = Path(directory)/"realm.sqlite3"
            game = MultiplayerGame(path,require_invites=False,dev_fast_forward=True)
            try:
                aid = game.register("racer","secure test password","Racer")
                peer = game.register("other","secure test password","Other")
                game.action(aid,"allocate_combat_stats",{"stats":STARTING_STATS},"allocate")
                game.action(aid,"buy_racehorse",{"breed":"moor_pony"},"buy")
                game.action(aid,"train_horse",{"breed":"moor_pony","attribute":"agility","stamina":5},"train")
                result = game.action(aid,"arena_race",{"breed":"moor_pony","course":"circuit"},"race")
                game.action(aid,"start_gauntlet",{},"start")
                snap = game.snapshot(aid)
                self.assertEqual(snap["duel"]["stage"],1)
                self.assertTrue(snap["duel"]["arena"])
                self.assertFalse(any(u["id"].startswith("arena:") for u in game.snapshot(peer)["users"]))
                self.assertIsNone(game.snapshot(peer)["arena"]["gauntlet"]["active"])
                game.create_checkpoint()
                game.action(aid,"duel_turn",{"move":"fists","node_id":""},"turn")
                after = game.snapshot(aid)
            finally:
                game.close()
            game=MultiplayerGame(path,require_invites=False,dev_fast_forward=True)
            try:
                restored = game.snapshot(aid)
                self.assertEqual(restored["arena"]["last_result"],after["arena"]["last_result"])
                self.assertEqual(restored["arena"]["horses"],after["arena"]["horses"])
                self.assertEqual(restored["duel"]["log"],after["duel"]["log"])
            finally:
                game.close()
