"""Performance instrumentation must not affect game state, auth, or responses."""
from realm_fixtures import CapitalStartFixture
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from time import sleep
from unittest import TestCase

from medieval_world_sim.content.combat_attributes import STARTING_STATS
from medieval_world_sim.web.multiplayer import MultiplayerGame
from medieval_world_sim.web.performance import ActionPerformance, ActionTiming, emit_report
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
                def action(name, params, rid, base=None, expected=200):
                    h = dict(headers)
                    if base is not None:
                        h["X-Oathmere-Projection"] = base
                    status, _, raw = request(port, "POST", "/api/action",
                        {"action": name, "params": params, "id": rid}, h)
                    self.assertEqual(status, expected, raw[:300])
                    return json.loads(raw), len(raw)

                state, _ = action("unlock_magic", {"node_id": "restoration.soothe_wounds"}, "study")
                reply, partial_size = action("practice_magic", {"node_id": "restoration.soothe_wounds"},
                                             "practice", state["state"]["projection_base"])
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
