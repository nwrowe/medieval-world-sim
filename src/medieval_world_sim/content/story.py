"""Versioned, data-driven first story. IDs are durable quest-save identifiers."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Objective:
    key: str
    label: str
    target: int
    page: str


@dataclass(frozen=True)
class Chapter:
    id: str
    title: str
    text: str
    objectives: tuple[Objective, ...]
    conclusion: str
    button: str
    lore_title: str
    lore: str


STORY_ID = "fallen_star_v1"
CHAPTERS = (
    Chapter("letter", "A Stranger at the Gates",
            "Crownreach rises before you, its banners bearing a slender four-pointed star. "
            "At the gate a weathered waykeeper, Mara Venn, hands you a folded letter. "
            "‘Long before these walls stood, a star fell from the heavens. They say the land "
            "changed that night. Whatever brought you here, you have a chance to make a life of your own.’",
            (), "Mara points towards the city. ‘Start by learning to look after yourself. The roads can wait.’",
            "Accept the letter", "The Fall",
            "Generations ago a star fell upon the realm. Strange powers appeared in its wake. "
            "No surviving account agrees on where it landed or what it truly was."),
    Chapter("steel", "Steel and Resolve",
            "Mara's letter directs you to the Training Yard and the Armory. "
            "You do not need to be a great warrior, but a little preparation can mean the "
            "difference between a safe journey and a long stay in an infirmary.",
            (Objective("training", "Spend stamina training any combat attribute", 10, "training-yard"),
             Objective("weapon", "Equip a weapon from your Equipment page", 1, "equipment")),
            "You have taken your first steps towards defending yourself. Mara's letter mentions "
            "a second destination: the scholars who study the strange legacy of the star.",
            "Continue", "The Waykeepers",
            "Waykeepers are ordinary travelers and guides who keep the roads and local customs alive. "
            "Many wear the star as a reminder of the promises made after the Fall."),
    Chapter("echoes", "Echoes of the Fallen Star",
            "A scholar's note is tucked inside the letter. ‘Our oldest records describe the night "
            "the sky burned, and the first people who could move power with thought alone. "
            "Even now nobody knows whether the star brought magic here, or merely awakened it.’ "
            "Try your hand at a first spell. Mastery will come with time.",
            (Objective("study", "Begin studying any spell in Magic", 1, "magic"),
             Objective("practice", "Practice any spell once, even if the attempt fails", 1, "magic")),
            "The experience leaves you with more questions than answers. "
            "The scholar suggests that the oldest evidence lies beyond the city walls.",
            "Continue", "Starlight and Magic",
            "Magic is known across Oathmere, but its origins remain disputed. "
            "Some scholars attribute it to fragments of the fallen star; others believe it changed the world itself."),
    Chapter("road", "Beyond the Walls",
            "The roads lead past fields, forgotten shrines, and the broken remains of older settlements. "
            "Mara asks for no great expedition: simply step beyond the gates and complete a journey on the world map.",
            (Objective("journey", "Complete a journey to a different map hex or settlement", 1, "world"),),
            "A world stretches beyond Crownreach, far larger than the stories told at its gates. "
            "Your next destination is yours to choose.",
            "Continue", "A Realm of Remnants",
            "The roads of Oathmere connect surviving settlements. Ancient ruins and abandoned monuments "
            "hold scattered clues to what happened after the Fall."),
    Chapter("oath", "An Oath of Your Own",
            "The closing lines of Mara's letter read: ‘After the Fall, people gathered beside a mere "
            "and swore to rebuild what had been lost. Their words are gone, but the name Oathmere remains. "
            "No one can tell you what oath to swear today. That choice belongs to you.’",
            (), "Your journey is your own. Pursue a craft, seek knowledge, protect travelers, "
            "or venture into the unknown. Every legacy begins with an oath.",
            "Choose my own path", "The First Oath",
            "An old tradition holds that survivors of the Fall gathered by a lake and pledged "
            "to rebuild the realm. Its location, the exact words, and even the participants are disputed."),
)
OBJECTIVE_TARGETS = {o.key: o.target for chapter in CHAPTERS for o in chapter.objectives}
