# Combat attributes

The live single-player and multiplayer game use six independently trainable
attributes. Character level still raises health and mana capacity; equipment,
lineage traits, spell mastery, and Renown remain meaningful.

| Attribute | Combat effect |
|---|---|
| Strength | Physical damage |
| Defense | Physical damage resistance |
| Precision | Chance to land physical and offensive spell attacks |
| Agility | Chance to evade |
| Focus | Magical damage and combat support spell potency |
| Resolve | Magical damage resistance |

## Starting allocation and training

New characters allocate exactly 100 whole points after lineage selection, with
a minimum of one per attribute. The suggested balance is 17/17/17/17/16/16.
No subclasses or locked builds. Players may train any attribute at a training
yard in each city and in Alderwick (18,22). Training uses any available multiple
of five stamina. Each five-stamina set increases the trained base attribute by
`1 + (S / 100)^0.60`, where `S` is the current base attribute (including retained
fractional progress, excluding Renown). The threshold and exponent are centralized
in the combat attributes module. Fractional points are stored in millionths and
carry over between sessions; the displayed whole attribute is used in combat.
A batch recalculates after each five stamina, so splitting training has no effect.
Training is
not permitted while traveling, incapacitated, or fighting. The same server
validation and journal durability apply in both game modes.

## Combat balance

These are initial playtesting values, not a final balance target:
- Hit probability is 0.10 + 0.85 / (1 + (Agility / (2 × Precision))^1.5).
  Equal attributes give about 73% accuracy. Extreme specialization still leaves
  a chance to hit and miss.
- Physical weapon damage scales by 2 × Strength / (Strength + Defense), using
  effective attributes and existing lineage bonuses, then localized armor
  mitigation, damage variation, and critical hits. Fists remain available.
- Damaging spells use the Focus/Resolve ratio instead of physical armor.
  Combat support spells scale with Focus; mana remains a separate resource.
- Base critical rate is 10%; a critical attack does 1.5× damage (rounded).
- Each of the six attribute Renown tracks provides +2% of the base attribute
  per purchased level. The critical-rate track adds one percentage point per
  level. All seven tracks have the existing five-level progression and
  sequential purchase costs. Bonuses do not compound or alter trained points.
- Caravan guards and raiders have tier-scaled attributes and share combat math.
  The existing turn limits, timeout rules, stamina, and automatic defense
  behavior are unchanged.

## Migration

Existing characters receive the balanced starting baseline plus all previously
earned Strength and Defense above one, including the weapons capstone. They
do not need to register again. The journal records a rules cutover so historical
combat and prior checkpoints restore under their original rules before the new
attributes activate. New training, allocations, and Renown purchases are
replayed normally. Training actions recorded before the scaling update keep
their original one-point-per-five-stamina gains; later training applies the
power curve. Records made under the initial 0.8 exponent replay with that
exponent, while subsequent training uses 0.60. Older checkpoints start with
zero fractional progress.
