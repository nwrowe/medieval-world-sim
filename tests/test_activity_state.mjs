/* Play-test regressions: accelerated cooldowns, unspent merit alerts, and
 * browser-only Settings. No DOM shim or network connection required.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { scaledTimerSeconds, totalUnspentMerits } from
  "../src/medieval_world_sim/web/static/activity-state.mjs";

assert.equal(scaledTimerSeconds(75 * 60, 1, 1, 0), 75);
assert.equal(scaledTimerSeconds(75 * 60, 1, 1, .5), 74.5);
assert.equal(scaledTimerSeconds(75 * 60, 1, 1, 75), 0);
assert.equal(scaledTimerSeconds(75 * 60, 60, 30, 1), 75 * 60 - 31);
assert.equal(scaledTimerSeconds(75 * 60, 60, null, 100), 75 * 60);

const ledger = {
  balance: 2,
  achievements: [
    { id: "one", eligible: true, claimed: false, award: 1 },
    { id: "two", eligible: true, claimed: false, award: 2 },
    { id: "three", eligible: false, claimed: false, award: 1 },
  ],
};
assert.equal(totalUnspentMerits(ledger), 5);
ledger.achievements[0].claimed = true;
ledger.balance += 1;
assert.equal(totalUnspentMerits(ledger), 5,
  "claiming must not decrease or increase total available merits");
ledger.balance -= 2;
assert.equal(totalUnspentMerits(ledger), 3,
  "purchasing upgrades must reduce available merits");
ledger.achievements[1].claimed = true;
ledger.balance += 2;
assert.equal(totalUnspentMerits(ledger), 3);
assert.equal(totalUnspentMerits({ balance: 0, achievements: [] }), 0);
assert.equal(totalUnspentMerits({ balance: 4, achievements: [] }), 4);

const app = readFileSync(
  new URL("../src/medieval_world_sim/web/static/app.js", import.meta.url), "utf8");
const style = readFileSync(
  new URL("../src/medieval_world_sim/web/static/styles.css", import.meta.url), "utf8");
const character = readFileSync(
  new URL("../src/medieval_world_sim/web/static/character-views.mjs", import.meta.url), "utf8");
assert.match(app, /refreshActivityStrip\(strip\)/);
assert.doesNotMatch(app, /strip\.innerHTML\s*=\s*activityIcons\(\)/);
assert.match(app, /data-activity-key="cooldown-/);
assert.match(app, /data-activity-key="merits"/);
assert.match(app, /data-timer-display/);
assert.match(app, /readout\.textContent\s*=\s*remaining/);
assert.match(app, /function timerEndMs\(simSeconds\)/);
assert.match(app, /clockSyncedAt \+ 1000 \* scaledTimerSeconds/);
assert.match(app, /data-activity-key="university"/);
assert.match(app, /compactWallTime\(timerSeconds\(current\.remaining_minutes \* 60\)\)/);
assert.match(app, /\.university-progress-meter/);
assert.match(app, /refreshPeopleSearch\(\)/);
assert.match(app, /case "armory-tab":/);
assert.match(app, /const seconds = timerSeconds\(remaining \* 60\)/);
assert.match(app, /const time = fullCountdown\(seconds\)/);
assert.match(app, /timerAttrs\(tip, remaining \* 60, seconds\)/);
assert.match(app, /let themePreference = "dark"/);
assert.match(app, /totalUnspentMerits\(merits\)/);
assert.match(app, /data-ui="settings-open"/);
assert.match(app, /case "settings-theme":/);
assert.match(app, /oathmere\.appearance\.theme/);
assert.match(app, /dataset\.theme = themePreference/);
assert.match(app, /dataset\.appearance = "immersive"/);
assert.match(app, /const appearance = \["light", "dark"\]\.map/);
assert.doesNotMatch(app, /Immersive \(experimental\)|immersiveEnabled/);
const medieval = readFileSync(new URL("../src/medieval_world_sim/web/static/immersive.css", import.meta.url), "utf8");
assert.match(medieval, /data-theme="light"/);
assert.match(medieval, /immersive-hud-light\.svg/);
assert.match(medieval, /immersive-frame-light\.svg/);
assert.doesNotMatch(medieval, /\.webp/);
for (const theme of ["light", "dark"]) {
  const palette = medieval.match(new RegExp('data-theme="' + theme + '"\\] \\{\\s*--settings-icon:[^}]+\\}'));
  assert.ok(palette, theme + " must define the settings palette");
  for (const token of ["settings-current", "settings-hover-bg", "settings-hover-icon", "settings-focus"])
    assert.ok(palette[0].includes("--" + token + ":"), theme + " missing " + token);
}
assert.match(medieval, /\[data-theme\] \.settings-shortcut \{\s*background:transparent;[^}]*filter:none/);
assert.match(medieval, /\[data-theme\] \.settings-shortcut:focus-visible \{\s*outline:/);
assert.match(medieval, /\[data-theme\] \.settings-shortcut\.active \{\s*color:var\(--settings-current\);\s*\}/);
assert.match(medieval, /@media\(hover:hover\) \{\s*[^\n]*\.settings-shortcut:hover:not\(:disabled\) \{\s*background:var\(--settings-hover-bg\)/);
assert.doesNotMatch(medieval, /:is\([^)]*\.settings-shortcut[^)]*\)(?:\.active|:hover)/);
assert.match(app, /Email & notifications/);
assert.match(app, /No email is currently sent/);
assert.match(style, /\.equipment-storage-panel\s*\{\s*margin-top:18px/);
assert.match(character, /class="equipment-storage-panel"/);
assert.match(style, /:root\[data-theme="dark"\]/);
assert.match(style, /\.settings-grid/);
console.log("Cooldown, merit count, Equipment gap, and Settings contract tests passed");

assert.match(app, /entry\.id === "cityhall" \? questCounts\(\)/);
assert.match(app, /missions\?\.available_count/);
assert.match(app, /missions\?\.active_count/);
assert.match(app, /data-quest-count/);
assert.match(app, /badge\.hidden = !count/);
assert.match(style, /\.quest-nav-count\[hidden\] \{display:none;\}/);

assert.match(app, /data-quest-active-count/);
assert.match(app, /quest-opening-overlay/);
assert.match(app, /quest-accept/);
assert.match(app, /quest-complete/);
assert.match(app, /refreshQuestGuides/);
assert.match(style, /@keyframes quest-guide-pulse/);
assert.match(app, /"Progression", "Training", "Quests"/);
