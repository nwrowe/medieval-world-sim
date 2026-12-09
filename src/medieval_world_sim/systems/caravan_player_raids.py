"""9C.4: physically coordinated player raids; no remote participation or minted loot."""
from bisect import bisect_right
from collections import defaultdict
from dataclasses import replace
from ..core.entities import Actor, CaravanRaidOrder
from ..core.exploration import current_hex, nearby_indices, sight_radius
from ..equipment import effective_attack, effective_defense
from ..errors import ActionError
from .combat import ATTACK_STAMINA_COST, ARMOR_SLOTS, DEFEAT_RECOVERY_MINUTES, GUARD_STAMINA, physical_impact
from .duels import MAGIC_STAMINA_COST
from .combat_rounds import counter_round
from .caravan_combat import SkirmishResult, battle_roll, resolve_skirmish
from ..content.combat_attributes import ATTRIBUTES, guard_attributes

RAID_COOLDOWN = 60
PAIR_WINDOW = 1440
RECRUIT_MINUTES = 3
BATTLE_MINUTES = 60
MAX_TURNS = 10  # historical replay
MAX_TARGET_ROUNDS = 15


def power(world, actor):
    """Full capacity, not current HP: intentionally injuring oneself cannot farm bonuses."""
    weapon = actor.equipped.get("weapon")
    attack = effective_attack(world.gear[weapon]) if weapon is not None else 3
    armor = sum(effective_defense(world.gear[actor.equipped[s]])
                for s in ARMOR_SLOTS if s in actor.equipped)
    attributes = (sum(world.combat.effective_attribute(actor,k) for k in ATTRIBUTES)/3
                  if world.state.combat_attributes_v2 else actor.strength+actor.defense)
    return actor.max_hp + round(4*(attributes+attack+armor))


def guard_power(trip, guards, modern=False):
    if modern:
        value = 13+4*trip.tier
        return guards*(14+4*trip.tier+round(4*((5*value+6+trip.tier)/3+3)))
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
                actor.stamina < (10 if w.combat.legacy_swing_stamina else ATTACK_STAMINA_COST) or state.caravan_raid_cooldowns.get(actor.id,0) > now or
                actor.id in sides or self._allied(actor.id,[aid for aid,s in sides.items() if s == "escort"]) or
                len(orders) >= trip.tier+1 or trip.id in state.caravan_battles or trip.id in state.caravan_player_raid_results):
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
            passengers = [w.actors[aid] for aid,c in sorted(state.caravan_escorts.items())
                          if c.trip_id==trip_id and c.phase=="escorting"]
            defenders = [d for d in passengers if self.legacy_escort_rules or self.can_defend(d)]
            attackers = []
            for aid,c in orders:
                a = w.actors[aid]
                if (a.destination is not None or a.hp<=0 or a.defeated_until is not None or
                        current_hex(w,a)!=trip.position(minute)[0] or
                        self._allied(aid,[d.id for d in passengers])):
                    self.abandon_player_raid(aid,"unavailable")
                else:
                    attackers.append(a)
            if not attackers:
                continue
            attack_strength = sum(power(w,a) for a in attackers)
            npc_strength = guard_power(trip,guards,w.state.combat_attributes_v2)
            defense_strength = npc_strength+sum(power(w,d) for d in defenders)
            pairs = {tuple(sorted((a.id,d.id))) for a in attackers for d in defenders}
            repeated = any(state.caravan_pvp_pairs.get(pair,0)>minute for pair in pairs)
            for pair in pairs:
                state.caravan_pvp_pairs[pair]=minute+PAIR_WINDOW
            if not self.legacy_auto_raids:
                self._begin_battle(trip, attackers, defenders, guards, attack_strength,
                                   npc_strength, defense_strength, repeated)
                continue
            result = resolve_skirmish(w,trip,defenders,player_raiders=attackers,guard_count=guards)
            self._settle_battle(trip, attackers, defenders, guards, result,
                                attack_strength, npc_strength, defense_strength, repeated)

    def _settle_battle(self, trip, attackers, defenders, guards, result,
                       attack_strength, npc_strength, defense_strength, repeated,
                       *, interactive=False, withdrawn=(), draw_reason=None):
        w = self.world
        state = w.state
        minute = w.minute
        trip_id = trip.id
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
            order = state.caravan_raid_orders.pop(a.id, None)
            stake = order.stake if order else 0
            if not self.legacy_raid_stakes or (not result.survived and a.hp>0):
                # Refund any remaining escrow from before free raids.
                a.gold += stake
            else:
                stakes += stake
            if a.id not in withdrawn:
                state.caravan_raid_cooldowns[a.id] = minute+RAID_COOLDOWN
        if draw_reason:
            shares = {}
            treasury.gold += stakes
        elif result.survived:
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
            shares = allocate(pool,[a for a in attackers if a.id not in withdrawn],result.contributions)
            treasury.gold -= sum(shares.values())
        for a in attackers+defenders:
            amount = shares.get(a.id,0)
            a.gold += amount
            data = result.contributions[a.id]
            defeated = a.hp<=0 and a.id not in withdrawn
            side = "raid" if a in attackers else "escort"
            factor = raid_factor if side=="raid" else defend_factor
            w._emit("caravan_player_battle",a.id,trip.id,trip.name,side,result.survived,defeated,
                    len(attackers),len(defenders),guards,result.guards,result.rounds,
                    data["damage"],data["taken"],data["stamina"],amount,factor,repeated,
                    *((result.log, True, a.id in withdrawn, draw_reason) if interactive and draw_reason else (result.log, True, a.id in withdrawn) if interactive else (result.log,) if minute > self.defense_epoch else ()))
            if defeated:
                a.defeated_until = minute+DEFEAT_RECOVERY_MINUTES
            if side=="escort" and (not result.survived or (defeated and self.legacy_escort_rules)):
                self._fail(a.id,"defeated" if defeated else "destroyed")
        if not result.survived:
            for aid,c in list(state.caravan_escorts.items()):
                if c.trip_id==trip_id:
                    self._fail(aid,"destroyed")


    def battle_for(self, actor_id):
        return next((b for b in self.world.state.caravan_battles.values()
                     if (actor_id in b["attackers"] and actor_id not in b["withdrawn"]) or actor_id in b["defenders"]), None)

    def _begin_battle(self, trip, attackers, defenders, guards, attack_power, npc_power, defense_power, repeated):
        w = self.world
        state = w.state
        now = w.minute
        battle = {"trip_id": trip.id, "origin": trip.lane.origin, "destination": trip.lane.destination,
                  "departure": trip.departure_minute, "start": now, "deadline": now+BATTLE_MINUTES if self.legacy_timed_battles else None,
                  "attackers": [a.id for a in attackers], "defenders": [d.id for d in defenders],
                  "guards": {f"{trip.id}:guard:{i}": 14+4*trip.tier for i in range(guards)},
                  "guards_before": guards, "attack_power": attack_power, "npc_power": npc_power,
                  "defense_power": defense_power, "repeated": repeated, "round": 0, "log": [],
                  "turns": {a.id: 0 for a in attackers}, "withdrawn": [],
                  "wards": {a.id: a.magic.ward_charge for a in attackers},
                  "contributions": {a.id: {"damage": 0, "taken": 0, "stamina": 0}
                                    for a in attackers+defenders}}
        if not self.legacy_group_rounds:
            battle.update(group_rounds=True, acted=[], protection={})
        if not w.combat.legacy_combat_limits:
            battle["deadline_at"] = w.combat.deadline(180)
        state.caravan_battles[trip.id] = battle
        state.caravan_delays[trip.id] = (now, now+BATTLE_MINUTES, trip.arrival_minute)
        self._active_minute = None
        # Orders for raiders have arrived. Refund any old escrow; the battle
        # record owns participation separately from travel commitments.
        for a in attackers:
            order = state.caravan_raid_orders.pop(a.id)
            a.gold += order.stake
            a.magic.ward_charge = 0
            state.last_duels.pop(a.id, None)
        # Pending approaches cannot attach to a stopped, contested wagon.
        for aid, c in list(state.caravan_escorts.items()):
            if c.trip_id != trip.id:
                continue
            if c.phase != "escorting":
                self._fail(aid, "raid interrupted rendezvous")
                continue
            w.travel._stop(aid)
            a = w.actors[aid]
            a.travel.paused_city = a.travel.paused_target = None
            state.caravan_escorts[aid] = replace(c, phase="fighting", arrival_minute=trip.arrival_minute+BATTLE_MINUTES)
        if trip.id in state.caravan_sides:
            _, history = state.caravan_sides[trip.id]
            state.caravan_sides[trip.id] = (trip.arrival_minute+BATTLE_MINUTES, history)
        if not any(t.hp > 0 for t in self._targets(battle)):
            self._finish_battle(battle, survived=False)

    def _battle_trip(self, battle):
        lane = next(l for l in self.lanes() if (l.origin,l.destination)==(battle["origin"],battle["destination"]))
        return self.trip(lane,battle["departure"])

    def _targets(self, battle):
        w = self.world
        trip = self._battle_trip(battle)
        guards = []
        for aid, hp in battle["guards"].items():
            a = Actor(aid, "npc", gold=0)
            a.strength = a.defense = 2+trip.tier
            if w.state.combat_attributes_v2:
                guard_attributes(a, trip.tier)
            a.max_hp, a.hp = 14+4*trip.tier, hp
            guards.append(a)
        return guards + [w.actors[aid] for aid in battle["defenders"]]

    def _raid_record(self, battle, actor, target, weapon, cost, damage, critical=False, outcome=None, *, physical=False, blocked=0):
        damage = max(0, damage)
        strike = {"round": battle["round"], "attacker": actor.id, "target": target.id,
                  "weapon": weapon, "outcome": outcome or ("hit" if damage else "miss"),
                  "damage": damage, "critical": critical, "remaining_hp": target.hp,
                  "max_hp": target.max_hp, "stamina": cost}
        if physical:
            strike.update(physical_impact(actor, target, battle["round"], damage, critical, blocked,
                                          region=self.world.combat.region_for(actor,target,battle["round"])))
        battle["log"].append(strike)
        for aid, key, value in ((actor.id,"damage",damage), (actor.id,"stamina",cost),
                                (target.id,"taken",damage)):
            if aid in battle["contributions"]:
                battle["contributions"][aid][key] += value
        # Immediate defender HUD feedback; the final report retains the same
        # full log without replaying these hits a second time.
        if target.id in battle["defenders"] and damage:
            self.world._emit("caravan_defensive_hit", target.id, battle["trip_id"], strike)
        if target.id in battle["guards"]:
            battle["guards"][target.id] = target.hp

    def _counter(self, battle, target, attacker, protection=0):
        if target.hp <= 0 or attacker.hp <= 0:
            return 0
        label, slot, _ = self.world.combat.melee_option(target, "dagger" if not target.equipped.get("weapon") and target.equipped.get("secondary") else "strike")
        before = attacker.hp
        raw, critical = self.world.combat.duel_strike(target, attacker, slot or "unarmed",
                                                    region=self.world.combat.region_for(target,attacker,battle["round"]))
        damage = min(before, max(0, raw-protection-battle["wards"].get(attacker.id,0)))
        attacker.hp = before-damage
        battle["wards"][attacker.id] = 0
        self._raid_record(battle,target,attacker,label,0,damage,critical, physical=True, blocked=max(0, raw-damage) if not damage else 0)
        return min(protection, raw)

    def _living_raiders(self, battle):
        return [self.world.actors[aid] for aid in battle["attackers"]
                if aid not in battle["withdrawn"] and self.world.actors[aid].hp > 0]

    def _require_turn(self, battle, actor_id):
        if battle.get("group_rounds") and actor_id in battle["acted"]:
            raise ActionError("Waiting for the other raiders to act")

    def _next_round(self, battle):
        return battle["round"] + (not battle.get("group_rounds") or not battle["acted"])

    def _record_turn(self, battle, actor_id, protection=0):
        battle["round"] = self._next_round(battle)
        battle["turns"][actor_id] += 1
        if battle.get("group_rounds"):
            battle["acted"].append(actor_id)
            battle["protection"][actor_id] = protection

    def _complete_group_round(self, battle):
        """Resolve one shared response phase after every living raider has acted."""
        raiders = self._living_raiders(battle)
        defenders = self._targets(battle)
        if not raiders or not any(d.hp > 0 for d in defenders):
            return self._check_battle(battle)
        if any(a.id not in battle["acted"] for a in raiders):
            return {"outcome": "ongoing", "round": battle["round"]}
        def respond(defender, raider):
            reserve = battle["protection"].get(raider.id, 0)
            used = self._counter(battle, defender, raider, reserve)
            battle["protection"][raider.id] = max(0, reserve - used)
        counter_round(defenders, raiders, battle["round"], respond)
        battle["acted"].clear()
        battle["protection"].clear()
        if (self._living_raiders(battle) and not self.world.combat.legacy_combat_limits and
                any(d.hp > 0 and self.target_rounds(battle, None, d.id) >= MAX_TARGET_ROUNDS
                    for d in self._targets(battle))):
            self.finish_draw(battle, "round_limit")
            return {"outcome": "draw"}
        return self._check_battle(battle)

    def max_turns(self, battle):
        return (MAX_TURNS if self.world.combat.legacy_combat_limits
                else MAX_TARGET_ROUNDS * (len(battle["guards"]) + len(battle["defenders"])))

    def target_rounds(self, battle, actor_id, target_id):
        if battle.get("group_rounds"):
            return len({s["round"] for s in battle["log"]
                        if s["attacker"] in battle["attackers"] and s["target"] == target_id})
        return sum(s["attacker"] == actor_id and s["target"] == target_id for s in battle["log"])

    def raid_turn(self, actor_id, target_id, move, node_id):
        w = self.world
        battle = self.battle_for(actor_id)
        if not battle or actor_id not in battle["attackers"] or actor_id in battle["withdrawn"]:
            raise ActionError("No active caravan raid")
        a = w.actors[actor_id]
        self._require_turn(battle, actor_id)
        if a.hp <= 0 or battle["turns"][actor_id] >= self.max_turns(battle):
            raise ActionError("No attacks remaining")
        target = next((t for t in self._targets(battle) if t.id == target_id and t.hp > 0), None)
        if target is None:
            raise ActionError("Choose a living caravan defender")
        if move not in ("strike","fists","dagger","guard","cast") or not isinstance(node_id,str) or (move != "cast" and node_id):
            raise ActionError("Unknown combat move")
        w._emit("caravan_raid_move", actor_id, battle["trip_id"], self._next_round(battle), move)
        protection = 0
        critical = False
        physical = move in ("strike", "fists", "dagger")
        before = target.hp
        if move in ("strike","fists","dagger"):
            label, slot, cost = w.combat.melee_option(a, move)
            cost = w.combat.raid_move_cost(battle, actor_id, cost)
            if a.stamina < cost:
                raise ActionError("Not enough stamina")
            a.stamina -= cost
            _, critical = w.combat.duel_strike(a,target,slot or "unarmed",region=w.combat.region_for(a,target,self._next_round(battle)))
        elif move == "guard":
            label, cost, protection = "Guard", w.combat.raid_move_cost(battle, actor_id, GUARD_STAMINA), 6
            if a.stamina < cost:
                raise ActionError("Not enough stamina")
            a.stamina -= cost
        else:
            node = w.spell_system._ready(a,node_id)
            cost = MAGIC_STAMINA_COST
            if node.school in ("enchantment","divination"):
                physical = True
                spell_weapon, _, swing_cost = w.combat.melee_option(a,"strike")
                cost += swing_cost
            cost = w.combat.raid_move_cost(battle, actor_id, cost)
            if a.stamina < cost:
                raise ActionError("Not enough stamina")
            a.stamina -= cost
            _, protection, description = w.spell_system.combat_cast(a,target,node_id,region=w.combat.region_for(a,target,self._next_round(battle)))
            critical = "critical hit" in description
            label = node_id.split(".")[-1].replace("_"," ").title()
            if physical and not self.legacy_timed_battles:
                label = spell_weapon + " (" + label + ")"
        self._record_turn(battle, actor_id, protection)
        self._raid_record(battle,a,target,label,cost,before-target.hp,critical,
                          "guard" if move == "guard" else "cast" if move == "cast" and before == target.hp else None, physical=physical)
        if battle.get("group_rounds"):
            return self._complete_group_round(battle)
        self._counter(battle,target,a,protection)
        if (not w.combat.legacy_combat_limits and a.hp > 0 and target.hp > 0
                and self.target_rounds(battle, actor_id, target_id) >= MAX_TARGET_ROUNDS):
            self.finish_draw(battle, "round_limit")
            return {"outcome": "draw"}
        return self._check_battle(battle)

    def flee_battle(self, actor_id):
        battle = self.battle_for(actor_id)
        if not battle or actor_id not in battle["attackers"] or actor_id in battle["withdrawn"]:
            raise ActionError("No active caravan raid")
        a = self.world.actors[actor_id]
        self._require_turn(battle, actor_id)
        if a.hp <= 0 or battle["turns"][actor_id] >= self.max_turns(battle):
            raise ActionError("No turns remaining")
        roll = getattr(self.world,"_flee_success",None)
        if roll is None:
            roll = bool(battle_roll(self.world.seed,battle["trip_id"],actor_id,battle["round"],"flee")%2)
        self.world._emit("caravan_raid_move", actor_id, battle["trip_id"], self._next_round(battle), "flee")
        self._record_turn(battle, actor_id)
        target = next((t for t in self._targets(battle) if t.hp > 0),None)
        if target:
            self._raid_record(battle,a,target,"Flee",0,0,outcome="fled" if roll else "flee_failed")
        if roll:
            battle["withdrawn"].append(actor_id)
            self.world.state.caravan_raid_cooldowns[actor_id] = self.world.minute+RAID_COOLDOWN
            self.world.state.last_duels[actor_id] = {"outcome":"fled","opponent_id":battle["trip_id"],
                "gold":0,"xp":0,"rounds":battle["round"],"log":self.battle_lines(battle),
                "role":"attacker","war_id":None,"caravan":True,
                "targets": self.raid_targets(battle, {}), **self.raid_combat_display(battle, actor_id)}
        elif target and not battle.get("group_rounds"):
            self._counter(battle,target,a)
            if (not self.world.combat.legacy_combat_limits and a.hp > 0 and target.hp > 0
                    and self.target_rounds(battle, actor_id, target.id) >= MAX_TARGET_ROUNDS):
                self.finish_draw(battle, "round_limit")
                return {"outcome": "draw", "escaped": False}
        result = self._complete_group_round(battle) if battle.get("group_rounds") else self._check_battle(battle)
        return {**result, "escaped": roll, "outcome": "fled" if roll else result["outcome"]}

    def _check_battle(self, battle):
        living_defenders = any(t.hp > 0 for t in self._targets(battle))
        available = any(self.world.actors[aid].hp > 0 and aid not in battle["withdrawn"]
                        and battle["turns"][aid] < self.max_turns(battle) for aid in battle["attackers"])
        if not living_defenders or not available:
            won = not living_defenders
            if (not won and not self.world.combat.legacy_combat_limits and
                    any(self.world.actors[aid].hp > 0 and aid not in battle["withdrawn"] for aid in battle["attackers"])):
                self.finish_draw(battle, "round_limit")
                return {"outcome": "draw"}
            self._finish_battle(battle, survived=not won)
            return {"outcome": "won" if won else "lost"}
        return {"outcome": "ongoing", "round": battle["round"]}

    def finish_draw(self, battle, reason):
        self._finish_battle(battle, survived=True, draw_reason=reason)

    def _finish_battle(self, battle, survived, draw_reason=None):
        w = self.world
        state = w.state
        trip_id = battle["trip_id"]
        start, _, base_arrival = state.caravan_delays[trip_id]
        state.caravan_delays[trip_id] = (start, w.minute, base_arrival)
        self._active_minute = None
        trip = self._battle_trip(battle)
        del state.caravan_battles[trip_id]
        if trip_id in state.caravan_sides:
            _, history = state.caravan_sides[trip_id]
            state.caravan_sides[trip_id] = (trip.arrival_minute, history)
        attackers = [w.actors[aid] for aid in battle["attackers"]]
        defenders = [w.actors[aid] for aid in battle["defenders"]]
        result = SkirmishResult(survived, sum(hp>0 for hp in battle["guards"].values()),
                                sum(a.hp>0 and a.id not in battle["withdrawn"] for a in attackers),len(attackers),battle["round"],
                                battle["contributions"],tuple(battle["log"]))
        self._settle_battle(trip, attackers, defenders, battle["guards_before"], result,
                            battle["attack_power"],battle["npc_power"],battle["defense_power"],
                            battle["repeated"],interactive=True,withdrawn=battle["withdrawn"],draw_reason=draw_reason)
        for aid, c in list(state.caravan_escorts.items()):
            if c.trip_id == trip_id and c.phase == "fighting":
                self._resume_escort(w.actors[aid],c,trip)
        for a in attackers:
            if a.id in battle["withdrawn"]:
                continue
            report = next(e.data for e in reversed(w.events) if e.kind=="caravan_player_battle" and e.data["actor_id"]==a.id)
            w.state.last_duels[a.id] = {"outcome":"fled" if a.id in battle["withdrawn"] else "draw" if draw_reason and a.hp>0 else "won" if not survived and a.hp>0 else "lost",
                **({"draw_reason": draw_reason} if draw_reason and a.hp>0 else {}),
                "opponent_id":trip.id,"gold":report["gold"],"xp":0,"rounds":battle["round"],
                "log": self.battle_lines(battle), "role":"attacker", "war_id":None, "caravan":True,
                "targets": self.raid_targets(battle, {}), **self.raid_combat_display(battle, a.id)}

    def battle_lines(self,battle):
        def name(aid):
            if aid in battle["guards"]:
                return "Caravan guard " + str(int(aid.rsplit(":",1)[1])+1)
            return "[["+aid+"]]"
        return [f"Round {s['round']}: {name(s['attacker'])} ({s['weapon']}) " +
                (f"hit {name(s['target'])}" + (f" in the {s['region'].replace('_',' ')}" if s.get("region") and not self.legacy_timed_battles else "") + f" for {s['damage']} damage" + (f" · {s['remaining_hp']} HP" if self.legacy_timed_battles else "") if s["damage"]
                 else {"guard":"guarded","cast":"cast a spell","fled":"escaped","flee_failed":"failed to escape", "blocked":f"was blocked by {name(s['target'])}"}.get(s["outcome"],f"missed {name(s['target'])}"))
                for s in battle["log"]]

    def raid_combat_display(self, battle, actor_id):
        strikes = [(i, s) for i, s in enumerate(battle["log"])
                   if actor_id in (s["attacker"], s["target"])]
        group = ({"group_rounds": True, "strikes": [
            {**s, "id": f'{battle["trip_id"]}:{i}'} for i, s in enumerate(battle["log"])]}
                 if battle.get("group_rounds") else {})
        if not strikes:
            return {"impacts": [], **group}
        last_round = strikes[-1][1]["round"]
        impacts = [{**s, "id": f'{battle["trip_id"]}:{i}'} for i, s in strikes
                   if s["round"] == last_round and "region" in s]
        target_id = next((s["target"] for _, s in reversed(strikes)
                          if s["attacker"] == actor_id), None)
        return {"impacts": impacts, "last_target_id": target_id, **group}

    def raid_targets(self, battle, names):
        return [{"id": t.id, "name": ("Caravan guard " + str(int(t.id.rsplit(":", 1)[1])+1)
                 if t.id in battle["guards"] else names.get(t.id, t.id)),
                 "hp": t.hp, "max_hp": t.max_hp,
                 **({} if self.legacy_timed_battles else {"mana": 0 if t.id in battle["guards"] else t.magic.mana,
                     "max_mana": 0 if t.id in battle["guards"] else t.magic.max_mana})} for t in self._targets(battle)]

    def battle_view(self, actor_id, names):
        battle = self.battle_for(actor_id)
        if not battle or actor_id not in battle["attackers"]:
            return None
        targets = self.raid_targets(battle, names)
        trip = self._battle_trip(battle)
        return {"caravan":True,"opponent_id":trip.id,"opponent_name":trip.name,"role":"attacker",
                "round":battle["round"] if battle.get("group_rounds") else battle["turns"][actor_id],
                **({"waiting_for_party": actor_id in battle["acted"],
                    "party_pending": [names.get(a.id, a.id) for a in self._living_raiders(battle)
                                      if a.id not in battle["acted"]]}
                   if battle.get("group_rounds") else {}),
                "max_rounds":self.max_turns(battle),"attack_started":True,
                "entry_stamina":self.world.combat.raid_move_cost(battle, actor_id, 0),
                "deadline_at":battle.get("deadline_at"),
                "target_rounds":{t["id"]: self.target_rounds(battle, actor_id, t["id"]) for t in targets},
                "targets":targets, **self.raid_combat_display(battle, actor_id), "log":self.battle_lines(battle),"pending_ward":battle["wards"][actor_id],
                "turns_remaining":max(0,self.max_turns(battle)-battle["turns"][actor_id]),"deadline":battle["deadline"],
                "withdrawn":actor_id in battle["withdrawn"]}

    def use_legacy_battle_rules(self, legacy):
        self.legacy_timed_battles = legacy
        self.world.combat.legacy_global_armor = legacy
        if not legacy:
            for battle in self.world.state.caravan_battles.values():
                battle["deadline"] = None

    def extend_battle_pauses(self, through):
        state = self.world.state
        for tid, battle in state.caravan_battles.items():
            if battle["deadline"] is not None:
                continue
            start, end, base = state.caravan_delays[tid]
            if through < end:
                continue
            end = start + BATTLE_MINUTES * (1 + (through-start)//BATTLE_MINUTES)
            state.caravan_delays[tid] = (start, end, base)
            arrival = base + end - start
            for aid, c in list(state.caravan_escorts.items()):
                if c.trip_id == tid:
                    state.caravan_escorts[aid] = replace(c, arrival_minute=arrival)
            if tid in state.caravan_sides:
                state.caravan_sides[tid] = (arrival, state.caravan_sides[tid][1])
            self._active_minute = None

    def resolve_battle_timeouts(self):
        for battle in list(self.world.state.caravan_battles.values()):
            if battle["deadline"] is not None and battle["deadline"] <= self.world.minute:
                self._finish_battle(battle, survived=True)

    def prune_player_raids(self,minute):
        state = self.world.state
        for tid,(start,end,base) in list(state.caravan_delays.items()):
            if tid not in state.caravan_battles and base+end-start <= minute:
                del state.caravan_delays[tid]
                self._active_minute = None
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
        participants = set()
        for tid,b in state.caravan_battles.items():
            trip = self._battle_trip(b)
            roster = b["attackers"]+b["defenders"]
            people = [aid for aid in roster if aid not in b["withdrawn"]]
            if (tid != trip.id or b["trip_id"] != tid or not b["attackers"] or
                    len(set(roster)) != len(roster) or participants.intersection(people) or
                    not b["start"] <= w.minute or
                    (b.get("deadline_at") is not None and (type(b["deadline_at"]) is not int or b["deadline_at"] <= 0)) or
                    trip.pause is None or trip.pause[0] != b["start"] or
                    not w.minute < trip.pause[1] or
                    (b["deadline"] is not None and (b["deadline"] != trip.pause[1] or
                     b["deadline"]-b["start"] != BATTLE_MINUTES)) or
                    trip.pause[2] != trip.departure_minute+trip.lane.duration or
                    tid in state.caravan_player_raid_results or
                    not all(aid in w.actors and w.actors[aid].kind=="human" and
                            w.actors[aid].destination is None and current_hex(w,w.actors[aid])==trip.position(w.minute)[0]
                            for aid in people) or
                    set(b["turns"]) != set(b["attackers"]) or
                    not all(0 <= n <= self.max_turns(b) for n in b["turns"].values()) or
                    (b["round"] != sum(b["turns"].values()) if not b.get("group_rounds")
                     else (b["round"] != max(b["turns"].values()) or
                           len(set(b["acted"])) != len(b["acted"]) or
                           not set(b["acted"]) <= set(b["attackers"]) or
                           set(b["protection"]) != set(b["acted"]) or
                           any(v < 0 for v in b["protection"].values()))) or
                    not set(b["withdrawn"]) <= set(b["attackers"]) or
                    any(not 0 <= hp <= 14+4*trip.tier for hp in b["guards"].values()) or
                    any(aid not in state.caravan_escorts or state.caravan_escorts[aid].phase!="fighting"
                        for aid in b["defenders"])):
                raise AssertionError("Invalid interactive caravan battle")
            participants.update(people)
        for tid,(start,end,base) in state.caravan_delays.items():
            if not 0 <= end-start or base+end-start <= w.minute:
                raise AssertionError("Invalid caravan delay")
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
