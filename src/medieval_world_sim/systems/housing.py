"""Housing ownership, local training and actual road transport.

No artificial rent income, teleporting vehicles or free transportation. The
treasury receives purchases; vehicle speeds only affect road journeys.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..catalog import CITIES
from ..content.housing import (HOMES, HOME_ORDER, FACILITIES, VEHICLES,
                              LEGACY_HOME_PRICES, LEGACY_HOME_BONUSES, LEGACY_FACILITY_PRICES)
from ..errors import ActionError
from ..core.transactions import transfer_gold

BASE_TRAVEL_CARGO = 12
REST_COOLDOWN = 1440
REST_DURATION = 1440


@dataclass(frozen=True)
class HousingView:
    city: str | None
    tier: str | None
    training_bonus_pct: int
    facilities: tuple[str, ...]
    vehicles: tuple[str, ...]
    active_vehicle: str | None
    travel_cargo_limit: int
    name: str
    facility_slots: int
    trade_in: int


class HousingSystem:
    def __init__(self, world):
        self.world = world
        self.legacy_property_rules = False

    def view(self, actor_id: str) -> HousingView:
        state = self.world._actor(actor_id).housing
        bonus = LEGACY_HOME_BONUSES.get(state.tier, 0) if self.legacy_property_rules else 0
        cargo = VEHICLES[state.active_vehicle].travel_cargo_limit if state.active_vehicle else BASE_TRAVEL_CARGO
        return HousingView(state.city, state.tier, bonus, tuple(sorted(state.facilities)),
                           tuple(sorted(state.vehicles)), state.active_vehicle, cargo, state.name,
                           HOMES[state.tier].facility_slots if state.tier else 0,
                           state.purchase_value // 2)

    def buy_home(self, actor_id: str, tier: str) -> int:
        actor = self.world._actor(actor_id)
        city = self.world._at_city(actor)
        if tier not in HOMES:
            raise ActionError("Unknown home type")
        if actor.housing.tier is not None:
            raise ActionError("Already own a home: upgrade the existing home")
        price = LEGACY_HOME_PRICES[tier] if self.legacy_property_rules else HOMES[tier].price
        transfer_gold(self.world, actor, None, price)
        actor.housing.city = city
        actor.housing.tier = tier
        actor.housing.purchase_value = price
        self.world._emit("home_purchased", actor_id, city, tier, price)
        return price

    def upgrade_home(self, actor_id: str, tier: str) -> int:
        actor = self.world._actor(actor_id)
        if tier not in HOMES:
            raise ActionError("Unknown home type")
        state = actor.housing
        city = self.world._at_city(actor)
        if state.tier is None:
            raise ActionError("You do not own a home")
        previous = state.tier
        if self.legacy_property_rules:
            if city != state.city or HOME_ORDER.index(tier) <= HOME_ORDER.index(previous):
                raise ActionError("Home upgrade must raise tier at your existing home")
            cost = LEGACY_HOME_PRICES[tier] - LEGACY_HOME_PRICES[previous]
            transfer_gold(self.world, actor, None, cost)
            state.tier = tier
            state.purchase_value = LEGACY_HOME_PRICES[tier]
            self.world._emit("home_upgraded", actor_id, city, previous, tier, cost)
            return cost
        if HOME_ORDER.index(tier) < HOME_ORDER.index(previous) or (tier == previous and city == state.city):
            raise ActionError("Choose a higher tier or relocate to another city")
        cost = HOMES[tier].price - state.purchase_value // 2
        transfer_gold(self.world, actor, None, cost)
        old_city = state.city
        state.city, state.tier = city, tier
        state.purchase_value = HOMES[tier].price
        state.name = ""
        state.facilities.clear()
        state.facility_investments.clear()
        state.active_vehicle = None
        self.world._emit("home_replaced", actor_id, old_city, city, previous, tier, cost)
        return cost

    def build_facility(self, actor_id: str, facility: str) -> int:
        actor = self.world._actor(actor_id)
        state = actor.housing
        if facility not in FACILITIES:
            raise ActionError("Unknown housing facility")
        if state.tier is None or self.world._at_city(actor) != state.city:
            raise ActionError("Build facilities at your owned home")
        if facility in state.facilities:
            raise ActionError("Facility already built")
        if HOME_ORDER.index(state.tier) + 1 < FACILITIES[facility].min_home_tier:
            raise ActionError("Home tier cannot support that facility")
        spec = FACILITIES[facility]
        if len(state.facilities) >= HOMES[state.tier].facility_slots:
            raise ActionError("All facility slots are occupied")
        price = LEGACY_FACILITY_PRICES[facility] if self.legacy_property_rules else spec.price
        materials = {} if self.legacy_property_rules else spec.materials
        if any(actor.inventory.get(item, 0) < quantity for item, quantity in materials.items()):
            raise ActionError("You lack construction supplies")
        transfer_gold(self.world, actor, None, price)
        for item, quantity in materials.items():
            actor.inventory[item] -= quantity
        state.facilities.add(facility)
        state.facility_investments[facility] = price
        self.world._emit("home_facility_built", actor_id, facility, price)
        return price

    def buy_vehicle(self, actor_id: str, vehicle: str) -> int:
        actor = self.world._actor(actor_id)
        state = actor.housing
        if vehicle not in VEHICLES:
            raise ActionError("Unknown vehicle")
        if state.tier is None or self.world._at_city(actor) != state.city:
            raise ActionError("Purchase and store vehicles at your home")
        if vehicle in state.vehicles:
            raise ActionError("Vehicle already owned")
        if VEHICLES[vehicle].facility not in state.facilities:
            raise ActionError("Required transportation facility not built")
        price = VEHICLES[vehicle].price
        transfer_gold(self.world, actor, None, price)
        state.vehicles.add(vehicle)
        self.world._emit("vehicle_purchased", actor_id, vehicle, price)
        return price

    def select_vehicle(self, actor_id: str, vehicle: str | None) -> None:
        actor = self.world._actor(actor_id)
        state = actor.housing
        if state.tier is None or self.world._at_city(actor) != state.city:
            raise ActionError("Vehicles must be taken from or parked at home")
        if vehicle is not None and vehicle not in state.vehicles:
            raise ActionError("Vehicle not owned")
        if vehicle is not None and VEHICLES[vehicle].facility not in state.facilities:
            raise ActionError("Build the required facility at your new home first")
        if state.active_vehicle == vehicle:
            return
        state.active_vehicle = vehicle
        self.world._emit("vehicle_selected", actor_id, vehicle)

    def travel_cargo_limit(self, actor) -> int:
        return (VEHICLES[actor.housing.active_vehicle].travel_cargo_limit
                if actor.housing.active_vehicle else BASE_TRAVEL_CARGO)

    def road_minutes(self, actor, base_minutes: int) -> int:
        """Use integer ceiling, preserving at least one minute for every road trip."""
        vehicle = actor.housing.active_vehicle
        percent = VEHICLES[vehicle].road_time_percent if vehicle else 100
        return max(1, (base_minutes * percent + 99) // 100)

    def local_facilities(self, actor):
        h = actor.housing
        return h.facilities if h.city == actor.city and actor.destination is None and actor.wilderness_hex is None else set()

    def rest_view(self, actor):
        h = actor.housing
        now = self.world.minute
        active = h.rested_until > now and h.rested_effort > 0
        cooldown = max(0, h.last_rest_minute + REST_COOLDOWN - now) if h.last_rest_minute is not None else 0
        return {"status": ("Rejuvenated" if h.rested_bonus_pct >= 15 else "Well Rested" if h.rested_bonus_pct >= 10 else "Rested") if active else "Unrested",
                "bonus_pct": h.rested_bonus_pct if active else 0,
                "effort_remaining": h.rested_effort if active else 0,
                "remaining_minutes": max(0, h.rested_until - now) if active else 0,
                "cooldown_remaining": cooldown,
                "recovery_remaining": max(0, h.home_recovery_until - now),
                "health_recovery_remaining": max(0, h.home_health_until - now),
                "mana_recovery_remaining": max(0, h.home_mana_until - now)}

    def _grant_rest(self, actor, bonus, effort):
        h = actor.housing
        now = self.world.minute
        if self.legacy_property_rules or self.rest_view(actor)["cooldown_remaining"]:
            return False
        h.last_rest_minute = now
        h.rested_until = now + REST_DURATION
        h.rested_bonus_pct = bonus
        h.rested_effort = effort
        return True

    def tavern_rest(self, actor):
        return self._grant_rest(actor, 5, 14)

    def rest_at_home(self, actor_id):
        actor = self.world._actor(actor_id)
        h = actor.housing
        if h.tier is None or self.world._at_city(actor) != h.city:
            raise ActionError("Return to your home to rest")
        if self.world.caravans.battle_for(actor_id) or any(actor_id in (d.attacker_id, d.defender_id, *d.assistants) for d in self.world.state.duels.values()) or actor_id in self.world.state.gauntlets:
            raise ActionError("Finish combat before resting")
        spec = HOMES[h.tier]
        effort = spec.rested_effort + 10 * sum(f in h.facilities for f in ("comfortable_bed", "grand_hall"))
        if not self._grant_rest(actor, spec.rested_bonus_pct, effort):
            raise ActionError("You can refresh your rested condition once every 24 game hours")
        duration = 30 + (30 if "comfortable_bed" in h.facilities else 0)
        h.home_recovery_until = self.world.minute + duration
        h.home_health_until = h.home_recovery_until + (30 if "infirmary" in h.facilities else 0)
        h.home_mana_until = h.home_recovery_until + (30 if "enchanted_chamber" in h.facilities else 0)
        self.world._emit("home_rested", actor_id, h.city, spec.rested_bonus_pct, effort)
        return self.rest_view(actor)

    def rename_home(self, actor_id, name):
        actor = self.world._actor(actor_id)
        h = actor.housing
        if not h.tier or self.world._at_city(actor) != h.city:
            raise ActionError("Visit your home to rename it")
        if not isinstance(name, str) or len(name.strip()) > 40 or any(not c.isprintable() for c in name):
            raise ActionError("Choose a property name of up to 40 characters")
        h.name = name.strip()
        self.world._emit("home_renamed", actor_id, h.name)

    def _consume_rest(self, actor):
        if self.legacy_property_rules:
            return 0
        h = actor.housing
        if h.rested_until <= self.world.minute or h.rested_effort <= 0:
            return 0
        h.rested_effort -= 1
        return h.rested_bonus_pct

    def combat_training_bonuses(self, actor, sets):
        if self.legacy_property_rules:
            return [0] * sets
        local = 10 if "training_courtyard" in self.local_facilities(actor) else 0
        return [local + self._consume_rest(actor) for _ in range(sets)]

    def academic_discount(self, actor):
        f = self.local_facilities(actor)
        if self.legacy_property_rules:
            return 0
        return 15 if "private_academy" in f else 10 if "library" in f else 0

    def training_xp(self, actor, base: int, domain: str) -> int:
        if type(base) is not int or base < 0 or not isinstance(domain, str) or not domain:
            raise ValueError("Invalid training XP award")
        if not base:
            return base
        h = actor.housing
        if self.legacy_property_rules:
            if not h.tier or actor.city != h.city or actor.destination is not None:
                return base
            bonus = LEGACY_HOME_BONUSES[h.tier]
        else:
            f = self.local_facilities(actor)
            if domain.startswith("work:"):
                bonus = 10 if "workshop" in f else 5 if "workbench" in f else 0
            elif domain.startswith("magic"):
                bonus = 10 if "arcane_study" in f else 5 if "study_nook" in f else 0
            else:
                return base
            bonus += self._consume_rest(actor)
        if not bonus:
            return base
        extra, h.xp_remainders[domain] = divmod(h.xp_remainders.get(domain, 0) + base * bonus, 100)
        return base + extra

    @staticmethod
    def assert_valid(actor) -> None:
        h = actor.housing
        if (h.tier is None) != (h.city is None):
            raise AssertionError("Housing tier without city or vice versa")
        if h.city is not None and h.city not in CITIES:
            raise AssertionError("Unknown housing city")
        if h.tier is not None and h.tier not in HOMES:
            raise AssertionError("Unknown housing tier")
        if (not isinstance(h.facilities, set) or
                any(facility not in FACILITIES for facility in h.facilities) or
                not isinstance(h.vehicles, set) or
                any(vehicle not in VEHICLES for vehicle in h.vehicles)):
            raise AssertionError("Unknown housing facility or vehicle")
        if h.tier is None and (h.facilities or h.vehicles or h.active_vehicle):
            raise AssertionError("Unowned housing assets")
        for facility in h.facilities:
            if HOME_ORDER.index(h.tier) + 1 < FACILITIES[facility].min_home_tier:
                raise AssertionError("Facility incompatible with home")
        if h.tier and len(h.facilities) > HOMES[h.tier].facility_slots:
            raise AssertionError("Too many facilities")
        if h.active_vehicle in VEHICLES and VEHICLES[h.active_vehicle].facility not in h.facilities:
            raise AssertionError("Active vehicle missing its home facility")
        if not set(h.facility_investments) <= h.facilities or any(type(v) is not int or v < 0 for v in h.facility_investments.values()):
            raise AssertionError("Invalid facility investment")
        if h.purchase_value < 0 or not 0 <= h.rested_effort <= 66 or h.rested_bonus_pct not in (0, 5, 10, 15):
            raise AssertionError("Invalid property or rested state")
        if h.active_vehicle is not None and h.active_vehicle not in h.vehicles:
            raise AssertionError("Active vehicle not owned")
        if any(not isinstance(k, str) or not k or type(v) is not int or not 0 <= v < 100
               for k, v in h.xp_remainders.items()):
            raise AssertionError("Corrupt fractional training XP")
