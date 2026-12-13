"""Phase I item sources, manufacturing, recovery, market evidence and replay."""
from realm_fixtures import CapitalStartFixture
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from medieval_world_sim.content.items import ITEMS, NEW_GOODS, FINDS, PRODUCTS
from medieval_world_sim.content.industry import GOODS, RAW_RESOURCES, INDUSTRY_PRODUCTS
from medieval_world_sim.content.catalog import GEOGRAPHY, GEOGRAPHY_FINGERPRINT
from medieval_world_sim.core.engine import WorldEngine
from medieval_world_sim.core.entities import Actor, Wage
from medieval_world_sim.core.exploration import reveal
from medieval_world_sim.equipment import GEAR
from medieval_world_sim.errors import ActionError
from medieval_world_sim.systems.consumables import CONSUMABLE_EFFECTS
from medieval_world_sim.systems.cooldowns import FOOD_MINUTES, POTION_MINUTES
from medieval_world_sim.web.projection import world_snapshot
from medieval_world_sim.web.session import GameSession
from medieval_world_sim.web.multiplayer import MultiplayerGame
from test_wilderness_phase1 import walk_to_site, suitable_site


class WorldItemTests(CapitalStartFixture, TestCase):
    def world(self):
        return WorldEngine([Actor("owner", "human", gold=600),
                            Actor("worker", "human", gold=100),
                            Actor("buyer", "human", gold=100)])

    def catalog(self, w, actor="buyer"):
        view = world_snapshot(w, actor, actor, {}, {}, {}, False)
        return {item["id"]: item for item in view["world_items"]}

    def test_item_catalog_has_real_sources_and_unchanged_geography(self):
        self.assertEqual(set(ITEMS), set(GOODS))
        self.assertGreaterEqual(len(GOODS | set(GEAR)), 100)
        self.assertEqual(GEOGRAPHY_FINGERPRINT, "ed41ec37c9f7431668be644c92e089342850ff3145a5f3c85f792ed68b921b9e")
        self.assertEqual(len(RAW_RESOURCES), 9)
        available = set(RAW_RESOURCES)
        for kind, rows in FINDS.items():
            self.assertTrue(any(s.kind == kind for s in GEOGRAPHY.sites))
            for item, weight, *_ in rows:
                self.assertGreater(weight, 0)
                available.add(item)
        pending = list(PRODUCTS)
        # Verify every new product can be reached from a current-game source;
        # legacy processed goods have their original working recipes.
        available.update(set(GOODS)-NEW_GOODS)
        while pending:
            ready = [row for row in pending if set(row[2]) <= available]
            self.assertTrue(ready, "Unreachable ingredient or circular recipe")
            for industry, item, inputs, qty, *_ in ready:
                self.assertEqual(INDUSTRY_PRODUCTS[industry][item].outputs, {item:qty})
                available.add(item)
                pending.remove((industry, item, inputs, qty, *_))
        self.assertTrue(NEW_GOODS <= available)
        self.assertEqual(set(CONSUMABLE_EFFECTS), set(FOOD_MINUTES) | set(POTION_MINUTES))
        self.assertTrue(all(spec.description and spec.source and spec.use for spec in ITEMS.values()))

    def test_find_is_distinct_from_gathering_and_respects_capacity(self):
        w = self.world()
        site = next(s for s in w.geography.sites if s.kind == "sunken_crypt")
        owner = w.actors["owner"]
        owner.wilderness_hex = (site.x,site.y)
        reveal(w, owner, owner.wilderness_hex)
        # Force a successful roll, special-find roll, and first weighted item.
        w._private_rng_key = b"test key"
        with patch("medieval_world_sim.systems.wilderness.hmac.digest", return_value=bytes(32)):
            result = w.investigate_site("owner",site.id,"survey")
        self.assertEqual(result["item"], "grave_moss")
        self.assertEqual(result["quantity"],1)
        self.assertEqual(owner.inventory["grave_moss"],1)
        with self.assertRaises(ActionError):
            w.wilderness_gather("owner","grave_moss",1)
        with self.assertRaisesRegex(ActionError, "cooldown"):
            w.investigate_site("owner",site.id,"survey")
        w.assert_invariants()

    def test_production_and_trade_use_real_assets(self):
        w=self.world()
        w.found_company("owner","remedies","apothecary",120)
        w.hire("owner","remedies","worker",Wage(gold=3))
        w.company_set_product("owner","remedies","moonleaf_tonic")
        company = w.companies["remedies"]
        company.inventory.update({"moonleaf":1,"herbs":1})
        w.shift("worker","remedies")
        self.assertEqual(company.inventory["moonleaf"],0)
        self.assertEqual(company.inventory["moonleaf_tonic"],1)
        self.assertEqual(w.actors["worker"].gold,103)
        offer = w.post_offer("owner","remedies","moonleaf_tonic",1,25)
        self.assertIsNone(self.catalog(w)["moonleaf_tonic"]["market_value"])
        self.assertEqual(self.catalog(w)["moonleaf_tonic"]["market_ask"]["price"],25)
        w.accept_offer("buyer","buyer",offer,1)
        buyer = w.actors["buyer"]
        self.assertEqual(buyer.inventory["moonleaf_tonic"],1)
        row = self.catalog(w)["moonleaf_tonic"]
        self.assertEqual((row["market_value"],row["market_sales"],row["market_volume"]),(25,1,1))
        self.assertIsNone(row["market_ask"])
        buyer.magic.mana=0
        w.consume("buyer","moonleaf_tonic")
        self.assertEqual(buyer.magic.mana,buyer.magic.max_mana)
        self.assertEqual(buyer.inventory["moonleaf_tonic"],0)
        self.assertEqual(w.total_gold,w.initial_gold)
        w.assert_invariants()

    def test_prices_are_weighted_sales_not_asks_or_self_sales(self):
        w = self.world()
        w.actors["owner"].inventory["old_coin"] = 8
        offer = w.post_offer("owner","owner","old_coin",5,10)
        w.accept_offer("buyer","buyer",offer,2)
        self.assertEqual(self.catalog(w)["old_coin"]["market_value"],10)
        w.accept_offer("buyer","buyer",offer,1)
        offer2 = w.post_offer("owner","owner","old_coin",2,20)
        w.accept_offer("buyer","buyer",offer2,1)
        with self.assertRaises(ActionError):
            w.accept_offer("owner","owner",offer2,1)
        row = self.catalog(w)["old_coin"]
        self.assertEqual((row["market_value"],row["market_sales"],row["market_volume"]),(12.5,3,4))
        self.assertEqual(row["market_ask"]["price"],10)
        self.assertIsNone(self.catalog(w)["oathbound_armor"]["lowest_buy"])
        # Transaction-aware rebuild produces identical evidence.
        w._history_index._reset(None)
        self.assertEqual(self.catalog(w)["old_coin"],row)

    def test_new_investigation_replays(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"world.json"
            game=GameSession(path)
            with patch("medieval_world_sim.web.session.secrets.randbelow", return_value=0):
                game.create("Explorer")
            site=suitable_site(game.world)
            from medieval_world_sim.web.session import PLAYER_ID
            walk_to_site(lambda a,p,r:game.action(a,p,r),lambda m,r:game.advance(m),game.world,PLAYER_ID,site)
            # Find a naturally successful investigation, without mocking RNG
            # during recording so the replay must reproduce the result.
            found = game.action("investigate_site",{"site_id":site.id,"approach":"survey"},"first")
            self.assertEqual(found["item"], "rock_salt")
            restored=GameSession(path)
            self.assertEqual(restored.world.state.site_attempts,game.world.state.site_attempts)
            self.assertEqual(restored.world.actors[PLAYER_ID].inventory,game.world.actors[PLAYER_ID].inventory)


    def test_multiplayer_old_journal_cutover_preserves_old_outcomes(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"world.sqlite3"
            game = MultiplayerGame(path,require_invites=False,dev_fast_forward=True,npc_enabled=False)
            try:
                actor = game.register("explorer","correct horse battery staple","Explorer")
                site = suitable_site(game.world)
                walk_to_site(lambda a,p,r:game.action(actor,a,p,r),
                             lambda m,r:game.advance(actor,m,r),game.world,actor,site)
                game.world.wilderness.legacy_item_finds = True
                game.action(actor,"investigate_site",{"site_id":site.id,"approach":"survey"},"old-find")
                old = game.world.state.site_attempts[actor][site.id]
                inventory = dict(game.world.actors[actor].inventory)
                game.db.execute("DELETE FROM world_meta WHERE name='item_finds_after'")
                game.db.commit()
            finally:
                game.close()
            restored = MultiplayerGame(path,require_invites=False,dev_fast_forward=True,npc_enabled=False)
            try:
                self.assertEqual(restored.world.state.site_attempts[actor][site.id],old)
                self.assertEqual(restored.world.actors[actor].inventory,inventory)
                self.assertFalse(restored.world.wilderness.legacy_item_finds)
            finally:
                restored.close()
