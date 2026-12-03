# Phase 9B.1–9B.2: Background journeys

The map artwork and existing hex simulation grid have not changed. One
terrain-weighted Dijkstra planner now calculates both map and named-city trips.
Actual road edges reduce travel cost; ordinary land remains traversable and water
is avoided. Human characters can only book routes where **every** cell was
previously discovered. Explore the edge of your visible area to chart new ground.
Known but disconnected destinations cannot be booked. Simulated NPCs have their
own unrestricted route knowledge; it is not sent to human clients.

Select a reachable hex or discovered site/town to preview the actual server route
and duration. Gold dashed segments represent the route ahead; muted green
segments have been completed. The map panel shows remaining time and progress.
Travel continues when navigating elsewhere. Stop returns the character to the
last fully completed cell, not the next cell; Resume recomputes a safe route to
the same target. Choosing a new destination replaces the interrupted trip.

Home, Equipment, Inventory, Magic, Chronicle, Letters, Search, Guilds, Renown
and Settings are accessible on the road. Equipment already carried can be equipped
and removed. Mastered, active spells may be cast, subject to normal mana/effect
requirements. Magic training, unlocking and attunement remain settlement-only.
City services and storage require being physically present. Guild-specific action
policy is intentionally deferred.

Vehicles, Roadcraft and prepared travel charms apply to both kinds of journey.
The development seconds clock now advances every type of trip at one simulated
minute per real second; normal travel remains one minute per real minute.

## Local testing

Because previous journals used different travel semantics and checkpoints lack
interruption data, use a new database for this development branch. Existing
databases are preserved and rejected rather than silently replayed incorrectly.
Single-player save files need a new path as well. Example PowerShell:

    python -m medieval_world_sim.web --multiplayer-db "$HOME\.medieval-world-sim\travel-r1.sqlite3" --port 8766 --dev-open-registration --dev-fast-forward --dev-seconds-travel

Development flags are for trusted localhost playtesting only.
