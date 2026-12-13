"""Phase II equipment, regional services and action replay."""
from realm_fixtures import CapitalStartFixture
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from medieval_world_sim.catalog import CAPITAL, CITIES
from medieval_world_sim.content.combat_attributes import activate_attributes
from medieval_world_sim.content.equipment_specs import GEAR, GEAR_RECIPES, STEEL_ARMOR, SET_BONUSES, equipment_modifiers
from medieval_world_sim.content.industry import GOODS, INDUSTRY_PRODUCTS
from medieval_world_sim.core.engine import WorldEngine
from medieval_world_sim.core.entities import Actor, Wage
from medieval_world_sim.equipment import STARTER_PRICES, regional_starter_prices, repair_price
from medieval_world_sim.errors import ActionError
from medieval_world_sim.web.projection import world_snapshot
from medieval_world_sim.web.session import GameSession, PLAYER_ID


class EquipmentPhase2Tests(CapitalStartFixture, TestCase):
    def world(self):
        return WorldEngine([Actor("hero", "human", gold=1000),
                            Actor("worker", "human", gold=100),
                            Actor("buyer", "human", gold=300)])

    def test_every_city_has_basics_and_premium_is_not_unlimited(self):
        for name, city in CITIES.items():
            stock = regional_starter_prices(name, city.deposits)
            self.assertTrue({"sword", "dagger", "leather_armor"} <= set(stock))
            self.assertFalse({"tempered_plate_armor", "steel_longsword", "oathbound_armor"} & set(stock))
            self.assertEqual(stock["sword"], 16 if name == CAPITAL else 19)
        self.assertGreater(len({frozenset(regional_starter_prices(name, city.deposits))
                               for name, city in CITIES.items()}), 2)
        self.assertEqual(len(SET_BONUSES), 9)
        self.assertEqual(len(GEAR), 67)
        self.assertEqual(len(STARTER_PRICES), 21)
        for industry, item, ingredients in GEAR_RECIPES:
            self.assertTrue(set(ingredients) <= GOODS)
            self.assertEqual(INDUSTRY_PRODUCTS[industry][item].outputs, {item: 1})

    def test_set_and_armor_modifiers_are_effective_and_reversible(self):
        w = self.world()
        activate_attributes(w)
        actor = w.actors["hero"]
        base = w.combat.effective_attribute(actor, "defense")
        for kind in STEEL_ARMOR:
            w.equip("hero", w.buy_starter_gear("hero", kind))
        mods, sets = w.combat.loadout_modifiers(actor)
        self.assertEqual((mods["defense"], mods["agility"]), (15, -5))
        self.assertEqual(sets, ["steel_plate"])
        self.assertAlmostEqual(w.combat.effective_attribute(actor, "defense"), base * 1.15)
        w.unequip("hero", "helm")
        self.assertEqual(w.combat.loadout_modifiers(actor)[1], [])
        self.assertAlmostEqual(w.combat.effective_attribute(actor, "defense"), base * 1.08)
        w.combat.legacy_equipment_rules = True
        self.assertEqual(w.combat.effective_attribute(actor, "defense"), base)
        self.assertEqual(equipment_modifiers(["moonleaf_wand"] * 3)[0]["focus"],25)

    def test_repair_requires_carried_item_and_gold(self):
        w = self.world()
        gid = w.buy_starter_gear("hero", "sword")
        item = w.gear[gid]
        item.durability -= 4
        fee = repair_price(item)
        before = w.total_gold
        gold = w.actors["hero"].gold
        with self.assertRaises(ActionError):
            w.repair_gear("buyer", gid)
        receipt = w.repair_gear("hero", gid)
        self.assertEqual(receipt, {"gear_id":gid,"restored":4,"price":fee})
        self.assertEqual(w.gear[gid].durability,w.gear[gid].max_durability)
        self.assertEqual(w.actors["hero"].gold,gold-fee)
        self.assertEqual(w.total_gold,before)
        with self.assertRaises(ActionError):
            w.repair_gear("hero",gid)
        w.gear[gid].durability -= 1
        w.store_gear("hero",gid)
        with self.assertRaises(ActionError):
            w.repair_gear("hero",gid)
        w.retrieve_gear("hero",gid)
        actor = w.actors["hero"]
        w.crown_gold += actor.gold
        actor.gold = 0
        with self.assertRaises(ActionError):
            w.repair_gear("hero",gid)
        self.assertEqual(w.gear[gid].durability,w.gear[gid].max_durability-1)
        w.assert_invariants()

    def test_premium_gear_real_production_trade_and_projection(self):
        w = self.world()
        activate_attributes(w)
        w.found_company("hero","smith","weaponsmith",120)
        w.hire("hero","smith","worker",Wage(gold=3))
        w.company_set_product("hero","smith","steel_dagger")
        company = w.companies["smith"]
        company.inventory.update({"steel":1,"leather":1})
        w.shift("worker","smith")
        gid, = company.gear_ids
        self.assertEqual(w.gear[gid].kind,"steel_dagger")
        self.assertGreaterEqual(w.gear[gid].quality,20)
        self.assertEqual(company.inventory["steel"],0)
        offer = w.post_equipment_offer("hero","smith",gid,60)
        w.accept_offer("buyer","buyer",offer,1)
        w.equip("buyer",gid)
        self.assertEqual(w.combat.melee_option(w.actors["buyer"],"dagger")[:2],("Steel Dagger","secondary"))
        view = world_snapshot(w,"buyer","Buyer",{},{},{},False)
        row = next(g for g in view["gear"] if g["id"] == gid)
        self.assertEqual((row["material"],row["family"],row["repair_price"]),("Steel","Dagger",0))
        catalog = {row["id"]:row for row in view["world_items"]}
        self.assertIsNone(catalog["steel_dagger"]["lowest_buy"])
        self.assertEqual(catalog["sword"]["lowest_buy"]["price"],16)
        w.assert_invariants()

    def test_pre_phase2_save_replays_and_activates_new_rules(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)/"world.json"
            game = GameSession(path)
            game.create("Hero")
            game.world.combat.legacy_equipment_rules = True
            gid = game.action("buy_starter_gear",{"kind":"plate_armor"},"buy")
            game.action("equip",{"gear_id":gid},"equip")
            data = json.loads(path.read_text())
            data.pop("equipment_rules_after")
            path.write_text(json.dumps(data))
            restored = GameSession(path)
            self.assertEqual(restored.world.actors[PLAYER_ID].equipped,{"body":gid})
            self.assertFalse(restored.world.combat.legacy_equipment_rules)
            self.assertEqual(restored.world.combat.loadout_modifiers(restored.world.actors[PLAYER_ID])[0]["defense"],2)
