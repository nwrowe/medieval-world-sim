"""One-time local grant, using the game's durable journal and ownership ledger.

Stop the multiplayer server first and use its actual existing database path.
"""
import argparse
from pathlib import Path

from medieval_world_sim.web.multiplayer import MultiplayerGame


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--username", required=True)
    args = parser.parse_args()
    if not args.db.expanduser().is_file():
        parser.error("Database does not exist; specify the server's existing DB.")
    game = MultiplayerGame(args.db)
    try:
        ids = game.grant_test_armor(args.username)
        print(f"{args.username}: Steel Plate and Oathbound test sets granted "
              f"(10 items; receipt IDs: {', '.join(map(str, ids))}). "
              "Repeating this command does not grant duplicates.")
    finally:
        game.close()


if __name__ == "__main__":
    main()
