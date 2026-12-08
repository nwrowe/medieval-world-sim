"""Horse ownership and transparent seeded horse races; no wagering."""
from hashlib import sha256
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

    def race(self, actor_id: str, breed: str) -> dict:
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
# Arena races use five independently trainable attributes on a 1–100 scale.
HORSE_ATTRIBUTES = ("speed", "acceleration", "endurance", "agility", "temperament")
BREED_ATTRIBUTES = {
    "moor_pony": (46, 62, 84, 78, 74),
    "valley_runner": (66, 80, 65, 70, 64),
    "royal_courser": (89, 78, 52, 56, 56),
}
COURSES = {
    "sprint": {"name": "Sprint", "laps": 1, "weights": (42, 35, 5, 10, 8)},
    "circuit": {"name": "Circuit", "laps": 2, "weights": (25, 18, 20, 27, 10)},
    "endurance": {"name": "Endurance", "laps": 3, "weights": (11, 7, 55, 12, 15)},
}
TRAIN_COST = 5
RACE_PURSES = (30, 16, 10, 0, 0, 0)
RIVAL_NAMES = ("Blackthorn", "Silver Mane", "Emberhoof", "Windchaser", "Bramble")
RIVAL_STATS = ((71,67,52,63,67), (58,61,73,79,62), (77,73,47,55,59),
               (63,69,65,68,72), (52,59,80,64,76))


def horse_attributes(world, actor_id, breed):
    training = world.state.horse_training.get((actor_id, breed), {})
    return {key: min(100, base + training.get(key, 0))
            for key, base in zip(HORSE_ATTRIBUTES, BREED_ATTRIBUTES[breed])}


def riding_level(xp):
    # Persistent progression; level 1 at zero XP. Each successive level
    # takes more experience, and the score effect is deliberately bounded.
    from math import isqrt
    return 1 + isqrt(xp // 10)


def race_score(stats, course, skill=1, merit=0):
    return sum(v * w for v, w in zip(stats, course["weights"])) / 100 + min(18, (skill-1)*1.5) + merit


def arena_race(world, actor_id, breed, course_id):
    actor = world._actor(actor_id)
    world.arena_system.local(actor)
    if type(breed) is not str or breed not in world.state.horses.get(actor_id, []):
        raise ActionError("You do not own that racehorse")
    if type(course_id) is not str or course_id not in COURSES:
        raise ActionError("Unknown course")
    if world.minute - world.state.last_race_minute.get(actor_id, -RACE_COOLDOWN) < RACE_COOLDOWN:
        raise ActionError("You must rest between races")
    if actor.stamina < RACE_STAMINA_COST or actor.gold < RACE_ENTRY:
        raise ActionError("Not enough stamina or gold")
    if world.crown_gold + RACE_ENTRY < RACE_PURSES[0]:
        raise ActionError("The Arena treasury cannot fund the purse")
    transfer_gold(world, actor, None, RACE_ENTRY)
    actor.stamina -= RACE_STAMINA_COST
    xp = world.state.riding_xp.get(actor_id, 0)
    course = COURSES[course_id]
    seed = f"arena:{world.seed}:{actor_id}:{breed}:{course_id}:{world.minute}:{xp}".encode()
    private = getattr(world, "_private_rng_key", None)
    from .merits import perk_level
    merit = 2 * perk_level(world.state.merit_upgrades.get(actor_id, set()), "horsemanship")
    entries = [("player", HORSES[breed]["name"], tuple(horse_attributes(world, actor_id, breed).values()), riding_level(xp), merit)]
    entries += [(f"rival-{i}", name, stats, 1, 0) for i, (name, stats) in enumerate(zip(RIVAL_NAMES, RIVAL_STATS))]
    standings = []
    for index, (identifier, name, stats, skill, bonus) in enumerate(entries):
        # Each lap gets its own reproducible pace jitter, dampened by temperament.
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
    prize = RACE_PURSES[place-1]
    if prize:
        transfer_gold(world, None, actor, prize)
    earned = 3 + (3 if place == 1 else 1 if place <= 3 else 0)
    world.state.riding_xp[actor_id] = xp + earned
    horse_key = (actor_id, breed)
    world.state.horse_xp[horse_key] = world.state.horse_xp.get(horse_key, 0) + earned
    world.state.last_race_minute[actor_id] = world.minute
    result = {"breed": breed, "course": course_id, "laps": course["laps"], "placing": place,
              "xp": earned, "prize": prize, "riding_xp": xp+earned,
              "horse_xp": world.state.horse_xp[horse_key], "standings": standings,
              "race_id": len(world.events)+1}
    world.state.race_results[actor_id] = result
    world._emit("arena_race_completed", actor_id, breed, course_id, place, earned, prize)
    return result


def train_horse(world, actor_id, breed, attribute, stamina):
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
