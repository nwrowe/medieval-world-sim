"""Fallen Star progression uses real actions, receipts, private state and safe replay."""
import json
import tempfile
import threading
import unittest
from unittest.mock import patch
from pathlib import Path

from medieval_world_sim.content.combat_attributes import STARTING_STATS
from medieval_world_sim.content.story import VILLAGE_CHAPTERS, VILLAGE_STORY_ID, STORY_ID
from medieval_world_sim.core.exploration import map_projection
from medieval_world_sim.errors import ActionError
from medieval_world_sim.web.checkpoint import _decode, _encode
from medieval_world_sim.web.multiplayer import MultiplayerGame
from medieval_world_sim.web.server import GameHTTPServer
from medieval_world_sim.web.session import GameSession
from test_web_client import api, running_server


class StoryTests(unittest.TestCase):
    def setUp(self):
        # Preserve the exact previous tutorial for replay compatibility tests.
        for module in ("session", "accounts"):
            fixture = patch(f"medieval_world_sim.web.{module}.NEW_VILLAGE_STORY_ID", VILLAGE_STORY_ID)
            fixture.start()
            self.addCleanup(fixture.stop)

    def test_full_story_with_ordinary_actions_and_save_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "story.json"
            game = GameSession(path)
            game.create("Wayfarer", "elf")

            def action(name, params, rid):
                return game.action(name, params, rid)

            def view():
                return game.world.story_system.view("hero")

            self.assertEqual(view()["current"]["id"], "letter")
            self.assertEqual(view()["available_count"], 1)
            self.assertEqual(game.snapshot()["player"]["combat_training_location"], "Alderwick")
            self.assertEqual(game.snapshot()["world_map"]["position"], [18, 22])
            self.assertTrue(game.snapshot()["world_map"]["in_wilderness"])
            self.assertEqual(game.world.state.stories["hero"]["version"], VILLAGE_STORY_ID)
            action("allocate_combat_stats", {"stats": STARTING_STATS}, "allocate")
            action("advance_story", {"chapter_id": "letter"}, "letter")
            with self.assertRaises(ActionError):
                action("advance_story", {"chapter_id": "steel"}, "too-early")
            with self.assertRaises(ActionError):
                action("advance_story", {"chapter_id": "letter"}, "old-chapter")
            action("train_combat", {"attribute": "strength", "stamina": 10}, "train")
            self.assertTrue(view()["current"]["ready"])
            action("advance_story", {"chapter_id":"steel"}, "steel")
            self.assertFalse(view()["current"]["ready"])
            # A wilderness hike does not count as arrival in the city.
            step = next(s for s in map_projection(game.world, game.world.actors["hero"])["steps"]
                        if s["label"] == f"({s['x']}, {s['y']})")
            trip = action("explore_hex", {"x": step["x"], "y": step["y"]}, "journey")
            game.advance(trip["minutes"])
            self.assertFalse(view()["current"]["ready"])
            action("travel", {"destination":"crownreach"}, "city")
            self.assertFalse(view()["current"]["ready"])
            game.advance(game.world.actors["hero"].arrival_minute - game.world.minute)
            self.assertTrue(view()["current"]["ready"])
            action("advance_story", {"chapter_id":"road"}, "road")
            self.assertEqual(view()["current"]["id"], "echoes")
            action("unlock_magic", {"node_id": "divination.read_omens"}, "study")
            action("practice_magic", {"node_id": "divination.read_omens"}, "practice")
            gear = action("buy_starter_gear", {"kind":"sword"}, "buy")
            action("equip", {"gear_id":gear}, "equip")
            self.assertTrue(view()["current"]["ready"])
            action("advance_story", {"chapter_id":"echoes"}, "echoes")
            result = action("advance_story", {"chapter_id":"oath"}, "oath")
            self.assertTrue(result["finished"])
            self.assertEqual(view()["status"], "complete")
            self.assertEqual(view()["available_count"], 0)
            self.assertEqual(len(view()["journal"]), len(VILLAGE_CHAPTERS))
            events = len(game.world.events)
            self.assertEqual(action("advance_story", {"chapter_id":"oath"}, "oath"), result)
            self.assertEqual(len(game.world.events), events)
            with self.assertRaises(ActionError):
                action("begin_story", {}, "replay")
            self.assertEqual(GameSession(path).snapshot()["player"]["story"], view())
            self.assertEqual(game.world.total_gold, game.world.initial_gold)
            game.world.assert_invariants()

    def test_old_save_optional_enrollment_and_lineage_compatibility(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"old.json"
            game = GameSession(path)
            with self.assertRaises(ActionError):
                game.create("Wayfarer", "dwarf")
            game.create("Wayfarer", "human")
            doc = json.loads(path.read_text())
            doc.pop("story_enabled")
            doc["start_city"] = "crownreach"
            doc["lineage"] = "dwarf"
            path.write_text(json.dumps(doc))
            game = GameSession(path)
            self.assertEqual(game.snapshot()["player"]["lineage"], "dwarf")
            self.assertEqual(game.snapshot()["player"]["story"]["status"], "available")
            game.action("begin_story", {}, "begin")
            self.assertEqual(GameSession(path).snapshot()["player"]["story"]["status"], "active")
            self.assertEqual(game.world.state.stories["hero"]["version"], STORY_ID)

    def test_multiplayer_projection_and_checkpoint_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"story.sqlite"
            game = MultiplayerGame(path, require_invites=False, dev_fast_forward=True, npc_enabled=False)
            try:
                a = game.register("alice", "secure test password", "Alice")
                b = game.register("bobby", "secure test password", "Bobby")
                self.assertEqual(game.world.actors[a].wilderness_hex, (18,22))
                self.assertEqual(game.snapshot(a)["player"]["story"]["available_count"], 1)
                with self.assertRaises(ActionError):
                    game.action(a, "choose_lineage", {"lineage":"orc"}, "no-orc")
                game.action(a, "choose_lineage", {"lineage":"elf"}, "elf")
                game.action(a, "allocate_combat_stats", {"stats":STARTING_STATS}, "allocate")
                game.action(a, "advance_story", {"chapter_id":"letter"}, "letter")
                before = game.snapshot(a, wire=True)
                response = game.action_response(a, "train_combat", {"attribute":"precision","stamina":10},
                                                "train", before["projection_base"])
                self.assertIn("patch", response)
                view = game.snapshot(a)["player"]["story"]
                self.assertEqual(view["current"]["objectives"][0]["progress"], 10)
                self.assertEqual(game.social_snapshot(a)["story"], view)
                self.assertEqual(game.snapshot(b)["player"]["story"]["current"]["id"], "letter")
                game.create_checkpoint()
            finally:
                game.close()
            game = MultiplayerGame(path, require_invites=False, dev_fast_forward=True, npc_enabled=False)
            try:
                self.assertEqual(game.snapshot(a)["player"]["story"], view)
                self.assertEqual(game.snapshot(b)["player"]["story"]["completed"], 0)
            finally:
                game.close()

    def test_legacy_multiplayer_join_keeps_original_lineage(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"legacy.sqlite"
            game = MultiplayerGame(path, require_invites=False, dev_fast_forward=True, npc_enabled=False)
            try:
                actor_id = game.register("legacy", "secure test password", "Legacy")
                # Recreate the exact pre-story join payload of an existing orc.
                game.db.execute("UPDATE world_journal SET payload=? WHERE kind='join'",
                                (json.dumps({"city":"crownreach","lineage":"orc"}),))
            finally:
                game.close()
            game = MultiplayerGame(path, require_invites=False, dev_fast_forward=True, npc_enabled=False)
            try:
                before = game.snapshot(actor_id)["player"]
                self.assertEqual(before["lineage"], "orc")
                self.assertEqual(before["story"]["status"], "available")
                self.assertEqual(before["story"]["available_count"], 1)
                game.action(actor_id, "begin_story", {}, "begin")
                self.assertEqual(game.snapshot(actor_id)["player"]["lineage"], "orc")
            finally:
                game.close()

    def test_http_registration_starts_in_alderwick(self):
        from test_multiplayer_auth import serve
        with tempfile.TemporaryDirectory() as tmp:
            game = MultiplayerGame(Path(tmp)/"register.sqlite", require_invites=False,
                                   dev_fast_forward=True, npc_enabled=False)
            try:
                with serve(game) as port:
                    status, reply, headers = api(port, "POST", "/api/auth/register", {
                        "username":"newwalker", "password":"secure test password",
                        "display_name":"New Walker"})
                    self.assertEqual(status, 200)
                    self.assertEqual(reply["state"]["world_map"]["position"], [18,22])
                    self.assertTrue(reply["state"]["world_map"]["in_wilderness"])
                    self.assertEqual(reply["state"]["player"]["story"]["available_count"], 1)
                    cookie = headers["Set-Cookie"].split(";",1)[0]
                    csrf = reply["csrf"]
                    for name, params in (("choose_lineage", {"lineage":"elf"}),
                                         ("allocate_combat_stats", {"stats":STARTING_STATS})):
                        status, reply, _ = api(port, "POST", "/api/action",
                            {"action":name, "params":params, "id":name},
                            {"Cookie":cookie, "X-CSRF-Token":csrf})
                        self.assertEqual(status, 200)
            finally:
                game.close()

    def test_village_join_replays_without_checkpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "village.sqlite"
            game = MultiplayerGame(path, require_invites=False, dev_fast_forward=True, npc_enabled=False)
            try:
                actor = game.register("walker", "secure test password", "Walker")
                game.action(actor, "allocate_combat_stats", {"stats": STARTING_STATS}, "allocate")
                game.action(actor, "advance_story", {"chapter_id":"letter"}, "letter")
                before = game.snapshot(actor)["player"]["story"]
            finally:
                game.close()
            game = MultiplayerGame(path, require_invites=False, dev_fast_forward=True, npc_enabled=False)
            try:
                self.assertEqual(game.world.actors[actor].wilderness_hex, (18,22))
                self.assertEqual(game.snapshot(actor)["player"]["story"], before)
                self.assertEqual(game.world.state.stories[actor]["version"], VILLAGE_STORY_ID)
            finally:
                game.close()

    def test_legacy_checkpoint_defaults_to_no_story(self):
        from medieval_world_sim.core.engine import WorldEngine
        from medieval_world_sim.core.entities import Actor
        world = WorldEngine([Actor("hero","human")])
        raw = _encode(world.state)
        raw["values"].pop("stories")
        self.assertEqual(_decode(raw).stories, {})

    def test_preview_reset_requires_isolated_mode_and_uses_fresh_character(self):
        with tempfile.TemporaryDirectory() as tmp:
            session = GameSession(Path(tmp)/"main.json")
            session.create("Real Hero","human")
            original = session.save_path.read_bytes()
            with running_server(session) as port:
                status, _, _ = api(port, "POST", "/api/story-preview/reset", {"lineage":"elf"})
                self.assertEqual(status,404)
            with GameHTTPServer(("127.0.0.1",0), None, story_preview=True) as server:
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    port = server.server_port
                    status, health, _ = api(port,"GET","/api/health")
                    self.assertEqual(status,200)
                    self.assertTrue(health["story_preview"])
                    self.assertEqual([r["id"] for r in health["lineages"]],["human","elf"])
                    server.game.action("advance_story",{"chapter_id":"letter"},"letter")
                    status, reply, _ = api(port,"POST","/api/story-preview/reset",{"lineage":"elf"})
                    self.assertEqual(status,200)
                    self.assertEqual(reply["state"]["player"]["lineage"],"elf")
                    self.assertEqual(reply["state"]["world_map"]["position"], [18,22])
                    self.assertEqual(reply["state"]["player"]["story"]["available_count"], 1)
                    self.assertEqual(reply["state"]["player"]["story"]["completed"],0)
                    self.assertEqual(reply["state"]["player"]["gold"],240)
                    self.assertEqual(api(port,"POST","/api/story-preview/reset",{"lineage":"orc"})[0],400)
                    self.assertEqual(api(port,"POST","/api/story-preview/reset",{"lineage":"elf"},
                                         {"Origin":"https://other.example"})[0],403)
                    self.assertEqual(session.save_path.read_bytes(), original)
                finally:
                    server.shutdown()
                    thread.join()
