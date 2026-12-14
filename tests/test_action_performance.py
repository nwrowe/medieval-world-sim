"""Performance instrumentation must not affect game state, auth, or responses."""
from realm_fixtures import CapitalStartFixture
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from time import sleep
from unittest import TestCase
from unittest.mock import patch
import http.client

from medieval_world_sim.content.combat_attributes import STARTING_STATS
from medieval_world_sim.web.multiplayer import MultiplayerGame
from medieval_world_sim.web.performance import ActionPerformance, ActionTiming, emit_report, encode_payload
from medieval_world_sim.web.server import GameHTTPServer
from test_web_client import request
import json


class PerformanceAggregatorTests(TestCase):
    def test_fixed_histogram_window_and_safe_labels(self):
        now = [100.0]
        reports = []
        stats = ActionPerformance({"duel_turn"}, interval=10,
                                  reporter=reports.append, clock=lambda: now[0])
        for value in range(1, 101):
            stats.record(ActionTiming("duel_turn", 0), 200, value,
                         {"total_ms": value})
        # A malicious action name cannot create another arbitrary metric label.
        for i in range(200):
            stats.record(ActionTiming(f"private-message-{i}", 0), 400, 10,
                         {"total_ms": 2})
        snap = stats.snapshot()
        combat = snap["actions"]["duel_turn"]["full"]
        self.assertEqual(combat["count"], 100)
        self.assertEqual(combat["total_bytes"], 5050)
        self.assertEqual(combat["total_ms"]["mean"], 50.5)
        self.assertEqual(combat["total_ms"]["p50_upper"], 50)
        self.assertEqual(combat["total_ms"]["p95_upper"], 100)
        self.assertEqual(len(snap["actions"]), 2)
        self.assertNotIn("private-message", json.dumps(snap))
        stats.report_due()
        self.assertEqual(reports, [])
        now[0] += 10
        stats.report_due()
        self.assertEqual(len(reports), 1)
        self.assertEqual(reports[0]["actions"], snap["actions"])
        self.assertEqual(stats.snapshot()["actions"], {})
        stats.report_due(force=True)
        self.assertEqual(len(reports), 1)


    def test_log_rows_independently_searchable(self):
        stats = ActionPerformance({"duel_turn", "practice_magic"})
        stats.record(ActionTiming("duel_turn", 0), 200, 1000, {"total_ms": 20})
        stats.record(ActionTiming("practice_magic", 0, "partial"), 200, 100, {"total_ms": 5})
        output = StringIO()
        with redirect_stdout(output):
            emit_report(stats.snapshot())
        rows = [json.loads(line.removeprefix("OATHMERE_PERF "))
                for line in output.getvalue().splitlines()]
        self.assertEqual([(r["action"], r["mode"]) for r in rows],
                         [("duel_turn", "full"), ("practice_magic", "partial")])
        self.assertEqual(rows[0]["total_bytes"], 1000)

    def test_section_sizes_are_exact_utf8_and_do_not_expose_unknown_keys(self):
        state = {"player": {"name": "Elin’s friend"}, "events": [{"id": 2}],
                 "private-unexpected-key": {"text": "秘密"}}
        for layout, value in [
                ("state", state), ("live", state),
                ("envelope", {"result": {"ok": True}, "state": state}),
                ("envelope", {"patch": {"fields": state, "remove": []}, "actor_id": "private"})]:
            payload, sections = encode_payload(value, layout)
            self.assertEqual(payload, json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode())
            self.assertEqual(sum(sections.values()), len(payload))
            self.assertEqual(sections["player"], len(json.dumps(state["player"],
                ensure_ascii=False, separators=(",", ":")).encode()))
            self.assertIn("other", sections)
            self.assertNotIn("private", json.dumps(sections))
            self.assertNotIn("Elin", json.dumps(sections))

    def test_network_only_windows_log_and_reset_and_are_bounded(self):
        reports = []
        stats = ActionPerformance({"duel_turn"}, reporter=reports.append)
        stats.record_network("sse_initial", 100, {"events": 70, "overhead": 30})
        stats.record_network("sse_delta", 20, {"events_patch": 12, "overhead": 8})
        for i in range(100):
            stats.record_network(f"private-path-{i}", 2, {f"private-key-{i}": 2})
        snap = stats.snapshot()
        self.assertEqual(snap["actions"], {})
        self.assertEqual(len(snap["network"]), 3)
        self.assertEqual(snap["network"]["other_json"]["section_bytes"], {"other": 200})
        self.assertNotIn("private", json.dumps(snap))
        output = StringIO()
        with redirect_stdout(output):
            emit_report(snap)
        rows = [json.loads(line.removeprefix("OATHMERE_NET "))
                for line in output.getvalue().splitlines()]
        self.assertEqual(sum(row["total_bytes"] for row in rows), 320)
        stats.report_due(force=True)
        self.assertEqual(reports[0]["network"], snap["network"])
        self.assertEqual(stats.snapshot()["network"], {})
        disabled = ActionPerformance(set(), interval=0)
        disabled.record_network("sse_delta", 20)
        self.assertEqual(disabled.snapshot()["network"], {})

    def test_reporter_failure_leaves_server_usable(self):
        def broken_reporter(report):
            raise OSError("closed stream")
        stats = ActionPerformance({"duel_turn"}, reporter=broken_reporter)
        stats.record(ActionTiming("duel_turn", 0), 200, 100, {"total_ms": 1})
        with self.assertLogs("medieval_world_sim.web.performance", level="WARNING"):
            stats.report_due(force=True)
        stats.record(ActionTiming("duel_turn", 0), 200, 100, {"total_ms": 1})
        self.assertEqual(stats.snapshot()["actions"]["duel_turn"]["full"]["count"], 1)


class PerformanceHTTPTests(CapitalStartFixture, TestCase):
    def test_real_combat_partial_fallback_and_errors(self):
        with TemporaryDirectory() as directory:
            game = MultiplayerGame(Path(directory) / "realm.sqlite3",
                                   require_invites=False, dev_fast_forward=True)
            token, csrf = game.register_and_login("alice", "secure test password", "Alice Private")
            aid = game.identity(token).actor_id
            game.action(aid, "allocate_combat_stats", {"stats": STARTING_STATS}, "allocate")
            server = GameHTTPServer(("127.0.0.1", 0), None, multiplayer=game)
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            headers = {"Cookie": "oathmere_session=" + token, "X-CSRF-Token": csrf}
            port = server.server_port
            try:
                def action(name, params, rid, base=None, expected=200, catch_up=False):
                    h = dict(headers)
                    if base is not None:
                        h["X-Oathmere-Projection"] = base
                    if catch_up:
                        h["X-Oathmere-Projection-Catchup"] = "1"
                    status, _, raw = request(port, "POST", "/api/action",
                        {"action": name, "params": params, "id": rid}, h)
                    self.assertEqual(status, expected, raw[:300])
                    return json.loads(raw), len(raw)

                state, _ = action("unlock_magic", {"node_id": "restoration.soothe_wounds"}, "study")
                game.advance(aid, 1, "clock")
                reply, partial_size = action("practice_magic", {"node_id": "restoration.soothe_wounds"},
                                             "practice", state["state"]["projection_base"], catch_up=True)
                self.assertIn("patch", reply)
                start, _ = action("start_gauntlet", {}, "gauntlet")
                result, combat_size = action("duel_turn", {"move": "fists", "node_id": ""},
                                             "turn", start["state"]["projection_base"])
                self.assertIn("patch", result)
                action("duel_turn", {"move": "SECRET INVALID MOVE", "node_id": ""},
                       "bad-turn", expected=400)
                action("PRIVATE SECRET INVALID ACTION", {}, "invalid", expected=400)
                # The response can arrive milliseconds before the server
                # finishes recording its write duration.
                for _ in range(100):
                    snap = server.performance.snapshot()["actions"]
                    if "unknown" in snap:
                        break
                    sleep(.01)
                self.assertEqual(snap["unlock_magic"]["fallback"]["fallback_reasons"], {"no_base": 1})
                self.assertEqual(snap["practice_magic"]["partial"]["total_bytes"], partial_size)
                self.assertEqual(snap["practice_magic"]["partial"]["catch_up_count"], 1)
                self.assertEqual(sum(snap["practice_magic"]["partial"]["section_bytes"].values()), partial_size)
                combat = snap["duel_turn"]["partial"]
                self.assertEqual(combat["total_bytes"], combat_size)
                self.assertEqual(combat["count"], 1)
                for phase in ("prepare_ms", "execute_ms", "project_ms", "encode_ms", "write_ms"):
                    self.assertGreaterEqual(combat[phase]["mean"], 0)
                self.assertGreater(combat["total_ms"]["mean"], combat["project_ms"]["mean"])
                self.assertEqual(snap["duel_turn"]["error"]["count"], 1)
                self.assertEqual(snap["unknown"]["error"]["count"], 1)
                self.assertNotIn("SECRET", json.dumps(snap))
                self.assertNotIn("Alice", json.dumps(snap))
            finally:
                server.shutdown()
                server.server_close()
                thread.join(5)
                game.close()


    def test_state_refresh_static_art_and_sse_frame_sizes(self):
        with TemporaryDirectory() as directory:
            game = MultiplayerGame(Path(directory) / "realm.sqlite3",
                                   require_invites=False, dev_fast_forward=True)
            token, _ = game.register_and_login("alice", "secure test password", "Alice Private")
            aid = game.identity(token).actor_id
            server = GameHTTPServer(("127.0.0.1", 0), None, multiplayer=game)
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            headers = {"Cookie": "oathmere_session=" + token}
            port = server.server_port
            stream = http.client.HTTPConnection("127.0.0.1", port, timeout=6)
            wait = game.next_activity_revision
            try:
                status, _, state = request(port, "GET", "/api/state", headers=headers)
                self.assertEqual(status, 200)
                status, _, asset = request(port, "GET", "/app.js")
                self.assertEqual(status, 200)
                from medieval_world_sim.web.character_art import PREFIX
                with patch("medieval_world_sim.web.server.resolve_art",
                           return_value=(b"art-bytes", "image/webp")):
                    status, _, art = request(port, "GET", PREFIX + "test.webp")
                    self.assertEqual(status, 200)
                with patch.object(game, "next_activity_revision",
                                  side_effect=lambda since: wait(since, timeout=.05)):
                    stream.request("GET", "/api/events?compact=1", headers=headers)
                    response = stream.getresponse()
                    self.assertEqual(response.status, 200)

                    def frame():
                        raw = b""
                        while True:
                            line = response.readline()
                            if not line:
                                self.fail("SSE stream closed")
                            raw += line
                            if line == b"\n":
                                return raw

                    retry = frame()
                    initial = frame()
                    heartbeat = frame()
                    self.assertEqual(retry, b"retry: 2500\n\n")
                    self.assertTrue(initial.startswith(b"event: activity\n"))
                    self.assertEqual(heartbeat, b": heartbeat\n\n")
                    game.action(aid, "send_chat", {"kind": "global", "target": "",
                                "message": "PRIVATE message"}, "chat")
                    delta = frame()
                    while delta == heartbeat:
                        delta = frame()
                    self.assertTrue(delta.startswith(b"event: activity-delta\n"))
                    for _ in range(100):
                        metrics = server.performance.snapshot()["network"]
                        if "sse_delta" in metrics:
                            break
                        sleep(.01)
                    for kind, raw in (("state_refresh", state), ("static_asset", asset),
                                      ("character_art", art), ("sse_retry", retry),
                                      ("sse_initial", initial), ("sse_delta", delta)):
                        self.assertEqual(metrics[kind]["total_bytes"], len(raw), kind)
                    self.assertGreaterEqual(metrics["sse_heartbeat"]["total_bytes"], len(heartbeat))
                    for kind in ("state_refresh", "sse_initial", "sse_delta"):
                        self.assertEqual(sum(metrics[kind]["section_bytes"].values()), metrics[kind]["total_bytes"])
                    self.assertIn("world_map", metrics["state_refresh"]["section_bytes"])
                    self.assertNotIn("PRIVATE", json.dumps(metrics))
                    self.assertNotIn("Alice", json.dumps(metrics))
                    self.assertEqual(server.performance.snapshot()["actions"], {})
                    game.logout(token)
                    # Wake the stream and wait for its authentication check.
                    game.presence_ping(aid, True)
                    response.close()
            finally:
                stream.close()
                server.shutdown()
                server.server_close()
                thread.join(5)
                game.close()
