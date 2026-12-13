"""Explicit accept/complete quests, a bounded event-driven tutorial and reserved rewards."""
from ..content.tutorial import (TUTORIAL_ID, STAGES, QUESTS, QUEST_STAGE, village_position,
                                STARTING_QUEST_GOLD, THIEF_HEX, THIEF_SITE_ID, at_alderwick)
from ..errors import ActionError


class Tutorial:
    def __init__(self, world):
        self.world = world

    def enroll(self, actor_id):
        self.world.state.stories[actor_id] = {
            "version": TUTORIAL_ID, "stage": 0, "reserve": STARTING_QUEST_GOLD,
            "quests": {q.id: {"status": "locked", "counts": {o.key: 0 for o in q.objectives}}
                       for q in QUESTS.values()},
        }
        self.world.state.initial_gold += STARTING_QUEST_GOLD
        self._open(self.world.state.stories[actor_id])

    @staticmethod
    def _open(story):
        if story["stage"] < len(STAGES):
            for q in STAGES[story["stage"]]:
                story["quests"][q.id]["status"] = "available"

    def state(self, actor_id):
        story = self.world.state.stories.get(actor_id)
        if not story or story["version"] != TUTORIAL_ID:
            return None
        return story

    def _quest(self, actor_id, quest_id, status):
        story = self.state(actor_id)
        if not story or type(quest_id) is not str or quest_id not in QUESTS:
            raise ActionError("Unknown quest")
        entry = story["quests"][quest_id]
        if entry["status"] != status:
            raise ActionError("That quest is not " + status)
        return story, QUESTS[quest_id], entry

    def _local(self, actor, quest):
        if actor.destination or actor.hp <= 0 or actor.defeated_until is not None:
            return False
        if quest.location == "village":
            return at_alderwick(self.world, actor)
        return actor.wilderness_hex is None and actor.city == "crownreach"

    def accept(self, actor_id, quest_id):
        story, q, entry = self._quest(actor_id, quest_id, "available")
        actor = self.world._actor(actor_id)
        # The road quest is offered while still in Alderwick.
        if q.id == "road":
            local = at_alderwick(self.world, actor) or self._local(actor, q)
        else:
            local = self._local(actor, q)
        if not local:
            raise ActionError("Return to the quest giver first")
        entry["status"] = "accepted"
        if q.id == "rest" and actor_id in self.world.state.tavern_last_room:
            # A player who already paid for lodging need not wait a full day.
            entry["counts"]["room"] = 1
        if q.id == "thief":
            self.world._mint_gear(actor, "dagger", 10, "alderwick_quest")
        self.world._emit("quest_accepted", actor_id, q.id, q.title,
                         q.text, tuple(o.label for o in q.objectives))
        return {"quest_id": q.id}

    def interact(self, actor_id, quest_id):
        _, q, entry = self._quest(actor_id, quest_id, "accepted")
        actor = self.world._actor(actor_id)
        if not self._local(actor, q):
            raise ActionError("Return to the quest location first")
        key = {"shelter": "innkeeper", "letter": "waykeeper",
               "armory": "armory", "guilds": "guild"}.get(q.id)
        if key is None or entry["counts"][key]:
            raise ActionError("No conversation is available")
        entry["counts"][key] = 1
        return {"quest_id": q.id}

    def _progress(self, actor, entry, o):
        key = o.key
        if key == "village":
            return int(at_alderwick(self.world, actor) and (entry["counts"].get("wood", 2) >= 2) and entry["counts"].get("thief", 1))
        if key == "city":
            return int(actor.destination is None and actor.wilderness_hex is None and actor.city == "crownreach")
        if key == "wood":
            return min(entry["counts"][key], actor.inventory.get("timber", 0))
        if key == "weapon":
            return int("weapon" in actor.equipped or "secondary" in actor.equipped)
        return entry["counts"][key]

    def complete(self, actor_id, quest_id):
        story, q, entry = self._quest(actor_id, quest_id, "accepted")
        actor = self.world._actor(actor_id)
        if not self._local(actor, q) or any(self._progress(actor, entry, o) < o.target for o in q.objectives):
            raise ActionError("Complete the objectives and return to the quest giver")
        if q.id == "firewood":
            actor.inventory["timber"] -= 2
            if not actor.inventory["timber"]:
                del actor.inventory["timber"]
        if q.gold:
            story["reserve"] -= q.gold
            actor.gold += q.gold
        entry["status"] = "completed"
        self.world._emit("quest_completed", actor_id, q.id, q.title, q.conclusion, q.gold)
        if all(story["quests"][x.id]["status"] == "completed" for x in STAGES[story["stage"]]):
            story["stage"] += 1
            self._open(story)
        return {"completed": q.id, "finished": story["stage"] == len(STAGES)}

    def observe(self, kind, data):
        story = self.state(data.get("actor_id"))
        if not story or story["stage"] >= len(STAGES):
            return
        actor = self.world._actor(data["actor_id"])
        if kind == "wilderness_gathered" and data["item"] == "timber":
            key, gained = "wood", data["quantity"]
        elif kind == "encounter_finished" and data["site_id"] == THIEF_SITE_ID and data["outcome"] == "won":
            key, gained = "thief", 1
        elif kind == "combat_trained" and at_alderwick(self.world, actor):
            key, gained = "training", data["stamina"]
        elif kind == "tavern_room_rented" and at_alderwick(self.world, actor):
            key, gained = "room", 1
        elif kind == "magic_unlocked":
            key, gained = "study", 1
        elif kind == "magic_practiced":
            key, gained = "practice", 1
        else:
            return
        for q in STAGES[story["stage"]]:
            entry = story["quests"][q.id]
            if entry["status"] == "accepted":
                for o in q.objectives:
                    if o.key == key:
                        entry["counts"][key] = min(o.target, entry["counts"][key] + gained)

    def thief_available(self, actor_id):
        story = self.state(actor_id)
        return bool(story and story["quests"]["thief"]["status"] == "accepted"
                    and not story["quests"]["thief"]["counts"]["thief"])

    def _guide(self, actor, q, entry, objectives):
        if entry["status"] == "available":
            if not self._local(actor, q) and not (q.id == "road" and at_alderwick(self.world, actor)):
                return "world"
            return "cityhall"
        for o, projected in zip(q.objectives, objectives):
            if projected["progress"] >= o.target:
                continue
            if o.key == "wood":
                return "world" if at_alderwick(self.world, actor) or actor.destination or actor.wilderness_hex is None else "gathering"
            if o.key == "thief":
                return "cityhall" if actor.wilderness_hex == THIEF_HEX and not actor.destination else "world"
            if o.page in ("tavern", "training-yard") and not at_alderwick(self.world, actor):
                return "world"
            return o.page
        return "cityhall" if self._local(actor, q) else "world"

    def view(self, actor_id):
        story = self.state(actor_id)
        actor = self.world._actor(actor_id)
        index = story["stage"]
        current = []
        if index < len(STAGES):
            for q in STAGES[index]:
                entry = story["quests"][q.id]
                if entry["status"] == "completed":
                    continue
                objectives = [{"key": o.key, "label": o.label, "page": o.page,
                               "target": o.target, "progress": self._progress(actor, entry, o)
                               if entry["status"] == "accepted" else 0} for o in q.objectives]
                local = self._local(actor, q)
                ready = entry["status"] == "accepted" and local and all(o["progress"] >= o["target"] for o in objectives)
                guide = self._guide(actor, q, entry, objectives)
                map_target = None
                if guide == "world" and not actor.destination:
                    if q.id == "road":
                        town = self.world.geography_settlements["crownreach"]
                        map_target = [town.x, town.y]
                    elif q.id == "firewood" and objectives[0]["progress"] < 2:
                        map_target = list(THIEF_HEX) if at_alderwick(self.world, actor) else None
                    elif q.id == "thief" and entry["status"] == "accepted" and not entry["counts"]["thief"]:
                        map_target = list(THIEF_HEX)
                    elif q.location == "village":
                        map_target = list(village_position(self.world))
                current.append({"id": q.id, "title": q.title, "text": q.text, "status": entry["status"],
                                "conclusion": q.conclusion, "objectives": objectives, "ready": ready,
                                "guide": guide, "map_target": map_target, "gold": q.gold,
                                "can_accept": local or (q.id == "road" and at_alderwick(self.world, actor)),
                                "interact_page": {"shelter":"tavern","letter":"tavern","armory":"armory","guilds":"guilds"}.get(q.id),
                                "can_interact": entry["status"] == "accepted" and local and
                                    any(o["key"] in ("innkeeper","waykeeper","armory","guild") and not o["progress"] for o in objectives),
                                "can_fight": q.id == "thief" and self.thief_available(actor_id) and
                                    actor.wilderness_hex == THIEF_HEX and not actor.destination and
                                    ("weapon" in actor.equipped or "secondary" in actor.equipped) and actor.hp > 0 and actor.defeated_until is None
                                    and actor.stamina >= 20 and not self.world.encounters.cooldown(actor_id, THIEF_SITE_ID)})
        return {"version": TUTORIAL_ID, "status": "active" if current else "complete",
                "title": "The Fallen Star", "chapter": index + 1, "total": len(STAGES),
                "completed": sum(e["status"] == "completed" for e in story["quests"].values()),
                "available_count": sum(q["status"] == "available" for q in current),
                "active_count": sum(q["status"] == "accepted" for q in current),
                "current": current[0] if current else None, "quests": current,
                "hidden_pages": (["training-yard"] if index < 3 else []) +
                                (["magic", "guilds"] if index < 5 else []),
                "journal": [{"title": q.title, "conclusion": q.conclusion}
                            for q in QUESTS.values() if story["quests"][q.id]["status"] == "completed"]}

    def assert_valid(self, story):
        assert set(story) == {"version", "stage", "reserve", "quests"}
        assert type(story["stage"]) is int and 0 <= story["stage"] <= len(STAGES)
        assert set(story["quests"]) == set(QUESTS)
        assert type(story["reserve"]) is int and story["reserve"] == STARTING_QUEST_GOLD - sum(
            q.gold for q in QUESTS.values() if story["quests"][q.id]["status"] == "completed")
        for qid, entry in story["quests"].items():
            stage = QUEST_STAGE[qid]
            allowed = {"completed"} if stage < story["stage"] else {"locked"} if stage > story["stage"] else {"available", "accepted", "completed"}
            assert set(entry) == {"status", "counts"} and entry["status"] in allowed
            targets = {o.key: o.target for o in QUESTS[qid].objectives}
            assert set(entry["counts"]) == set(targets)
            assert all(type(v) is int and 0 <= v <= targets[k] for k,v in entry["counts"].items())
