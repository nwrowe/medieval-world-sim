"""Optional, private site encounters and escrowed city bounties."""
from ..content.encounters import profile, enemy_id, enemy_site, tutorial_thief_site
from ..content.tutorial import THIEF_SITE_ID, ROUTE_VERSIONS
from ..content.combat_attributes import set_attributes
from ..core.entities import Actor, DuelState
from ..core.exploration import current_hex
from ..errors import ActionError
from .magic import grow_mana_capacity
from .combat import ATTACK_STAMINA_COST

BOUNTY_DURATION = 1440
REWARDS = (8, 18, 36, 65)
RETRY_MINUTES = 15
VICTORY_MINUTES = 60

class EncounterSystem:
    def __init__(self, world):
        self.world = world
        self.legacy_rules = False

    def site(self, site_id, actor_id=None):
        site = tutorial_thief_site(self.world, actor_id) if site_id == THIEF_SITE_ID else next((s for s in self.world.geography.sites if s.id == site_id), None)
        if not site or not profile(self.world, site):
            raise ActionError("Unknown encounter site")
        return site

    def spec_for_enemy(self, identifier):
        from .arena import enemy_spec
        arena = enemy_spec(identifier)
        if arena:
            return arena
        from ..content.dungeons import enemy_room, DUNGEONS
        dungeon = enemy_room(identifier)
        if dungeon:
            site_id, _, room = dungeon
            return room.encounter(DUNGEONS[site_id].name)
        site_id = enemy_site(identifier)
        return profile(self.world, self.site(site_id, identifier.split(":", 2)[2])) if site_id else None

    def _local(self, actor):
        if not self.world.state.combat_attributes_v2 or actor.kind != "human":
            raise ActionError("Encounters are unavailable")
        if actor.destination or actor.hp <= 0 or actor.defeated_until is not None:
            raise ActionError("Stop traveling and recover before acting")
        if self.world.caravans.battle_for(actor.id) or any(
                actor.id in (d.attacker_id, d.defender_id, *d.assistants)
                for d in self.world.state.duels.values()):
            raise ActionError("Finish your current combat first")

    def cooldown(self, actor_id, site_id):
        return max(0, self.world.state.pve_cooldowns.get((actor_id, site_id), 0) - self.world.minute)

    def view_site(self, actor_id, site):
        spec = profile(self.world, site)
        if spec is None:
            return None
        actor = self.world._actor(actor_id)
        return {"site_id": site.id, "name": spec.name, "enemy": spec.enemy,
                "tier": spec.tier, "archetype": spec.archetype,
                "x": site.x, "y": site.y, "cooldown": self.cooldown(actor_id, site.id),
                "available": (self.world.state.combat_attributes_v2 and
                              not actor.destination and actor.hp > 0 and actor.defeated_until is None
                              and actor_id not in self.world.state.caravan_escorts
                              and actor_id not in self.world.state.caravan_raid_orders
                              and not self.cooldown(actor_id, site.id))}

    def local_target(self, actor_id, site):
        """A private target exists only for its contract holder at the site."""
        active = self.world.state.bounties.get(actor_id)
        actor = self.world._actor(actor_id)
        if (not active or active[1] != site.id or active[3] <= self.world.minute
                or actor.wilderness_hex != (site.x, site.y) or actor.destination):
            return None
        target = self.view_site(actor_id, site)
        if target:
            target["available"] = (target["available"]
                and actor.stamina >= (2 if self.world.combat.legacy_swing_stamina else ATTACK_STAMINA_COST)
                and not any(actor_id in (d.attacker_id, d.defender_id, *d.assistants)
                            for d in self.world.state.duels.values())
                and not self.world.caravans.battle_for(actor_id))
        return target

    def offers(self, actor):
        from ..worldgen.hexgrid import hex_distance
        origin = self.world.geography_settlements[actor.city]
        completed = () if self.legacy_rules else self.world.history_index.completed_bounties.get(actor.id, ())
        sites = [s for s in self.world.geography.sites if s.id not in completed and profile(self.world, s)]
        return sorted(sites, key=lambda s: (hex_distance((origin.x, origin.y), (s.x, s.y)), s.id))[:6]

    def view(self, actor_id):
        w = self.world
        actor = w._actor(actor_id)
        active = w.state.bounties.get(actor_id)
        contract = None
        if active:
            city, site_id, reward, expires = active
            contract = {**self.view_site(actor_id, self.site(site_id)), "city": city,
                        "reward": reward, "expires_at": expires,
                        "remaining_minutes": max(0, expires-w.minute)}
        available = []
        if w.state.combat_attributes_v2 and not actor.destination and actor.wilderness_hex is None:
            for site in self.offers(actor):
                spec = profile(w, site)
                reward = REWARDS[spec.tier-1]
                available.append({**self.view_site(actor_id, site), "reward": reward,
                    "available": (not active and actor.hp > 0 and actor.defeated_until is None
                                  and w.cities[actor.city].gold >= reward and not self.cooldown(actor_id, site.id))})
        return {"active": contract, "offers": available}

    def accept(self, actor_id, site_id):
        w = self.world
        actor = w._actor(actor_id)
        self._local(actor)
        city = w._at_city(actor)
        if actor_id in w.state.bounties:
            raise ActionError("Finish or cancel your current bounty")
        site = self.site(site_id)
        if site not in self.offers(actor) or self.cooldown(actor_id, site_id):
            raise ActionError("This bounty is not available here")
        reward = REWARDS[profile(w, site).tier-1]
        if w.cities[city].gold < reward:
            raise ActionError("The treasury cannot fund this bounty")
        w.cities[city].gold -= reward
        w.state.bounties[actor_id] = (city, site.id, reward, w.minute+BOUNTY_DURATION)
        # A contract reveals its destination only, not the surrounding route.
        actor.explored_hexes.add(site.y*w.geography.width+site.x)
        w._emit("bounty_accepted", actor_id, site.id, profile(w, site).name, reward, city)
        return self.view(actor_id)["active"]

    def cancel(self, actor_id):
        actor = self.world._actor(actor_id)
        self._local(actor)
        if actor_id not in self.world.state.bounties:
            raise ActionError("No active bounty")
        self._refund(actor_id, "bounty_cancelled")
        return {"cancelled": True}

    def _refund(self, actor_id, kind):
        w = self.world
        city, site_id, reward, _ = w.state.bounties.pop(actor_id)
        w.cities[city].gold += reward
        w._emit(kind, actor_id, site_id, profile(w, self.site(site_id)).name, reward)

    def settle(self):
        for aid, (_, _, _, expires) in list(self.world.state.bounties.items()):
            if expires <= self.world.minute:
                self._refund(aid, "bounty_expired")

    def start(self, actor_id, site_id):
        w = self.world
        actor = w._actor(actor_id)
        self._local(actor)
        if actor_id in w.state.caravan_escorts or actor_id in w.state.caravan_raid_orders:
            raise ActionError("Finish your caravan assignment first")
        if actor.stamina < (2 if w.combat.legacy_swing_stamina else ATTACK_STAMINA_COST):
            raise ActionError("Not enough stamina to attack")
        site = self.site(site_id, actor_id)
        if actor.wilderness_hex != (site.x, site.y) or current_hex(w, actor) != (site.x, site.y):
            raise ActionError("Travel to the encounter site first")
        active = w.state.bounties.get(actor_id)
        if site_id == THIEF_SITE_ID:
            if not w.story_system.tutorial.thief_available(actor_id) or not ({"weapon", "secondary"} & actor.equipped.keys()):
                raise ActionError("Accept Elin’s quest and equip a weapon first")
        elif not self.legacy_rules and (not active or active[1] != site_id or active[3] <= w.minute):
            raise ActionError("You need an active bounty for this target")
        if self.cooldown(actor_id, site_id):
            raise ActionError("This encounter is recovering")
        return self.spawn(actor, site, profile(w, site), enemy_id(site_id, actor_id))

    def spawn(self, actor, site, spec, identifier, *, level=None, base_stat=None):
        """Shared transient PvE opponent setup, with optional dungeon tuning."""
        w = self.world
        actor_id, site_id = actor.id, site.id
        foe = Actor(identifier, "npc", city=actor.city, gold=0)
        foe.discovered_cities.add(actor.city)
        foe.wilderness_hex = actor.wilderness_hex
        foe.explored_hexes.add(site.y*w.geography.width+site.x)
        foe.level = level if level is not None else (1, 3, 5, 8)[spec.tier-1]
        foe.hp = foe.max_hp = 24+4*(foe.level-1)
        grow_mana_capacity(foe)
        v = base_stat if base_stat is not None else (10, 35, 120, 450)[spec.tier-1]
        stats = dict(strength=v, defense=v, precision=v, agility=v, focus=v, resolve=v)
        if spec.archetype == "mage":
            stats.update(strength=max(1,v//2), defense=max(1,v//2), focus=v*2, resolve=v*2)
        elif spec.archetype == "undead":
            stats.update(defense=v*2, agility=max(1,v//2), resolve=max(1,v//2))
        else:
            stats.update(precision=v*2, focus=max(1,v//2), resolve=max(1,v//2))
        set_attributes(foe, stats)
        if site_id == THIEF_SITE_ID:
            # Keep the normal level-one maximum (24 HP) for the new story,
            # but preserve the original weakened opponent in earlier journals.
            if w.state.stories.get(actor_id, {}).get("version") not in ROUTE_VERSIONS:
                foe.hp = 8
            set_attributes(foe, dict(strength=1, defense=1, precision=1, agility=1, focus=1, resolve=1))
        foe.progression.combat_allocated = True
        w.actors[foe.id] = foe
        ward = actor.magic.ward_charge
        actor.magic.ward_charge = 0
        w.state.last_duels.pop(actor_id, None)
        w.state.duels[actor_id] = DuelState(actor_id, foe.id, pending_ward=ward)
        w._emit("duel_started", actor_id, foe.id, 0)
        return {"opponent_id": foe.id, "site_id": site.id}

    def finish(self, duel, outcome):
        w = self.world
        aid = duel.attacker_id
        site_id = enemy_site(duel.defender_id)
        site = self.site(site_id, aid)
        spec = profile(w, site)
        w.state.pve_cooldowns[(aid, site_id)] = w.minute+(VICTORY_MINUTES if outcome == "won" else RETRY_MINUTES)
        reward = 0
        active = w.state.bounties.get(aid)
        if outcome == "won" and active and active[1] == site_id and active[3] > w.minute:
            _, _, reward, _ = w.state.bounties.pop(aid)
            w.actors[aid].gold += reward
            w._emit("bounty_completed", aid, site_id, spec.name, reward)
        drops = w.story_system.tutorial.award_encounter_items(aid, spec.quest_drops) if outcome == "won" and spec.quest_drops else []
        w._emit("encounter_finished", aid, site_id, spec.name, outcome, reward, spec.tier)
        return reward, drops

    def counter(self, foe, player, region):
        """Enemy-owned spell/weapon choice uses the same combat rolls and pairs."""
        spec = self.spec_for_enemy(foe.id)
        if spec and spec.archetype == "mage" and foe.magic.mana >= 3:
            combat = self.world.combat
            hit, crit, _ = combat._duel_rolls(foe, player)
            foe.magic.mana -= 3
            if not combat.hit_succeeds(foe, player, hit):
                return 0, False, "arcane bolt"
            critical = crit < combat.critical_rate(foe)
            damage = combat.magic_damage(foe, player, spec.attack)
            if critical:
                damage = min(player.hp, (3*damage+1)//2)
            player.hp -= damage
            return damage, critical, "arcane bolt"
        if spec:
            damage, critical = self.world.combat.duel_strike(foe, player, "unarmed", region=region)
            return damage, critical, spec.weapon
        return None
