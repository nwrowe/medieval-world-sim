"""New player experience and economic integrity for healing, horses and search."""
from realm_fixtures import GOLDMEADOW

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from medieval_world_sim.catalog import CITIES, RAW_RESOURCES, EQUIPMENT, CONSUMABLES, PROCESSED_RESOURCES
from medieval_world_sim.equipment import GEAR
from medieval_world_sim.core.engine import WorldEngine
from medieval_world_sim.core.entities import Actor
from medieval_world_sim.errors import ActionError
from medieval_world_sim.web.session import GameSession


class GameplayExpansionTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "save.json"
        self.game = GameSession(self.path)
        self.game.create("Aster Reed")

    def tearDown(self):
        self.dir.cleanup()

    def act(self, action, params, ident):
        return self.game.action(action, params, "expansion-" + ident)

    def test_catalog_all_items_and_real_city_quotes(self):
        view = self.game.snapshot()
        catalog = {entry["id"]: entry for entry in view["world_items"]}
        self.assertEqual(set(catalog), set(RAW_RESOURCES) | set(PROCESSED_RESOURCES)
                         | set(CONSUMABLES) | set(EQUIPMENT) | set(GEAR))
        self.assertEqual(catalog["sword"]["lowest_buy"],
                         {"city": "crownreach", "price": 16})
        self.assertIsNone(catalog["sword"]["highest_sell"])
        self.assertIsNone(catalog["steel"]["lowest_buy"])
        self.assertIsNone(catalog["steel"]["market_value"])
        self.assertIn(catalog["grain"]["lowest_buy"]["city"], self.game.world.cities)
        for item in RAW_RESOURCES:
            for field, is_buy in (("lowest_buy", True), ("highest_sell", False)):
                entry = catalog[item][field]
                if entry is not None:
                    quote = self.game.world.regional_quote(entry["city"], item)
                    self.assertEqual(entry["price"], quote.player_buy_price if is_buy
                                     else quote.player_sell_price)
        armory = {item["kind"]: item for item in view["equipment_catalog"]}
        self.assertEqual(armory["sword"]["quality"], 10)
        self.assertGreater(armory["sword"]["attack"], 0)
        self.assertGreater(armory["plate_armor"]["defense"], 0)

    def test_church_healing_once_a_day_without_cooldown(self):
        foe = next(user["id"] for user in self.game.snapshot()["users"]
                   if user["can_attack"])
        self.act("start_duel", {"defender_id": foe}, "start-fight")
        for i in range(6):
            self.act("duel_turn", {"move": "strike", "node_id": ""}, f"hit-{i}")
            if self.game.snapshot()["player"]["hp"] < 24:
                break
        with patch("medieval_world_sim.web.session.secrets.randbits", return_value=1):
            self.act("flee_duel", {}, "escape")
        missing = 24 - self.game.snapshot()["player"]["hp"]
        self.assertGreater(missing, 0)
        total = self.game.world.total_gold
        before_cooldowns = self.game.snapshot()["player"]["cooldowns"]
        healed = self.act("church_heal", {}, "heal-one")
        self.assertEqual(healed, missing)
        view = self.game.snapshot()
        self.assertEqual(view["player"]["hp"], 24)
        self.assertEqual(view["player"]["gold"], 220)
        self.assertTrue(view["church"]["used_today"])
        self.assertEqual(view["player"]["cooldowns"], before_cooldowns)
        self.assertEqual(self.game.world.total_gold, total)
        self.assertEqual(GameSession(self.path).snapshot()["church"], view["church"])
        with self.assertRaises(ActionError):
            self.act("church_heal", {}, "heal-repeat")
        self.game.advance(1440)
        self.assertFalse(self.game.snapshot()["church"]["used_today"])

    def test_racing_free_countdown_and_replay(self):
        self.act("buy_racehorse", {"breed": "moor_pony"}, "buy-horse")
        before = self.game.world.total_gold
        actor = self.game.world.actors["hero"]
        wallet, stamina = actor.gold, actor.stamina
        receipt = self.act("start_race", {}, "race1")
        race = self.game.world.state.pending_races["hero"]
        self.assertEqual(receipt["start_at"], race["start_at"])
        self.assertEqual(actor.gold, wallet)
        self.assertEqual(actor.stamina, stamina)
        self.assertEqual(self.game.world.state.riding_xp.get("hero",0),0)
        self.assertEqual(GameSession(self.path).snapshot(), self.game.snapshot())
        with self.assertRaises(ActionError):
            self.act("start_race", {}, "race-too-soon")
        with self.assertRaises(ActionError):
            self.act("race_horse", {"breed": "moor_pony"}, "old-command")
        with patch("medieval_world_sim.web.session.time.time", return_value=race["finish_at"]/1000+.01):
            result = self.game.snapshot()["arena"]["last_result"]
            self.assertIn(result["placing"], range(1,7))
            self.assertEqual(result["prize"],0)
            self.assertEqual(result["riding_xp"],result["xp"])
            self.assertEqual(self.game.world.total_gold,before)
            self.assertEqual(self.game.snapshot()["player"]["gold"],wallet)
            self.assertEqual(GameSession(self.path).snapshot(), self.game.snapshot())
            second=self.act("start_race",{},"race2")
            self.assertNotEqual(second["race_id"], receipt["race_id"])

    def test_healing_regenerates_on_simulated_boundaries(self):
        world = WorldEngine([Actor("hero", "human", city=GOLDMEADOW)])
        hero = world.actors["hero"]
        hero.hp = 5
        world.advance(2)
        self.assertEqual(hero.hp, 5)
        world.advance(1)
        self.assertEqual(hero.hp, 5)
        world.advance(6)
        self.assertEqual(hero.hp, 6)  # reached one five-minute boundary
        hero.hp = 0
        hero.defeated_until = world.minute + 60
        world.advance(40)
        self.assertEqual(hero.hp, 11)
        self.assertIsNotNone(hero.defeated_until)
        world.advance(20)
        self.assertEqual(hero.hp, 17)
        self.assertIsNone(hero.defeated_until)
        world.advance(30)
        self.assertEqual(hero.hp, hero.max_hp)
        world.assert_invariants()

    def test_recovery_uses_current_five_minute_boundary(self):
        world = WorldEngine([Actor("hero", "human", city=GOLDMEADOW)])
        hero = world.actors["hero"]
        hero.hp = 15
        world.advance(4)
        self.assertEqual(hero.hp, 15)
        world.advance(1)
        self.assertGreater(hero.hp, 15)
        world.assert_invariants()

if __name__ == "__main__":
    unittest.main()
