"""Visual choices only; never affect attributes or equipment ownership."""
from ..errors import ActionError

OPTIONS = {
    "hair": ("bald", "short02", "short04", "bob02"),
    "hairColor": ("brown", "black", "auburn", "blond", "silver"),
    "eyeColor": ("brown", "blue", "green", "black"),
    "skinTone": ("fair", "light", "medium", "tan", "deep", "orcGreen", "purple"),
}

def valid_appearance(value):
    return (type(value) is dict and set(value) == set(OPTIONS) and
            all(type(value[k]) is str and value[k] in OPTIONS[k] for k in OPTIONS))

def appearance_for(actor):
    if valid_appearance(actor.appearance):
        return dict(actor.appearance)
    return {"hair":"short02", "hairColor":"brown", "eyeColor":"brown",
            "skinTone":"orcGreen" if actor.lineage == "orc" else "fair"}

def change_appearance(actor, appearance):
    if actor.kind != "human" or not actor.lineage_selected:
        raise ActionError("Choose your lineage first")
    if not valid_appearance(appearance):
        raise ActionError("Choose valid hair, eye and skin options")
    actor.appearance = dict(appearance)
