"""Live CLI example of paid property progression and carriage travel.

python -m medieval_world_sim --scenario housing
"""
from .core.engine import WorldEngine
from .core.entities import Actor
from .catalog import CAPITAL, CITIES


def main() -> None:
    w = WorldEngine([Actor("resident", "human", city=CAPITAL, gold=20000, inventory={"planks":24,"iron_fittings":8,"stone_blocks":16})])
    # Compare travel modes on already explored routes, not initial discovery.
    w.actors["resident"].explored_hexes.update(range(len(w.geography.tiles)))
    destination = min((c for c in CITIES if c != CAPITAL),
                      key=lambda c: w.travel_minutes(CAPITAL, c))
    walking_minutes = w.estimated_travel_minutes("resident", destination)
    before = w.total_gold
    print("Home price progression:")
    print("  Dwelling -> Cottage -> Townhouse -> Estate -> Manor -> Keep -> Castle -> Palace")
    w.execute("resident", "buy_home", {"tier": "cottage"}, "housing:1")
    w.execute("resident", "upgrade_home", {"tier": "estate"}, "housing:2")
    w.execute("resident", "build_home_facility", {"facility": "carriage_house"}, "housing:3")
    w.execute("resident", "buy_vehicle", {"vehicle": "carriage"}, "housing:4")
    w.execute("resident", "select_vehicle", {"vehicle": "carriage"}, "housing:5")
    view = w.housing_view("resident")
    print(f"  Owned: {view.tier} in {view.city}; {view.facility_slots} facility slots")
    print(f"  Selected: {view.active_vehicle}; cargo limit {view.travel_cargo_limit}")
    print(f"  Crownreach -> {CITIES[destination].name}: "
          f"{walking_minutes} minutes on foot")
    print(f"  Crownreach -> {CITIES[destination].name}: "
          f"{w.estimated_travel_minutes('resident', destination)} minutes by carriage")
    trip = w.start_travel("resident", destination)
    w.advance(trip)
    w.assert_invariants()
    print(f"  Arrived in {w.actors['resident'].city}; gold conserved: {before == w.total_gold}")


if __name__ == "__main__":
    main()
