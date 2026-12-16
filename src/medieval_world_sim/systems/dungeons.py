"""Persistent, private solo dungeon runs using ordinary PvE combat."""
from ..content.dungeons import definition, DUNGEONS, enemy_id, enemy_room
from ..content.loot import LOOT_TABLES, roll
from ..content.tutorial import TUTORIAL_VERSIONS
from ..core.exploration import current_hex
from ..errors import ActionError
from .combat import ATTACK_STAMINA_COST

DAY = 1440


class DungeonSystem:
    def __init__(self, world):
        self.world = world
        self.loot_key = str(world.state.seed).encode()

    def _eligible(self, actor):
        w = self.world
        story = w.state.stories.get(actor.id, {})
        return (w.state.combat_attributes_v2 and actor.kind == "human" and actor.lineage_selected
                and actor.progression.combat_allocated and not (
                    story.get("version") in TUTORIAL_VERSIONS
                    and w.story_system.view(actor.id)["status"] == "active"))

    def _local(self, actor, site):
        return actor.wilderness_hex == (site.x, site.y) and current_hex(self.world, actor) == (site.x, site.y) and not actor.destination

    def _idle(self, actor):
        w = self.world
        return (actor.hp > 0 and actor.defeated_until is None and not actor.destination
                and actor.id not in w.state.caravan_escorts and actor.id not in w.state.caravan_raid_orders
                and not w.caravans.battle_for(actor.id)
                and not any(actor.id in (d.attacker_id, d.defender_id, *d.assistants) for d in w.state.duels.values()))

    def _get(self, actor_id, site_id):
        if type(site_id) is not str or site_id not in DUNGEONS:
            raise ActionError("Unknown dungeon")
        site = self.world.encounters.site(site_id, actor_id)
        spec = definition(site)
        if not spec:
            raise ActionError("Unknown dungeon")
        actor = self.world._actor(actor_id)
        if not self._eligible(actor):
            raise ActionError("Complete the introductory story to unlock dungeons")
        return actor, site, spec, self.world.state.dungeon_runs.get((actor_id, site_id))

    def _loot(self, run, spec):
        return LOOT_TABLES[spec.loot_table][run["loot_index"]]

    def _space(self, actor, drop):
        return sum(actor.inventory.values()) + len(actor.gear_ids) + drop.quantity <= self.world.housing_system.travel_cargo_limit(actor)

    def view(self, actor_id, site):
        spec = definition(site)
        actor = self.world._actor(actor_id)
        if not spec or not self._eligible(actor):
            return None
        w = self.world
        run = w.state.dungeon_runs.get((actor_id, site.id))
        day = w.minute // DAY
        status = run["status"] if run else "available"
        if status in ("failed", "claimed") and run["available_day"] <= day:
            status = "available"
        cleared = run["cleared"] if run and status != "available" else 0
        idle = self._idle(actor) and self._local(actor, site)
        drop = self._loot(run, spec) if status in ("ready", "claimed") else None
        next_room = spec.rooms[cleared] if status in ("available", "active") else None
        return {"site_id": site.id, "name": spec.name, "status": status,
                "cleared": cleared, "total": len(spec.rooms),
                "rooms": [room.name for room in spec.rooms],
                "next_enemy": next_room.enemy if next_room else None,
                "can_fight": bool(next_room and idle and actor.stamina >= ATTACK_STAMINA_COST),
                "can_claim": bool(status == "ready" and idle and self._space(actor, drop)),
                "loot": drop.view() if drop else None,
                "cargo_full": bool(status == "ready" and not self._space(actor, drop)),
                "reset_minute": run["available_day"] * DAY if run and status in ("failed", "claimed") else None}

    def fight(self, actor_id, site_id):
        w = self.world
        actor, site, spec, run = self._get(actor_id, site_id)
        if not self._local(actor, site):
            raise ActionError("Travel to the dungeon first")
        if not self._idle(actor):
            raise ActionError("Finish your current activity and recover before entering")
        if actor.stamina < ATTACK_STAMINA_COST:
            raise ActionError("Not enough stamina to enter combat")
        day = w.minute // DAY
        if not run or (run["status"] in ("failed", "claimed") and run["available_day"] <= day):
            run = {"status": "active", "cleared": 0, "available_day": day + 1,
                   "started_day": day, "run_id": len(w.events) + 1, "loot_index": None}
            w.state.dungeon_runs[actor_id, site_id] = run
            w._emit("dungeon_started", actor_id, site_id, spec.name)
        if run["status"] != "active":
            raise ActionError("Claim your treasure or wait until the next day")
        stage = run["cleared"] + 1
        room = spec.rooms[stage - 1]
        return w.encounters.spawn(actor, site, room.encounter(spec.name),
                                  enemy_id(site_id, stage, actor_id), level=room.level, base_stat=room.base_stat)

    def finish(self, duel, outcome):
        w = self.world
        actor_id = duel.attacker_id
        site_id, stage, room = enemy_room(duel.defender_id)
        actor, site, spec, run = self._get(actor_id, site_id)
        if not run or run["status"] != "active" or stage != run["cleared"] + 1:
            raise AssertionError("Dungeon combat does not match active run")
        if outcome == "won":
            run["cleared"] += 1
            w._emit("dungeon_room_cleared", actor_id, site_id, spec.name, stage, room.enemy)
            if run["cleared"] == len(spec.rooms):
                # Roll once on victory. A full inventory or restart never rerolls.
                identity = f"{actor_id}:{site_id}:{run['run_id']}"
                drop = roll(spec.loot_table, self.loot_key, identity)
                run.update(status="ready", loot_index=LOOT_TABLES[spec.loot_table].index(drop))
                w._emit("dungeon_finished", actor_id, site_id, spec.name, "cleared", run["cleared"])
        else:
            run.update(status="failed", available_day=w.minute // DAY + 1)
            w._emit("dungeon_finished", actor_id, site_id, spec.name, outcome, run["cleared"])
        return self.view(actor_id, site)

    def claim(self, actor_id, site_id):
        w = self.world
        actor, site, spec, run = self._get(actor_id, site_id)
        if not self._local(actor, site) or not self._idle(actor):
            raise ActionError("Return to the dungeon and finish your current activity")
        if not run or run["status"] != "ready":
            raise ActionError("No dungeon treasure to claim")
        drop = self._loot(run, spec)
        if not self._space(actor, drop):
            raise ActionError("Make room in your inventory to collect the treasure")
        result = drop.view()
        if drop.quality:
            gear = w._mint_gear(actor, drop.item, drop.quality, "dungeon")
            result["gear_id"] = gear.id
        else:
            w._add(actor, drop.item, drop.quantity)
        run.update(status="claimed", available_day=w.minute // DAY + 1)
        w._emit("dungeon_loot_claimed", actor_id, site_id, spec.name, drop.item, drop.quantity, drop.quality)
        return result

    def assert_valid(self):
        w = self.world
        for (actor_id, site_id), run in w.state.dungeon_runs.items():
            spec = DUNGEONS.get(site_id)
            status = run.get("status")
            cleared = run.get("cleared")
            if (actor_id not in w.actors or w.actors[actor_id].kind != "human" or not spec
                    or status not in ("active", "ready", "claimed", "failed")
                    or type(cleared) is not int or not 0 <= cleared <= len(spec.rooms)
                    or (status in ("ready", "claimed")) != (cleared == len(spec.rooms))
                    or type(run.get("run_id")) is not int or not 0 < run["run_id"] <= len(w.events)
                    or type(run.get("started_day")) is not int or not 0 <= run["started_day"] <= w.minute // DAY
                    or type(run.get("available_day")) is not int or not run["started_day"] < run["available_day"] <= w.minute // DAY + 1):
                raise AssertionError("Invalid dungeon run")
            index = run.get("loot_index")
            if status in ("ready", "claimed"):
                if type(index) is not int or not 0 <= index < len(LOOT_TABLES[spec.loot_table]):
                    raise AssertionError("Invalid dungeon loot")
            elif index is not None:
                raise AssertionError("Uncleared dungeon holds loot")
        for duel in w.state.duels.values():
            room = enemy_room(duel.defender_id)
            if room:
                site_id, stage, _ = room
                run = w.state.dungeon_runs.get((duel.attacker_id, site_id))
                if not run or run["status"] != "active" or run["cleared"] + 1 != stage or duel.defender_id != enemy_id(site_id, stage, duel.attacker_id):
                    raise AssertionError("Orphaned dungeon combat")
