"""9C.4: physically coordinated player raids; no remote participation or minted loot."""
from bisect import bisect_right
from collections import defaultdict

from ..core.entities import CaravanRaidOrder
from ..core.exploration import current_hex, nearby_indices, sight_radius
from ..equipment import effective_attack, effective_defense
from ..errors import ActionError
from .combat import ARMOR_SLOTS, DEFEAT_RECOVERY_MINUTES
from .caravan_combat import resolve_skirmish

RAID_COOLDOWN = 60
PAIR_WINDOW = 1440
RECRUIT_MINUTES = 3


def power(world, actor):
    """Full capacity, not current HP: intentionally injuring oneself cannot farm bonuses."""
    weapon = actor.equipped.get("weapon")
    attack = effective_attack(world.gear[weapon]) if weapon is not None else 3
    armor = sum(effective_defense(world.gear[actor.equipped[s]])
                for s in ARMOR_SLOTS if s in actor.equipped)
    return actor.max_hp + 4*(actor.strength+actor.defense+attack+armor)


def guard_power(trip, guards):
    return guards*(14+4*trip.tier+4*(6+2*trip.tier))


def fairness(opposition, team):
    return min(100, 100*opposition//max(1, team))


def allocate(pool, players, contributions):
    """Stable, exact shared purse; only surviving fighters who dealt damage qualify."""
    weights = {a.id: contributions[a.id]["damage"] for a in players
               if a.hp > 0 and contributions[a.id]["damage"] > 0}
    total = sum(weights.values())
    if not total or not pool:
        return {}
    shares = {aid: pool*w//total for aid, w in weights.items()}
    order = sorted(weights, key=lambda aid: (-(pool*weights[aid]%total), aid))
    for aid in order[:pool-sum(shares.values())]:
        shares[aid] += 1
    return shares


class PlayerRaidMixin:
    def _guild(self, actor_id):
        return next((g.id for g in self.world.state.guilds.values() if actor_id in g.members), None)

    def _allied(self, actor_id, others):
        guild = self._guild(actor_id)
        return guild is not None and any(self._guild(aid) == guild for aid in others)

    def _sides(self, trip_id):
        state = self.world.state
        history = dict(state.caravan_sides.get(trip_id, (0, {}))[1])
        history.update({aid: "escort" for aid,c in state.caravan_escorts.items() if c.trip_id == trip_id})
        history.update({aid: "raid" for aid,c in state.caravan_raid_orders.items() if c.trip_id == trip_id})
        return history

    def _remember_side(self, actor_id, trip, side):
        history = self._sides(trip.id)
        history[actor_id] = side
        self.world.state.caravan_sides[trip.id] = (trip.arrival_minute, history)

    def can_escort_side(self, actor, trip):
        sides = self._sides(trip.id)
        return sides.get(actor.id) != "raid" and not self._allied(
            actor.id, [aid for aid,s in sides.items() if s == "raid"])

    def _raid_orders(self, trip_id):
        return [(aid,c) for aid,c in self.world.state.caravan_raid_orders.items() if c.trip_id == trip_id]

    def _raid_plan(self, actor, trip, seen):
        w = self.world
        now = w.minute
        state = w.state
        orders = self._raid_orders(trip.id)
        sides = self._sides(trip.id)
        stake = 2*trip.tier+1 if self.legacy_raid_stakes else 0
        if (not self._eligible(actor) or actor.gold < stake or
                actor.stamina < 10 or state.caravan_raid_cooldowns.get(actor.id,0) > now or
                actor.id in sides or self._allied(actor.id,[aid for aid,s in sides.items() if s == "escort"]) or
                len(orders) >= trip.tier+1 or trip.id in state.caravan_player_raid_results):
            return None
        index = bisect_right(trip.lane.leg_ends, now-trip.departure_minute)
        towns = {(town.x,town.y) for town in w.geography.settlements}
        candidates = []
        for i in range(index,len(trip.lane.leg_ends)):
            point = trip.lane.path[i]
            if point[1]*w.geography.width+point[0] not in seen:
                break
            if point in towns:
                continue
            enter = trip.departure_minute+(trip.lane.leg_ends[i-1] if i else 0)
            leave = trip.departure_minute+trip.lane.leg_ends[i]
            if orders:
                existing = orders[0][1]
                if point != existing.rendezvous or not enter <= existing.join_minute < leave:
                    continue
            candidates.append((point,enter,leave))
        if not candidates:
            return None
        start = current_hex(w,actor)
        costs,previous = w.travel.terrain_routes(actor,{p for p,_,_ in candidates},known_only=True)
        choices = []
        for point,enter,leave in candidates:
            if point not in costs:
                continue
            walk = sum(w.travel.durations(actor,w.travel._path(start,point,previous)))
            meet = orders[0][1].join_minute if orders else max(now+RECRUIT_MINUTES,now+walk,enter)
            if now+walk <= meet < leave and meet > now:
                choices.append((meet,walk,point))
        if not choices:
            return None
        meet,walk,point = min(choices)
        return {"target":list(point),"meet_minute":meet,"meet_minutes":meet-now,
                "walk_minutes":walk,"stake":stake,"members":len(orders),
                "capacity":trip.tier+1,"max_spoils":self._loot_cap(trip)}

    @staticmethod
    def _loot_cap(trip):
        # Cash equivalent of part of the virtual manifest. Physical merchant
        # inventory accounting is 9C.5; no goods are created here.
        return 4*trip.tier+sum(n for _,n in trip.cargo)//2

    def raid_assignment(self, actor):
        c = self.world.state.caravan_raid_orders.get(actor.id)
        if not c:
            return None
        trip = self._trip_for(c)
        return {"id":trip.id,"name":trip.name,"tier":trip.tier,
                "phase":"approaching" if self.world.minute<c.walk_end else "waiting",
                "rendezvous":list(c.rendezvous),"join_minute":c.join_minute,
                "stake":c.stake,"members":len(self._raid_orders(trip.id))}

    def start_player_raid(self, actor_id, caravan_id):
        w = self.world
        actor = w._actor(actor_id)
        if type(caravan_id) is not str or len(caravan_id)>64:
            raise ActionError("Invalid caravan")
        seen = nearby_indices(w.geography,*current_hex(w,actor),sight_radius(w,actor)) & actor.explored_hexes
        trip = next((t for t in self.active_trips() if t.id==caravan_id),None)
        if not trip or trip.position(w.minute)[0][1]*w.geography.width+trip.position(w.minute)[0][0] not in seen:
            raise ActionError("Caravan is no longer in sight")
        plan = self._raid_plan(actor,trip,seen)
        if not plan:
            raise ActionError("No eligible raid rendezvous: check stamina, cooldown or opposing allegiance")
        meet,point = plan["meet_minute"],tuple(plan["target"])
        walk_end = w.minute+plan["walk_minutes"]
        self._approach(actor,point,meet,walk_end)
        actor.gold -= plan["stake"]
        w.state.caravan_raid_orders[actor.id] = CaravanRaidOrder(
            trip.id,trip.lane.origin,trip.lane.destination,trip.departure_minute,
            point,meet,walk_end,trip.arrival_minute,plan["stake"])
        self._remember_side(actor.id,trip,"raid")
        w.state.caravan_raid_cooldowns[actor.id] = w.minute+RAID_COOLDOWN
        w._emit("caravan_raid_committed",actor.id,trip.id,plan["stake"],meet)
        return self.raid_assignment(actor)

    def abandon_player_raid(self, actor_id, reason="cancelled"):
        w = self.world
        c = w.state.caravan_raid_orders.pop(actor_id,None)
        if not c:
            raise ActionError("No raid to abandon")
        actor = w.actors[actor_id]
        if actor.destination is not None:
            w.travel._stop(actor_id)
        actor.travel.paused_target = actor.travel.paused_city = None
        actor.gold += c.stake
        w._emit("caravan_raid_cancelled",actor_id,c.trip_id,reason)

    def player_raid_boundaries(self,start,end):
        return {c.join_minute for c in self.world.state.caravan_raid_orders.values()
                if start<c.join_minute<=end}

    def _cancel_raid_party(self, trip_id, reason):
        for aid,_ in self._raid_orders(trip_id):
            self.abandon_player_raid(aid,reason)

    def resolve_player_raids(self, minute):
        w = self.world
        state = w.state
        groups = defaultdict(list)
        for aid,c in sorted(state.caravan_raid_orders.items()):
            if c.join_minute==minute:
                groups[c.trip_id].append((aid,c))
        for trip_id,orders in sorted(groups.items()):
            trip = self._trip_for(orders[0][1])
            # Player attack takes precedence over a same-minute NPC ambush.
            if self.raid_minute(trip)==minute:
                guards,survived = trip.guards,True
            else:
                guards,survived = self.raid_status(trip,minute)
            if not survived or trip_id in state.caravan_player_raid_results:
                self._cancel_raid_party(trip_id,"unavailable")
                continue
            defenders = [w.actors[aid] for aid,c in sorted(state.caravan_escorts.items())
                         if c.trip_id==trip_id and c.phase=="escorting"]
            attackers = []
            for aid,c in orders:
                a = w.actors[aid]
                if (a.destination is not None or a.hp<=0 or a.defeated_until is not None or
                        current_hex(w,a)!=trip.position(minute)[0] or
                        self._allied(aid,[d.id for d in defenders])):
                    self.abandon_player_raid(aid,"unavailable")
                else:
                    attackers.append(a)
            if not attackers:
                continue
            attack_strength = sum(power(w,a) for a in attackers)
            npc_strength = guard_power(trip,guards)
            defense_strength = npc_strength+sum(power(w,d) for d in defenders)
            pairs = {tuple(sorted((a.id,d.id))) for a in attackers for d in defenders}
            repeated = any(state.caravan_pvp_pairs.get(pair,0)>minute for pair in pairs)
            for pair in pairs:
                state.caravan_pvp_pairs[pair]=minute+PAIR_WINDOW
            result = resolve_skirmish(w,trip,defenders,player_raiders=attackers,guard_count=guards)
            state.caravan_player_raid_results[trip_id]=(trip.arrival_minute,minute,result.guards,result.survived)
            treasury = w.cities[trip.lane.origin]
            # Active player defenders never increase the NPC-backed loot pool:
            # an alt sacrificing itself cannot manufacture a larger prize.
            raid_factor = fairness(npc_strength,attack_strength)
            defend_factor = fairness(attack_strength,defense_strength)
            if repeated:
                raid_factor //= 2
                defend_factor = 0
            stakes = 0
            for a in attackers:
                order = state.caravan_raid_orders.pop(a.id)
                if not self.legacy_raid_stakes or (not result.survived and a.hp>0):
                    # Refund any remaining escrow from before free raids.
                    a.gold += order.stake
                else:
                    stakes += order.stake
                state.caravan_raid_cooldowns[a.id] = minute+RAID_COOLDOWN
            if result.survived:
                if self.legacy_raid_stakes:
                    shares = allocate(stakes*defend_factor//100,defenders,result.contributions)
                    treasury.gold += stakes-sum(shares.values())
                else:
                    # Preserve the old maximum defense reward, paid by the merchant's
                    # origin treasury rather than charging would-be raiders.
                    pool = min(treasury.gold, len(attackers)*(2*trip.tier+1)*defend_factor//100)
                    shares = allocate(pool,defenders,result.contributions)
                    treasury.gold -= sum(shares.values())
            else:
                treasury.gold += stakes
                pool = min(treasury.gold,self._loot_cap(trip)*raid_factor//100)
                shares = allocate(pool,attackers,result.contributions)
                treasury.gold -= sum(shares.values())
            for a in attackers+defenders:
                amount = shares.get(a.id,0)
                a.gold += amount
                data = result.contributions[a.id]
                defeated = a.hp<=0
                side = "raid" if a in attackers else "escort"
                factor = raid_factor if side=="raid" else defend_factor
                w._emit("caravan_player_battle",a.id,trip.id,trip.name,side,result.survived,defeated,
                        len(attackers),len(defenders),guards,result.guards,result.rounds,
                        data["damage"],data["taken"],data["stamina"],amount,factor,repeated,
                        *((result.log,) if minute > self.defense_epoch else ()))
                if defeated:
                    a.defeated_until = minute+DEFEAT_RECOVERY_MINUTES
                if side=="escort" and (defeated or not result.survived):
                    self._fail(a.id,"defeated" if defeated else "destroyed")
            if not result.survived:
                for aid,c in list(state.caravan_escorts.items()):
                    if c.trip_id==trip_id:
                        self._fail(aid,"destroyed")

    def prune_player_raids(self,minute):
        state = self.world.state
        for table in (state.caravan_player_raid_results,state.caravan_sides):
            for key,record in list(table.items()):
                if record[0]<=minute:
                    del table[key]
        for table in (state.caravan_raid_cooldowns,state.caravan_pvp_pairs):
            for key,expiry in list(table.items()):
                if expiry<=minute:
                    del table[key]

    def assert_player_raids(self):
        w = self.world
        state = w.state
        for aid,c in state.caravan_raid_orders.items():
            a = w.actors.get(aid)
            if (not isinstance(c,CaravanRaidOrder) or a is None or a.kind!="human" or
                    aid in state.caravan_escorts or a.destination is None or a.arrival_minute!=c.join_minute or
                    c.join_minute<=w.minute or c.join_minute>=c.arrival_minute or
                    c.walk_end>c.join_minute or not a.travel.route_hexes or a.travel.route_hexes[-1]!=c.rendezvous):
                raise AssertionError("Invalid raid commitment")
            trip = self._trip_for(c)
            if (trip.id!=c.trip_id or trip.arrival_minute!=c.arrival_minute or c.stake not in (0, 2*trip.tier+1) or
                    trip.position(c.join_minute)[0]!=c.rendezvous or c.trip_id in state.caravan_player_raid_results):
                raise AssertionError("Invalid raid rendezvous")
            orders = self._raid_orders(trip.id)
            if len(orders)>trip.tier+1 or any(o.join_minute!=c.join_minute or o.rendezvous!=c.rendezvous for _,o in orders):
                raise AssertionError("Invalid raid party")
        for tid,record in state.caravan_player_raid_results.items():
            if (type(record) is not tuple or len(record)!=4 or
                    not all(type(v) is int for v in record[:3]) or record[0]<=w.minute or
                    record[1]>w.minute or not 0<=record[2]<=8 or type(record[3]) is not bool):
                raise AssertionError("Invalid player raid result")
        for tid,(expiry,history) in state.caravan_sides.items():
            if type(expiry) is not int or expiry<=w.minute or any(aid not in w.actors or side not in ("raid","escort") for aid,side in history.items()):
                raise AssertionError("Invalid caravan allegiance history")
        for aid,expiry in state.caravan_raid_cooldowns.items():
            if aid not in w.actors or type(expiry) is not int or expiry<=w.minute:
                raise AssertionError("Invalid raid cooldown")
        for pair,expiry in state.caravan_pvp_pairs.items():
            if len(pair)!=2 or pair[0]>=pair[1] or any(aid not in w.actors for aid in pair) or type(expiry) is not int or expiry<=w.minute:
                raise AssertionError("Invalid raid opponent history")
