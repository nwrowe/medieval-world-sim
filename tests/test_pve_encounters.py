"""Site encounters, contract escrow, private combats, and checkpoint replay."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from medieval_world_sim.core.engine import WorldEngine
from medieval_world_sim.core.entities import Actor
from medieval_world_sim.core.exploration import reveal, map_projection
from medieval_world_sim.content.encounters import profile
from medieval_world_sim.content.combat_attributes import STARTING_STATS
from medieval_world_sim.errors import ActionError
from medieval_world_sim.web.multiplayer import MultiplayerGame
from medieval_world_sim.web.ledger import current_rows
from medieval_world_sim.web.chronicle import _friendly_event
from medieval_world_sim.web.projection import last_duel_projection, activity_projection
from medieval_world_sim.systems.merits import pve_progress
from medieval_world_sim.core.events import event_payload
from realm_fixtures import chart_multiplayer, charted_world, CapitalStartFixture


class EncounterTests(CapitalStartFixture, TestCase):
    def setUp(self):
        self.w = WorldEngine([Actor("hero", "human"), Actor("peer", "human")], modern_combat=True)
        self.a = self.w.actors["hero"]
        self.b = self.w.encounters.view("hero")["offers"][0]

    def arrive(self, actor, offer):
        actor.wilderness_hex = (offer["x"], offer["y"])
        reveal(self.w, actor, actor.wilderness_hex)

    def test_local_contract_and_victory_escrow(self):
        w, a, b = self.w, self.a, self.b
        total, initial, treasury = w.total_gold, a.gold, w.cities[a.city].gold
        w.accept_bounty(a.id, b["site_id"])
        self.assertEqual(w.cities[a.city].gold, treasury-b["reward"])
        accepted = w.events[-1]
        self.assertEqual(accepted.data["city"], a.city)
        self.assertIn("Bounty accepted in Crownreach", _friendly_event(accepted)["text"])
        self.assertNotIn("city", event_payload("bounty_accepted", (a.id, b["site_id"], b["name"], b["reward"])))
        self.assertEqual(w.total_gold, total)
        self.assertIn(("escrow", "bounty:"+b["site_id"], a.id, "gold", "gold", b["reward"]), current_rows(w))
        with self.assertRaises(ActionError):
            w.accept_bounty(a.id, b["site_id"])
        with self.assertRaises(ActionError):
            w.start_encounter(a.id, b["site_id"])
        a = w.actors[a.id]  # failed atomic actions restore actor objects
        self.arrive(a, b)
        self.assertEqual(w.wilderness.view(a.id)["location_name"], b["name"])
        before_hp, before_stamina = a.hp, a.stamina
        enemy_id = w.start_encounter(a.id, b["site_id"])["opponent_id"]
        self.assertEqual((a.hp, a.stamina), (before_hp, before_stamina))
        self.assertIsNone(w.state.duels[a.id].deadline_at)
        w.actors[enemy_id].hp = 1
        with patch.object(w.combat, "_duel_rolls", return_value=(99,99,100)):
            result = w.duel_turn(a.id, "fists", "")
        self.assertEqual(result["outcome"], "won")
        self.assertEqual(result["gold"], b["reward"])
        projected = last_duel_projection(w, a.id, {"hero": "Hero"})
        self.assertEqual(projected["xp_awarded"], a.combat_xp)
        self.assertEqual(projected["resolution_id"], next(e.event_id for e in w.events if e.kind == "duel_finished"))
        self.assertEqual(a.gold, initial+b["reward"])
        self.assertEqual(a.hp, before_hp)
        self.assertEqual(a.stamina, before_stamina-20)
        self.assertNotIn(enemy_id, w.actors)
        self.assertNotIn(a.id, w.state.bounties)
        self.assertEqual(w.total_gold, total)
        self.assertNotIn("encounter", w.wilderness.view(a.id)["sites"][0])
        a.wilderness_hex = None
        self.assertNotIn(b["site_id"], [offer["site_id"] for offer in w.encounters.view(a.id)["offers"]])
        with self.assertRaisesRegex(ActionError, "not available"):
            w.accept_bounty(a.id, b["site_id"])
        self.assertIn(b["site_id"], [offer["site_id"] for offer in w.encounters.view("peer")["offers"]])
        self.assertEqual(w.encounters.cooldown(a.id, b["site_id"]), 60)
        self.assertEqual(pve_progress(w, a.id), {"victories": 1, "bounties": 1, "sites": 1, "tier": {b["tier"]}})
        self.assertEqual(w.claim_merit(a.id, "pve_victories_1")["awarded"], 1)
        self.assertEqual(w.claim_merit(a.id, "pve_bounties_1")["awarded"], 1)
        with self.assertRaises(ActionError):
            w.claim_merit(a.id, "pve_victories_1")
        with self.assertRaises(ActionError):
            w.start_encounter(a.id, b["site_id"])
        w.assert_invariants()

    def test_refund_and_expiry(self):
        w,a,b = self.w,self.a,self.b
        treasury = w.cities[a.city].gold
        w.accept_bounty(a.id,b["site_id"])
        w.cancel_bounty(a.id)
        self.assertEqual(w.cities[a.city].gold,treasury)
        w.accept_bounty(a.id,b["site_id"])
        w.advance(1440)
        self.assertNotIn(a.id,w.state.bounties)
        self.assertTrue(any(e.kind=="bounty_expired" for e in w.events))
        w.assert_invariants()

    def test_private_instances_and_flee(self):
        w,a,b = self.w,self.a,self.b
        peer = w.actors["peer"]
        w.accept_bounty(a.id,b["site_id"])
        self.arrive(a,b); self.arrive(peer,b)
        self.assertEqual(w.wilderness.view(a.id)["sites"][0]["encounter"]["enemy"], b["enemy"])
        self.assertNotIn("encounter", w.wilderness.view(peer.id)["sites"][0])
        with self.assertRaisesRegex(ActionError, "active bounty"):
            w.start_encounter(peer.id,b["site_id"])
        a, peer = w.actors[a.id], w.actors[peer.id]
        peer.wilderness_hex = None
        w.accept_bounty(peer.id,b["site_id"])
        self.arrive(peer,b)
        ea = w.start_encounter(a.id,b["site_id"])["opponent_id"]
        ep = w.start_encounter(peer.id,b["site_id"])["opponent_id"]
        self.assertNotEqual(ea,ep)
        w._flee_success = True
        self.assertEqual(w.flee_duel(a.id)["outcome"],"fled")
        self.assertEqual(last_duel_projection(w, a.id, {"hero":"Hero"})["resolution_id"], next(e.event_id for e in w.events if e.kind=="duel_fled"))
        self.assertNotIn(ea,w.actors)
        self.assertIn(ep,w.actors)
        self.assertEqual(w.encounters.cooldown(peer.id,b["site_id"]),0)
        w.assert_invariants()

    def test_geography_and_mage_counter(self):
        w = self.w
        sites = [(s,profile(w,s)) for s in w.geography.sites if profile(w,s)]
        self.assertTrue(all(p.tier >= 3 for s,p in sites if s.x >= 46))
        self.assertTrue(any(p.tier==1 for s,p in sites if 12<=s.x<=24))
        site,spec = next((s,p) for s,p in sites if p.archetype=="mage" and p.tier==2)
        with patch.object(w.encounters,"offers",return_value=[site]):
            w.accept_bounty(self.a.id,site.id)
        self.arrive(self.a,{"x":site.x,"y":site.y})
        tile = next(t for t in map_projection(w,self.a)["tiles"] if t["i"]==site.y*w.geography.width+site.x)
        self.assertIn({"name":spec.name,"kind":site.kind,"tier":spec.tier},tile["sites"])
        foe = w.actors[w.start_encounter(self.a.id,site.id)["opponent_id"]]
        mana = foe.magic.mana
        with patch.object(w.combat,"_duel_rolls",return_value=(99,99,100)):
            result = w.duel_turn(self.a.id,"guard","")
        self.assertIn("Arcane Bolt",result["message"])
        self.assertEqual(foe.magic.mana,mana-3)

    def test_multiplayer_checkpoint_private_battle(self):
        with TemporaryDirectory() as directory:
            path=Path(directory)/"realm.sqlite3"
            game=MultiplayerGame(path,require_invites=False,dev_fast_forward=True)
            try:
                aid=game.register("tester","secure test password","Tester")
                peer=game.register("peer","secure test password","Peer")
                game.action(aid,"allocate_combat_stats",{"stats":STARTING_STATS},"allocate")
                chart_multiplayer(game,aid)
                b=game.snapshot(aid)["bounties"]["offers"][0]
                game.action(aid,"accept_bounty",{"site_id":b["site_id"]},"accept")
                game.action(aid,"explore_hex",{"x":b["x"],"y":b["y"]},"travel")
                actor=game.world.actors[aid]
                game.advance(aid,actor.arrival_minute-game.world.minute,"arrive")
                game.action(aid,"start_encounter",{"site_id":b["site_id"]},"encounter")
                self.assertEqual(game.snapshot(aid)["duel"]["opponent_name"],b["enemy"])
                self.assertIsNone(game.snapshot(peer)["duel"])
                self.assertFalse(any(u["id"].startswith("pve:") for u in game.snapshot(peer)["users"]))
                game.create_checkpoint()
            finally:
                game.close()
            game=MultiplayerGame(path,require_invites=False,dev_fast_forward=True)
            try:
                self.assertEqual(game.snapshot(aid)["duel"]["round"],0)
                self.assertEqual(game.snapshot(aid)["bounties"]["active"]["site_id"],b["site_id"])
                game.action(aid,"duel_turn",{"move":"fists","node_id":""},"turn")
            finally:
                game.close()

    def test_pve_renown_distinct_sites_and_historical_tiers(self):
        w = self.w
        site, spec = next((s, profile(w, s)) for s in w.geography.sites
                          if profile(w, s) and profile(w, s).tier == 2)
        self.assertEqual(len([f for f in w.merit_system.view("hero")["achievements"] if f.get("category") == "PvE"]), 16)
        w._emit("encounter_finished", "hero", site.id, spec.name, "won", 0)
        w._emit("encounter_finished", "hero", site.id, spec.name, "won", 0, 2)
        w._emit("encounter_finished", "hero", site.id, spec.name, "lost", 0, 4)
        w._emit("encounter_finished", "peer", site.id, spec.name, "won", 0, 4)
        w._emit("bounty_accepted", "hero", site.id, spec.name, 8)
        self.assertEqual(pve_progress(w, "hero"), {"victories": 2, "bounties": 0, "sites": 1, "tier": {2}})
        self.assertTrue(w.merit_system.earned("hero", "pve_tier_2"))
        self.assertFalse(w.merit_system.earned("hero", "pve_tier_4"))
        self.assertFalse(w.merit_system.earned("hero", "pve_sites_5"))
        self.assertFalse(w.merit_system.earned("hero", "pve_bounties_1"))

    def test_city_gate_arrivals_are_private_and_actual(self):
        w = charted_world([Actor("hero", "human"), Actor("peer", "human")], modern_combat=True)
        from medieval_world_sim.worldgen.hexgrid import hex_distance
        start = w.geography_settlements[w.actors["hero"].city]
        town = min((s for s in w.geography.settlements if s.id != start.id),
                   key=lambda s: hex_distance((start.x,start.y),(s.x,s.y)))
        def arrivals(actor):
            events, _, _ = activity_projection(w, actor, actor, {}, {}, {}, True)
            return [e for e in events if e.get("arrival_city")]
        w.explore_hex("hero", town.x, town.y)
        self.assertEqual(arrivals("hero"), [])
        w.advance(w.actors["hero"].arrival_minute-w.minute)
        notice = arrivals("hero")[0]
        self.assertIn(notice["kind"], ("arrived", "hex_arrived"))
        self.assertEqual(notice["arrival_city"], town.id)
        self.assertEqual(notice["arrival_city_name"], town.name)
        self.assertEqual(arrivals("peer"), [])
        w.start_travel("hero", start.id)
        w.advance(w.actors["hero"].arrival_minute-w.minute)
        self.assertEqual(arrivals("hero")[0]["arrival_city"], start.id)
        self.assertEqual(arrivals("hero")[0]["kind"], "arrived")
        # The next wilderness visit must not be tagged as reaching a city.
        site = next(s for s in w.geography.sites if profile(w, s) and (s.x,s.y) not in
                    {(t.x,t.y) for t in w.geography.settlements})
        w.explore_hex("hero", site.x, site.y)
        w.advance(w.actors["hero"].arrival_minute-w.minute)
        events, _, _ = activity_projection(w, "hero", "Hero", {}, {}, {}, True)
        latest = next(e for e in events if e["kind"] == "hex_arrived")
        self.assertNotIn("arrival_city", latest)
