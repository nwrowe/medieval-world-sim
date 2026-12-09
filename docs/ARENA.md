# Arena (racing and the Gauntlet)

The former Track service is now the Arena, retaining the same settlement map
marker and service identifier for compatibility.

## Horse racing

The three existing horse breeds and player ownership/riding experience carry
forward. Every horse has speed, acceleration, endurance, agility and temperament
on a 1–100 scale. Train a chosen stat for five stamina per point. Breed profiles
favor different distances: Sprint (one lap), Circuit (two), Endurance (three).
Riding XP accumulates onto riding levels; each horse also keeps its lifetime XP.

Each race has the player and five NPC horses. The server computes the per-lap
splits with course-specific weights, riding skill, the Horsemanship renown
upgrade, and bounded randomness moderated by temperament. The client replays
those committed splits and cannot influence a result.

Initial settings: 10g and 15 stamina per race; 30g/16g/10g purses for first,
second and third; 60 simulation-minute cooldown shared with legacy races.
The old race command remains compatible with saved journals.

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
their outcome. The temporary gladiators are private, not normal attack targets.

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

Arena category: Stablehand, Rider, Horse Trainer, Race Veteran I–IV, Race
Champion I–V, Arena Contender (five bouts), Run the Gauntlet (ten bouts in one
run), Gladiator I–III (5/25/100 full runs), and the existing Horsemanship upgrade.

Multiplayer races, breeding, other arena events, and seasonal tournaments are
intentionally deferred. Initial numbers are subject to playtest balancing.
