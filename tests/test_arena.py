"""Arena progression, real combat checkpoints, privacy, escrow and durable replay."""
from realm_fixtures import CapitalStartFixture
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


class ArenaTests(CapitalStartFixture, TestCase):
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
        with self.assertRaisesRegex(ActionError,"already entered"):
            w.start_gauntlet("hero")
        w.advance(1440-w.minute%1440)
        w.combat.command_time=123000
        w.start_gauntlet("hero")
        self.assertEqual(w.state.duels["hero"].deadline_at,213000)
        w.combat.resolve_clock(212999)
        self.assertIn("hero",w.state.duels)
        w.combat.resolve_clock(213000)
        self.assertEqual(w.state.gauntlet_results["hero"]["status"],"draw")
        self.assertEqual(w.state.gauntlet_results["hero"]["gold"],0)
        self.assertEqual(w.actors["hero"].gold,initial+5)
        w.assert_invariants()

    def test_races_gain_experience_and_fixed_attributes(self):
        from medieval_world_sim.systems.track import COURSES, CONDITIONS, race_condition
        w=self.w
        total=w.total_gold
        w.buy_racehorse("hero","moor_pony")
        with self.assertRaises(ActionError):
            w.train_horse("hero","moor_pony","speed",10)
        base = w.arena_system.view("hero")["horses"][0]["attributes"]
        race=w.arena_race("hero","moor_pony","longreach")
        self.assertEqual(race["furlongs"],12)
        self.assertEqual(race["oval_furlongs"],12)
        self.assertIn(race["condition"],CONDITIONS)
        self.assertEqual(race["condition"],race_condition(w,w.actors["hero"].city,"longreach"))
        self.assertEqual(len(race["standings"]),6)
        self.assertEqual([e["time_ms"] for e in race["standings"]],sorted(e["time_ms"] for e in race["standings"]))
        for e in race["standings"]:
            self.assertEqual(len(e["splits_ms"]),12)
            self.assertEqual(sum(e["splits_ms"]),e["time_ms"])
            self.assertTrue(18 <= 1.5*3600000/e["time_ms"] <= 42)
        self.assertEqual(race["standings"][race["placing"]-1]["id"],"player")
        self.assertEqual(w.total_gold,total)
        self.assertEqual(w.arena_system.view("hero")["horses"][0]["attributes"],base)
        self.assertEqual(w.state.horse_xp[("hero","moor_pony")],race["xp"])
        self.assertIn("Longreach race",_friendly_event(w.events[-1])["text"])
        with self.assertRaises(ActionError):
            w.arena_race("hero","moor_pony","meadowring")
        self.assertEqual([c["furlongs"] for c in COURSES.values()],[9,10,9.5,12])

    def test_scheduled_race_and_stable_sales(self):
        w=WorldEngine([Actor("hero","human",gold=240)],modern_combat=True)
        actor=w.actors["hero"]
        w.buy_racehorse("hero","moor_pony")
        w.buy_racehorse("hero","valley_runner")
        w.select_racehorse("hero","valley_runner")
        wallet, stamina, total=actor.gold, actor.stamina, w.total_gold
        w.combat.command_time=1000000
        receipt=w.start_race("hero")
        race=w.state.pending_races["hero"]
        self.assertEqual(receipt["start_at"],1060000)
        self.assertEqual(race["breed"],"valley_runner")
        from medieval_world_sim.systems.track import COURSES
        from math import ceil
        original=COURSES[race["course"]]
        self.assertEqual(race["furlongs"],2*original["furlongs"])
        self.assertEqual(race["oval_furlongs"],original["oval_furlongs"])
        for entry in race["standings"]:
            self.assertEqual(len(entry["splits_ms"]),2*ceil(original["furlongs"]))
            self.assertTrue(18 <= (race["furlongs"]/8)*3600000/entry["time_ms"] <= 42)
        self.assertEqual(actor.gold,wallet)
        self.assertEqual(actor.stamina,stamina)
        self.assertEqual(w.state.riding_xp.get("hero",0),0)
        pending=w.arena_system.view("hero")["pending_race"]
        self.assertNotIn("placing",pending)
        self.assertEqual([e["id"] for e in pending["standings"]],sorted(e["id"] for e in pending["standings"]))
        with self.assertRaises(ActionError): w.start_race("hero")
        with self.assertRaises(ActionError): w.sell_racehorse("hero","valley_runner")
        with self.assertRaises(ActionError): w.select_racehorse("hero","moor_pony")
        w.combat.resolve_clock(race["finish_at"]-1)
        self.assertIn("hero",w.state.pending_races)
        w.combat.resolve_clock(race["finish_at"])
        self.assertNotIn("hero",w.state.pending_races)
        self.assertEqual(w.state.race_results["hero"]["prize"],0)
        self.assertGreater(w.state.horse_xp[("hero","valley_runner")],0)
        self.assertEqual(w.actors["hero"].gold,wallet)
        self.assertEqual(w.total_gold,total)
        self.assertEqual(w.sell_racehorse("hero","valley_runner")["gold"],45)
        self.assertEqual(w.track_system.active_horse("hero"),"moor_pony")
        self.assertNotIn(("hero","valley_runner"),w.state.horse_xp)
        self.assertEqual(w.total_gold,total)
        w.assert_invariants()

    def test_old_scheduled_races_replay_after_long_distance_upgrade(self):
        from medieval_world_sim.systems.track import COURSES
        from medieval_world_sim.web.session import GameSession
        import json
        with TemporaryDirectory() as directory:
            path=Path(directory)/"old-race.json"
            game=GameSession(path)
            game.create("Old Racer")
            game.action("buy_racehorse",{"breed":"moor_pony"},"horse")
            game.world.track_system.legacy_scheduled_distance=True
            game.action("start_race",{},"old")
            old=game.world.state.pending_races["hero"]
            self.assertEqual(old["furlongs"],COURSES[old["course"]]["furlongs"])
            data=json.loads(path.read_text());data.pop("arena_long_races_after");path.write_text(json.dumps(data))
            restored=GameSession(path)
            self.assertEqual(restored.world.state.pending_races["hero"],old)
            with patch("medieval_world_sim.web.session.time.time",return_value=old["finish_at"]/1000+.01):
                self.assertEqual(restored.snapshot()["arena"]["last_result"]["furlongs"],old["furlongs"])
                restored.action("start_race",{},"new")
                new=restored.world.state.pending_races["hero"]
                self.assertEqual(new["furlongs"],2*COURSES[new["course"]]["furlongs"])
                self.assertEqual(GameSession(path).snapshot(),restored.snapshot())

    def test_multiplayer_archery_turns_privacy_draw_forfeit(self):
        w=WorldEngine([Actor("a","human"),Actor("b","human"),Actor("c","human")],modern_combat=True)
        total=w.total_gold
        before={p:(w.actors[p].gold,w.actors[p].stamina) for p in ("a","b")}
        match=w.create_archery_match("a")["match_id"]
        self.assertEqual(w.arena_system.multiplayer_archery_view("c",{"a":"Alice"})["waiting"],[{"id":match,"host":"Alice"}])
        with self.assertRaises(ActionError): w.create_archery_match("a")
        with self.assertRaises(ActionError): w.shoot_archery_match("a",match,0,20)
        w.join_archery_match("b",match)
        with self.assertRaises(ActionError): w.join_archery_match("c",match)
        with self.assertRaises(ActionError): w.shoot_archery_match("b",match,0,20)
        with self.assertRaises(ActionError): w.shoot_archery_match("c",match,0,20)
        self.assertIsNone(w.arena_system.multiplayer_archery_view("c")["match"])
        with patch.object(w.arena_system,"archery_shot",return_value={"distance":20,"points":3,"x":.2,"y":.4}):
            for turn in range(10):
                aid="b" if turn%2 else "a"
                with self.assertRaises(ActionError): w.shoot_archery_match(aid,match,turn+2,20)
                w.shoot_archery_match(aid,match,turn,20)
        result=w.arena_system.multiplayer_archery_view("a")["last"]
        self.assertEqual(result["scores"],{"a":15,"b":15})
        self.assertIsNone(result["winner"])
        self.assertEqual(result["reason"],"completed")
        self.assertEqual(w.arena_system.multiplayer_archery_view("b")["last"],result)
        self.assertIsNone(w.arena_system.multiplayer_archery_view("c")["last"])
        self.assertEqual(w.total_gold,total)
        self.assertEqual({p:(w.actors[p].gold,w.actors[p].stamina) for p in ("a","b")},before)
        another=w.create_archery_match("b")["match_id"]
        w.leave_archery_match("b",another)
        self.assertIsNone(w.arena_system.match_for("b"))
        another=w.create_archery_match("a")["match_id"]
        w.join_archery_match("b",another)
        w.leave_archery_match("a",another)
        result=w.arena_system.multiplayer_archery_view("b")["last"]
        self.assertEqual(result["winner"],"b")
        self.assertEqual(result["reason"],"forfeit")
        w.assert_invariants()

    def test_multiplayer_archery_restart_and_live_projection(self):
        with TemporaryDirectory() as directory:
            path=Path(directory)/"head-to-head.sqlite3"
            game=MultiplayerGame(path,require_invites=False,dev_fast_forward=True,npc_enabled=False)
            a=game.register("alice","secure test password","Alice")
            b=game.register("bob","secure test password","Bob")
            c=game.register("carol","secure test password","Carol")
            match=game.action(a,"create_archery_match",{},"create")["match_id"]
            self.assertEqual(game.snapshot(b)["arena"]["archery_multiplayer"]["waiting"],[{"id":match,"host":"Alice"}])
            game.action(b,"join_archery_match",{"match_id":match},"join")
            params={"match_id":match,"turn_number":0,"distance":40}
            shot=game.action(a,"shoot_archery_match",params,"shot")
            self.assertEqual(game.action(a,"shoot_archery_match",params,"shot"),shot)
            before=game.snapshot(b)["arena"]["archery_multiplayer"]["match"]
            self.assertEqual(before["turn_number"],1)
            self.assertEqual(before["names"],{a:"Alice",b:"Bob"})
            self.assertIsNone(game.snapshot(c)["arena"]["archery_multiplayer"]["match"])
            game.create_checkpoint()
            game.close()
            game=MultiplayerGame(path,require_invites=False,dev_fast_forward=True,npc_enabled=False)
            try:
                self.assertEqual(game.snapshot(b)["arena"]["archery_multiplayer"]["match"],before)
                for turn in range(1,10):
                    game.action(b if turn%2 else a,"shoot_archery_match",{"match_id":match,"turn_number":turn,"distance":20},f"shot-{turn}")
                final=game.snapshot(a)["arena"]["archery_multiplayer"]["last"]
                scores=final["scores"]
                self.assertEqual(final["winner"],a if scores[a]>scores[b] else b if scores[b]>scores[a] else None)
                self.assertEqual(final,game.snapshot(b)["arena"]["archery_multiplayer"]["last"])
                self.assertIsNone(game.snapshot(c)["arena"]["archery_multiplayer"]["last"])
            finally:
                game.close()
            reopened=MultiplayerGame(path,require_invites=False,dev_fast_forward=True,npc_enabled=False)
            try:
                self.assertEqual(reopened.snapshot(a)["arena"]["archery_multiplayer"]["last"],final)
            finally:
                reopened.close()

    def test_archery_five_shots_and_personal_best(self):
        w=self.w
        actor=w.actors["hero"]
        total, wallet, stamina=w.total_gold, actor.gold, actor.stamina
        self.assertEqual(w.start_archery("hero"),{"arrows":5})
        with self.assertRaises(ActionError): w.start_archery("hero")
        with self.assertRaises(ActionError): w.shoot_archery("hero",100)
        for i,distance in enumerate((20,40,60,20,60)):
            shot=w.shoot_archery("hero",distance)
            self.assertEqual(shot["arrows_remaining"],4-i)
            self.assertTrue(0<=shot["points"]<=distance//20*5)
        record=w.arena_system.view("hero")["archery"]
        self.assertNotIn("active",record)
        self.assertEqual(record["best"],record["last"])
        self.assertEqual(record["last"]["score"],sum(s["points"] for s in record["last"]["shots"]))
        with self.assertRaises(ActionError): w.shoot_archery("hero",20)
        self.assertEqual(w.total_gold,total)
        self.assertEqual(w.actors["hero"].gold,wallet)
        self.assertEqual(w.actors["hero"].stamina,stamina)
        w.assert_invariants()

    def test_archery_multiplayer_journal_and_privacy(self):
        with TemporaryDirectory() as directory:
            path=Path(directory)/"archery.sqlite3"
            game=MultiplayerGame(path, require_invites=False, dev_fast_forward=True)
            aid=game.register("archer","secure test password","Archer")
            peer=game.register("peer","secure test password","Peer")
            game.action(aid,"start_archery",{},"enter")
            for i in range(5):
                params={"distance":(20,40,60)[i%3]}
                result=game.action(aid,"shoot_archery",params,f"shot-{i}")
                self.assertEqual(game.action(aid,"shoot_archery",params,f"shot-{i}"),result)
            before=game.snapshot(aid)["arena"]["archery"]
            self.assertEqual(game.snapshot(peer)["arena"]["archery"],{})
            game.create_checkpoint()
            game.close()
            reopened=MultiplayerGame(path, require_invites=False, dev_fast_forward=True)
            try:
                self.assertEqual(reopened.snapshot(aid)["arena"]["archery"],before)
                self.assertEqual(reopened.snapshot(peer)["arena"]["archery"],{})
            finally:
                reopened.close()

    def test_gauntlet_records_time_and_best(self):
        w=self.w
        w.combat.command_time=1_000_000
        w.start_gauntlet("hero")
        self.win()
        w.combat.command_time=1_034_500
        first=w.claim_gauntlet("hero")
        self.assertEqual(first["elapsed_ms"],34500)
        self.assertTrue(first["date"].endswith("+00:00"))
        w.advance(1440)
        w.combat.command_time=2_000_000
        w.start_gauntlet("hero")
        self.win()
        w.combat.command_time=2_050_000
        second=w.claim_gauntlet("hero")
        g=w.arena_system.view("hero")["gauntlet"]
        self.assertEqual(g["last_result"],second)
        self.assertEqual(g["best_result"],first)

    def test_legacy_racing_and_jobs_journal_upgrade(self):
        from medieval_world_sim.web.session import GameSession
        with TemporaryDirectory() as directory:
            path=Path(directory)/"old.json"
            game=GameSession(path)
            game.create("Old Racer")
            game.world.track_system.legacy_rules=True
            game.world.city_contracts.legacy_rules=True
            for i,(action,params) in enumerate([
                ("buy_racehorse",{"breed":"moor_pony"}),
                ("train_horse",{"breed":"moor_pony","attribute":"speed","stamina":5}),
                ("arena_race",{"breed":"moor_pony","course":"circuit"}),
                ("start_city_contract",{"contract_id":"labor_shift"}),
            ]):
                game._record({"kind":"action","name":action,"params":params,"id":str(i)})
            game._racing_v2_after=len(game.records)
            game._save()
            old_result=game.world.state.race_results["hero"]
            restored=GameSession(path)
            self.assertEqual(restored.world.state.race_results["hero"],old_result)
            self.assertEqual(restored.snapshot()["arena"]["horses"][0]["attributes"]["speed"],46)
            self.assertEqual(restored.snapshot()["contracts"],[])
            with self.assertRaises(ActionError):
                restored.action("train_horse",{"breed":"moor_pony","attribute":"speed","stamina":5},"train")
            with self.assertRaises(ActionError):
                restored.action("start_city_contract",{"contract_id":"labor_shift"},"old-job")
            restored.advance(180)
            self.assertIsNone(restored.snapshot()["active_contract"])
            restored.action("start_race",{},"new-race")
            self.assertEqual(GameSession(path).snapshot(),restored.snapshot())

    def test_racing_pace_experience_going_and_distance(self):
        from medieval_world_sim.systems.track import pace_splits, COURSES, BREED_ATTRIBUTES
        pony=BREED_ATTRIBUTES["moor_pony"]
        elite=BREED_ATTRIBUTES["royal_courser"]
        def time(stats,course="meadowring",condition="Fast",xp=0):
            return sum(pace_splits(stats,COURSES[course],condition,xp,xp,0,b"test",None,0))
        self.assertTrue(25 < 1.125*3600000/time(pony) < 30)
        self.assertTrue(36 < 1.125*3600000/time(elite,xp=200) < 39)
        self.assertLess(time(pony,xp=100),time(pony))
        self.assertGreater(time(pony,condition="Muddy"),time(pony))
        self.assertLess(time(pony,condition="Muddy")/time(pony),time(elite,condition="Muddy")/time(elite))
        self.assertLess(time(pony,"longreach")/time(elite,"longreach"),time(pony)/time(elite))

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
                with self.assertRaises(ActionError):
                    game.action(aid,"train_horse",{"breed":"moor_pony","attribute":"agility","stamina":5},"train")
                game.action(aid,"start_race",{},"race")
                finish=game.world.state.pending_races[aid]["finish_at"]
                game._tick_combat_clock(finish)
                self.assertIsNotNone(game.snapshot(aid)["arena"]["last_result"])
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
                self.assertEqual(restored["duel"],after["duel"])
                self.assertEqual(restored["last_duel"],after["last_duel"])
            finally:
                game.close()

    def test_midnight_entry_and_uninterrupted_timer(self):
        w=self.w
        # An entry just before midnight consumes that day's attempt even if the
        # fight ends on the following day.
        w.advance(1439)
        w.combat.command_time=100_000
        w.start_gauntlet("hero")
        self.assertEqual(w.arena_system.view("hero")["gauntlet"]["cooldown_remaining"],1)
        deadline=w.state.duels["hero"].deadline_at
        self.assertEqual(deadline,190_000)
        # Starting the first turn, or failing to escape, never rewinds the clock.
        w.combat.command_time=110_000
        with patch.object(w.combat,"duel_strike",return_value=(0,False)):
            w.duel_turn("hero","fists","")
            self.assertEqual(w.state.duels["hero"].deadline_at,deadline)
            w._flee_success=False
            w.combat.command_time=120_000
            w.flee_duel("hero")
            self.assertEqual(w.state.duels["hero"].deadline_at,deadline)
        self.win()
        w.advance(1)
        w.claim_gauntlet("hero")
        self.assertEqual(w.arena_system.view("hero")["gauntlet"]["cooldown_remaining"],0)
        w.start_gauntlet("hero")
        self.assertEqual(w.arena_system.view("hero")["gauntlet"]["cooldown_remaining"],1440)

    def test_untrained_unarmed_cannot_beat_recruit(self):
        # Actual combat rather than mocked hits: both balanced and strength-
        # heavy initial builds should be outclassed in the opening bout.
        from medieval_world_sim.content.combat_attributes import STARTING_STATS, ATTRIBUTES, set_attributes
        for seed in range(25):
            for stats in (STARTING_STATS, {k:95 if k=="strength" else 1 for k in ATTRIBUTES}):
                w=WorldEngine([Actor("hero","human")],seed=seed,modern_combat=True)
                set_attributes(w.actors["hero"],stats)
                w.start_gauntlet("hero")
                while "hero" in w.state.duels:
                    result=w.duel_turn("hero","fists","")
                self.assertNotEqual(result["outcome"],"won",(seed,stats))
        self.assertTrue(all(a.value<b.value and a.hp<b.hp and a.attack<b.attack
                            for a,b in zip(GLADIATORS,GLADIATORS[1:])))

    def test_legacy_arena_replay_preserves_saved_fights(self):
        from medieval_world_sim.content.combat_attributes import STARTING_STATS
        with TemporaryDirectory() as directory:
            path=Path(directory)/"realm.sqlite3"
            game=MultiplayerGame(path,require_invites=False,dev_fast_forward=True)
            try:
                aid=game.register("legacy","secure test password","Legacy")
                game.action(aid,"allocate_combat_stats",{"stats":STARTING_STATS},"allocate")
                game.world.arena_system.legacy_rules=True
                game.action(aid,"start_gauntlet",{},"old-start")
                old_enemy=game.world.state.duels[aid].defender_id
                self.assertEqual(game.world.actors[old_enemy].max_hp,12)
                game.action(aid,"duel_turn",{"move":"fists","node_id":""},"old-turn")
                old_report=game.snapshot(aid)["duel"]
                game.db.execute("DELETE FROM world_meta WHERE name='arena_daily_after'")
            finally:
                game.close()
            game=MultiplayerGame(path,require_invites=False,dev_fast_forward=True)
            try:
                self.assertEqual(game.snapshot(aid)["duel"],old_report)
                self.assertFalse(game.world.arena_system.legacy_rules)
                self.assertEqual(game.world.actors[old_enemy].max_hp,12)
                self.assertGreater(game.snapshot(aid)["arena"]["gauntlet"]["cooldown_remaining"],0)
                game.create_checkpoint()
            finally:
                game.close()

    def test_highly_trained_fighter_can_complete_real_gauntlet(self):
        from medieval_world_sim.content.combat_attributes import ATTRIBUTES, set_attributes
        from medieval_world_sim.systems.magic import grow_mana_capacity
        w=WorldEngine([Actor("hero","human")],seed=0,modern_combat=True)
        a=w.actors["hero"]
        set_attributes(a,dict.fromkeys(ATTRIBUTES,25000))
        a.level=50
        a.hp=a.max_hp=24+4*49
        grow_mana_capacity(a)
        dagger=w._mint_gear(a,"dagger",100,"crafted")
        w.equip(a.id,dagger.id)
        a.stamina = 0
        w.start_gauntlet(a.id)
        for stage in range(10):
            while a.id in w.state.duels:
                self.assertEqual(a.stamina,0)
                result=w.duel_turn(a.id,"dagger","")
                self.assertEqual(a.stamina,0)
            self.assertEqual(result["outcome"],"won")
            if stage<9:
                w.continue_gauntlet(a.id)
        self.assertTrue(w.merit_system.earned(a.id,"run_the_gauntlet"))
        self.assertEqual(w.state.gauntlet_results[a.id]["gold"],GAUNTLET_PURSE)
