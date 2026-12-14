"""The isolated tutorial uses a trusted, accelerated journey clock."""
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from medieval_world_sim.web.server import GameHTTPServer
from medieval_world_sim.web.session import GameSession
from test_web_client import api


class StoryPreviewClockTests(unittest.TestCase):
    def test_http_tutorial_gathering_travel_runs_without_advance(self):
        clock = [100.0]
        with patch("medieval_world_sim.web.story_preview.monotonic", side_effect=lambda: clock[0]):
            with GameHTTPServer(("127.0.0.1", 0), None, story_preview=True) as server:
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    port = server.server_port
                    serial = 0

                    def state():
                        status, body, _ = api(port, "GET", "/api/state")
                        self.assertEqual(status, 200)
                        return body

                    def action(name, **params):
                        nonlocal serial
                        serial += 1
                        status, body, _ = api(port, "POST", "/api/action",
                            {"action": name, "params": params, "id": f"quest-{serial}"})
                        self.assertEqual(status, 200, body)
                        return body

                    status, health, _ = api(port, "GET", "/api/health")
                    self.assertEqual(status, 200)
                    self.assertTrue(health["automatic_clock"])
                    self.assertTrue(state()["dev_travel_seconds"])
                    self.assertIsNone(state()["map_clock"])
                    minute = state()["minute"]
                    clock[0] += 300  # Reading the opening is not a free heal.
                    self.assertEqual(state()["minute"], minute)
                    for name, params in [
                        ("accept_quest", {"quest_id": "shelter"}),
                        ("quest_dialogue", {"choice": "speak"}),
                        ("quest_dialogue", {"choice": "where"}),
                        ("quest_dialogue", {"choice": "no_coin"}),
                        ("quest_dialogue", {"choice": "yes"}),
                        ("complete_quest", {"quest_id": "shelter"}),
                        ("accept_quest", {"quest_id": "firewood"}),
                    ]:
                        action(name, **params)
                    outbound = action("explore_hex", x=19, y=22)
                    duration = outbound["result"]["minutes"]
                    self.assertGreater(duration, 1)
                    self.assertEqual(outbound["state"]["map_clock"]["tick_ms"], 1000)
                    self.assertIsNotNone(outbound["state"]["world_map"]["marker_motion"])
                    self.assertEqual(outbound["state"]["player"]["arrival_minute"], minute + duration)
                    clock[0] += 1.5
                    progress = state()
                    self.assertEqual(progress["minute"], minute + 1)
                    self.assertEqual(progress["map_clock"]["elapsed_ms"], 500)
                    self.assertEqual(progress["player"]["arrival_minute"] - progress["minute"], duration - 1)
                    clock[0] += duration  # No /api/advance requests.
                    arrived = state()
                    self.assertEqual(arrived["minute"], minute + duration)
                    self.assertEqual(arrived["world_map"]["position"], [19, 22])
                    self.assertIsNone(arrived["player"]["destination"])
                    self.assertIsNone(arrived["map_clock"])
                    self.assertEqual(arrived["player"]["story"]["current"]["guide"], "gathering")
                    for _ in range(4):
                        action("wilderness_gather", item="timber", quantity=1)
                    back = action("explore_hex", x=18, y=22)
                    clock[0] += back["result"]["minutes"]
                    at_home = state()
                    self.assertEqual(at_home["world_map"]["position"], [18, 22])
                    self.assertTrue(at_home["player"]["story"]["current"]["ready"])
                    complete = action("complete_quest", quest_id="firewood")
                    self.assertEqual(complete["state"]["player"]["story"]["current"]["id"], "thief")
                    self.assertEqual(complete["state"]["player"]["gold"], 0)
                    self.assertEqual(GameSession(server.game.save_path).snapshot()["player"]["story"],
                                     complete["state"]["player"]["story"])
                finally:
                    server.shutdown()
                    thread.join()

    def test_preview_stop_resume_and_manual_skip_do_not_double_advance(self):
        clock = [100.0]
        with patch("medieval_world_sim.web.story_preview.monotonic", side_effect=lambda: clock[0]):
            with GameHTTPServer(("127.0.0.1", 0), None, story_preview=True) as server:
                game = server.game
                trip = game.action("explore_hex", {"x": 19, "y": 22}, "trip")
                clock[0] += 1
                game.action("stop_travel", {}, "stop")
                self.assertIsNone(game.snapshot()["map_clock"])
                stopped_at = game.world.minute
                clock[0] += 60
                self.assertEqual(game.snapshot()["minute"], stopped_at)
                game.action("resume_travel", {}, "resume")
                arrival = game.snapshot()["player"]["arrival_minute"]
                clock[0] += 1
                game.advance(trip["minutes"])
                self.assertEqual(game.snapshot()["minute"], arrival)
                self.assertEqual(game.snapshot()["world_map"]["position"], [19, 22])
                self.assertIsNone(game.snapshot()["map_clock"])

    def test_normal_singleplayer_clock_stays_manual(self):
        with tempfile.TemporaryDirectory() as d:
            game = GameSession(Path(d) / "ordinary.json")
            game.create("Ordinary")
            start = game.world.minute
            game.action("explore_hex", {"x": 19, "y": 22}, "trip")
            self.assertEqual(game.snapshot()["minute"], start)
            self.assertFalse(game.snapshot()["dev_travel_seconds"])
            self.assertNotIn("map_clock", game.snapshot())
