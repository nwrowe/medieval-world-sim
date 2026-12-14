# Editing the Fallen Star tutorial

The current Alderwick tutorial uses one UTF-8 JSON file:

[**src/medieval_world_sim/content/tutorial_text.json**](../src/medieval_world_sim/content/tutorial_text.json)

Everything in this file is writing, not game rules. The server reads and validates
it once when it starts, so there is no extra file I/O on player actions.

## Find the passage you want to edit

| JSON section or key | What it controls |
|---|---|
| `story_title` | The name of the story |
| `opening_scenes` | The three opening popups, in order; also combined into the first quest's description |
| `elin_dialogue.unopened` | Approaching the inn |
| `elin_dialogue.greeting` | Elin's greeting and the two choices |
| `elin_dialogue.where` | Elin's answer if asked where you are |
| `elin_dialogue.work` | Elin's response to having no coin |
| `elin_dialogue.work_after_where` | The equivalent response after asking where you are (edit both if they should match) |
| `elin_dialogue.welcome` | Elin's final response before the first night's rest |
| `quests.shelter` | Chapter 1 — A Stranger at Dusk |
| `quests.firewood` | Chapter 2 — An Honest Day's Work, including the morning scene |
| `quests.thief` | Chapter 3 — A Debt in Steel, including the confrontation and dagger acknowledgement |
| `quests.training` | Chapter 4 — Steel and Resolve |
| `quests.letter` | Chapter 4 — The Waykeeper's Guidance (the original internal ID is deliberately retained) |
| `quests.road` | Chapter 5 — The Road to Crownreach |
| `quests.armory`, `quests.magic`, `quests.guilds` | Chapter 6 — the city tutorials |
| `quests.oath` | Chapter 7 and the final message after completing the tutorial |

Inside a quest, `title` is its displayed name, `description` is the text shown
on accepting it, `objectives` holds the displayed instructions, and `conclusion`
is the completion and journal text. Mara and the armorer have an extra
`interaction` object with an introduction, button label and response. Elin's
dialogue `choices` holds the text on each dialogue button.

## Edit and validate

For example, you can replace a line such as:

```json
"conclusion": "You look at your map: the road to Crownreach lies southwest."
```

with:

```json
"conclusion": "Mara marks the southwestern road on your map."
```

Keep the property names, commas, brackets and braces intact. Do not add,
remove or rename quest IDs, objective IDs or dialogue choice IDs. You may
rename any **displayed** quest title or choice label. Use straight double
quotes around JSON strings. Ordinary apostrophes and curly dialogue quotation
marks are fine inside the strings; literal straight double quotes must be
escaped as `\"`. Save as UTF-8 (a Windows UTF-8 BOM is also accepted).

The number of timber bundles, quest rewards, required locations, chapter
ordering, dialogue destinations and all unlock conditions remain controlled by
Python. Changing the words in an objective does not change the actual
requirement.

Validate before starting the game. From the repository root:

```powershell
python tools/check_tutorial_text.py
```

The check prints a success message or a detailed error identifying the
broken JSON syntax or invalid field. It does not modify any saved game. A
missing or invalid file prevents the server from starting rather than
silently falling back to outdated copy.

## Playtest and publish

Stop and restart the server so it loads the new writing. For the isolated
story preview:

```powershell
python -m medieval_world_sim.web --story-preview --port 8767
```

Open http://127.0.0.1:8767 and use **Restart as Human** or **Restart as Elf**
under Quests if you want to read the new opening. Refreshing the browser
alone will not reload the file from disk.

When ready, commit just the narrative file to your current development branch:

```powershell
git add src/medieval_world_sim/content/tutorial_text.json
git commit -m "Revise tutorial writing"
git push
```

Or edit and commit the same file directly in the GitHub browser editor, then
pull the updated branch onto your machine. Do not upload or edit saved player
journal data.

Text changes apply to new and existing characters on the current tutorial
version (v7); an in-progress quest retains its ID, requirements and progress.
Earlier tutorial versions remain frozen for compatibility; leave tutorial_text_v6.json unchanged. Historical
Chronicle entries restored from an older checkpoint may retain their original
wording; journal replay may regenerate those entries with the revised wording.
Previously recorded request receipts may also retain their original notification text. No text edit resets a character or changes the
rewards they earned.
