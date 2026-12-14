# Gameplay action performance and response traffic

The HTTP server groups action timings in bounded, process-local histograms. No
new database tables, game events, disk writes, dependency or public metrics
endpoint are needed. The command-line server writes one structured
`OATHMERE_PERF { ... }` log per active action/response mode in each
nonempty 60-second window (and on orderly shutdown), plus one
`OATHMERE_NET { ... }` log per active non-action traffic category. Set `--perf-log-seconds 15` for shorter playtests, or
`--perf-log-seconds 0` to disable instrumentation and reporting. Embedders can
provide a reporter through `GameHTTPServer`; by default they can inspect
`server.performance.snapshot()` (both `actions` and `network`) without logging. Reports reset at each emitted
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
action is identified, ordinary GET/state polling and SSE traffic do not have
action timings; their response sizes are measured separately where applicable.
`catch_up_count` counts successful partial responses generated from a known
older HTTP baseline (zero for ordinary current-base patches).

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

## Payload composition and network traffic

`section_bytes` reports **total serialized UTF-8 value bytes** over the window
by top-level projection section, such as `world_map`, `events`, `player`,
`economy`, and `gear`. For a partial response, it measures the actual serialized
patch operations for each changed section, not the size of the reconstructed
state. It includes `result` for action envelopes, an `other` bucket for unknown
schema fields and `overhead` for keys, punctuation and envelope/framing bytes
not otherwise attributed. Section totals sum to the measured payload size
when composition is available. The same compact JSON is encoded once;
no second serialization of the complete world is needed.

The separate `OATHMERE_NET` records use `kind` instead of action/mode and
contain count, total/mean/maximum bytes, and composition where available:

| Kind | What it measures |
| --- | --- |
| `state_refresh` | Successful GET /api/state bodies |
| `state_response` | Non-action snapshots, including login, registration, and manual advance |
| `sse_initial` | Initial live activity frames on connection/reconnection |
| `sse_delta` | Subsequent live activity frames |
| `sse_heartbeat`, `sse_retry` | Live-stream heartbeat and reconnect-control frames |
| `static_asset`, `character_art` | Served static files and versioned renderer assets |
| `other_json` | Other JSON responses (including pre-action errors) |

SSE counts include event lines, data lines and newline framing. Asset counts
include only response bodies actually served; browser cache hits create no
request. Sum action `total_bytes` and network `total_bytes` for approximate
outgoing application payload volume, without double-counting action bodies.
Action sizes retain the original attempted-response semantics; other kinds
record completed local writes. Neither includes incoming traffic, HTTP headers,
TCP/TLS/proxy overhead, compression, or delivery confirmation. Do not interpret
these as total physical network bytes or demonstrated concurrent-player capacity.

## Combat, progression and quest partial responses

Combat commands (duel starts, attacks, guards, combat spells, fleeing,
Gauntlet, PvE and caravan combat, and supported guild-war combat actions)
now use the same revision-bound patch protocol as training and chat. Terminal
rounds and commands with broader side effects compute the complete authorized
projection before comparing it with the cached HTTP baseline. An ongoing
ordinary duel at an unchanged revision reuses surveyed map geometry, travel
quotes and regional market calculations; all potentially changed combat,
equipment, economy, bounty, Renown and caravan controls are reprojected.

A capable browser retains independent, shallow copy-on-write HTTP baselines
so combat, magic/training and simple quest actions can catch up across
clock/presence or other player changes that precede the command (including
accelerated-clock playtesting). A catch-up computes the complete authorized
projection before diffing; current-base progression still uses the narrow
projection. Quest dialogue, acceptance and interaction always use the complete
projection for correctness (acceptance can grant equipment). Quest completion,
travel and gathering continue returning full snapshots by design. The server requires an exact
cached actor/epoch/base match. Missing or evicted bases, command retries,
or revisions advancing during the command still recover with a full response.
Older clients retain the strict-current-base behavior. The server caches at
most 32 authorized views with an additional aggregate surveyed-tile budget;
it does not copy raw world history. The browser retains at most three views,
sharing the large read-only collections.

Watch `duel_turn`, `engage_duel`, `start_encounter`, `start_gauntlet`,
`caravan_raid_turn`, and `flee_duel` during playtesting, along with
`unlock_magic`, `practice_magic`, `attune_magic`, `train_combat`,
`quest_dialogue`, `accept_quest`, and `interact_quest`. Compare the
partial and fallback counts, response size, p95 total and mean projection +
encoding against execution. A local benchmark does not measure production
contention, internet bandwidth, or browser paint.

For a reproducible disposable-world comparison (fresh versus 40,000 synthetic
events), run:

```sh
PYTHONPATH=src python benchmarks/action_performance.py
```
