# Gameplay action performance

The HTTP server groups action timings in bounded, process-local histograms. No
new database tables, game events, disk writes, dependency or public metrics
endpoint are needed. The command-line server writes one structured
`OATHMERE_PERF { ... }` log per active action/response mode in each
nonempty 60-second window (and on orderly shutdown). Set `--perf-log-seconds 15` for shorter playtests, or
`--perf-log-seconds 0` to disable instrumentation and reporting. Embedders can
provide a reporter through `GameHTTPServer`; by default they can inspect
`server.performance.snapshot()` without logging. Reports reset at each emitted
window and are not persistent unless the operator retains server logs.

## Interpreting the report

Each action is grouped by mode: `full` (by design), `partial` (a patch),
`fallback` (a patch-capable action returned a full state), or `error`
(non-200 response). Fall back reasons distinguish clients with no base,
evicted/missing bases, stale bases, changed player age, and intervening world
changes. To calculate the partial fallback rate, divide fallback count by
partial + fallback counts for the same action/window. Unknown or malformed
action names map to a single `unknown` label.
Unauthenticated, malformed, or rate-limited requests rejected before the
action is identified, ordinary GET/state polling and SSE traffic are not
measured by this action instrument.

Reports include counts, total/mean/maximum **uncompressed JSON body bytes**,
and per-phase means, maxima, approximate p50/p95 histogram upper bounds:

- `prepare_ms`: HTTP handler entry (after headers) through authentication, body
  reading and, in multiplayer, initial world-lock wait, clock and base checks.
- `execute_ms`: gameplay execution and durable commit, including any
  transaction/checkpoint preparation in that path.
- `project_ms`: response-state construction (full projection or partial diff)
  and remaining post-action bookkeeping.
- `encode_ms`: JSON serialization and UTF-8 encoding.
- `write_ms`: local HTTP response writing, not end-to-end internet latency.
- `total_ms`: handler entry through completed local response write. It is not
  a browser rendering measurement. Errors may omit unfinished phases.

Each mode reports the count per phase; percentiles are upper bucket estimates,
not exact samples, and should be interpreted with the observation count.
The metrics never include names, accounts, IP addresses, request IDs, action
parameters, chat content, session credentials or world state. Report generation
runs on the server's accept-loop maintenance hook, outside gameplay and metrics
locks. There are no per-request log lines.

## Combat partial responses

Combat commands (duel starts, attacks, guards, combat spells, fleeing,
Gauntlet, PvE and caravan combat, and supported guild-war combat actions)
now use the same revision-bound patch protocol as training and chat. Terminal
rounds and commands with broader side effects compute the complete authorized
projection before comparing it with the cached HTTP baseline. An ongoing
ordinary duel at an unchanged revision reuses surveyed map geometry, travel
quotes and regional market calculations; all potentially changed combat,
equipment, economy, bounty, Renown and caravan controls are reprojected.

A capable browser retains independent, shallow copy-on-write HTTP baselines
so combat can catch up across clock/presence changes that precede the command
(including accelerated-clock playtesting). The server requires an exact
cached actor/epoch/base match. Missing or evicted bases, command retries,
or revisions advancing during the command still recover with a full response.
Older clients retain the strict-current-base behavior. The server caches at
most 32 authorized views with an additional aggregate surveyed-tile budget;
it does not copy raw world history. The browser retains at most three views,
sharing the large read-only collections.

Watch `duel_turn`, `engage_duel`, `start_encounter`, `start_gauntlet`,
`caravan_raid_turn`, and `flee_duel` during playtesting. Compare the
partial and fallback counts, response size, p95 total and mean projection +
encoding against execution. A local benchmark does not measure production
contention, internet bandwidth, or browser paint.

For a reproducible disposable-world comparison (fresh versus 40,000 synthetic
events), run:

```sh
PYTHONPATH=src python benchmarks/action_performance.py
```
