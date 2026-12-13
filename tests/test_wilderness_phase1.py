"""Terrain-grounded wilderness gathering, persistent site decisions and replay."""
from realm_fixtures import CapitalStartFixture
from pathlib import Path
import tempfile
import unittest

from medieval_world_sim.catalog import CAPITAL, GEOGRAPHY_FINGERPRINT
from medieval_world_sim.content.catalog import LEGACY_SUNKEN_CRYPT, PREVIOUS_GEOGRAPHY_FINGERPRINTS
import json
from medieval_world_sim.core.engine import WorldEngine
from medieval_world_sim.core.entities import Actor
from medieval_world_sim.core.exploration import reveal, map_projection
from medieval_world_sim.errors import ActionError
from medieval_world_sim.systems.wilderness import supply_cap
from medieval_world_sim.web.session import GameSession, PLAYER_ID
from medieval_world_sim.web.multiplayer import MultiplayerGame
from medieval_world_sim.web.checkpoint import _decode, _encode
from medieval_world_sim.worldgen.hexgrid import hex_distance


def suitable_site(world):
    # A generated site (not a fake combat map) has physically plausible goods.
    candidates = [
        s for s in world.geography.sites
        if s.kind != "village" and world.geography.tile(s.x, s.y).resources
    ]
    capital = world.geography_settlements[CAPITAL]
    return min(candidates, key=lambda s: (
        hex_distance((capital.x, capital.y), (s.x, s.y)), s.id))


def stage_site(world, actor_id, site):
    """A test-only arrival fixture; game API tests use real route commands."""
    actor = world.actors[actor_id]
    actor.wilderness_hex = (site.x, site.y)
    reveal(world, actor, actor.wilderness_hex)
    world.assert_invariants()


def walk_to_site(action, advance, world, actor_id, site):
    """Travel in visible hex segments, with the real engine and game clock."""
    for sequence in range(70):
        actor = world.actors[actor_id]
        if actor.wilderness_hex == (site.x, site.y):
            return
        start = actor.wilderness_hex
        if start is None:
            t = world.geography_settlements[actor.city]
            start = (t.x, t.y)
        costs, prior = world.travel.terrain_routes(actor, {(site.x, site.y)})
        target = (site.x, site.y)
        if target not in costs:
            raise AssertionError("Test site is unreachable from the city")
        path = [target]
        while path[-1] != start:
            path.append(prior[path[-1]])
        path.reverse()
        next_point = path[min(2, len(path) - 1)]
        action("explore_hex", {"x": next_point[0], "y": next_point[1]},
               f"wilderness-walk-{sequence}")
        remain = world.actors[actor_id].arrival_minute - world.minute
        advance(remain, f"wilderness-arrive-{sequence}")
    raise AssertionError("Could not walk to physically generated site")


class WildernessEngineTests(unittest.TestCase):
    def world(self):
        return WorldEngine([
            Actor("scout", "human", city=CAPITAL),
            Actor("rival", "human", city=CAPITAL),
        ], seed=37)

    def test_alderwick_is_a_village_not_a_dungeon(self):
        world = self.world()
        village = next(s for s in world.geography.sites if s.id == "site-035")
        self.assertEqual((village.name,village.kind,village.x,village.y),
                         ("Alderwick","village",18,22))
        stage_site(world,"scout",village)
        view = world.wilderness.view("scout")
        self.assertEqual(view["village"]["name"], "Alderwick")
        self.assertEqual(view["sites"], [])
        atlas = map_projection(world,world.actors["scout"])
        tile = next(t for t in atlas["tiles"] if t["i"] == 22 * world.geography.width + 18)
        self.assertIn({"name":"Alderwick","kind":"village"},tile["sites"])
        with self.assertRaises(ActionError):
            world.investigate_site("scout", village.id, "survey")
        stage_site(world,"scout",LEGACY_SUNKEN_CRYPT)
        with self.assertRaises(ActionError):
            world.investigate_site("scout", village.id, "survey")

    def test_site_is_generated_from_terrain_and_has_choices(self):
        world = self.world()
        site = suitable_site(world)
        tile = world.geography.tile(site.x, site.y)
        self.assertEqual(tile.biome, site.biome)
        self.assertTrue(tile.resources)
        stage_site(world, "scout", site)
        snap = world.wilderness.view("scout")
        self.assertEqual(snap["biome"], tile.biome)
        self.assertEqual(snap["geology"], tile.geology)
        self.assertEqual(snap["sites"][0]["id"], site.id)
        self.assertEqual(
            {c["id"] for c in snap["sites"][0]["choices"]},
            {"survey", "scavenge", "delve"})
        self.assertEqual(
            {c["stamina"] for c in snap["sites"][0]["choices"]},
            {2, 4, 7})

    def test_harvest_depletes_shared_stock_replenishes_and_costs_stamina(self):
        w = self.world()
        site = suitable_site(w)
        stage_site(w, "scout", site)
        stage_site(w, "rival", site)
        item = max(w.geography.tile(site.x, site.y).resources,
                   key=w.geography.tile(site.x, site.y).resources.get)
        cap = supply_cap(w.geography.tile(site.x, site.y).resources[item])
        self.assertGreaterEqual(cap, 2)
        initial = w.actors["scout"].stamina
        result = w.execute("scout", "wilderness_gather",
                           {"item": item, "quantity": 1}, "gather-1")
        self.assertEqual(result["quantity"], 1)
        self.assertEqual(w.actors["scout"].stamina, initial - 5)
        self.assertEqual(w.wilderness.view("rival")["resources"][
            next(i for i, r in enumerate(w.wilderness.view("rival")["resources"])
                 if r["item"] == item)]["available"], cap - 1)
        for i in range(cap - 1):
            w.execute("rival", "wilderness_gather",
                      {"item": item, "quantity": 1}, f"gather-rival-{i}")
        with self.assertRaisesRegex(ActionError, "exhausted"):
            w.execute("scout", "wilderness_gather",
                      {"item": item, "quantity": 1}, "gather-exhausted")
        w.advance(1440)
        self.assertGreater(w.wilderness._available(
            w.geography.tile(site.x, site.y), item), 0)
        w.assert_invariants()

    def test_site_success_chance_and_global_cooldown(self):
        w = self.world()
        site = suitable_site(w)
        stage_site(w, "scout", site)
        actor = w.actors["scout"]
        original = w.wilderness.view("scout")["sites"][0]["choices"][0]["chance"]
        actor.work.intelligence += 20
        improved = w.wilderness.view("scout")["sites"][0]["choices"][0]["chance"]
        self.assertGreaterEqual(improved, original)
        before = actor.stamina
        args = {"site_id": site.id, "approach": "survey"}
        result = w.execute("scout", "investigate_site", args, "site-attempt")
        self.assertEqual(before - actor.stamina, 2)
        self.assertEqual(result["chance"], improved)
        self.assertIn(result["success"], (True, False))
        self.assertEqual(w.wilderness.view("scout")["investigation_cooldown"], 30)
        self.assertNotIn("resolved", w.wilderness.view("scout")["sites"][0])
        self.assertEqual(w.execute("scout", "investigate_site", args,
                                   "site-attempt"), result)
        with self.assertRaisesRegex(ActionError, "cooldown"):
            w.execute("scout", "investigate_site",
                      {"site_id": site.id, "approach": "delve"}, "reroll")
        self.assertEqual(before - actor.stamina, 2)
        other = next(s for s in w.geography.sites if s.id != site.id and s.kind != "village")
        stage_site(w, "scout", other)
        with self.assertRaisesRegex(ActionError, "cooldown"):
            w.investigate_site("scout", other.id, "survey")
        stage_site(w, "rival", site)
        self.assertEqual(w.wilderness.cooldown("rival"), 0)
        w.investigate_site("rival", site.id, "survey")
        w.advance(29)
        self.assertEqual(w.wilderness.cooldown("scout"), 1)
        stage_site(w, "scout", site)
        w.advance(1)
        self.assertEqual(w.wilderness.cooldown("scout"), 0)
        w.investigate_site("scout", site.id, "survey")
        self.assertEqual(w.wilderness.cooldown("scout"), 30)
        w.assert_invariants()

    def test_remote_and_tampered_site_requests_do_not_change_resources(self):
        w = self.world()
        site = suitable_site(w)
        actor = w.actors["scout"]
        before = actor.stamina
        with self.assertRaises(ActionError):
            w.execute("scout", "investigate_site",
                      {"site_id": site.id, "approach": "delve"}, "remote")
        with self.assertRaises(ActionError):
            w.execute("scout", "wilderness_gather",
                      {"item": "steel", "quantity": 1}, "remote-resource")
        stage_site(w, "scout", site)
        bad = [
            ("investigate_site", {"site_id": [], "approach": "survey"}),
            ("investigate_site", {"site_id": site.id, "approach": "loot_everything"}),
            ("wilderness_gather", {"item": "steel", "quantity": 1}),
            ("wilderness_gather", {"item": 123, "quantity": 1}),
            ("wilderness_gather", {"item": "herbs", "quantity": True}),
            ("wilderness_gather", {"item": "herbs", "quantity": 100}),
            ("wilderness_gather", {"item": "herbs", "quantity": 2}),
        ]
        for i, (action, params) in enumerate(bad):
            with self.subTest(i=i), self.assertRaises(ActionError):
                w.execute("scout", action, params, f"invalid-{i}")
        self.assertEqual(actor.stamina, before)
        self.assertEqual(w.state.site_attempts, {})
        self.assertEqual(w.state.wilderness_stock, {})
        w.assert_invariants()

    def test_automatic_road_journeys_do_not_trigger_optional_encounters(self):
        w = self.world()
        actor = w.actors["scout"]
        actor.explored_hexes.update(range(len(w.geography.tiles)))
        actor.discovered_cities.update(w.cities)
        other = next(x for x in w.travel.available_destinations(w.actors["scout"])
                     if x != CAPITAL)
        start = w.actors["scout"].stamina
        minutes = w.start_travel("scout", other)
        w.advance(minutes)
        self.assertEqual(w.actors["scout"].city, other)
        self.assertEqual(w.actors["scout"].stamina, start)
        self.assertFalse(w.state.site_attempts)
        self.assertFalse(w.state.wilderness_stock)
        w.assert_invariants()

    def test_checkpoint_encode_decode_preserves_both_wilderness_ledgers(self):
        w = self.world()
        site = suitable_site(w)
        stage_site(w, "scout", site)
        item = next(iter(w.geography.tile(site.x, site.y).resources))
        w.execute("scout", "wilderness_gather", {"item": item, "quantity": 1}, "item")
        w.execute("scout", "investigate_site",
                  {"site_id": site.id, "approach": "survey"}, "site")
        clone = _decode(_encode(w.state))
        self.assertEqual(clone.wilderness_stock, w.state.wilderness_stock)
        self.assertEqual(clone.site_attempts, w.state.site_attempts)


class WildernessPersistenceTests(CapitalStartFixture, unittest.TestCase):
    def test_old_crypt_investigation_replays_after_village_relocation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "single.json"
            game = GameSession(path)
            game.create("Crypt Reader")
            site = LEGACY_SUNKEN_CRYPT
            walk_to_site(lambda a,p,r:game.action(a,p,r),
                         lambda m,r:game.advance(m),game.world,PLAYER_ID,site)
            # Simulate the old saved realm: only replay can use this former site.
            game.world.wilderness.replaying = True
            game.action("investigate_site",{"site_id":site.id,"approach":"survey"},"old-crypt")
            old = game.world.state.site_attempts.copy()
            saved = json.loads(path.read_text())
            saved["realm_fingerprint"] = PREVIOUS_GEOGRAPHY_FINGERPRINTS[0]
            path.write_text(json.dumps(saved))
            restored = GameSession(path)
            self.assertEqual(restored.world.state.site_attempts, old)
            self.assertFalse(restored.world.wilderness.replaying)
            self.assertEqual(restored.snapshot()["wilderness"]["sites"], [])
            restored.advance(1)
            self.assertEqual(json.loads(path.read_text())["realm_fingerprint"], GEOGRAPHY_FINGERPRINT)

    def test_multiplayer_legacy_geography_can_reopen(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "shared.sqlite3"
            game = MultiplayerGame(path,require_invites=False,dev_fast_forward=True,npc_enabled=False)
            actor = game.register("cryptreader","correct horse battery staple","Crypt Reader")
            game.db.execute("UPDATE world_meta SET value=? WHERE name='realm_fingerprint'",
                            (PREVIOUS_GEOGRAPHY_FINGERPRINTS[0].encode("ascii"),))
            game.db.commit()
            game.close()
            restored = MultiplayerGame(path,require_invites=False,dev_fast_forward=True,npc_enabled=False)
            try:
                self.assertIn(actor,restored.world.actors)
                self.assertEqual(restored.db.execute("SELECT value FROM world_meta WHERE name='realm_fingerprint'").fetchone()[0],
                                 GEOGRAPHY_FINGERPRINT.encode("ascii"))
            finally:
                restored.close()

    def test_single_player_hex_walk_and_site_survive_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "single.json"
            game = GameSession(path)
            game.create("Forest Reader")
            site = suitable_site(game.world)
            walk_to_site(
                lambda a, p, req: game.action(a, p, req),
                lambda mins, req: game.advance(mins),
                game.world, PLAYER_ID, site)
            self.assertEqual(game.world.actors[PLAYER_ID].wilderness_hex,
                             (site.x, site.y))
            item = next(iter(game.world.geography.tile(site.x, site.y).resources))
            game.action("wilderness_gather", {"item": item, "quantity": 1}, "gather")
            report = game.action("investigate_site",
                                 {"site_id": site.id, "approach": "survey"}, "site")
            view = game.snapshot()
            self.assertEqual(view["wilderness"]["investigation_cooldown"], 30)
            self.assertEqual(game.world.state.site_attempts[PLAYER_ID][site.id][1], report["success"])
            restored = GameSession(path)
            self.assertEqual(restored.world.state.site_attempts,
                             game.world.state.site_attempts)
            self.assertEqual(restored.world.state.wilderness_stock,
                             game.world.state.wilderness_stock)
            self.assertEqual(restored.snapshot()["wilderness"], view["wilderness"])

    def test_legacy_investigation_save_upgrades_without_changing_outcome(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "legacy.json"
            game = GameSession(path)
            game.create("Legacy Explorer")
            site = suitable_site(game.world)
            walk_to_site(lambda a,p,r:game.action(a,p,r),
                         lambda m,r:game.advance(m),game.world,PLAYER_ID,site)
            game.world.wilderness.legacy_rules = True
            game.world.wilderness.legacy_item_finds = True
            game.action("investigate_site", {"site_id":site.id,"approach":"survey"}, "old")
            old = game.world.state.site_attempts[PLAYER_ID][site.id]
            doc = json.loads(path.read_text())
            doc.pop("location_rules_after")
            doc.pop("item_finds_after")
            path.write_text(json.dumps(doc))
            restored = GameSession(path)
            self.assertEqual(restored.world.state.site_attempts[PLAYER_ID][site.id], old)
            self.assertFalse(restored.world.wilderness.legacy_rules)
            restored.advance(30)
            restored.action("investigate_site", {"site_id":site.id,"approach":"survey"}, "new")
            restarted = GameSession(path)
            self.assertEqual(restarted.world.state.site_attempts, restored.world.state.site_attempts)
            self.assertEqual(restarted.world.wilderness.cooldown(PLAYER_ID), 30)

    def test_current_gather_cost_and_size_survive_singleplayer_restart(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "current-gather.json"
            game = GameSession(path)
            game.create("New Gatherer")
            site = suitable_site(game.world)
            walk_to_site(
                lambda a, p, req: game.action(a, p, req),
                lambda mins, req: game.advance(mins),
                game.world, PLAYER_ID, site)
            item = max(game.world.geography.tile(site.x, site.y).resources,
                       key=game.world.geography.tile(site.x, site.y).resources.get)
            before = game.world.actors[PLAYER_ID].stamina
            with self.assertRaises(ActionError):
                game.action("wilderness_gather", {"item": item, "quantity": 2},
                            "invalid-size")
            result = game.action("wilderness_gather",
                                 {"item": item, "quantity": 1}, "current-rule")
            self.assertEqual(result["stamina_spent"], 5)
            self.assertEqual(game.world.actors[PLAYER_ID].stamina, before - 5)
            restored = GameSession(path)
            self.assertEqual(restored.world.actors[PLAYER_ID].stamina, before - 5)
            restored.world.assert_invariants()

    def test_multiplayer_protection_and_keyed_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "shared.sqlite3"
            game = MultiplayerGame(path, require_invites=False,
                                   dev_fast_forward=True, npc_enabled=False)
            try:
                alice = game.register("wanderer", "correct horse battery staple", "Wanderer")
                bob = game.register("shopkeep", "correct horse battery staple", "Shopkeeper")
                site = suitable_site(game.world)
                walk_to_site(
                    lambda a, p, req: game.action(alice, a, p, req),
                    lambda mins, req: game.advance(alice, mins, req),
                    game.world, alice, site)
                initial = game.snapshot(alice)
                self.assertIsNotNone(initial["wilderness"])
                self.assertIsNone(game.snapshot(bob)["wilderness"])
                with self.assertRaises(ActionError):
                    game.action(bob, "investigate_site",
                                {"site_id": site.id, "approach": "delve"}, "forge-location")
                response = game.action(alice, "investigate_site",
                    {"site_id": site.id, "approach": "scavenge"}, "alice-site")
                same = game.action(alice, "investigate_site",
                    {"site_id": site.id, "approach": "scavenge"}, "alice-site")
                self.assertEqual(response, same)
                self.assertNotIn(site.id, game.world.state.site_attempts.get(bob, {}))
            finally:
                game.close()
            restored = MultiplayerGame(path, require_invites=False,
                                       dev_fast_forward=True, npc_enabled=False)
            try:
                past = restored.world.state.site_attempts[alice][site.id]
                self.assertEqual(past[1], response["success"])
                self.assertEqual(past[0], "scavenge")
                self.assertEqual(restored.snapshot(alice)["wilderness"]["investigation_cooldown"], 30)
                restored.world.assert_invariants()
            finally:
                restored.close()


if __name__ == "__main__":
    unittest.main()
