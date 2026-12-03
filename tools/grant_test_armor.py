"""One-time local grant, using the game's durable journal and ownership ledger.

Stop the multiplayer server first and use its actual existing database path.
"""
import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

from medieval_world_sim.web.multiplayer import MultiplayerGame


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--username", required=True)
    args = parser.parse_args()
    if not args.db.expanduser().is_file():
        parser.error("Database does not exist; specify the server's existing DB.")
    # Read the existing realm's replay-critical travel mode without
    # creating or modifying the database. Do not guess or change its mode.
    try:
        with closing(sqlite3.connect(args.db.expanduser().resolve().as_uri() + "?mode=ro",
                                     uri=True)) as db:
            row = db.execute("SELECT value FROM world_meta WHERE name='travel_clock_mode'").fetchone()
    except sqlite3.Error as exc:
        parser.error(f"Could not read realm settings: {exc}")
    if row is None or row[0] not in (b"normal", b"seconds"):
        parser.error("Existing realm has no recognized travel clock mode.")
    game = MultiplayerGame(args.db, dev_travel_seconds=row[0] == b"seconds")
    try:
        ids = game.grant_test_armor(args.username)
        print(f"{args.username}: Steel Plate and Oathbound test sets granted "
              f"(10 items; receipt IDs: {', '.join(map(str, ids))}). "
              "Repeating this command does not grant duplicates.")
    finally:
        game.close()


if __name__ == "__main__":
    main()
