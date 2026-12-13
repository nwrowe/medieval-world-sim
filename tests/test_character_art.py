"""Cosmetic choices are durable, assets are immutable, APIs stay private."""
import json
import os
import tempfile
import time
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from medieval_world_sim.content.appearance import appearance_for
from medieval_world_sim.core.entities import Actor
from medieval_world_sim.core.engine import WorldEngine
from medieval_world_sim.errors import ActionError
from medieval_world_sim.web.session import GameSession
from medieval_world_sim.web.checkpoint import _encode, _decode
from medieval_world_sim.web.character_art import PREFIX, resolve_art

CHOICE = {"hair":"bob02","hairColor":"silver","eyeColor":"black","skinTone":"purple"}

class CharacterArtTests(TestCase):
    def test_appearance_roundtrip_and_stat_neutrality(self):
        with tempfile.TemporaryDirectory() as temp:
            save=Path(temp)/"save.json"; game=GameSession(save);game.create("Art Hero","human")
            # Existing orc characters retain their appearance and stats even
            # though new creation is restricted to humans and elves.
            old = json.loads(save.read_text())
            old["lineage"] = "orc"
            old.pop("story_enabled")
            old.pop("story_version", None)
            save.write_text(json.dumps(old))
            game = GameSession(save)
            before=game.snapshot()
            self.assertEqual(before["player"]["appearance"]["skinTone"],"orcGreen")
            game.action("change_appearance",{"appearance":CHOICE},"art-1")
            after=game.snapshot()
            self.assertEqual(after["player"]["appearance"],CHOICE)
            for key in ("strength","defense","hp","gold","work","stamina"):
                self.assertEqual(before["player"][key],after["player"][key])
            self.assertEqual(after["equipped"],before["equipped"])
            self.assertEqual(GameSession(save).snapshot()["player"]["appearance"],CHOICE)
            self.assertEqual(after["users"][0]["visual"]["appearance"],CHOICE)
            with self.assertRaises(ActionError):
                game.action("change_appearance",{"appearance":{**CHOICE,"eyeColor":"invalid"}},"art-bad")
            self.assertEqual(game.snapshot()["player"]["appearance"],CHOICE)

    def test_checkpoint_cosmetic_default_and_validation(self):
        actor=Actor("hero","human",lineage="orc",appearance=CHOICE)
        payload=_encode(actor)
        self.assertEqual(_decode(payload).appearance,CHOICE)
        payload["values"].pop("appearance")
        self.assertEqual(appearance_for(_decode(payload))["skinTone"],"orcGreen")

    def test_art_route_allowlist(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/"models").mkdir()
            (root/"models"/"base.glb").write_bytes(b"raw")
            (root/"secret.txt").write_text("secret")
            (root/"manifest.json").write_text(json.dumps({"version":"phase8c-v1","assets":{"models/base.glb":{"bytes":3}}}))
            with patch.dict(os.environ,{"OATHMERE_CHARACTER_ART_DIR":tmp}):
                self.assertEqual(resolve_art(PREFIX+"models/base.glb"),(b"raw","model/gltf-binary"))
                for path in ("../secret.txt","models/../secret.txt","secret.txt","%2e%2e/secret.txt","models/unknown.glb"):
                    self.assertIsNone(resolve_art(PREFIX+path))


    def test_single_player_age_is_real_time_and_persists(self):
        with tempfile.TemporaryDirectory() as temp:
            save = Path(temp) / "save.json"
            game = GameSession(save)
            game.create("Age Hero", "human")
            game.advance(1440)
            self.assertEqual(game.snapshot()["player"]["age_days"], 0)
            born = int(time.time()) - 3 * 86400 - 3600
            game.created_at = born
            game.advance(1)
            reopened = GameSession(save)
            self.assertEqual(reopened.created_at, born)
            self.assertEqual(reopened.snapshot()["player"]["age_days"], 3)
