"""Small authoritative quest state; no history scans, assets, XP or repeatable rewards."""
from ..content.story import STORY_CHAPTERS, STORY_TARGETS, STORY_ID, VILLAGE_STORY_ID
from ..errors import ActionError
from ..content.tutorial import TUTORIAL_VERSIONS
from .tutorial import Tutorial


class StorySystem:
    def __init__(self, world):
        self.world = world
        self.tutorial = Tutorial(world)

    def enroll(self, actor_id, version=STORY_ID):
        """Registration/replay setup: no event to shift existing audit IDs."""
        if actor_id not in self.world.state.stories:
            if version in TUTORIAL_VERSIONS:
                self.tutorial.enroll(actor_id, version)
                return
            actor = self.world._actor(actor_id)
            if actor.kind != "human":
                raise ActionError("Only adventurers can begin the story")
            self.world.state.stories[actor_id] = {
                "version": version, "chapter": 0,
                "progress": {key: 0 for key in STORY_TARGETS[version]},
            }

    def begin(self, actor_id):
        if actor_id in self.world.state.stories:
            raise ActionError("Your story has already begun")
        self.enroll(actor_id)
        actor = self.world._actor(actor_id)
        # Optional entry for established characters: honor current equipment
        # and known spells without querying or rewriting historical events.
        progress = self.world.state.stories[actor_id]["progress"]
        progress["weapon"] = int("weapon" in actor.equipped)
        progress["study"] = int(bool(actor.magic.unlocked))
        self.world._emit("story_begun", actor_id, STORY_ID)

    def observe(self, kind, data):
        if self.tutorial.state(data.get("actor_id")):
            self.tutorial.observe(kind, data)
            return
        # Only these gameplay events can change the bounded tutorial counters.
        # Count early activity as well as the current chapter so free play
        # never forces a player to repeat actions just to satisfy the tutorial.
        if kind not in ("combat_trained", "equipped", "magic_unlocked",
                        "magic_practiced", "arrived", "hex_arrived"):
            return
        story = self.world.state.stories.get(data.get("actor_id"))
        if not story or story["chapter"] >= len(STORY_CHAPTERS[story["version"]]):
            return
        if kind == "combat_trained":
            key, gained = "training", data["stamina"]
        elif kind == "equipped":
            if data["slot"] != "weapon":
                return
            key, gained = "weapon", 1
        elif kind == "magic_unlocked":
            key, gained = "study", 1
        elif kind == "magic_practiced":
            key, gained = "practice", 1
        else:
            if story["version"] == VILLAGE_STORY_ID:
                capital = self.world.geography_settlements["crownreach"]
                if not ((kind == "arrived" and data["city"] == "crownreach")
                        or (kind == "hex_arrived" and (data["x"], data["y"]) == (capital.x, capital.y))):
                    return
                key, gained = "city_arrival", 1
            else:
                key, gained = "journey", 1
        progress = story["progress"]
        progress[key] = min(STORY_TARGETS[story["version"]][key], progress[key] + gained)

    def advance(self, actor_id, chapter_id):
        story = self.world.state.stories.get(actor_id)
        if not story or story["version"] in TUTORIAL_VERSIONS or story["chapter"] >= len(STORY_CHAPTERS[story["version"]]):
            raise ActionError("No active story chapter")
        chapters = STORY_CHAPTERS[story["version"]]
        chapter = chapters[story["chapter"]]
        if chapter_id != chapter.id:
            raise ActionError("That chapter is not your current quest")
        if any(story["progress"][o.key] < o.target for o in chapter.objectives):
            raise ActionError("Complete the chapter objectives first")
        story["chapter"] += 1
        self.world._emit("story_chapter_completed", actor_id, chapter.id, chapter.title)
        return {"completed": chapter.id, "finished": story["chapter"] == len(chapters)}

    def view(self, actor_id):
        story = self.world.state.stories.get(actor_id)
        if story and story["version"] in TUTORIAL_VERSIONS:
            return self.tutorial.view(actor_id)
        if story is None:
            return {"status": "available", "title": "The Fallen Star", "total": len(STORY_CHAPTERS[STORY_ID]), "available_count": 1}
        chapters = STORY_CHAPTERS[story["version"]]
        index = story["chapter"]
        current = chapters[index] if index < len(chapters) else None
        return {"status": "active" if current else "complete",
                "title": "The Fallen Star", "completed": index, "total": len(chapters), "available_count": int(current is not None),
                "current": None if current is None else {
                    "id": current.id, "title": current.title, "text": current.text,
                    "conclusion": current.conclusion, "button": current.button,
                    "objectives": [{"label": o.label, "target": o.target,
                                    "progress": story["progress"][o.key], "page": o.page}
                                   for o in current.objectives],
                    "ready": all(story["progress"][o.key] >= o.target for o in current.objectives),
                },
                "journal": [{"id": ch.id, "chapter": number, "title": ch.title, "conclusion": ch.conclusion,
                             "lore_title": ch.lore_title, "lore": ch.lore}
                            for number, ch in enumerate(chapters[:index], 1)]}

    def assert_valid(self):
        for actor_id, story in self.world.state.stories.items():
            if type(story) is dict and story.get("version") in TUTORIAL_VERSIONS:
                if actor_id not in self.world.actors or self.world.actors[actor_id].kind != "human":
                    raise AssertionError("Invalid tutorial actor")
                self.tutorial.assert_valid(story)
                continue
            if (actor_id not in self.world.actors or self.world.actors[actor_id].kind != "human"
                    or type(story) is not dict or set(story) != {"version", "chapter", "progress"}
                    or story["version"] not in STORY_CHAPTERS or type(story["chapter"]) is not int
                    or not 0 <= story["chapter"] <= len(STORY_CHAPTERS[story["version"]])
                    or type(story["progress"]) is not dict
                    or set(story["progress"]) != set(STORY_TARGETS[story["version"]])
                    or any(type(v) is not int or not 0 <= v <= STORY_TARGETS[story["version"]][k]
                           for k, v in story["progress"].items())
                    or any(story["progress"][o.key] < o.target
                           for ch in STORY_CHAPTERS[story["version"]][:story["chapter"]] for o in ch.objectives)):
                raise AssertionError("Invalid story progression")
