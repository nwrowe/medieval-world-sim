# PvE encounters and bounties — playtest

The 35 non-village encounter sites have a difficulty and a named enemy. Existing
site IDs, geography, survey history and investigation results are preserved. The
encounter-facing names are an overlay on the original geography. Encounters are
optional and personal: two adventurers can fight at the same site without
interfering with one another.

| Tier | Map outline | Base foe stats | HP | Bounty |
| --- | --- | ---: | ---: | ---: |
| 1 | Green | 10 | 24 | 8g |
| 2 | Blue | 35 | 32 | 18g |
| 3 | Amber | 120 | 40 | 36g |
| 4 | Red | 450 | 52 | 65g |

Bandits favor precision, undead favor defense, and mages favor focus/resolve
and counter with mana-powered arcane bolts. These are starting balance values,
not level gates; the same attribute, equipment and hit calculations apply.
Tier 5 is reserved for future group encounters.

The Bounty Board in each city offers the six closest encounters. Accepting one
reserves its reward from the city treasury and reveals the target hex. Travel
to the site using the normal map; open Investigate under Location Services, then select Fight. The
player initiates all offensive rounds. The existing 90-second timer starts on
the first move; 15 rounds is the maximum. Victory awards combat XP and pays
the active matching bounty automatically. No stake, gold theft, or extra reward
is paid for encounters without a contract. Loss incapacitates the player;
retreat/draw does not. Sites have a per-player 60 game-minute victory cooldown
or 15 game-minute retry cooldown. Bounties expire after 24 game hours and can
be cancelled; either returns reserved gold to the issuing city. No reputation
or new currency is added.

Playtest priorities: starter equipment viability, higher-tier durability and
mage counters, travel distance, bounty payments versus training and recovery.
Non-humanoid art, multi-enemy dungeons, group bosses and loot tables can follow
once the solo loop is balanced.

## City gates and services

An actual city arrival displays a gate prompt; Enter opens the City Overview.
The overview is also available from City Services whenever the character is
in a city. It lists locally available services and personal pages, and the
map buildings route to those same existing pages. The shared city plan is
editable SVG in `web/static/city-map.mjs`: building coordinates, building art,
roads, wall outline, towers, and scenery are independent. Individual cities
can later receive their own layouts without recreating the illustration.
The old Tavern Pass Time buttons are removed; administrative and development
clock controls are unchanged.

## PvE Renown

Each achievement awards one claimable Renown. Credit is lifetime and
account-specific; abandoning or losing an encounter does not count.

| Achievement | Milestones |
| --- | --- |
| Monster Hunter I–V | 1, 10, 50, 100, 500 PvE victories |
| Bounty Hunter I–V | 1, 10, 50, 100, 250 completed bounties |
| Dungeon Delver I–III | 5, 15, 30 distinct encounter sites defeated |
| Seasoned Adventurer | Defeat a Tier 2 encounter |
| Veteran Slayer | Defeat a Tier 3 encounter |
| Dreadbane | Defeat a Tier 4 encounter |

Existing encounter history qualifies; new victories record their actual
difficulty tier so future tuning does not change the reward eligibility.

## Shared caravan combat rounds

New interactive caravan raids use one action per living raider each round.
The party may choose different living targets; once all have acted, every
surviving guard and active escort counters once. Counterattacks rotate among
living raiders, skip incapacitated characters, and cost defenders no stamina.
Killing a defender before the response phase prevents their counterattack.
Guard protection is a six-point reserve for the entire response phase, not
six points per incoming attack. Failed escape consumes the raider's action;
successful escape removes them from the round and its response targets.
The existing 180-second timer and 15-round-per-opponent draw rule remain.
The combat client plays individual committed strikes 750 ms apart, including
those triggered by a party member. This rule applies to new raids; historical
battles and replayed journals retain their original rules. Random NPC ambush
defense and individual PvE encounters are unchanged.
