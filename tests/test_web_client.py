"""Web-client contract: real authorized engine actions, JSON saves and local HTTP."""
from realm_fixtures import scout_session, GOLDMEADOW, CapitalStartFixture

from contextlib import contextmanager
import http.client
import json
import re
from pathlib import Path
import tempfile
import threading
import unittest
from importlib.resources import files

from medieval_world_sim.errors import ActionError
from medieval_world_sim.web.session import GameSession, SaveError


def complete_session_trip(game):
    """Replay long generated routes through bounded authorized clock advances."""
    remaining = game.world.actors["hero"].arrival_minute - game.world.minute
    while remaining:
        increment = min(1440, remaining)
        game.advance(increment)
        remaining -= increment

from medieval_world_sim.web.server import GameHTTPServer


@contextmanager
def running_server(session, token=None, colab_preview=False):
    server = GameHTTPServer(("127.0.0.1", 0), session, token,
                            colab_preview=colab_preview)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_port
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def request(port, method, path, body=None, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=6)
    headers = dict(headers or {})
    payload = None if body is None else json.dumps(body)
    if payload is not None:
        headers["Content-Type"] = "application/json"
    try:
        conn.request(method, path, payload, headers)
        response = conn.getresponse()
        raw = response.read()
        return response.status, dict(response.getheaders()), raw
    finally:
        conn.close()


def api(port, method, path, body=None, headers=None):
    status, response_headers, raw = request(port, method, path, body, headers)
    return status, json.loads(raw), response_headers


class BrowserEntrypointTests(unittest.TestCase):
    def test_oathmere_diamond_favicon_and_merit_activity_navigation(self):
        web = files("medieval_world_sim.web").joinpath("static")
        icon = web.joinpath("favicon.svg").read_text(encoding="utf-8")
        index = web.joinpath("index.html").read_text(encoding="utf-8")
        app = web.joinpath("app.js").read_text(encoding="utf-8")
        self.assertIn('M40 8 49 31 72 40', icon)
        self.assertNotIn('M40 9 62 19', icon)
        self.assertIn('/favicon.svg?v=2', index)
        self.assertIn('data-ui="activity-merits"', app)
        self.assertIn('navigateTo("merits");', app)
        merit_helpers = web.joinpath("activity-state.mjs").read_text(encoding="utf-8")
        self.assertIn('totalUnspentMerits(merits)', app)
        self.assertIn('const meritAlert = available > 0 ?', app)
        self.assertIn('data-activity-key="merits"', app)
        self.assertIn('feat.eligible && !feat.claimed', merit_helpers)
        self.assertNotIn('(merits.balance || 0) > 0', app)

    def test_signup_card_and_settings_shortcut(self):
        web = files("medieval_world_sim.web").joinpath("static")
        style = web.joinpath("styles.css").read_text(encoding="utf-8")
        source = web.joinpath("app.js").read_text(encoding="utf-8")
        self.assertIn(
            ".entry-card:has(.account-register[open]) {max-width:420px}", style)
        self.assertNotIn(
            ".entry-card:has(.account-register[open]) {max-width:720px}", style)
        self.assertIn('data-ui="settings-open"', source)
        self.assertIn('aria-label="Open Settings"', source)
        self.assertIn('M4 6h16M4 12h16M4 18h16', source)
        self.assertIn('case "settings-theme":', source)
        self.assertIn('settings: renderSettings', source)
        self.assertIn('class="account-utility"', source)
        self.assertNotIn('data-ui="profile-self"', source)
        self.assertIn('data-ui="page-back"', source)
        self.assertIn('tab = pageHistory.pop();', source)
        self.assertIn('title: "Occupation"', source)
        self.assertNotIn('title: "Mercenary Jobs"', source)
        self.assertIn('title: "Stables"', source)
        self.assertNotIn('"Signed in"', source)
        self.assertNotIn(' : "Notice"', source)
        self.assertIn('markup===priorAuthMarkup', source)
        self.assertIn('name="username" class="field"', source)
        # Match the native pre-interaction password-manager preview, not
        # merely the already-committed :autofill pseudo-class.
        self.assertIn("font: -webkit-small-control;", style)
        self.assertNotIn("font:400 16px/1.4 Arial,sans-serif !important", style)

        self.assertNotIn('title: "Warriors Guild"', source)
        self.assertNotIn('title: "Mage Guild"', source)

    def test_multiplayer_registration_is_followed_by_lineage_and_entry(self):
        source = files("medieval_world_sim.web").joinpath(
            "static", "app.js").read_text(encoding="utf-8")
        signup = source.split("function authPage()", 1)[1].split(
            "async function accountSubmit", 1)[0]
        self.assertNotIn("lineagePicker()", signup)
        self.assertIn('function lineagePromptPage()', source)
        self.assertIn('function introductionPage()', source)
        self.assertIn('Enter Oathmere', source)
        self.assertIn('data-ui="enter-oathmere"', source)
        self.assertIn('if (url.endsWith("/register")) markIntroductionPending()', source)
        self.assertIn('state && state.started && pendingIntroduction()', source)

    def test_every_shell_renderer_has_an_implementation(self):
        """Catch undefined renderer names that crash after a valid gate code."""
        source = files("medieval_world_sim.web").joinpath(
            "static", "app.js").read_text(encoding="utf-8")
        table = re.search(r"const renderers = \{(.*?)\};", source, re.S)
        self.assertIsNotNone(table)
        views = "".join(
            files("medieval_world_sim.web").joinpath("static", module).read_text(
                encoding="utf-8")
            for module in ("world-views.mjs", "community-views.mjs", "city-views.mjs",
                           "character-views.mjs", "economy-views.mjs", "wilderness-views.mjs", "city-map.mjs")
        )
        for name in re.findall(r": (render[A-Za-z0-9_]+)", table.group(1)):
            self.assertRegex(source + views, rf"function {name}\s*\(")
        self.assertNotIn("renderHealer", source)


class WebSessionTests(CapitalStartFixture, unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.save = Path(self.temp.name) / "world.json"
        self.game = GameSession(self.save)

    def tearDown(self):
        self.temp.cleanup()

    def test_public_character_search_does_not_disclose_private_battle_stats(self):
        self.game.create("Local Hero")
        view = self.game.snapshot()
        self.assertFalse(view["multiplayer"])
        for public in view["users"]:
            self.assertIn("level", public)
            self.assertIn("hp", public)
            self.assertIn("max_hp", public)
            self.assertIn("city", public)
            self.assertNotIn("strength", public)
            self.assertNotIn("defense", public)
            self.assertNotIn("gold", public)
            self.assertNotIn("gear_ids", public)
            self.assertNotIn("inventory", public)

    def test_create_and_read_only_snapshot(self):
        self.assertFalse(self.game.snapshot()["started"])
        self.game.create("River Stone")
        view = self.game.snapshot()
        self.assertTrue(view["started"])
        self.assertEqual(view["player"]["gold"], 240)
        self.assertEqual(view["player"]["city"], "crownreach")
        self.assertEqual([c["id"] for c in view["cities"]], ["crownreach"])
        self.assertEqual(len(view["magic_nodes"]), 37)
        self.assertEqual(view["player"]["cargo_limit"], 12)
        self.assertTrue(self.save.exists())
        with self.assertRaises(ActionError):
            self.game.create("Another Hero")

    def test_action_journal_survives_restart_and_remains_authoritative(self):
        self.game.create("Alin Marlow")
        initial_gold = self.game.world.initial_gold
        scout_session(self.game, GOLDMEADOW)
        self.game.action("travel", {"destination": GOLDMEADOW}, "to-fields")
        complete_session_trip(self.game)
        self.game.action("gather", {"item": "grain", "quantity": 2}, "gather-1")
        self.game.action("regional_sell", {"item": "grain", "quantity": 1}, "sell-1")
        self.game.advance(90)
        self.game.action("travel", {"destination": "crownreach"}, "travel-1")
        complete_session_trip(self.game)
        before = self.game.snapshot()
        second = GameSession(self.save)
        self.assertEqual(second.snapshot(), before)
        self.assertEqual(second.world.total_gold, initial_gold)
        self.assertEqual(second.world.state.command_receipts["gather-1"][0][1], "gather")
        self.assertIsNone(second.snapshot()["player"]["destination"])
        self.assertEqual(second.snapshot()["player"]["city"], "crownreach")
        second.world.assert_invariants()

    def test_saved_command_id_is_not_charged_twice(self):
        self.game.create("Eryn Vale")
        scout_session(self.game, GOLDMEADOW)
        self.game.action("travel", {"destination": GOLDMEADOW}, "buy-fields")
        complete_session_trip(self.game)
        args = {"item": "grain", "quantity": 2}
        self.game.action("regional_buy", args, "one-purchase")
        before = self.game.snapshot()
        count = len(self.game.records)
        first = self.game.action("regional_buy", args, "one-purchase")
        self.assertIsInstance(first, int)
        self.assertEqual(self.game.snapshot(), before)
        self.assertEqual(len(self.game.records), count)
        with self.assertRaises(ActionError):
            self.game.action("regional_buy", {"item": "grain", "quantity": 1}, "one-purchase")

    def test_character_dashboard_equipment_and_persistence(self):
        self.game.create("Riven Stone")
        first = self.game.snapshot()
        self.assertEqual(first["days_played"], 0)
        self.assertEqual(first["net_worth_estimate"], 240)
        from medieval_world_sim.content.combat_attributes import STARTING_STATS
        self.assertEqual({key: first["player"][key] for key in STARTING_STATS}, STARTING_STATS)
        self.assertFalse(first["player"]["combat_allocated"])
        self.game.action("allocate_combat_stats", {"stats": STARTING_STATS}, "allocate")
        self.assertEqual(first["player"]["work"]["manual"], 11)  # Human lineage: +1 Manual
        self.assertEqual(first["gear"], [])
        self.assertEqual(first["equipped"], {})
        self.assertTrue(first["equipment_catalog"])

        self.assertEqual(self.game.snapshot()["player"]["city"], "crownreach")
        sword_id = self.game.action("buy_starter_gear", {"kind": "sword"}, "buy-sword")
        self.assertIsInstance(sword_id, int)
        self.game.action("equip", {"gear_id": sword_id}, "equip-sword")
        view = self.game.snapshot()
        self.assertEqual(view["equipped"]["weapon"], sword_id)
        self.assertEqual(view["gear"][0]["id"], sword_id)
        self.assertEqual(view["gear"][0]["kind"], "sword")
        self.assertGreater(view["net_worth_estimate"], view["player"]["gold"])
        self.assertEqual(GameSession(self.save).snapshot(), view)
        self.game.action("unequip", {"slot": "weapon"}, "unequip-sword")
        self.assertEqual(self.game.snapshot()["equipped"], {})
        self.assertEqual(GameSession(self.save).snapshot(), self.game.snapshot())

    def test_chronicle_records_real_action_times_and_exact_gear_names(self):
        self.game.create("Chronicle Keeper")
        sword_id = self.game.action("buy_starter_gear", {"kind": "sword"}, "buy-a-sword")
        self.game.action("equip", {"gear_id": sword_id}, "equip-a-sword")
        self.game.action("unequip", {"slot": "weapon"}, "remove-a-sword")
        self.game.action("unlock_magic", {"node_id": "restoration.soothe_wounds"}, "learn-1")
        self.game.action("practice_magic", {"node_id": "restoration.soothe_wounds"}, "practice-1")
        chronicle = self.game.snapshot()["events"]
        lines = [event["text"].lower() for event in chronicle]
        self.assertTrue(any("purchased sword for 16g" in line for line in lines))
        self.assertTrue(any("equipped sword" in line for line in lines))
        self.assertTrue(any("unequipped sword" in line for line in lines))
        self.assertTrue(any("soothe wounds" in line and "xp" in line for line in lines))
        self.assertTrue(all("recorded_at" in event for event in chronicle))
        self.assertTrue(all(event["recorded_at"] for event in chronicle))
        self.assertEqual(GameSession(self.save).snapshot()["events"], chronicle)

    def test_current_journal_requires_event_timestamps(self):
        self.game.create("Old Chronicle")
        self.game.action("buy_home", {"tier": "room"}, "current-home")
        document = json.loads(self.save.read_text(encoding="utf-8"))
        for record in document["records"]:
            record.pop("recorded_at", None)
        self.save.write_text(json.dumps(document), encoding="utf-8")
        with self.assertRaises(SaveError):
            GameSession(self.save)

    def test_forbidden_actions_and_invalid_time_do_not_modify_save(self):
        self.game.create("Ash Rowan")
        before = self.save.read_bytes()
        for action in ("attack", "hire", "found_company", "set_wage", "admin"):
            with self.assertRaises(ActionError):
                self.game.action(action, {}, "hack-" + action)
        for amount in (0, -1, 1441, True, 10.5):
            with self.assertRaises(ActionError):
                self.game.advance(amount)
        self.assertEqual(self.save.read_bytes(), before)

    def test_corrupt_save_is_reported_instead_of_overwritten(self):
        self.save.write_text('{"version":99}', encoding="utf-8")
        with self.assertRaises(SaveError):
            GameSession(self.save)
        self.assertEqual(self.save.read_text(), '{"version":99}')

    def test_housing_and_magic_can_be_played_and_reloaded(self):
        self.game.create("Nora Pine")
        self.game.action("buy_home", {"tier": "room"}, "home-1")
        self.game.action("unlock_magic", {"node_id": "divination.read_omens"}, "magic-1")
        result = self.game.action("practice_magic", {"node_id": "divination.read_omens"}, "magic-2")
        self.assertGreater(result.xp_gained, 0)
        after = GameSession(self.save).snapshot()
        self.assertEqual(after["housing"]["tier"], "room")
        self.assertIn("divination.read_omens",
                      [x["node_id"] for x in after["magic_nodes"] if x["unlocked"]])
        self.assertLess(after["player"]["mana"], 100)
        self.assertEqual(after["player"]["gold"], 60)
        self.assertEqual(self.game.world.total_gold, self.game.world.initial_gold)


class WebHTTPTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.save = Path(self.temp.name) / "world.json"
        self.game = GameSession(self.save)

    def tearDown(self):
        self.temp.cleanup()

    def test_http_create_gather_travel_market_and_restart(self):
        with running_server(self.game) as port:
            status, data, headers = api(port, "GET", "/api/state")
            self.assertEqual(status, 200)
            self.assertFalse(data["started"])
            self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
            status, data, _ = api(port, "POST", "/api/new", {"name": "Carin Moss"})
            self.assertEqual(status, 200)
            self.assertEqual(data["state"]["name"], "Carin Moss")
            self.assertEqual(data["state"]["world_map"]["position"], [18, 22])
            self.assertTrue(data["state"]["world_map"]["in_wilderness"])
            self.assertEqual(data["state"]["player"]["story"]["available_count"], 1)
            scout_session(self.game, GOLDMEADOW)
            status, data, _ = api(port, "POST", "/api/action",
                                  {"action": "travel",
                                   "params": {"destination": GOLDMEADOW},
                                   "id": "to-fields"})
            self.assertEqual(status, 200)
            duration = data["state"]["player"]["arrival_minute"] - data["state"]["minute"]
            while duration:
                increment = min(1440, duration)
                status, data, _ = api(port, "POST", "/api/advance",
                                      {"minutes": increment})
                self.assertEqual(status, 200)
                duration -= increment
            self.assertEqual(data["state"]["player"]["city"], GOLDMEADOW)
            status, data, _ = api(port, "POST", "/api/action",
                                  {"action": "gather", "params": {"item": "grain", "quantity": 2},
                                   "id": "gather-a"})
            self.assertEqual(status, 200)
            self.assertEqual(data["state"]["player"]["inventory"]["grain"], 2)
            status, data, _ = api(port, "POST", "/api/action",
                                  {"action": "regional_sell",
                                   "params": {"item": "grain", "quantity": 1}, "id": "sell-a"})
            self.assertEqual(status, 200)
            self.assertEqual(data["state"]["player"]["inventory"]["grain"], 1)
            # Alderwick no longer grants a route to the capital at spawn.
            scout_session(self.game, "crownreach")
            status, data, _ = api(port, "POST", "/api/action",
                                  {"action": "travel", "params": {"destination": "crownreach"},
                                   "id": "trip-a"})
            self.assertEqual(status, 200)
            self.assertEqual(data["state"]["player"]["destination"], "crownreach")
            duration = data["state"]["player"]["arrival_minute"] - data["state"]["minute"]
            while duration:
                increment = min(1440, duration)
                status, data, _ = api(port, "POST", "/api/advance",
                                      {"minutes": increment})
                self.assertEqual(status, 200)
                duration -= increment
            self.assertEqual(data["state"]["player"]["city"], "crownreach")
            self.assertIsNone(data["state"]["player"]["destination"])
            final = data["state"]
        reloaded = GameSession(self.save)
        self.assertEqual(reloaded.snapshot(), final)
        reloaded.world.assert_invariants()

    def test_authentication_origin_and_mutation_boundary(self):
        self.game.create("Willow Fern")
        with running_server(self.game, token="secret-local-code") as port:
            status, data, _ = api(port, "GET", "/api/state")
            self.assertEqual(status, 401)
            status, data, _ = api(port, "GET", "/api/state",
                                  headers={"X-Game-Token": "secret-local-code"})
            self.assertEqual(status, 200)
            headers = {"X-Game-Token": "secret-local-code"}
            status, data, _ = api(port, "POST", "/api/action",
                                  {"action": "hire", "params": {}, "id": "rogue"},
                                  headers=headers)
            self.assertEqual(status, 400)
            self.assertIn("not available", data["error"])
            status, data, _ = api(port, "POST", "/api/advance", {"minutes": 60},
                                  headers={**headers, "Origin": "https://evil.example"})
            self.assertEqual(status, 403)
            self.assertEqual(self.game.world.minute, 0)

    def test_static_assets_and_no_unknown_file_paths(self):
        self.game.create("Pine Brook")
        with running_server(self.game) as port:
            for path, marker in (
                ("/", b'<script type="module" src="/app.js"'),
                ("/app.js", b"createWorldViews"),
                ("/world-views.mjs", b"school-overview"),
                ("/caravan-notices.mjs", b"unreadCaravanNotices"),
                ("/defensive-hits.mjs", b"createDefensiveHitPlayback"),
                ("/community-views.mjs", b"createCommunityViews"),
                ("/city-views.mjs", b"createCityViews"),
                ("/character-views.mjs", b"createCharacterViews"),
                ("/world-map.svg", b"THE FIVE CITIES"),
                ("/styles.css", b"@media (max-width:640px)"),
                ("/immersive.css", b"data-appearance"),
                ("/immersive-frame.svg", b"<svg"),
                ("/immersive-hud.svg", b"<svg"),
                ("/immersive-hud-light.svg", b"<svg"),
                ("/immersive-frame-light.svg", b"<svg"),
                ("/immersive-stone.svg", b"<svg"),
                ("/favicon.svg", b"<svg"),
            ):
                status, headers, body = request(port, "GET", path)
                self.assertEqual(status, 200, path)
                self.assertIn(marker, body)
                self.assertIn("no-store", headers["Cache-Control"])
            status, data, _ = api(port, "GET", "/web/session.py")
            self.assertEqual(status, 404)
            status, data, _ = api(port, "GET", "/../private.json")
            self.assertEqual(status, 404)

    def test_frame_restrictions_default_and_opt_in_colab(self):
        self.game.create("Colab Tester")
        with running_server(self.game) as port:
            status, headers, body = request(port, "GET", "/")
            self.assertEqual(status, 200)
            self.assertEqual(headers.get("X-Frame-Options"), "DENY")
            self.assertIn("frame-ancestors 'none'",
                          headers["Content-Security-Policy"])
        with running_server(self.game, colab_preview=True) as port:
            status, headers, body = request(port, "GET", "/")
            self.assertEqual(status, 200)
            self.assertNotIn("X-Frame-Options", headers)
            self.assertNotIn("frame-ancestors",
                             headers["Content-Security-Policy"])
            self.assertIn("script-src 'self'",
                          headers["Content-Security-Policy"])
            # Preview mode does not relax the same-origin mutation barrier.
            status, data, _ = api(port, "POST", "/api/advance",
                                  {"minutes": 60},
                                  headers={"Origin": "https://other.example"})
            self.assertEqual(status, 403)
            self.assertEqual(self.game.world.minute, 0)

    def test_rejected_actions_do_not_erase_existing_save(self):
        self.game.create("Flint Ford")
        before = self.save.read_bytes()
        with running_server(self.game) as port:
            status, data, _ = api(port, "POST", "/api/action",
                                  {"action": "regional_sell",
                                   "params": {"item": "iron_ore", "quantity": 10},
                                   "id": "invalid-sale"})
            self.assertEqual(status, 400)
            self.assertIn("error", data)
        self.assertEqual(self.save.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
