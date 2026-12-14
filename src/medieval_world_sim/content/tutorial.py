"""The innkeeper-led Fallen Star tutorial, versioned independently of old saves."""
from dataclasses import dataclass, replace
from pathlib import Path
from .story import Objective
from .tutorial_text import load_tutorial_text, apply_quest_text, apply_dialogue_text

LEGACY_TUTORIAL_ID = "fallen_star_v3"
DIALOGUE_TUTORIAL_ID = "fallen_star_v4"
GUIDED_ROUTE_TUTORIAL_ID = "fallen_star_v5"
PREVIOUS_TUTORIAL_ID = "fallen_star_v6"
TUTORIAL_ID = "fallen_star_v7"
CURRENT_RULE_VERSIONS = (PREVIOUS_TUTORIAL_ID, TUTORIAL_ID)
ROUTE_VERSIONS = (GUIDED_ROUTE_TUTORIAL_ID, *CURRENT_RULE_VERSIONS)
DIALOGUE_VERSIONS = (DIALOGUE_TUTORIAL_ID, *ROUTE_VERSIONS)
TUTORIAL_VERSIONS = (LEGACY_TUTORIAL_ID, *DIALOGUE_VERSIONS)
ALDERWICK_ID = "site-035"
THIEF_SITE_ID = "alderwick-thief"
LEGACY_FIREWOOD_HEX = (19, 22)
FIREWOOD_HEX = (20, 22)  # Woods east of Alderwick.
LEGACY_THIEF_HEX = LEGACY_FIREWOOD_HEX
THIEF_HEX = (18, 20)  # Northern woods, two hexes from Alderwick.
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


# Keep the original v3 definitions intact: journal replay uses the exact rules
# under which a character was created.
OPENING_SCENES = (
    "You awaken to the smell of cookfires, your stomach aching in hunger. Cold earth presses in on you. "
    "You stand unsteadily, brushing off stray leaves and twigs. Your clothes are damp, and your pockets "
    "are empty. Looking around, you see a stand of alder trees, and smoke curls from a handful of "
    "thatched roofs in the distance. Unsure of what to do, you make your way towards the homes.",
    "You approach the small village as twilight fades to dusk. There is just enough light to read a "
    "wooden sign that swings at the entrance: Alderwick. You play the word in your mind, testing it. "
    "Do you know this place? Uncertain, you continue toward the center of town and the smell of "
    "cooking meats and breads.",
    "The dirt path is empty of people as you approach the only stone building in the village. "
    "A board over the doorway shows an image of a jumping fish. Voices and laughter are heard "
    "from within. You have no coin, but you could use a warm meal and some information on where you are.",
)
DIALOGUE = {
    "unopened": ("A woman moves between the tables, watching you closely.", (("speak", "Speak with Elin", "greeting"),)),
    "greeting": (
        "The inn's patrons go silent as you enter, curious yet wary of the newcomer. A graying, "
        "heavyset woman shuffles towards you, eyeing your dirty boots. ‘There is warm stew and fresh "
        "baked bread, but food and drink cost coin, stranger.’",
        (("no_coin", "I have none", "work"), ("where", "Where am I?", "where")),
    ),
    "where": (
        "The innkeeper furrows her brow, a touch of concern showing through her stern demeanor. "
        "‘This is Alderwick, of course, just a stone's throw from Crownreach and the heart of the "
        "Aurelian Empire. Now are you going to hand over some coin or continue to waste my time?’",
        (("no_coin", "I have none", "work_after_where"),),
    ),
    "work": (
        "‘I cannot feed every lost soul who comes through my door.’ The innkeeper looks you up and "
        "down, considering. ‘But there is work to be done, if you are willing. I bet you're going "
        "to ask me for a room for the night, as well?’",
        (("yes", "Yes, please", "welcome"),),
    ),
    "work_after_where": (
        "‘Well, I cannot feed every lost soul who comes through my door.’ The innkeeper looks you up "
        "and down, considering. ‘But there is work to be done, if you are willing. I bet you're "
        "going to ask me for a room for the night as well?’",
        (("yes", "Yes, please", "welcome"),),
    ),
    "welcome": (
        "The innkeeper grunts in annoyance. ‘Welcome to Alderwick.’",
        (),
    ),
}
MORNING_SCENE = (
    "Refreshed from a good night's rest, you make your way down from your room towards the common "
    "area. Elin the innkeeper greets you as you arrive, her tone stern but welcoming as she points "
    "to an empty woodpile beside the hearth. ‘Bring me four bundles of dry timber. The woodlands "
    "just outside the village should have what I need. Don't cut down our own trees, mind you; "
    "find something that has already fallen but hasn't gone to rot. Bring the timber back here "
    "and your room and food is paid.’"
)
V4_STAGES = (
    (replace(QUESTS["shelter"], title="A Stranger at Dusk", text=" ".join(OPENING_SCENES),
             objectives=(obj("innkeeper", "Speak with the tavern innkeeper", "tavern"),),
             conclusion="Elin offers you a meal and a room for the night in exchange for tomorrow's work. "
                        "You awaken rested, with your health and stamina restored."),),
    (replace(QUESTS["firewood"], text=MORNING_SCENE,
             objectives=(obj("wood", "Gather 4 Timber outside Alderwick", "gathering", 4),
                         obj("village", "Return to Alderwick with the timber", "world")),
             conclusion="Elin examines the dry timber and nods approvingly. ‘That settles your room "
                        "and food, stranger. You kept your word.’", gold=0),),
    *STAGES[2:],
)
# V5 deliberately changes quest rewards, encounter geography and stage
# membership. Old journals keep the exact earlier definitions.
V5_WORK = (
    "‘Well, I cannot feed every lost soul who comes through my door.’ The innkeeper looks you up "
    "and down, considering. ‘But there is work to be done, if you are willing.’ She stops, eyeing "
    "you suspiciously. ‘You're going to ask me for a room for the night as well, aren't you?’"
)
V5_DIALOGUE = {
    **DIALOGUE,
    "unopened": ("You step towards the inn and open the door.", (("speak", "Step into the tavern", "greeting"),)),
    "work": (V5_WORK, DIALOGUE["work"][1]),
    "work_after_where": (V5_WORK, DIALOGUE["work_after_where"][1]),
}
V5_MORNING = (
    "Refreshed from a night's rest, you make your way down from your room towards the common area. "
    "The innkeeper greets you and points to the dwindling woodpile beside the hearth. "
    "‘Bring me four bundles of dry timber. The woodlands just outside the village should have what I need. "
    "Don't cut down our own trees, mind you; find something that has already fallen but hasn't gone to rot. "
    "Bring the timber back here and your room and board is paid.’"
)
V5_STAGES = (
    V4_STAGES[0],
    (replace(V4_STAGES[1][0], text=V5_MORNING),),
    (replace(QUESTS["thief"],
             text="‘If you're going to hang around here, I have a job for you that I'd rather not burden my staff with.’ "
                  "Elin lowers her voice. ‘A cutpurse stole a pouch from the inn and fled into the northern woods. "
                  "I cannot leave my guests. Take this old dagger, if you are willing to help. Equip it before you go. "
                  "Look for the thief in the area north of Alderwick (18, 20). I'm willing to pay you a share of the gold you recover.’",
             objectives=(obj("weapon", "Equip a weapon", "equipment"),
                         obj("thief", "Defeat Elin's Cutpurse in the northern woods", "world"),
                         obj("village", "Return to Alderwick", "world")),
             conclusion="You return to the tavern with the stolen pouch. Elin's relief is plain. "
                        "‘Keep the dagger, and take these coins in payment.’ Elin looks you up and down, appraising. "
                        "‘But one lucky fight doesn't make you ready for the road. You ought to learn how to defend yourself properly.’",
             gold=30),),
    (replace(QUESTS["training"], text="A small training yard stands between the houses of Alderwick. "
                                    "Get some training in before venturing out farther."),
     QUESTS["letter"]),
    *V4_STAGES[4:],
)
# Current tutorial rules stay here; only prose is editable in tutorial_text.json.
# V6 retains the V5 structure except the magic objective no longer requires practice.
V6_RULES = (
    *V5_STAGES[:5],
    tuple(replace(q, objectives=tuple(o for o in q.objectives if o.key != "practice"))
          if q.id == "magic" else q for q in V5_STAGES[5]),
    V5_STAGES[6],
)
# V7 adds the quest-item drop and single-step finale. Freeze V6 prose for
# historical journals, keeping tutorial_text.json the only active writing file.
V6_TEXT = load_tutorial_text(V6_RULES, V5_DIALOGUE, Path(__file__).with_name("tutorial_text_v6.json"))
TUTORIAL_TEXT = load_tutorial_text(V6_RULES, V5_DIALOGUE)
V6_STAGES = apply_quest_text(V6_RULES, V6_TEXT)
V7_STAGES = apply_quest_text(V6_RULES, TUTORIAL_TEXT)
STOLEN_POUCH = "stolen_coin_pouch"
QUEST_ITEM_NAMES = {STOLEN_POUCH: "stolen coin pouch"}
OPENING_SCENES_BY_VERSION = {DIALOGUE_TUTORIAL_ID: OPENING_SCENES,
                             GUIDED_ROUTE_TUTORIAL_ID: OPENING_SCENES,
                             PREVIOUS_TUTORIAL_ID: tuple(V6_TEXT["opening_scenes"]),
                             TUTORIAL_ID: tuple(TUTORIAL_TEXT["opening_scenes"])}
DIALOGUE_BY_VERSION = {DIALOGUE_TUTORIAL_ID: DIALOGUE,
                       GUIDED_ROUTE_TUTORIAL_ID: V5_DIALOGUE,
                       PREVIOUS_TUTORIAL_ID: apply_dialogue_text(V5_DIALOGUE, V6_TEXT),
                       TUTORIAL_ID: apply_dialogue_text(V5_DIALOGUE, TUTORIAL_TEXT)}
STAGES_BY_VERSION = {LEGACY_TUTORIAL_ID: STAGES, DIALOGUE_TUTORIAL_ID: V4_STAGES,
                     GUIDED_ROUTE_TUTORIAL_ID: V5_STAGES, PREVIOUS_TUTORIAL_ID: V6_STAGES, TUTORIAL_ID: V7_STAGES}
QUEST_STAGE_BY_VERSION = {version: {q.id: i for i, stage in enumerate(stages) for q in stage}
                          for version, stages in STAGES_BY_VERSION.items()}

QUESTS_BY_VERSION = {version: {q.id: q for stage in stages for q in stage}
                     for version, stages in STAGES_BY_VERSION.items()}
REWARD_BY_VERSION = {version: sum(q.gold for q in quests.values())
                     for version, quests in QUESTS_BY_VERSION.items()}


def thief_hex(version):
    return THIEF_HEX if version in ROUTE_VERSIONS else LEGACY_THIEF_HEX


def firewood_hex(version):
    return FIREWOOD_HEX if version in CURRENT_RULE_VERSIONS else LEGACY_FIREWOOD_HEX


def village_position(world):
    site = next(s for s in world.geography.sites if s.id == ALDERWICK_ID)
    return site.x, site.y


def at_alderwick(world, actor):
    return actor.destination is None and actor.wilderness_hex == village_position(world)
