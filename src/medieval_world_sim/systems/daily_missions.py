"""Private daily missions; deterministic issuance and event-driven progress."""
from __future__ import annotations

from ..content.encounters import enemy_site
from ..content.magic_tree import NODES
from ..content.tutorial import THIEF_SITE_ID, TUTORIAL_VERSIONS
from ..errors import ActionError

DAY_MINUTES = 1440
MISSIONS = {
    "patrol": ("Frontier Patrol", "Win two wilderness encounters through the Bounty Board.", 2, 30),
    "arcane": ("Arcane Hunt", "Win a bounty encounter after damaging the enemy with a spell.", 1, 30),
    "arena": ("Arena Trial", "Defeat three opponents in the Gauntlet.", 3, 30),
}
DAMAGE_SCHOOLS = {"elemental", "alchemy", "enchantment", "divination"}


class LegacyDailyMissions:
    def __init__(self, world):
        self.world = world

    @property
    def day(self):
        return self.world.minute // DAY_MINUTES

    def _current(self, actor_id):
        entry = self.world.state.daily_missions.get(actor_id)
        return entry if entry and entry["day"] == self.day else None

    def _unlocked(self, actor, story_status=None):
        story = self.world.state.stories.get(actor.id, {})
        # Existing characters with optional legacy stories need not replay them.
        in_tutorial = story.get("version") in TUTORIAL_VERSIONS and (
            story_status or self.world.story_system.view(actor.id)["status"]) == "active"
        return (self.world.state.combat_attributes_v2 and actor.kind == "human"
                and actor.lineage_selected and actor.progression.combat_allocated and not in_tutorial)

    def _arcane_available(self, actor):
        return any(node.school in DAMAGE_SCHOOLS and self.world.magic_system._castable(actor, node)
                   for node in NODES.values() if node.id in actor.magic.unlocked)

    def _offer(self, actor, mission_id):
        title, description, target, gold = MISSIONS[mission_id]
        reason = ("Master a damaging combat spell first" if mission_id == "arcane" and
                  not self._arcane_available(actor) else
                  "You have already entered the Gauntlet today" if mission_id == "arena" and
                  self.world.arena_system.cooldown_until(actor.id) > self.world.minute else
                  "The local treasury cannot fund this mission" if self.world.cities[actor.city].gold < gold else "")
        return {"id": mission_id, "title": title, "description": description, "target": target,
                "gold": gold, "available": not reason, "unavailable_reason": reason}

    def view(self, actor_id, story_status=None):
        actor = self.world._actor(actor_id)
        entry = self._current(actor_id)
        if entry is None and not self._unlocked(actor, story_status):
            return {"status": "locked"}
        view = {"day": self.day, "reset_minute": (self.day + 1) * DAY_MINUTES}
        if entry is None:
            return {**view, "status": "available",
                    "offers": [self._offer(actor, mission_id) for mission_id in MISSIONS]}
        mission = self._offer(actor, entry["mission"])
        mission["available"], mission["unavailable_reason"] = True, ""
        status = ("claimed" if entry["claimed"] else
                  "ready" if entry["progress"] == mission["target"] else "active")
        return {**view, "status": status, "mission": mission, "progress": entry["progress"]}

    def _check_day(self, day):
        if type(day) is not int or day != self.day:
            raise ActionError("Today's missions have changed. Refresh and try again.")

    def accept(self, actor_id, mission_id, day):
        self._check_day(day)
        actor = self.world._actor(actor_id)
        if not self._unlocked(actor):
            raise ActionError("Finish the introductory story to unlock daily missions")
        if self._current(actor_id) is not None:
            raise ActionError("You have already selected today's mission")
        if type(mission_id) is not str or mission_id not in MISSIONS:
            raise ActionError("Unknown daily mission")
        if any(actor_id in (duel.attacker_id, duel.defender_id, *duel.assistants)
               for duel in self.world.state.duels.values()):
            raise ActionError("Finish your current combat before accepting a mission")
        offer = self._offer(actor, mission_id)
        if not offer["available"]:
            raise ActionError(offer["unavailable_reason"])
        city = self.world.cities[actor.city]
        city.gold -= offer["gold"]
        self.world.state.daily_missions[actor_id] = {
            "day": day, "mission": mission_id, "progress": 0,
            "magic_site": None, "claimed": False, "city": actor.city, "escrow": offer["gold"],
        }
        self.world._emit("daily_mission_accepted", actor_id, mission_id, offer["title"], day)
        return {"mission": mission_id}

    def claim(self, actor_id, day):
        self._check_day(day)
        actor = self.world._actor(actor_id)
        entry = self._current(actor_id)
        if not entry or entry["claimed"]:
            raise ActionError("No unclaimed daily mission")
        title, _, target, gold = MISSIONS[entry["mission"]]
        if entry["progress"] != target:
            raise ActionError("Complete your mission objectives first")
        actor.gold += entry["escrow"]
        entry["escrow"] = 0
        entry["claimed"] = True
        self.world._emit("daily_mission_completed", actor_id, entry["mission"], title, day, gold)
        return {"gold": gold, "title": title}

    def observe(self, kind, data):
        # Do not scan encounter history or mutate state on reads. The committed
        # action receipt and journal replay carry the exact same event progress.
        if kind not in ("duel_started", "duel_round", "encounter_finished", "gauntlet_bout_won"):
            return
        actor_id = data.get("actor_id") if kind in ("encounter_finished", "gauntlet_bout_won") else data.get("attacker_id")
        entry = self._current(actor_id)
        if entry is None or entry["claimed"]:
            return
        mission = entry["mission"]
        target = MISSIONS[mission][2]
        if entry["progress"] >= target:
            return
        if kind == "gauntlet_bout_won":
            if mission == "arena":
                entry["progress"] += 1
        elif kind == "duel_started":
            entry["magic_site"] = None
        elif kind == "duel_round":
            site = enemy_site(data.get("defender_id"))
            if mission == "arcane" and site and site != THIEF_SITE_ID and data["move"] == "cast" and data["damage"] > 0:
                entry["magic_site"] = site
        else:
            site = data["site_id"]
            if (site != THIEF_SITE_ID and data["outcome"] == "won"
                    and (mission == "patrol" or (mission == "arcane" and entry["magic_site"] == site))):
                entry["progress"] += 1
            entry["magic_site"] = None

    def settle(self):
        """At world midnight return unclaimed funds and clear the old day."""
        for actor_id, entry in list(self.world.state.daily_missions.items()):
            if entry["day"] < self.day:
                self.world.cities[entry["city"]].gold += entry["escrow"]
                del self.world.state.daily_missions[actor_id]

    def assert_valid(self):
        for actor_id, entry in self.world.state.daily_missions.items():
            actor = self.world.actors.get(actor_id)
            if (actor is None or actor.kind != "human" or type(entry) is not dict
                    or set(entry) != {"day", "mission", "progress", "magic_site", "claimed", "city", "escrow"}
                    or type(entry["city"]) is not str or entry["city"] not in self.world.cities
                    or type(entry["day"]) is not int or not 0 <= entry["day"] <= self.day
                    or type(entry["mission"]) is not str or entry["mission"] not in MISSIONS
                    or type(entry["progress"]) is not int
                    or not 0 <= entry["progress"] <= MISSIONS[entry["mission"]][2]
                    or type(entry["claimed"]) is not bool
                    or type(entry["escrow"]) is not int
                    or entry["escrow"] != (0 if entry["claimed"] else MISSIONS[entry["mission"]][3])
                    or (entry["claimed"] and entry["progress"] != MISSIONS[entry["mission"]][2])
                    or (entry["magic_site"] is not None and (entry["mission"] != "arcane" or
                        type(entry["magic_site"]) is not str or entry["magic_site"] == THIEF_SITE_ID))):
                raise AssertionError("Invalid daily mission")


CAPACITY = 3
QUEUE_MISSIONS = {
    "frontier": ("Frontier Patrol", "Defeat two opponents in bounty encounters or the Gauntlet.", 2, 30),
    "supplies": ("Supplies for the Road", "Gather four resources in the wilderness.", 4, 30),
    "arena": MISSIONS["arena"],
}
QUEUE_ORDER = tuple(QUEUE_MISSIONS)


def escrow_rows(missions):
    """Yield reserved gold for either format, also during historical replay."""
    for actor_id, record in missions.items():
        for entry in record.get("entries", [record]):
            if entry["escrow"]:
                yield actor_id, entry["city"], entry["escrow"]


class DailyMissions(LegacyDailyMissions):
    """A single persistent queue; an issue day is the identity of a mission.

    The old rules remain available solely for deterministic journal replay.
    Already accepted missions retain their original objective and reward.
    """
    legacy_rules = False

    @staticmethod
    def _definition(entry):
        return (MISSIONS if entry["legacy"] else QUEUE_MISSIONS)[entry["mission"]]

    def _fill(self, queue):
        # A full queue consumes the day's opportunity, not a future slot.
        slots = min(CAPACITY - len(queue["entries"]), self.day - queue["last_day"])
        for offset in range(1, slots + 1):
            mission = QUEUE_ORDER[queue["next_index"] % len(QUEUE_ORDER)]
            queue["entries"].append({
                "day": queue["last_day"] + offset, "mission": mission,
                "progress": 0, "magic_site": None, "accepted": False,
                "city": None, "escrow": 0, "legacy": False,
            })
            queue["next_index"] += 1
        queue["last_day"] = self.day
        return queue

    def _new_queue(self):
        return self._fill({"last_day": self.day - 1, "next_index": 0, "entries": []})

    def unlock(self, actor_id):
        if self.legacy_rules:
            return
        actor = self.world.actors.get(actor_id)
        if actor and actor_id not in self.world.state.daily_missions and self._unlocked(actor):
            self.world.state.daily_missions[actor_id] = self._new_queue()

    def activate(self):
        """Convert old saves at the exact rules cutover, without moving gold."""
        self.legacy_rules = False
        for actor_id, old in list(self.world.state.daily_missions.items()):
            if "entries" in old:
                continue
            entries = []
            if not old["claimed"]:
                entries.append({
                    **{k: v for k, v in old.items() if k != "claimed"},
                    "accepted": True, "legacy": True,
                })
            self.world.state.daily_missions[actor_id] = self._fill({
                "last_day": old["day"], "next_index": 0, "entries": entries,
            })
        for actor_id in self.world.actors:
            self.unlock(actor_id)

    def _offer_entry(self, actor, entry):
        title, description, target, gold = self._definition(entry)
        accepted = entry["accepted"]
        reason = ("The local treasury cannot fund this mission"
                  if not accepted and self.world.cities[actor.city].gold < gold else "")
        return {
            "day": entry["day"], "id": entry["mission"], "title": title,
            "description": description, "target": target, "gold": gold,
            "progress": entry["progress"], "available": not reason,
            "unavailable_reason": reason,
            "status": ("ready" if entry["progress"] == target else "active") if accepted else "available",
        }

    def view(self, actor_id, story_status=None):
        if self.legacy_rules:
            return super().view(actor_id, story_status)
        actor = self.world._actor(actor_id)
        if not self._unlocked(actor, story_status):
            return {"status": "locked"}
        queue = self.world.state.daily_missions.get(actor_id)
        # Read-only fallback for an already eligible actor without a queue.
        if queue is None:
            queue = self._new_queue()
        missions = [self._offer_entry(actor, entry) for entry in queue["entries"]]
        return {"status": "open", "day": self.day,
                "reset_minute": (self.day + 1) * DAY_MINUTES, "capacity": CAPACITY,
                "missions": missions,
                "available_count": sum(m["status"] == "available" for m in missions),
                "active_count": sum(m["status"] != "available" for m in missions)}

    def _entry(self, actor_id, day):
        if type(day) is not int or day < 0 or day > self.day:
            raise ActionError("Invalid mission assignment")
        self.unlock(actor_id)
        queue = self.world.state.daily_missions.get(actor_id)
        entry = next((e for e in queue["entries"] if e["day"] == day), None) if queue else None
        if entry is None:
            raise ActionError("That daily mission is no longer available")
        return queue, entry

    def accept(self, actor_id, mission_id, day):
        if self.legacy_rules:
            return super().accept(actor_id, mission_id, day)
        actor = self.world._actor(actor_id)
        if not self._unlocked(actor):
            raise ActionError("Finish the introductory story to unlock daily missions")
        _, entry = self._entry(actor_id, day)
        if type(mission_id) is not str or mission_id != entry["mission"]:
            raise ActionError("That is not the assigned mission")
        if entry["accepted"]:
            raise ActionError("You have already accepted this mission")
        if any(actor_id in (duel.attacker_id, duel.defender_id, *duel.assistants)
               for duel in self.world.state.duels.values()):
            raise ActionError("Finish your current combat before accepting a mission")
        offer = self._offer_entry(actor, entry)
        if not offer["available"]:
            raise ActionError(offer["unavailable_reason"])
        self.world.cities[actor.city].gold -= offer["gold"]
        entry.update(accepted=True, city=actor.city, escrow=offer["gold"])
        self.world._emit("daily_mission_accepted", actor_id, mission_id, offer["title"], day)
        return {"mission": mission_id}

    def claim(self, actor_id, day):
        if self.legacy_rules:
            return super().claim(actor_id, day)
        actor = self.world._actor(actor_id)
        queue, entry = self._entry(actor_id, day)
        title, _, target, gold = self._definition(entry)
        if not entry["accepted"] or entry["progress"] != target:
            raise ActionError("Complete your mission objectives first")
        actor.gold += entry["escrow"]
        queue["entries"].remove(entry)
        self.world._emit("daily_mission_completed", actor_id, entry["mission"], title, day, gold)
        return {"gold": gold, "title": title}

    def observe(self, kind, data):
        if self.legacy_rules:
            return super().observe(kind, data)
        if kind in ("lineage_chosen", "combat_attributes_allocated", "story_chapter_completed"):
            self.unlock(data.get("actor_id"))
            return
        if kind not in ("duel_started", "duel_round", "encounter_finished",
                        "gauntlet_bout_won", "wilderness_gathered"):
            return
        actor_id = data.get("attacker_id") if kind in ("duel_started", "duel_round") else data.get("actor_id")
        queue = self.world.state.daily_missions.get(actor_id)
        if not queue:
            return
        for entry in queue["entries"]:
            mission = entry["mission"]
            target = self._definition(entry)[2]
            if not entry["accepted"] or entry["progress"] >= target:
                continue
            if kind == "wilderness_gathered" and mission == "supplies":
                entry["progress"] = min(target, entry["progress"] + data["quantity"])
            elif kind == "gauntlet_bout_won" and mission in ("arena", "frontier"):
                entry["progress"] += 1
            elif kind == "duel_started" and mission == "arcane":
                entry["magic_site"] = None
            elif kind == "duel_round" and mission == "arcane":
                site = enemy_site(data.get("defender_id"))
                if site and site != THIEF_SITE_ID and data["move"] == "cast" and data["damage"] > 0:
                    entry["magic_site"] = site
            elif kind == "encounter_finished":
                site = data["site_id"]
                if (site != THIEF_SITE_ID and data["outcome"] == "won"
                        and (mission in ("frontier", "patrol") or
                             (mission == "arcane" and entry["magic_site"] == site))):
                    entry["progress"] += 1
                entry["magic_site"] = None

    def settle(self):
        if self.legacy_rules:
            return super().settle()
        for actor_id in self.world.actors:
            self.unlock(actor_id)
        for queue in self.world.state.daily_missions.values():
            self._fill(queue)

    def assert_valid(self):
        records = self.world.state.daily_missions
        # Checkpoints made before the cutover may still contain the old shape.
        if records and all(isinstance(q, dict) and "entries" not in q for q in records.values()):
            return super().assert_valid()
        for actor_id, queue in records.items():
            actor = self.world.actors.get(actor_id)
            if (actor is None or actor.kind != "human" or type(queue) is not dict
                    or set(queue) != {"last_day", "next_index", "entries"}
                    or type(queue["last_day"]) is not int or not 0 <= queue["last_day"] <= self.day
                    or type(queue["next_index"]) is not int or queue["next_index"] < 0
                    or type(queue["entries"]) is not list or len(queue["entries"]) > CAPACITY):
                raise AssertionError("Invalid daily mission queue")
            days = set()
            for entry in queue["entries"]:
                if (type(entry) is not dict or set(entry) != {"day", "mission", "progress", "magic_site",
                        "accepted", "city", "escrow", "legacy"}
                        or type(entry["legacy"]) is not bool or type(entry["accepted"]) is not bool
                        or type(entry["day"]) is not int or not 0 <= entry["day"] <= queue["last_day"]
                        or entry["day"] in days
                        or type(entry["mission"]) is not str
                        or entry["mission"] not in (MISSIONS if entry["legacy"] else QUEUE_MISSIONS)
                        or (entry["legacy"] and not entry["accepted"])):
                    raise AssertionError("Invalid daily mission assignment")
                days.add(entry["day"])
                _, _, target, gold = self._definition(entry)
                if (type(entry["progress"]) is not int or not 0 <= entry["progress"] <= target
                        or type(entry["escrow"]) is not int
                        or (entry["accepted"] and (type(entry["city"]) is not str or
                            entry["city"] not in self.world.cities or entry["escrow"] != gold))
                        or (not entry["accepted"] and (entry["city"] is not None or
                            entry["escrow"] != 0 or entry["progress"] != 0))
                        or (entry["magic_site"] is not None and (entry["mission"] != "arcane" or
                            type(entry["magic_site"]) is not str or entry["magic_site"] == THIEF_SITE_ID))):
                    raise AssertionError("Invalid daily mission progress or escrow")
