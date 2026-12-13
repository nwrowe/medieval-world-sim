"""Horse ownership and transparent seeded horse races; no wagering."""
from hashlib import sha256
from math import ceil, sqrt
import hmac
from ..errors import ActionError
from ..core.transactions import transfer_gold

HORSES = {
    "moor_pony": {"name": "Moor Pony", "price": 45, "speed": 4, "stamina": 8},
    "valley_runner": {"name": "Valley Runner", "price": 90, "speed": 7, "stamina": 6},
    "royal_courser": {"name": "Royal Courser", "price": 170, "speed": 9, "stamina": 7},
}
RACE_STAMINA_COST = 15
RACE_ENTRY = 10
RACE_PRIZE = 30
RACE_COOLDOWN = 60

class TrackSystem:
    def __init__(self, world):
        self.world = world
        self.legacy_rules = False
        self.legacy_scheduled_distance = False

    def buy(self, actor_id: str, breed: str) -> dict:
        actor = self.world._actor(actor_id)
        self.world._at_city(actor)
        if actor_id in self.world.state.gauntlets:
            raise ActionError("Finish your Gauntlet first")
        if type(breed) is not str or breed not in HORSES:
            raise ActionError("Unknown horse breed")
        if breed in self.world.state.horses.get(actor_id, []):
            raise ActionError("You already own this horse breed")
        price = HORSES[breed]["price"]
        transfer_gold(self.world, actor, None, price)
        self.world.state.horses.setdefault(actor_id, []).append(breed)
        self.world._emit("horse_purchased", actor_id, breed, price)
        return {"breed": breed, "gold_spent": price}

    def active_horse(self, actor_id):
        owned = self.world.state.horses.get(actor_id, [])
        return self.world.state.active_racehorses.get(actor_id) or (owned[0] if owned else None)

    def select(self, actor_id, breed):
        actor = self.world._actor(actor_id)
        self.world.arena_system.local(actor)
        if actor_id in self.world.state.pending_races:
            raise ActionError("Finish your race first")
        if type(breed) is not str or breed not in self.world.state.horses.get(actor_id, []):
            raise ActionError("You do not own that horse")
        self.world.state.active_racehorses[actor_id] = breed
        return {"breed": breed}

    def sell(self, actor_id, breed):
        actor = self.world._actor(actor_id)
        self.world.arena_system.local(actor)
        state = self.world.state
        owned = state.horses.get(actor_id, [])
        if actor_id in state.pending_races:
            raise ActionError("Finish your race before selling horses")
        if type(breed) is not str or breed not in owned:
            raise ActionError("You do not own that horse")
        order = state.stable_orders.get(actor_id)
        if order and order[1] == breed:
            self.world.companies_system.cancel_training(actor_id)
        price = HORSES[breed]["price"] // 2
        transfer_gold(self.world, None, actor, price)
        owned.remove(breed)
        state.horse_xp.pop((actor_id, breed), None)
        state.horse_training.pop((actor_id, breed), None)
        if state.active_racehorses.get(actor_id) == breed:
            state.active_racehorses.pop(actor_id)
        self.world._emit("horse_sold", actor_id, breed, price)
        return {"breed": breed, "gold": price}

    def start(self, actor_id):
        w = self.world
        actor = w._actor(actor_id)
        w.arena_system.local(actor)
        if actor_id in w.state.pending_races:
            raise ActionError("You already have a race underway")
        if w.arena_system.match_for(actor_id):
            raise ActionError("Finish or leave your archery match first")
        breed = self.active_horse(actor_id)
        if breed is None:
            raise ActionError("Choose a horse from Stables first")
        previous = w.state.race_results.get(actor_id)
        if previous and previous.get("furlongs") and not previous.get("start_at"):
            # Preserve the last pre-countdown result when upgrading a checkpoint.
            w.state.race_history.setdefault((actor_id, previous["race_id"]), previous)
        # Private, deterministic selection for durable journal replay.
        seed = f"race-entry:{w.seed}:{actor_id}:{len(w.events)}".encode()
        private = getattr(w, "_private_rng_key", None)
        roll = hmac.digest(private, seed, "sha256") if private is not None else sha256(seed).digest()
        course_id = tuple(COURSES)[roll[0] % len(COURSES)]
        condition = CONDITIONS[roll[1] % len(CONDITIONS)]
        return arena_race(w, actor_id, breed, course_id, scheduled=True, condition_override=condition)

    def settle(self, now):
        w = self.world
        for actor_id, race in list(w.state.pending_races.items()):
            if race["finish_at"] > now:
                continue
            result = {**race}
            result["xp"] = 3 + (3 if result["placing"] == 1 else 1 if result["placing"] <= 3 else 0)
            xp = result["xp"]
            key = (actor_id, result["breed"])
            w.state.riding_xp[actor_id] = w.state.riding_xp.get(actor_id, 0) + xp
            w.state.horse_xp[key] = w.state.horse_xp.get(key, 0) + xp
            result["riding_xp"] = w.state.riding_xp[actor_id]
            result["horse_xp"] = w.state.horse_xp[key]
            w.state.race_results[actor_id] = result
            w._emit("arena_race_completed", actor_id, result["breed"], result["course"], result["placing"], xp, 0)
            w.state.race_history[(actor_id, w.events[-1].event_id)] = result
            del w.state.pending_races[actor_id]

    def race(self, actor_id: str, breed: str) -> dict:
        if not self.legacy_rules:
            return arena_race(self.world, actor_id, breed, "meadowring")
        actor = self.world._actor(actor_id)
        self.world._at_city(actor)
        if actor_id in self.world.state.gauntlets:
            raise ActionError("Finish your Gauntlet first")
        if breed not in self.world.state.horses.get(actor_id, []):
            raise ActionError("You do not own that racehorse")
        if self.world.minute - self.world.state.last_race_minute.get(
                actor_id, -RACE_COOLDOWN) < RACE_COOLDOWN:
            raise ActionError("Your horse must rest 60 simulated minutes between races")
        if actor.stamina < RACE_STAMINA_COST:
            raise ActionError("Not enough stamina to race")
        if actor.gold < RACE_ENTRY:
            raise ActionError("Entry fee is 10 gold")
        if self.world.crown_gold + RACE_ENTRY < RACE_PRIZE:
            raise ActionError("The track treasury cannot fund the winner's purse")
        transfer_gold(self.world, actor, None, RACE_ENTRY)
        actor.stamina -= RACE_STAMINA_COST
        skill = self.world.state.riding_xp.get(actor_id, 0)
        base = HORSES[breed]
        seed = f"{self.world.seed}:{actor_id}:{breed}:{self.world.minute}:{skill}".encode()
        private_key = getattr(self.world, "_private_rng_key", None)
        values = [
            int.from_bytes(
                (hmac.digest(private_key, seed + bytes([i]), "sha256")
                 if private_key is not None else sha256(seed + bytes([i])).digest())[:4],
                "big") % 19
            for i in range(3)
        ]
        from .merits import perk_level
        merit_bonus = 2 * perk_level(self.world.state.merit_upgrades.get(actor_id, set()), "horsemanship")
        your_score = base["speed"] * 2 + base["stamina"] + min(12, skill // 10) + values[0] + merit_bonus
        rivals = [20 + values[1], 23 + values[2]]
        place = 1 + sum(score > your_score for score in rivals)
        prize = RACE_PRIZE if place == 1 else 0
        if prize:
            transfer_gold(self.world, None, actor, prize)
        earned = 3 + (2 if place == 1 else 0)
        self.world.state.riding_xp[actor_id] = skill + earned
        self.world.state.last_race_minute[actor_id] = self.world.minute
        result = {"breed": breed, "placing": place, "xp": earned, "prize": prize,
                  "score": your_score, "rival_scores": rivals,
                  "riding_xp": skill + earned}
        self.world.state.race_results[actor_id] = result
        self.world._emit("horse_raced", actor_id, breed, place, earned, prize)
        return result

# Existing breed IDs and the original race command remain replayable.
# Breed attributes are immutable. Experience improves race execution.
HORSE_ATTRIBUTES = ("speed", "acceleration", "endurance", "agility", "temperament")
BREED_ATTRIBUTES = {
    "moor_pony": (46, 62, 84, 78, 74),
    "valley_runner": (66, 80, 65, 70, 64),
    "royal_courser": (89, 78, 52, 56, 56),
}
LEGACY_COURSES = {
    "sprint": {"name": "Sprint", "laps": 1, "weights": (42, 35, 5, 10, 8)},
    "circuit": {"name": "Circuit", "laps": 2, "weights": (25, 18, 20, 27, 10)},
    "endurance": {"name": "Endurance", "laps": 3, "weights": (11, 7, 55, 12, 15)},
}
# Race distances differ from the physical oval at Churchill and Pimlico.
# Straight_fraction is the fraction of centreline circumference in the two straights.
# Geometry is a scaled stadium oval, not an exact survey. Values are game balance tuning.
COURSES = {
    "meadowring": {"name": "Meadowring", "furlongs": 9, "oval_furlongs": 9,
                    "straight_fraction": .49, "stretch_m": 348.7, "weights": (35, 21, 20, 14, 10), "surface": 0.0},
    "crownfield": {"name": "Crownfield", "furlongs": 10, "oval_furlongs": 8,
                   "straight_fraction": .53, "stretch_m": 376.4, "weights": (30, 17, 29, 14, 10), "surface": -.15},
    "flintcourse": {"name": "Flintcourse", "furlongs": 9.5, "oval_furlongs": 8,
                     "straight_fraction": .46, "stretch_m": 351.1, "weights": (34, 19, 16, 22, 9), "surface": .45},
    "longreach": {"name": "Longreach", "furlongs": 12, "oval_furlongs": 12,
                  "straight_fraction": .47, "stretch_m": 334.4, "weights": (19, 8, 53, 10, 10), "surface": -.35},
}
CONDITIONS = ("Fast", "Good", "Sloppy", "Muddy")


def long_course(course):
    # Double distance on the original oval at the original pace. Keep the
    # established fatigue envelope and split size rather than halving speed
    # or quadrupling fatigue solely because the race is twice as long.
    return {**course, "furlongs": 2*course["furlongs"],
            "pace_furlongs": course["furlongs"], "split_count": 2*ceil(course["furlongs"])}


def race_condition(world, city, course_id):
    # Shared, stable and visible before entering; refreshing cannot change going.
    token = sha256(f"going:{world.seed}:{city}:{course_id}:{world.minute//1440}".encode()).digest()[0]
    return CONDITIONS[0 if token < 120 else 1 if token < 190 else 2 if token < 224 else 3]

def horse_attributes(world, actor_id, breed):
    training = world.state.horse_training.get((actor_id, breed), {}) if world.track_system.legacy_rules else {}
    return {key: min(100, base + training.get(key, 0))
            for key, base in zip(HORSE_ATTRIBUTES, BREED_ATTRIBUTES[breed])}

def pace_splits(stats, course, condition, riding_xp, horse_xp, merit, seed, private, index):
    # Approximately 25–30 mph for ordinary mounts, 36–38 mph for elite
    # thoroughbreds. Inexperienced mounts lose pace on longer races.
    speed, acceleration, endurance, agility, temperament = stats
    score = sum(v*w for v,w in zip(stats, course["weights"]))/100
    experience = min(4.0, .13*sqrt(riding_xp) + .16*sqrt(horse_xp))
    base = 21 + .155*speed + .09*(score-65) + experience + min(1.2, merit*.10) + course["surface"]
    wet = {"Fast": 0, "Good": .5, "Sloppy": 1.8, "Muddy": 2.8}[condition]
    base -= wet*(1.35 - .006*agility - .003*temperament)
    # A race-day form roll persists through the race, rather than averaging out.
    form_key = seed + bytes([index, 255])
    form = hmac.digest(private, form_key, "sha256") if private is not None else sha256(form_key).digest()
    base += (int.from_bytes(form[:4], "big")/(2**32-1)*2-1)*(3.1-temperament*.018)
    n = course.get("split_count", ceil(course["furlongs"]))
    miles = course["furlongs"]/8/n
    splits = []
    for i in range(n):
        key = seed + bytes([index, i])
        digest = hmac.digest(private, key, "sha256") if private is not None else sha256(key).digest()
        roll = int.from_bytes(digest[:4], "big") / (2**32-1)
        fraction = (i+.5)/n
        fatigue = max(0, fraction-.25) * (100-endurance)*.13 * (course.get("pace_furlongs", course["furlongs"])/9)**2
        launch = (100-acceleration)*.035 if i == 0 else 0
        noise = (roll*2-1)*(2.6-temperament*.018)
        mph = max(18, min(42, base-fatigue-launch+noise))
        splits.append(round(miles/mph*3_600_000))
    return splits

TRAIN_COST = 5
RACE_PURSES = (30, 16, 10, 0, 0, 0)
RIVAL_NAMES = ("Blackthorn", "Silver Mane", "Emberhoof", "Windchaser", "Bramble")
RIVAL_STATS = ((71,67,52,63,67), (58,61,73,79,62), (77,73,47,55,59),
               (63,69,65,68,72), (52,59,80,64,76))


def riding_level(xp):
    # Persistent progression; level 1 at zero XP. Each successive level
    # takes more experience, and the score effect is deliberately bounded.
    from math import isqrt
    return 1 + isqrt(xp // 10)


def race_score(stats, course, skill=1, merit=0):
    return sum(v * w for v, w in zip(stats, course["weights"])) / 100 + min(18, (skill-1)*1.5) + merit


def arena_race(world, actor_id, breed, course_id, *, scheduled=False, condition_override=None):
    actor = world._actor(actor_id)
    world.arena_system.local(actor)
    if type(breed) is not str or breed not in world.state.horses.get(actor_id, []):
        raise ActionError("You do not own that racehorse")
    courses = LEGACY_COURSES if world.track_system.legacy_rules else COURSES
    if type(course_id) is not str or course_id not in courses:
        raise ActionError("Unknown course")
    if actor_id in world.state.pending_races:
        raise ActionError("You already have a race underway")
    if not scheduled:
        if world.minute - world.state.last_race_minute.get(actor_id, -RACE_COOLDOWN) < RACE_COOLDOWN:
            raise ActionError("You must rest between races")
        if actor.stamina < RACE_STAMINA_COST or actor.gold < RACE_ENTRY:
            raise ActionError("Not enough stamina or gold")
        if world.crown_gold + RACE_ENTRY < RACE_PURSES[0]:
            raise ActionError("The Arena treasury cannot fund the purse")
        transfer_gold(world, actor, None, RACE_ENTRY)
        actor.stamina -= RACE_STAMINA_COST
    xp = world.state.riding_xp.get(actor_id, 0)
    course = courses[course_id]
    legacy = world.track_system.legacy_rules
    if scheduled and not world.track_system.legacy_scheduled_distance:
        course = long_course(course)
    condition = None if legacy else condition_override or race_condition(world, actor.city, course_id)
    seed = f"arena:{world.seed}:{actor_id}:{breed}:{course_id}:{world.minute}:{xp}".encode()
    private = getattr(world, "_private_rng_key", None)
    from .merits import perk_level
    merit = 2 * perk_level(world.state.merit_upgrades.get(actor_id, set()), "horsemanship")
    entries = [("player", HORSES[breed]["name"], tuple(horse_attributes(world, actor_id, breed).values()), riding_level(xp), merit)]
    rival_stats = RIVAL_STATS if legacy else ((71,67,52,63,67), (52,61,73,79,62), (77,73,47,55,59), (48,69,65,68,72), (43,59,80,64,76))
    entries += [(f"rival-{i}", name, stats, 1, 0) for i, (name, stats) in enumerate(zip(RIVAL_NAMES, rival_stats))]
    standings = []
    for index, (identifier, name, stats, skill, bonus) in enumerate(entries):
        if not legacy:
            splits = pace_splits(stats, course, condition, xp if identifier == "player" else 0,
                                  world.state.horse_xp.get((actor_id, breed), 0) if identifier == "player" else 0,
                                  bonus, seed, private, index)
            if scheduled and world.track_system.legacy_scheduled_distance:
                splits = [2 * ms for ms in splits]
            standings.append({"id": identifier, "name": name, "splits_ms": splits, "time_ms": sum(splits)})
            continue
        # Historical per-lap calculation for journal replay.
        base = race_score(stats, course, skill, bonus)
        splits = []
        for lap in range(course["laps"]):
            key = seed + bytes([index, lap])
            digest = hmac.digest(private, key, "sha256") if private is not None else sha256(key).digest()
            noise = (int.from_bytes(digest[:4], "big") / (2**32-1) * 2 - 1) * (15 - stats[4]*.08)
            pace = max(20, base + noise)
            splits.append(round(400_000 / pace))
        standings.append({"id": identifier, "name": name, "splits_ms": splits, "time_ms": sum(splits)})
    standings.sort(key=lambda e: (e["time_ms"], e["id"]))
    place = next(i+1 for i,e in enumerate(standings) if e["id"] == "player")
    if scheduled:
        now = world.combat.command_time
        if now is None:
            now = world.minute * 60_000
        result = {"breed": breed, "course": course_id, "placing": place, "prize": 0,
                  "standings": standings, "race_id": len(world.events)+1,
                  "start_at": now+60_000, "finish_at": now+60_000+max(e["time_ms"] for e in standings),
                  "condition": condition, **{k: course[k] for k in ("name", "furlongs", "oval_furlongs", "straight_fraction", "stretch_m")}}
        world.state.pending_races[actor_id] = result
        world._emit("arena_race_scheduled", actor_id, breed, course_id)
        return {"race_id": result["race_id"], "start_at": result["start_at"]}
    prize = RACE_PURSES[place-1]
    if prize:
        transfer_gold(world, None, actor, prize)
    earned = 3 + (3 if place == 1 else 1 if place <= 3 else 0)
    world.state.riding_xp[actor_id] = xp + earned
    horse_key = (actor_id, breed)
    world.state.horse_xp[horse_key] = world.state.horse_xp.get(horse_key, 0) + earned
    world.state.last_race_minute[actor_id] = world.minute
    result = {"breed": breed, "course": course_id, "laps": course.get("laps", 1), "placing": place,
              "xp": earned, "prize": prize, "riding_xp": xp+earned,
              "horse_xp": world.state.horse_xp[horse_key], "standings": standings,
              "race_id": len(world.events)+1}
    if not legacy:
        result.update({k: course[k] for k in ("name", "furlongs", "oval_furlongs", "straight_fraction", "stretch_m")})
        result["condition"] = condition
    world.state.race_results[actor_id] = result
    world._emit("arena_race_completed", actor_id, breed, course_id, place, earned, prize)
    return result


def train_horse(world, actor_id, breed, attribute, stamina):
    if not world.track_system.legacy_rules:
        raise ActionError("Horses improve through racing experience")
    actor = world._actor(actor_id)
    world.arena_system.local(actor)
    if type(breed) is not str or breed not in world.state.horses.get(actor_id, []):
        raise ActionError("You do not own that horse")
    if type(attribute) is not str or attribute not in HORSE_ATTRIBUTES:
        raise ActionError("Unknown horse attribute")
    if type(stamina) is not int or stamina < TRAIN_COST or stamina % TRAIN_COST or actor.stamina < stamina:
        raise ActionError("Choose a multiple of 5 available stamina")
    current = horse_attributes(world, actor_id, breed)[attribute]
    gain = stamina // TRAIN_COST
    if current + gain > 100:
        raise ActionError("Training would exceed the horse's attribute limit of 100")
    actor.stamina -= stamina
    training = world.state.horse_training.setdefault((actor_id, breed), {})
    training[attribute] = training.get(attribute, 0) + gain
    world._emit("horse_trained", actor_id, breed, attribute, stamina, gain)
    return {"breed": breed, "attribute": attribute, "stamina": stamina, "gain": gain,
            "value": current+gain}
