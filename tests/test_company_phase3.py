"""Regional businesses, role skills, proprietor shifts and horse training."""
from realm_fixtures import CapitalStartFixture
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from medieval_world_sim.catalog import CAPITAL, CITIES, GEOGRAPHY_FINGERPRINT
from medieval_world_sim.core.engine import WorldEngine
from medieval_world_sim.core.entities import Actor, Wage, WorkStats, Company
from medieval_world_sim.core.state import WorldState
from medieval_world_sim.errors import ActionError
from medieval_world_sim.systems.companies import HORSE_TRAINING_COOLDOWN, BOOKING_LIFETIME
from medieval_world_sim.web.economy_projection import economy_projection
from medieval_world_sim.web.multiplayer import MultiplayerGame
from medieval_world_sim.web import checkpoint, ledger


class CompanyPhase3Tests(CapitalStartFixture, TestCase):
    def world(self, industry="forge", city=CAPITAL):
        w = WorldEngine([Actor(actor, "human", city=city, gold=600)
                         for actor in ("owner","worker","client","other")])
        w.found_company("owner","business",industry,100)
        return w

    def test_regional_proprietor_produces_and_gains_skill_without_minting_gold(self):
        city = next(city for city in CITIES if city != CAPITAL)
        w = self.world(city=city)
        company = w.companies["business"]
        self.assertEqual(company.city,city)
        company.inventory.update({"steel":1,"timber":1})
        gold = w.total_gold
        w.company_owner_shift("owner","business")
        self.assertEqual(company.shifts_completed,1)
        self.assertEqual(w.actors["owner"].work.experience["forge"],1)
        self.assertEqual(w.actors["owner"].work.role_experience["forge:owner"],1)
        self.assertEqual(w.gear[company.gear_ids[0]].kind,"sword")
        self.assertEqual(w.total_gold,gold)
        with self.assertRaises(ActionError):
            w.company_owner_shift("other","business")
        with self.assertRaises(ActionError):
            w.company_owner_shift("owner","business")
        self.assertEqual(GEOGRAPHY_FINGERPRINT,"ed41ec37c9f7431668be644c92e089342850ff3145a5f3c85f792ed68b921b9e")

    def test_role_progression_and_reassignment_preserves_prior_skill(self):
        w = self.world()
        w.hire("owner","business","worker",Wage(gold=3))
        w.companies["business"].inventory.update({"steel":2,"timber":2})
        w.shift("worker","business")
        w.advance(60)
        w.company_promote("owner","business","worker","1")
        w.shift("worker","business")
        self.assertEqual(w.actors["worker"].work.role_experience,{"forge:0":1,"forge:1":1})
        self.assertEqual(w.actors["worker"].work.experience["forge"],2)
        self.assertEqual(w.actors["worker"].gold,606)
        self.assertEqual(w.companies["business"].employees["worker"].gold,3)
        view = economy_projection(w,"worker",{})
        self.assertEqual(view["jobs"][0]["position"],"Bellows keeper")
        self.assertEqual(view["jobs"][0]["role_xp"],1)
        self.assertFalse(view["jobs"][0]["can_shift"])
        with self.assertRaises(ActionError):
            w.company_promote("other","business","worker","2")

    def test_training_real_labor_payment_and_feed_without_rider_xp(self):
        w = self.world("horse_trainer")
        w.hire("owner","business","worker",Wage(gold=3))
        w.buy_racehorse("client","moor_pony")
        gold = w.actors["client"].gold
        w.stable_book_training("client","business","moor_pony",12)
        self.assertEqual(w.actors["client"].gold,gold)
        with self.assertRaises(ActionError):
            w.shift("worker","business")
        company = w.companies["business"]
        company.inventory.update({"grain":2,"vegetables":2})
        w.stable_set_price("owner","business",25)
        w.shift("worker","business")
        self.assertEqual(company.gold,109)
        self.assertEqual(w.actors["client"].gold,gold-12)
        self.assertEqual(w.actors["worker"].gold,603)
        self.assertEqual(w.state.horse_xp[("client","moor_pony")],2)
        self.assertEqual(w.state.riding_xp.get("client",0),0)
        self.assertEqual(company.inventory["grain"],1)
        self.assertEqual(company.daily_revenue,12)
        self.assertEqual(w.actors["worker"].work.role_experience["horse_trainer:0"],1)
        self.assertEqual(w.companies_system.training_remaining("client"),HORSE_TRAINING_COOLDOWN)
        self.assertNotIn("client",w.state.stable_orders)
        with self.assertRaises(ActionError):
            w.stable_book_training("client","business","moor_pony",25)
        w.assert_invariants()

    def test_booking_cancellation_sale_expiry_and_privacy(self):
        w = self.world("horse_trainer")
        w.buy_racehorse("client","moor_pony")
        with self.assertRaises(ActionError):
            w.stable_book_training("client","business","moor_pony",1)
        w.stable_book_training("client","business","moor_pony",12)
        self.assertIsNone(economy_projection(w,"other",{})["stable_training"]["booking"])
        self.assertTrue(economy_projection(w,"client",{})["stable_training"]["booking"])
        w.stable_cancel_training("client")
        w.stable_book_training("client","business","moor_pony",12)
        w.advance(BOOKING_LIFETIME)
        self.assertIsNone(w.companies_system.active_booking("client"))
        w.stable_book_training("client","business","moor_pony",12)
        w.sell_racehorse("client","moor_pony")
        self.assertNotIn("client",w.state.stable_orders)
        w.buy_racehorse("client","moor_pony")
        w.stable_book_training("client","business","moor_pony",12)
        w.company_dissolve("owner","business")
        self.assertNotIn("client",w.state.stable_orders)
        w.assert_invariants()

    def test_manufactured_player_sales_count_as_revenue(self):
        w = self.world()
        w.companies["business"].inventory.update({"steel":1,"timber":1})
        w.company_owner_shift("owner","business")
        company = w.companies["business"]
        offer = w.post_equipment_offer("owner","business",company.gear_ids[0],30)
        w.accept_offer("client","client",offer,1)
        self.assertEqual((company.daily_units_sold,company.daily_revenue),(1,30))

    def test_old_checkpoint_models_default_additive_fields(self):
        for model, keys in [(WorkStats(),("role_experience",)),
                            (Company("firm","owner","forge"),("training_price",)),
                            (self.world().state,("stable_orders","stable_last_training"))]:
            node = checkpoint._encode(model)
            for key in keys:
                node["values"].pop(key)
            decoded = checkpoint._decode(node)
            for key in keys:
                self.assertEqual(getattr(decoded,key),getattr(model,key))

    def test_multiplayer_booking_checkpoint_and_tail_replay(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)/"test.sqlite3"
            game = MultiplayerGame(path,require_invites=False,dev_fast_forward=True,npc_enabled=False)
            try:
                owner = game.register("owner","secure test password","Owner")
                client = game.register("client","secure test password","Client")
                game.action(owner,"found_named_company",{"name":"Training House","industry":"horse_trainer","investment":60},"found")
                for item in ("grain","vegetables"):
                    game.action(owner,"regional_buy",{"item":item,"quantity":1},"buy-"+item)
                    game.action(owner,"company_deposit_goods",{"company_id":"training_house","item":item,"quantity":1},"stock-"+item)
                game.action(client,"buy_racehorse",{"breed":"moor_pony"},"horse")
                game.action(client,"stable_book_training",{"company_id":"training_house","breed":"moor_pony","price":12},"book")
                game.create_checkpoint()
                game.action(owner,"company_owner_shift",{"company_id":"training_house"},"train")
                expected = game.world.state.horse_xp.copy()
                game.close()
                game = MultiplayerGame(path,require_invites=False,dev_fast_forward=True,npc_enabled=False)
                self.assertEqual(game.world.state.horse_xp,expected)
                self.assertFalse(game.world.state.stable_orders)
                self.assertEqual(game.world.actors[owner].work.role_experience["horse_trainer:owner"],1)
                ledger.verify(game)
            finally:
                game.close()

    def test_dismissal_revocation_and_skill_retention(self):
        w = self.world()
        w.offer_job_position("owner","business","worker",3,"0")
        with self.assertRaises(ActionError):
            w.company_revoke_offer("other","business","worker")
        w.company_revoke_offer("owner","business","worker")
        w.offer_job_position("owner","business","worker",3,"0")
        w.accept_job("worker","business")
        w.companies["business"].inventory.update({"steel":1,"timber":1})
        w.shift("worker","business")
        with self.assertRaises(ActionError):
            w.company_dismiss("other","business","worker")
        w.company_dismiss("owner","business","worker")
        self.assertNotIn("worker",w.companies["business"].employees)
        self.assertEqual(w.actors["worker"].work.role_experience["forge:0"],1)
        self.assertEqual(w.actors["worker"].gold,603)
        self.assertEqual(economy_projection(w,"worker",{})["career_experience"],
                         [{"industry":"forge","role":"Forge striker","xp":1}])

    def test_pre_phase3_journal_uses_legacy_shift_rules(self):
        with TemporaryDirectory() as directory:
            path=Path(directory)/"old.sqlite3"
            game=MultiplayerGame(path,require_invites=False,dev_fast_forward=True,npc_enabled=False)
            try:
                owner=game.register("owner","secure test password","Owner")
                worker=game.register("worker","secure test password","Worker")
                game.world.companies_system.legacy_career_rules=True
                game.action(owner,"found_named_company",{"name":"Old Bakery","industry":"bakery","investment":60},"found")
                game.action(owner,"offer_job_position",{"company_id":"old_bakery","worker_id":worker,"gold":3,"position_id":"0"},"offer")
                game.action(worker,"accept_job",{"company_id":"old_bakery"},"accept")
                game.action(owner,"regional_buy",{"item":"grain","quantity":2},"buy")
                game.action(owner,"company_deposit_goods",{"company_id":"old_bakery","item":"grain","quantity":2},"stock")
                game.action(worker,"shift",{"company_id":"old_bakery"},"shift")
                old_gold=game.world.actors[worker].gold
                game.db.execute("DELETE FROM world_meta WHERE name='career_rules_after'")
                game.db.commit()
            finally:
                game.close()
            restored=MultiplayerGame(path,require_invites=False,dev_fast_forward=True,npc_enabled=False)
            try:
                self.assertEqual(restored.world.actors[worker].gold,old_gold)
                self.assertEqual(restored.world.actors[worker].work.experience["bakery"],1)
                self.assertEqual(restored.world.actors[worker].work.role_experience,{})
                self.assertFalse(restored.world.companies_system.legacy_career_rules)
                ledger.verify(restored)
            finally:
                restored.close()
