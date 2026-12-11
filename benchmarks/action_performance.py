"""Compare real HTTP combat and spell responses in disposable test worlds.

Run from the repository: PYTHONPATH=src python benchmarks/action_performance.py
Synthetic events are only appended to an in-memory world, never a real save.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from http.client import HTTPConnection
import json
import argparse

from medieval_world_sim.content.combat_attributes import STARTING_STATS
from medieval_world_sim.core.entities import WorldEvent
from medieval_world_sim.web.multiplayer import MultiplayerGame
from medieval_world_sim.web.server import GameHTTPServer
from medieval_world_sim.web.state_delta import apply


def sample(history):
    with TemporaryDirectory() as directory:
        game = MultiplayerGame(Path(directory) / "benchmark.sqlite3",
                               require_invites=False, dev_fast_forward=True)
        token, csrf = game.register_and_login("bench", "synthetic benchmark password", "Bench")
        aid = game.identity(token).actor_id
        game.action(aid, "allocate_combat_stats", {"stats": STARTING_STATS}, "allocate")
        for i in range(history):
            game.world.events.append(WorldEvent(
                i, "combat_trained", (), len(game.world.events) + 1,
                data={"actor_id": aid, "attribute": "precision", "gain": 1, "stamina": 5}))
        state = game.snapshot(aid, wire=True)
        base = state["projection_base"]
        server = GameHTTPServer(("127.0.0.1", 0), None, multiplayer=game)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        connection = HTTPConnection("127.0.0.1", server.server_port, timeout=10)
        serial = 0
        try:
            def action(name, params):
                nonlocal base, serial, state
                serial += 1
                connection.request("POST", "/api/action",
                    body=json.dumps({"action": name, "params": params, "id": f"bench-{serial}"}),
                    headers={"Content-Type": "application/json", "Cookie": "oathmere_session=" + token,
                             "X-CSRF-Token": csrf, "X-Oathmere-Projection": base})
                response = connection.getresponse()
                body = json.loads(response.read())
                if response.status != 200:
                    raise RuntimeError(f"{name}: {response.status} {body}")
                if "state" in body:
                    state = body["state"]
                else:
                    state = apply(state, body["patch"])
                    state = {**state, **{k: body[k] for k in ("projection_base",
                        "activity_revision", "next_world_tick_seconds", "map_clock")}}
                base = state["projection_base"]
                return state

            action("unlock_magic", {"node_id": "restoration.soothe_wounds"})
            action("practice_magic", {"node_id": "restoration.soothe_wounds"})
            state = action("start_gauntlet", {})
            # Use actual combat commands and stop at the end of the encounter.
            while state["duel"] and serial < 20:
                state = action("duel_turn", {"move": "fists", "node_id": ""})
        finally:
            connection.close()
            server.shutdown()
            server.server_close()
            thread.join(5)
            game.close()
        return server.performance.snapshot()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repetitions", type=int, default=1)
    args = parser.parse_args()
    if args.repetitions < 1:
        parser.error("--repetitions must be positive")
    for count in (0, 40_000):
        for run in range(args.repetitions):
            print(json.dumps({"synthetic_history_events": count, "run": run + 1,
                              **sample(count)}), flush=True)
