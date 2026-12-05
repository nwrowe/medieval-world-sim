# Phase 9C — Caravan trade network

## 9C.1: autonomous traffic

- Each road-connected settlement pair has two scheduled traffic lanes. The
  first Crownreach caravan departs at realm minute zero; other departures are
  staggered. Each lane has at most one shipment in transit, with a 60–120
  simulation-minute gap after arrival.
- Caravans reuse the existing terrain-weighted journey planner, ignoring
  player-specific speed buffs and traveling at twice the ordinary leg cost.
- Each consignment has a stable opaque ID, four possible difficulty tiers, NPC
  guard count, and a manifest of stackable goods produced at its origin.
  Arrival completes the consignment; the next departure has a different ID.
- The manifest is an isolated trade-network record for this phase. It does
  not yet debit or credit city inventories, mint gold, or affect prices.
- The authoritative saved realm time and geography reconstruct the exact
  same shipment on restart, regardless of whether time advanced in one
  increment or many. No SQLite/checkpoint schema changes are needed.
- The full map and account-scoped live activity stream expose only contacts
  in current sight, not previously explored terrain. Coordinates, paths and
  undiscovered settlement identities beyond sight are not transmitted.
- Select a wagon emblem on the map to inspect the visible shipment. Markers
  update in place without refreshing the terrain; the panel closes when a
  contact leaves sight. Existing pan, zoom and player travel controls remain.
- Player and caravan markers move linearly along the current known leg using
  sub-minute presentation timing. The browser can only interpolate along
  authorized legs; it cannot change server-authoritative position or travel rules.
  Stream/HTTP clock samples are phase-reconciled on a shared presentation
  timeline, so ordinary packet jitter does not rewind the pin or progress bar.
  Hex crossings keep the public grid, viewport and journey meter mounted;
  newly explored layers are patched in place and raster PNG encoding runs in
  the terrain worker where supported.
  A larger invisible wagon hit area and brief hold during a pointer gesture
  make moving caravans easier to select.

## Local playtest

Use the same Phase 9B realm database and add `--dev-live-caravans` to the
existing accelerated/manual playtest flags so the realm advances while you
are stationary. This keeps manual time controls and prevents offline
wall-time catchup when restarting the test server:

```powershell
python -m medieval_world_sim.web --multiplayer-db "$HOME\.medieval-world-sim\travel-r1.sqlite3" --port 8766 --dev-open-registration --dev-fast-forward --dev-seconds-travel --dev-live-caravans
```

Without the new flag, the manual fast-forward and seconds combination still
advances time automatically only during player journeys. In that mode,
stationary caravans update when world time is manually advanced. Real-time
production clock semantics are unchanged. With the seconds flag, one real
second is one simulation minute (60× normal speed), so a one-hour journey
takes 60 real seconds.

## 9C.2 — Interception and escort contracts

- Select an in-sight wagon to see remaining slots, the proposed rendezvous
  time and the gold payable on delivery. **Escort** plans an
  actual terrain-weighted approach through known hexes, choosing the earliest
  feasible meeting on the caravan's contiguous visible route. The player's
  projected arrival must be strictly before that caravan leaves the hex.
  The character can arrive early and wait. No character speed changes,
  teleportation, automatic pursuit through unexplored ground, or full route
  disclosure are needed. Accepting an in-sight raid or escort replaces an
  ordinary journey from the last completed hex; rejected requests leave
  that journey untouched. If the window closes, choose another contact.
- If a wagon is already in the same logical hex, **Join escort** attaches
  immediately. A caravan counts as occupying a hex until its next leg
  boundary. After intercepting, escorts automatically move with it, using
  its actual leg timings and revealing terrain only as they travel.
- At a settlement, expand **Caravan departures** below the map to reserve
  one of the next scheduled departure slots. Reservations require actual
  presence, and the character waits at the settlement until departure.
  A reservation is a travel commitment; cancel it to use city services.
- Tier 1–4 ships have 2/3/4/5 player escort slots, independent of NPC guards.
  Each player's fee is based only on remaining physical road distance, including
  the untraveled fraction of the current leg: 2/3/4/5 gold per eight hexes by
  tier, rounded up once (initial tuning values).
  The origin treasury escrows the exact fee at acceptance. Arrival pays it
  once, even if the player is offline; abandoning refunds it to the origin
  and leaves the player at the last completed hex. No new money is minted.
  The existing checkpoint/ledger/journal preserve commitments and payments.
- The map shows a dotted outline for proposed travel targets and for a
  planned interception point. Escorts use the fixed travel toolbar; their
  approach, wait and delivery stages are distinct. New terrain raster work
  runs in a browser worker so discovery does not block animation; an extra
  authorized leg bridges late clock packets at hex boundaries.
- Existing 9C.1 saves load without reset. The new checkpoint field defaults
  to an empty commitment map in older checkpoints. The local playtest
  launch command stays unchanged.

## 9C.3 — NPC ambushes and shared caravan combat

- Each consignment has at most one possible NPC ambush, occurring on an
  interior road hex. Initial per-trip chances are 55/60/65/70% for tiers
  1–4. Timing and rolls depend on the stable consignment identity, not
  refreshes, commands, or the number of time-advance requests. The
  multiplayer realm's existing private RNG key prevents public trip IDs
  or source code from revealing a future ambush. NPC-only
  caravans also face ambushes, with no per-minute combat simulation or
  durable accounts for the guards and bandits.
- All physically attached player escorts and the convoy's guards defend
  as a party. Reservations/interception approaches do not fight remotely.
  Up to ten automatic combat rounds use each player's actual equipped
  weapon, armor, lineage, HP, gear wear, and existing melee
  damage formula. NPC forces scale with caravan tier; a low-level
  character should start with smaller wagons. The stronger remaining
  force holds the field after the round cap (ties favor the defense).
- An ambush resolves at its authoritative world-minute boundary, even
  while every player is offline. Surviving escorts continue on the
  existing journey and retain their original payment on delivery.
  Defeated escorts stop at the ambush hex, enter the existing 60-minute
  recovery lock and forfeit their contract. A defeated convoy is
  destroyed for the rest of its scheduled voyage, its marker disappears,
  all outstanding contracts terminate, and unearned escrow returns to
  the origin treasury. No cargo or gold is generated by a raid.
- The inspector displays surviving guard count. A private encounter summary appears beneath the map and in
  Chronicle (Combat), with the number of escorts, guards and raiders,
  rounds, personal damage and stamina consumed (zero for defenders). Failed approaches
  receive a separate contract failure entry.
- Prior saved realms retain their historic peaceful deliveries. A
  durable cutover minute disables retroactive ambushes during journal
  replay; checkpoints accept the new additive outcome field. Resolved
  convoy outcomes persist through restart until scheduled arrival, then
  expire; personal Chronicle records persist.
- For playtesting, use the same launch flags above. Reserve or intercept
  a caravan, keep an eye on HP, and let it travel. Not every
  journey is raided. No new commands or database needed.

## 9C.4 — Player raids and shared PvP defense

- Click a visible caravan and select Raid or Join raid. The server
  finds a reachable, already-discovered roadside rendezvous; no remote
  fighting or attacks inside settlements. Raiders have at least three
  world minutes from initial planning to assemble, if a rendezvous is
  available. Parties have tier + 1 slots.
- Raiding requires no gold stake, including for players with no gold.
  Cancel before the fight without a gold cost; a 60-world-minute cooldown
  and the same-consignment allegiance restriction still apply. Existing escorts fight automatically,
  even offline. All participants use the same combat engine and outcome.
  One resolved player raid per consignment, even if the caravan survives.
- Successful surviving raiders earn spoils that
  come from the origin treasury and are capped by the virtual cargo value
  and the ratio of NPC guard power to total attacker power. A stronger
  attacking party gets proportionally less. Surviving defenders share a
  difficulty-weighted reward from the origin treasury, capped at 2 × tier
  + 1 gold per participating raider before difficulty adjustment.
  Both pools reward damage contribution rather than attendance.
- Same-guild opposing commitments are blocked; players cannot change
  sides on the same caravan; repeat opposing pairs within 24 world hours
  halve raid spoils and receive no defensive bonus. No gold or gear is
  minted, and player inventories are not looted. NPC guards and associated
  escorts automatically defend; a destroyed convoy vanishes permanently
  for that departure, with unearned escort payments refunded.
- Raid commitments, cooldowns and outcome records survive restart
  and journal replay. Existing saves need no reset; outstanding legacy
  escrow is refunded when the raid is cancelled or resolved. Chronicle records
  personal outcomes. Physical cargo delivery and market impact remain deferred.

## 9C.4 playtest refinements — caravan notices and battle logs

- Escorts counterattack with their actual equipped weapon at no stamina or mana
  cost, even when their stamina is exhausted. Players who initiate raids still
  pay offensive swing costs. Existing battle outcomes, vitals, and event IDs
  are retained on replay via a persisted cutover minute.
- A global caravan dispatch stays visible until explicitly acknowledged; pending
  reports appear on any gameplay page, including after reconnecting to the same
  browser/account. Live defensive hits highlight the Life meter individually,
  with the recorded remaining HP and a negative HP value. Caravan combat
  still resolves atomically; the client presents the authoritative hits at
  short intervals, then restores the current server HP. Ordinary PvP defense
  uses the same feedback. Unseen historical hits are not replayed on login.
  Successful deliveries include the actual gold payment; failures and cancelled
  raids also receive persistent dispatches. Acknowledgements are browser-local.
- Every new shared battle records each swing, round, weapon, participant, hit or
  miss, critical, applied damage, remaining target HP, and offensive stamina.
  Participants can expand or copy the report in Chronicle or directly in the
  dispatch. Caravan reports remain searchable beyond the regular 500-event window.
  Historical summaries do not invent missing individual strikes.

## 9C.4 — Interactive player raids and Renown

- At the rendezvous the caravan and attached escorts stop moving. Each
  attacking player chooses a living guard or escort and selects their actual
  equipped primary weapon, dagger, fists, guard or unlocked combat spell.
  The target automatically counterattacks if still alive, with no defensive
  stamina or mana cost. NPC-initiated ambushes remain automatic.
- Each raider has ten turns; a shared battle ends when all defenders fall,
  all raiders are defeated, withdraw or exhaust their turns, or after 60
  simulation minutes. The latter keeps offline raiders from holding a convoy
  indefinitely. The wagon resumes from its exact stopped position if
  defended; surviving attached escorts retain their delivery payment.
  Rendezvous approaches not yet attached are cancelled and their escrow
  returns to the city. The original convoy identity is retained.
- Each encounter and every authorized move are durable; historical automatic
  raids replay under their original rules. The final Chronicle log records
  all moves and personal payouts; the health bar reacts to defensive damage
  as it occurs, rather than replaying the completed report a second time.
- Renown includes Road Reaver I–V and Road Guardian I–V (1, 10, 50, 100,
  500 distinct defeated or successfully defended caravans, respectively).
  A surviving participant must deal damage; withdrawn raiders and ordinary
  uneventful deliveries do not count.

## Later phases

9C.5 — regional market flows and merchant reputation deferred by design;
player/guild-owned caravans remain future work.
9C.6 — community world events: special traveling forces such as royal
convoys or invading armies, shared encounters and contribution rewards.
