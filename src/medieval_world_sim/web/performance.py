"""Bounded, process-local gameplay timing and payload sizes; no player data."""
from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass
from math import ceil
from threading import Lock
from time import perf_counter
import json
import logging

# Upper bounds for approximate percentiles, in milliseconds. Fixed memory
# regardless of the number of requests or size of the world history.
BUCKETS = (0.25, 0.5, 1, 2, 3, 5, 8, 10, 15, 20, 30, 50, 75, 100,
           150, 200, 300, 500, 750, 1000, 1500, 2000, 3000, 5000, 10000)
PHASES = ("prepare_ms", "execute_ms", "project_ms", "encode_ms", "write_ms", "total_ms")
MODES = frozenset(("full", "partial", "fallback", "error"))
FALLBACK_REASONS = frozenset(("no_base", "base_evicted", "stale_base", "age_changed",
                              "intervening_change"))


NETWORK_KINDS = frozenset(("state_refresh", "state_response", "other_json",
                           "sse_initial", "sse_delta", "sse_heartbeat", "sse_retry",
                           "static_asset", "character_art"))
# Fixed schema labels only. No user-controlled dictionary keys enter metrics.
SECTION_NAMES = frozenset("""
    started name lineage_options minute day days_played net_worth_estimate
    net_worth_basis gear stored_gear_here equipment_catalog world_items world_map
    wilderness dev_travel_seconds guilds merits training_hall chat equipped player
    cities contracts active_contract users multiplayer duel last_duel combat_moves
    combat_stamina_cost guard_stamina_cost magic_stamina_cost church tavern bounties
    arena track gatherable quotes economy housing homes facilities vehicles
    magic_schools magic_nodes events caravan_notices actor_id trades
    projection_base activity_revision next_world_tick_seconds map_clock
    revision delta caravans caravan_escort caravan_raid_order caravan_departures
    employment_offers player_map_marker course_active story player_status
    presence_updates events_patch result overhead other
""".split())


def encode_payload(value, layout):
    """Encode the original compact JSON once, measuring selected value bytes.

    For snapshots inspect top-level state sections, for action patches inspect
    top-level changed field operations, and for SSE inspect event fields.
    Everything else (including keys, delimiters and envelopes) is overhead.
    """
    sections = {}

    def dump(item):
        return json.dumps(item, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

    def record(key, raw):
        label = key if key in SECTION_NAMES and key != "overhead" else "other"
        sections[label] = sections.get(label, 0) + len(raw)
        return raw

    def obj(item, encode_value):
        return b"{" + b",".join(dump(key) + b":" + encode_value(key, field)
                                  for key, field in item.items()) + b"}"

    def measured(item):
        return obj(item, lambda key, field: record(key, dump(field)))

    def envelope(key, field):
        if key == "state" and isinstance(field, dict):
            return measured(field)
        if key == "patch" and isinstance(field, dict):
            return obj(field, lambda k, v: measured(v) if k == "fields" and isinstance(v, dict)
                       else dump(v))
        if key == "result":
            return record(key, dump(field))
        return dump(field)

    if isinstance(value, dict) and layout in ("state", "live"):
        payload = measured(value)
    elif isinstance(value, dict) and layout == "envelope":
        payload = obj(value, envelope)
    else:
        payload = dump(value)
    sections["overhead"] = len(payload) - sum(sections.values())
    return payload, sections


@dataclass
class ActionTiming:
    action: str
    started: float
    mode: str = "full"
    fallback_reason: str | None = None
    execute_start: float | None = None
    execute_end: float | None = None
    caught_up: bool = False

    def begin(self):
        self.execute_start = perf_counter()

    def executed(self):
        self.execute_end = perf_counter()

    def fallback(self, reason):
        self.mode = "fallback"
        self.fallback_reason = reason

    def measurements(self, encode_start, encode_end, write_end):
        ms = lambda a, b: (b - a) * 1000
        result = {"encode_ms": ms(encode_start, encode_end),
                  "write_ms": ms(encode_end, write_end),
                  "total_ms": ms(self.started, write_end)}
        if self.execute_start is not None:
            result["prepare_ms"] = ms(self.started, self.execute_start)
        if self.execute_end is not None:
            result["execute_ms"] = ms(self.execute_start, self.execute_end)
            result["project_ms"] = ms(self.execute_end, encode_start)
        return result


class _Distribution:
    def __init__(self):
        self.count = 0
        self.total = 0.0
        self.maximum = 0.0
        self.bins = [0] * (len(BUCKETS) + 1)

    def add(self, value):
        self.count += 1
        self.total += value
        self.maximum = max(self.maximum, value)
        self.bins[bisect_left(BUCKETS, value)] += 1

    def percentile(self, fraction):
        target = ceil(self.count * fraction)
        seen = 0
        for i, count in enumerate(self.bins):
            seen += count
            if seen >= target:
                return min(self.maximum, BUCKETS[i]) if i < len(BUCKETS) else self.maximum

    def summary(self):
        return {"count": self.count, "mean": round(self.total / self.count, 3),
                "p50_upper": round(self.percentile(.5), 3),
                "p95_upper": round(self.percentile(.95), 3),
                "max": round(self.maximum, 3)}


class _PayloadStats:
    def __init__(self):
        self.count = 0
        self.bytes = 0
        self.max_bytes = 0
        self.sections = {}

    def add_payload(self, size, sections=None):
        self.count += 1
        self.bytes += size
        self.max_bytes = max(self.max_bytes, size)
        for name, count in (sections or {}).items():
            label = name if name in SECTION_NAMES else "other"
            self.sections[label] = self.sections.get(label, 0) + count

    def summary(self):
        return {"count": self.count, "total_bytes": self.bytes,
                "mean_bytes": round(self.bytes / self.count, 1),
                "max_bytes": self.max_bytes, "section_bytes": dict(self.sections)}


class _ActionStats(_PayloadStats):
    def __init__(self):
        super().__init__()
        self.reasons = {}
        self.phases = {}
        self.catch_up_count = 0

    def add(self, timing, size, measurements, sections=None):
        self.add_payload(size, sections)
        if timing.mode == "partial" and timing.caught_up:
            self.catch_up_count += 1
        if timing.fallback_reason in FALLBACK_REASONS and timing.mode == "fallback":
            reason = timing.fallback_reason
            self.reasons[reason] = self.reasons.get(reason, 0) + 1
        for name in PHASES:
            if name in measurements:
                if name not in self.phases:
                    self.phases[name] = _Distribution()
                self.phases[name].add(measurements[name])

    def summary(self):
        return {**super().summary(), "fallback_reasons": dict(self.reasons),
                "catch_up_count": self.catch_up_count,
                **{name: phase.summary() for name, phase in self.phases.items()}}


class ActionPerformance:
    """One small histogram per allowlisted action / response mode per window."""
    def __init__(self, actions, *, interval=60, reporter=None, clock=perf_counter):
        self.actions = frozenset(actions)
        self.interval = interval
        self.reporter = reporter
        self.clock = clock
        self._lock = Lock()
        self._start = clock()
        self._stats = {}
        self._network = {}

    def record(self, timing, status, size, measurements, sections=None):
        if self.interval <= 0:
            return
        action = timing.action if timing.action in self.actions else "unknown"
        mode = timing.mode if status == 200 and timing.mode in MODES else "error"
        with self._lock:
            key = (action, mode)
            if key not in self._stats:
                self._stats[key] = _ActionStats()
            self._stats[key].add(timing, size, measurements, sections)

    def record_network(self, kind, size, sections=None):
        if self.interval <= 0:
            return
        kind = kind if kind in NETWORK_KINDS else "other_json"
        with self._lock:
            if kind not in self._network:
                self._network[kind] = _PayloadStats()
            self._network[kind].add_payload(size, sections)

    @staticmethod
    def _summarize(stats, network, elapsed):
        actions = {}
        for (action, mode), item in sorted(stats.items()):
            actions.setdefault(action, {})[mode] = item.summary()
        return {"window_seconds": round(elapsed, 3), "actions": actions,
                "network": {kind: item.summary() for kind, item in sorted(network.items())}}

    def snapshot(self):
        with self._lock:
            return self._summarize(self._stats, self._network, self.clock() - self._start)

    def report_due(self, *, force=False):
        if self.reporter is None or self.interval <= 0:
            return
        now = self.clock()
        if not force and now - self._start < self.interval:
            return
        with self._lock:
            now = self.clock()
            if not force and now - self._start < self.interval:
                return
            stats, network, elapsed = self._stats, self._network, now - self._start
            self._stats, self._network, self._start = {}, {}, now
        # Format and emit outside the metrics lock, on the HTTP server loop,
        # not on the request thread or while holding the world lock.
        if stats or network:
            try:
                self.reporter(self._summarize(stats, network, elapsed))
            except Exception:
                # Unavailable log output must not stop the HTTP server.
                logging.getLogger(__name__).warning("Unable to emit action performance report")


def emit_report(report):
    # Keep each log line small and independently searchable, even when every
    # available action has been exercised within a busy window.
    for action, modes in report["actions"].items():
        for mode, stats in modes.items():
            row = {"window_seconds": report["window_seconds"], "action": action,
                   "mode": mode, **stats}
            print("OATHMERE_PERF " + json.dumps(row, separators=(",", ":")), flush=True)

    for kind, stats in report.get("network", {}).items():
        row = {"window_seconds": report["window_seconds"], "kind": kind, **stats}
        print("OATHMERE_NET " + json.dumps(row, separators=(",", ":")), flush=True)
