"""Editable narrative is validated independently of durable tutorial rules."""
import json
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from medieval_world_sim.content import tutorial
from medieval_world_sim.content.tutorial_text import (
    TEXT_PATH, apply_dialogue_text, apply_quest_text, load_tutorial_text,
)
from medieval_world_sim.web.session import GameSession


class TutorialTextTests(TestCase):
    def load(self, path):
        return load_tutorial_text(tutorial.V6_RULES, tutorial.V5_DIALOGUE, path)

    def test_current_text_file_preserves_mechanics(self):
        content = self.load(TEXT_PATH)
        self.assertEqual(content, tutorial.TUTORIAL_TEXT)
        stages = apply_quest_text(tutorial.V6_RULES, content)
        for original, edited in zip(tutorial.V6_RULES, stages):
            self.assertEqual(len(original), len(edited))
            for a, b in zip(original, edited):
                self.assertEqual((a.id, a.gold, a.location), (b.id, b.gold, b.location))
                self.assertEqual([(o.key, o.target, o.page) for o in a.objectives],
                                 [(o.key, o.target, o.page) for o in b.objectives])
                self.assertEqual(b.title, content["quests"][b.id]["title"])
        dialogue = apply_dialogue_text(tutorial.V5_DIALOGUE, content)
        for node, (_, options) in tutorial.V5_DIALOGUE.items():
            self.assertEqual([(choice, dest) for choice, _, dest in options],
                             [(choice, dest) for choice, _, dest in dialogue[node][1]])

    def test_bad_edits_report_exact_field_and_duplicate_keys(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "tutorial_text.json"
            # Unknown keys, missing keys, wrong types and empty strings.
            for mode, expected in (
                ("extra", r"quests\.firewood: unexpected gold"),
                ("missing", r"quests\.letter\.interaction: missing response"),
                ("type", r"opening_scenes\[2\]: expected non-empty text"),
                ("empty", r"elin_dialogue\.greeting\.choices\.where: expected non-empty text"),
                ("choice", r"elin_dialogue\.greeting\.choices: missing no_coin"),
            ):
                with self.subTest(mode=mode):
                    content = deepcopy(tutorial.TUTORIAL_TEXT)
                    if mode == "extra":
                        content["quests"]["firewood"]["gold"] = 999
                    elif mode == "missing":
                        del content["quests"]["letter"]["interaction"]["response"]
                    elif mode == "type":
                        content["opening_scenes"][1] = 4
                    elif mode == "empty":
                        content["elin_dialogue"]["greeting"]["choices"]["where"] = " "
                    else:
                        del content["elin_dialogue"]["greeting"]["choices"]["no_coin"]
                    path.write_text(json.dumps(content), encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, expected):
                        self.load(path)
            path.write_text('{"story_title":"One","story_title":"Two"}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Duplicate JSON key: 'story_title'"):
                self.load(path)
            path.write_text('{"story_title":', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "line 1 column"):
                self.load(path)

    def test_edited_text_applies_to_existing_save_without_changing_progress(self):
        version = tutorial.TUTORIAL_ID
        with TemporaryDirectory() as d:
            path = Path(d) / "save.json"
            game = GameSession(path)
            game.create("Traveler")
            game.action("accept_quest", {"quest_id": "shelter"}, "accept")
            game.action("quest_dialogue", {"choice": "speak"}, "enter")
            before = deepcopy(game.world.state.stories["hero"])
            prior = game.snapshot()["player"]

            content = deepcopy(tutorial.TUTORIAL_TEXT)
            content["story_title"] = "New story title"
            content["opening_scenes"][0] = "A revised awakening."
            content["quests"]["shelter"]["title"] = "The New Arrival"
            content["quests"]["shelter"]["conclusion"] = "You feel welcome."
            content["elin_dialogue"]["greeting"]["text"] = "An edited greeting."
            content["elin_dialogue"]["greeting"]["choices"]["no_coin"] = "My purse is empty"
            source = Path(d) / "tutorial_text.json"
            source.write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8-sig")
            copy = self.load(source)
            stages = apply_quest_text(tutorial.V6_RULES, copy)
            quests = {q.id: q for stage in stages for q in stage}
            dialogue = apply_dialogue_text(tutorial.V5_DIALOGUE, copy)
            with patch.dict(tutorial.STAGES_BY_VERSION, {version: stages}), \
                 patch.dict(tutorial.QUESTS_BY_VERSION, {version: quests}), \
                 patch.dict(tutorial.DIALOGUE_BY_VERSION, {version: dialogue}), \
                 patch.dict(tutorial.OPENING_SCENES_BY_VERSION, {version: tuple(copy["opening_scenes"])}), \
                 patch("medieval_world_sim.systems.tutorial.TUTORIAL_TEXT", copy):
                # Rebuild a save written before the new text was installed.
                game = GameSession(path)
                self.assertEqual(game.world.state.stories["hero"], before)
                p = game.snapshot()["player"]
                self.assertEqual((p["gold"], p["hp"], p["stamina"], p["mana"]),
                                 (prior["gold"], prior["hp"], prior["stamina"], prior["mana"]))
                story = p["story"]
                self.assertEqual(story["title"], "New story title")
                self.assertEqual(story["current"]["title"], "The New Arrival")
                self.assertEqual(story["current"]["text"].split(".")[0], "A revised awakening")
                self.assertEqual(story["dialogue"]["text"], "An edited greeting.")
                self.assertEqual(story["dialogue"]["options"][0], {"id": "no_coin", "label": "My purse is empty"})
                game.action("quest_dialogue", {"choice": "no_coin"}, "coin")
                game.action("quest_dialogue", {"choice": "yes"}, "yes")
                game.action("complete_quest", {"quest_id": "shelter"}, "rest")
                view = game.snapshot()
                self.assertEqual(view["player"]["story"]["current"]["id"], "firewood")
                self.assertEqual(view["player"]["story"]["journal"][0],
                                 {"id": "shelter", "chapter": 1, "title": "The New Arrival", "conclusion": "You feel welcome."})
                self.assertEqual(GameSession(path).snapshot()["player"]["story"], view["player"]["story"])
