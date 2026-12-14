"""Validate the editable tutorial copy without starting or changing a save."""
from pathlib import Path
import sys


def main():
    # Check the repository's file even if a different copy is installed.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    try:
        from medieval_world_sim.content.tutorial import TUTORIAL_TEXT
    except ValueError as exc:
        print(f"Tutorial text error: {exc}", file=sys.stderr)
        return 1
    print(f"Tutorial text OK: {len(TUTORIAL_TEXT['quests'])} quests, "
          f"{len(TUTORIAL_TEXT['opening_scenes'])} opening scenes, "
          f"{len(TUTORIAL_TEXT['elin_dialogue'])} dialogue scenes.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
