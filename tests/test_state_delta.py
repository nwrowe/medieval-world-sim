"""Action patches are opt-in, actor-bound, and equivalent to full projections."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import json

from medieval_world_sim.web.multiplayer import MultiplayerGame
from medieval_world_sim.web.state_delta import apply
from medieval_world_sim.web.live_delta import activity_delta, apply_activity_delta
from medieval_world_sim.core.entities import WorldEvent


class StateDeltaTests(TestCase):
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
        self.assertEqual(merged, self.game.snapshot(self.a, wire=True))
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
