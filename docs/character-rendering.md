# Phase 8D/E: character rendering and runtime delivery

The approved **8C** models are partitioned by equipment slot, not changed
geometrically. The game uses actual lineage and equipped gear kinds to choose
the corresponding partition. Character, Equipment, and other characters'
profile pages use the same turntable. Appearance options are server-authoritative
cosmetic choices, saved through the existing journal system. Old characters
default to their lineage's appearance. No gameplay item/stats were added.

## Install the art pack (one time)

Download the separately supplied `Oathmere_Character_Art_8D.zip`, then from the
repository root:

    python tools/install_character_art.py /path/to/Oathmere_Character_Art_8D.zip

Restart the game normally. The installer verifies every resource's SHA-256.
The asset directory is ignored by Git, so a pull does not replace or remove it.
This keeps the third-party source art out of the public source repository.
Verify the original model redistribution terms before public hosting. Do not
commit the art ZIP or art directory to Git.

For non-editable or hosted deployments, install the same ZIP into a persistent
directory using `--destination /path/to/phase8c-v1` and set the server environment
variable `OATHMERE_CHARACTER_ART_DIR=/path/to/phase8c-v1`. If no art is installed,
or WebGL2 is unavailable, the character panel provides a fallback and equipment
actions remain available.

## Loading and caching

* Normal game pages do not import the 3D engine. A character preview dynamically
  imports the renderer on first display.
* Load one lineage base; each equipped armor slot has a separate GLB. The shared
  images are referenced by stable URLs; load the selected hair and eye color
  only, and omit hair when helmet concealment requires it.
* Reuse in-flight and decoded parts while the viewer is mounted. Keep the canvas
  across shell updates and self-profile/equipment navigation. Dispose renderer
  resources when the player leaves character views.
* All manifest-listed assets use a versioned URL and immutable browser caching
  for one year. The game/API's private state remains no-store. The server
  rejects unknown paths and traversal. Bump the version on art changes, never
  overwrite an existing version's URLs.
* Human supports the approved Steel and Adventurer Leather models. Elf, Dwarf,
  Orc support Steel. Unfitted leather slots are reported rather than disguised.
  Oathbound partitions are available for future equipment definitions, but no
  Oathbound gameplay items are invented. Weapon, shield and tool meshes remain
  future art; actual gameplay equipment remains visible in the equipment list.

## Rebuild for developers

Given the approved Phase 8C extracted studio:

    python tools/prepare_character_art.py /path/to/8C/studio /path/to/phase8c-v1

The generator copies compressed buffer views byte-for-byte, preserves original
node transforms, skin bindings and exact accessor/index metadata, and verifies
the copied ranges. Build a ZIP with the version directory as its top-level
folder. Do not change artist masters in this pipeline.
