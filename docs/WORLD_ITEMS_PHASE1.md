# World items — Phase I

## Design decision: scarcity, utility and market evidence

There is no Common/Rare/Legendary field and no rarity multiplier on stats or
price. Supply comes from location-specific sources, finite gathering stock,
weighted investigation outcomes, recipes, and labor. Demand comes from actual
uses and player choices. A difficult-to-find item may be cheap; a widely used
material can become expensive. Any fixed NPC quotes are distinct from player
market evidence. Existing equipment retains numerical quality and condition;
its individual stats, not a color or rarity name, determine usefulness.

The Search → Items catalog shows the item type, description, source, use,
available NPC merchant quotes, lowest stackable listing ask in discovered
cities, and the volume-weighted price of up to the last 20 completed stackable
market purchases (with transaction count and units). No sales means no observed
price. The sample is realm-wide for public market transactions, not private
trades or household demand. Equipment is not averaged across potentially very
different quality/condition. Asking prices alone do not establish value.
A small sample is not a reliable appraisal; manipulation is possible, so this
statistic is informational and never sets NPC prices or gold awards. Prices
reflect the latest snapshot.

## Catalog and acquisition

113 current game item types: 92 stackable goods and 21 equipment kinds.
The 74 new stackable goods include 32 investigation finds and 42 manufactured
products. The full data catalog is `content/items.py`, with existing equipment
definitions in `content/equipment_specs.py`. No geography has been regenerated.
The nine original terrain resources still use existing gather/merchant rules.

Investigations can replace their ordinary material reward with one site-specific
find. Conditional on investigation success, survey/scavenge/delve have 35/55/75%
chances of choosing a special find; relative weights inside the site table
determine which single item appears. The existing stamina, cooldown, capacity,
failure and keyed deterministic RNG rules still apply. No terrain deposits have
been silently added. The historical journal cutover retains old outcomes.

Examples:
- Abandoned mines: copper, tin, silver, garnet.
- Caverns: salt, sulfur, quartz, amethyst.
- Forest shrines: flax, berries, beeswax, moonleaf, resin.
- Crypts: grave moss, old coins, burial beads, sealed reliquaries.
- Summit ruins: mountain roots, obsidian, sigil fragments, star shards.
- Ruined watches: scrap iron, parchment, compass, badge, wool, dice, smuggler mark.
- River temples: reeds, clay, pearls and medallions.

42 optional company product recipes are connected to actual input stock,
worker shifts, wages and outputs. No default recipe or existing household
demand price is changed. For now, new goods rely on actual market purchases
rather than automatic household buying. New products do not automatically
appear in NPC stock or regenerate as terrain resources. Old coins and other
collectibles are deliberately tradeable without promised stat bonuses.

11 new edible or medicinal recovery items use the existing food/potion
cooldowns and cap restoration at maximum vitals. Inventory displays their
effects. Temporary combat/training buffs are intentionally deferred until
equipment and employment balancing. Future-use manufactured goods (e.g.
saddles, journals, chests) are presently craftable and tradeable, not functional
property upgrades, quest objectives or horse equipment yet.

## Existing save and economic invariants

- Stable existing item IDs, default recipes, original world seed/atlas,
  and unchanged underlying inventory/escrow formats.
- New goods follow the same inventory, storage, listing, private trade,
  employee wage, manufacturing and discard validation as old goods.
- No new gold creation; discoverable items enter economic circulation through
  existing stamina-limited investigations or paid production shifts.
- Historical investigation outcomes replay under their committed rules.
- Observed market purchases are indexed incrementally from existing event
  history, rebuilt after rollback/restart, with bounded samples per item.
  The index is not a new durable authority and does not modify the journal.

## Next phase

Expand equipment classes and stats, regional blacksmith/armory availability,
repair/replacement, and use the new materials in actual gear recipes. Defer
regional manufacturing changes and economic balancing to Phase III.
