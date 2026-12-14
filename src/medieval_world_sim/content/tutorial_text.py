"""Load the editable tutorial copy without exposing any quest mechanics."""
import json
from dataclasses import replace
from pathlib import Path

TEXT_PATH = Path(__file__).with_name("tutorial_text.json")


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key!r}")
        result[key] = value
    return result


def _validate(value, schema, location):
    if schema is str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{location}: expected non-empty text")
        return
    if isinstance(schema, list):
        if not isinstance(value, list) or len(value) != len(schema):
            raise ValueError(f"{location}: expected exactly {len(schema)} entries")
        for i, (item, expected) in enumerate(zip(value, schema), 1):
            _validate(item, expected, f"{location}[{i}]")
        return
    if not isinstance(value, dict):
        raise ValueError(f"{location}: expected an object")
    missing, extra = schema.keys() - value.keys(), value.keys() - schema.keys()
    if missing or extra:
        problems = []
        if missing:
            problems.append("missing " + ", ".join(sorted(missing)))
        if extra:
            problems.append("unexpected " + ", ".join(sorted(extra)))
        raise ValueError(f"{location}: {'; '.join(problems)}")
    for key, expected in schema.items():
        _validate(value[key], expected, f"{location}.{key}")


def load_tutorial_text(stages, dialogue, path=TEXT_PATH):
    """Read once at startup. Keys come from the authoritative quest rules."""
    schema = {
        "story_title": str,
        "opening_scenes": [str, str, str],
        "elin_dialogue": {
            node: {"text": str, "choices": {choice: str for choice, _, _ in options}}
            for node, (_, options) in dialogue.items()
        },
        "quests": {},
    }
    for stage in stages:
        for quest in stage:
            fields = {
                "title": str, "conclusion": str,
                "objectives": {objective.key: str for objective in quest.objectives},
            }
            if quest.id != "shelter":  # Its description combines the opening scenes.
                fields["description"] = str
            if quest.id in ("letter", "armory"):
                fields["interaction"] = {"intro": str, "label": str, "response": str}
            if quest.id == "thief":
                fields["encounter"] = {"intro": str, "button": str}
                fields["reward_message"] = str
            if quest.id == "guilds":
                fields["interaction_button"] = str
            if quest.id == "oath":
                fields["ending"] = str
            schema["quests"][quest.id] = fields
    try:
        # Accept ordinary UTF-8 and the BOM emitted by some Windows editors.
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"),
                          object_pairs_hook=_unique_object)
        _validate(data, schema, "tutorial_text")
    except (OSError, ValueError) as exc:
        raise ValueError(f"{path}: {exc}") from exc
    return data


def apply_quest_text(stages, content):
    """Change only text fields; keep IDs, rewards, locations and objectives' rules."""
    def with_text(quest):
        copy = content["quests"][quest.id]
        return replace(
            quest, title=copy["title"],
            text=" ".join(content["opening_scenes"]) if quest.id == "shelter" else copy["description"],
            conclusion=copy["conclusion"],
            objectives=tuple(replace(o, label=copy["objectives"][o.key]) for o in quest.objectives),
        )
    return tuple(tuple(with_text(quest) for quest in stage) for stage in stages)


def apply_dialogue_text(dialogue, content):
    """Retain choice IDs, ordering and destinations independent of the prose."""
    copy = content["elin_dialogue"]
    return {
        node: (copy[node]["text"], tuple(
            (choice, copy[node]["choices"][choice], destination)
            for choice, _, destination in options
        ))
        for node, (_, options) in dialogue.items()
    }
