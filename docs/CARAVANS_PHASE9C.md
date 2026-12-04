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
  sub-minute presentation timing. The browser cannot predict a subsequent
  leg, cross fog, or change server-authoritative position and travel rules.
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

## Next phases (not implemented)

9C.2: scheduled escort slots, physical interception, proportional escort
compensation and attached travel. 9C.3: NPC caravan raids and group combat.
9C.4: player raiding, offline defense, difficulty-weighted combat bonuses
and reward conservation. 9C.5: actual regional market flows, reputation and
guild-owned caravans.
