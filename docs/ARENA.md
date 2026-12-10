# Arena (racing, the Gauntlet, and archery)

The former Track service is now the Arena, retaining the same settlement map
marker and service identifier for compatibility.

## Horse racing and Stables

Buy horses at the city Stables. The Arena offers races and the Gauntlet, not
horse sales or stamina-funded horse training. The three breeds retain fixed
speed, acceleration, endurance, agility, and temperament attributes. Lifetime
horse XP and rider XP improve execution (bounded), while race-day form and
per-segment RNG prevent outcomes from being certain.

| Course | Race distance | Oval circumference | Inspiration |
|---|---:|---:|---|
| Meadowring | 18f | 9f | Saratoga main dirt oval |
| Crownfield | 20f | 8f | Churchill Downs / Derby |
| Flintcourse | 19f | 8f | Pimlico / Preakness |
| Longreach | 24f | 12f | Historic Belmont Park |

Sources: [NYRA media guide](https://assetsv2.nyra.com/filer_public/a4/3c/a43c3ce4-9409-43f1-8cb0-dcaa90f40643/mediaguide2025_web.pdf),
[Churchill Downs media guide](https://www.kentuckyderby.com/wp-content/uploads/sites/2/2025/04/MKTG-1851_2025-Media-Guide_Phase-1_v1.2_pages_compressed_compressed-1.pdf),
[Pimlico media guide](https://www.pimlico.com/wp-content/uploads/2024/02/2024-MJC-Media-Guide_Section_1_WEB.pdf),
[Jockey Club track specifications](https://www.thejockeyclub.com/factbook/Chronicle/2022_Chronicle.pdf).
The oval designs are scaled approximations, not surveyed plans. Home-stretch
lengths inform the finish location; straight-to-turn ratios and gameplay surface
advantages are design choices. Longer courses reward endurance and fatigue
resistance, while the compact Flintcourse favors acceleration and agility.
Fast, Good, Sloppy and Muddy going and the course are selected randomly by
the authoritative server on entry. Wet ground penalizes horses differently
according to agility and temperament.

Horse Racing has Racing, My horses, and a placeholder Custom races tab.
Select an active owned horse under My horses. Stables lists owned horses and
horses for sale, with confirmed sales at half the catalog purchase price
(rounded down); sold horses lose their individual experience. If the active
horse is sold, the first remaining horse becomes active.

Entry is free (no gold or stamina), with no purse or extra cooldown. One race
may be underway per player. The race starts 60 real seconds after entry.
Every lane starts its race distance before a common finish, compensating for
the larger radius of outer lanes, including races spanning multiple laps.
Races now cover twice the original distance at the original simulated pace.
The server generates equal-distance splits; the markers and live standings
use the same lap-aware track positions, with progress percentages showing
distance covered. Finish times replace percentages as each contestant finishes.
The racing landing page shows the active horse and rider level, not an old
track. A completion notification displays course and place. No placing or XP appears in the Chronicle until
the final racer finishes; experience is then awarded exactly once using a
durable trusted-clock record. Completed races can be replayed from Chronicle.
Previous paid race commands are replay-only. Custom races with other players
are deferred (lobby, synchronization, and race privacy need dedicated design).

## Target archery

Five arrows per contest. Choose a 20, 40, or 60 yard target for each arrow.
Concentric rings award up to 5, 10, or 15 points respectively. Longer targets
are harder to hit; Precision and Focus reduce shot spread. The authoritative
server rolls each shot, stores last and personal-best results, and records
completed scores in the Chronicle. No gold or stamina cost, no monetary reward.

Two-player archery uses a city-local matchmaking lobby: create an open game
or join one hosted by another connected player. The host shoots first and
players alternate five arrows each with the same target options as solo play.
The server verifies turns and scores, and the higher total wins (equal totals
are draws). The scoreboard and most recent shot update for both players.
Hosts may cancel waiting games; leaving an active match forfeits it. Matches
and the latest result persist across reconnects and server restarts. There is
no entry cost or monetary reward.

## The Gauntlet

Ten increasingly difficult individual opponents, including a Runewarden who
uses magic. Each bout is ordinary turn-based combat, with first attack controlled
by the player, 15-round cap, and 90-second timer beginning as soon as each
bout opens. The timer never resets on the first attack.

The first opponent is already a formidable trained fighter, with difficulty
rising steeply through ten stages; the top stages are intended for highly
developed characters. The city reserves the maximum purse in escrow on entry.
A player sees a decision dialog after each victory to take the cumulative
purse and leave or risk it on the next opponent. Losing,
fleeing or drawing during a bout forfeits the unclaimed purse. Clearing all ten
automatically pays 220g. Gauntlet attacks, guard moves, and spells cost no stamina, including entry.
Health, mana, and gear wear carry over; no ordinary regeneration or other
active gameplay commands during an unfinished run.
An abandoned between-fight checkpoint banks its purse after 30 simulation
minutes and releases the participant. One entry per realm day, resetting at
midnight. Attempts consume the daily entry when they begin, regardless of
their outcome. The temporary gladiators are private, not normal attack targets. Results retain
completion date and elapsed wall-clock time from entry through the last bout
or claim, including time spent between bouts. Best results prioritize opponents
defeated, then a full completion, then fastest elapsed time.

| Opponent | Cumulative purse |
|---|---:|
| Arena Recruit | 5g |
| Pit Brawler | 10g |
| Bronze Swordsman | 18g |
| Shieldbearer | 30g |
| Iron Duelist | 45g |
| Ashen Blade | 65g |
| Runewarden | 90g |
| Veteran Gladiator | 120g |
| The Iron Sentinel | 160g |
| Arena Champion | 220g |

## Renown

Arena category: Stablehand, Rider, Seasoned Mount (50 horse XP), Race Veteran I–IV, Race
Champion I–V, Arena Contender (five bouts), Run the Gauntlet (ten bouts in one
run), Gladiator I–III (5/25/100 full runs), and the existing Horsemanship upgrade.

Multiplayer races, breeding, and seasonal tournaments are
intentionally deferred. Initial numbers are subject to playtest balancing.
