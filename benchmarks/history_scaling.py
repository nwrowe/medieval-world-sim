"""Exercise multiplayer action and projection costs with a long audit history.

Run from the repo root: PYTHONPATH=src python benchmarks/history_scaling.py 40000
The synthetic history lives in a temporary world; no production DB is touched.
Measurements include server work and JSON encoding, not network/browser latency.
"""
import json
from pathlib import Path
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

from medieval_world_sim.core.entities import WorldEvent
from medieval_world_sim.web.multiplayer import MultiplayerGame
from medieval_world_sim.web.projection import activity_projection


def benchmark(event_count):
    with TemporaryDirectory() as directory:
        game = MultiplayerGame(Path(directory) / "world.sqlite3",
                               require_invites=False, dev_fast_forward=True)
        try:
            actor = game.register("alice", "secure test password", "Alice River")
            world = game.world
            kinds = ("magic_practiced", "course_completed", "combat_trained")
            for i in range(event_count):
                data = {
                    "actor_id": actor, "node_id": "restoration.soothe_wounds",
                    "success": True, "xp_gained": 1, "mana_spent": 1,
                    "school": "lore", "bonus": 1, "stat": "mana",
                    "attribute": "precision", "gain": 1, "stamina": 5,
                }
                event = WorldEvent(i, kinds[i % 3], (actor, i),
                                   len(world.events) + 1, data=data)
                world.events.append(event)
                game.event_times[event.event_id] = "2026-12-11T00:00:00Z"

            def measure(label, action, repeats=3):
                durations = []
                for i in range(repeats):
                    started = perf_counter()
                    action(i)
                    durations.append((perf_counter() - started) * 1000)
                print(f"{label:20} {median(durations):8.1f} ms", flush=True)

            nodes = ("restoration.soothe_wounds", "divination.read_omens")
            measure("Begin study", lambda i: game.action(
                actor, "unlock_magic", {"node_id": nodes[i]}, f"study-{i}"), 2)
            measure("Send chat", lambda i: game.action(
                actor, "send_chat", {"kind": "global", "target": "", "message": "hello"},
                f"chat-{i}"))
            measure("Clock advance", lambda i: game.advance(actor, 1, f"tick-{i}"))
            measure("Chronicle projection", lambda _: activity_projection(
                world, actor, "Alice River", game.npc_names, game.names,
                game.event_times, True, []))
            measure("Snapshot + JSON", lambda _: json.dumps(game.snapshot(actor)))
        finally:
            game.close()


if __name__ == "__main__":
    benchmark(int(sys.argv[1]) if len(sys.argv) > 1 else 40_000)
