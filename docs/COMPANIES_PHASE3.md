# Phase III: professions, regional companies and horse services

Phase III extends rather than replaces the existing company contracts, jobs,
five growth stages, facilities, real inventory and escrowed markets.

## Company ownership and production

- Found one business in any city, not just Crownreach, with a real gold
  investment. Regional merchant halls are accessible from City Services and
  the illustrated city map.
- Owners can work in their own business, using the same inputs and one-hour
  work cooldown as employees. A proprietor receives no self-wage. A shift
  consumes stocks, makes the selected recipe, and grows trade and role XP.
- Employees remain paid by agreed contracts (gold or legacy goods/equipment
  wages). Employers can reassign qualified staff to vacant roles, revoke
  pending offers and dismiss staff without reclaiming their earned wages.
- Both industry experience and individual role experience (0–100) grow from
  completed shifts; existing every-fifth-shift work attribute growth remains
  tied to the active role. Career progress follows the character across
  employers. Higher-tier roles unlock through the existing company growth and
  work-attribute requirements.
- Role mastery and advanced positions moderately improve company quality and
  equipment production, with existing quality and size caps. Proprietors'
  completed work contributes to business quality. No new rarity categories.
- The owner sees whether a shift is actually executable and why it is blocked
  (ingredients, wage funds, travel, cooldown, or lack of a service booking).
  External player-market receipts now count toward daily sales alongside city
  households, and horse-service fees count when collected. Sales are receipts,
  not profit; the existing daily boundaries reset the counters.

## Horse trainers

Horse Trainer is an eighteenth business type, separate from manufacturing
and geography. Stablehand, Groom, Exercise Rider, Horse Trainer and Master
Trainer are its career roles. A proprietor can fulfill orders as well.

1. At Stables, a customer chooses an owned horse and a local player-owned
   trainer. The trainer sets a fee (12 gold initially, 1–10,000 allowed).
2. Booking commits the quoted fee but does not take any money. One active
   booking per character, for at most 24 game hours. Customers can cancel
   before fulfillment; selling the booked horse or dissolving the stable also
   cancels the booking.
3. An employee/proprietor works a shift, using one grain and one vegetable.
   The oldest eligible booking is fulfilled; the customer must still be in
   the same city, have the horse and sufficient gold, and not be racing or
   otherwise occupied. The trainer cannot fulfill their own booking.
4. The quoted fee moves from customer to business, agreed wages move to the
   employee, and the horse earns 2–6 XP based on trainer skill and facilities.
   No rider XP, stamina cost, breed-stat alteration, or free gold.
5. A 12-game-hour per-customer cooldown limits repeated training. Race
   experience remains the main way to improve a horse.

The player's booking and role XP are private; owners see aggregate queued
appointments and their staff's relevant experience. Commands enforce ownership,
location, qualification, real inputs and balances transactionally.

## Compatibility

The manufacturing catalog and geography fingerprint are unchanged. The
separate service catalog is not a source of physical goods. Previous SQLite
checkpoints decode new fields with defaults, and both journal formats retain
an explicit Phase III cutover so earlier crafting quality and financial
outcomes replay identically. Current rules are activated after replay. The
system uses existing actor, company, and market storage rather than a separate
job scheduler or repeated scans of historical events.

Future: operating cost/profit reports, richer employee wage negotiation,
industry-specific perks and specialty services, player-economy balancing.
