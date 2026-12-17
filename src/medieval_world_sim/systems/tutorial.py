"""Explicit accept/complete quests, a bounded event-driven tutorial and reserved rewards."""
from ..content.tutorial import (TUTORIAL_ID, TUTORIAL_VERSIONS, STAGES_BY_VERSION,
                                QUESTS_BY_VERSION, QUEST_STAGE_BY_VERSION, REWARD_BY_VERSION,
                                OPENING_SCENES_BY_VERSION, DIALOGUE_BY_VERSION, DIALOGUE_VERSIONS, village_position,
                                FIREWOOD_HEX, firewood_hex, thief_hex, THIEF_SITE_ID, at_alderwick,
                                ROUTE_VERSIONS, CURRENT_RULE_VERSIONS, PREVIOUS_TUTORIAL_ID, V6_TEXT, TUTORIAL_TEXT,
                                STOLEN_POUCH, QUEST_ITEM_NAMES)
from ..errors import ActionError


def writing(version):
    return TUTORIAL_TEXT if version == TUTORIAL_ID else V6_TEXT if version == PREVIOUS_TUTORIAL_ID else {}


class Tutorial:
    def __init__(self, world):
        self.world = world
        self.legacy_gathering = False

    def enroll(self, actor_id, version):
        quests = QUESTS_BY_VERSION[version]
        story = self.world.state.stories[actor_id] = {
            "version": version, "stage": 0, "reserve": REWARD_BY_VERSION[version],
            "quests": {q.id: {"status": "locked", "counts": {o.key: 0 for o in q.objectives}}
                       for q in quests.values()},
        }
        if version == TUTORIAL_ID:
            story["quest_items"] = {}
        self.world.state.initial_gold += story["reserve"]
        if version in DIALOGUE_VERSIONS:
            story["dialogue"] = "unopened"
            actor = self.world._actor(actor_id)
            actor.hp = actor.max_hp // 2
            actor.stamina = actor.max_stamina // 2
            actor.magic.mana = 0
        self._open(story)

    @staticmethod
    def _open(story):
        stages = STAGES_BY_VERSION[story["version"]]
        if story["stage"] < len(stages):
            for q in stages[story["stage"]]:
                if story["version"] in CURRENT_RULE_VERSIONS and q.id == "letter" and story["quests"]["training"]["status"] != "completed":
                    continue
                story["quests"][q.id]["status"] = "available"

    def state(self, actor_id):
        story = self.world.state.stories.get(actor_id)
        if not story or story["version"] not in TUTORIAL_VERSIONS:
            return None
        return story

    def _quest(self, actor_id, quest_id, status):
        story = self.state(actor_id)
        if not story or type(quest_id) is not str or quest_id not in story["quests"]:
            raise ActionError("Unknown quest")
        entry = story["quests"][quest_id]
        if entry["status"] != status:
            raise ActionError("That quest is not " + status)
        return story, QUESTS_BY_VERSION[story["version"]][quest_id], entry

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
        if q.id == "thief" and story["version"] in ROUTE_VERSIONS:
            message = (writing(story["version"])["quests"]["thief"]["reward_message"]
                       if story["version"] in CURRENT_RULE_VERSIONS else "You received a rusty dagger.")
            return {"quest_id": q.id, "reward_message": message}
        return {"quest_id": q.id}

    def interact(self, actor_id, quest_id):
        story, q, entry = self._quest(actor_id, quest_id, "accepted")
        actor = self.world._actor(actor_id)
        if not self._local(actor, q):
            raise ActionError("Return to the quest location first")
        if q.id == "shelter" and story["version"] in DIALOGUE_VERSIONS:
            raise ActionError("Respond to Elin to continue the conversation")
        key = {"shelter": "innkeeper", "letter": "waykeeper",
               "armory": "armory", "guilds": "guild"}.get(q.id)
        if key is None or entry["counts"][key]:
            raise ActionError("No conversation is available")
        entry["counts"][key] = 1
        return {"quest_id": q.id}

    def dialogue(self, actor_id, choice):
        story, q, entry = self._quest(actor_id, "shelter", "accepted")
        actor = self.world._actor(actor_id)
        if story["version"] not in DIALOGUE_VERSIONS or not self._local(actor, q) or self._in_combat(actor_id):
            raise ActionError("No conversation is available here")
        if type(choice) is not str:
            raise ActionError("Choose a dialogue response")
        current = story["dialogue"]
        options = {value: destination for value, _, destination in DIALOGUE_BY_VERSION[story["version"]][current][1]}
        if choice not in options:
            raise ActionError("That response is not available")
        story["dialogue"] = options[choice]
        if story["dialogue"] == "welcome":
            entry["counts"]["innkeeper"] = 1
        return {"dialogue": story["dialogue"]}

    def _in_combat(self, actor_id):
        return (bool(self.world.caravans.battle_for(actor_id)) or
                any(actor_id in (d.attacker_id, d.defender_id, *d.assistants)
                    for d in self.world.state.duels.values()))

    def quest_items(self, actor_id):
        story = self.state(actor_id)
        return dict(story.get("quest_items", {})) if story else {}

    def award_encounter_items(self, actor_id, drops):
        """Protected quest loot, separate from tradable cargo and production."""
        story = self.state(actor_id)
        if not story or story["version"] != TUTORIAL_ID:
            return []
        awarded = []
        for item in drops:
            if item == STOLEN_POUCH and self.thief_available(actor_id) and not story["quest_items"].get(item):
                story["quest_items"][item] = 1
                awarded.append({"item": item, "name": QUEST_ITEM_NAMES[item], "quantity": 1})
                self.world._emit("quest_item_received", actor_id, item, QUEST_ITEM_NAMES[item], 1)
        return awarded

    def _progress(self, actor, entry, o, q):
        key = o.key
        if key == "village":
            wood_target = next((objective.target for objective in q.objectives if objective.key == "wood"), 0)
            return int(at_alderwick(self.world, actor) and
                       min(entry["counts"].get("wood", 0), actor.inventory.get("timber", 0)) >= wood_target
                       and entry["counts"].get("thief", 1)
                       and (q.id != "thief" or self.state(actor.id)["version"] != TUTORIAL_ID
                            or self.quest_items(actor.id).get(STOLEN_POUCH, 0)))
        if key == "city":
            return int(actor.destination is None and actor.wilderness_hex is None and actor.city == "crownreach")
        if key == "wood":
            return min(entry["counts"][key], actor.inventory.get("timber", 0))
        if key == "weapon":
            return int("weapon" in actor.equipped or "secondary" in actor.equipped)
        return entry["counts"][key]

    def complete(self, actor_id, quest_id):
        existing = self.state(actor_id)
        narrative = bool(existing and existing["version"] == TUTORIAL_ID and quest_id == "oath"
                         and existing["quests"]["oath"]["status"] == "available")
        story, q, entry = self._quest(actor_id, quest_id, "available" if narrative else "accepted")
        actor = self.world._actor(actor_id)
        if not self._local(actor, q) or any(self._progress(actor, entry, o, q) < o.target for o in q.objectives):
            raise ActionError("Complete the objectives and return to the quest giver")
        if q.id == "firewood":
            actor.inventory["timber"] -= next(o.target for o in q.objectives if o.key == "wood")
            if not actor.inventory["timber"]:
                del actor.inventory["timber"]
        removed_message = None
        if q.id == "thief" and story["version"] == TUTORIAL_ID:
            del story["quest_items"][STOLEN_POUCH]
            self.world._emit("quest_item_returned", actor_id, STOLEN_POUCH, QUEST_ITEM_NAMES[STOLEN_POUCH], 1)
            removed_message = "The stolen coin pouch was removed from your inventory."
        if q.id == "shelter" and story["version"] in DIALOGUE_VERSIONS:
            if self._in_combat(actor_id):
                raise ActionError("Finish combat before resting")
            # A scripted, once-only night. Never advance the shared realm clock.
            actor.hp = actor.max_hp
            actor.stamina = actor.max_stamina
        if q.id == "letter" and story["version"] in ROUTE_VERSIONS:
            from ..core.exploration import reveal_route_to_city
            reveal_route_to_city(self.world, actor, "crownreach")
        if q.gold:
            story["reserve"] -= q.gold
            actor.gold += q.gold
        entry["status"] = "completed"
        if q.id == "training" and story["version"] in CURRENT_RULE_VERSIONS:
            story["quests"]["letter"]["status"] = "available"
        self.world._emit("quest_completed", actor_id, q.id, q.title, q.conclusion, q.gold)
        stages = STAGES_BY_VERSION[story["version"]]
        if all(story["quests"][x.id]["status"] == "completed" for x in stages[story["stage"]]):
            story["stage"] += 1
            self._open(story)
        return {"completed": q.id, "finished": story["stage"] == len(stages),
                **({"removed_message": removed_message} if removed_message else {})}

    def firewood_reserve(self, actor_id, x, y):
        """Personal shortfall at the suggested deposit, bounded by quest credit."""
        if self.legacy_gathering:
            return 0
        story = self.state(actor_id)
        if not story or (x, y) != firewood_hex(story["version"]):
            return 0
        entry = story["quests"]["firewood"]
        if entry["status"] != "accepted":
            return 0
        target = next(o.target for o in QUESTS_BY_VERSION[story["version"]]["firewood"].objectives
                      if o.key == "wood")
        return target - entry["counts"]["wood"]

    def activate_gathering(self):
        """One-time replay cutover: repair timber credit for unfinished quests.

        Scan only while upgrading an old journal, not during normal actions.
        Preserve historical completions, consumed items and event IDs.
        """
        self.legacy_gathering = False
        pending = {aid: 0 for aid in self.world.state.stories
                   if self.state(aid) and self.state(aid)["quests"]["firewood"]["status"] == "accepted"}
        if not pending:
            return
        for event in reversed(self.world.events):
            data = event.data
            aid = data.get("actor_id")
            if aid not in pending:
                continue
            if event.kind in ("wilderness_gathered", "gathered") and data["item"] == "timber":
                pending[aid] += data["quantity"]
            elif event.kind == "quest_accepted" and data["quest_id"] == "firewood":
                story = self.state(aid)
                target = next(o.target for o in QUESTS_BY_VERSION[story["version"]]["firewood"].objectives
                              if o.key == "wood")
                counts = story["quests"]["firewood"]["counts"]
                counts["wood"] = min(target, max(counts["wood"], pending.pop(aid)))
                if not pending:
                    break

    def observe(self, kind, data):
        story = self.state(data.get("actor_id"))
        if not story or story["stage"] >= len(STAGES_BY_VERSION[story["version"]]):
            return
        actor = self.world._actor(data["actor_id"])
        if kind in ("wilderness_gathered", "gathered") and data["item"] == "timber":
            if self.legacy_gathering and (kind != "wilderness_gathered" or
                    (story["version"] in CURRENT_RULE_VERSIONS and actor.wilderness_hex != FIREWOOD_HEX)):
                return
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
        for q in STAGES_BY_VERSION[story["version"]][story["stage"]]:
            entry = story["quests"][q.id]
            if entry["status"] == "accepted":
                for o in q.objectives:
                    if o.key == key:
                        entry["counts"][key] = min(o.target, entry["counts"][key] + gained)

    def thief_available(self, actor_id):
        story = self.state(actor_id)
        return bool(story and story["quests"]["thief"]["status"] == "accepted"
                    and not story["quests"]["thief"]["counts"]["thief"])

    def _guide(self, actor, q, entry, objectives, version):
        if entry["status"] == "available":
            if not self._local(actor, q) and not (q.id == "road" and at_alderwick(self.world, actor)):
                return "world"
            return "cityhall"
        for o, projected in zip(q.objectives, objectives):
            if projected["progress"] >= o.target:
                continue
            if o.key == "wood":
                if actor.destination or actor.wilderness_hex is None:
                    return "world"
                x, y = actor.wilderness_hex
                if any(s.kind == "village" and (s.x, s.y) == (x, y) for s in self.world.geography.sites):
                    return "world"
                tile = self.world.geography.tile(x, y)
                # The marked woods are a suggestion, not an objective restriction.
                return "gathering" if (self.firewood_reserve(actor.id, x, y)
                                       or self.world.wilderness._available(tile, "timber")) else "world"
            if o.key == "thief":
                return "cityhall" if actor.wilderness_hex == thief_hex(version) and not actor.destination else "world"
            if o.page in ("tavern", "training-yard") and not at_alderwick(self.world, actor):
                return "world"
            return o.page
        return "cityhall" if self._local(actor, q) else "world"

    def view(self, actor_id):
        story = self.state(actor_id)
        actor = self.world._actor(actor_id)
        index = story["stage"]
        stages = STAGES_BY_VERSION[story["version"]]
        quests = QUESTS_BY_VERSION[story["version"]]
        version = story["version"]
        revised = version in DIALOGUE_VERSIONS
        current = []
        if index < len(stages):
            for q in stages[index]:
                entry = story["quests"][q.id]
                if entry["status"] in ("completed", "locked"):
                    continue
                objectives = [{"key": o.key, "label": o.label, "page": o.page,
                               "target": o.target, "progress": self._progress(actor, entry, o, q)
                               if entry["status"] == "accepted" else 0} for o in q.objectives]
                local = self._local(actor, q)
                ready = entry["status"] == "accepted" and local and all(o["progress"] >= o["target"] for o in objectives)
                guide = self._guide(actor, q, entry, objectives, version)
                if revised and local and ((q.id == "firewood" and entry["status"] == "available")
                                            or (q.id == "shelter" and entry["status"] == "accepted")):
                    guide = "tavern"
                map_target = None
                if guide == "world" and not actor.destination:
                    if q.id == "road":
                        town = self.world.geography_settlements["crownreach"]
                        map_target = [town.x, town.y]
                    elif q.id == "firewood" and entry["status"] == "accepted" and objectives[0]["progress"] < objectives[0]["target"]:
                        map_target = list(firewood_hex(version))
                    elif q.id == "thief" and entry["status"] == "accepted" and not entry["counts"]["thief"]:
                        map_target = list(thief_hex(version))
                    elif q.location == "village":
                        map_target = list(village_position(self.world))
                copy = writing(version).get("quests", {}).get(q.id, {})
                current.append({"id": q.id, "title": q.title, "text": q.text, "status": entry["status"],
                                "conclusion": q.conclusion, "objectives": objectives, "ready": ready,
                                "guide": guide, "map_target": map_target, "gold": q.gold,
                                "can_accept": local or (q.id == "road" and at_alderwick(self.world, actor)),
                                "interact_page": {"shelter":"tavern","letter":"tavern","armory":"armory","guilds":"guilds"}.get(q.id),
                                **({"interaction": copy["interaction"].copy()} if "interaction" in copy else {}),
                                **({"continue_only": True} if version == TUTORIAL_ID and q.id == "oath" else {}),
                                **({"encounter": copy["encounter"].copy()} if "encounter" in copy else {}),
                                **({"interaction_button": copy["interaction_button"]} if "interaction_button" in copy else {}),
                                "can_interact": entry["status"] == "accepted" and local and
                                    any(o["key"] in ("innkeeper","waykeeper","armory","guild") and not o["progress"] for o in objectives),
                                "can_fight": q.id == "thief" and self.thief_available(actor_id) and
                                    actor.wilderness_hex == thief_hex(version) and not actor.destination and
                                    ("weapon" in actor.equipped or "secondary" in actor.equipped) and actor.hp > 0 and actor.defeated_until is None
                                    and actor.stamina >= 20 and not self.world.encounters.cooldown(actor_id, THIEF_SITE_ID)})
        dialogue = None
        if revised and any(q["id"] == "shelter" and q["status"] == "accepted" and q["guide"] == "tavern" for q in current):
            node = story["dialogue"]
            line, options = DIALOGUE_BY_VERSION[version][node]
            dialogue = {"node": node, "text": line, "options": [{"id": value, "label": label} for value, label, _ in options]}
        return {"version": story["version"], "status": "active" if current else "complete",
                "title": writing(version).get("story_title", "The Fallen Star"),
                "chapter": index + 1, "total": len(stages),
                "completed": sum(e["status"] == "completed" for e in story["quests"].values()),
                "available_count": sum(q["status"] == "available" for q in current),
                "active_count": sum(q["status"] == "accepted" for q in current),
                "current": current[0] if current else None, "quests": current,
                **({"dialogue": dialogue} if revised else {}),
                **({"opening_scenes": list(OPENING_SCENES_BY_VERSION[version])}
                   if revised and story["quests"]["shelter"]["status"] == "available" else {}),
                "hidden_pages": (["training-yard"] if index < 3 else []) +
                                (["magic", "guilds"] if index < 5 else []),
                **({"ending": {"title": quests["oath"].title, "text": writing(version)["quests"]["oath"]["ending"]}}
                   if version in CURRENT_RULE_VERSIONS and not current else {}),
                "journal": [{"id": q.id, "chapter": number, "title": q.title,
                             "conclusion": q.conclusion}
                            for number, stage in enumerate(stages, 1) for q in stage
                            if story["quests"][q.id]["status"] == "completed"]}

    def assert_valid(self, story):
        version = story["version"]
        quests = QUESTS_BY_VERSION[version]
        stages = STAGES_BY_VERSION[version]
        fields = {"version", "stage", "reserve", "quests"}
        if version in DIALOGUE_VERSIONS:
            fields.add("dialogue")
            assert story["dialogue"] in DIALOGUE_BY_VERSION[version]
            assert (story["dialogue"] == "welcome") == bool(story["quests"]["shelter"]["counts"]["innkeeper"])
        if version == TUTORIAL_ID:
            fields.add("quest_items")
            thief = story["quests"]["thief"]
            expected = {STOLEN_POUCH: 1} if thief["status"] == "accepted" and thief["counts"]["thief"] else {}
            assert story["quest_items"] == expected
        assert set(story) == fields
        assert type(story["stage"]) is int and 0 <= story["stage"] <= len(stages)
        assert set(story["quests"]) == set(quests)
        assert type(story["reserve"]) is int and story["reserve"] == REWARD_BY_VERSION[version] - sum(
            q.gold for q in quests.values() if story["quests"][q.id]["status"] == "completed")
        for qid, entry in story["quests"].items():
            stage = QUEST_STAGE_BY_VERSION[version][qid]
            allowed = {"completed"} if stage < story["stage"] else {"locked"} if stage > story["stage"] else {"available", "accepted", "completed"}
            if version in CURRENT_RULE_VERSIONS and qid == "letter" and stage == story["stage"] and story["quests"]["training"]["status"] != "completed":
                allowed = {"locked"}
            assert set(entry) == {"status", "counts"} and entry["status"] in allowed
            targets = {o.key: o.target for o in quests[qid].objectives}
            assert set(entry["counts"]) == set(targets)
            assert all(type(v) is int and 0 <= v <= targets[k] for k,v in entry["counts"].items())
