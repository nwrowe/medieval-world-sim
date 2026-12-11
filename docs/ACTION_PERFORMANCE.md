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

## Combat decision

Watch `duel_turn`, `engage_duel`, `start_encounter`, `start_gauntlet`, and
`flee_duel` during playtesting. Compare their count, response sizes, p95 total,
and mean projection + encoding time against execution. Prioritize combat
partial projections if the response-building portion or aggregate bytes is
material relative to action processing; if lock wait or execution dominates,
investigate that path instead. A local run does not measure production
contention, bandwidth, or browser paint.

For a reproducible disposable-world comparison (fresh versus 40,000 synthetic
events), run:

```sh
PYTHONPATH=src python benchmarks/action_performance.py
```
