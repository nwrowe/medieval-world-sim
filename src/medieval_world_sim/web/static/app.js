import { ActionBaselines, applyProjectionPatch } from "/state-delta.mjs";
import {registerCharacterElement,restoreCharacterElement,replaceCharacterMarkup,prewarmCombatPortrait,playerVisual,characterMarkup,appearanceForm,refreshOnboardingAppearance} from "/character-renderer/adapter.mjs";
import { createCharacterViews } from "/character-views.mjs";
import { createCommunityViews, beforeCombatCounter, groupCombatFrames, combatTimeRemaining, combatOutcome, gauntletDecisionMarkup } from "/community-views.mjs";
import { isAtCity, mappedLocation, pendingCityArrival, renderCityOverview } from "/city-map.mjs";
import { createCityViews, trainingFeedback, meadFeedback, paintRaceFrame, raceCompletionMessage, raceActivity } from "/city-views.mjs";
import { createWorldViews, pinchMapZoom, zoomAnchorScroll, mapMarkerTransform, journeyProgressAt, reconcileMapClock, applyMapSurvey, learnedSpellMessage } from "/world-views.mjs";
import { installMapDrag } from "/map-interactions.mjs";
import { createWildernessViews, wildernessLocationName, wildernessServiceLinks, gatherFeedback } from "/wilderness-views.mjs";
import { createEconomyViews } from "/economy-views.mjs";
import { createEconomyActions } from "/economy-actions.mjs";
import { groupChronicle } from "/chronicle-views.mjs";
import { createDefensiveHitPlayback } from "/defensive-hits.mjs";
import { caravanNoticeTitle, unreadCaravanNotices, caravanChronicleEvents, caravanNoticeKey } from "/caravan-notices.mjs";
import { travelJustArrived, activeCourseEnded, createLiveMarkupTracker, createDisclosureMemory } from "/live-transitions.mjs";
import { scaledTimerSeconds, totalUnspentMerits } from "/activity-state.mjs";

/* Oathmere — dependency-free responsive game client.
   Rendering is a read-only projection of server-authoritative world state.
   The browser never calculates gold, travel duration, spell success or ownership.
*/
(() => {
  "use strict";

  const root = document.getElementById("app");
  const questMarkup = createLiveMarkupTracker();
  const storyJournalExpansion = createDisclosureMemory("details[data-story-journal-key]", "data-story-journal-key");
  const globeIcon = '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" ' +
    'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" ' +
    'stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/>' +
    '<path d="M3 12h18M12 3a15 15 0 0 1 0 18M12 3a15 15 0 0 0 0 18"/></svg>';
  const iconPaths = {
    city: '<path d="M3 21V7h4V3h3v4h4V3h3v4h4v14H3Zm5 0v-6a4 4 0 0 1 8 0v6M3 10h18"/>',
    bounties: '<path d="M5 3h14v17l-3-1-4 2-4-2-3 1V3Z"/><circle cx="12" cy="6" r="1"/><path d="M8 10h8m-8 4h8m-8 3h5"/>',
    inventory: '<rect x="4" y="5" width="16" height="15" rx="2"/><path d="M4 10h16M9 5v5m6-5v5M10 15h4"/>',
    home: '<path d="m3 11 9-8 9 8M5 10v10h14V10M10 20v-6h4v6"/>',
    magic: '<path d="m12 3 2.5 6.5L21 12l-6.5 2.5L12 21l-2.5-6.5L3 12l6.5-2.5Z"/>',
    guilds: '<path d="M5 21V3m0 1h14l-4 5 4 5H5"/>',
    merits: '<circle cx="12" cy="9" r="6"/><path d="m8 14-2 7 6-3 6 3-2-7"/>',
    market: '<path d="M12 3v18M5 21h14M4 7h16M4 7l-3 7h6L4 7Zm16 0-3 7h6l-3-7Z"/>',
    companies: '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M8 7V4h8v3M3 12h18m-11 0v2h4v-2"/>',
    job: '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 9h6m-6 4h6m-6 4h4"/>',
    stables: '<path d="M4 21h16l-2-4v-5l-5-7V2l-4 4-5 5 2 4 5-2 1 4-8 4Z"/><circle cx="10" cy="8" r=".8" fill="currentColor"/>',
    church: '<path d="M12 3v18M5 9h14"/>',
    armory: '<path d="M12 3 20 6v6c0 4-4 7-8 9-4-2-8-5-8-9V6l8-3Z"/>',
    harbor: '<circle cx="12" cy="5" r="2"/><path d="M12 7v14M8 10h8M3 14v2a9 5 0 0 0 18 0v-2M3 14l3 3m15-3-3 3"/>',
    track: '<path d="M6 20h12M8 17h8l-1-4 3-4-4-5-5 2-3 6 4 1-2 4Z"/>',
    training: '<path d="M3 5c4-1 7 0 9 3 2-3 5-4 9-3v14c-4-1-7 0-9 2-2-2-5-3-9-2V5Zm9 3v13"/>',
    tavern: '<path d="M5 4h12v11a5 5 0 0 1-5 5H10a5 5 0 0 1-5-5V4Zm12 3h2a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2h-2M8 8v7m4-7v7"/>',
    cityhall: '<path d="m3 9 9-6 9 6H3Zm2 2v8m5-8v8m4-8v8m5-8v8M3 21h18"/>',
    character: '<circle cx="12" cy="7" r="4"/><path d="M4 21v-2a8 8 0 0 1 16 0v2"/>',
    equipment: '<path d="m12 3 8 3v6c0 4-4 7-8 9-4-2-8-5-8-9V6l8-3Zm-3 9 2 2 4-5"/>',
    chronicle: '<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9 7h6m-6 5h6m-6 5h4"/>',
    letters: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>',
    people: '<circle cx="10" cy="10" r="6"/><path d="m15 15 6 6"/>',
  };
  function navGlyph(entry) {
    return iconPaths[entry.id] ?
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + iconPaths[entry.id] + '</svg>' : entry.icon;
  }
  const cityLinks = [
    { id: "city", icon: "♜", title: "City Overview" },
    { id: "inventory", icon: "◫", title: "Inventory" },
    { id: "home", icon: "⌂", title: "My Property" },
    { id: "magic", icon: "✧", title: "Magic" },
    { id: "guilds", icon: "⚑", title: "Guilds" },
    { id: "merits", icon: "✶", title: "Renown" },
    { id: "market", icon: "⚖", title: "Market" },
    { id: "companies", icon: "⚒", title: "Companies" },
    { id: "job", icon: "▣", title: "Occupation" },
    { id: "stables", icon: "♞", title: "Stables" },
    { id: "training-yard", icon: "⚔", title: "Training Yard" },
    { id: "bounties", icon: "▤", title: "Bounty Board" },
    { id: "caravan-contracts", icon: "♞", title: "Caravan Contracts" },
    { id: "church", icon: "✝", title: "Church" },
    { id: "armory", icon: "⚒", title: "Armory" },
    { id: "harbor", icon: "⚓", title: "Harbor", onlyCity: "crownreach" },
    { id: "track", icon: "♞", title: "Arena" },
    { id: "training", icon: "✤", title: "University" },
    { id: "tavern", icon: "♜", title: "Tavern" },
    { id: "cityhall", icon: "♛", title: "Quests" },
  ];
  const accountTabs = [
    { id: "character", icon: "♙", title: "Home" },
    { id: "equipment", icon: "⚔", title: "Equipment" },
    { id: "world", icon: globeIcon, title: "Map" },
    { id: "chronicle", icon: "▤", title: "Chronicle" },
    { id: "letters", icon: "✉", title: "Letters" },
    { id: "people", icon: "⌕", title: "Search" },
  ];
  let state = null;
  const actionBaselines = new ActionBaselines();
  let duelPreviewTarget = null;
  let caravanRaidTarget = null;
  let combatMarkup = null;
  let combatNoticeAccount = null;
  let seenCombatResolution = null;
  let combatPresentation = null;
  let combatExpiryRefresh = false;
  let combatExpiryRetryAt = 0;
  let lineageCatalog = [];
  let storyPreview = false;
  let openingQuestDismissed = false;
  let openingScene = 0;
  let openingSceneActor = null;
  let tutorialNight = false;
  let tab = "character";
  const pageHistory = [];
  const THEME_KEY = "oathmere.appearance.theme";
  // Both palettes use the same medieval interface. Preserve saved choices;
  // migrate the previous opt-in dark appearance once, without touching game data.
  let themePreference = "dark";
  try {
    const saved = localStorage.getItem(THEME_KEY);
    if (["light", "dark"].includes(saved)) themePreference = saved;
    if (localStorage.getItem("oathmere.experimental.immersive") === "1") {
      themePreference = "dark";
      localStorage.setItem(THEME_KEY, themePreference);
      localStorage.removeItem("oathmere.experimental.immersive");
    }
  } catch { /* Private browsing can disable local storage. */ }
  function applyTheme() {
    document.documentElement.dataset.theme = themePreference;
    document.documentElement.dataset.appearance = "immersive";
  }
  applyTheme();
  function combatNavigationLocked() {
    return Boolean((combatPresentation || state)?.duel?.attack_started);
  }
  function navigateTo(nextTab) {
    if ((combatNavigationLocked() && nextTab !== "duel") || state?.player?.story?.hidden_pages?.includes(nextTab)) return;
    if (nextTab !== "duel") duelPreviewTarget = null;
    if (nextTab === "track" && state?.arena?.gauntlet?.active) arenaSection = "gauntlet";
    if(nextTab!==tab) {finishedRaceView=null;raceReplay=null;}
    if (nextTab !== tab) {
      pageHistory.push(tab);
      if (pageHistory.length > 25) pageHistory.shift();
      tab = nextTab;
    }
  }
  let levelCelebration = null;
  let presenceTimer = null;
  let lastUserActivity = Date.now();
  for (const name of ["pointerdown", "keydown", "touchstart"]) {
    document.addEventListener(name, () => {
      const wasIdle = Date.now() - lastUserActivity >= 5 * 60 * 1000;
      lastUserActivity = Date.now();
      if (wasIdle) publishPresence();
    }, { passive: true });
  }
  let school = "restoration";
  let latestPractice = null;
  let introActor = null;
  let travelIntent = null;
  let hexIntent = null;
  let guildLeaveIntent = null;
  let confirmationIntent = null;
  let companySection = "overview";
  let arenaSection = "racing", archerySection = "solo";
  let finishedRaceView = null;
  const observedRaceIds = new Map();
  let raceSection = "race", raceReplay = null, raceRefreshAt = 0, raceRefreshPending = false;
  function observeRaceCompletion() {
    if(!state?.started||!state.arena) return;
    const key="oathmere.pending-race."+state.actor_id+"."+String(state.notice_scope||"");
    const active=state.arena.pending_race, result=state.arena.last_result;
    if(active) {
      const id=String(active.race_id);
      if(observedRaceIds.get(key)!==id) {
        observedRaceIds.set(key,id);
        try {localStorage.setItem(key,id);} catch {}
      }
      return;
    }
    let observed=observedRaceIds.get(key);
    try {observed=observed||localStorage.getItem(key);} catch {}
    if(!result?.start_at||!observed||String(result.race_id)!==observed) return;
    observedRaceIds.delete(key);
    try {localStorage.removeItem(key);} catch {}
    if(tab==="track" && arenaSection==="racing" && raceSection==="race" && !raceReplay)
      finishedRaceView={actor:state.actor_id,race:result};
    notify(raceCompletionMessage(result),false,{title:"Race complete",tone:"success"});
  }
  async function refreshRaceSettlement() {
    const race=state?.arena?.pending_race;
    if(!race || race.finish_at>Date.now() || pending || raceRefreshPending || Date.now()<raceRefreshAt) return;
    raceRefreshAt=Date.now()+1500; raceRefreshPending=true;
    try {
      const latest=await request("/api/state");
      if(state && latest?.actor_id===state.actor_id && (latest.activity_revision||0)>=(state.activity_revision||0)) {
        state=latest; render();
      }
    } catch { /* Retry on the next timer. */ }
    finally { raceRefreshPending=false; }
  }
  function refreshRacePlayback() {
    if (tab !== "track" || arenaSection !== "racing" || raceSection !== "race" || offline || authNeeded) return;
    const arena=state?.arena, container=root.querySelector("[data-race-presentation]");
    if(!arena || !container) return;
    const replay=raceReplay?.actor===state?.actor_id ? raceReplay : null;
    const race=replay?.race || arena.pending_race || (finishedRaceView?.actor===state.actor_id?finishedRaceView.race:null);
    const elapsed=replay ? Date.now()-replay.start : arena.pending_race ? Date.now()-arena.pending_race.start_at : Infinity;
    if(race?.standings) paintRaceFrame(container,race,elapsed);
  }
  function requestConfirmation({title, description, button, command, params, success}) {
    confirmationIntent = {title, description, button, command, params, success};
    render();
  }
  let mapZoom = 2.5;
  let forceMapCenter = false;
  let mapFollowPlayer = true;
  let selectedCaravanId = null;
  let caravanRefreshPending = false;
  let caravanClickHeld = false;
  const mapDrag = installMapDrag(root, window, () => { mapFollowPlayer = false; });
  let mapPollBusy = false;
  let mapMutation = 0;
  let lastMapPollAt = 0;
  // Private map tiles are absent from live updates. Fetch one final map when
  // travel completes, even though the player's destination is now null.
  let mapTravelSettlePending = false;
  let universityNeedsRefresh = false;
  let universityRefreshBusy = false;
  let peopleQuery = "";
  let selectedCharacterId = null;
  let searchScope = "players";
  let armoryCategory = "weapons";
  let equipmentCategory = "all";
  let chronicleCategory = "all";
  let chronicleQuery = "";
  let chronicleVisibleCount = 50;
  const chronicleOpenEncounters = new Set();
  let renderedChronicleNotices = null;
  let renderedChronicleEvents = null;
  let renderedChronicleFilterKey = "";
  let chatOpen = false;
  let chatChannelKey = "global";
  let chatDraft = "";
  let expandedUniversitySchool = null;
  let chatDirectTarget = null;
  let pending = false;
  let authNeeded = false;
  let offline = false;
  let loadingWorld = false;
  let probingServer = false;
  let selectedAttunements = new Set();
  let token = sessionStorage.getItem("medieval-world-token") || "";
  let multiMode = false;
  let inviteRequired = false;
  let emailAuth = false;
  let authMode = "login";
  let priorAuthMarkup = null;
  let authDraft = {};
  let authMessage = "";
  let appearanceDone = false;
  let queuedOnboardingAppearance = null;
  function readEmailLink() {
    const fragment = new URLSearchParams(location.hash.slice(1));
    return fragment.has("verify") ? {purpose:"verify",token:fragment.get("verify")} :
      fragment.has("reset") ? {purpose:"reset",token:fragment.get("reset")} : null;
  }
  let emailLink = readEmailLink();
  let firstLoginProof = null;
  try { firstLoginProof = JSON.parse(sessionStorage.getItem("oathmere-first-login") || "null"); } catch {}
  if (firstLoginProof) {
    authDraft.loginUsername = firstLoginProof.username;
    authMessage = "Your email has been verified. Please sign in to continue.";
  }
  function clearFirstLoginProof() {
    firstLoginProof = null;
    try { sessionStorage.removeItem("oathmere-first-login"); } catch {}
  }
  async function confirmEmailLink() {
    if (!emailLink || emailLink.purpose !== "verify" || pending) return;
    pending = true;
    authNeeded = true;
    render();
    try {
      const verified = await request("/api/auth/verify", {token: emailLink.token});
      firstLoginProof = verified;
      try { sessionStorage.setItem("oathmere-first-login", JSON.stringify(verified)); } catch {}
      authDraft.loginUsername = verified.username;
      authMessage = "Your email has been verified. Please sign in to continue.";
    } catch (error) {
      authMessage = error.message + ". If necessary, register again to receive a new link.";
    } finally {
      history.replaceState(null, "", location.pathname + location.search);
      emailLink = null;
      authMode = "login";
      pending = false;
      authNeeded = true;
      render();
      document.getElementById("loginPassword")?.focus();
    }
  }
  window.addEventListener("hashchange", () => {
    const next = readEmailLink();
    if (emailAuth && next) {
      emailLink = next; authMessage = ""; authNeeded = true;
      stopLiveEvents(); stopPresence(); render();
      if (next.purpose === "verify") void confirmEmailLink();
    }
  });

  let secureWorldClock = false;
  let manualWorldAdvance = true;
  let clockSyncedAt = Date.now();
  let csrfToken = "";
  let liveEvents = null;

  function esc(value) {
    return String(value === undefined || value === null ? "" : value)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }
  function placeName(value) { return String(value || "").replace(/\s*\(capital\)/gi, ""); }
  function pretty(key) {
    return String(key || "").replaceAll("_", " ").replace(/\b\w/g, c => c.toUpperCase());
  }
  function money(value) { return Number(value).toLocaleString() + " g"; }
  function clock(minute) {
    const days = Math.floor(minute / 1440);
    const hh = String(Math.floor((minute % 1440) / 60)).padStart(2, "0");
    const mm = String(minute % 60).padStart(2, "0");
    return (days ? days + "d " : "") + hh + ":" + mm;
  }
  const easternFormatter = new Intl.DateTimeFormat("en-US", {
    timeZone: "America/New_York", month: "short", day: "numeric",
    year: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23",
  });
  const headerClockFormatter = new Intl.DateTimeFormat("en-US", {
    timeZone: "America/New_York", hourCycle: "h23",
    hour: "2-digit", minute: "2-digit", second: "2-digit",
    month: "numeric", day: "numeric", year: "2-digit",
  });
  function easternNow() {
    const parts = Object.fromEntries(headerClockFormatter.formatToParts(new Date())
      .filter(part => part.type !== "literal").map(part => [part.type, part.value]));
    return parts.hour + ":" + parts.minute + ":" + parts.second + "\n" +
      parts.month + "/" + parts.day + "/" + parts.year;
  }
  function eventTime(event) {
    if (!event.recorded_at) return "Earlier · timestamp unavailable";
    const date = new Date(event.recorded_at);
    return Number.isNaN(date.getTime()) ? "Earlier · timestamp unavailable" :
      easternFormatter.format(date);
  }
  function updateEasternClock() {
    const label = document.getElementById("eastern-clock");
    if (label) label.textContent = easternNow();
  }
  function dur(minutes) {
    const h = Math.floor(minutes / 60), m = minutes % 60;
    return h ? (h + "h " + (m ? m + "m" : "")) : m + "m";
  }
  function fullCountdown(seconds) {
    const value = Math.max(0, Math.ceil(Number(seconds) || 0));
    const hours = Math.floor(value / 3600);
    return String(hours).padStart(2, "0") + ":" +
      String(Math.floor((value % 3600) / 60)).padStart(2, "0") + ":" +
      String(value % 60).padStart(2, "0");
  }
  function compactWallTime(seconds) {
    const count = Math.max(0, Math.ceil(Number(seconds) || 0));
    if (count >= 86400) return Math.ceil(count / 86400) + "d";
    if (count >= 3600) {
      const hours = Math.floor(count / 3600);
      const mins = Math.ceil((count % 3600) / 60);
      return hours + "h" + (mins ? " " + mins + "m" : "");
    }
    return count >= 60 ? Math.ceil(count / 60) + "m" : count + "s";
  }
  function timerEndMs(simSeconds) {
    if (!secureWorldClock || !state || state.next_world_tick_seconds == null)
      return 0;
    // Use the raw authoritative map clock, not its smoothed prediction.
    const clock = state.map_clock;
    if (clock && clock.minute === state.minute) {
      return Date.now() + (simSeconds / 60) * clock.tick_ms - clock.elapsed_ms - Math.max(0, performance.now() - clock.receivedAt);
    }
    // Use one wall-clock deadline anchored to the authoritative snapshot.
    // Never subtract elapsed time once here and again while rebuilding chips.
    const secondsPerMinute = state.dev_travel_seconds ? 1 : 60;
    return clockSyncedAt + 1000 * scaledTimerSeconds(
      simSeconds, secondsPerMinute, state.next_world_tick_seconds, 0);
  }
  function timerSeconds(simSeconds) {
    const end = timerEndMs(simSeconds);
    if (end) return Math.max(0, (end - Date.now()) / 1000);
    const secondsPerMinute = state && state.dev_travel_seconds ? 1 : 60;
    return scaledTimerSeconds(simSeconds, secondsPerMinute, null, 0);
  }
  function timerAttrs(label, simSeconds, seconds = timerSeconds(simSeconds)) {
    const text = label + fullCountdown(seconds);
    const end = timerEndMs(simSeconds);
    return ' data-hover-text="' + esc(text) + '" data-timer-label="' + esc(label) +
      '" data-timer-end="' + end + '" data-timer-fixed="' +
      (end ? "" : Math.ceil(seconds)) + '"';
  }
  function raceActivityText() {
    const race = raceActivity(state?.arena?.pending_race);
    return race ? race.label + (race.seconds ? " · " + fullCountdown(race.seconds) : "") : "";
  }
  function updateHoverTimers() {
    const raceChip = document.querySelector('[data-activity-key="race"]');
    if (raceChip) {
      const text = raceActivityText();
      if (text) {
        raceChip.dataset.hoverText = text;
        raceChip.querySelector("strong").textContent = text;
      } else raceChip.remove();
    }
    for (const item of document.querySelectorAll("[data-timer-label]")) {
      const seconds = Number(item.dataset.timerEnd) > 0 ?
        (Number(item.dataset.timerEnd) - Date.now()) / 1000 :
        Number(item.dataset.timerFixed);
      const waitingForServer = ["travel", "hospital", "caravan-contract"].includes(item.dataset.activityKey);
      const displaySeconds = waitingForServer ? Math.max(1, seconds) : seconds;
      const remaining = fullCountdown(displaySeconds);
      item.dataset.hoverText = item.dataset.timerLabel + remaining;
      const readout = item.querySelector("[data-timer-display]");
      if (readout) readout.textContent = remaining;
      if (readout && ["travel", "university", "hospital", "caravan-contract"].includes(item.dataset.activityKey))
        readout.textContent = compactWallTime(displaySeconds);
      if (item.hasAttribute("data-university-countdown")) {
        item.textContent = remaining + " remaining";
        if (Number(item.dataset.timerEnd) > 0 && state) {
          const panel = item.closest(".university-progress");
          const meter = panel && panel.querySelector(".university-progress-meter");
          const percent = panel && panel.querySelector(".university-progress-percent");
          if (meter) {
            const total = Number(meter.dataset.totalMinutes) || 0;
            const scale = state.dev_travel_seconds ? 1 : 60;
            if (total > 0) {
              const elapsed = Math.max(0, Math.min(total,
                total - Math.max(0, seconds) / scale));
              meter.value = elapsed;
              if (percent)
                percent.textContent = Math.floor(elapsed * 100 / total) + "% complete";
            }
          }
        }
      }
    }
  }
  function simDuration(minutes) {
    const total = Math.max(0, Math.ceil(Number(minutes) || 0));
    const days = Math.floor(total / 1440);
    const hours = Math.floor((total % 1440) / 60);
    const mins = total % 60;
    return (days ? days + "d " : "") +
      (hours ? hours + "h " : "") +
      (mins || (!days && !hours) ? mins + "m" : "");
  }
  function isPersonalBusy() {
    return pending || !state || !state.started || state.player.hp <= 0 ||
      state.player.defeated_until != null || Boolean(state.duel) || state.world_map?.escort?.phase === "fighting";
  }
  function isBusy() { return isPersonalBusy() || Boolean(state?.player?.destination); }
  function button(text, attrs = "", variant = "") {
    return '<button class="button ' + variant + '" ' + attrs + '>' + esc(text) + '</button>';
  }
  function disabled(flag) { return flag ? " disabled" : ""; }
  function chip(text) { return '<span class="pill">' + esc(text) + '</span>'; }
  function progress(value, max) {
    return '<progress class="meter" value="' +
      Math.max(0, Math.min(max, Number(value) || 0)) + '" max="' +
      Math.max(1, max) + '" aria-label="Skill progress"></progress>';
  }
  function panel(title, sub, body, extra = "") {
    return '<section class="panel"><div class="panel-head"><div><h3>' + esc(title) +
      '</h3>' + (sub ? '<p>' + esc(sub) + '</p>' : '') +
      '</div>' + extra + '</div>' + body + '</section>';
  }
  function notify(message, error = false, {title, tone, persistent = false} = {}) {
    const selector = persistent ? ".combat-outcome-notice" : ".action-toast";
    document.querySelector(selector)?.remove();
    if (persistent) document.querySelector(".action-toast")?.remove();
    const notice = document.createElement("aside");
    notice.className = "game-notice " + (persistent ? "combat-outcome-notice" : "action-toast") +
      " " + (tone || (error ? "danger" : "neutral"));
    if (title || error) {
      const label = document.createElement("strong");
      label.textContent = title || "Action unavailable";
      notice.append(label);
    }
    const body = document.createElement("p");
    body.setAttribute("role", error ? "alert" : "status");
    body.textContent = message;
    notice.append(body);
    const close = document.createElement("button");
    close.type = "button";
    close.className = "button secondary";
    close.textContent = persistent ? "Acknowledge" : "×";
    close.setAttribute("aria-label", persistent ? "Acknowledge combat result" : "Dismiss notice");
    close.addEventListener("click", () => notice.remove());
    notice.append(close);
    document.body.appendChild(notice);
    if (!persistent) setTimeout(() => { if (notice.isConnected) notice.remove(); }, 5500);
  }
  function refreshCombatOutcome() {
    if (!state?.started || pending || combatPresentation || offline || authNeeded) return;
    const account = state.actor_id || "hero";
    const result = state.last_duel;
    if (combatNoticeAccount !== account) {
      combatNoticeAccount = account;
      seenCombatResolution = result?.resolution_id ?? null;
      document.querySelector(".combat-outcome-notice")?.remove();
      return;
    }
    // Caravan victory/defeat already has its own persistent dispatch.
    if (result?.caravan || !result?.resolution_id || result.resolution_id === seenCombatResolution) return;
    seenCombatResolution = result.resolution_id;
    // The checkpoint decision dialog replaces the generic victory notice.
    if (result.arena && result.gauntlet?.status === "checkpoint") return;
    const outcome = combatOutcome(state, result);
    if (outcome) notify(outcome.message, outcome.tone === "danger", {...outcome, persistent:true});
  }
  // A notice is acknowledged explicitly, never by rendering or by a timer.
  const caravanReadMemory = new Map();
  let defensiveHitStartedAt = 0;
  const defensivePlayback = createDefensiveHitPlayback({onChange: showDefensiveHit});
  function observeDefensiveHits() {
    if (!state?.started || offline || authNeeded) {
      defensivePlayback.reset();
      return;
    }
    defensivePlayback.observe(caravanNoticeKey(state),
      caravanChronicleEvents(state.events, state.caravan_notices),
      document.visibilityState !== "hidden");
  }
  function showDefensiveHit(hit) {
    defensiveHitStartedAt = hit ? performance.now() : 0;
    const vital = root.querySelector(".vital-health");
    if (!vital || !state?.started) return;
    // Re-render only the caption/meter, not the header or tooltip.
    refreshVital(vital, "Life", state.player.hp, state.player.max_hp,
      "health", state.player.health_next_sim_seconds);
    vital.classList.remove("defensive-impact");
    vital.style.removeProperty("animation-delay");
    if (hit) {
      void vital.offsetWidth;
      vital.classList.add("defensive-impact");
    }
  }
  function paintDefensiveHit(vital) {
    if (!vital) return;
    const hit = defensivePlayback.current;
    let badge = vital.querySelector(".defensive-hit-value:not(.group-combat-hit)");
    if (!hit) {
      if (badge) badge.remove();
      vital.classList.remove("defensive-impact");
      return;
    }
    if (!badge) {
      badge = document.createElement("span");
      badge.className = "defensive-hit-value";
      badge.setAttribute("aria-live", "polite");
      vital.appendChild(badge);
    }
    const text = "−" + hit.damage + " HP";
    if (badge.textContent !== text) badge.textContent = text;
  }
  function caravanReadMarker() {
    const key = caravanNoticeKey(state);
    let saved = 0;
    try { saved = Number(localStorage.getItem(key)) || 0; } catch {}
    return Math.max(saved, caravanReadMemory.get(key) || 0);
  }
  function acknowledgeCaravanNotice(id) {
    const first = unreadCaravanNotices(state.caravan_notices, caravanReadMarker())[0];
    if (!first || first.id !== id) return;
    const key = caravanNoticeKey(state);
    caravanReadMemory.set(key, id);
    try { localStorage.setItem(key, String(id)); } catch {}
    refreshCaravanNotices();
    if (first.side === "raid" && first.kind === "caravan_player_battle" && !first.raid_succeeded && !state.duel) {
      navigateTo("world");
      duelPreviewTarget = null;
      render();
    }
  }
  function refreshCaravanNotices() {
    const slot = root.querySelector(".caravan-notice-slot");
    if (!slot || !state?.started || combatPresentation) return;
    const unread = unreadCaravanNotices(state.caravan_notices, caravanReadMarker());
    const notice = unread[0];
    if (!notice) { slot.replaceChildren(); delete slot.dataset.noticeKey; return; }
    const viewKey = notice.id + ":" + unread.length;
    if (slot.dataset.noticeKey === viewKey) return;

    slot.dataset.noticeKey = viewKey;
    const battle = ["caravan_raid","caravan_player_battle"].includes(notice.kind);
    const tone = notice.draw_reason ? "neutral" : notice.raid_succeeded || notice.defense_succeeded ? "success" : battle || notice.kind === "caravan_escort_failed" ? "danger" :
      notice.kind === "caravan_escort_completed" ? "success" : "neutral";
    slot.innerHTML = '<aside class="caravan-notice ' + tone + '" aria-label="Caravan notice">' +
      '<div class="caravan-notice-heading" role="status"><span>' + esc(caravanNoticeTitle(notice)) +
      '</span><small>' + unread.length + ' unread</small></div>' +
      '<p>' + esc(notice.notice_summary || notice.text) + '</p><small>' + esc(eventTime(notice)) + '</small>' +
      (notice.side !== "raid" && notice.actions?.length ? '<details><summary>View battle log (' + notice.actions.length +
        ' actions)</summary><ol class="caravan-notice-log">' + notice.actions.map(a =>
        '<li>' + esc(a.text) + '</li>').join("") + '</ol>' +
        chronicleCopyButton(notice) + '</details>' : '') +
      '<div class="caravan-notice-controls">' +
      button("Acknowledge", 'data-ui="caravan-notice-ack" data-id="' + esc(notice.id) + '"', "gold") +
      '</div></aside>';

  }
  function nextId() {
    if (window.crypto && window.crypto.randomUUID) return window.crypto.randomUUID();
    return "web:" + Date.now() + ":" + Math.random().toString(36).slice(2);
  }

  function markServerDisconnected() {
    if (offline) return;
    offline = true;
    // A disconnected client must not keep stale menus or controls visible.
    stopLiveEvents();
    stopPresence();
    render();
  }

  async function request(url, body) {
    const headers = multiMode ? {} : { "X-Game-Token": token };
    if (multiMode && body !== undefined &&
        url !== "/api/auth/login" && url !== "/api/auth/register") {
      headers["X-CSRF-Token"] = csrfToken;
    }
    if (multiMode && url === "/api/action" && state?.projection_base &&
        actionBaselines.has(state.projection_base)) {
      headers["X-Oathmere-Projection"] = state.projection_base;
      headers["X-Oathmere-Projection-Catchup"] = "1";
    }
    const options = { method: body === undefined ? "GET" : "POST", headers };
    if (body !== undefined) {
      headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    let response;
    try {
      response = await fetch(url, options);
    } catch {
      markServerDisconnected();
      throw Error("The game server is unavailable");
    }
    const receivedAt = performance.now();
    let data;
    try { data = await response.json(); } catch { throw Error("The server sent an invalid response"); }
    if ((url === "/api/state" && data.next_world_tick_seconds !== undefined) ||
        (data.state && data.state.next_world_tick_seconds !== undefined) ||
        (Object.hasOwn(data, "patch") && data.next_world_tick_seconds !== undefined)) {
      clockSyncedAt = Date.now();
    }
    for (const projection of [data, data.state]) {
      if (projection?.map_clock) {
        const priorClock = state?.actor_id === projection.actor_id && !offline ? state?.map_clock : null;
        projection.map_clock = reconcileMapClock(priorClock, projection.map_clock, receivedAt);
      }
    }
    if (response.status === 401) { authNeeded = true; actionBaselines.clear(); }
    if (!response.ok) throw Error(data.error || "Request failed");
    authNeeded = false;
    if (data.state?.projection_base) actionBaselines.remember(data.state);
    else if (data.projection_base && !Object.hasOwn(data, "patch"))
      actionBaselines.remember(data);
    return data;
  }

  async function load(preservePage = false) {
    if (loadingWorld) return;
    loadingWorld = true;
    try {
      const health = await request("/api/health");
      multiMode = health.mode === "multi-account-local";
      storyPreview = Boolean(health.story_preview);
      inviteRequired = Boolean(health.invite_required);
      emailAuth = Boolean(health.email_auth);
      lineageCatalog = Array.isArray(health.lineages) ? health.lineages : [];
      manualWorldAdvance = !multiMode || Boolean(health.dev_fast_forward);
      secureWorldClock = storyPreview || (multiMode && (health.automatic_clock ?? !manualWorldAdvance));
      if (multiMode) {
        if (emailAuth && emailLink) {
          authNeeded = true; offline = false; state = null; actionBaselines.clear();
          if (emailLink.purpose === "verify") await confirmEmailLink(); else render();
          return;
        }
        if (emailAuth && firstLoginProof) {
          authNeeded = true; offline = false; state = null; actionBaselines.clear(); render(); return;
        }
        const account = await request("/api/auth/session");
        csrfToken = account.csrf || "";
        if (!account.authenticated) {
          authNeeded = true;
          offline = false;
          state = null;
          actionBaselines.clear();
          render();
          return;
        }
      }
      state = await request("/api/state");
      if (state.started && !state.player.lineage_selected && !pendingIntroduction()) markIntroductionPending();
      if (!preservePage)
        tab = state.duel && state.duel.role !== "defender" ? "duel" : (state.arena?.gauntlet?.active || state.arena?.pending_race || state.arena?.archery_multiplayer?.match) ? "track" : (storyPreview || (state.player?.story?.status === "active" && state.player.story.completed === 0)) ? "cityhall" : "character";
      if (state.arena?.gauntlet?.active) arenaSection = "gauntlet";
      else if (state.arena?.pending_race && !preservePage) {arenaSection="racing";raceSection="race";raceReplay=null;}
      else if (state.arena?.archery_multiplayer?.match && !preservePage) {arenaSection="archery";archerySection="multiplayer";}
      if(!preservePage) finishedRaceView=null;
      offline = false;
      syncAttunements();
      initializeReadMarkers();
      startLiveEvents();
      startPresence();
    } catch (error) {
      if (!authNeeded) {
        markServerDisconnected();
        if (!preservePage) notify(error.message, true);
      }
    } finally {
      loadingWorld = false;
      render();
    }
  }

  async function checkServerConnection() {
    // Check the live server rather than trusting the browser's "online" flag.
    // One small request every five seconds detects shut-down servers even
    // when a tab is idle and the last game screen is still in memory.
    if (probingServer || loadingWorld || (!state && !offline && !authNeeded)) return;
    probingServer = true;
    const controller = new AbortController();
    const limit = setTimeout(() => controller.abort(), 3500);
    try {
      const response = await fetch("/api/health", {
        cache: "no-store", signal: controller.signal
      });
      if (!response.ok || (await response.json()).ok !== true)
        throw Error("Server health check failed");
      if (offline) await load(true);
    } catch {
      markServerDisconnected();
    } finally {
      clearTimeout(limit);
      probingServer = false;
    }
  }

  async function playGroupCombat(before, after) {
    const frames = groupCombatFrames(before, after);
    if (!frames.length) return;
    for (const frame of frames) {
      if (!state?.started || state.actor_id !== after.actor_id) break;
      combatPresentation = frame.state;
      render();
      if (frame.damage) {
        const vital = root.querySelector(".vital-health");
        if (vital) {
          vital.classList.add("group-combat-impact");
          const badge = document.createElement("span");
          badge.className = "defensive-hit-value group-combat-hit";
          badge.textContent = "−" + frame.damage + " HP";
          vital.appendChild(badge);
        }
      }
      await new Promise(resolve => setTimeout(resolve, 750));
    }
    combatPresentation = null;
  }
  function syncAttunements() {
    if (state && state.started) selectedAttunements = new Set(state.player.attuned_paths);
  }
  async function send(path, body, success = "Action complete") {
    if (pending || combatPresentation) return;
    pending = true;
    const overnight = body?.action === "rent_tavern_room" ||
      (body?.action === "complete_quest" && body.params?.quest_id === "shelter" &&
       ["fallen_star_v4", "fallen_star_v5", "fallen_star_v6", "fallen_star_v7"].includes(state?.player?.story?.version));
    if (overnight) tutorialNight = true;
    const combatAction = path === "/api/action" && ["engage_duel","duel_turn","caravan_raid_turn","flee_duel"].includes(body?.action);
    const priorCombat = combatAction ? {...state, player:{...state.player}, duel:state.duel, users:state.users} : null;
    // Freeze the displayed round until the authoritative response arrives,
    // including any SSE packet that races ahead of the HTTP response.
    if (combatAction) combatPresentation = priorCombat;
    mapMutation++;
    const journeyCommand = path === "/api/action" &&
      ["explore_hex", "travel", "stop_travel", "resume_travel", "cancel_travel", "escort_caravan", "abandon_escort", "raid_caravan", "abandon_raid"].includes(body?.action);
    // Do not tear down the map before a journey command returns.
    if (journeyCommand) {
      for (const el of root.querySelectorAll(".journey button, .map-hotlist button, .travel-route-preview button, .caravan-inspector button"))
        el.disabled = true;
    } else if (path === "/api/action" && ["practice_magic", "unlock_magic"].includes(body?.action)) {
      // No layout changes until the reply. Keep the current Magic page and
      // disable its actions immediately, rather than rebuilding the whole
      // shell (including Chronicle and character art) before sending.
      for (const el of root.querySelectorAll('button[data-ui="practice"], button[data-ui="unlock"], button[data-ui="field-cast"], button[data-ui="attune"]'))
        el.disabled = true;
    } else render();
    try {
      const [result] = await Promise.all([request(path, body), overnight ?
        new Promise(resolve => setTimeout(resolve, 450)) : Promise.resolve()]);
      const oldLevel = state && state.started ? state.player.level : 1;
      const oldStats = state && state.started ? {
        hp: state.player.max_hp,
        strength: state.player.strength,
        defense: state.player.defense,
        mana: state.player.max_mana
      } : { hp: 0, strength: 0, defense: 0, mana: 0 };
      // A live event may arrive after a command commits but before its HTTP
      // response. Never overwrite a newer pushed state with an older result.
      if (Object.hasOwn(result, "patch")) {
        try { state = actionBaselines.merge(state, result); }
        catch { state = await request("/api/state"); }
      } else {
        state = (multiMode && state && result.state &&
                 (state.activity_revision || 0) >
                 (result.state.activity_revision || 0)) ?
          await request("/api/state") : result.state;
      }
      if (state && state.started && state.player.level > oldLevel) {
        levelCelebration = { from: oldLevel, to: state.player.level,
          hp: state.player.max_hp - oldStats.hp,
          strength: state.player.strength - oldStats.strength,
          defense: state.player.defense - oldStats.defense,
          mana: state.player.max_mana - oldStats.mana };
      }
      syncAttunements();
      // Action responses already carry full map and University projections.
      mapTravelSettlePending = false;
      universityNeedsRefresh = false;
      if (body && ["start_encounter", "start_duel", "start_gauntlet", "continue_gauntlet", "engage_duel", "duel_turn", "caravan_raid_turn", "flee_duel"].includes(body.action)) {
        tab = "duel";
        if (body.action === "engage_duel") duelPreviewTarget = null;
      }
      if (combatAction) {
        if (priorCombat.duel?.group_rounds) await playGroupCombat(priorCombat, state);
        else {
          combatPresentation = beforeCombatCounter(priorCombat, state);
          if (combatPresentation) {
            render();
            await new Promise(resolve => setTimeout(resolve, 750));
          }
        }
        combatPresentation = null;
      }
      if (body && body.action === "practice_magic" && result.result) {
        latestPractice = { ...result.result, nodeId: body.params.node_id };
        tab = "magic";
        const message = learnedSpellMessage(result.result.learned_spells, state.magic_nodes || []);
        if (message) {
          notify(message, false, {tone:"success"});
          success = null;
        }
      }
      if (body && body.action === "unlock_magic") {
        const node = state.magic_nodes?.find(n => n.node_id === body.params.node_id);
        // An alternate branch may already meet mastery through shared school XP.
        if (node?.mastered) {
          notify(learnedSpellMessage([node.node_id], state.magic_nodes), false, {tone:"success"});
          success = null;
        }
      }
      if (body && body.action === "send_chat") chatDraft = "";
      if (body && body.action === "flee_duel") {
        success = null;
        if (result.result?.outcome === "fled" && state.last_duel?.caravan) {
          const outcome = combatOutcome(state);
          if (outcome) notify(outcome.message, false, {...outcome, persistent:true});
        }
      }
      // Every combat turn is already reported on the combat screen.
      if (combatAction) success = null;
       if (path === "/api/new") tab = state.player.story?.status === "active" ? "cityhall" : "character";
      if (body && ["start_race","race_horse","arena_race"].includes(body.action)) { tab = "track"; arenaSection = "racing"; raceSection = "race"; raceReplay = null; finishedRaceView=null; }
      if (body && body.action === "claim_gauntlet") { tab = "track"; arenaSection = "gauntlet"; }
      if (body && ["start_gauntlet","continue_gauntlet"].includes(body.action)) arenaSection = "gauntlet";
      if (body?.action === "accept_quest" && result.result?.reward_message) {
        confirmationIntent = {title:"Quest item received", description:result.result.reward_message,
          button:"Acknowledge", acknowledgeOnly:true};
      }
      if (body?.action === "complete_quest" && result.result?.removed_message) {
        confirmationIntent = {title:"Quest item returned", description:result.result.removed_message,
          button:"Acknowledge", acknowledgeOnly:true};
      }
      if (typeof success === "function") notify(success(result.result));
      else if (success !== null) notify(body && body.action === "cast_spell" && result.result ?
        result.result.message : success);
    } catch (error) {
      notify(error.message, true);
    } finally {
      combatPresentation = null;
      tutorialNight = false;
      pending = false;
      render();
      if (overnight) revealFromDark();
    }
  }
  function action(name, params, success) {
    return send("/api/action", { action: name, params, id: nextId() }, success);
  }
  function advance(minutes) {
    return send("/api/advance", multiMode ?
      { minutes: Number(minutes), id: nextId() } :
      { minutes: Number(minutes) }, "World time advanced");
  }

  function lineagePicker() {
    return '<fieldset class="lineage-fieldset" aria-label="Lineage options">' +
      '<div class="lineage-grid">' + lineageCatalog.map(spec =>
        '<label class="lineage-option"><input type="radio" name="lineage" value="' +
        esc(spec.id) + '" required>' +
        '<span class="lineage-option-body"><span class="lineage-emblem" aria-hidden="true">' + ({human:'♜',elf:'✧',dwarf:'⚒',orc:'⚔'}[spec.id] || '✦') + '</span><strong>' + esc(spec.title) +
        '</strong><small>' + esc(spec.description) + '</small>' +
        '<span class="lineage-stats">Work: +' + spec.work[0] + ' Manual · +' +
        spec.work[1] + ' Intellect · +' + spec.work[2] + ' Endurance</span>' +
        '<span class="lineage-stats">Combat: +' + spec.attack + ' Attack / +' +
        spec.defense + ' Defense</span>' +
        '<span class="lineage-trait">' +
        esc(spec.trait) + ': ' + esc(spec.trait_description) +
        '</span></span></label>').join('') + '</div></fieldset>';
  }

  function introKey(actorId) { return "oathmere.welcome." + actorId; }
  function pendingIntroduction() {
    if (!state || !state.actor_id) return false;
    if (introActor === state.actor_id) return true;
    try { return ["pending","welcome"].includes(localStorage.getItem(introKey(state.actor_id))); }
    catch { return false; }
  }
  function markIntroductionPending() {
    if (!state || !state.actor_id) return;
    introActor = state.actor_id;
    appearanceDone = false;
    try { localStorage.setItem(introKey(state.actor_id), "pending"); }
    catch { /* Keep the welcome step in this page session. */ }
  }
  function completeIntroduction() {
    if (!state || !state.actor_id) return;
    if (introActor === state.actor_id) introActor = null;
    try { localStorage.removeItem(introKey(state.actor_id)); }
    catch { /* The button still opens the city interface. */ }
  }
  function onboardingAppearancePending() {
    if (!pendingIntroduction() || appearanceDone) return false;
    try { return localStorage.getItem(introKey(state.actor_id)) !== "welcome"; }
    catch { return true; }
  }
  function onboardingAppearancePage() {
    return '<div class="entry"><div class="entry-card onboarding-appearance">' +
      '<div class="eyebrow">Step 3 of 4 · Appearance</div><h1>Make it your own</h1>' +
      '<p>Choose the features of your adventurer.</p>' +
      characterMarkup(playerVisual(state), state.actor_id || "hero", esc) +
      appearanceForm(playerVisual(state), esc) +
      button("Continue", 'data-ui="onboarding-appearance-done"' + disabled(pending || queuedOnboardingAppearance), "full gold") +
      '</div></div>';
  }
  async function saveOnboardingAppearance(appearance) {
    // Coalesce rapid edits while the previous save is in flight. Keep the
    // form mounted and interactive, but wait for all saves before continuing.
    queuedOnboardingAppearance = appearance;
    if (pending) return;
    while (queuedOnboardingAppearance) {
      const next = queuedOnboardingAppearance;
      queuedOnboardingAppearance = null;
      if (offline || authNeeded || !onboardingAppearancePending()) break;
      await action("change_appearance", {appearance: next}, null);
    }
  }
  function lineagePromptPage() {
    return '<div class="entry"><div class="entry-card lineage-entry">' +
      '<div class="entry-seal">✦</div><div class="eyebrow onboarding-step">Step 1 of 4 · Lineage</div><h1>Choose your lineage</h1>' +
      '<p>Choose the heritage of your adventurer.</p>' +
      '<form id="lineageChoiceForm">' + lineagePicker() +
      '<button class="button full gold" type="submit">Confirm lineage</button></form>' +
      '</div></div>';
  }
  const combatAttributes = [
    ["strength", "Strength", "Physical damage", 17],
    ["defense", "Defense", "Resistance to physical damage", 17],
    ["precision", "Precision", "Chance to land an attack", 17],
    ["agility", "Agility", "Chance to evade an attack", 17],
    ["focus", "Focus", "Magical power", 16],
    ["resolve", "Resolve", "Resistance to magical damage", 16],
  ];
  function combatAllocationPage() {
    const prior = root.querySelector("#combatAllocationForm");
    const values = Object.fromEntries(combatAttributes.map(([key, , , initial]) => [
      key, prior?.dataset.actor === state.actor_id ? prior.elements[key].value : initial
    ]));
    const total = Object.values(values).reduce((sum, value) => sum + Number(value), 0);
    const invalid = total !== 100 || Object.values(values).some(v => !Number.isInteger(Number(v)) || Number(v) < 1);
    return '<div class="entry"><div class="entry-card combat-allocation">' +
      '<div class="eyebrow">Step 2 of 4 · Combat Attributes</div><h1>Choose your strengths</h1>' +
      '<p>Allocate 100 points. You can train every attribute later.</p>' +
      '<form id="combatAllocationForm" data-actor="' + esc(state.actor_id) + '"><div class="allocation-grid">' +
      combatAttributes.map(([key, title, desc]) =>
        '<label class="allocation-row"><span><strong>' + title + '</strong><small>' + desc +
        '</small></span><input type="number" name="' + key + '" min="1" max="95" step="1" value="' +
        esc(values[key]) + '" required></label>').join("") +
      '</div><p class="allocation-total" role="status">' + total + ' / 100 allocated</p>' +
      '<button type="submit" class="button full gold"'+disabled(pending || invalid)+'>Confirm attributes</button></form></div></div>';
  }
  function trainingOptions(stamina, selected = 5) {
    const maximum = Math.floor(stamina / 5) * 5;
    if (maximum < 5) return '<option value="0">0 stamina</option>';
    selected = Math.min(maximum, selected || 5);
    return Array.from({length: maximum / 5}, (_, i) => (i+1)*5).map(n =>
      '<option value="' + n + '"' + (n === selected ? ' selected' : '') + '>' +
      n + ' stamina</option>').join("");
  }
  function renderTrainingYard() {
    const p = state.player;
    if (!p.combat_training_location) return heading("", "Training Yard", "") +
      '<p class="empty">Visit a city or Alderwick to train.</p>';
    return heading("", "Training Yard", "") + '<p data-training-rest class="small"' + (p.rested?.bonus_pct ? '>' + esc(p.rested.status) + ' · +' + p.rested.bonus_pct + '% training for ' + p.rested.effort_remaining + ' more sets.' : ' hidden>') + '</p>'  + panel("Combat Attributes", "",
      combatAttributes.map(([key, title, desc]) =>
        '<form class="combat-training-row" data-combat-training="' + key + '">' +
        '<div><strong>' + title + ' · ' + p[key] + '</strong><small>' + desc + '</small></div>' +
        '<select name="stamina" aria-label="Stamina for ' + title + '" data-available="' +
        Math.floor(p.stamina/5)*5 + '"' + disabled(isBusy() || p.stamina<5) + '>' +
        trainingOptions(p.stamina) + '</select><button type="submit" class="button s gold"' +
        disabled(isBusy() || p.stamina<5) + '>Train</button></form>').join(""));
  }
  function revealFromDark() {
    const dawn = document.createElement("div");
    dawn.className = "quest-dawn-fade";
    dawn.setAttribute("aria-hidden", "true");
    root.appendChild(dawn);
    setTimeout(() => dawn.remove(), 650);
  }
  let enteringOathmere = false;
  function enterOathmere() {
    if (enteringOathmere) return;
    enteringOathmere = true;
    const night = document.createElement("div");
    night.className = "quest-night-fade";
    night.setAttribute("aria-hidden", "true");
    // Mount outside the render root so a live snapshot cannot interrupt the fade.
    document.body.appendChild(night);
    setTimeout(() => {
      completeIntroduction();
      tab = state.player.story?.status === "active" ? "cityhall" : "character";
      render();
      night.remove();
      revealFromDark();
      enteringOathmere = false;
    }, 450);
  }
  function introductionPage() {
    if (["fallen_star_v4", "fallen_star_v5", "fallen_star_v6", "fallen_star_v7"].includes(state.player.story?.version))
      return '<div class="entry"><div class="entry-card"><div class="entry-seal">✦</div>' +
        '<div class="eyebrow">Step 4 of 4 · Your story begins</div><h1>Welcome to Oathmere</h1>' +
        button("Enter Oathmere", 'data-ui="enter-oathmere"', "full gold") + '</div></div>';
    return '<div class="entry"><div class="entry-card">' +
      '<div class="entry-seal">✦</div><div class="eyebrow">Step 4 of 4 · Your story begins</div>' +
      '<h1>Welcome to Oathmere</h1>' +
      '<p>Long ago, a star fell from the heavens. Magic stirred across the land, and survivors swore an oath to rebuild.</p>' +
      (state.player.story?.version === 'fallen_star_v3' ? '<p>An unfamiliar place awaits you. You have no coin, no shelter and no answers. Your first steps will be yours to choose.</p>' : state.wilderness?.village?.id === 'site-035' ? '<p>You arrive in Alderwick, a small woodland village, with a handful of coins and no reputation. The star on its signs is a reminder of promises made long before you were born.</p>' : '<p>You begin your journey with a handful of coins and no reputation. The star is a reminder of promises made long before you were born.</p>') +
      '<p>What you become is yours to decide. Every legacy begins with an oath.</p>' +
      button("Enter Oathmere", 'data-ui="enter-oathmere"', "full gold") +
      '</div></div>';
  }

  function passwordToggle(target) {
    return '<button type="button" class="password-toggle" data-ui="toggle-password" ' +
      'data-password-for="' + target + '" aria-label="Show password" ' +
      'title="Show password" aria-pressed="false">' +
      '<svg viewBox="0 0 24 24" width="19" height="19" fill="none" ' +
      'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" ' +
      'stroke-linejoin="round" aria-hidden="true">' +
      '<path d="M2.4 12s3.5-6 9.6-6 9.6 6 9.6 6-3.5 6-9.6 6-9.6-6z"/>' +
      '<circle cx="12" cy="12" r="2.8"/>' +
      '<path class="password-eye-slash" d="M3 3 21 21"/></svg></button>';
  }

  function authPage() {
    if (multiMode) {
      const val = key => ' value="' + esc(authDraft[key] || "") + '"';
      const message = authMessage ? '<p class="auth-notice" role="status">' + esc(authMessage) + '</p>' : "";
      const intro = '<div class="entry-seal">✦</div><h1>Welcome to Oathmere</h1>';
      const back = button("Back to sign in", 'type="button" data-ui="auth-mode" data-mode="login"', "ghost full");
      if (emailAuth && emailLink) {
        if (emailLink.purpose === "verify")
          return '<div class="entry"><div class="entry-card">' + intro +
            '<p role="status">Confirming your email…</p></div></div>';
        return '<div class="entry"><div class="entry-card">' + intro + message +
          '<h2>Choose a new password</h2>' +
          '<form id="emailLinkForm" class="stack">' +
          '<label for="resetPassword">New password (15 characters minimum)</label><input id="resetPassword" class="field" type="password" autocomplete="new-password" minlength="15" maxlength="128" required>' +
          '<button class="button full gold" type="submit">Reset password</button></form>' + back + '</div></div>';
      }
      if (emailAuth && authMode === "forgot") return '<div class="entry"><div class="entry-card">' + intro +
        '<h2>Recover your account</h2>' + message +
        '<form id="forgotPasswordForm" class="stack"><label for="forgotUsername">Email Address</label>' +
        '<input id="forgotUsername" class="field" type="email" autocomplete="email" required' + val("forgotUsername") + '>' +
        '<button class="button full gold" type="submit">Send recovery link</button></form>' + back + '</div></div>';
      const expanded = authMode === "register";
      const passwordMin = emailAuth ? 15 : 12;
      return '<div class="entry"><div class="entry-card auth-entry">' + intro + message +
      (expanded ? '<button class="auth-switch" type="button" data-ui="auth-mode" data-mode="login">▸ Sign in</button>' :
      '<form id="accountLoginForm" class="stack">' +
      '<label for="loginUsername">Email Address</label>' +
      '<input id="loginUsername" name="username" class="field" type="text" inputmode="email" autocomplete="username" ' +
      'maxlength="254" required' + val("loginUsername") + '>' +
      '<label for="loginPassword">Password</label>' +
      '<div class="password-input-wrap">' +
      '<input id="loginPassword" name="password" class="field" type="password" autocomplete="current-password" required>' +
      passwordToggle("loginPassword") + '</div>' +
      '<button class="button full gold" type="submit">Sign in</button></form>' +
      (emailAuth ? '<button type="button" class="auth-link" data-ui="auth-mode" data-mode="forgot">Forgot password?</button>' : "")) +
      '<details class="account-register"' + (expanded ? ' open' : '') + '><summary>Create an account</summary>' +
      '<form id="accountRegisterForm" class="stack">' +
      '<label for="registerUsername">Email Address</label>' +
      '<input id="registerUsername" class="field" type="email" autocomplete="email" maxlength="254" required' + val("registerUsername") + '>' +
      '<label for="registerCharacter">Character name</label>' +
      '<input id="registerCharacter" class="field" minlength="2" maxlength="28" required' + val("registerCharacter") + '>' +
      (inviteRequired ? '<label for="registerInvite">Invitation code</label>' +
      '<input id="registerInvite" class="field" autocomplete="off" placeholder="One-time code from game operator" required' + val("registerInvite") + '>' : "") +
      '<label for="registerPassword">Password (' + passwordMin + ' characters minimum)</label>' +
      '<div class="password-input-wrap"><input id="registerPassword" class="field" type="password" autocomplete="new-password" minlength="' + passwordMin + '" maxlength="128" required>' +
      passwordToggle("registerPassword") + '</div>' +
      '<button class="button full gold" type="submit">Register account</button>' +
      '</form></details>' +
      '<p class="small">Local development only. Do not expose this server over the internet.</p>' +
      '</div></div>';
    }
    return '<div class="entry"><div class="entry-card">' +
      '<div class="entry-seal">✦</div><div class="eyebrow">Private local world</div>' +
      '<h1>Enter the city gates</h1>' +
      '<p>This server requires the access code printed in its terminal. ' +
      'Only connect over your own trusted local network.</p>' +
      '<form id="accessForm"><label class="sr" for="access">Access code</label>' +
      '<div class="password-input-wrap">' +
      '<input id="access" class="field" type="password" autocomplete="off" placeholder="Server access code" required>' +
      passwordToggle("access") + '</div>' +
      '<button class="button full" type="submit">Enter world</button></form></div></div>';
  }
  function rememberAuthFields() {
    for (const id of ["loginUsername","registerUsername","registerCharacter","registerInvite","forgotUsername"]) {
      const el = document.getElementById(id);
      if (el) authDraft[id] = el.value;
    }
  }
  async function emailSubmit(url, body, success) {
    if (pending) return;
    rememberAuthFields();
    pending = true;
    try {
      await request(url, body);
      if (url.endsWith("/reset")) clearFirstLoginProof();
      authMessage = success;
      if (emailLink) history.replaceState(null, "", location.pathname + location.search);
      emailLink = null;
      authMode = "login";
    } catch (error) { authMessage = error.message; }
    finally { pending = false; authNeeded = true; render(); }
  }
  async function accountSubmit(url, body) {
    if (pending) return;
    rememberAuthFields();
    if (url.endsWith("/register")) authMode = "register";
    pending = true;
    try {
      const outcome = await request(url, body);
      if (outcome.email_pending) {
        clearFirstLoginProof();
        authDraft.loginUsername = body.username;
        authMessage = "Check your email. If this is a new account, confirm the verification link; if you already registered, look for recovery instructions.";
        authMode = "login"; authNeeded = true;
        return;
      }
      clearFirstLoginProof();
      authMessage = ""; authDraft = {}; authMode = "login";
      csrfToken = outcome.csrf || "";
      state = outcome.state;
      if (url.endsWith("/register")) markIntroductionPending();
      else if (!state.player.lineage_selected && !pendingIntroduction()) markIntroductionPending();
      pageHistory.length = 0;
      tab = "character";
      chatChannelKey = "global";
      chatDirectTarget = null;
      chatOpen = false;
      initializeReadMarkers();
      startLiveEvents();
      startPresence();
      authNeeded = false;
      offline = false;
      tab = "character";
      syncAttunements();
      if (url.endsWith("register")) notify("Character created");
    } catch (error) {
      authMessage = error.message;
      authNeeded = true;
    } finally {
      pending = false;
      render();
    }
  }

  function newCharacterPage() {
    return '<div class="entry"><div class="entry-card lineage-entry">' +
      '<div class="entry-seal">✦</div><div class="eyebrow">Welcome, traveler</div>' +
      '<h1>Your story begins in Oathmere.</h1>' +
      '<p>Enter an unfamiliar world as an unknown traveler. Choose your lineage, ' +
      'then discover where the roads lead.</p>' +
      '<form id="newGameForm"><label for="heroName">Character name</label>' +
      '<input class="field" id="heroName" maxlength="28" autocomplete="off" placeholder="Choose your character name" required>' +
      lineagePicker() +
      '<button class="button full gold" type="submit"' + disabled(pending) +
      '>Begin your adventure</button></form>' +
      '<p class="small">Unexplored places remain hidden on your map.</p>' +
      '</div></div>';
  }
  function refreshVital(old, label, value, maximum, kind, next) {
    if (!old) return;
    const hit = kind === "health" ? defensivePlayback.current : null;
    if (hit) {
      value = hit.remaining_hp;
      maximum = hit.max_hp ?? maximum;
    }
    // Preserve the hovered/focused DOM node across each world tick. Replacing
    // it with outerHTML dismisses the CSS tooltip and causes flashing.
    const wrapper = document.createElement("div");
    wrapper.innerHTML = meterStat(label, value, maximum, kind, next);
    const fresh = wrapper.firstElementChild;
    if (!fresh) return;
    old.setAttribute("aria-label", fresh.getAttribute("aria-label"));
    for (const key of ["hoverText", "timerLabel", "timerEnd", "timerFixed"]) {
      if (key in fresh.dataset) old.dataset[key] = fresh.dataset[key];
      else delete old.dataset[key];
    }
    const oldText = old.querySelector(".vital-caption strong");
    const newText = fresh.querySelector(".vital-caption strong");
    if (oldText && newText) oldText.textContent = newText.textContent;
    const oldProgress = old.querySelector("progress");
    const newProgress = fresh.querySelector("progress");
    if (oldProgress && newProgress) {
      oldProgress.max = newProgress.max;
      oldProgress.value = newProgress.value;
    }
    if (kind === "health") paintDefensiveHit(old);
  }
  function offlinePage() {
    return '<div class="entry" role="alert"><div class="entry-card">' +
      '<div class="entry-seal">⌁</div><h1>Server disconnected</h1>' +
      '<p>Gameplay is temporarily unavailable. The client will reconnect ' +
      'automatically when the server returns.</p></div></div>';
  }

  // Decorative HUD glyphs are shared by the two appearance palettes.
  function immersiveVitalGlyph(kind) {
    const shapes = {
      health: '<path d="M16 27 5.4 16.5C-1 9.5 8 1.7 16 9c8-7.3 17 .5 10.6 7.5Z" fill="#d86c60" stroke="#ffe0b6" stroke-width="1.1"/><path d="M8 9c-2.8 1.6-3 4.5-.6 7" fill="none" stroke="#fff1de" stroke-width="2" stroke-linecap="round"/>',
      stamina: '<path d="M19 2 5 19h9l-2 11 15-18H17Z" fill="#d5d57e" stroke="#f8ecbf" stroke-width="1.2" stroke-linejoin="round"/><path d="m18 6-9 11h7" fill="none" stroke="#fffbd4" stroke-width="1.3"/>',
      mana: '<path d="M17 2C12 10 5 15 5 21a11 11 0 0 0 22 0c0-6-7-12-10-19Z" fill="#59a6d2" stroke="#d7f0ff" stroke-width="1.2"/><path d="M12 16c-4 5-2 9 3 10" fill="none" stroke="#e2f5ff" stroke-width="2" stroke-linecap="round"/>',
    };
    return '<svg viewBox="0 0 32 32" aria-hidden="true">' + shapes[kind] + '</svg>';
  }
  function meterStat(label, value, max, kind, simSeconds) {
    const v = Number(value) || 0;
    const maximum = Math.max(1, Number(max) || 1);
    const hint = v >= maximum ? label + ": Full" :
      simSeconds == null ? label + ": No passive recovery available" :
      label + ": Next increase in ";
    const timing = v < maximum && simSeconds != null ?
      timerAttrs(hint, simSeconds) : ' data-hover-text="' + esc(hint) + '"';
    return '<div class="vital vital-' + kind +
      '"' + timing + ' tabindex="0" aria-label="' +
      esc(label + ': ' + v + ' of ' + maximum + '. ' +
        (v >= maximum || simSeconds == null ? hint :
          hint + fullCountdown(timerSeconds(simSeconds)))) + '">' +
      '<div class="vital-caption"><span class="vital-icon" aria-hidden="true">' +
      immersiveVitalGlyph(kind) +
      '</span><span class="immersive-vital-name">' + (kind === "health" ? "HP" : label) + '</span><strong>' +
      v + '/' + maximum + '</strong></div>' +
      '<progress value="' + Math.max(0, Math.min(maximum, v)) +
      '" max="' + maximum + '" aria-label="' + esc(label) + '"></progress></div>';
  }
  function cooldownIcon(name) {
    const config = {
      job: { symbol: "▣", label: "Job" },
      food: { symbol: "♨", label: "Food" },
      potion: { symbol: "⚗", label: "Potion" },
    }[name];
    const data = state.player.cooldowns && state.player.cooldowns[name];
    const remaining = data ? data.remaining_minutes : 0;
    const max = data ? data.max_minutes : 1440;
    if (remaining <= 0) return "";
    const tip = config.label + " cooldown: ";
    const seconds = timerSeconds(remaining * 60);
    const time = fullCountdown(seconds);
    return '<div class="cooldown-chip ' + (remaining >= max ? 'at-cap' : '') +
      '" data-activity-key="cooldown-' + name + '"' +
      timerAttrs(tip, remaining * 60, seconds) +
      ' tabindex="0" aria-label="' + esc(tip + time) +
      '"><span aria-hidden="true">' + config.symbol + '</span><strong data-timer-display>' +
      time + '</strong></div>';
  }
  function activityIcons() {
    if (!state || !state.started) return "";
    const items = ["job", "food", "potion"].map(cooldownIcon).join("");
    const p = state.player;
    const incoming = multiMode ? (state.trades || []).filter(t =>
      t.recipient === state.actor_id).length : 0;
    const trade = incoming ?
      '<button class="cooldown-chip activity-clickable activity-trade" type="button" ' +
      'data-activity-key="trade" data-ui="activity-trade" title="' + incoming + ' incoming trade offer(s)" ' +
      'aria-label="' + incoming + ' incoming trade offer(s)">' +
      '<span aria-hidden="true">⇄</span><strong>' + incoming + ' trade' +
      (incoming === 1 ? '' : 's') + '</strong></button>' : "";
    const merits = state.merits || {};
    // Claiming transfers points from eligible achievements to balance:
    // it must not make the notification count go down and back up.
    const available = totalUnspentMerits(merits);
    const meritAlert = available > 0 ?
      '<button class="cooldown-chip activity-clickable" type="button" ' +
      'data-activity-key="merits" data-ui="activity-merits" data-hover-text="' +
      esc(available + ' Renown available') +
      '" aria-label="' + esc(available + ' Renown available') + '">' +
      '<span aria-hidden="true">✶</span><strong>' +
      available +
      '</strong></button>' : "";
    const lettersCount = (state.economy?.job_offers || []).length;
    const letters = lettersCount ?
      '<button class="cooldown-chip activity-clickable" type="button" ' +
      'data-activity-key="letters" data-ui="activity-letters" ' +
      'data-hover-text="' + lettersCount + ' employment letter' +
      (lettersCount === 1 ? '' : 's') + '" aria-label="Employment letters">' +
      '<span aria-hidden="true">✉</span><strong>' +
      lettersCount + ' letter' + (lettersCount === 1 ? '' : 's') + '</strong></button>' : "";
    const tripMinutes = p.destination && Number.isFinite(p.arrival_minute) ?
      Math.max(0, p.arrival_minute - state.minute) : 0;
    const travel = p.destination ?
      '<button class="cooldown-chip activity-clickable" type="button" data-activity-key="travel" data-ui="activity-travel" ' +
      timerAttrs("Traveling to " + (p.hex_target ? "(" + p.hex_target.join(", ") + ")" : pretty(p.destination)) + " · ", tripMinutes * 60) + ' ' +
      'aria-label="' + esc("Traveling to " + (p.hex_target ? "(" + p.hex_target.join(", ") + ")" : pretty(p.destination))) + '">' +
      '<span aria-hidden="true">♞</span><strong' + (secureWorldClock ? ' data-timer-display' : '') + '>' +
      esc(secureWorldClock ? compactWallTime(timerSeconds(tripMinutes * 60)) :
        state.dev_travel_seconds ? tripMinutes + "s" : simDuration(tripMinutes)) +
      '</strong></button>' : "";
    const hall = state.training_hall || {};
    const current = hall.active;
    let university = "";
    if (current) {
      const school = (hall.schools || []).find(s => s.id === current.school);
      const course = school && school.courses[current.index];
      const label = "University: " + (school ? school.name : pretty(current.school)) +
        (course ? " · " + course.name : "") + " · ";
      university = '<button class="cooldown-chip activity-clickable" type="button" ' +
        'data-activity-key="university" data-ui="activity-university"' +
        timerAttrs(label, current.remaining_minutes * 60) + ' aria-label="' +
        esc(label + fullCountdown(timerSeconds(current.remaining_minutes * 60))) +
        '"><span aria-hidden="true">✤</span><strong data-timer-display>' +
        compactWallTime(timerSeconds(current.remaining_minutes * 60)) +
        '</strong></button>';
    }
    const defendant = state.duel;
    const hospitalMinutes = Math.max(0,
      Number(p.defeated_until || 0) - Number(state.minute || 0));
    const hospital = hospitalMinutes > 0 ?
      '<button type="button" class="cooldown-chip activity-clickable activity-hospital" ' +
      'data-activity-key="hospital" data-ui="activity-hospital"' +
      timerAttrs("Incapacitated · ", hospitalMinutes * 60) +
      ' aria-label="Incapacitated">' +
      '<span aria-hidden="true">✚</span><strong data-timer-display>' +
      compactWallTime(Math.max(1, timerSeconds(hospitalMinutes * 60))) +
      '</strong></button>' : "";
    const reservation = state.world_map?.escort;
    const contractMinutes = reservation?.phase === "reserved" ? Math.max(0, reservation.join_minute - state.minute) : 0;
    const caravanContract = contractMinutes > 0 ?
      '<button class="cooldown-chip activity-clickable" type="button" data-activity-key="caravan-contract" data-ui="activity-caravan-contract"' +
      timerAttrs("Caravan departure · ", contractMinutes * 60) + ' aria-label="Caravan departure"><span aria-hidden="true">♞</span><strong data-timer-display>' +
      compactWallTime(Math.max(1, timerSeconds(contractMinutes * 60))) + '</strong></button>' : "";
    const defenderAlert = defendant && defendant.role === "defender" &&
      defendant.attack_started ?
      '<button class="cooldown-chip activity-clickable activity-combat" type="button" ' +
      'data-activity-key="combat" data-ui="activity-duel" title="' +
      esc("Under attack by " + state.duel.opponent_name +
        " · your character automatically counterattacks. Open to watch or flee.") +
      '" aria-label="Under attack · open combat">' +
       '<span aria-hidden="true">⚔</span><strong>Under attack</strong></button>' :
      state.world_map?.escort?.phase === "fighting" ?
      '<button class="cooldown-chip activity-clickable activity-combat" type="button" data-activity-key="combat" data-ui="activity-travel">' +
      '<span aria-hidden="true">⚔</span><strong>Under attack</strong></button>' : "";
    const roomRemaining = state.tavern?.room_boost_remaining || 0;
    const room = roomRemaining > 0 ?
      '<button class="cooldown-chip activity-clickable" type="button" ' +
      'data-activity-key="tavern-room" data-ui="activity-tavern"' +
      timerAttrs("Room recovery bonus · ", roomRemaining * 60) +
      ' aria-label="Double recovery active"><span aria-hidden="true">♜</span>' +
      '<strong data-timer-display>' +
      fullCountdown(timerSeconds(roomRemaining * 60)) + '</strong></button>' : "";
    const guildWar = state.guilds?.war;
    const warActivity = guildWar && ['live', 'notice'].includes(guildWar.status) ?
      '<button class="cooldown-chip activity-clickable" type="button" ' +
      'data-activity-key="war" data-ui="activity-war" ' +
      'data-hover-text="' + (guildWar.status === "live" ?
        'Banner Clash active · open your guild warfront' :
        'Banner Clash scheduled · prepare in Crownreach') +
      '" aria-label="Open Banner Clash warfront">' +
      '<span aria-hidden="true">⚑</span><strong>' +
      (guildWar.status === "live" ? 'War live' : 'War scheduled') +
      '</strong></button>' : "";
    const raceText = raceActivityText();
    const race = raceText ? '<button class="cooldown-chip activity-clickable" type="button" ' +
      'data-activity-key="race" data-ui="activity-race" data-hover-text="' + esc(raceText) +
      '" aria-label="Open horse race"><span aria-hidden="true">♞</span><strong>' +
      esc(raceText) + '</strong></button>' : "";
    const rest = state.player?.rested;
    const rested = rest?.bonus_pct ? '<button type="button" class="cooldown-chip activity-clickable" data-ui="activity-rest" data-activity-key="rested" title="' + esc(rest.effort_remaining + " rested efforts remaining · +" + rest.bonus_pct + "% training") + '">' + '<strong>' + esc(rest.status) + ' · ' + rest.effort_remaining + '</strong></button>' : '';
    return items + room + rested + meritAlert + warActivity + letters + trade + travel + university + hospital + caravanContract + defenderAlert + race;
  }
  function questCounts() {
    const mission = state.player.daily_missions?.status;
    return [(state.player.story?.available_count || 0) + (mission === "available" ? 1 : 0),
      (state.player.story?.active_count || 0) + (["active", "ready"].includes(mission) ? 1 : 0)];
  }
  function navButton(entry, className = "") {
    const locked = combatNavigationLocked();
    const [count, activeCount] = entry.id === "cityhall" ? questCounts() : [0, 0];
    return '<button type="button" class="nav-button ' + className +
      (tab === entry.id ? ' active' : '') +
      (locked ? ' combat-nav-locked' : '') +
      '" data-tab="' + esc(entry.id) + '"' + disabled(locked) +
      ' aria-current="' + (tab === entry.id ? 'page' : 'false') + '">' +
      '<span class="nav-icon" aria-hidden="true">' + navGlyph(entry) + '</span>' +
      '<span>' + esc(entry.title) + '</span>' +
      (entry.id === "cityhall" ? '<span class="quest-nav-counts"><span class="quest-nav-count" data-quest-count' +
        (count ? '' : ' hidden') + ' title="' + count + ' quests available to accept" aria-label="' + count + ' available quests">' + count + '</span>' +
        '<span class="quest-nav-count quest-active-count" data-quest-active-count' + (activeCount ? '' : ' hidden') +
        ' title="' + activeCount + ' quests in progress" aria-label="' + activeCount + ' quests in progress">' + activeCount + '</span></span>' : '') +
      '</button>';
  }
  function renderCaravanContracts() {
    const c = state.world_map?.escort;
    const reserved = c?.phase === "reserved";
    const active = reserved ? '<div class="map-hotlist-row"><span><strong>' + esc(c.name) + ' · Tier ' + esc(c.tier) + '</strong><small>' + esc(c.origin) + ' → ' + esc(c.destination) + ' · ' + esc(c.reward) + 'g on delivery · Departs in ' + '<span' + timerAttrs("", (c.join_minute - state.minute) * 60) + '>' + '<span data-timer-display>' + fullCountdown(timerSeconds((c.join_minute - state.minute) * 60)) + '</span></span></small></span>' + button("Cancel contract", 'data-ui="caravan-abandon"', "secondary") + '</div>' : "";
    const rows = renderCaravanDepartures();
    return heading("", "Caravan Contracts", "") + '<div class="map-hotlist-rows" data-city-caravan-contracts>' + active + (rows || (!active ? '<p>No departures available.</p>' : "")) + '</div>';
  }
  function availableServiceLinks() {
    const p = state.player;
    const remoteLinks = new Set(["inventory","equipment","magic","guilds","merits","cityhall"]);
    return [...cityLinks.filter(t => !p.story?.hidden_pages?.includes(t.id)).filter(t =>
      t.id === "tavern" ? Boolean(isAtCity(state) || state.wilderness?.village) :
      t.id === "city" ? Boolean(isAtCity(state) || mappedLocation(state)) :
      t.id === "training-yard" ? Boolean(p.combat_training_location) :
      (!t.onlyCity || t.onlyCity === p.city) &&
      (isAtCity(state) || remoteLinks.has(t.id))).map(t => t.id === "city" && !isAtCity(state) ? {...t,title:"Village Overview"} : t), ...wildernessServiceLinks(state)];
  }
  function currentCityOverview() {
    const links = availableServiceLinks();
    const personalIds = ["inventory","home","magic","guilds","merits"];
    return renderCityOverview({state,
      cityServices: links.filter(t => t.id !== "city" && !personalIds.includes(t.id)),
      personalServices: [...accountTabs, ...links.filter(t => personalIds.includes(t.id)),
        {id:"settings",icon:"☰",title:"Settings"}],
      esc, heading, panel, navGlyph, locked:combatNavigationLocked()});
  }
  const cityGateMemory = new Map();
  function cityGateStorageKey() { return "oathmere.city-arrival." + (state.actor_id || "hero"); }
  function cityGateAcknowledged() {
    const key = cityGateStorageKey();
    try { return localStorage.getItem(key) || cityGateMemory.get(key); }
    catch { return cityGateMemory.get(key); }
  }
  function refreshCityArrival() {
    const slot = root.querySelector(".city-arrival-slot");
    if (!slot) return;
    const arrival = !pending && !offline && !authNeeded && !state.duel &&
      !confirmationIntent && !guildLeaveIntent && !levelCelebration && !state.arena?.gauntlet?.active ?
      pendingCityArrival(state, cityGateAcknowledged()) : null;
    if (!arrival) {
      if (slot.dataset.arrivalKey) { slot.replaceChildren(); delete slot.dataset.arrivalKey; }
      return;
    }
    if (slot.dataset.arrivalKey === arrival.key) return;
    slot.dataset.arrivalKey = arrival.key;
    slot.innerHTML = '<div class="travel-confirm-overlay"><section class="travel-confirm-card" role="dialog" aria-modal="true" aria-labelledby="city-gate-title">' +
      '<h2 id="city-gate-title">You have arrived at the gates of ' + esc(arrival.name) + '</h2>' +
      '<div class="travel-confirm-actions">' + button("Enter", 'data-ui="city-enter"', "gold") + '</div></section></div>';
  }
  function storyHomePrompt() {
    const story = state.player.story;
    if (story?.status !== "active") return "";
    return '<section class="story-panel" data-story-home><div class="section-kicker">' + esc(story.title || "The Fallen Star") + ' · Chapter ' +
      (story.chapter || story.completed + 1) + ' of ' + story.total + '</div><h3>' + esc(story.current.title) + '</h3>' +
      '<p>Follow your story, or explore Oathmere at your own pace.</p>' +
      button("View quest", 'data-tab="cityhall"', "secondary") + '</section>';
  }
  function openingQuestOverlay() {
    const q = state?.player?.story?.quests?.find(q => q.id === "shelter" && q.status === "available");
    if (!q || state.duel) return "";
    const story = state.player.story;
    if (story.opening_scenes?.length) {
      if (openingSceneActor !== state.actor_id) {
        openingSceneActor = state.actor_id; openingScene = 0;
      }
      const last = openingScene === story.opening_scenes.length - 1;
      return '<div class="quest-opening-overlay"><section class="story-panel quest-opening quest-narrative" role="dialog" aria-modal="true" aria-label="' + esc(openingScene === 0 ? q.title : "Opening scene " + (openingScene + 1)) + '">' +
        (openingScene === 0 ? '<div class="section-kicker">Chapter 1</div><h2>' + esc(q.title) + '</h2>' : '') +
        '<p>' + esc(story.opening_scenes[openingScene]) + '</p>' +
        (last ? '<p><strong>Your first step:</strong> ' + esc(q.objectives[0].label) + '</p>' : '') +
        '<div class="quest-opening-actions">' + (last ?
          button("Accept quest", 'data-ui="quest-accept" data-quest="shelter"' + disabled(isBusy() || !q.can_accept), "gold") :
          button("Continue", 'data-ui="quest-opening-continue"' + disabled(isBusy()), "gold")) +
        '</div></section></div>';
    }
    if (openingQuestDismissed) return "";
    return '<div class="quest-opening-overlay"><section class="story-panel quest-opening" role="dialog" aria-modal="true" aria-labelledby="first-quest-title">' +
      '<div class="section-kicker">The Fallen Star · Chapter 1</div><h2 id="first-quest-title">' + esc(q.title) +
      '</h2><p>' + esc(q.text) + '</p><p><strong>Your first step:</strong> ' + esc(q.objectives[0].label) +
      '</p><div class="quest-opening-actions">' + button("Accept quest", 'data-ui="quest-accept" data-quest="shelter"' + disabled(isBusy() || !q.can_accept), "gold") +
      button("Later", 'data-ui="quest-opening-dismiss"', "secondary") + '</div></section></div>';
  }
  function tutorialPagePrompt(page) {
    const story = state?.player?.story;
    const quests = story?.quests || [];
    const revised = ["fallen_star_v4", "fallen_star_v5", "fallen_star_v6", "fallen_star_v7"].includes(story?.version);
    const labels = {shelter:"Speak with Elin", letter:"Speak with Mara", armory:"Speak with the armorer", guilds:"Explore guilds"};
    const prompts = quests.filter(q => q.can_interact && q.interact_page === page && !(revised && q.id === "shelter")).map(q =>
      '<section class="story-panel tutorial-context" data-tutorial-context><h3>' + esc(q.title) + '</h3><p>' + esc(q.interaction?.intro || q.text) + '</p>' +
      button(q.interaction?.label || q.interaction_button || labels[q.id], 'data-ui="quest-interact" data-quest="' + esc(q.id) + '"' + disabled(isBusy()), "gold") + '</section>');
    if (page === "tavern") {
      if (revised && story.dialogue) {
        const d = story.dialogue;
        prompts.push('<section class="story-panel tutorial-context quest-dialogue" data-tutorial-context aria-live="polite">' +
          '<p>' + esc(d.text) + '</p><div class="quest-dialogue-options">' +
          d.options.map(option => button(option.label, 'data-ui="quest-dialogue" data-choice="' + esc(option.id) + '"' + disabled(isBusy()), "gold")).join("") +
          (d.node === "welcome" ? button("Continue", 'data-ui="quest-complete" data-quest="shelter"' + disabled(isBusy()), "gold") : '') +
          '</div></section>');
      }
      const morning = revised && quests.find(q => q.id === "firewood" && q.status === "available" && q.can_accept);
      if (morning) {
        prompts.push('<section class="story-panel tutorial-context quest-morning" data-tutorial-context><p>' +
          esc(morning.text) + '</p>' + button("Accept quest", 'data-ui="quest-accept" data-quest="firewood"' + disabled(isBusy()), "gold") + '</section>');
      }
      for (const q of quests.filter(q => q.status === "accepted" && q.ready && ["shelter","firewood","thief","rest","letter"].includes(q.id) && !(revised && q.id === "shelter"))) {
        prompts.push('<section class="story-panel tutorial-context" data-tutorial-context><h3>' + esc(q.title) + '</h3><p>' + esc(q.interaction?.response || q.conclusion) + '</p>' +
          button("Complete quest", 'data-ui="quest-complete" data-quest="' + esc(q.id) + '"' + disabled(isBusy()), "gold") + '</section>');
      }
    }
    if (page === "armory") {
      for (const q of quests.filter(q => q.ready && q.interact_page === page && q.interaction)) {
        prompts.push('<section class="story-panel tutorial-context" data-tutorial-context><h3>' + esc(q.title) + '</h3><p>' + esc(q.interaction.response) + '</p>' +
          button("Complete quest", 'data-ui="quest-complete" data-quest="' + esc(q.id) + '"' + disabled(isBusy()), "gold") + '</section>');
      }
    }
    if (page === "world") {
      for (const q of quests.filter(q => q.status === "accepted" && (q.guide === "world" || q.can_fight))) {
        const hint = q.map_target ? "Travel to the highlighted region (" + q.map_target.join(", ") + ")." : "Follow your quest objectives.";
        prompts.push('<section class="story-panel tutorial-context" data-tutorial-context><h3>' + esc(q.title) + '</h3><p>' +
          esc(q.can_fight ? (q.encounter?.intro || "You spot the cutpurse near the trees and raise your dagger.") : hint) + '</p>' +
          (q.can_fight ? button(q.encounter?.button || "Confront Elin’s Cutpurse", 'data-ui="quest-fight"' + disabled(isBusy()), "gold") : '') + '</section>');
      }
    }
    return prompts.join("");
  }
  function refreshQuestGuides() {
    const quests = state?.player?.story?.quests || [];
    const guides = new Set(quests.map(q => q.guide));
    const targets = new Set(quests.filter(q => q.map_target).map(q => q.map_target.join(",")));
    for (const node of root.querySelectorAll(".nav-button[data-tab]")) {
      node.classList.toggle("quest-guide", !combatNavigationLocked() && guides.has(node.dataset.tab) && node.dataset.tab !== tab);
    }
    const actions = {
      gathering: '[data-wilderness="gather"][data-item="timber"]',
      equipment: '[data-ui="equip"]',
      "training-yard": '[data-combat-training] button[type="submit"]',
      magic: '[data-ui="unlock"], [data-ui="practice"]',
      tavern: '[data-ui="tavern-room"]',
    };
    for (const node of root.querySelectorAll(Object.values(actions).join(",") + ', [data-ui="quest-interact"], [data-ui="quest-dialogue"], [data-ui="quest-fight"], [data-ui="quest-complete"]')) {
      const roomNeeded = quests.some(q => q.status === "accepted" && q.guide === "tavern" &&
        q.objectives?.some(o => o.key === "room" && o.progress < o.target));
      const relevant = (actions[tab] && node.matches(actions[tab]) && guides.has(tab) &&
        (tab !== "tavern" || roomNeeded)) ||
        (node.dataset.ui === "quest-interact" || node.dataset.ui === "quest-dialogue" || node.dataset.ui === "quest-fight" || node.dataset.ui === "quest-complete");
      node.classList.toggle("quest-guide", !node.disabled && Boolean(relevant));
    }
    // The map uses SVG polygons and named-place markers; only highlight the
    // exact target supplied by the server, never the fog or unrelated terrain.
    for (const node of root.querySelectorAll('[data-ui="explore-hex"][data-x][data-y]')) {
      node.classList.toggle("quest-map-guide", targets.has(node.dataset.x + "," + node.dataset.y));
    }
  }
  function storyPreviewControls() {
    return '<section class="story-panel"><div class="section-kicker">Developer preview · isolated save</div><h3>Restart the story</h3>' +
      '<p>Start with a fresh test character, default attributes, inventory and quest journal. Your normal character and realm are untouched.</p>' +
      button("Restart as Human", 'data-ui="story-preview-reset" data-lineage="human"', "secondary") +
      button("Restart as Elf", 'data-ui="story-preview-reset" data-lineage="elf"', "secondary") + '</section>';
  }
  function shell() {
    const p = (combatPresentation || state).player;
    const location = (state.cities || []).find(c => c.id === p.city);
    const goalCity = (state.cities || []).find(c => c.id === p.destination);
    const inWilderness = !p.destination && !isAtCity(state);
    const servicesTitle = isAtCity(state) ? "City Services" : "Location Services";
    const place = state.world_map?.escort && state.world_map.escort.phase !== "reserved" ? (state.world_map.escort.phase === "escorting" ? "Escorting caravan" : "Caravan rendezvous") : p.destination ?
      (p.hex_target ? "Exploring the wilderness" :
        "En route to " + (goalCity ? goalCity.name : pretty(p.destination))) :
      inWilderness ? wildernessLocationName(state.wilderness) :
      location ? location.name : pretty(p.city);
    const renderers = {
      world: () => renderWorld() + renderActiveBounty(),
      city: currentCityOverview,
      gathering: renderGathering, investigation: renderInvestigation,
      bounties: renderBounties,
      "caravan-contracts": renderCaravanContracts,
      "training-yard": renderTrainingYard,
      market: () => renderMarket() + renderStalls(),
      magic: renderMagic, home: renderHome,
      companies: renderCompanies, job: renderEmployment, letters: renderLetters,
      inventory: renderInventory, training: renderTraining,
      character: () => storyHomePrompt() + renderCharacter(), equipment: renderEquipment,
      chronicle: renderChronicle, stables: renderStables,
      tavern: renderTavern,
      cityhall: () => renderCityHall() + (storyPreview ? storyPreviewControls() : ""), harbor: renderHarbor,
      church: renderChurch, people: renderPeople, armory: renderArmory,
      duel: renderDuel, track: renderTrack,
      profile: renderProfile,
      trade: renderTrade,
      guilds: renderGuilds, merits: renderMerits,
      settings: renderSettings,
    };
    const view = state.duel && state.duel.role !== "defender" ?
      renderDuel : (renderers[tab] || renderWorld);
    const availableCityLinks = availableServiceLinks();
    const sidebar = availableCityLinks.map(t => navButton(t)).join('');
    const personalIds = ["character","world","inventory","equipment","magic","guilds","merits","cityhall","chronicle","letters"];
    const personalLinks = personalIds.map(id => [...accountTabs,...availableCityLinks].find(t => t.id === id)).filter(Boolean);
    const immersiveSidebar = '<nav class="immersive-personal" aria-label="Adventurer menu">' + personalLinks.map(t => navButton(t)).join("") + '</nav><div class="immersive-section-label">' + servicesTitle + '</div><nav class="side-nav" aria-label="' + servicesTitle + '">' + availableCityLinks.filter(t => !personalIds.includes(t.id)).map(t => navButton(t)).join("") + '</nav>';
    const topLinks = accountTabs.map(t => navButton(t, "account-button")).join('');
    return '<div class="shell">' +
      '<header class="topbar"><div class="topbar-inner">' +
      '<div class="brand"><div class="brand-mark" aria-hidden="true">' +
      '<svg viewBox="0 0 40 40" fill="none"><path d="M20 2 38 20 20 38 2 20Z" stroke="currentColor" stroke-width="1.6"/><path d="M20 5 23 17 35 20 23 23 20 35 17 23 5 20 17 17Z" fill="currentColor"/><path d="M20 2V38M2 20H38" stroke="#fff0c0" stroke-opacity=".35"/></svg>' +
      '</div><span>OATHMERE</span></div>' +
      '<div class="statbar" aria-label="Character vitals">' +
      meterStat("Life", defensivePlayback.current?.remaining_hp ?? p.hp,
        defensivePlayback.current?.max_hp ?? p.max_hp, "health", p.health_next_sim_seconds) +
      meterStat("Stamina", p.stamina, p.max_stamina, "stamina", p.stamina_next_sim_seconds) +
      (p.story?.hidden_pages?.includes("magic") ? "" : meterStat("Mana", p.mana, p.max_mana, "mana", p.mana_next_sim_seconds)) +
      '<div class="gold-total"><strong>' +
      esc(money(p.gold)) + '</strong></div>' +
      '<div class="cooldown-strip activity-strip" aria-label="Active activities">' +
      activityIcons() + '</div></div>' +
      '<div class="top-actions">' +
      '<div class="world-time"><span>Oathmere time</span>' +
      '<strong id="eastern-clock">' + esc(easternNow()) + '</strong></div>' +
      '<nav class="account-nav" aria-label="Character menu">' + topLinks + '</nav>' +
      '<div class="account-utility">' +
      '<button class="settings-shortcut' + (tab === "settings" ? " active" : "") +
      '" type="button" data-ui="settings-open"' +
      disabled(combatNavigationLocked()) +
      ' aria-label="Open Settings" aria-current="' +
      (tab === "settings" ? "page" : "false") + '">' +
      '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" ' +
      'stroke-width="2" stroke-linecap="round">' +
      '<path d="M4 6h16M4 12h16M4 18h16"/></svg></button>' +
      (multiMode ? '<button class="logout-link" type="button" data-ui="account-logout">' +
        'Sign out</button>' : '') + '</div>' +
      '</div></div></header>' +
      '<div class="workspace">' +
      '<aside class="sidebar" aria-label="Locations and services">' +

      '<div class="sidebar-place"><strong>' + esc(place) + '</strong></div>' +
      immersiveSidebar +
      '</aside><div class="main-column">' +
      '<details class="mobile-nav"><summary>☷ &nbsp; Locations & services · ' +
      esc(place) + '</summary><nav aria-label="Mobile locations">' + sidebar +
      '</nav></details>' +
      '<main class="page" id="main-content">' +
      (tab === "character" && !(state.duel && state.duel.role !== "defender") ?
        '<section class="immersive-scene"><div class="immersive-scene-copy"><span>' + esc(place) + '</span><h1>Home</h1><div class="immersive-rule" aria-hidden="true"></div></div></section>' : "") + '<div data-tutorial-prompt>' + tutorialPagePrompt(tab) + '</div>' + view() +
      '</main></div></div><div class="caravan-notice-slot"></div><div class="city-arrival-slot"></div></div>';
  }

  function inventoryPanel() {
    const p = state.player;
    const inventory = Object.entries(p.inventory).filter(([, qty]) => qty > 0).sort();
    let body = inventory.length ? inventory.map(([item, qty]) => (
      '<div class="inventory-row"><span>' + esc(pretty(item)) +
      '</span><strong>× ' + qty + '</strong></div>'
    )).join("") : '<div class="empty">No items yet. Gather resources or visit a market.</div>';
    body += '<div class="divider"></div><div class="small">No fixed inventory limit in town. ' +
      'To travel, carry at most ' + p.cargo_limit +
      ' units, including equipment.</div>';
    return panel("Carried inventory", "Goods and resources", body, chip(p.cargo + " items"));
  }
  const chronicleCategories = ["Trade", "Combat", "Travel", "Gathering", "University",
    "Economy", "Equipment", "Magic", "Health", "Racing", "Property",
    "Guild", "Progression", "Training", "Quests", "Other"];
  function chronicleEvents() {
    const query = chronicleQuery.trim().toLowerCase();
    return groupChronicle(caravanChronicleEvents(state.events, state.caravan_notices).filter(e => !["caravan_defensive_hit", "caravan_raid_move"].includes(e.kind))).filter(event =>
      (chronicleCategory === "all" || event.category === chronicleCategory) &&
      (!query || [event.text, event.kind, event.category,
        ...(event.actions || []).map(action => action.text)].some(value =>
        String(value || "").toLowerCase().includes(query))));
  }
  function chronicleTag(category) {
    const name = chronicleCategories.includes(category) ? category : "Other";
    return '<span class="chronicle-tag" data-category="' + esc(name) + '">' + esc(name) + '</span>';
  }
  function chronicleCopyButton(event) {
    const line = e => '[' + eventTime(e) + '] ' + e.text;
    const log = '[' + (event.category || 'Other') + '] ' + line(event) +
      (event.actions || []).map(action => '\n' + line(action)).join('');
    return '<button type="button" class="chronicle-copy" data-copy-log="' +
      esc(encodeURIComponent(log)) + '" aria-label="Copy log" title="Copy log">' +
      '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 5V4H6a2 2 0 0 0-2 2v10h1"/></svg></button>';
  }
  async function copyChronicleLog(encoded) {
    try {
      const log = decodeURIComponent(encoded);
      try {
        if (!navigator.clipboard?.writeText) throw new Error("Clipboard unavailable");
        await navigator.clipboard.writeText(log);
      } catch {
        const field = document.createElement("textarea");
        field.value = log;
        field.style.cssText = "position:fixed;left:-9999px;top:0";
        document.body.appendChild(field);
        try {
          field.select();
          if (!document.execCommand("copy")) throw new Error("Copy failed");
        } finally { field.remove(); }
      }
      notify("Log copied to clipboard");
    } catch { notify("Could not copy log", true); }
  }
  function chronicleItems(rows) {
    return rows.length ? '<ul class="activity">' +
      rows.map(e => e.kind === "combat_encounter" || e.actions?.length ?
        '<li class="activity-encounter"><details data-encounter-id="' +
        esc(e.id) + '"' + (chronicleOpenEncounters.has(String(e.id)) ? ' open' : '') +
        '><summary><span class="encounter-title">' +
        '<span>' + chronicleTag(e.category) + ' ' + esc(e.text) +
        '</span><small class="encounter-disclosure"><span class="encounter-chevron" ' +
        'aria-hidden="true">▸</span> ' + e.actions.length + ' actions · ' +
        '<span class="when-closed">Click to expand</span>' +
        '<span class="when-open">Click to collapse</span></small></span>' +
        '<time title="Simulation elapsed: ' + esc(clock(e.minute)) +
        '">' + esc(eventTime(e)) + '</time></summary>' +
        '<ol class="encounter-rounds">' + e.actions.map(action =>
          '<li><span>' + esc(action.text) + '</span><span class="chronicle-meta"><time>' +
          esc(eventTime(action)) + '</time>' + chronicleCopyButton(action) +
          '</span></li>').join("") +
        '</ol></details>' + chronicleCopyButton(e) + '</li>' :
        '<li><span>' + chronicleTag(e.category) + ' ' + esc(e.text) +
        (e.race_replay ? ' · <a href="#" data-ui="race-replay" data-event="'+esc(e.id)+'">Replay race</a>' : '') +
        '</span><span class="chronicle-meta"><time title="Simulation elapsed: ' + esc(clock(e.minute)) +
        '">' + esc(eventTime(e)) + '</time>' + chronicleCopyButton(e) +
        '</span></li>').join("") +
      '</ul>' : '<p class="empty">No matching Chronicle events.</p>';
  }
  function chronicleResults() {
    const matches = chronicleEvents();
    const shown = Math.min(chronicleVisibleCount, matches.length);
    return '<p class="chronicle-count">Showing ' + shown + ' of ' +
      matches.length + ' matching entries · Recent activity</p>' +
      chronicleItems(matches.slice(0, shown)) +
      (shown < matches.length ? button("Show 50 more",
        'data-ui="chronicle-more"', "secondary") : '');
  }
  function rememberChronicleExpansion(container) {
    for (const details of container.querySelectorAll("details[data-encounter-id]")) {
      const key = details.dataset.encounterId;
      if (details.open) chronicleOpenEncounters.add(key);
      else chronicleOpenEncounters.delete(key);
    }
  }
  function chronicleFilterKey() {
    return chronicleCategory + "\u0000" + chronicleQuery + "\u0000" +
      chronicleVisibleCount;
  }
  function refreshChronicleList() {
    const list = document.getElementById("chronicle-list");
    if (!list || (renderedChronicleEvents === state.events &&
                  renderedChronicleNotices === state.caravan_notices &&
                  renderedChronicleFilterKey === chronicleFilterKey())) return;
    rememberChronicleExpansion(list);
    list.innerHTML = chronicleResults();
    renderedChronicleEvents = state.events;
    renderedChronicleNotices = state.caravan_notices;
    renderedChronicleFilterKey = chronicleFilterKey();
  }
  function activityPanel(showTitle = true) {
    const body = chronicleItems(groupChronicle((state.events || []).filter(e => !["caravan_defensive_hit", "caravan_raid_move"].includes(e.kind)).slice(0, 12)));
    return showTitle ? panel("Chronicle", "", body) :
      '<section class="panel chronicle-panel">' + body + '</section>';
  }
  // View modules receive a narrow interface rather than owning networking,
  // action execution or the mutable simulation state.
  const { renderWorld, renderMapSurvey, renderTravelConfirmation, renderHexConfirmation,
    renderCaravanMarkers, renderCaravanInspector, renderCaravanDepartures, renderJourneyControls, renderMarket, renderMagic, renderHome } =
    createWorldViews({
      getState: () => state,
      getPending: () => pending,
      getSecureWorldClock: () => secureWorldClock,
      getStoryPreview: () => storyPreview,
      getSchool: () => school,
      setSchool: value => { school = value; },
      getLatestPractice: () => latestPractice,
      getTravelIntent: () => travelIntent,
      getHexIntent: () => hexIntent,
      getMapZoom: () => mapZoom,
      getCaravanSelection: () => selectedCaravanId,
      getSelectedAttunements: () => selectedAttunements,
      esc, pretty, dur, disabled, button, panel, heading, isBusy, isPersonalBusy, progress, money,
    });

  function heading(kicker, title, subtitle) {
    // Page hierarchy: location is already in the sidebar; the page only needs a title.
    return '<div class="heading-row"><div><h2>' + esc(title) + '</h2>' +
      (subtitle ? '<p class="subheading">' + esc(subtitle) + '</p>' : '') +
      '</div></div>';
  }
  // Community presentation consumes scoped UI state, never network credentials
  // or mutable authoritative game objects.
  let liveCombatOrder = "newest", finishedCombatOrder = "oldest";
  let combatProfileId = null;
  const { renderPeople, renderProfile, refreshProfile, renderTrade, renderDuel } =
    createCommunityViews({
      getState: () => combatPresentation || state,
      getPeopleQuery: () => peopleQuery,
      getSearchScope: () => searchScope,
      getDuelPreviewTarget: () => duelPreviewTarget,
      getCaravanRaidTarget: () => caravanRaidTarget,
      getCombatLogOrder: () => {
        if ((combatPresentation || state).duel) { finishedCombatOrder = "oldest"; return liveCombatOrder; }
        return finishedCombatOrder;
      },
      getCombatProfileId: () => combatProfileId,
      getMultiMode: () => multiMode,
      getSelectedCharacterId: () => selectedCharacterId,
      getPending: () => pending || Boolean(combatPresentation),
      esc, pretty, money, dur, button, disabled, isBusy, isPersonalBusy, heading, panel,
      characterRow, progress, chip,
    });
  const { renderInventory, renderCharacter, renderEquipment, renderArmory } =
    createCharacterViews({
      getState: () => state,
      getArmoryCategory: () => armoryCategory,
      getEquipmentCategory: () => equipmentCategory,
      esc, pretty, clock, money, button, disabled, isBusy, isPersonalBusy, heading, panel,
      characterRow,
    });
  function renderSettings() {
    const selectedAppearance = themePreference;
    const appearance = ["light", "dark"].map(value =>
      button(value === "light" ? "Light" : "Dark",
        'type="button" data-ui="settings-theme" data-value="' + value +
        '" aria-pressed="' + (selectedAppearance === value) + '"',
        selectedAppearance === value ? "secondary settings-choice active" :
          "secondary settings-choice")).join("");
    const accountNote = multiMode ?
      "Your password and account data remain in the local Oathmere server." :
      "This world is using the local single-player preview.";
    const clockMode = storyPreview ?
      "Story preview · travel advances one world minute per real second" : state.dev_travel_seconds ?
      "Accelerated testing · one world minute per real second" :
      "Normal world clock";
    return heading("", "Settings", "") +
      '<div class="settings-grid">' +
      panel("Character appearance", "",
        characterMarkup(playerVisual(state), state.actor_id || "hero", esc) +
        appearanceForm(playerVisual(state), esc, pending)) +
      panel("Color theme", "",
        '<div class="settings-choices" role="group" aria-label="Color theme">' +
        appearance + '</div>') +
      panel("Email & notifications", "Not yet connected",
        '<p class="small">Planned: verified email address, notification categories, ' +
        'delivery preferences and opt-out controls. No email is currently sent ' +
        'or collected by these settings.</p>' +
        '<span class="settings-future">Future configuration</span>') +
      panel("Account & security", "",
        '<p class="small">' + esc(accountNote) + '</p>' +
        '<p class="small">Future: change password, manage signed-in sessions ' +
        'and review account security. Sign out remains available above.</p>') +
      panel("World & gameplay", "Current session",
        '<div class="settings-info"><span>World clock</span><strong>' +
        esc(clockMode) + '</strong></div>' +
        '<p class="small">Future: accessibility, sound and game notifications. ' +
        'Changing world simulation settings requires server-side controls.</p>') +
      '</div>';
  }
  function renderChronicle() {
    renderedChronicleEvents = state.events;
    renderedChronicleNotices = state.caravan_notices;
    renderedChronicleFilterKey = chronicleFilterKey();
    const options = ['<option value="all">All categories</option>'].concat(
      chronicleCategories.map(category => '<option value="' + esc(category) + '"' +
        (chronicleCategory === category ? " selected" : "") + '>' +
        esc(category) + '</option>')).join("");
    return heading("", "Chronicle", "") +
      '<section class="panel chronicle-panel">' +
      '<div class="chronicle-filters"><label for="chronicle-category">Event category</label>' +
      '<select id="chronicle-category" class="field">' + options + '</select>' +
      '<label for="chronicle-query">Search events</label>' +
      '<input id="chronicle-query" class="field" type="search" ' +
      'placeholder="Trade, combat, equipment…" maxlength="100" value="' +
      esc(chronicleQuery) + '"></div>' +
      '<div id="chronicle-list">' + chronicleResults() + '</div>' +
      '</section>';
  }
  function characterRow(label, value) {
    return '<div class="character-row"><span>' + esc(label) +
      '</span><strong>' + esc(value) + '</strong></div>';
  }
  const { renderStables, renderChurch, renderTrack, renderHarbor,
    renderGuilds, renderMerits, renderCityHall, renderJob, renderTraining, renderTavern, refreshTavern } =
    createCityViews({
      getState: () => state,
      getArenaSection: () => arenaSection,
      getRaceSection: () => raceSection,
      getArcherySection: () => archerySection,
      getFinishedRace: () => finishedRaceView?.actor===state?.actor_id ? finishedRaceView.race : null,
      getRaceReplay: () => raceReplay?.actor===state?.actor_id ? raceReplay : null,
      getExpandedUniversitySchool: () => expandedUniversitySchool,
      getPending: () => pending,
      timerAttrs, timerText: seconds => fullCountdown(timerSeconds(seconds)),
      esc, pretty, money, dur, button, disabled, isBusy, isPersonalBusy, heading, panel,
      characterRow, chip,
    });
  const { renderGathering, renderInvestigation, handleWildernessClick } = createWildernessViews({
    getState: () => state, action, render, isBusy,
    esc, pretty, button, disabled, panel,
  });
  // Economy page rendering and action dispatch own no networking or mutable
  // server state. The main coordinator only supplies its established callbacks.
  const { renderCompanies, renderEmployment, renderStalls, renderLetters } =
    createEconomyViews({
      getState: () => state,
      getCompanySection: () => companySection,
      esc, pretty, money, button, disabled, isBusy, heading, panel, timerAttrs, fullCountdown, timerSeconds,
    });
  const { handleEconomyClick } = createEconomyActions({
    getRoot: () => root, getState: () => state, action, notify,
    confirmAction: requestConfirmation,
  });
  function renderActiveBounty() {
    const b = state?.bounties?.active;
    return '<div data-active-bounty>' + (b ? panel("Active bounty", "",
      '<div class="wilderness-row"><div><strong>' + esc(b.enemy) + '</strong><p>' +
      esc(b.name) + ' · (' + b.x + ', ' + b.y + ') · Tier ' + b.tier +
      ' · ' + money(b.reward) + '</p><p class="small">' + dur(b.remaining_minutes) + ' remaining</p></div>' +
      button("Cancel", 'data-ui="bounty-cancel"' + disabled(isBusy()), "secondary") + '</div>') : "") + '</div>';
  }
  function renderBounties() {
    const offers = state?.bounties?.offers || [];
    return '<div data-bounty-board>' + heading("", "Bounty Board", "") + renderActiveBounty() +
      panel("Local bounties", "", offers.map(b =>
        '<div class="wilderness-row"><div><strong>' + esc(b.enemy) + '</strong><p>' +
        esc(b.name) + ' · (' + b.x + ', ' + b.y + ') · <span class="pve-tier pve-tier-' + b.tier +
        '">Tier ' + b.tier + '</span> · ' + money(b.reward) + '</p></div>' +
        button("Accept", 'data-ui="bounty-accept" data-site-id="' + esc(b.site_id) + '"' +
          disabled(!b.available || isBusy()), "gold") + '</div>'
      ).join("") || '<p>No local bounties available.</p>') + '</div>';
  }
  function levelUpOverlay() {
    if (!levelCelebration) return "";
    return '<div class="level-overlay" role="dialog" aria-modal="true" ' +
      'aria-labelledby="level-title"><div class="level-card">' +
      '<div class="level-sparks">✦ ✧ ✦</div>' +
      '<h2 id="level-title">LEVEL ' + levelCelebration.to + '!</h2>' +
      '<div class="level-gains">' +
      (levelCelebration.hp > 0 ? '<span>+' + levelCelebration.hp + ' Health Capacity</span>' : '') +
      (levelCelebration.strength > 0 ? '<span>+' + levelCelebration.strength + ' Strength</span>' : '') +
      (levelCelebration.defense > 0 ? '<span>+' + levelCelebration.defense + ' Defense</span>' : '') +
      (levelCelebration.mana > 0 && !state.player.story?.hidden_pages?.includes("magic") ? '<span>+' + levelCelebration.mana +
        ' Mana Capacity</span>' : '') + '</div>' +
      button("Continue", 'data-ui="dismiss-level"', "gold") +
      '</div></div>';
  }

  function chatReadKey(channel) {
    return "oathmere.read." + (state && state.actor_id || "hero") + "." + channel;
  }
  function readMarker(channel) {
    try {
      return Math.max(0, Number(localStorage.getItem(chatReadKey(channel))) || 0);
    } catch { return 0; }
  }
  function saveReadMarker(channel, id) {
    try {
      localStorage.setItem(chatReadKey(channel), String(Math.max(
        id, readMarker(channel))));
    } catch { /* Storage blocked: unread counts remain session-only. */ }
  }
  function initializeReadMarkers() {
    if (!multiMode || !state || !state.chat) return;
    for (const channel of state.chat.channels || []) {
      const key = chatReadKey(channel.key);
      try {
        if (localStorage.getItem(key) === null) {
          const newest = Math.max(0, ...(state.chat.messages || [])
            .filter(m => m.channel_key === channel.key).map(m => m.id));
          localStorage.setItem(key, String(newest));
        }
      } catch { /* Continue without durable read cursors. */ }
    }
  }
  function markChannelRead(channel) {
    if (!multiMode || !state || !state.chat || !channel ||
        document.visibilityState === "hidden") return;
    const newest = Math.max(0, ...(state.chat.messages || [])
      .filter(m => m.channel_key === channel).map(m => m.id));
    saveReadMarker(channel, newest);
  }
  function unreadCount() {
    if (!multiMode || !state || !state.chat) return 0;
    return (state.chat.messages || []).filter(message =>
      message.sender !== state.actor_id &&
      message.id > readMarker(message.channel_key)).length;
  }
  async function publishPresence() {
    if (!multiMode || !csrfToken || !state || !state.started) return;
    try {
      await request("/api/presence", {
        visible: document.visibilityState === "visible" &&
          Date.now() - lastUserActivity < 5 * 60 * 1000
      });
    } catch { /* The connection can be interrupted; the next ping retries. */ }
  }
  function startPresence() {
    if (!multiMode || presenceTimer) return;
    publishPresence();
    presenceTimer = setInterval(publishPresence, 25000);
  }
  function stopPresence() {
    if (presenceTimer) clearInterval(presenceTimer);
    presenceTimer = null;
  }
  document.addEventListener("visibilitychange", publishPresence);

  function stopLiveEvents() {
    if (liveEvents) {
      liveEvents.close();
      liveEvents = null;
    }
  }
  function startLiveEvents() {
    if (!multiMode || !state || !state.started ||
        typeof EventSource === "undefined" || liveEvents) return;
    const stream = new EventSource("/api/events?compact=1");
    liveEvents = stream;
    const receiveActivity = event => {
      if (stream !== liveEvents || !state || !state.started) return;
      const receivedAt = performance.now();
      let update;
      try { update = JSON.parse(event.data); } catch { return; }
      if (update.actor_id !== state.actor_id ||
          update.revision < (state.activity_revision || 0)) return;
      if (Object.hasOwn(update, "events_patch")) {
        try { update.events = applyProjectionPatch(state.events, update.events_patch); }
        catch {
          // The HTTP response may have advanced our Chronicle beyond the
          // stream's base. Recover authoritatively instead of dropping rows.
          void request("/api/state").then(latest => {
            if (state?.actor_id === latest.actor_id &&
                latest.activity_revision >= (state.activity_revision || 0)) {
              state = latest;
              render();
            }
          }).catch(() => {});
          return;
        }
      }
      const priorGroup = !pending && !combatPresentation && state.duel?.group_rounds ?
        {...state, player:{...state.player}, duel:state.duel} : null;
      state.activity_revision = update.revision;
      if ("chat" in update) state.chat = update.chat;
      if ("trades" in update) state.trades = update.trades;
      if (Array.isArray(update.employment_offers) && state.economy)
        state.economy.job_offers = update.employment_offers;
      if ("tavern" in update) state.tavern = update.tavern;
      const priorPendingRace=state.arena?.pending_race?.race_id;
      const priorArchery=JSON.stringify(state.arena?.archery_multiplayer||{});
      if ("arena" in update) state.arena = update.arena;
      if ("bounties" in update) state.bounties = update.bounties;
      if ("wilderness" in update) state.wilderness = update.wilderness;
      if ("minute" in update) state.minute = update.minute;
      if ("map_clock" in update) {
        state.map_clock = reconcileMapClock(state.map_clock, update.map_clock, receivedAt);
      }
      if (update.player_map_marker && state.world_map)
        Object.assign(state.world_map, update.player_map_marker);
      if (Array.isArray(update.caravans) && state.world_map) {
        state.world_map.caravans = update.caravans;
        caravanRefreshPending = true;
      }
      if (state.world_map && "caravan_escort" in update) {
        state.world_map.escort = update.caravan_escort;
        caravanRefreshPending = true;
      }
      if (state.world_map && "caravan_raid_order" in update) {
        state.world_map.raid = update.caravan_raid_order;
        if(state.world_map.raid){prewarmCombatPortrait(playerVisual(state));prewarmCombatPortrait({});}
        caravanRefreshPending = true;
      }
      if (state.world_map && "caravan_departures" in update) {
        state.world_map.departures = update.caravan_departures;
        caravanRefreshPending = true;
      }
      if ("next_world_tick_seconds" in update) {
        state.next_world_tick_seconds = update.next_world_tick_seconds;
        clockSyncedAt = Date.now();
      }
      if ("duel" in update) {
        if (update.duel?.caravan && !state.duel?.caravan) {
          tab = "duel";
          caravanRaidTarget = null;
          combatMarkup = null;
        }
        state.duel = update.duel;
      }
      if ("last_duel" in update) state.last_duel = update.last_duel;
      if ("course_active" in update && state.training_hall) {
        const priorCourse = state.training_hall.active;
        const nextCourse = update.course_active;
        // The stream omits completed/available flags for every school.
        // Re-read authoritative enrollment options when a course completes.
        if (activeCourseEnded(priorCourse, nextCourse))
          universityNeedsRefresh = true;
        state.training_hall.active = nextCourse;
      }
      if (Array.isArray(update.users)) state.users = update.users;
      if (Array.isArray(update.presence_updates) && Array.isArray(state.users)) {
        const presenceById = new Map(update.presence_updates.map(item =>
          [item.id, item.presence]));
        state.users = state.users.map(user => presenceById.has(user.id) ?
          { ...user, presence: presenceById.get(user.id) } : user);
      }
      if (Array.isArray(update.events)) state.events = update.events;
      if (Array.isArray(update.caravan_notices)) {
        state.caravan_notices = update.caravan_notices;
        caravanRefreshPending = true;
      }
      if ("story" in update) state.player.story = update.story;
      if (update.player_status) {
        const wasTraveling = Boolean(state.player.destination);
        Object.assign(state.player, update.player_status);
        if (travelJustArrived(wasTraveling, state.player.destination))
          mapTravelSettlePending = true;
        if (!wasTraveling && state.world_map?.escort?.phase === "escorting" && state.player.destination) {
          mapTravelSettlePending = true;
          if (tab === "caravan-contracts") { tab = "world"; render(); }
        }
      }
      if (chatOpen) markChannelRead(chatChannelKey);
      if (priorGroup && groupCombatFrames(priorGroup, state).length) {
        void playGroupCombat(priorGroup, state).finally(() => {
          combatPresentation = null;
          render();
        });
      }
      observeRaceCompletion();
      if (!pending && ((priorPendingRace !== state.arena?.pending_race?.race_id && ["track","stables"].includes(tab)) ||
          (tab==="track" && arenaSection==="archery" && archerySection==="multiplayer" && priorArchery!==JSON.stringify(state.arena?.archery_multiplayer||{})))) render();
      refreshLiveSurfaces();
      refreshJourneyProgress();
      refreshCaravanMap();
      refreshMapMotion();
    };
    stream.addEventListener("activity", receiveActivity);
    stream.addEventListener("activity-delta", receiveActivity);
    stream.addEventListener("error", () => {
      // A dropped stream may be a brief SSE failure rather than a server
      // outage. Verify the health endpoint before blocking the client.
      if (stream === liveEvents) checkServerConnection();
    });
    // EventSource reconnects automatically and sends the session cookie.
    // This stream intentionally has no client-controlled actor identifier.
  }
  function refreshActivityStrip(strip) {
    // Preserve unchanged chip nodes across every SSE update. Replacing
    // innerHTML even with identical markup dismisses hovered CSS tooltips.
    const fragment = document.createElement("div");
    fragment.innerHTML = activityIcons();
    const desired = Array.from(fragment.children);
    const wanted = new Set(desired.map(node => node.dataset.activityKey));
    for (const old of Array.from(strip.children)) {
      if (!wanted.has(old.dataset.activityKey)) old.remove();
    }
    const existing = new Map(Array.from(strip.children).map(node =>
      [node.dataset.activityKey, node]));
    desired.forEach((fresh, index) => {
      const key = fresh.dataset.activityKey;
      let old = existing.get(key);
      if (!old || old.tagName !== fresh.tagName) {
        if (old) old.remove();
        strip.insertBefore(fresh, strip.children[index] || null);
        existing.set(key, fresh);
        return;
      }
      if (strip.children[index] !== old)
        strip.insertBefore(old, strip.children[index] || null);
      for (const attr of Array.from(old.attributes)) {
        if (!fresh.hasAttribute(attr.name)) old.removeAttribute(attr.name);
      }
      for (const attr of Array.from(fresh.attributes)) {
        if (old.getAttribute(attr.name) !== attr.value)
          old.setAttribute(attr.name, attr.value);
      }
      const oldIcon = old.querySelector("span");
      const freshIcon = fresh.querySelector("span");
      if (oldIcon && freshIcon && oldIcon.innerHTML !== freshIcon.innerHTML)
        oldIcon.innerHTML = freshIcon.innerHTML;
      const readout = old.querySelector("strong");
      const nextReadout = fresh.querySelector("strong");
      if (readout && nextReadout && readout.textContent !== nextReadout.textContent)
        readout.textContent = nextReadout.textContent;
    });
  }
  function refreshPeopleSearch() {
    // Only refresh the result/suggestion containers. The input DOM stays in
    // place, so characters appear as you type without losing keyboard focus.
    const results = document.querySelector(".search-matches");
    const suggestions = document.getElementById("people-suggestions");
    if (!results && !suggestions) return;
    const temp = document.createElement("div");
    temp.innerHTML = renderPeople();
    const nextResults = temp.querySelector(".search-matches");
    const nextSuggestions = temp.querySelector("#people-suggestions");
    if (results && nextResults && results.innerHTML !== nextResults.innerHTML)
      results.innerHTML = nextResults.innerHTML;
    if (suggestions && nextSuggestions) {
      if (suggestions.innerHTML !== nextSuggestions.innerHTML)
        suggestions.innerHTML = nextSuggestions.innerHTML;
      suggestions.hidden = nextSuggestions.hidden;
    }
  }
  function refreshPlayerMarkerStatus() {
    const marker = root.querySelector(".survey-player");
    if (!marker || !state?.player) return;
    const incapacitated = state.player.hp <= 0 || state.player.defeated_until > state.minute;
    marker.classList.toggle("incapacitated", incapacitated);
    const title = marker.querySelector("title");
    if (title) title.textContent = incapacitated ? "Incapacitated" : "Your current position";
  }
  async function updateCombatTimer() {
    const active = (combatPresentation || state)?.duel;
    const deadline = active?.deadline_at;
    if (!Number.isFinite(deadline)) return;
    const now = Date.now();
    const label = root.querySelector("[data-combat-deadline]");
    if (label) {
      label.textContent = combatTimeRemaining(deadline, now);
      label.dataset.expired = String(now >= deadline);
    }
    if (now < deadline || pending || combatExpiryRefresh || now < combatExpiryRetryAt || !state?.started) return;
    combatExpiryRefresh = true;
    combatExpiryRetryAt = now + 1000;
    try {
      const latest = await request("/api/state");
      if (state?.started && latest?.started && latest.actor_id === state.actor_id &&
          (latest.activity_revision || 0) >= (state.activity_revision || 0)) {
        state = latest;
        render();
      }
    } catch { /* The next tick retries once the connection returns. */ }
    finally { combatExpiryRefresh = false; }
  }
  function refreshGauntletDecision() {
    const slot = root.querySelector(".gauntlet-decision-slot");
    if (!slot) return;
    const markup = !offline && !authNeeded && !pending && !combatPresentation && !levelCelebration ?
      gauntletDecisionMarkup(state, {esc, money, button, disabled}) : "";
    if (slot._decisionMarkup !== markup) {
      slot.innerHTML = markup;
      slot._decisionMarkup = markup;
    }
    const g = state?.arena?.gauntlet;
    // A checkpoint can auto-bank while a player has the Arena page open.
    if (!pending && !state?.duel && tab === "track" && arenaSection === "gauntlet" && g &&
        root.querySelector("[data-gauntlet-active]") && !g.active) {
      const content = root.querySelector("#main-content");
      if (content) content.innerHTML = renderTrack();
    }
    const entry = root.querySelector("[data-gauntlet-entry]");
    if (entry && g) {
      entry.disabled = isBusy() || !g.available || g.cooldown_remaining > 0;
      const reset = root.querySelector("[data-gauntlet-reset]");
      if (reset) {
        reset.hidden = !g.cooldown_remaining;
        reset.textContent = g.cooldown_remaining ? "Next Gauntlet in " + dur(g.cooldown_remaining) + " (midnight)" : "";
      }
    }
  }
  function refreshLiveSurfaces() {
    if (!state || !state.started) return;
    const [available, active] = questCounts();
    for (const [selector, count, label] of [
      ["[data-quest-count]", available, "available quests"],
      ["[data-quest-active-count]", active, "quests in progress"],
    ]) for (const badge of root.querySelectorAll(selector)) {
      badge.hidden = !count;
      if (badge.textContent !== String(count)) {
        badge.textContent = count;
        badge.setAttribute("aria-label", count + " " + label);
        badge.title = count + " " + label;
      }
    }
    const prompt = root.querySelector("[data-tutorial-prompt]");
    if (prompt) questMarkup.update(prompt, tutorialPagePrompt(tab));
    observeDefensiveHits();
    observeRaceCompletion();
    refreshCaravanNotices();
    refreshCombatOutcome();
    refreshGauntletDecision();
    if (tab === "track" && arenaSection === "racing" && state.arena) {
      const a=state.arena;
      for (const race of root.querySelectorAll('[data-ui="horse-race"]'))
        race.disabled=Boolean(isBusy()||a.gauntlet.active||a.pending_race||a.archery_multiplayer?.match);
      refreshRacePlayback();
    }
    refreshCityArrival();
    const strip = document.querySelector(".activity-strip");
    if (strip) refreshActivityStrip(strip);
    // Pushed clock ticks also change the health, stamina and mana values.
    const p = (combatPresentation || state).player;
    refreshPlayerMarkerStatus();
    const toolbar = root.querySelector(".map-journey-slot");
    const incapacitated = String(state.player.hp <= 0 || state.player.defeated_until != null);
    if (toolbar && toolbar.dataset.incapacitated !== incapacitated) {
      toolbar.dataset.incapacitated = incapacitated;
      toolbar.innerHTML = renderJourneyControls();
    }
    if (tab === "caravan-contracts" && !pending && !root.querySelector("[data-city-caravan-contracts] :active")) {
      const content = root.querySelector("[data-city-caravan-contracts]");
      if (content) {
        const frame = document.createElement("div");
        frame.innerHTML = renderCaravanContracts();
        const next = frame.querySelector("[data-city-caravan-contracts]");
        if (next && next.innerHTML !== content.innerHTML) content.innerHTML = next.innerHTML;
      }
    }
    if (!pending) {
      for (const [selector, draw] of [
        ["[data-bounty-board]", renderBounties],
        ["[data-active-bounty]", renderActiveBounty],
        ['[data-location-service="gathering"]', renderGathering],
        ['[data-location-service="investigation"]', renderInvestigation],
      ]) {
        const current = root.querySelector(selector);
        if (!current || current.querySelector(":active")) continue;
        const frame = document.createElement("div");
        frame.innerHTML = draw();
        const next = frame.querySelector(selector);
        if (next) questMarkup.update(current, next.innerHTML);
      }
    }
    if (tab === "cityhall" && !pending) {
      const current = root.querySelector("[data-story-journal]");
      if (current && !current.querySelector(":active")) {
        const frame = document.createElement("div");
        frame.innerHTML = renderCityHall();
        const fresh = frame.querySelector("[data-story-journal]");
        if (fresh) {
          storyJournalExpansion.remember(current);
          if (questMarkup.update(current, fresh.innerHTML)) storyJournalExpansion.restore(current);
        }
      }
    }
    if (tab === "tavern" && !pending) refreshTavern(root);
    if (tab === "home" && !pending) {
      const frame = document.createElement("div");
      frame.innerHTML = renderHome();
      for (const selector of ["[data-property-rest]", "[data-property-rest-banner]"]) {
        const old = root.querySelector(selector), fresh = frame.querySelector(selector);
        if (old && fresh && !old.querySelector(":active") && old.innerHTML !== fresh.innerHTML)
          old.innerHTML = fresh.innerHTML;
      }
    }
    if (tab === "magic" && !pending) {
      // A clock push may restore enough stamina to practice without a page
      // refresh. Update controls in place, keeping the open school and scene.
      for (const control of root.querySelectorAll('button[data-ui="practice"]')) {
        const node = state.magic_nodes?.find(n => n.node_id === control.dataset.node);
        control.disabled = !node?.can_practice || isBusy() ||
          Boolean(state.world_map?.in_wilderness) || state.player.stamina < node.practice_stamina_cost;
      }
    }
    if (tab === "training-yard") {
      const rested = root.querySelector("[data-training-rest]");
      if (rested) {
        const r = state.player.rested;
        rested.hidden = !r?.bonus_pct;
        if (r?.bonus_pct) rested.textContent = r.status + " · +" + r.bonus_pct + "% training for " + r.effort_remaining + " more sets.";
      }
      for (const form of root.querySelectorAll("[data-combat-training]")) {
        const select = form.elements.stamina;
        const available = Math.floor(state.player.stamina / 5) * 5;
        if (Number(select.dataset.available) !== available) {
          select.innerHTML = trainingOptions(state.player.stamina, Number(select.value));
          select.dataset.available = available;
        }
        select.disabled = form.querySelector("button").disabled = isBusy() || available < 5 || !state.player.combat_training_location;
      }
    }
    for (const [kind, label, value, maximum, next] of [
      ["health", "Life", p.hp, p.max_hp, p.health_next_sim_seconds],
      ["stamina", "Stamina", p.stamina, p.max_stamina, p.stamina_next_sim_seconds],
      ["mana", "Mana", p.mana, p.max_mana, p.mana_next_sim_seconds],
    ]) {
      refreshVital(document.querySelector(".vital-" + kind),
                   label, value, maximum, kind, next);
    }
    // Re-anchor the University page to the same server clock as its badge
    // without replacing the opened school details or its progress meter.
    if (tab === "training") {
      const timer = document.querySelector(".university-countdown");
      const current = state.training_hall && state.training_hall.active;
      if (timer && current) {
        const simSeconds = current.remaining_minutes * 60;
        const end = timerEndMs(simSeconds);
        timer.dataset.timerEnd = String(end);
        timer.dataset.timerFixed = end ? "" : String(Math.ceil(timerSeconds(simSeconds)));
      }
    }
    const dock = document.querySelector(".chat-dock");
    if (dock) {
      const fragment = document.createElement("div");
      fragment.innerHTML = chatDock();
      const fresh = fragment.querySelector(".chat-dock");
      if (fresh) {
        const oldToggle = dock.querySelector(".chat-toggle");
        const newToggle = fresh.querySelector(".chat-toggle");
        if (oldToggle && newToggle) oldToggle.innerHTML = newToggle.innerHTML;
        if (chatOpen) {
          for (const selector of [".chat-channels", ".chat-history"]) {
            const old = dock.querySelector(selector);
            const next = fresh.querySelector(selector);
            if (!old || !next || old.innerHTML === next.innerHTML) continue;
            const atBottom = old.scrollHeight - old.scrollTop - old.clientHeight < 32;
            old.innerHTML = next.innerHTML;
            if (selector === ".chat-history" && atBottom) old.scrollTop = old.scrollHeight;
          }
        }
      }
    }
    if (tab === "duel" || (state.duel && state.duel.role === "attacker")) {
      const content = document.getElementById("main-content");
      if (content) {
        const markup = renderDuel();
        if (combatMarkup !== markup) {
          replaceCharacterMarkup(content, markup);
          combatMarkup = markup;
        }
        updateCombatTimer();
      }
    }
    if (tab === "people") {
      refreshPeopleSearch();
    } else if (tab === "profile") {
      const content = document.getElementById("main-content");
      if (content && !pending) refreshProfile(content);
    } else if (tab === "chronicle") {
      refreshChronicleList();
    }
    if (tab === "letters") {
      const content = document.getElementById("main-content");
      if (content) content.innerHTML = renderLetters();
    }
    if (tab === "trade") {
      const current = document.getElementById("trade-offers-list");
      if (current) {
        const frame = document.createElement("div");
        frame.innerHTML = renderTrade();
        const next = frame.querySelector("#trade-offers-list");
        if (next && current.innerHTML !== next.innerHTML)
          current.innerHTML = next.innerHTML;
      }
    }
    const header = document.querySelector(".statbar");
    if (header) {
      refreshVital(header.querySelector(".vital-health"), "Life",
                   (combatPresentation || state).player.hp, (combatPresentation || state).player.max_hp, "health",
                   state.player.health_next_sim_seconds);
      refreshVital(header.querySelector(".vital-stamina"), "Stamina",
                   state.player.stamina, state.player.max_stamina, "stamina",
                   state.player.stamina_next_sim_seconds);
      refreshVital(header.querySelector(".vital-mana"), "Mana",
                   state.player.mana, state.player.max_mana, "mana",
                   state.player.mana_next_sim_seconds);
      const moneyLabel = header.querySelector(".gold-total strong");
      if (moneyLabel) moneyLabel.textContent = money(state.player.gold);
    }
    // Highlight newly rendered controls after their availability has updated.
    refreshQuestGuides();
  }

  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible" && chatOpen) {
      markChannelRead(chatChannelKey);
      refreshLiveSurfaces();
    }
  });

  function chatDock() {
    if (!state || !state.started) return "";
    const chat = state.chat || { channels: [], messages: [] };
    const available = chat.channels.slice();
    if (multiMode && chatDirectTarget &&
        !available.some(x => x.key === "direct:" + chatDirectTarget)) {
      const user = (state.users || []).find(x => x.id === chatDirectTarget);
      if (user && user.kind === "human") {
        available.push({ key: "direct:" + chatDirectTarget, kind: "direct",
                         target: chatDirectTarget, label: user.name });
      }
    }
    const selected = available.find(x => x.key === chatChannelKey) ||
      available[0] || { key: "global", kind: "global", target: "", label: "Global" };
    const posts = (chat.messages || []).filter(x => x.channel_key === selected.key);
    const channels = available.map(channel =>
      button(channel.label, 'data-ui="chat-channel" data-key="' + esc(channel.key) +
        '" aria-pressed="' + (selected.key === channel.key) + '"',
        selected.key === channel.key ? "secondary" : "ghost")).join('');
    return '<aside class="chat-dock ' + (chatOpen ? "is-open" : "") +
      '" aria-label="Chat">' +
      '<div class="chat-dock-actions"><button type="button" class="chat-game-refresh" ' +
      'data-ui="page-back" title="Back to previous page" aria-label="Back to previous page"' +
      disabled(!pageHistory.length || combatNavigationLocked()) + '>‹</button>' +
      '<button type="button" class="chat-toggle" data-ui="chat-toggle" ' +
      'aria-expanded="' + chatOpen + '">' +
      '<span aria-hidden="true">✉</span> Chat ' +
      (unreadCount() ? '<span class="chat-unread" aria-label="' +
        unreadCount() + ' unread chat messages">' + Math.min(99, unreadCount()) +
        (unreadCount() > 99 ? '+' : '') + '</span>' : '') +
      (chatOpen ? '⌄' : '⌃') + '</button>' +
      '<button class="chat-game-refresh" type="button" data-ui="refresh-game" ' +
      'title="Refresh the entire game state" aria-label="Refresh game state">' +
      '↻</button></div>' +
      (chatOpen ? '<div class="chat-content">' +
        '<div class="chat-channels">' + channels + '</div>' +
        '<p class="chat-preview-notice">' + (multiMode ?
          'Live local chat · Unread messages appear beside the Chat tab.' :
          'Local preview: only one human account is connected. ' +
          'Live player-to-player chat requires separate authenticated accounts.') +
        '</p>' +
        '<div class="chat-history" aria-live="polite">' +
        (posts.length ? posts.map(post =>
          '<div class="chat-post"><strong>' +
          esc(post.sender_name ||
              (post.sender === (state.actor_id || "hero") ? state.name : post.sender)) +
          '</strong><p>' + esc(post.body) +
          '</p></div>').join('') :
          '<p class="small">No messages in this channel yet.</p>') +
        '</div>' +
        '<form id="chatComposeForm" class="chat-compose">' +
        '<label class="sr-only" for="chat-text">Chat message</label>' +
        '<input id="chat-text" class="field" maxlength="400" ' +
        'placeholder="Write a message" autocomplete="off" value="' +
        esc(chatDraft) + '"' + disabled(pending) + '>' +
        '<button type="submit" class="button secondary" ' +
        (pending || !chatDraft.trim() ? 'disabled' : '') + '>Send</button>' +
        '</form></div>' : '') +
      '</aside>';
  }

  function gameConfirmation() {
    const choice = confirmationIntent;
    if (!choice) return "";
    return '<div class="travel-confirm-overlay" role="presentation">' +
      '<section class="travel-confirm-card" role="dialog" aria-modal="true" ' +
      'aria-labelledby="game-confirm-title"' + (choice.description ? ' aria-describedby="game-confirm-description"' : '') + '>' +
      '<h2 id="game-confirm-title">' + esc(choice.title) + '</h2>' +
      (choice.description ? '<p id="game-confirm-description">' + esc(choice.description) + '</p>' : '') +
      '<div class="travel-confirm-actions">' +
      (choice.acknowledgeOnly ? "" : button("Cancel", 'data-ui="game-confirm-cancel"', "secondary")) +
      button(choice.button, 'data-ui="game-confirm-accept"', "gold") +
      '</div></section></div>';
  }
  function guildLeaveConfirmation() {
    const own = state && state.guilds && state.guilds.my_guild;
    if (!guildLeaveIntent || !own) return "";
    const lastMember = Object.keys(own.members).length === 1;
    return '<div class="travel-confirm-overlay" role="presentation">' +
      '<section class="travel-confirm-card" role="dialog" aria-modal="true" ' +
      'aria-labelledby="guild-leave-title" aria-describedby="guild-leave-description">' +
      '<h2 id="guild-leave-title">' +
      (lastMember ? 'Dissolve ' + esc(own.name) + '?' : 'Leave ' + esc(own.name) + '?') +
      '</h2><p id="guild-leave-description">' +
      (lastMember ? 'You are the last member. Leaving will permanently dissolve ' +
        'the guild and all its accumulated progress. Are you sure?' :
        'Are you sure you want to leave this guild?') +
      '</p><div class="travel-confirm-actions">' +
      button("Cancel", 'data-ui="guild-leave-cancel"', "secondary") +
      button(lastMember ? "Dissolve guild" : "Leave guild",
        'data-ui="guild-leave-confirm"', "gold") +
      '</div></section></div>';
  }
  let lastMapHex = null;
  let immersiveHeaderObserver = null;
  function observeImmersiveHeader() {
    if (immersiveHeaderObserver) {
      immersiveHeaderObserver.disconnect();
      immersiveHeaderObserver = null;
    }
    const header = root.querySelector(".topbar");
    if (!header) return;
    const measure = () => document.documentElement.style.setProperty(
      "--immersive-header-height", Math.ceil(header.getBoundingClientRect().height) + "px");
    measure();
    if (typeof ResizeObserver !== "undefined") {
      immersiveHeaderObserver = new ResizeObserver(measure);
      immersiveHeaderObserver.observe(header);
    }
  }
  registerCharacterElement();
  function render() {
    if(tab!=="track"||arenaSection!=="racing"||raceSection!=="race") finishedRaceView=null;
    observeRaceCompletion();
    if (tab === "city" && !isAtCity(state) && !mappedLocation(state)) tab = "world";
    if (state?.player?.story?.hidden_pages?.includes(tab)) tab = "cityhall";
    if (!state?.duel) combatProfileId = null;
    if (["gathering","investigation"].includes(tab) && !wildernessServiceLinks(state).some(link => link.id === tab)) tab = "world";
    // Appearance saves update only the preview and existing controls. Avoid
    // detaching native dropdowns (which loses focus and flashes the layout).
    if (!offline && !authNeeded && state && state.started &&
        state.player.lineage_selected && onboardingAppearancePending()) {
      const current = root.querySelector(".onboarding-appearance");
      if (current && refreshOnboardingAppearance(current, playerVisual(state),
          state.actor_id || "hero", Boolean(pending || queuedOnboardingAppearance))) return;
    }
    observeDefensiveHits();
    if(state?.world_map?.raid){prewarmCombatPortrait(playerVisual(state));prewarmCombatPortrait({});}
    const priorCharacter = [...root.querySelectorAll("oathmere-character")];
    // Preserve native <details> expansion before a full shell replacement.
    rememberChronicleExpansion(root);
    storyJournalExpansion.remember(root);
    const previous = root.querySelector(".terrain-map-scroll");
    const oldScroll = previous ? [previous.scrollLeft, previous.scrollTop] : null;
    if (!authNeeded || offline) priorAuthMarkup = null;
    if (offline) root.innerHTML = offlinePage();
    else if (authNeeded) { const markup=authPage(); if (markup===priorAuthMarkup && root.querySelector(".auth-entry")) return; priorAuthMarkup=markup; root.innerHTML=markup; }
    else if (state && !state.started) root.innerHTML = newCharacterPage();
    else if (state && state.started && !state.player.lineage_selected)
      root.innerHTML = lineagePromptPage();
    else if (state && state.started && state.player.combat_allocated === false)
      root.innerHTML = combatAllocationPage();
    else if (state && state.started && onboardingAppearancePending())
      root.innerHTML = onboardingAppearancePage();
    else if (state && state.started && pendingIntroduction())
      root.innerHTML = introductionPage();
    else if (state && state.started) root.innerHTML = shell() +
      chatDock() + levelUpOverlay() +
      guildLeaveConfirmation() + gameConfirmation() + openingQuestOverlay() + (tutorialNight ? '<div class="quest-night-fade" aria-hidden="true"></div>' : "") + '<div class="gauntlet-decision-slot"></div>';
    else root.innerHTML = '<main class="startup"><div class="loader-ring"></div>' +
      '<p>Opening the city gates…</p></main>';
    // Seed the live refresh cache before guide classes decorate the DOM.
    // The first clock/presence update must not remount identical quest panels.
    const prompt = root.querySelector("[data-tutorial-prompt]");
    if (prompt) questMarkup.remember(prompt, tutorialPagePrompt(tab));
    for (const surface of root.querySelectorAll(
      '[data-story-journal], [data-location-service], [data-bounty-board], [data-active-bounty]')) {
      questMarkup.remember(surface);
    }
    storyJournalExpansion.restore(root);
    refreshQuestGuides();
    restoreCharacterElement(root, priorCharacter);
    combatMarkup = null;
    observeImmersiveHeader();
    if (defensivePlayback.current) {
      const vital = root.querySelector(".vital-health");
      paintDefensiveHit(vital);
      // A page rerender during a hit resumes its pulse instead of starting
      // another one for the same recorded strike.
      const elapsed = performance.now() - defensiveHitStartedAt;
      if (vital && elapsed < 380) {
        vital.style.animationDelay = "-" + Math.max(0, elapsed) + "ms";
        vital.classList.add("defensive-impact");
      }
    }
    refreshCaravanNotices();
    refreshCombatOutcome();
    refreshGauntletDecision();
    refreshCityArrival();
    updateCombatTimer();
    const map = root.querySelector(".terrain-map-scroll");
    if (map && state && state.world_map) {
      refreshMapMotion();
      const hex = state.world_map.position.join(",");
      if (!oldScroll) mapFollowPlayer = true;
      if (!oldScroll || (mapFollowPlayer && hex !== lastMapHex) || forceMapCenter) {
        forceMapCenter = false;
        const marker = map.querySelector(".survey-player");
        if (marker) {
          const frame = map.getBoundingClientRect();
          const point = marker.getBoundingClientRect();
          map.scrollLeft += point.left + point.width / 2 - frame.left - frame.width / 2;
          map.scrollTop += point.top + point.height / 2 - frame.top - frame.height / 2;
        }
      } else if (oldScroll) {
        map.scrollLeft = oldScroll[0];
        map.scrollTop = oldScroll[1];
      }
      lastMapHex = hex;
    }
  }

  // Trackpad pinch maps to ctrl+wheel. Ordinary two-finger wheel scroll
  // keeps its normal behavior; only intercept zoom over the map itself.
  root.addEventListener("wheel", event => {
    const map = event.target.closest?.(".terrain-map-scroll");
    if (!map || !event.ctrlKey || !event.cancelable) return;
    const svg = map.querySelector(".terrain-atlas-svg");
    if (!svg) return;
    event.preventDefault();
    if (!event.deltaY) return;
    const next = pinchMapZoom(mapZoom, event.deltaY, event.deltaMode, map.clientHeight);
    if (next === mapZoom) return;
    const before = svg.getBoundingClientRect();
    const oldLeft = map.scrollLeft, oldTop = map.scrollTop;
    const dimensions = svg.viewBox.baseVal;
    mapZoom = next;
    // Update only the SVG dimensions; no full render or network request.
    svg.setAttribute("width", Math.round(dimensions.width * next));
    svg.setAttribute("height", Math.round(dimensions.height * next));
    const after = svg.getBoundingClientRect();
    map.scrollLeft = zoomAnchorScroll(oldLeft, event.clientX - before.left, before.width, after.width);
    map.scrollTop = zoomAnchorScroll(oldTop, event.clientY - before.top, before.height, after.height);
    const toolbar = map.closest(".terrain-atlas")?.querySelector(".terrain-map-toolbar");
    if (toolbar) {
      toolbar.querySelector("[data-map-zoom]").textContent = Math.round(next * 100) + "%";
      toolbar.querySelector('[data-ui="map-zoom-out"]').disabled = next <= 1;
      toolbar.querySelector('[data-ui="map-zoom-in"]').disabled = next >= 4;
    }
  }, {passive: false});

  // Override the browser's awkward "part following @" error without
  // losing its native validation UI or clearing the form.
  root.addEventListener("invalid", event => {
    const field = event.target;
    if (["registerUsername", "forgotUsername"].includes(field.id) && field.validity.typeMismatch)
      field.setCustomValidity("Please enter a properly formatted email address to continue");
  }, true);
  root.addEventListener("input", event => {
    if (["registerUsername", "forgotUsername"].includes(event.target.id))
      event.target.setCustomValidity("");
    const form = event.target.closest("#combatAllocationForm");
    if (form) {
      const values = combatAttributes.map(([key]) => Number(form.elements[key].value));
      const total = values.reduce((a,b) => a+b,0);
      form.querySelector(".allocation-total").textContent = total + " / 100 allocated";
      form.querySelector("button").disabled = total !== 100 || values.some(v => !Number.isInteger(v) || v < 1);
    }
  });
  root.addEventListener("submit", async event => {
    if (event.target.id === "characterAppearanceForm") {
      event.preventDefault();
    } else if (event.target.id === "newGameForm") {
      event.preventDefault();
      const name = document.getElementById("heroName").value.trim();
      const lineage = new FormData(event.target).get("lineage");
      if (name && lineage) await send("/api/new", { name, lineage }, "Welcome to Oathmere!");
    } else if (event.target.id === "lineageChoiceForm") {
      event.preventDefault();
      const lineage = new FormData(event.target).get("lineage");
      if (lineage) await action("choose_lineage", { lineage }, null);
    } else if (event.target.id === "combatAllocationForm") {
      event.preventDefault();
      const stats = Object.fromEntries(combatAttributes.map(([key]) => [key, Number(event.target.elements[key].value)]));
      await action("allocate_combat_stats", {stats}, null);
    } else if (event.target.matches("[data-combat-training]")) {
      event.preventDefault();
      const attribute = event.target.dataset.combatTraining;
      const stamina = Number(event.target.elements.stamina.value);
      if (stamina >= 5) await action("train_combat", {attribute, stamina}, trainingFeedback);
    } else if (event.target.id === "accessForm") {
      event.preventDefault();
      token = document.getElementById("access").value.trim();
      sessionStorage.setItem("medieval-world-token", token);
      await load();
    } else if (event.target.id === "forgotPasswordForm") {
      event.preventDefault();
      await emailSubmit("/api/auth/forgot", {username: document.getElementById("forgotUsername").value.trim()},
        "If this address belongs to a verified account, a recovery link will arrive shortly.");
    } else if (event.target.id === "emailLinkForm") {
      event.preventDefault();
      await emailSubmit("/api/auth/reset",
        {token:emailLink.token, password:document.getElementById("resetPassword").value},
        "Password updated. Sign in with your new password.");
    } else if (event.target.id === "accountLoginForm") {
      event.preventDefault();
      const username = document.getElementById("loginUsername").value.trim();
      const activation = firstLoginProof && username.toLowerCase() === firstLoginProof.username
        ? firstLoginProof.activation : null;
      await accountSubmit("/api/auth/login", {
        username,
        password: document.getElementById("loginPassword").value,
        ...(activation ? {activation} : {})
      });
    } else if (event.target.id === "accountRegisterForm") {
      event.preventDefault();
      await accountSubmit("/api/auth/register", {
        username: document.getElementById("registerUsername").value.trim(),
        display_name: document.getElementById("registerCharacter").value.trim(),
        password: document.getElementById("registerPassword").value,
        ...(inviteRequired ? {
          invite: document.getElementById("registerInvite").value.trim()
        } : {})
      });
    } else if (event.target.id === "tradeOfferForm") {
      event.preventDefault();
      const field = id => document.getElementById(id).value;
      const integer = id => Number(field(id));
      const offerGold = integer("trade-offer-gold");
      const requestGold = integer("trade-request-gold");
      const offerQuantity = integer("trade-offer-quantity");
      const requestQuantity = integer("trade-request-quantity");
      const requestedGear = integer("trade-request-gear");
      if (![offerGold, requestGold, offerQuantity, requestQuantity, requestedGear]
          .every(n => Number.isSafeInteger(n) && n >= 0)) {
        notify("Trade quantities must be nonnegative whole numbers", true);
        return;
      }
      const offerItem = field("trade-offer-item");
      const requestItem = field("trade-request-item");
      if ((offerItem && !offerQuantity) || (!offerItem && offerQuantity) ||
          (requestItem && !requestQuantity) || (!requestItem && requestQuantity)) {
        notify("Choose an item and a quantity together", true);
        return;
      }
      const offerGear = field("trade-offer-gear");
      const offer = {
        gold: offerGold,
        items: offerItem ? [{ item: offerItem, quantity: offerQuantity }] : [],
        gear_ids: offerGear ? [Number(offerGear)] : []
      };
      const request = {
        gold: requestGold,
        items: requestItem ? [{ item: requestItem, quantity: requestQuantity }] : [],
        gear_ids: requestedGear ? [requestedGear] : []
      };
      if (!offer.gold && !offer.items.length && !offer.gear_ids.length &&
          !request.gold && !request.items.length && !request.gear_ids.length) {
        notify("A trade cannot be empty", true);
        return;
      }
      await action("propose_trade", {
        recipient_id: field("trade-recipient"), offer, request
      }, "Offer sent and your assets placed in escrow");
    } else if (event.target.id === "chatComposeForm") {
      event.preventDefault();
      let channel = (state.chat.channels || []).find(x => x.key === chatChannelKey);
      if (!channel && multiMode && chatDirectTarget &&
          chatChannelKey === "direct:" + chatDirectTarget) {
        const recipient = (state.users || []).find(person =>
          person.id === chatDirectTarget && person.kind === "human" &&
          person.id !== state.actor_id);
        if (recipient) channel = { kind: "direct", target: recipient.id };
      }
      // Never silently fall back to Global when a private channel is missing:
      // a message addressed to a person must not be broadcast accidentally.
      if (!channel && chatChannelKey === "global") {
        channel = (state.chat.channels || []).find(x => x.kind === "global");
      }
      if (channel && chatDraft.trim() && !pending) {
        await action("send_chat", {
          kind: channel.kind, target: channel.target, message: chatDraft.trim()
        }, "Message posted to local chat");
      }
    }
  });

  // Native details state is independent of server push cadence. Remember
  // expanded encounters across Chronicle refreshes and full-page renders.
  root.addEventListener("toggle", event => {
    const details = event.target;
    if (!details.matches || !details.matches("details[data-encounter-id]") ||
        !root.contains(details)) return;
    const key = details.dataset.encounterId;
    if (details.open) chronicleOpenEncounters.add(key);
    else chronicleOpenEncounters.delete(key);
    if (chronicleOpenEncounters.size > 100)
      chronicleOpenEncounters.delete(chronicleOpenEncounters.values().next().value);
  }, true);

  root.addEventListener("input", event => {
    if (event.target.id === "guild-name") {
      event.target.setCustomValidity("");
      return;
    }
    if (event.target.id === "people-query") {
      peopleQuery = event.target.value;
      refreshPeopleSearch();
      return;
    }
    if (event.target.id === "chronicle-query") {
      chronicleQuery = event.target.value;
      chronicleVisibleCount = 50;
      refreshChronicleList();
      return;
    }
    if (event.target.id === "chat-text") {
      chatDraft = event.target.value;
      const submit = event.target.closest("form").querySelector('button[type="submit"]');
      if (submit) submit.disabled = !chatDraft.trim() || pending;
    }
  });

  root.addEventListener("change", event => {
    const appearance = event.target.closest("#characterAppearanceForm");
    if (appearance && event.target.matches("select")) {
      const values = Object.fromEntries(new FormData(appearance));
      if (appearance.closest(".onboarding-appearance")) {
        void saveOnboardingAppearance(values);
      } else if (!pending) action("change_appearance", {appearance: values}, null);
      return;
    }
    if (event.target.id === "caravan-raid-target") {
      caravanRaidTarget = event.target.value;
      combatMarkup = renderDuel();
      const content = document.getElementById("main-content");
      if (content) replaceCharacterMarkup(content, combatMarkup);
      return;
    }
    if (event.target.id === "chronicle-category") {
      chronicleCategory = event.target.value;
      chronicleVisibleCount = 50;
      refreshChronicleList();
      return;
    }
    const path = event.target.getAttribute("data-attune");
    if (!path) return;
    if (event.target.checked) selectedAttunements.add(path);
    else selectedAttunements.delete(path);
  });

  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && confirmationIntent) {
      event.preventDefault();
      if (!confirmationIntent.acknowledgeOnly) { confirmationIntent = null; render(); }
      return;
    }
    if (event.key === "Escape" && (travelIntent || hexIntent)) {
      event.preventDefault();
      travelIntent = null;
      hexIntent = null;
      render();
    }
  });

  root.addEventListener("input", event => {
    if (event.target.id !== "occupation-company-search") return;
    const term = event.target.value.trim().toLowerCase();
    for (const row of root.querySelectorAll("[data-company-search]")) {
      row.hidden = !row.dataset.companySearch.includes(term);
    }
  });
  root.addEventListener("click", event => {
    if (event.target.closest(".account-register > summary")) {
      event.preventDefault();
      rememberAuthFields();
      authMode = authMode === "register" ? "login" : "register";
      render();
      return;
    }
    const copy = event.target.closest("[data-copy-log]");
    if (copy) { event.preventDefault(); copyChronicleLog(copy.dataset.copyLog); return; }
    const summary = event.target.closest(".university-school > summary");
    if (summary) {
      const details = summary.parentElement;
      const opening = !details.open;
      for (const other of root.querySelectorAll(".university-school")) {
        if (other !== details) other.open = false;
      }
      expandedUniversitySchool = opening ? details.dataset.university : null;
      return;
    }
    const element = event.target.closest("button, [data-ui=\"race-replay\"], [data-ui=\"explore-hex\"], [data-ui=\"caravan-inspect\"], [data-city-service]");
    if (!element || pending || combatPresentation || element.disabled ||
        (offline && element.dataset.ui !== "reload")) return;
    if (element.dataset.tab) {
      navigateTo(element.dataset.tab);
      render();
      window.scrollTo({ top: 0, behavior: "smooth" });
      return;
    }
    if (element.dataset.school && !element.dataset.ui) {
      school = element.dataset.school;
      render();
      return;
    }
    if (handleEconomyClick(element) || handleWildernessClick(element)) return;
    const ui = element.dataset.ui;
    const item = element.dataset.item;
    const node = element.dataset.node;
    switch (ui) {
      case "city-enter": {
        const arrival = pendingCityArrival(state, cityGateAcknowledged());
        if (arrival) {
          const key = cityGateStorageKey();
          cityGateMemory.set(key, arrival.key);
          try { localStorage.setItem(key, arrival.key); } catch { /* private mode */ }
          navigateTo("city");
          render();
          window.scrollTo({top:0,behavior:"smooth"});
        }
        break;
      }
      case "caravan-notice-ack":
        acknowledgeCaravanNotice(Number(element.dataset.id)); break;
      case "game-confirm-cancel":
        confirmationIntent = null; render(); break;
      case "game-confirm-accept": {
        const choice = confirmationIntent;
        confirmationIntent = null;
        if (choice?.acknowledgeOnly) render();
        else if (choice) action(choice.command, choice.params, choice.success);
        break;
      }
      case "activity-race":
        navigateTo("track"); arenaSection="racing"; raceSection="race";
        raceReplay=null; finishedRaceView=null; render(); break;
      case "activity-rest":
        navigateTo(state.housing?.tier ? "home" : "tavern"); render(); break;
      case "activity-tavern":
        navigateTo("tavern"); render(); break;
      case "company-section":
        companySection = element.dataset.section || "overview";
        render(); break;
      case "auth-mode":
        rememberAuthFields();
        if (element.dataset.mode === "forgot") authDraft.forgotUsername = authDraft.loginUsername || authDraft.registerUsername || "";
        authMode = element.dataset.mode;
        if (authMode === "forgot") clearFirstLoginProof();
        if (emailLink) history.replaceState(null, "", location.pathname + location.search);
        emailLink = null; authMessage = ""; render(); break;
      case "onboarding-appearance-done":
        appearanceDone = true;
        try { localStorage.setItem(introKey(state.actor_id), "welcome"); } catch {}
        render(); break;
      case "enter-oathmere":
        enterOathmere(); break;
      case "quest-opening-continue":
        openingScene = Math.min(openingScene + 1, state.player.story.opening_scenes.length - 1);
        render(); break;
      case "quest-dialogue":
        action("quest_dialogue", {choice:element.dataset.choice}, null); break;
      case "quest-opening-dismiss":
        openingQuestDismissed = true;
        render(); break;
      case "daily-mission-accept":
        action("accept_daily_mission", {mission_id:element.dataset.mission, day:Number(element.dataset.day)}, null); break;
      case "daily-mission-claim":
        action("claim_daily_mission", {day:Number(element.dataset.day)}, result => "Daily mission completed. You earned " + result.gold + " gold."); break;
      case "quest-accept":
        if (element.dataset.quest === "shelter") { openingQuestDismissed = true; tab = "cityhall"; }
        action("accept_quest", {quest_id:element.dataset.quest}, null); break;
      case "quest-complete":
        action("complete_quest", {quest_id:element.dataset.quest}, null); break;
      case "quest-interact":
        action("interact_quest", {quest_id:element.dataset.quest}, null); break;
      case "quest-fight":
        action("start_encounter", {site_id:"alderwick-thief"}, null); break;
      case "story-begin":
        action("begin_story", {}, null); break;
      case "story-advance":
        action("advance_story", {chapter_id:element.dataset.chapter}, null); break;
      case "story-preview-reset":
        if (storyPreview && window.confirm("Restart the disposable story test character?")) {
          completeIntroduction();
          openingQuestDismissed = false;
          openingScene = 0;
          openingSceneActor = null;
          latestPractice = null;
          levelCelebration = null;
          confirmationIntent = null;
          hexIntent = travelIntent = null;
          lastMapHex = null;
          mapFollowPlayer = true;
          pageHistory.length = 0;
          tab = "cityhall";
          send("/api/story-preview/reset", {lineage:element.dataset.lineage}, null);
        }
        break;
      case "settings-open":
        navigateTo("settings");
        render();
        break;
      case "settings-theme": {
        const value = element.dataset.value;
        if (!["light", "dark"].includes(value)) break;
        themePreference = value;
        try {
          localStorage.setItem(THEME_KEY, themePreference);
        }
        catch { /* A blocked preference store must not prevent theme use. */ }
        applyTheme();
        render();
        break;
      }
      case "account-logout":
        (async () => {
          try {
            await request("/api/auth/logout", {});
            stopLiveEvents();
            stopPresence();
            state = null;
            actionBaselines.clear();
            combatNoticeAccount = null;
            seenCombatResolution = null;
            document.querySelector(".combat-outcome-notice")?.remove();
            csrfToken = "";
            pageHistory.length = 0;
            selectedCharacterId = null;
            authNeeded = true;
            notify("Signed out");
            render();
          } catch (error) {
            notify(error.message, true);
          }
        })(); break;
      case "chronicle-more": {
        chronicleVisibleCount += 50;
        refreshChronicleList();
        break;
      }
      case "page-back":
        if (pageHistory.length) {
          tab = pageHistory.pop();
          render();
          window.scrollTo({ top: 0, behavior: "smooth" });
        }
        break;
      case "chat-toggle":
        chatOpen = !chatOpen;
        if (chatOpen) markChannelRead(chatChannelKey);
        render(); break;
      case "chat-channel":
        if (chatChannelKey !== element.dataset.key) chatDraft = "";
        chatChannelKey = element.dataset.key;
        markChannelRead(chatChannelKey);
        render(); break;
      case "refresh-game":
        (async () => {
          if (pending) return;
          try {
            const fresh = await request("/api/state");
            if (!multiMode || !state || !state.activity_revision ||
                (fresh.activity_revision || 0) >= state.activity_revision) {
              state = fresh;
            }
            syncAttunements();
            render();
            notify("Game state refreshed");
          } catch (error) {
            notify(error.message, true);
          }
        })(); break;
      case "chat-refresh":
        (async () => {
          try {
            state = await request("/api/state");
            render();
          } catch (error) { notify(error.message, true); }
        })(); break;
      case "combat-log-order":
        if (state.duel) liveCombatOrder = liveCombatOrder === "newest" ? "oldest" : "newest";
        else finishedCombatOrder = finishedCombatOrder === "newest" ? "oldest" : "newest";
        render();
        break;
      case "combat-profile-close":
        combatProfileId = null;
        render();
        break;
      case "profile-open":
        if (combatNavigationLocked()) {
          combatProfileId = element.dataset.character;
          render();
          break;
        }
        selectedCharacterId = element.dataset.character;
        navigateTo("profile");
        render();
        window.scrollTo({ top: 0, behavior: "smooth" });
        break;
      case "profile-chat":
        if (multiMode) {
          chatDirectTarget = element.dataset.character;
          if (chatChannelKey !== "direct:" + chatDirectTarget) chatDraft = "";
          chatChannelKey = "direct:" + chatDirectTarget;
          chatOpen = true;
          markChannelRead(chatChannelKey);
          render();
        } else {
          notify("Direct chat needs authenticated multiplayer accounts. NPCs cannot receive DMs.", true);
        }
        break;
      case "profile-trade":
        if (multiMode) {
          selectedCharacterId = element.dataset.character;
          navigateTo("trade");
          render();
        } else {
          notify("Player-to-player trading requires individual accounts.", true);
        }
        break;
      case "dismiss-level":
        levelCelebration = null; render(); break;
      case "guild-found": {
        const input = document.getElementById("guild-name");
        const name = input && input.value.trim();
        if (!name || name.length < 3 || name.length > 40) {
          if (input) {
            input.setCustomValidity("Guild name must contain 3–40 characters.");
            input.reportValidity();
          }
          notify("Guild name must contain 3–40 characters.", true);
          break;
        }
        input.setCustomValidity("");
        action("found_guild", { name }, "Guild founded"); break;
      }
      case "guild-join":
        action("join_guild", { guild_id: element.dataset.guild }, "Joined guild");
        break;
      case "guild-invite": {
        const selected = document.getElementById("guild-invite-target")?.value;
        if (selected) action("invite_guild", {candidate_id: selected}, "Invitation sent");
        break;
      }
      case "guild-role":
        action("set_guild_role", {member_id: element.dataset.member,
          role: element.dataset.role}, "Guild role updated");
        break;
      case "guild-right":
        action("set_guild_right", {member_id: element.dataset.member,
          right: element.dataset.right, enabled: element.dataset.enabled === "true"},
          "Member permission updated");
        break;
      case "guild-enlist":
        action("enlist_guild_war", {enabled: element.dataset.enabled === "true"},
          "Weekly war enrollment updated");
        break;
      case "war-practice":
        action("start_war_practice", {}, "Practice war started");
        break;
      case "war-join":
        action("join_warfront", {}, "Entered Banner Clash warfront");
        break;
      case "war-leave":
        requestConfirmation({
          title: "Leave the battlefield?",
          description: "Leaving while opponents can contest the field concedes one hit.",
          button: "Leave battlefield", command: "leave_warfront",
          params: {}, success: "Left warfront"
        });
        break;
      case "war-attack":
        tab = "duel";
        action("engage_duel", {defender_id: element.dataset.target, move: "strike"},
          "War attack");
        break;
      case "war-assist":
        action("assist_war_attack", {attacker_id: element.dataset.attacker},
          "Joined group attack");
        break;
      case "war-dressing":
        action("use_field_dressing", {}, "Field dressing applied");
        break;
      case "war-restore":
        action("cast_war_restoration", {target_id: element.dataset.target},
          "Teammate restored");
        break;
      case "war-milestone":
        requestConfirmation({
          title: "Activate " + element.dataset.power.replaceAll("_", " ") + "?",
          description: "Each war milestone ability can be used only once per war.",
          button: "Activate ability", command: "activate_war_milestone",
          params: {power: element.dataset.power}, success: "Milestone activated"
        });
        break;
      case "guild-leave":
        if (state.guilds?.my_guild) {
          const guild = state.guilds.my_guild;
          guildLeaveIntent = {id: guild.id, lastMember: Object.keys(guild.members).length === 1};
        }
        render(); break;
      case "guild-leave-cancel":
        guildLeaveIntent = null;
        render(); break;
      case "guild-leave-confirm": {
        const confirmation = guildLeaveIntent;
        if (!confirmation) break;
        guildLeaveIntent = null;
        (async () => {
          try {
            const fresh = await request("/api/state");
            state = fresh;
            const guild = fresh.guilds?.my_guild;
            if (!guild || guild.id !== confirmation.id ||
                (Object.keys(guild.members).length === 1) !== confirmation.lastMember) {
              notify("Your guild membership changed; review before leaving.", true);
              render();
              return;
            }
            await action("leave_guild", {}, "Left your guild");
          } catch (error) { notify(error.message, true); render(); }
        })();
        break;
      }
      case "merit-claim":
        action("claim_merit", { achievement: element.dataset.achievement }, "Renown earned"); break;
      case "merit-buy":
        action("buy_merit_upgrade", { perk: element.dataset.perk }, "Permanent improvement unlocked"); break;
      case "church-heal":
        action("church_heal", {}, "The church restores your health"); break;
      case "bounty-accept":
        action("accept_bounty", {site_id: element.dataset.siteId}, "Bounty accepted"); break;
      case "bounty-cancel":
        action("cancel_bounty", {}, "Bounty cancelled"); break;
      case "tavern-room": {
        const t = state?.tavern;
        if (!t?.room_available) break;
        requestConfirmation({
          title: "Rent a room?",
          description: "Pay " + t.room_price + " gold to temporarily enhance stat recovery.",
          button: "Rent room", command: "rent_tavern_room",
          params: {}, success: "Room rented. Your recovery is enhanced."
        });
        break;
      }
      case "tavern-mead":
        if (!state?.tavern?.mead_available) break;
        action("buy_tavern_mead", {}, meadFeedback); break;
      case "activity-war":
        tab = "guilds"; render(); break;
      case "activity-trade":
        tab = "trade"; render(); break;
      case "activity-duel":
        tab = "duel"; render(); break;
      case "activity-caravan-contract":
        tab = "caravan-contracts"; render(); break;
      case "activity-hospital":
        tab = "character"; render(); break;
      case "activity-letters":
        navigateTo("letters");
        render();
        break;
      case "activity-merits":
        navigateTo("merits");
        render();
        break;
      case "activity-travel":
        tab = "world"; render(); break;
      case "activity-university":
        tab = "training";
        if (state.training_hall && state.training_hall.active)
          expandedUniversitySchool = state.training_hall.active.school;
        render(); break;
      case "course-enroll":
        action("enroll_course_choice", {
          school: element.dataset.school, index: Number(element.dataset.index)
        }, "Course enrollment confirmed"); break;
      case "horse-buy":
        action("buy_racehorse", { breed: element.dataset.breed }, "Racehorse purchased"); break;
      case "horse-sell": {
        const horse=state.arena.horses.find(h=>h.id===element.dataset.breed && h.owned);
        if(horse) requestConfirmation({title:"Sell "+horse.name+"?",description:"You will receive "+money(horse.sale_price)+". This horse and its accumulated horse experience will be lost.",button:"Sell horse",command:"sell_racehorse",params:{breed:horse.id},success:"Horse sold"});
        break;
      }
      case "stable-book": {
        const form = element.closest("[data-stable-provider]");
        const breed = form?.querySelector("select")?.value;
        if (breed) action("stable_book_training",{company_id:element.dataset.company, breed, price:Number(element.dataset.price)},"Training booked");
        break;
      }
      case "stable-cancel": action("stable_cancel_training",{},"Training booking cancelled"); break;
      case "horse-select":
        action("select_racehorse",{breed:element.dataset.breed},null); break;
      case "horse-race":
        raceReplay=null;finishedRaceView=null; action("start_race",{},null); break;
      case "arena-section":
        arenaSection=element.dataset.section; raceReplay=null;finishedRaceView=null; render(); break;
      case "race-section":
        raceSection=element.dataset.section; raceReplay=null;finishedRaceView=null; render(); break;
      case "race-replay": {
        event.preventDefault();
        const race=state.events.find(e=>String(e.id)===element.dataset.event)?.race_replay;
        if(race){finishedRaceView=null;raceReplay={race,start:Date.now(),actor:state.actor_id};tab="track";arenaSection="racing";raceSection="race";render();}
        break;
      }
      case "archery-section": archerySection=element.dataset.section; render(); break;
      case "archery-match-create":
        action("create_archery_match",{},null); break;
      case "archery-match-join":
        action("join_archery_match",{match_id:Number(element.dataset.match)},null); break;
      case "archery-match-shoot":
        action("shoot_archery_match",{match_id:Number(element.dataset.match),turn_number:Number(element.dataset.turn),distance:Number(element.dataset.distance)},null); break;
      case "archery-match-leave": {
        const id=Number(element.dataset.match), match=state.arena?.archery_multiplayer?.match;
        if(match?.players.length===2) requestConfirmation({title:"Forfeit this match?",description:"Leaving awards the match to your opponent.",button:"Forfeit match",command:"leave_archery_match",params:{match_id:id},success:null});
        else action("leave_archery_match",{match_id:id},null);
        break;
      }
      case "archery-start": action("start_archery",{},null); break;
      case "archery-shoot": action("shoot_archery",{distance:Number(element.dataset.distance)},null); break;
      case "gauntlet-start": action("start_gauntlet",{},null); break;
      case "gauntlet-continue": action("continue_gauntlet",{},null); break;
      case "gauntlet-claim": action("claim_gauntlet",{},r => "Gauntlet purse claimed · "+r.gold+"g"); break;
      case "reload": load(); break;
      case "toggle-password": {
        const id = element.dataset.passwordFor;
        if (!["loginPassword", "registerPassword", "access"].includes(id)) break;
        const input = document.getElementById(id);
        if (!input) break;
        const visible = input.type === "password";
        input.type = visible ? "text" : "password";
        element.setAttribute("aria-pressed", String(visible));
        element.setAttribute("aria-label", visible ? "Hide password" : "Show password");
        element.title = visible ? "Hide password" : "Show password";
        element.classList.toggle("password-visible", visible);
        break;
      }
      case "caravan-inspect":
        selectedCaravanId = element.dataset.caravanId;
        caravanRefreshPending = true;
        refreshCaravanMap();
        break;
      case "caravan-escort":
        if (!isPersonalBusy() && !state.world_map?.escort && !state.world_map?.raid) {
          hexIntent = travelIntent = null;
          selectedCaravanId = element.dataset.caravanId;
          action("escort_caravan", {caravan_id:element.dataset.caravanId}, null);
        }
        break;
      case "caravan-raid":
        if (!isPersonalBusy() && !state.world_map?.escort && !state.world_map?.raid) {
          const contact = state.world_map.caravans.find(c=>c.id===element.dataset.caravanId);
          if (!contact?.raid) break;
          requestConfirmation({title:"Are you sure you want to raid this caravan?",
            button:"Raid",command:"raid_caravan",params:{caravan_id:contact.id},success:null});
          hexIntent = travelIntent = null;
          selectedCaravanId = contact.id;
        }
        break;
      case "caravan-raid-abandon":
        if (!pending && state.world_map?.raid) requestConfirmation({
          title:"Abandon raid?",description:"Stop at your current location. The raid cooldown remains.",
          button:"Abandon raid",command:"abandon_raid",params:{},success:null});
        break;
      case "caravan-abandon":
        if (!pending && state.world_map?.escort) {
          requestConfirmation({
            title:state.world_map.escort.phase === "reserved" ? "Cancel caravan contract?" : "Abandon caravan escort?",
            description:state.world_map.escort.phase === "reserved" ? "" : "You will stop at your current location and forfeit the delivery payment.",
            button:state.world_map.escort.phase === "reserved" ? "Cancel contract" : "Abandon escort",command:"abandon_escort",params:{},success:"Escort abandoned"
          });
        }
        break;
      case "caravan-close":
        selectedCaravanId = null;
        caravanRefreshPending = true;
        refreshCaravanMap();
        break;
      case "explore-hex": {
        const x = Number(element.dataset.x), y = Number(element.dataset.y);
        if (isBusy() || !(state.world_map.steps || []).some(t =>
          t.x === x && t.y === y)) break;
        travelIntent = null;
        hexIntent = { x, y };
        render();
        const cancel = root.querySelector('[data-ui="hex-travel-cancel"]');
        if (cancel) cancel.focus();
        break;
      }
      case "travel-stop":
        if (!pending && state.player.destination) action("stop_travel", {}, null);
        break;
      case "travel-resume":
        if (!isBusy()) action("resume_travel", {}, null);
        break;
      case "travel-abandon":
        if (!pending && !state.player.destination) {
          hexIntent = null; travelIntent = null;
          action("cancel_travel", {}, null);
        }
        break;
      case "hex-travel-cancel": hexIntent = null; render(); break;
      case "hex-travel-confirm": {
        const destination = hexIntent;
        if (!destination || isBusy() || !(state.world_map.steps || []).some(t =>
          t.x === destination.x && t.y === destination.y)) {
          hexIntent = null;
          render();
          break;
        }
        hexIntent = null;
        action("explore_hex", destination, null);
        break;
      }
      case "map-zoom-in":
        mapZoom = Math.min(4, Math.round((mapZoom + .5) * 10) / 10);
        forceMapCenter = true; render(); break;
      case "map-zoom-out":
        mapZoom = Math.max(1, Math.round((mapZoom - .5) * 10) / 10);
        forceMapCenter = true; render(); break;
      case "map-center": mapFollowPlayer = true; forceMapCenter = true; render(); break;
      case "travel":
      case "map-travel": {
        const city = state.cities.find(c => c.id === element.dataset.target);
        if (!city || city.is_current || !city.reachable || isBusy() ||
            state.player.cargo > state.player.cargo_limit) {
          notify("Travel is unavailable from your current state", true);
          break;
        }
        hexIntent = null;
        travelIntent = null;
        tab = "world";
        action("travel", { destination: city.id }, null);
        break;
      }
      case "travel-cancel":
        travelIntent = null;
        render();
        break;
      case "travel-confirm": {
        const destination = travelIntent;
        const city = state.cities.find(c => c.id === destination);
        if (!city || city.is_current || !city.reachable || destination !== element.dataset.target ||
            isBusy() || state.player.cargo > state.player.cargo_limit) {
          travelIntent = null;
          render();
          notify("Journey details changed; select your destination again", true);
          break;
        }
        travelIntent = null;
        action("travel", { destination }, null);
        break;
      }
      case "gather": {
        const quantity = Number(element.dataset.qty);
        // The legacy city action charges a worker cooldown, not stamina.
        action("gather", { item, quantity }, () => gatherFeedback({item, quantity}));
        break;
      }
      case "advance": advance(Number(element.dataset.minutes)); break;
      case "buy":
      case "sell": {
        const quantity = Number(document.getElementById("qty-" + item).value);
        if (!Number.isSafeInteger(quantity) || quantity < 1 || quantity > 20) {
          notify("Select a whole quantity between 1 and 20", true);
          return;
        }
        action(ui === "buy" ? "regional_buy" : "regional_sell",
          { item, quantity }, ui === "buy" ? "Goods purchased" : "Goods sold");
        break;
      }
      case "store":
      case "retrieve":
      case "discard": {
        const id = (ui === "retrieve" ? "retrieve-" : "store-") + item;
        const input = document.getElementById(id);
        const quantity = Number(input && input.value);
        if (!Number.isSafeInteger(quantity) || quantity <= 0) {
          notify("Enter a positive whole quantity", true); return;
        }
        if (ui === "discard") requestConfirmation({
          title: "Discard goods?",
          description: "Permanently discard " + quantity + " " + pretty(item) + "? This cannot be undone.",
          button: "Discard", command: "discard_goods",
          params: {item, quantity}, success: "Goods discarded"
        });
        else action(ui === "store" ? "store_goods" : "retrieve_goods",
          {item, quantity}, ui === "store" ? "Goods stored" : "Goods retrieved");
        break;
      }
      case "discard-gear": {
        const gearId = Number(element.dataset.gearId);
        if (!Number.isSafeInteger(gearId) || gearId <= 0) break;
        requestConfirmation({
          title: "Discard equipment?", description: "Permanently destroy this piece of equipment? This cannot be undone.",
          button: "Discard", command: "discard_gear",
          params: {gear_id: gearId}, success: "Equipment discarded"
        });
        break;
      }
      case "store-gear":
      case "retrieve-gear": {
        const gearId = Number(element.dataset.gearId);
        if (!Number.isSafeInteger(gearId) || gearId <= 0) {
          notify("Invalid equipment", true); break;
        }
        action(ui === "store-gear" ? "store_gear" : "retrieve_gear",
          { gear_id: gearId },
          ui === "store-gear" ? "Equipment stored" : "Equipment retrieved");
        break;
      }
      case "consume":
        action("consume", { item }, pretty(item) + " used"); break;
      case "practice": action("practice_magic", { node_id: node }, null); break;
      case "find-people":
        peopleQuery = document.getElementById("people-query").value.trim();
        render(); break;
      case "search-type":
        peopleQuery = document.getElementById("people-query").value.trim();
        searchScope = element.dataset.scope === "market" ? "market" : "players";
        render(); break;
      case "equipment-category":
        if (["all", "weapon", "secondary", "offhand", "helm", "body", "gloves", "greaves", "boots", "ring", "amulet", "tool"].includes(element.dataset.category)) {
          equipmentCategory = element.dataset.category;
          render();
        }
        break;
      case "armory-tab":
        if (["weapons", "armor", "tools"].includes(element.dataset.category)) {
          armoryCategory = element.dataset.category;
          render();
        }
        break;
      case "trade-refresh":
        (async () => {
          try { state = await request("/api/state"); render(); }
          catch (error) { notify(error.message, true); }
        })(); break;
      case "trade-accept":
        action("accept_trade", {
          trade_id: Number(element.dataset.tradeId),
          terms_hash: element.dataset.termsHash
        }, "Trade completed"); break;
      case "trade-close":
        action("close_trade", { trade_id: Number(element.dataset.tradeId) },
          "Trade closed; escrow returned to maker"); break;
      case "player-attack": {
        if (combatNavigationLocked()) break;
        const target = (state.users || []).find(person =>
          person.id === element.dataset.player && person.can_attack);
        if (!target) { notify("The target is no longer available", true); break; }
        duelPreviewTarget = target.id;
        navigateTo("duel");
        render();
        break;
      }
      case "duel-engage": {
        const target = duelPreviewTarget;
        if (!target || combatNavigationLocked()) break;
        action("engage_duel", { defender_id: target, move: element.dataset.move },
          null);
        break;
      }
      case "duel-swing":
        if (state.duel?.caravan) {
          const target_id = document.getElementById("caravan-raid-target")?.value;
          if (target_id) action("caravan_raid_turn", {target_id, move:element.dataset.move, node_id:""}, null);
          break;
        }
        action("duel_turn", { move: element.dataset.move, node_id: "" },
          null); break;
      case "duel-strike":
        action("duel_turn", { move: "strike", node_id: "" }, null); break;
      case "duel-guard":
        if (state.duel?.caravan) {
          const target_id = document.getElementById("caravan-raid-target")?.value;
          if (target_id) action("caravan_raid_turn", {target_id, move:"guard", node_id:""}, null);
          break;
        }
        action("duel_turn", { move: "guard", node_id: "" }, null); break;
      case "duel-cast":
        if (state.duel?.caravan) {
          const target_id = document.getElementById("caravan-raid-target")?.value;
          if (target_id) action("caravan_raid_turn", {target_id, move:"cast", node_id:node}, null);
          break;
        }
        action("duel_turn", { move: "cast", node_id: node }, null); break;
      case "duel-flee":
        action("flee_duel", {}, null); break;
      case "field-cast":
        action("cast_spell", { node_id: node }, "Spell cast"); break;
      case "study-restoration":
        school = "restoration"; tab = "magic"; render(); break;
      case "unlock": action("unlock_magic", { node_id: node }, "You began studying the spell"); break;
      case "apply-attune":
        if (selectedAttunements.size > 2) {
          notify("Only two advanced specializations can be active", true);
          return;
        }
        action("attune_magic", { paths: Array.from(selectedAttunements) },
          "Magical specializations updated");
        break;
      case "buy-home": action("buy_home", { tier: element.dataset.tier }, "New home purchased"); break;
      case "upgrade-home": {
        const home = state.homes.find(h => h.id === element.dataset.tier);
        if (!home) break;
        requestConfirmation({title:"Replace your property?", description:"Pay " + money(home.price - state.housing.trade_in) + " after trade-in. All existing facilities and their construction materials will be lost. Vehicles remain owned but need their facilities rebuilt.", button:"Replace property", command:"upgrade_home", params:{tier:home.id}, success:"New property purchased"});
        break;
      }
      case "home-rest": action("rest_at_home", {}, "You feel rested"); break;
      case "home-rename": action("rename_home", {name:root.querySelector("#property-name")?.value || ""}, "Property name saved"); break;
      case "build-facility": {
        const f = state.facilities.find(x => x.id === element.dataset.facility);
        if (!f) break;
        requestConfirmation({title:"Build " + f.name + "?", description:"Spend " + money(f.price) + " and " + Object.entries(f.materials).map(([k,n]) => n + " " + pretty(k)).join(", ") + ". This permanently occupies one facility slot and will be lost if you replace the property.", button:"Construct facility", command:"build_home_facility", params:{facility:f.id}, success:"Facility constructed"});
        break;
      }
      case "buy-vehicle": action("buy_vehicle",
        { vehicle: element.dataset.vehicle }, "Vehicle purchased"); break;
      case "select-vehicle": action("select_vehicle",
        { vehicle: element.dataset.vehicle || null }, "Travel option changed"); break;
      case "repair-gear": action("repair_gear", {gear_id: Number(element.dataset.gearId)}, "Equipment repaired"); break;
      case "buy-starter": action("buy_starter_gear",
        { kind: element.dataset.kind }, pretty(element.dataset.kind) + " purchased and added to your equipment."); break;
      case "equip": action("equip",
        { gear_id: Number(element.dataset.gearId) }, "Equipment updated"); break;
      case "unequip": action("unequip",
        { slot: element.dataset.slot }, "Equipment removed"); break;
      default: break;
    }
  });

  function refreshJourneyProgress(now = performance.now()) {
    if (!state?.player?.destination) return;
    const meter = root.querySelector(".journey-progress");
    if (!meter) return;
    const clock = reducedMapMotion.matches ? null : state.map_clock;
    const progress = journeyProgressAt(state.minute, state.player.arrival_minute,
      Number(meter.max) || 1, clock, now);
    if (meter.value !== progress.value) meter.value = progress.value;
    const label = root.querySelector("[data-journey-remaining]");
    const text = state.dev_travel_seconds ?
      Math.ceil(progress.remaining) + "s" : dur(Math.ceil(progress.remaining));
    if (label && label.textContent !== text) label.textContent = text;
  }

  const reducedMapMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  function moveMapMarker(marker, atlas, now = performance.now()) {
    if (!marker) return;
    const clock = reducedMapMotion.matches ?
      null : state?.map_clock;
    const next = mapMarkerTransform(atlas, clock, now);
    if (marker.getAttribute("transform") !== next)
      marker.setAttribute("transform", next);
  }

  let motionMap = null, motionPlayer = null, motionSight = null, motionCaravanLayer = null;
  function refreshMapMotion(now = performance.now()) {
    if (tab !== "world" || !state?.world_map || offline || authNeeded) {
      motionMap = motionPlayer = motionSight = motionCaravanLayer = null;
      return;
    }
    if (mapDrag.isEngaged()) return;
    const atlas = state.world_map;
    const map = root.querySelector(".terrain-atlas-svg");
    if (!map) return;
    if (map !== motionMap) {
      motionMap = map;
      motionPlayer = map.querySelector(".survey-player");
      motionSight = map.querySelector(".survey-sight-window");
      motionCaravanLayer = map.querySelector(".survey-caravans");
    }
    moveMapMarker(motionPlayer, atlas, now);
    moveMapMarker(motionSight, atlas, now);
    const contacts = new Map((atlas.caravans || []).map(c => [c.id, c]));
    for (const marker of motionCaravanLayer?.children || []) {
      const contact = contacts.get(marker.dataset.caravanId);
      if (contact) moveMapMarker(marker, contact, now);
    }
  }

  function animateMapFrame(now) {
    if (tab === "world" && !offline && !authNeeded) refreshJourneyProgress(now);
    refreshMapMotion(now);
    refreshRacePlayback();
    requestAnimationFrame(animateMapFrame);
  }

  function refreshCaravanMap() {
    if (!caravanRefreshPending || tab !== "world" || mapDrag.isEngaged() || caravanClickHeld || pending) return;
    const layer = root.querySelector(".survey-caravans");
    if (!layer || !state?.world_map) return;
    const contacts = state.world_map.caravans || [];
    if (selectedCaravanId && !contacts.some(c => c.id === selectedCaravanId))
      selectedCaravanId = null;
    const fresh = document.createElementNS("http://www.w3.org/2000/svg", "g");
    fresh.innerHTML = renderCaravanMarkers();
    const previous = new Map(Array.from(layer.children, node => [node.dataset.caravanId, node]));
    for (const [index, node] of Array.from(fresh.children).entries()) {
      const old = previous.get(node.dataset.caravanId);
      if (!old) { layer.appendChild(node); moveMapMarker(node, contacts[index]); continue; }
      previous.delete(node.dataset.caravanId);
      const contact = contacts[index];
      moveMapMarker(old, contact);
      for (const attr of ["aria-label", "aria-pressed"]) {
        if (old.getAttribute(attr) !== node.getAttribute(attr))
          old.setAttribute(attr, node.getAttribute(attr));
      }
      const title = old.querySelector("title");
      const newTitle = node.querySelector("title");
      if (title && newTitle && title.textContent !== newTitle.textContent)
        title.textContent = newTitle.textContent;
    }
    for (const node of previous.values()) node.remove();
    const count = root.querySelector("[data-caravan-count]");
    if (count) count.textContent = "Caravans in sight: " + contacts.length;
    const slot = root.querySelector(".caravan-inspector-slot");
    const markup = renderCaravanInspector();
    if (slot && slot.innerHTML !== markup) slot.innerHTML = markup;
    const departures = root.querySelector(".caravan-departures");
    const rows = departures?.querySelector("[data-caravan-departures]");
    if (rows) {
      const next = renderCaravanDepartures();
      if (rows.innerHTML !== next) rows.innerHTML = next;
      departures.hidden = !next;
    }
    const toolbar = root.querySelector(".map-journey-slot");
    const escort = state.world_map.escort;
    const raid = state.world_map.raid;
    const phase = raid ? raid.id + ":" + raid.phase + ":" + raid.members :
      escort ? escort.id + ":" + escort.phase + ":" + escort.destination : "";
    if (toolbar && toolbar.dataset.escortPhase !== phase) {
      // Do not replace an ordinary travel confirmation on unrelated updates.
      if (escort || raid || toolbar.dataset.escortPhase) toolbar.innerHTML = renderJourneyControls();
      toolbar.dataset.escortPhase = phase;
      if (escort?.phase === "escorting") root.querySelector(".survey-active-hex")?.remove();
      refreshJourneyProgress();
    }
    caravanRefreshPending = false;
  }

  // A live countdown may change during a pointer press on an inspector
  // button. Keep that exact element alive through the click.
  root.addEventListener("pointerdown", event => {
    if (event.target.closest?.(".caravan-inspector,.caravan-departures,.map-journey-slot"))
      caravanClickHeld = true;
  }, true);
  for (const type of ["pointerup","pointercancel","blur"])
    window.addEventListener(type, () => {
      caravanClickHeld = false;
      requestAnimationFrame(refreshCaravanMap);
    });

  function refreshMapSurvey(map, priorAtlas) {
    const survey = renderMapSurvey();
    if (!applyMapSurvey(map, survey, priorAtlas)) return false;
    for (const [selector, value] of [
      [".map-explored strong", survey.explored],
      ["[data-map-vision]", survey.vision],
      ["[data-map-location]", survey.location],
    ]) {
      const element = root.querySelector(selector);
      if (element && element.textContent !== value) element.textContent = value;
    }
    return true;
  }

  async function refreshTravelMap() {
    if (!state || !state.started ||
        (!state.player.destination && !mapTravelSettlePending) ||
        (!storyPreview && tab !== "world" && !mapTravelSettlePending) || pending || mapPollBusy || offline || authNeeded || mapDrag.isEngaged() || caravanClickHeld)
      return;
    const now = Date.now();
    const cadence = state.dev_travel_seconds ? 950 : 2500;
    if (now - lastMapPollAt < cadence) return;
    lastMapPollAt = now;
    mapPollBusy = true;
    const mutation = mapMutation;
    const actorId = state.actor_id;
    try {
      const latest = await request("/api/state");
      if (!state || pending || mapDrag.isEngaged() || caravanClickHeld || mutation !== mapMutation || state.actor_id !== actorId ||
          latest.actor_id !== actorId || (!storyPreview && tab !== "world" && !mapTravelSettlePending) || !latest.started)
        return;
      const priorAtlas = state.world_map;
      const newer = (latest.activity_revision || 0) >= (state.activity_revision || 0);
      if (newer) {
        state = latest;
        refreshCaravanNotices();
      } else {
        // SSE may be one clock revision ahead of the heavier private-map
        // response. Accept its atlas for the same trip rather than starving
        // map updates; never replace the newer public/player state.
        if (latest.player.destination !== state.player.destination ||
            latest.player.arrival_minute !== state.player.arrival_minute) return;
        // A newer scoped stream may already have the freshest caravan contacts.
        state.world_map = {...latest.world_map,
          caravans: state.world_map.caravans ?? latest.world_map.caravans,
          departures: state.world_map.departures ?? latest.world_map.departures,
          escort: state.world_map.escort,
          raid: state.world_map.raid,
          marker_position: state.world_map.marker_position,
          marker_motion: state.world_map.marker_motion};
      }
      mapTravelSettlePending = false;
      if (!state.player.destination) {
        render();
        return;
      }
      refreshLiveSurfaces();
      const content = document.getElementById("main-content");
      if (!content || tab !== "world") return;
      const atlas = state.world_map;
      const hex = atlas.position.join(",");
      const previous = content.querySelector(".terrain-map-scroll");
      const oldMarker = previous?.querySelector(".survey-player");
      const map = previous?.querySelector(".terrain-atlas-svg");
      const surveyChanged = !priorAtlas || priorAtlas.explored_count !== atlas.explored_count ||
        priorAtlas.sight_radius !== atlas.sight_radius;
      const sameGrid = priorAtlas && priorAtlas.width === atlas.width &&
        priorAtlas.height === atlas.height && priorAtlas.relief === atlas.relief &&
        priorAtlas.explored_count <= atlas.explored_count;
      // Do not regenerate thousands of static hex polygons, or reset
      // the journey meter, merely because a completed hex changed.
      if (!previous || !oldMarker || !map || !sameGrid ||
          (surveyChanged && !refreshMapSurvey(map, priorAtlas))) {
        const left = previous?.scrollLeft || 0;
        const top = previous?.scrollTop || 0;
        content.innerHTML = '<div data-tutorial-prompt>' + tutorialPagePrompt(tab) + '</div>' + renderWorld() + renderActiveBounty();
        refreshQuestGuides();
        const updated = content.querySelector(".terrain-map-scroll");
        if (updated) { updated.scrollLeft = left; updated.scrollTop = top; }
      }
      refreshMapMotion();
      const viewport = content.querySelector(".terrain-map-scroll");
      const marker = viewport?.querySelector(".survey-player");
      if (marker && mapFollowPlayer && lastMapHex !== hex) {
        const frame = viewport.getBoundingClientRect();
        const point = marker.getBoundingClientRect();
        if (point.left < frame.left + 30 || point.right > frame.right - 30 ||
            point.top < frame.top + 30 || point.bottom > frame.bottom - 30) {
          viewport.scrollLeft += point.left + point.width / 2 - frame.left - frame.width / 2;
          viewport.scrollTop += point.top + point.height / 2 - frame.top - frame.height / 2;
        }
      }
      lastMapHex = hex;
      const location = root.querySelector("[data-map-location]");
      const place = atlas.in_wilderness ? "Exploring wilderness" : "In a settlement";
      if (location && location.textContent !== place) location.textContent = place;
      refreshJourneyProgress();
      caravanRefreshPending = true;
      refreshCaravanMap();
      refreshMapMotion();
    } catch (error) {
      // Transient network failures should not erase an already working map.
    } finally {
      mapPollBusy = false;
    }
  }
  async function refreshFinishedUniversityCourse() {
    if (!universityNeedsRefresh || universityRefreshBusy || pending ||
        !state || !state.started || offline || authNeeded) return;
    universityRefreshBusy = true;
    try {
      const fresh = await request("/api/state");
      if (!state || pending || !fresh.started) return;
      if ((fresh.activity_revision || 0) >= (state.activity_revision || 0)) {
        state = fresh;
        universityNeedsRefresh = false;
        if (tab === "training") render();
        else refreshLiveSurfaces();
      }
    } catch (error) {
      // Keep the refresh flag so a temporary network failure is retried.
    } finally {
      universityRefreshBusy = false;
    }
  }
  document.addEventListener("keydown", event => {
    const hex = event.target.closest('[data-ui="explore-hex"], [data-ui="caravan-inspect"], [data-city-service]');
    if (hex && (event.key === "Enter" || event.key === " ")) {
      event.preventDefault();
      hex.dispatchEvent(new MouseEvent("click", { bubbles: true }));
    }
  });
  load();
  requestAnimationFrame(animateMapFrame);
  setInterval(checkServerConnection, 5000);
  setInterval(updateCombatTimer, 250);
  window.addEventListener("online", checkServerConnection);
  document.addEventListener("visibilitychange", () => {
    observeDefensiveHits();
    if (document.visibilityState === "visible") checkServerConnection();
  });
  setInterval(() => {
    updateEasternClock();
    updateHoverTimers();
    refreshJourneyProgress();
    refreshCaravanMap();
    refreshTravelMap();
    refreshFinishedUniversityCourse();
    refreshRaceSettlement();
  }, 1000);
})();
