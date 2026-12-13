"""Action patches are opt-in, actor-bound, and equivalent to full projections."""
from realm_fixtures import CapitalStartFixture
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import json

from medieval_world_sim.web.multiplayer import MultiplayerGame
from medieval_world_sim.web.state_delta import apply
from medieval_world_sim.web.live_delta import activity_delta, apply_activity_delta
from medieval_world_sim.core.entities import WorldEvent


class StateDeltaTests(CapitalStartFixture, TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.game = MultiplayerGame(Path(self.temp.name) / "world.sqlite3",
                                    require_invites=False, dev_fast_forward=True)
        self.a = self.game.register("alice", "secure test password", "Alice")
        self.b = self.game.register("bobby", "secure test password", "Bob")
        self.game.world.actors[self.a].progression.combat_allocated = True

    def tearDown(self):
        self.game.close()
        self.temp.cleanup()

    def action(self, name, params, rid, prior):
        response = self.game.action_response(self.a, name, params, rid, prior["projection_base"])
        self.assertIn("patch", response)
        merged = apply(prior, response["patch"])
        merged = {**merged, **{k:response[k] for k in ("activity_revision","projection_base",
                                                      "next_world_tick_seconds","map_clock")}}
        # Do not refresh the server's cached baseline just to validate it:
        # the next command must use the same incremental baseline.
        authoritative = self.game.snapshot(self.a)
        self.assertEqual(response["projection_base"], self.game._projection_base(self.a))
        self.assertEqual(merged, {**authoritative, "projection_base": response["projection_base"]})
        return merged, response

    def test_progression_and_chat_match_complete_state(self):
        w = self.game.world
        for i in range(600):
            w.events.append(WorldEvent(i, "combat_trained", (), len(w.events)+1,
                data={"actor_id":self.a,"attribute":"precision","gain":1,"stamina":5}))
        before = self.game.snapshot(self.a, wire=True)
        for name, params in [
                ("unlock_magic", {"node_id":"restoration.soothe_wounds"}),
                ("practice_magic", {"node_id":"restoration.soothe_wounds"}),
                ("train_combat", {"attribute":"precision","stamina":5}),
                ("send_chat", {"kind":"global","target":"","message":"hello"})]:
            before, response = self.action(name, params, name, before)
            self.assertLess(len(json.dumps(response)), len(json.dumps(before)) / 5)

    def test_no_full_snapshot_for_supported_command(self):
        before = self.game.snapshot(self.a, wire=True)
        with patch("medieval_world_sim.web.multiplayer.world_snapshot",
                   side_effect=AssertionError("full projection not needed")):
            response = self.game.action_response(self.a, "unlock_magic",
                {"node_id":"restoration.soothe_wounds"}, "study", before["projection_base"])
        self.assertIn("patch", response)

    def test_stale_cross_actor_unsupported_and_retry_fall_back(self):
        before = self.game.snapshot(self.a, wire=True)
        bob = self.game.snapshot(self.b, wire=True)
        params = {"kind":"global","target":"","message":"hello"}
        result = self.game.action_response(self.a, "send_chat", params, "chat", bob["projection_base"])
        self.assertIn("state", result)
        result = self.game.action_response(self.a, "send_chat", params, "chat", result["state"]["projection_base"])
        self.assertIn("state", result)
        result = self.game.action_response(self.a, "send_chat", params, "chat2", before["projection_base"])
        self.assertIn("state", result)
        self.assertEqual(len(self.game.world.state.chat_messages), 2)
        # A concurrent actor changing the world invalidates the previous base.
        latest = result["state"]
        self.game.action(self.b, "send_chat", params, "another-account")
        result = self.game.action_response(self.a, "send_chat", params, "chat3", latest["projection_base"])
        self.assertIn("state", result)
        self.assertEqual(len(self.game.world.state.chat_messages), 4)

    def test_chronicle_sse_patch_matches_complete_projection_and_is_idempotent(self):
        w = self.game.world
        for i in range(600):
            w.events.append(WorldEvent(i, "combat_trained", (), len(w.events)+1,
                data={"actor_id":self.a,"attribute":"precision","gain":1,"stamina":5}))
        before = self.game.social_snapshot(self.a)
        self.game.action(self.a, "unlock_magic", {"node_id":"restoration.soothe_wounds"}, "study")
        after = self.game.social_snapshot(self.a)
        delta = activity_delta(before, after, compact_events=True)
        self.assertIn("events_patch", delta)
        self.assertNotIn("events", delta)
        self.assertEqual(apply_activity_delta(before, delta), after)
        self.assertEqual(apply(after["events"], delta["events_patch"]), after["events"])


    def test_combat_start_turn_finish_and_next_progression_are_equivalent(self):
        from medieval_world_sim.content.combat_attributes import STARTING_STATS
        self.game.world.actors[self.a].progression.combat_allocated = False
        self.game.action(self.a, "allocate_combat_stats", {"stats": STARTING_STATS}, "allocate")
        # Wear real equipment, so gear, net worth and eligibility are covered.
        self.game.action(self.a, "buy_starter_gear", {"kind": "sword"}, "buy")
        gear_id = self.game.world.actors[self.a].gear_ids[0]
        self.game.action(self.a, "equip", {"gear_id": gear_id}, "equip")
        prior = self.game.snapshot(self.a, wire=True)
        prior, _ = self.action("unlock_magic", {"node_id": "restoration.soothe_wounds"}, "study", prior)
        prior, _ = self.action("start_gauntlet", {}, "start", prior)
        for i in range(15):
            if not prior["duel"]:
                break
            prior, response = self.action("duel_turn", {"move": "strike", "node_id": ""}, f"turn-{i}", prior)
            self.assertLess(len(json.dumps(response)), len(json.dumps(prior)) / 3)
        self.assertIsNone(prior["duel"])
        self.assertIsNotNone(prior["last_duel"])
        # Cross-group baselines must retain the current combat state.
        prior, _ = self.action("send_chat", {"kind": "global", "target": "", "message": "done"}, "chat", prior)

    def test_pvp_start_flee_and_state_privacy(self):
        self.game.world.actors[self.b].progression.combat_allocated = True
        prior = self.game.snapshot(self.a, wire=True)
        prior, _ = self.action("start_duel", {"defender_id": self.b}, "duel", prior)
        # A deterministic saved flee roll, with normal journal commit.
        with patch("medieval_world_sim.web.multiplayer.secrets.randbits", return_value=1):
            prior, _ = self.action("flee_duel", {}, "flee", prior)
        self.assertIsNone(prior["duel"])
        bob = self.game.snapshot(self.b)
        self.assertIsNotNone(bob["last_duel"])
        self.assertTrue(all("inventory" not in user and "gold" not in user for user in prior["users"]))

    def test_ongoing_combat_skips_map_recalculation(self):
        prior = self.game.snapshot(self.a, wire=True)
        prior, _ = self.action("start_duel", {"defender_id": self.b}, "duel", prior)
        # Use zero-damage strikes to guarantee a nonterminal turn without
        # altering either character's persisted stats or vitality bounds.
        with patch.object(self.game.world.combat, "duel_strike", return_value=(0, False)), patch(
                "medieval_world_sim.web.projection.map_projection",
                side_effect=AssertionError("map calculation not needed")):
            reply = self.game.action_response(self.a, "duel_turn",
                {"move": "fists", "node_id": ""}, "turn", prior["projection_base"])
        self.assertIn("patch", reply)
        self.assertEqual(reply["result"]["outcome"], "ongoing")
        merged = apply(prior, reply["patch"])
        merged.update({k: reply[k] for k in ("activity_revision", "projection_base",
            "next_world_tick_seconds", "map_clock")})
        self.assertEqual(merged, self.game.snapshot(self.a, wire=True))

    def test_pve_bounty_victory_matches_full_state(self):
        from realm_fixtures import chart_multiplayer
        from medieval_world_sim.content.combat_attributes import STARTING_STATS
        self.game.world.actors[self.a].progression.combat_allocated = False
        self.game.action(self.a, "allocate_combat_stats", {"stats": STARTING_STATS}, "stats")
        chart_multiplayer(self.game, self.a)
        bounty = self.game.snapshot(self.a)["bounties"]["offers"][0]
        self.game.action(self.a, "accept_bounty", {"site_id": bounty["site_id"]}, "bounty")
        self.game.action(self.a, "explore_hex", {"x": bounty["x"], "y": bounty["y"]}, "travel")
        actor = self.game.world.actors[self.a]
        self.game.advance(self.a, actor.arrival_minute - self.game.world.minute, "arrive")
        prior = self.game.snapshot(self.a, wire=True)
        prior, _ = self.action("start_encounter", {"site_id": bounty["site_id"]}, "fight", prior)
        enemy = self.game.world.actors[prior["duel"]["opponent_id"]]
        enemy.hp = 1
        prior = self.game.snapshot(self.a, wire=True)
        with patch.object(self.game.world.combat, "_duel_rolls", return_value=(99,99,100)):
            prior, response = self.action("duel_turn", {"move": "fists", "node_id": ""}, "win", prior)
        self.assertEqual(response["result"]["outcome"], "won")
        self.assertIsNone(prior["bounties"]["active"])

    def test_caravan_commit_turn_and_retreat_match_full_state(self):
        actor = self.game.world.actors[self.a]
        for i in range(12):
            c = next((c for c in self.game.world.caravans.visible(actor) if c["raid"]), None)
            if c:
                break
            self.game.advance(self.a, 10, f"wait-{i}")
            actor = self.game.world.actors[self.a]
        self.assertIsNotNone(c)
        prior = self.game.snapshot(self.a, wire=True)
        prior, _ = self.action("raid_caravan", {"caravan_id": c["id"]}, "raid", prior)
        self.game.advance(self.a, c["raid"]["meet_minutes"], "meet")
        prior = self.game.snapshot(self.a, wire=True)
        self.assertTrue(prior["duel"]["caravan"])
        target = prior["duel"]["targets"][0]["id"]
        with patch.object(self.game.world.combat, "duel_strike", return_value=(0, False)):
            prior, _ = self.action("caravan_raid_turn", {"target_id": target, "move": "fists", "node_id": ""}, "raid-turn", prior)
        with patch("medieval_world_sim.web.multiplayer.secrets.randbits", return_value=1):
            prior, _ = self.action("flee_duel", {}, "flee-raid", prior)
        self.assertIsNone(prior["duel"])

    def test_combat_stale_base_and_repeated_turn_fall_back(self):
        prior = self.game.snapshot(self.a, wire=True)
        prior, _ = self.action("start_duel", {"defender_id": self.b}, "start", prior)
        self.game.action(self.b, "send_chat", {"kind": "global", "target": "", "message": "hi"}, "other")
        with patch.object(self.game.world.combat, "duel_strike", return_value=(0, False)):
            reply = self.game.action_response(self.a, "duel_turn",
                {"move": "guard", "node_id": ""}, "turn", prior["projection_base"])
        self.assertIn("state", reply)
        retry = self.game.action_response(self.a, "duel_turn",
            {"move": "guard", "node_id": ""}, "turn", reply["state"]["projection_base"])
        self.assertIn("state", retry)
        self.assertEqual(retry["state"]["duel"]["round"], 1)

    def test_opt_in_combat_catches_up_over_earlier_clock_tick(self):
        prior = self.game.snapshot(self.a, wire=True)
        prior, _ = self.action("start_duel", {"defender_id": self.b}, "start", prior)
        self.game.advance(self.b, 1, "clock")
        self.game.action(self.b, "send_chat", {"kind": "global", "target": "", "message": "other"}, "other")
        with patch.object(self.game.world.combat, "duel_strike", return_value=(0, False)):
            reply = self.game.action_response(self.a, "duel_turn",
                {"move": "guard", "node_id": ""}, "turn", prior["projection_base"], catch_up=True)
        self.assertIn("patch", reply)
        merged = apply(prior, reply["patch"])
        merged.update({k: reply[k] for k in ("activity_revision", "projection_base",
            "next_world_tick_seconds", "map_clock")})
        self.assertEqual(merged, self.game.snapshot(self.a, wire=True))
        self.assertEqual(merged["minute"], 1)
        self.assertEqual(merged["duel"]["round"], 1)

    def test_base_cache_is_bounded_and_eviction_recovers_full_state(self):
        from medieval_world_sim.web import multiplayer
        with patch.object(multiplayer, "MAX_PROJECTION_BASES", 1):
            a = self.game.snapshot(self.a, wire=True)
            self.game.snapshot(self.b, wire=True)
            self.assertEqual(list(self.game._projection_bases), [self.b])
            reply = self.game.action_response(self.a, "send_chat",
                {"kind":"global","target":"","message":"hello"}, "evicted", a["projection_base"])
            self.assertIn("state", reply)

    def test_http_opt_in_and_legacy_client_response(self):
        from test_multiplayer_auth import serve
        from test_web_client import api
        token, csrf = self.game.login("alice", "secure test password")
        headers = {"Cookie": "oathmere_session=" + token, "X-CSRF-Token": csrf}
        with serve(self.game) as port:
            status, before, _ = api(port, "GET", "/api/state", headers=headers)
            self.assertEqual(status, 200)
            body = {"action":"unlock_magic","params":{"node_id":"restoration.soothe_wounds"},"id":"http-study"}
            status, reply, _ = api(port, "POST", "/api/action", body,
                                   {**headers, "X-Oathmere-Projection": before["projection_base"],
                                    "Origin": f"http://127.0.0.1:{port}"})
            self.assertEqual(status, 200)
            self.assertIn("patch", reply)
            body = {"action":"send_chat","params":{"kind":"global","target":"","message":"old client"},"id":"http-chat"}
            status, reply, _ = api(port, "POST", "/api/action", body,
                                   {**headers, "Origin": f"http://127.0.0.1:{port}"})
            self.assertEqual(status, 200)
            self.assertIn("state", reply)
