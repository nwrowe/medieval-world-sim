# Solo dungeons — first playtest

## Hollowmere Crypt

One optional dungeon at the existing Hollowmere Crypt site (24, 24 in the canonical map). Discover or travel to the site, then open Investigate and select Enter dungeon. The room sequence is authored in `content/dungeons.py`, and uses the same private turn-based PvE combat as normal bounties. No specific weapon, spell, or build is required; physical, magic, and hybrid builds share the same route. Three rooms increase in difficulty.

| Room | Foe | Level | Base combat attributes |
| --- | --- | --- | --- |
| Entrance passage | Restless Sentry | 1 | 8 |
| Burial chamber | Crypt Revenant | 1 | 10 |
| Inner sanctum | Hollowmere Guardian | 2 | 15 |

Undead use the existing PvE archetype modifiers. Standard stamina entry cost and combat XP apply per encounter. Life and mana carry forward; no scripted healing. A player may pause between encounters or leave and return. A loss, retreat or draw ends the run; the next attempt becomes available at the following Oathmere midnight. A completed run can claim treasure once, then resets at the next midnight. Unclaimed treasure does not expire and cannot reroll. No initial gold payout, no effect on regular bounty contracts, daily mission progress or existing PvE Renown counts.

## Versioned initial loot table

A single treasure roll at dungeon completion, as follows:

| Chance | Treasure |
| --- | --- |
| 45% | 2 old coins |
| 35% | 2 grave moss |
| 15% | 1 sealed reliquary |
| 5% | 1 bronze ward ring (65 quality, worn, dungeon provenance) |

All entries use the existing item/equipment registry. New content can introduce its own loot tables in `content/loot.py`. Keep deployed table versions immutable to preserve replay. Multiplayer uses the existing persisted private RNG key, with a stable run-specific identity; reward selection is never client-controlled. The player needs room in inventory to claim their already determined reward, and both gear and stackable items enter the durable ownership ledger on claim.

## Scope and follow-up

This is an intentionally small sequential combat expedition, not a procedural dungeon map or cooperative encounter yet. The existing site bounty and ordinary investigation choices remain separate. Test difficulty on physical, magical and hybrid builds, the perceived value of rewards, and the once-per-day retry rule before scaling content. Dedicated dungeon Renown, unique equipment designs, room choices, traps, branching maps, and cooperative boss mechanics are future work.
