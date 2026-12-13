"""The innkeeper-led Fallen Star tutorial, versioned independently of old saves."""
from dataclasses import dataclass
from .story import Objective

TUTORIAL_ID = "fallen_star_v3"
ALDERWICK_ID = "site-035"
THIEF_SITE_ID = "alderwick-thief"
THIEF_HEX = (19, 22)  # The wooded hex immediately east of Alderwick.
STARTING_QUEST_GOLD = 36


@dataclass(frozen=True)
class Quest:
    id: str
    title: str
    text: str
    objectives: tuple[Objective, ...]
    conclusion: str
    gold: int = 0
    location: str = "village"  # Where the quest is turned in.


def obj(key, label, page, target=1):
    return Objective(key, label, target, page)


STAGES = (
    (Quest("shelter", "A Door Still Open",
        "You wake beneath an unfamiliar sky. Cold earth presses against your palms, and the last "
        "thing you remember is a flash of white light. Your clothes are damp, your pockets empty. "
        "Beyond a stand of alders, smoke curls from a handful of thatched roofs. A wooden sign "
        "swings in the wind: Alderwick. You recognize the words, but not the place. "
        "The smell of a hearth draws you toward a modest inn. Perhaps someone there can tell you where you are.",
        (obj("innkeeper", "Speak with the innkeeper at the Tavern", "tavern"),),
        "The innkeeper, Elin, studies your muddy boots. ‘A room costs coin, stranger. I cannot "
        "feed every lost soul who comes through my door. But there is work to be done, if you are willing.’"),),
    (Quest("firewood", "An Honest Day's Work",
        "Elin points to an empty woodpile beside the hearth. ‘Bring me two bundles of timber. "
        "The woodlands just outside the village should have what I need. Don't cut down our "
        "own trees, mind you. Bring the timber back here and I'll pay you fairly.’",
        (obj("wood", "Gather 2 Timber outside Alderwick", "gathering", 2),
         obj("village", "Return to Alderwick with the timber", "world")),
        "Elin takes the wood and counts out twenty-four coins. For the first time since you "
        "arrived, someone smiles at you. ‘Perhaps you aren't entirely helpless after all.’", 24),),
    (Quest("thief", "A Debt in Steel",
        "Elin lowers her voice. ‘A cutpurse stole a pouch from the inn and fled into the eastern "
        "woods. I cannot leave my guests. Take this old dagger, if you are willing to help. "
        "Equip it before you go. Look for the thief in the hex immediately east of Alderwick (19, 22).’",
        (obj("weapon", "Equip a weapon", "equipment"),
         obj("thief", "Defeat Elin's Cutpurse in the eastern woods", "world"),
         obj("village", "Return to Alderwick", "world")),
        "You return with the stolen pouch. Elin's relief is plain. ‘Keep the dagger, and take "
        "these twelve coins. But one lucky fight doesn't make you ready for the road. "
        "You ought to learn how to defend yourself properly.’", 12),),
    (Quest("training", "Steel and Resolve",
        "At the village common, a small training yard stands between the houses. Elin suggests "
        "you spend a little time there. ‘The road is less forgiving than that cutpurse. "
        "Strength, skill, and a steady hand may save your life.’",
        (obj("training", "Spend 10 Stamina training any combat attribute", "training-yard", 10),),
        "You leave the yard with aching muscles and a little more confidence."),
     Quest("rest", "A Roof for the Night",
        "Now that you've earned some coin, Elin offers you a room at the usual price. "
        "The road can wait until you have rested.",
        (obj("room", "Rent a room at the Alderwick Tavern", "tavern"),),
        "Warmth and a bed feel like luxuries after the cold ground."),
     Quest("letter", "The Waykeeper's Letter",
        "Elin introduces you to Mara Venn, a waykeeper sheltering at the inn. Mara wears a "
        "four-pointed star. ‘The old stories say a star once fell upon this land. Strange "
        "powers appeared in its wake. If you want answers, the scholars of Crownreach may help.’ "
        "She offers to mark the route on your map.",
        (obj("waykeeper", "Speak with Mara at the Tavern", "tavern"),),
        "You tuck Mara's letter into your coat. A road to Crownreach lies southwest.")),
    (Quest("road", "The Road to Crownreach",
        "Alderwick has begun to feel familiar, but the questions that brought you here remain. "
        "Mara's map marks Crownreach to the southwest. Follow the route to the city's gates.",
        (obj("city", "Arrive in Crownreach", "world"),),
        "The city's walls rise ahead, their banners bearing the same star as Mara's pendant. "
        "You are no longer quite the stranger who woke beneath the alders.", location="city"),),
    (Quest("armory", "Tools of the Trade",
        "Crownreach's armorers sell weapons and protective equipment. You already have a dagger; "
        "learn where to obtain better gear as your fortunes grow.",
        (obj("armory", "Visit the Armory in Crownreach", "armory"),),
        "The armorer explains the value of a sound blade and well-fitted armor.", location="city"),
     Quest("magic", "Echoes of the Fallen Star",
        "A scholar tells you that magic appeared after the Fall, though nobody agrees why. "
        "Try studying and practicing a spell. Mastery will come with time.",
        (obj("study", "Begin studying any spell", "magic"),
         obj("practice", "Practice a spell once", "magic")),
        "The experience raises more questions than answers.", location="city"),
     Quest("guilds", "Shared Purpose",
        "Not everyone in Crownreach walks alone. Guilds bring together people with common "
        "interests and ambitions. Learn about them; you need not join one today.",
        (obj("guild", "Visit the Guilds page", "guilds"),),
        "You begin to understand how people make a place for themselves in the realm.", location="city")),
    (Quest("oath", "An Oath of Your Own",
        "Mara's letter ends with a story: survivors of the Fall gathered beside a mere and "
        "swore to rebuild what they had lost. Their words are forgotten, but the name Oathmere "
        "remains. Your own oath is yours to choose. Seek knowledge, pursue a craft, or protect "
        "the roads. Perhaps someday you will discover what brought you here.",
        (), "Every legacy begins with an oath.", location="city"),),
)
QUESTS = {q.id: q for stage in STAGES for q in stage}
QUEST_STAGE = {q.id: i for i, stage in enumerate(STAGES) for q in stage}


def village_position(world):
    site = next(s for s in world.geography.sites if s.id == ALDERWICK_ID)
    return site.x, site.y


def at_alderwick(world, actor):
    return actor.destination is None and actor.wilderness_hex == village_position(world)
