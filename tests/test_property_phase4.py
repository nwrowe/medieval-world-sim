"""Property construction, replacement, rest and backwards compatibility."""
import unittest
from realm_fixtures import charted_world, IRONVALE, CapitalStartFixture
from medieval_world_sim.catalog import CAPITAL
from medieval_world_sim.content.items import ITEMS
from medieval_world_sim.content.housing import HOMES, HOME_ORDER, FACILITIES
from medieval_world_sim.core.entities import Actor, HousingState
from medieval_world_sim.errors import ActionError
from medieval_world_sim.web.checkpoint import _encode, _decode


class PropertyPhase4Tests(CapitalStartFixture, unittest.TestCase):
    def setUp(self):
        self.w = charted_world([Actor("owner", "human", city=CAPITAL, gold=2000000)], seed=19)
        self.housing = self.w.housing_system

    @property
    def actor(self):
        return self.w.actors["owner"]

    def build(self, facility):
        for item, qty in FACILITIES[facility].materials.items():
            self.actor.inventory[item] = qty
        self.w.build_home_facility("owner", facility)

    def test_catalogue(self):
        self.assertEqual([HOMES[k].facility_slots for k in HOME_ORDER], list(range(1, 9)))
        self.assertEqual(len(HOME_ORDER), 8)
        counts = [sum(f.min_home_tier <= i for f in FACILITIES.values()) for i in range(1, 9)]
        self.assertEqual(counts[0], 3)
        self.assertEqual(counts, sorted(counts))
        for facility in FACILITIES.values():
            self.assertTrue(set(facility.materials) <= set(ITEMS))

    def test_construction_and_slots_are_atomic(self):
        self.w.buy_home("owner", "room")
        gold = self.actor.gold
        with self.assertRaises(ActionError):
            self.w.build_home_facility("owner", "comfortable_bed")
        self.assertEqual(gold, self.actor.gold)
        self.build("comfortable_bed")
        self.assertEqual(self.actor.gold, gold - FACILITIES["comfortable_bed"].price)
        self.assertTrue(all(self.actor.inventory[k] == 0 for k in FACILITIES["comfortable_bed"].materials))
        with self.assertRaises(ActionError):
            self.build("study_nook")
        with self.assertRaises(ActionError):
            self.build("stable")
        self.assertEqual(self.actor.housing.facilities, {"comfortable_bed"})

    def test_replacement_loses_facilities_not_vehicles(self):
        self.w.buy_home("owner", "cottage")
        self.build("stable")
        self.w.buy_vehicle("owner", "horse")
        self.w.select_vehicle("owner", "horse")
        self.w.rename_home("owner", "Oak Hollow")
        self.w.rest_at_home("owner")
        gold = self.actor.gold
        self.assertEqual(self.w.upgrade_home("owner", "townhouse"), 3500 - 400)
        h = self.actor.housing
        self.assertEqual(self.actor.gold, gold - 3100)
        self.assertEqual(h.facilities, set())
        self.assertEqual(h.facility_investments, {})
        self.assertEqual(h.vehicles, {"horse"})
        self.assertIsNone(h.active_vehicle)
        self.assertEqual(h.name, "")
        self.assertGreater(self.housing.rest_view(self.actor)["cooldown_remaining"], 0)
        with self.assertRaises(ActionError):
            self.w.select_vehicle("owner", "horse")
        self.build("stable")
        self.w.select_vehicle("owner", "horse")
        self.w.assert_invariants()

    def test_rested_cooldown_and_effort(self):
        self.w.rent_tavern_room("owner")
        self.assertEqual(self.housing.rest_view(self.actor)["effort_remaining"], 14)
        self.w.buy_home("owner", "room")
        self.build("comfortable_bed")
        with self.assertRaises(ActionError):
            self.w.rest_at_home("owner")
        self.assertEqual(self.housing.combat_training_bonuses(self.actor, 16), [5]*14+[0]*2)
        self.assertEqual(self.housing.rest_view(self.actor)["status"], "Unrested")
        self.w.advance(1440)
        self.w.rest_at_home("owner")
        rest = self.housing.rest_view(self.actor)
        self.assertEqual(rest["effort_remaining"], 28)
        self.assertEqual(rest["recovery_remaining"], 60)
        self.assertEqual(self.housing.training_xp(self.actor, 10, "combat"), 10)
        self.assertEqual(self.housing.rest_view(self.actor)["effort_remaining"], 28)
        self.assertEqual(self.housing.training_xp(self.actor, 20, "magic:alchemy"), 21)
        self.assertEqual(self.housing.rest_view(self.actor)["effort_remaining"], 27)
        self.w.advance(1440)
        self.assertEqual(self.housing.rest_view(self.actor)["bonus_pct"], 0)

    def test_facility_bonus_local_and_course_duration(self):
        self.w.buy_home("owner", "estate")
        self.build("training_courtyard")
        self.build("library")
        self.assertEqual(self.housing.combat_training_bonuses(self.actor, 1), [10])
        self.assertEqual(self.housing.academic_discount(self.actor), 10)
        self.actor.city = IRONVALE
        self.actor.discovered_cities.add(IRONVALE)
        self.assertEqual(self.housing.combat_training_bonuses(self.actor, 1), [0])
        self.assertEqual(self.housing.academic_discount(self.actor), 0)

    def test_actual_training_uses_rest_per_set(self):
        from medieval_world_sim.content.combat_attributes import activate_attributes, scaled_training
        activate_attributes(self.w)
        self.w.buy_home("owner", "cottage")
        self.build("training_courtyard")
        self.w.rest_at_home("owner")
        h = self.actor.housing
        h.rested_effort = 2
        base = self.actor.progression.strength
        expected = scaled_training(base, 0, 20, bonus_pcts=[15,15,10,10])
        self.w.train_combat("owner", "strength", 20)
        self.assertEqual((self.actor.progression.strength, self.actor.progression.training_remainders["strength"]), expected)
        self.assertEqual(self.actor.housing.rested_effort, 0)

    def test_recovery_does_not_stack_with_tavern(self):
        self.w.buy_home("owner", "townhouse")
        self.build("comfortable_bed")
        self.build("infirmary")
        self.w.rest_at_home("owner")
        self.w.rent_tavern_room("owner")
        self.actor.stamina = 0
        self.actor.hp = 1
        from medieval_world_sim.systems.travel import STAMINA_REGEN_MINUTES
        self.w.advance(STAMINA_REGEN_MINUTES)
        self.assertEqual(self.actor.stamina, 2)
        self.assertEqual(self.actor.housing.rested_effort, 36)
        self.assertEqual(self.actor.housing.home_health_until, 90)

    def test_old_checkpoint_preserves_value_and_facilities(self):
        raw = _encode(HousingState(city=CAPITAL, tier="cottage", facilities={"stable"}))
        raw["values"] = {k:v for k,v in raw["values"].items() if k in
                         {"city","tier","facilities","vehicles","active_vehicle","xp_remainders"}}
        migrated = _decode(raw)
        self.assertEqual(migrated.purchase_value,350)
        self.assertEqual(migrated.facility_investments,{"stable":180})
        self.assertEqual(migrated.rested_effort,0)
        self.assertEqual(_decode(_encode(migrated)), migrated)

    def test_old_journal_cutover_and_new_checkpoint(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from medieval_world_sim.web.multiplayer import MultiplayerGame
        with TemporaryDirectory() as temp:
            path = Path(temp) / "property.sqlite"
            game = MultiplayerGame(path, require_invites=False, dev_fast_forward=True, npc_enabled=False)
            try:
                uid = game.register("resident", "secure test password", "Resident")
                game.world.housing_system.legacy_property_rules = True
                game.action(uid, "buy_home", {"tier":"room"}, "legacy-house")
                game.db.execute("DELETE FROM world_meta WHERE name='property_rules_after'")
            finally:
                game.close()
            game = MultiplayerGame(path, require_invites=False, dev_fast_forward=True, npc_enabled=False)
            try:
                self.assertEqual(game.world.actors[uid].housing.purchase_value, 90)
                self.assertEqual(game.world.actors[uid].gold, 150)
                game.action(uid, "rest_at_home", {}, "new-rest")
                game.action(uid, "rename_home", {"name":"Hearth"}, "new-name")
                game.create_checkpoint()
            finally:
                game.close()
            game = MultiplayerGame(path, require_invites=False, dev_fast_forward=True, npc_enabled=False)
            try:
                self.assertEqual(game.world.actors[uid].housing.name, "Hearth")
                self.assertEqual(game.snapshot(uid)["player"]["rested"]["effort_remaining"], 18)
            finally:
                game.close()


if __name__ == "__main__":
    unittest.main()
