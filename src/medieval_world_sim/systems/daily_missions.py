"""One optional, private mission per Oathmere day; progress comes from game events."""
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


class DailyMissions:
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
