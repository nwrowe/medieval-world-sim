"""Five-city authoritative experiment independent of the original single-town baseline.

All human/NPC actions share one validation path. Listing goods escrows them at
the market, preventing double sale and remote-teleportation exploits.
Game rules are shared by local single-player and multiplayer adapters.
"""
from __future__ import annotations


from ..catalog import CAPITAL, CITIES, GOODS, GEOGRAPHY
from ..errors import ActionError
from ..equipment import GEAR, GearItem
from ..content.equipment_specs import STEEL_ARMOR, OATHBOUND_ARMOR
from ..combat import MAX_STAMINA
from .entities import Actor, Company, Offer, Wage, WorldEvent, MagicState, HousingState
from .cities import CityState
from .state import WorldState
from .transactions import atomic_action
from .history import HistoryIndex
from ..content.combat_attributes import (ATTRIBUTES, STARTING_STATS, activate_attributes,
    validate_allocation, set_attributes, training_location, scaled_training, TRAINING_STAMINA,
    TRAINING_EXPONENT)
from .events import event_payload
from threading import RLock
from copy import deepcopy

HOUR = 60
CARRY_LIMIT = 20
HARVEST_LIMIT = 2
DEPOSIT_CAP = 24


from ..systems.travel import TravelSystem
from ..systems.caravans import CaravanSystem
from ..systems.resources import ResourceSystem
from ..systems.wilderness import WildernessSystem
from ..systems.companies import CompanySystem
from ..systems.market import MarketSystem
from ..systems.combat import CombatSystem, CombatOutcome
from ..systems.duels import DuelSystem
from ..systems.encounters import EncounterSystem
from ..systems.spells import SpellSystem
from ..systems.track import TrackSystem, arena_race, train_horse
from ..systems.arena import ArenaSystem
from ..systems.guilds import GuildSystem, ROLES, MAX_GUILD_MEMBERS
from ..systems.warfare import WarSystem
from ..systems.merits import MeritSystem, ACHIEVEMENTS, MERIT_UPGRADES
from ..systems.chat import ChatSystem, MAX_MESSAGES_SAVED, MAX_MESSAGE_LENGTH
from ..systems.trades import TradeSystem, TradeAssets
from ..systems.curriculum import CurriculumSystem, SCHOOLS, CURRENT_SCHOOLS
from ..systems.consumables import ConsumableSystem
from ..systems.city_demand import CityDemandSystem
from ..systems.regional_trade import RegionalTradeSystem, RegionalQuote, MERCHANT_STOCK_CAP, MERCHANT_DAILY_LIMIT
from ..systems.magic import MagicSystem, MagicNodeStatus, MagicPracticeResult
from ..systems.housing import HousingSystem, HousingView
from ..systems.contracts import CityContractSystem, CityContractResult
from .quality import CompanyQuality
from .invariants import validate_world
from .commands import COMMAND_SPECS
from .exploration import reveal

from ..content.lineages import LINEAGES, PLAYABLE_LINEAGES, select_lineage
from ..content.appearance import change_appearance, valid_appearance
from ..systems.tavern import TavernSystem
from ..systems.story import StorySystem
from ..systems.daily_missions import DailyMissions, escrow_rows
from ..systems.dungeons import DungeonSystem


class WorldEngine:
    """In-memory simulation. Domain actions validate then mutate atomically."""

    def __init__(self, actors: list[Actor], seed: int = 42, *, dev_travel_seconds: bool = False, modern_combat: bool = False):
        self.dev_travel_seconds = dev_travel_seconds
        self.legacy_combat_training = False  # replay only
        self.training_exponent = TRAINING_EXPONENT
        self.geography = GEOGRAPHY
        self.geography_settlements = {s.id: s for s in self.geography.settlements}
        if not actors or len({a.id for a in actors}) != len(actors):
            raise ValueError("Actor IDs must be unique and world nonempty")
        for a in actors:
            if a.kind not in ("human", "npc") or a.city not in CITIES:
                raise ValueError("Invalid actor kind/city")
            if a.gold < 0 or any(k not in GOODS or not isinstance(v, int) or v < 0 for k, v in a.inventory.items()):
                raise ValueError("Invalid starting assets")
            if not a.id:
                raise ValueError("Empty actor ID")
            if (a.lineage not in LINEAGES or type(a.lineage_selected) is not bool
                    or (a.appearance != {} and not valid_appearance(a.appearance))
                    or not isinstance(a.discovered_cities, set)
                    or not a.discovered_cities.issubset(CITIES.keys())):
                raise ValueError("Invalid lineage or discovered cities")
            a.discovered_cities.add(a.city)
            if a.destination is not None or a.arrival_minute is not None or a.gear_ids or a.equipped:
                raise ValueError("Actors must start stationary without externally minted equipment")
            if (a.hp != 24 or a.max_hp != 24 or a.stamina != MAX_STAMINA or
                a.max_stamina != MAX_STAMINA or a.level != 1 or a.level_xp != 0 or
                a.combat_xp != 0 or a.strength != 1 or a.defense != 1 or
                a.defeated_until is not None):
                raise ValueError("Actors must start with baseline combat attributes")
            if a.magic != MagicState():
                raise ValueError("Actors must start with baseline magic attributes")
            if a.housing != HousingState():
                raise ValueError("Housing assets must be purchased through the world")
        self.state = WorldState(
            actors={a.id: a for a in actors},
            cities={city_id: CityState.create(city_id, definition)
                    for city_id, definition in CITIES.items()},
            seed=seed,
        )
        self.state.initial_gold = self.total_gold
        for actor in self.actors.values():
            if not actor.explored_hexes:
                point = self.geography_settlements[actor.city]
                reveal(self, actor, (point.x, point.y))
        self._current_action_id: str | None = None
        self._action_lock = RLock()
        self.travel = TravelSystem(self)
        self.caravans = CaravanSystem(self)
        self.resources = ResourceSystem(self)
        self.wilderness = WildernessSystem(self)
        self.tavern_system = TavernSystem(self)
        self.companies_system = CompanySystem(self)
        self.market = MarketSystem(self)
        self.trades_system = TradeSystem(self)
        self.combat = CombatSystem(self)
        self.duel_system = DuelSystem(self)
        self.encounters = EncounterSystem(self)
        self.dungeons = DungeonSystem(self)
        self.spell_system = SpellSystem(self)
        self.track_system = TrackSystem(self)
        self.arena_system = ArenaSystem(self)
        self.guild_system = GuildSystem(self)
        self.war_system = WarSystem(self)
        self.chat_system = ChatSystem(self)
        self._history_index = HistoryIndex()
        self.merit_system = MeritSystem(self)
        self.curriculum_system = CurriculumSystem(self)
        self.consumables = ConsumableSystem(self)
        self.city_demand = CityDemandSystem(self)
        self.regional_trade = RegionalTradeSystem(self)
        self.magic_system = MagicSystem(self)
        self.housing_system = HousingSystem(self)
        self.city_contracts = CityContractSystem(self)
        self.story_system = StorySystem(self)
        self.daily_missions = DailyMissions(self)
        if modern_combat:
            activate_attributes(self)
            self.daily_missions.activate()

    @property
    def actors(self) -> dict[str, Actor]:
        return self.state.actors

    @property
    def companies(self) -> dict[str, Company]:
        return self.state.companies

    @property
    def offers(self) -> dict[int, Offer]:
        return self.state.offers

    @property
    def gear(self) -> dict[int, GearItem]:
        return self.state.gear

    @property
    def cities(self) -> dict[str, CityState]:
        return self.state.cities

    @property
    def events(self) -> list[WorldEvent]:
        return self.state.events

    @property
    def history_index(self):
        return self._history_index.sync(self.events)

    @property
    def minute(self) -> int:
        return self.state.minute

    @minute.setter
    def minute(self, value: int) -> None:
        self.state.minute = value

    @property
    def seed(self) -> int:
        return self.state.seed

    @property
    def next_offer_id(self) -> int:
        return self.state.next_offer_id

    @next_offer_id.setter
    def next_offer_id(self, value: int) -> None:
        self.state.next_offer_id = value

    @property
    def next_gear_id(self) -> int:
        return self.state.next_gear_id

    @next_gear_id.setter
    def next_gear_id(self, value: int) -> None:
        self.state.next_gear_id = value

    @property
    def crown_gold(self) -> int:
        return self.state.crown_gold

    @crown_gold.setter
    def crown_gold(self, value: int) -> None:
        self.state.crown_gold = value

    @property
    def initial_gold(self) -> int:
        return self.state.initial_gold

    @initial_gold.setter
    def initial_gold(self, value: int) -> None:
        self.state.initial_gold = value

    @property
    def deposits(self) -> dict[str, dict[str, int]]:
        """Compatibility view; authoritative stocks live on CityState."""
        return {city_id: city.deposits for city_id, city in self.cities.items()}

    @property
    def total_gold(self) -> int:
        return (self.crown_gold + self.state.contract_escrow_gold
                + sum(story.get("reserve", 0) for story in self.state.stories.values())
                + sum(amount for _, _, amount in escrow_rows(self.state.daily_missions))
                + sum(c[2] for c in self.state.bounties.values())
                + sum(run["escrow"] for run in self.state.gauntlets.values())
                + sum(c.reward for c in self.state.caravan_escorts.values())
                + sum(c.stake for c in self.state.caravan_raid_orders.values())
                + sum(a.gold for a in self.actors.values())
                + sum(c.gold for c in self.companies.values())
                + sum(city.household_gold for city in self.cities.values())
                + sum(t.offer.gold for t in self.state.trades.values()))

    def _emit(self, kind: str, *details: object) -> None:
        # History is append-only. Capture mutable payloads at emission so
        # subsequent changes to combat logs, offers, etc. cannot rewrite it.
        captured = deepcopy(details)
        self.events.append(WorldEvent(
            self.minute, kind, captured, len(self.events) + 1,
            self._current_action_id, 1, event_payload(kind, captured)
        ))
        self.story_system.observe(kind, self.events[-1].data)
        self.daily_missions.observe(kind, self.events[-1].data)

    def _actor(self, actor_id: str) -> Actor:
        if type(actor_id) is not str or not actor_id or len(actor_id) > 128:
            raise ActionError("Invalid actor")
        try:
            return self.actors[actor_id]
        except KeyError:
            raise ActionError(f"Unknown actor: {actor_id}") from None

    def _account(self, account_id: str) -> Actor | Company:
        if type(account_id) is not str or not account_id or len(account_id) > 128:
            raise ActionError("Invalid account")
        if account_id in self.actors:
            return self.actors[account_id]
        if account_id in self.companies:
            return self.companies[account_id]
        raise ActionError(f"Unknown account: {account_id}")

    def _authorize(self, initiator_id: str, account: Actor | Company) -> None:
        self._actor(initiator_id)
        permitted = account.id if isinstance(account, Actor) else account.owner_id
        if initiator_id != permitted:
            raise ActionError("Not authorized to control that account")

    def _at_city(self, account: Actor | Company) -> str:
        if isinstance(account, Actor):
            if account.destination is not None:
                raise ActionError("Cannot act while traveling")
            if account.wilderness_hex is not None:
                raise ActionError("Return to a settlement to use city services")
            if account.hp <= 0 or account.defeated_until is not None:
                raise ActionError("Cannot act while recovering from defeat")
        return account.city

    def _space_for(self, actor: Actor | Company, item: str, quantity: int) -> bool:
        # City inventories are unbounded; road departures enforce the vehicle
        # cargo limit instead. Preserve the signature for existing callers.
        return True

    def _mint_gear(self, holder: Actor | Company, kind: str, quality: int, origin: str) -> GearItem:
        """Mint gear with an auditable origin after an authorized acquisition."""
        spec = GEAR[kind]
        maximum = spec.max_durability if origin == "crafted" else max(5, spec.max_durability // 2)
        item = GearItem(self.next_gear_id, kind, quality, maximum, maximum, origin)
        self.next_gear_id += 1
        self.gear[item.id] = item
        holder.gear_ids.append(item.id)
        self._emit("gear_created", holder.id, item.id, kind, quality, origin)
        return item

    @staticmethod
    def _positive(value: int, name: str) -> None:
        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
            raise ActionError(f"{name} must be a positive integer")

    @staticmethod
    def _nonnegative(value: int, name: str) -> None:
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ActionError(f"{name} must be a nonnegative integer")

    @staticmethod
    def _add(account: Actor | Company, item: str, quantity: int) -> None:
        account.inventory[item] = account.inventory.get(item, 0) + quantity

    def travel_minutes(self, origin: str, destination: str) -> int:
        return self.travel.travel_minutes(origin, destination)

    @atomic_action
    def begin_story(self, actor_id: str) -> None:
        self.story_system.begin(actor_id)

    @atomic_action
    def advance_story(self, actor_id: str, chapter_id: str) -> dict:
        return self.story_system.advance(actor_id, chapter_id)

    @atomic_action
    def accept_quest(self, actor_id: str, quest_id: str):
        return self.story_system.tutorial.accept(actor_id, quest_id)

    @atomic_action
    def complete_quest(self, actor_id: str, quest_id: str):
        result = self.story_system.tutorial.complete(actor_id, quest_id)
        self.daily_missions.unlock(actor_id)
        return result

    @atomic_action
    def interact_quest(self, actor_id: str, quest_id: str):
        return self.story_system.tutorial.interact(actor_id, quest_id)

    @atomic_action
    def quest_dialogue(self, actor_id: str, choice: str):
        return self.story_system.tutorial.dialogue(actor_id, choice)

    @atomic_action
    def accept_daily_mission(self, actor_id: str, mission_id: str, day: int):
        return self.daily_missions.accept(actor_id, mission_id, day)

    @atomic_action
    def claim_daily_mission(self, actor_id: str, day: int):
        return self.daily_missions.claim(actor_id, day)

    @atomic_action
    def choose_lineage(self, actor_id: str, lineage: str) -> None:
        actor = self._actor(actor_id)
        # Alderwick supports initial character creation as well as training.
        if training_location(self, actor) != "Alderwick":
            self._at_city(actor)
        if any(actor_id in (duel.attacker_id, duel.defender_id)
               for duel in self.state.duels.values()):
            raise ActionError("Finish combat before selecting a lineage")
        if actor_id in self.state.stories and lineage not in PLAYABLE_LINEAGES:
            raise ActionError("Humans and elves are the available lineages")
        select_lineage(actor, lineage)
        self._emit("lineage_chosen", actor_id, lineage)

    @atomic_action
    def allocate_combat_stats(self, actor_id: str, stats: dict) -> dict:
        actor = self._actor(actor_id)
        # Alderwick supports initial character creation as well as training.
        if training_location(self, actor) != "Alderwick":
            self._at_city(actor)
        if not self.state.combat_attributes_v2 or actor.kind != "human" or actor.progression.combat_allocated:
            raise ActionError("Starting combat attributes have already been set")
        if actor.level != 1 or actor.combat_xp or any(getattr(actor.progression, k) != v for k,v in STARTING_STATS.items()):
            raise ActionError("Starting attributes can only be allocated before progression")
        if self.caravans.battle_for(actor_id) or any(actor_id in (d.attacker_id, d.defender_id, *d.assistants) for d in self.state.duels.values()):
            raise ActionError("Finish combat before allocating attributes")
        allocation = validate_allocation(stats)
        set_attributes(actor, allocation)
        actor.progression.combat_allocated = True
        self._emit("combat_attributes_allocated", actor_id, allocation)
        return allocation

    @atomic_action
    def train_combat(self, actor_id: str, attribute: str, stamina: int) -> dict:
        actor = self._actor(actor_id)
        if not self.state.combat_attributes_v2 or actor.kind != "human":
            raise ActionError("Combat training is unavailable")
        if type(attribute) is not str or attribute not in ATTRIBUTES:
            raise ActionError("Choose a combat attribute")
        if type(stamina) is not int or stamina < TRAINING_STAMINA or stamina % TRAINING_STAMINA or stamina > actor.stamina:
            raise ActionError("Choose available stamina in increments of 5")
        if not training_location(self, actor):
            raise ActionError("Training yards are available only in cities and Alderwick")
        if self.caravans.battle_for(actor_id) or any(actor_id in (d.attacker_id, d.defender_id, *d.assistants) for d in self.state.duels.values()):
            raise ActionError("Finish combat before training")
        if not actor.progression.combat_allocated:
            raise ActionError("Allocate starting combat attributes first")
        base = getattr(actor.progression, attribute)
        if self.legacy_combat_training:
            new_value = base + stamina // TRAINING_STAMINA
        else:
            remainders = actor.progression.training_remainders
            new_value, remainder = scaled_training(
                base, remainders.get(attribute, 0), stamina, exponent=self.training_exponent,
                bonus_pcts=self.housing_system.combat_training_bonuses(actor, stamina // TRAINING_STAMINA))
            remainders[attribute] = remainder
        gain = new_value - base
        actor.stamina -= stamina
        setattr(actor.progression, attribute, new_value)
        self._emit("combat_trained", actor_id, attribute, stamina, gain)
        return {"attribute": attribute, "gain": gain, "stamina": stamina, "value": getattr(actor.progression, attribute)}

    @atomic_action
    def change_appearance(self, actor_id: str, appearance: dict) -> None:
        actor = self._actor(actor_id)
        change_appearance(actor, appearance)
        self._emit("appearance_changed", actor_id)

    @atomic_action
    def explore_hex(self, actor_id: str, x: int, y: int) -> dict:
        return self.travel.start_hex(actor_id, x, y)

    @atomic_action
    def start_travel(self, actor_id: str, destination: str) -> int:
        return self.travel.start_travel(actor_id, destination)

    @atomic_action
    def stop_travel(self, actor_id: str) -> dict:
        return self.travel.stop(actor_id)

    @atomic_action
    def resume_travel(self, actor_id: str) -> int:
        return self.travel.resume(actor_id)

    @atomic_action
    def cancel_travel(self, actor_id: str) -> None:
        self.travel.cancel(actor_id)

    @atomic_action
    def escort_caravan(self, actor_id: str, caravan_id: str) -> dict:
        return self.caravans.accept(actor_id, caravan_id)

    @atomic_action
    def abandon_escort(self, actor_id: str) -> None:
        self.caravans.abandon(actor_id)

    @atomic_action
    def raid_caravan(self, actor_id: str, caravan_id: str) -> dict:
        return self.caravans.start_player_raid(actor_id, caravan_id)

    @atomic_action
    def abandon_raid(self, actor_id: str) -> None:
        self.caravans.abandon_player_raid(actor_id)

    @atomic_action
    def caravan_raid_turn(self, actor_id: str, target_id: str, move: str, node_id: str) -> dict:
        return self.caravans.raid_turn(actor_id, target_id, move, node_id)

    @atomic_action
    def advance(self, minutes: int) -> None:
        return self.travel.advance(minutes)

    @atomic_action
    def gather(self, actor_id: str, item: str, quantity: int = 1) -> None:
        return self.resources.gather(actor_id, item, quantity)

    @atomic_action
    def wilderness_gather(self, actor_id: str, item: str, quantity: int) -> dict:
        return self.wilderness.gather(actor_id, item, quantity)

    @atomic_action
    def investigate_site(self, actor_id: str, site_id: str, approach: str) -> dict:
        return self.wilderness.investigate(actor_id, site_id, approach)

    @atomic_action
    def rent_tavern_room(self, actor_id: str) -> dict:
        return self.tavern_system.rent_room(actor_id)

    @atomic_action
    def buy_tavern_mead(self, actor_id: str) -> dict:
        return self.tavern_system.buy_mead(actor_id)

    @atomic_action
    def store_goods(self, actor_id: str, item: str, quantity: int) -> None:
        actor = self._actor(actor_id)
        city = self._at_city(actor)
        self._positive(quantity, "quantity")
        if item not in GOODS or actor.inventory.get(item, 0) < quantity:
            raise ActionError("Not enough valid goods to store")
        actor.inventory[item] -= quantity
        stash = actor.storage.setdefault(city, {})
        stash[item] = stash.get(item, 0) + quantity
        self._emit("goods_stored", actor_id, city, item, quantity)

    @atomic_action
    def discard_goods(self, actor_id: str, item: str, quantity: int) -> None:
        """Permanently discard carried goods; works outside settlements."""
        actor = self._actor(actor_id)
        if actor.destination is not None:
            raise ActionError("Finish traveling before discarding goods")
        self._positive(quantity, "quantity")
        if type(item) is not str or item not in GOODS or actor.inventory.get(item, 0) < quantity:
            raise ActionError("Cannot discard goods you do not carry")
        actor.inventory[item] -= quantity
        self._emit("goods_discarded", actor_id, item, quantity)

    @atomic_action
    def discard_gear(self, actor_id: str, gear_id: int) -> None:
        actor = self._actor(actor_id)
        if actor.destination is not None:
            raise ActionError("Finish traveling before discarding equipment")
        if type(gear_id) is not int or gear_id not in actor.gear_ids:
            raise ActionError("Only owned carried equipment can be discarded")
        # Discarding must also rescue a character whose entire pack consists
        # of equipped items and who cannot visit a city's equipment service.
        for slot, equipped_id in tuple(actor.equipped.items()):
            if equipped_id == gear_id:
                del actor.equipped[slot]
        actor.gear_ids.remove(gear_id)
        kind = self.gear.pop(gear_id).kind
        self.state.gear_wear.pop(gear_id, None)
        self._emit("gear_discarded", actor_id, gear_id, kind)

    @atomic_action
    def retrieve_goods(self, actor_id: str, item: str, quantity: int) -> None:
        actor = self._actor(actor_id)
        city = self._at_city(actor)
        self._positive(quantity, "quantity")
        stash = actor.storage.get(city, {})
        if item not in GOODS or stash.get(item, 0) < quantity:
            raise ActionError("Not enough goods stored in this city")
        stash[item] -= quantity
        self._add(actor, item, quantity)
        self._emit("goods_retrieved", actor_id, city, item, quantity)

    @atomic_action
    def store_gear(self, actor_id: str, gear_id: int) -> None:
        """Keep unequipped gear in the current city; ownership never changes."""
        actor = self._actor(actor_id)
        city = self._at_city(actor)
        if type(gear_id) is not int or gear_id not in actor.gear_ids:
            raise ActionError("You do not carry this equipment")
        if gear_id in actor.equipped.values():
            raise ActionError("Unequip this item before storing it")
        actor.gear_ids.remove(gear_id)
        actor.stored_gear.setdefault(city, []).append(gear_id)
        self._emit("gear_stored", actor_id, city, gear_id)

    @atomic_action
    def retrieve_gear(self, actor_id: str, gear_id: int) -> None:
        """Withdraw only this account's locally stored equipment."""
        actor = self._actor(actor_id)
        city = self._at_city(actor)
        if type(gear_id) is not int or gear_id not in actor.stored_gear.get(city, []):
            raise ActionError("Equipment is not stored here")
        actor.stored_gear[city].remove(gear_id)
        actor.gear_ids.append(gear_id)
        self._emit("gear_retrieved", actor_id, city, gear_id)

    @atomic_action
    def found_company(self, owner_id: str, company_id: str, industry: str, investment: int) -> None:
        return self.companies_system.found_company(owner_id, company_id, industry, investment)

    @atomic_action
    def found_named_company(self, owner_id: str, name: str, industry: str,
                            investment: int) -> None:
        return self.companies_system.found_named_company(owner_id, name, industry, investment)

    @atomic_action
    def company_set_hiring(self, actor_id: str, company_id: str, hiring: bool) -> None:
        return self.companies_system.set_hiring(actor_id, company_id, hiring)

    @atomic_action
    def company_apply(self, actor_id: str, company_id: str) -> None:
        return self.companies_system.apply(actor_id, company_id)

    @atomic_action
    def company_withdraw_application(self, actor_id: str, company_id: str) -> None:
        return self.companies_system.withdraw_application(actor_id, company_id)

    @atomic_action
    def company_apply_role(self, actor_id: str, company_id: str, position_id: str) -> None:
        return self.companies_system.apply_role(actor_id, company_id, position_id)

    @atomic_action
    def company_list_for_sale(self, actor_id: str, company_id: str, price: int) -> None:
        return self.companies_system.list_for_sale(actor_id, company_id, price)

    @atomic_action
    def company_buy(self, actor_id: str, company_id: str) -> None:
        return self.companies_system.purchase(actor_id, company_id)

    @atomic_action
    def company_dissolve(self, actor_id: str, company_id: str) -> None:
        return self.companies_system.dissolve(actor_id, company_id)

    @atomic_action
    def hire(self, owner_id: str, company_id: str, worker_id: str, wage: Wage) -> None:
        return self.companies_system.hire(owner_id, company_id, worker_id, wage)

    @atomic_action
    def company_set_product(self, actor_id: str, company_id: str, product: str) -> None:
        return self.companies_system.set_product(actor_id, company_id, product)

    @atomic_action
    def company_deposit_gold(self, actor_id: str, company_id: str, amount: int) -> None:
        return self.companies_system.deposit_gold(actor_id, company_id, amount)

    @atomic_action
    def company_withdraw_gold(self, actor_id: str, company_id: str, amount: int) -> None:
        return self.companies_system.withdraw_gold(actor_id, company_id, amount)

    @atomic_action
    def company_deposit_goods(self, actor_id: str, company_id: str, item: str, quantity: int) -> None:
        return self.companies_system.deposit_goods(actor_id, company_id, item, quantity)

    @atomic_action
    def company_withdraw_goods(self, actor_id: str, company_id: str, item: str, quantity: int) -> None:
        return self.companies_system.withdraw_goods(actor_id, company_id, item, quantity)

    @atomic_action
    def company_deposit_gear(self, actor_id: str, company_id: str, gear_id: int) -> None:
        return self.companies_system.deposit_gear(actor_id, company_id, gear_id)

    @atomic_action
    def company_withdraw_gear(self, actor_id: str, company_id: str, gear_id: int) -> None:
        return self.companies_system.withdraw_gear(actor_id, company_id, gear_id)

    @atomic_action
    def offer_job(self, actor_id: str, company_id: str, worker_id: str,
                  gold: int, item: str, quantity: int) -> None:
        return self.companies_system.offer_job(actor_id, company_id, worker_id,
                                               gold, item, quantity)

    @atomic_action
    def offer_job_position(self, actor_id: str, company_id: str, worker_id: str,
                           gold: int, position_id: str) -> None:
        return self.companies_system.offer_job_position(actor_id, company_id,
                                                        worker_id, gold, position_id)

    @atomic_action
    def company_accept_applicant(self, actor_id: str, company_id: str,
                                 worker_id: str, gold: int, position_id: str) -> None:
        return self.companies_system.accept_applicant(actor_id, company_id,
                                                      worker_id, gold, position_id)

    @atomic_action
    def change_job_wage(self, actor_id: str, company_id: str, worker_id: str,
                        gold: int, item: str, quantity: int) -> None:
        return self.companies_system.change_job_wage(actor_id, company_id, worker_id,
                                                     gold, item, quantity)

    @atomic_action
    def propose_job(self, owner_id: str, company_id: str, worker_id: str, wage: Wage) -> None:
        return self.companies_system.propose_job(owner_id, company_id, worker_id, wage)

    @atomic_action
    def accept_job(self, worker_id: str, company_id: str) -> None:
        return self.companies_system.accept_job(worker_id, company_id)

    @atomic_action
    def decline_job(self, worker_id: str, company_id: str) -> None:
        return self.companies_system.decline_job(worker_id, company_id)

    @atomic_action
    def set_wage(self, owner_id: str, company_id: str, worker_id: str, wage: Wage) -> None:
        return self.companies_system.set_wage(owner_id, company_id, worker_id, wage)

    @atomic_action
    def leave_job(self, worker_id: str, company_id: str) -> None:
        return self.companies_system.leave_job(worker_id, company_id)

    @atomic_action
    def set_perks(self, owner_id: str, company_id: str, perks: tuple[str, ...]) -> None:
        return self.companies_system.set_perks(owner_id, company_id, perks)

    @atomic_action
    def upgrade_facility(self, owner_id: str, company_id: str) -> int:
        return self.companies_system.upgrade_facility(owner_id, company_id)

    def company_quality(self, company_id: str) -> CompanyQuality:
        return self.companies_system.quality(company_id)

    def suggested_wage(self, worker_id: str, company_id: str) -> int:
        return self.companies_system.suggested_wage(worker_id, company_id)

    @atomic_action
    def company_owner_shift(self, actor_id, company_id):
        return self.companies_system.shift(actor_id, company_id, proprietor=True)

    @atomic_action
    def company_dismiss(self, actor_id, company_id, worker_id):
        return self.companies_system.dismiss(actor_id, company_id, worker_id)

    @atomic_action
    def company_revoke_offer(self, actor_id, company_id, worker_id):
        return self.companies_system.revoke_offer(actor_id, company_id, worker_id)

    @atomic_action
    def company_promote(self, actor_id, company_id, worker_id, position_id):
        return self.companies_system.promote(actor_id, company_id, worker_id, position_id)

    @atomic_action
    def stable_set_price(self, actor_id, company_id, price):
        return self.companies_system.set_training_price(actor_id, company_id, price)

    @atomic_action
    def stable_book_training(self, actor_id, company_id, breed, price):
        return self.companies_system.book_training(actor_id, company_id, breed, price)

    @atomic_action
    def stable_cancel_training(self, actor_id):
        return self.companies_system.cancel_training(actor_id)

    @atomic_action
    def shift(self, worker_id: str, company_id: str) -> None:
        return self.companies_system.shift(worker_id, company_id)

    @atomic_action
    def post_offer(self, initiator_id: str, seller_id: str, item: str, quantity: int, unit_price: int) -> int:
        return self.market.post_offer(initiator_id, seller_id, item, quantity, unit_price)

    @atomic_action
    def post_equipment_offer(self, initiator_id: str, seller_id: str, gear_id: int, unit_price: int) -> int:
        return self.market.post_equipment_offer(initiator_id, seller_id, gear_id, unit_price)

    @atomic_action
    def accept_offer(self, initiator_id: str, buyer_id: str, offer_id: int, quantity: int) -> None:
        return self.market.accept_offer(initiator_id, buyer_id, offer_id, quantity)

    @atomic_action
    def cancel_offer(self, initiator_id: str, offer_id: int) -> None:
        return self.market.cancel_offer(initiator_id, offer_id)

    @atomic_action
    def propose_trade(self, principal_id: str, recipient_id: str,
                      offer: dict, request: dict) -> dict:
        return self.trades_system.propose(principal_id, recipient_id, offer, request)

    @atomic_action
    def accept_trade(self, principal_id: str, trade_id: int, terms_hash: str) -> dict:
        return self.trades_system.accept(principal_id, trade_id, terms_hash)

    @atomic_action
    def close_trade(self, principal_id: str, trade_id: int) -> dict:
        return self.trades_system.close(principal_id, trade_id)

    def regional_quote(self, city_id: str, item: str) -> RegionalQuote:
        return self.regional_trade.quote(city_id, item)

    @atomic_action
    def regional_buy(self, actor_id: str, item: str, quantity: int) -> int:
        """Pay a city merchant and receive goods; return gold paid."""
        return self.regional_trade.buy(actor_id, item, quantity)

    @atomic_action
    def regional_sell(self, actor_id: str, item: str, quantity: int) -> int:
        """Sell carried resources to a city; return gold earned."""
        return self.regional_trade.sell(actor_id, item, quantity)

    def magic_tree(self, actor_id: str, school: str | None = None) -> tuple[MagicNodeStatus, ...]:
        """UI-friendly, immutable progression tree including lock/attunement flags."""
        return self.magic_system.tree(actor_id, school)

    @atomic_action
    def unlock_magic(self, actor_id: str, node_id: str) -> None:
        return self.magic_system.unlock(actor_id, node_id)

    @atomic_action
    def attune_magic(self, actor_id: str, paths: tuple[str, ...]) -> None:
        return self.magic_system.attune(actor_id, paths)

    @atomic_action
    def practice_magic(self, actor_id: str, node_id: str) -> MagicPracticeResult:
        """Spend mana and learn a node; paid work/spell effects come later."""
        return self.magic_system.practice(actor_id, node_id)

    def housing_view(self, actor_id: str) -> HousingView:
        return self.housing_system.view(actor_id)

    def estimated_travel_minutes(self, actor_id: str, destination: str) -> int:
        return self.travel.estimate(self._actor(actor_id), destination)

    @atomic_action
    def buy_home(self, actor_id: str, tier: str) -> int:
        return self.housing_system.buy_home(actor_id, tier)

    @atomic_action
    def upgrade_home(self, actor_id: str, tier: str) -> int:
        return self.housing_system.upgrade_home(actor_id, tier)

    @atomic_action
    def build_home_facility(self, actor_id: str, facility: str) -> int:
        return self.housing_system.build_facility(actor_id, facility)

    @atomic_action
    def rest_at_home(self, actor_id: str) -> dict:
        return self.housing_system.rest_at_home(actor_id)

    @atomic_action
    def rename_home(self, actor_id: str, name: str) -> None:
        return self.housing_system.rename_home(actor_id, name)

    @atomic_action
    def buy_vehicle(self, actor_id: str, vehicle: str) -> int:
        return self.housing_system.buy_vehicle(actor_id, vehicle)

    @atomic_action
    def select_vehicle(self, actor_id: str, vehicle: str | None) -> None:
        return self.housing_system.select_vehicle(actor_id, vehicle)

    @atomic_action
    def start_city_contract(self, actor_id: str, contract_id: str) -> dict:
        return self.city_contracts.start(actor_id, contract_id)

    @atomic_action
    def complete_city_contract(self, actor_id: str, contract_id: str) -> CityContractResult:
        return self.city_contracts.complete(actor_id, contract_id)

    @atomic_action
    def grant_test_armor(self, actor_id: str) -> list[int]:
        """Trusted operator-only playtest grant, journaled like other gear creation."""
        actor = self._actor(actor_id)
        if actor.kind != "human":
            raise ActionError("Test gear requires a player account")
        ids = [self._mint_gear(actor, kind, 10, "operator_armor_test").id
               for kind in (*STEEL_ARMOR, *OATHBOUND_ARMOR)]
        self.assert_invariants()
        return ids

    @atomic_action
    def buy_starter_gear(self, actor_id: str, kind: str) -> int:
        return self.combat.buy_starter_gear(actor_id, kind)

    @atomic_action
    def repair_gear(self, actor_id: str, gear_id: int) -> dict:
        return self.combat.repair_gear(actor_id, gear_id)

    @atomic_action
    def equip(self, actor_id: str, gear_id: int) -> None:
        return self.combat.equip(actor_id, gear_id)

    @atomic_action
    def unequip(self, actor_id: str, slot: str) -> None:
        return self.combat.unequip(actor_id, slot)

    @atomic_action
    def attack(self, attacker_id: str, defender_id: str) -> CombatOutcome:
        return self.combat.attack(attacker_id, defender_id)

    @atomic_action
    def accept_bounty(self, actor_id: str, site_id: str) -> dict:
        return self.encounters.accept(actor_id, site_id)

    @atomic_action
    def cancel_bounty(self, actor_id: str) -> dict:
        return self.encounters.cancel(actor_id)

    @atomic_action
    def start_encounter(self, actor_id: str, site_id: str) -> dict:
        return self.encounters.start(actor_id, site_id)

    @atomic_action
    def fight_dungeon(self, actor_id: str, site_id: str) -> dict:
        return self.dungeons.fight(actor_id, site_id)

    @atomic_action
    def claim_dungeon_loot(self, actor_id: str, site_id: str) -> dict:
        return self.dungeons.claim(actor_id, site_id)

    @atomic_action
    def start_duel(self, attacker_id: str, defender_id: str) -> dict:
        return self.duel_system.start(attacker_id, defender_id)

    @atomic_action
    def engage_duel(self, attacker_id: str, defender_id: str, move: str) -> dict:
        """Start and resolve the first physical swing in one atomic action.

        Opening an attack preview creates no server duel or notification.
        Retaining start_duel preserves historical recorded commands.
        """
        if move not in ("strike", "fists", "dagger"):
            raise ActionError("Opening move must be a physical attack")
        self.duel_system.start(attacker_id, defender_id)
        return self.duel_system.turn(attacker_id, move, "")

    @atomic_action
    def duel_turn(self, attacker_id: str, move: str, node_id: str) -> dict:
        return self.duel_system.turn(attacker_id, move, node_id)

    @atomic_action
    def flee_duel(self, attacker_id: str) -> dict:
        if self.caravans.battle_for(attacker_id):
            return self.caravans.flee_battle(attacker_id)
        return self.duel_system.flee(attacker_id)

    @atomic_action
    def cast_spell(self, actor_id: str, node_id: str) -> dict:
        return self.spell_system.field_cast(actor_id, node_id)

    @atomic_action
    def church_heal(self, actor_id: str) -> int:
        actor = self._actor(actor_id)
        self._at_city(actor)
        if actor.hp >= actor.max_hp:
            raise ActionError("You are already at full health")
        today = self.minute // 1440
        if self.state.church_healed_day.get(actor_id) == today:
            raise ActionError("The church has already treated you today")
        price = 20
        if actor.gold < price:
            raise ActionError("Church healing costs 20 gold")
        from .transactions import transfer_gold
        transfer_gold(self, actor, None, price)
        healed = actor.max_hp - actor.hp
        actor.hp = actor.max_hp
        self.state.church_healed_day[actor_id] = today
        self._emit("church_healed", actor_id, price, healed)
        return healed

    @atomic_action
    def select_racehorse(self, actor_id: str, breed: str) -> dict:
        return self.track_system.select(actor_id, breed)

    @atomic_action
    def sell_racehorse(self, actor_id: str, breed: str) -> dict:
        return self.track_system.sell(actor_id, breed)

    @atomic_action
    def start_race(self, actor_id: str) -> dict:
        return self.track_system.start(actor_id)

    @atomic_action
    def buy_racehorse(self, actor_id: str, breed: str) -> dict:
        return self.track_system.buy(actor_id, breed)

    @atomic_action
    def race_horse(self, actor_id: str, breed: str) -> dict:
        return self.track_system.race(actor_id, breed)

    @atomic_action
    def arena_race(self, actor_id: str, breed: str, course: str) -> dict:
        return arena_race(self, actor_id, breed, course)

    @atomic_action
    def train_horse(self, actor_id: str, breed: str, attribute: str, stamina: int) -> dict:
        return train_horse(self, actor_id, breed, attribute, stamina)

    @atomic_action
    def start_archery(self, actor_id: str) -> dict:
        return self.arena_system.start_archery(actor_id)

    @atomic_action
    def shoot_archery(self, actor_id: str, distance: int) -> dict:
        return self.arena_system.shoot_archery(actor_id, distance)

    @atomic_action
    def create_archery_match(self, actor_id: str) -> dict:
        return self.arena_system.create_archery_match(actor_id)

    @atomic_action
    def join_archery_match(self, actor_id: str, match_id: int) -> dict:
        return self.arena_system.join_archery_match(actor_id, match_id)

    @atomic_action
    def shoot_archery_match(self, actor_id: str, match_id: int, turn_number: int, distance: int) -> dict:
        return self.arena_system.shoot_archery_match(actor_id, match_id, turn_number, distance)

    @atomic_action
    def leave_archery_match(self, actor_id: str, match_id: int) -> dict:
        return self.arena_system.leave_archery_match(actor_id, match_id)

    @atomic_action
    def start_gauntlet(self, actor_id: str) -> dict:
        return self.arena_system.start(actor_id)

    @atomic_action
    def continue_gauntlet(self, actor_id: str) -> dict:
        return self.arena_system.continue_run(actor_id)

    @atomic_action
    def claim_gauntlet(self, actor_id: str) -> dict:
        return self.arena_system.claim(actor_id)

    @atomic_action
    def found_guild(self, actor_id: str, name: str) -> dict:
        return self.guild_system.found(actor_id, name)

    @atomic_action
    def invite_guild(self, actor_id: str, candidate_id: str) -> None:
        return self.guild_system.invite(actor_id, candidate_id)

    @atomic_action
    def join_guild(self, actor_id: str, guild_id: str) -> None:
        return self.guild_system.join(actor_id, guild_id)

    @atomic_action
    def set_guild_role(self, actor_id: str, member_id: str, role: str) -> None:
        return self.guild_system.set_role(actor_id, member_id, role)

    @atomic_action
    def leave_guild(self, actor_id: str) -> None:
        return self.guild_system.leave(actor_id)

    @atomic_action
    def set_guild_right(self, actor_id: str, member_id: str,
                        right: str, enabled: bool) -> None:
        return self.guild_system.set_right(actor_id, member_id, right, enabled)

    @atomic_action
    def enlist_guild_war(self, actor_id: str, enabled: bool) -> None:
        return self.guild_system.enlist(actor_id, enabled)

    @atomic_action
    def start_war_practice(self, actor_id: str) -> dict:
        return self.war_system.start_practice(actor_id)

    @atomic_action
    def join_warfront(self, actor_id: str) -> dict:
        return self.war_system.join(actor_id)

    @atomic_action
    def leave_warfront(self, actor_id: str) -> dict:
        return self.war_system.leave(actor_id)

    @atomic_action
    def assist_war_attack(self, actor_id: str, attacker_id: str) -> dict:
        return self.war_system.assist(actor_id, attacker_id)

    @atomic_action
    def use_field_dressing(self, actor_id: str) -> dict:
        return self.war_system.dressing(actor_id)

    @atomic_action
    def cast_war_restoration(self, actor_id: str, target_id: str) -> dict:
        return self.war_system.restore(actor_id, target_id)

    @atomic_action
    def activate_war_milestone(self, actor_id: str, power: str) -> dict:
        return self.war_system.milestone(actor_id, power)

    @atomic_action
    def send_chat(self, principal_id: str, kind: str, target: str, message: str) -> dict:
        return self.chat_system.send(principal_id, kind, target, message)

    @atomic_action
    def create_chat_room(self, principal_id: str, name: str, members: list[str]) -> dict:
        return self.chat_system.create_room(principal_id, name, members)

    @atomic_action
    def enroll_course_choice(self, actor_id: str, school: str, index: int) -> dict:
        return self.curriculum_system.choose(actor_id, school, index)

    @atomic_action
    def claim_merit(self, actor_id: str, achievement: str) -> dict:
        return self.merit_system.claim(actor_id, achievement)

    @atomic_action
    def buy_merit_upgrade(self, actor_id: str, perk: str) -> dict:
        return self.merit_system.purchase(actor_id, perk)

    @atomic_action
    def consume(self, actor_id: str, item: str) -> tuple[int, int, int]:
        return self.consumables.consume(actor_id, item)

    def execute(self, principal_id: str, action: str, params: dict, action_id: str):
        """Trusted-adapter command entrypoint with caller-bound identity and retry safety.

        A production API must derive principal_id from authentication, never from
        an untrusted body field. Command receipts are currently in-memory only.
        """
        with self._action_lock:
            if not isinstance(action_id, str) or not action_id:
                raise ActionError("Nonempty action ID required")
            if not isinstance(params, dict):
                raise ActionError("Command parameters must be a mapping")
            self._actor(principal_id)
            spec = COMMAND_SPECS.get(action)
            if spec is None:
                raise ActionError("Unknown or forbidden command")
            method_name, fields = spec.method, spec.fields
            if set(params) != set(fields):
                raise ActionError("Command parameter mismatch")
            signature = (principal_id, action, tuple((field, repr(params[field])) for field in fields))
            existing = self.state.command_receipts.get(action_id)
            if existing is not None:
                if existing[0] != signature:
                    raise ActionError("Action ID reused for a different command")
                return deepcopy(existing[1])
            # Duplicate requests must return their receipt even after a duel begins.
            if (any(principal_id in (d.attacker_id, d.defender_id, *d.assistants)
                     for d in self.state.duels.values())
                    and action not in ("duel_turn", "flee_duel",
                                       "send_chat", "create_chat_room")):
                raise ActionError("Finish your current duel first")
            if principal_id in self.state.gauntlets and action not in (
                    "duel_turn", "flee_duel", "continue_gauntlet", "claim_gauntlet",
                    "send_chat", "create_chat_room"):
                raise ActionError("Claim your Gauntlet purse or continue the competition first")
            escort = self.state.caravan_escorts.get(principal_id)
            if ((self.caravans.battle_for(principal_id) or (escort and escort.phase == "fighting")) and
                    action not in ("caravan_raid_turn", "flee_duel", "send_chat", "create_chat_room")):
                raise ActionError("Finish the caravan battle first")
            previous_id = self._current_action_id
            self._current_action_id = action_id
            try:
                result = getattr(self, method_name)(principal_id, *(params[field] for field in fields))
                # Results can contain mutable game state (e.g. race results).
                # Freeze the historical receipt by detaching it; retries must
                # not change its value or expose the stored object to callers.
                self.state.command_receipts[action_id] = (signature, deepcopy(result))
                return result
            finally:
                self._current_action_id = previous_id

    def assert_invariants(self) -> None:
        """Verify world integrity after mutating commands."""
        validate_world(self)
