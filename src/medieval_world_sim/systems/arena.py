"""Private ten-bout Arena Gauntlet. Ordinary turn-based combat, one escrowed purse."""
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import hmac
from math import log2, sqrt, cos, sin, tau
from ..core.entities import Actor, DuelState
from ..core.exploration import reveal
from ..content.combat_attributes import ATTRIBUTES, set_attributes
from ..errors import ActionError
from .magic import grow_mana_capacity

@dataclass(frozen=True)
class Gladiator:
    enemy: str
    value: int
    hp: int
    attack: int
    weapon: str
    reward: int
    archetype: str = "fighter"

# Each reward is the cumulative purse available at that checkpoint.
LEGACY_GLADIATORS = (
    Gladiator("Arena Recruit", 6, 12, 2, "fists", 5),
    Gladiator("Pit Brawler", 10, 15, 3, "fists", 10),
    Gladiator("Bronze Swordsman", 17, 19, 4, "sword", 18),
    Gladiator("Shieldbearer", 28, 24, 5, "mace", 30),
    Gladiator("Iron Duelist", 45, 29, 6, "sword", 45),
    Gladiator("Ashen Blade", 72, 34, 7, "axe", 65),
    Gladiator("Runewarden", 115, 39, 8, "arcane bolt", 90, "mage"),
    Gladiator("Veteran Gladiator", 180, 44, 9, "sword", 120),
    Gladiator("The Iron Sentinel", 280, 50, 11, "greatsword", 160),
    Gladiator("Arena Champion", 450, 60, 13, "greatsword", 220),
)
# Power, not just inflated HP, makes the first challenge a genuine gear/training gate.
# HP remains bounded by the normal combat round limit.
GLADIATORS = (
    Gladiator("Arena Recruit", 100, 28, 12, "fists", 5),
    Gladiator("Pit Brawler", 160, 30, 14, "fists", 10),
    Gladiator("Bronze Swordsman", 250, 32, 15, "sword", 18),
    Gladiator("Shieldbearer", 400, 34, 17, "mace", 30),
    Gladiator("Iron Duelist", 650, 36, 19, "sword", 45),
    Gladiator("Ashen Blade", 1000, 38, 21, "axe", 65),
    Gladiator("Runewarden", 1600, 40, 23, "arcane bolt", 90, "mage"),
    Gladiator("Veteran Gladiator", 2500, 44, 25, "sword", 120),
    Gladiator("The Iron Sentinel", 4000, 48, 28, "greatsword", 160),
    Gladiator("Arena Champion", 6500, 56, 30, "greatsword", 220),
)
GAUNTLET_PURSE = GLADIATORS[-1].reward
DAY_MINUTES = 1440
LEGACY_GAUNTLET_COOLDOWN = 60
# Inactivity between fights can release the prize reserve and allow recovery.
GAUNTLET_BREAK_MINUTES = 30


def enemy_id(stage, actor_id, *, legacy=False):
    token = str(stage) if legacy else f"v2-{stage}"
    return f"arena:{token}:{actor_id}"


def enemy_spec(identifier):
    if not isinstance(identifier, str) or not identifier.startswith("arena:"):
        return None
    parts = identifier.split(":", 2)
    if len(parts) != 3:
        return None
    legacy = not parts[1].startswith("v2-")
    token = parts[1] if legacy else parts[1][3:]
    if not token.isdigit():
        return None
    stage = int(token)
    roster = LEGACY_GLADIATORS if legacy else GLADIATORS
    return roster[stage-1] if 1 <= stage <= len(roster) else None


class ArenaSystem:
    def __init__(self, world):
        self.world = world
        self.legacy_rules = False

    def cooldown_until(self, actor_id):
        w = self.world
        if self.legacy_rules:
            return w.state.gauntlet_cooldowns.get(actor_id, 0)
        # Also honor attempts recorded before the daily rule was introduced.
        # A completed/active run always has a start event, including old saves.
        if actor_id not in w.state.gauntlet_cooldowns and actor_id not in w.state.gauntlets:
            return 0
        for event in reversed(w.events):
            if event.kind == "gauntlet_started" and event.data.get("actor_id") == actor_id:
                return (event.minute // DAY_MINUTES + 1) * DAY_MINUTES
        return 0

    def local(self, actor, *, continuing=False):
        w = self.world
        w._at_city(actor)
        if actor.kind != "human":
            raise ActionError("Only adventurers may enter the Arena")
        if actor.id in w.state.caravan_escorts or actor.id in w.state.caravan_raid_orders:
            raise ActionError("Finish your caravan assignment first")
        if w.caravans.battle_for(actor.id) or any(actor.id in (d.attacker_id, d.defender_id, *d.assistants) for d in w.state.duels.values()):
            raise ActionError("Finish your current combat first")
        if not continuing and actor.id in w.state.gauntlets:
            raise ActionError("Finish or claim your Gauntlet first")

    def start(self, actor_id):
        w = self.world
        actor = w._actor(actor_id)
        self.local(actor)
        if actor_id in w.state.pending_races:
            raise ActionError("Finish your race before entering the Gauntlet")
        if self.match_for(actor_id):
            raise ActionError("Finish or leave your archery match first")
        if not w.state.combat_attributes_v2 or not actor.progression.combat_allocated:
            raise ActionError("Allocate your combat attributes first")
        if w.combat.legacy_swing_stamina and actor.stamina < 2:
            raise ActionError("Not enough stamina")
        if self.cooldown_until(actor_id) > w.minute:
            raise ActionError("The Gauntlet is recovering" if self.legacy_rules else "You have already entered the Gauntlet today")
        city = w.cities[actor.city]
        if city.gold < GAUNTLET_PURSE:
            raise ActionError("The city cannot fund the Gauntlet purse")
        city.gold -= GAUNTLET_PURSE
        w.state.gauntlets[actor_id] = {"city": actor.city, "cleared": 0, "escrow": GAUNTLET_PURSE,
                                        "break_until": None, "started_at": w.combat.command_time, "started_minute": w.minute}
        w._emit("gauntlet_started", actor_id, actor.city)
        if not self.legacy_rules:
            w.state.gauntlet_cooldowns[actor_id] = (w.minute // DAY_MINUTES + 1) * DAY_MINUTES
        return self._bout(actor, 1)

    def _bout(self, actor, stage):
        w = self.world
        spec = (LEGACY_GLADIATORS if self.legacy_rules else GLADIATORS)[stage-1]
        foe = Actor(enemy_id(stage, actor.id, legacy=self.legacy_rules), "npc", city=actor.city, gold=0)
        foe.discovered_cities.add(actor.city)
        point = w.geography_settlements[actor.city]
        reveal(w, foe, (point.x, point.y))
        foe.level = stage
        foe.hp = foe.max_hp = spec.hp
        grow_mana_capacity(foe)
        stats = dict.fromkeys(ATTRIBUTES, spec.value)
        if spec.archetype == "mage":
            stats.update(focus=spec.value*2, resolve=spec.value*2, strength=spec.value//2, defense=spec.value//2)
        set_attributes(foe, stats)
        foe.progression.combat_allocated = True
        w.actors[foe.id] = foe
        ward = actor.magic.ward_charge
        actor.magic.ward_charge = 0
        w.state.last_duels.pop(actor.id, None)
        w.state.gauntlets[actor.id]["break_until"] = None
        w.state.duels[actor.id] = DuelState(actor.id, foe.id, pending_ward=ward, deadline_at=w.combat.deadline(300 if self.legacy_rules else 90))
        w._emit("duel_started", actor.id, foe.id, 0)
        return {"opponent_id": foe.id, "stage": stage}

    def continue_run(self, actor_id):
        w = self.world
        actor = w._actor(actor_id)
        self.local(actor, continuing=True)
        run = w.state.gauntlets.get(actor_id)
        if not run or run["city"] != actor.city or not 1 <= run["cleared"] < len(GLADIATORS):
            raise ActionError("No Gauntlet checkpoint available")
        if w.combat.legacy_swing_stamina and actor.stamina < 2:
            raise ActionError("Not enough stamina; claim your purse")
        return self._bout(actor, run["cleared"]+1)

    def claim(self, actor_id):
        w = self.world
        self.local(w._actor(actor_id), continuing=True)
        run = w.state.gauntlets.get(actor_id)
        if not run or not run["cleared"]:
            raise ActionError("No purse to claim")
        return self._close(actor_id, "claimed", GLADIATORS[run["cleared"]-1].reward)

    def finish_bout(self, duel, outcome):
        w = self.world
        actor_id = duel.attacker_id
        run = w.state.gauntlets[actor_id]
        if outcome == "won":
            run["cleared"] += 1
            stage = run["cleared"]
            w._emit("gauntlet_bout_won", actor_id, stage, GLADIATORS[stage-1].enemy)
            if stage == len(GLADIATORS):
                return self._close(actor_id, "completed", GAUNTLET_PURSE)
            run["break_until"] = w.minute + GAUNTLET_BREAK_MINUTES
            return {"status": "checkpoint", "cleared": stage, "purse": GLADIATORS[stage-1].reward, "gold": 0}
        # A loss, draw, or withdrawal during a bout forfeits the purse. The
        # player retains their true combat HP, stamina, mana and XP.
        return self._close(actor_id, outcome, 0)

    @staticmethod
    def record_rank(record):
        return (record["cleared"], record["status"] == "completed",
                -record.get("elapsed_ms", float("inf")))

    def best_result(self, actor_id):
        w = self.world
        best = w.state.gauntlet_best_results.get(actor_id)
        if best is not None:
            return best
        if actor_id not in w.state.gauntlet_results:
            return None
        # Older journals stored only the latest result; retain the historical
        # best stage even if no reliable elapsed time was recorded.
        records = [{"status": e.data["status"], "cleared": e.data["cleared"],
                    "gold": e.data["prize"], "city": e.data["city"]}
                   for e in w.events if e.kind == "gauntlet_finished" and e.data.get("actor_id") == actor_id]
        last = w.state.gauntlet_results.get(actor_id)
        if last:
            records.append(last)
        return max(records, key=self.record_rank, default=None)

    def _close(self, actor_id, status, prize):
        w = self.world
        run = w.state.gauntlets.pop(actor_id)
        w.cities[run["city"]].gold += run["escrow"] - prize
        w.actors[actor_id].gold += prize
        if self.legacy_rules:
            w.state.gauntlet_cooldowns[actor_id] = w.minute + LEGACY_GAUNTLET_COOLDOWN
        else:
            # Old active runs might not yet have a cooldown record.
            w.state.gauntlet_cooldowns.setdefault(actor_id, 0)
            w.state.gauntlet_cooldowns[actor_id] = self.cooldown_until(actor_id)
        result = {"status": status, "cleared": run["cleared"], "gold": prize, "city": run["city"]}
        if not w.track_system.legacy_rules:
            start, end = run.get("started_at"), w.combat.command_time
            if start is not None and end is not None:
                result["elapsed_ms"] = max(0, end-start)
                result["date"] = datetime.fromtimestamp(end/1000, timezone.utc).isoformat()
            elif "started_minute" in run:
                result["elapsed_ms"] = max(0, w.minute-run["started_minute"])*60_000
                result["completed_minute"] = w.minute
            previous = self.best_result(actor_id)
            if previous is None or self.record_rank(result) > self.record_rank(previous):
                w.state.gauntlet_best_results[actor_id] = dict(result)
            elif actor_id not in w.state.gauntlet_best_results:
                w.state.gauntlet_best_results[actor_id] = dict(previous)
        w.state.gauntlet_results[actor_id] = result
        w._emit("gauntlet_finished", actor_id, run["city"], status, run["cleared"], prize)
        return result

    def settle(self):
        for aid, run in list(self.world.state.gauntlets.items()):
            if run["break_until"] is not None and run["break_until"] <= self.world.minute:
                # An unattended checkpoint retires safely, not a failed fight.
                self._close(aid, "claimed", GLADIATORS[run["cleared"]-1].reward)

    def start_archery(self, actor_id):
        w = self.world
        actor = w._actor(actor_id)
        self.local(actor)
        if actor_id in w.state.pending_races:
            raise ActionError("Finish your race first")
        if self.match_for(actor_id):
            raise ActionError("Finish or leave your two-player match first")
        record = w.state.archery.setdefault(actor_id, {})
        if record.get("active"):
            raise ActionError("Finish your current archery round")
        record["active"] = {"id": len(w.events)+1, "shots": [], "score": 0}
        w._emit("archery_started", actor_id)
        return {"arrows": 5}

    def shoot_archery(self, actor_id, distance):
        w = self.world
        actor = w._actor(actor_id)
        self.local(actor)
        if actor_id in w.state.pending_races:
            raise ActionError("Finish your race first")
        if type(distance) is not int or distance not in (20, 40, 60):
            raise ActionError("Choose a 20, 40 or 60 yard target")
        record = w.state.archery.get(actor_id, {})
        run = record.get("active")
        if not run:
            raise ActionError("Start an archery round first")
        n = len(run["shots"])
        shot = self.archery_shot(actor, run["id"], n, distance)
        points = shot["points"]
        run["shots"].append(shot)
        run["score"] += points
        if len(run["shots"]) == 5:
            record["last"] = run
            if not record.get("best") or run["score"] > record["best"]["score"]:
                record["best"] = run
            record.pop("active")
            w._emit("archery_finished", actor_id, run["score"])
        return {**shot, "arrows_remaining": 5-n-1, "score": run["score"]}

    def archery_shot(self, actor, match_id, n, distance, mode="archery"):
        w = self.world
        key = f"{mode}:{w.seed}:{actor.id}:{match_id}:{n}:{distance}".encode()
        private = getattr(w, "_private_rng_key", None)
        digest = hmac.digest(private, key, "sha256") if private is not None else sha256(key).digest()
        u = int.from_bytes(digest[:4], "big") / (2**32-1)
        angle = tau * int.from_bytes(digest[4:8], "big") / (2**32-1)
        skill = .65*actor.progression.precision + .35*actor.progression.focus
        bonus = min(.44, .12*log2(1+skill/25))
        radius = sqrt(u) * {20:1.02, 40:1.37, 60:1.78}[distance] * (1-bonus)
        points = max(0, 5-int(radius*5)) * (distance//20)
        shot = {"distance": distance, "points": points, "x": round(radius*cos(angle),4),
                "y": round(radius*sin(angle),4)}
        return shot

    def match_for(self, actor_id):
        return next((match for match in self.world.state.archery_matches.values()
                     if actor_id in match["players"]), None)

    def _match_ready(self, actor):
        self.local(actor)
        w = self.world
        if actor.id in w.state.pending_races or w.state.archery.get(actor.id, {}).get("active"):
            raise ActionError("Finish your current race or solo archery round first")

    def create_archery_match(self, actor_id):
        w = self.world
        actor = w._actor(actor_id)
        self._match_ready(actor)
        if self.match_for(actor_id):
            raise ActionError("You already have an archery match")
        match_id = len(w.events)+1
        w.state.archery_matches[match_id] = {"id":match_id, "city":actor.city,
            "players":[actor_id], "shots":{actor_id:[]}, "turn_number":0}
        w._emit("archery_match_created", actor_id, match_id)
        return {"match_id":match_id}

    def join_archery_match(self, actor_id, match_id):
        w = self.world
        actor = w._actor(actor_id)
        self._match_ready(actor)
        if self.match_for(actor_id):
            raise ActionError("You already have an archery match")
        match = w.state.archery_matches.get(match_id) if type(match_id) is int else None
        if not match or len(match["players"]) != 1 or match["city"] != actor.city:
            raise ActionError("That match is not available in this city's Arena")
        host = w._actor(match["players"][0])
        self._match_ready(host)
        if host.city != actor.city:
            raise ActionError("The host has left this city")
        match["players"].append(actor_id)
        match["shots"][actor_id] = []
        w._emit("archery_match_joined", actor_id, match_id)
        return {"match_id":match_id}

    def _active_match(self, actor_id, match_id):
        match = self.match_for(actor_id)
        if type(match_id) is not int or not match or match["id"] != match_id:
            raise ActionError("You are not part of that archery match")
        return match

    @staticmethod
    def match_score(match, actor_id):
        return sum(shot["points"] for shot in match["shots"][actor_id])

    def shoot_archery_match(self, actor_id, match_id, turn_number, distance):
        w = self.world
        actor = w._actor(actor_id)
        self._match_ready(actor)
        match = self._active_match(actor_id, match_id)
        if actor.city != match["city"]:
            raise ActionError("Return to the Arena where the match began")
        if len(match["players"]) != 2:
            raise ActionError("Wait for another archer to join")
        if (type(turn_number) is not int or turn_number != match["turn_number"]
                or match["players"][turn_number % 2] != actor_id):
            raise ActionError("It is not your turn")
        if type(distance) is not int or distance not in (20,40,60):
            raise ActionError("Choose a 20, 40 or 60 yard target")
        shots = match["shots"][actor_id]
        shot = self.archery_shot(actor, match_id, len(shots), distance, "archery-match")
        shots.append(shot)
        match["turn_number"] += 1
        if match["turn_number"] == 10:
            first, second = match["players"]
            a,b = self.match_score(match,first),self.match_score(match,second)
            self._finish_match(match, first if a>b else second if b>a else None, "completed")
        return {**shot, "score":self.match_score(match,actor_id), "arrows_remaining":5-len(shots)}

    def _finish_match(self, match, winner, reason):
        w = self.world
        result = {**match, "winner":winner, "reason":reason}
        for aid in match["players"]:
            opponent = next(p for p in match["players"] if p != aid)
            w.state.archery_match_results[aid] = result
            outcome = "draw" if winner is None else "won" if winner == aid else "lost"
            w._emit("archery_match_finished", aid, match["id"],
                    self.match_score(match,aid), self.match_score(match,opponent), outcome, reason)
        del w.state.archery_matches[match["id"]]

    def leave_archery_match(self, actor_id, match_id):
        w = self.world
        match = self._active_match(actor_id, match_id)
        if len(match["players"]) == 1:
            del w.state.archery_matches[match_id]
            w._emit("archery_match_cancelled", actor_id, match_id)
        else:
            self._finish_match(match, next(p for p in match["players"] if p != actor_id), "forfeit")
        return {"match_id":match_id}

    def multiplayer_archery_view(self, actor_id, names=None):
        w = self.world
        actor = w._actor(actor_id)
        names = names or {}
        def projected(match):
            if not match:
                return None
            players = match["players"]
            return {**match, "names":{p:names.get(p,p) for p in players},
                    "scores":{p:self.match_score(match,p) for p in players}}
        waiting = []
        if not self.match_for(actor_id) and actor.destination is None and actor.wilderness_hex is None:
            for match in w.state.archery_matches.values():
                if len(match["players"]) != 1 or match["city"] != actor.city:
                    continue
                host = w._actor(match["players"][0])
                try:
                    self._match_ready(host)
                except ActionError:
                    continue
                if host.city == actor.city:
                    waiting.append({"id":match["id"],"host":names.get(host.id,host.id)})
        return {"waiting":waiting, "match":projected(self.match_for(actor_id)),
                "last":projected(w.state.archery_match_results.get(actor_id))}

    def view(self, actor_id, names=None):
        from .track import (HORSES, HORSE_ATTRIBUTES, COURSES, horse_attributes, riding_level, long_course)
        w = self.world
        actor = w._actor(actor_id)
        active = w.state.gauntlets.get(actor_id)
        run = None
        if active:
            run = {"city": active["city"], "cleared": active["cleared"],
                   "purse": GLADIATORS[active["cleared"]-1].reward if active["cleared"] else 0,
                   "fighting": actor_id in w.state.duels, "break_until": active["break_until"]}
        xp = w.state.riding_xp.get(actor_id, 0)
        pending = w.state.pending_races.get(actor_id)
        if pending:
            pending = {k:v for k,v in pending.items() if k not in ("placing", "prize", "standings")}
            pending["standings"] = sorted(w.state.pending_races[actor_id]["standings"], key=lambda e: e["id"])
        return {"horses": [{"id": breed, "name": spec["name"], "price": spec["price"],
                            "owned": breed in w.state.horses.get(actor_id, []), "sale_price": spec["price"]//2,
                            "attributes": horse_attributes(w, actor_id, breed),
                            "xp": w.state.horse_xp.get((actor_id, breed), 0)} for breed, spec in HORSES.items()],
                "attributes": list(HORSE_ATTRIBUTES), "courses": [{"id": key, **{k:v for k,v in long_course(spec).items() if k not in ("weights","surface","pace_furlongs","split_count")}}
                                                                   for key,spec in COURSES.items()],
                "riding_xp": xp, "riding_level": riding_level(xp), "race_cost": 0,
                "entry_fee": 0, "purses": [0,0,0],
                "active_horse": w.track_system.active_horse(actor_id), "pending_race": pending,
                "archery": w.state.archery.get(actor_id, {}),
                "archery_multiplayer": self.multiplayer_archery_view(actor_id,names),
                "cooldown_remaining": 0,
                "last_result": w.state.race_results.get(actor_id),
                "gauntlet": {"opponents": [{"stage": i+1, "name": spec.enemy, "purse": spec.reward}
                                           for i,spec in enumerate(GLADIATORS)],
                             "active": run, "last_result": w.state.gauntlet_results.get(actor_id),
                             "best_result": self.best_result(actor_id),
                             "cooldown_remaining": max(0, self.cooldown_until(actor_id)-w.minute),
                             "available": (w.state.combat_attributes_v2 and actor.progression.combat_allocated
                                           and not actor.destination and actor.wilderness_hex is None
                                           and actor.hp>0 and actor.defeated_until is None and not active and actor_id not in w.state.pending_races and not self.match_for(actor_id)
                                           and actor_id not in w.state.caravan_escorts and actor_id not in w.state.caravan_raid_orders
                                           and not any(actor_id in (d.attacker_id,d.defender_id,*d.assistants) for d in w.state.duels.values())
                                           and w.cities[actor.city].gold >= GAUNTLET_PURSE)}}
