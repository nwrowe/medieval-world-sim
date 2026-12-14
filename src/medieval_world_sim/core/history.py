"""Rebuildable, transaction-aware indexes over the authoritative event log.

The log is append-only after each command commits. A rollback/checkpoint restore
replaces its list; a pending duel event can be finalized before commit. Neither
the index nor its cursors are persisted or authoritative.
"""
from collections import defaultdict, deque
from dataclasses import dataclass, field

TRADE_EVENTS = {"trade_proposed", "trade_settled", "trade_closed"}
PRIVATE_CARAVAN_EVENTS = {"caravan_raid", "caravan_player_battle",
                          "caravan_defensive_hit", "caravan_raid_move"}
COMBAT_EVENTS = {"duel_started", "duel_round", "duel_finished", "duel_fled",
                 "duel_defender_fled", "duel_draw", "duel_flee_attempt",
                 "combat", "spell_cast", *PRIVATE_CARAVAN_EVENTS}
QUEST_EVENTS = {"quest_accepted", "quest_completed", "quest_item_received", "quest_item_returned"}
CONTEXT_EVENTS = { *QUEST_EVENTS,"starter_purchase", "gear_created", "equipped", "unequipped",
                  "hex_journey_started", "hex_arrived", "travel_started", "travel_stopped",
                  "duel_started", "duel_finished", "duel_draw", "duel_fled",
                  "duel_defender_fled"}
NOTICE_EVENTS = {"caravan_raid", "caravan_player_battle", "caravan_escort_completed",
                 "caravan_escort_failed", "caravan_raid_cancelled"}


def participants(event):
    data = event.data
    if event.kind in TRADE_EVENTS:
        keys = ("maker_id", "recipient_id")
    elif event.kind in {"stable_training_completed", "company_role_changed", "company_worker_dismissed", "company_offer_revoked"}:
        keys = ("actor_id", "worker_id")
    elif event.kind == "shift_completed":
        keys = ("worker_id",)
    elif event.kind in PRIVATE_CARAVAN_EVENTS:
        keys = ("actor_id",)
    elif event.kind in COMBAT_EVENTS:
        keys = ("attacker_id", "defender_id", "winner_id", "loser_id")
    else:
        keys = ("actor_id",)
    return {data[key] for key in keys if isinstance(data.get(key), str)}


@dataclass
class Progress:
    raids: set = field(default_factory=set)
    protections: set = field(default_factory=set)
    legacy_protections: set = field(default_factory=set)
    victories: int = 0
    bounties: int = 0
    sites: set = field(default_factory=set)
    tiers: set = field(default_factory=set)
    legacy_sites: set = field(default_factory=set)
    gauntlets: int = 0
    gauntlet_contender: bool = False
    races: int = 0
    wins: int = 0
    arrived: bool = False
    challenger: bool = False
    guild_founder: bool = False

    def apply(self, event):
        d, kind = event.data, event.kind
        if kind in ("caravan_raid", "caravan_player_battle"):
            if d.get("draw_reason") or d.get("withdrawn"):
                return
            if d.get("side", "escort") == "escort" and d.get("survived"):
                if not d.get("defeated") and d.get("damage", 0) > 0:
                    self.legacy_protections.add(d["caravan_id"])
                if d.get("damage", 0) > 0 or d.get("taken", 0) > 0:
                    self.protections.add(d["caravan_id"])
            elif (d.get("side") == "raid" and not d.get("survived")
                  and not d.get("defeated") and d.get("damage", 0) > 0):
                self.raids.add(d["caravan_id"])
        elif kind == "bounty_completed":
            self.bounties += 1
        elif kind == "encounter_finished" and d.get("outcome") == "won":
            self.victories += 1
            self.sites.add(d["site_id"])
            if d.get("tier") is None:
                self.legacy_sites.add(d["site_id"])
            else:
                self.tiers.add(d["tier"])
        elif kind == "gauntlet_finished" and d.get("status") == "completed" and d.get("cleared") == 10:
            self.gauntlets += 1
        elif kind == "gauntlet_bout_won" and d.get("stage", 0) >= 5:
            self.gauntlet_contender = True
        elif kind in ("horse_raced", "arena_race_completed"):
            self.races += 1
            self.wins += d.get("placing") == 1
        elif kind == "arrived":
            self.arrived = True
        elif kind == "duel_finished":
            self.challenger = True
        elif kind == "guild_founded":
            self.guild_founder = True


PROGRESS_EVENTS = {"caravan_raid", "caravan_player_battle", "bounty_completed",
                   "encounter_finished", "gauntlet_finished", "gauntlet_bout_won",
                   "horse_raced", "arena_race_completed", "arrived", "duel_finished",
                   "guild_founded"}


class HistoryIndex:
    def __init__(self):
        self._reset(None)

    def _reset(self, source):
        self.source = source
        self.cursor = 0
        self.tail = None
        self.recent = defaultdict(lambda: deque(maxlen=500))
        self.context = defaultdict(list)
        self.notices = defaultdict(list)
        self.duels = defaultdict(list)
        self.progress = defaultdict(Progress)
        self.last_investigation = {}
        self.completed_bounties = defaultdict(set)
        self.market_open = {}
        self.market_sales = defaultdict(lambda: deque(maxlen=20))

    def sync(self, source):
        # Compare identity as well as length. A failed action can append and
        # then roll back to exactly the same event count as an earlier read.
        if (source is not self.source or len(source) < self.cursor
                or (self.cursor and source[self.cursor - 1] is not self.tail)):
            self._reset(source)
        for pos in range(self.cursor, len(source)):
            event = source[pos]
            data = event.data
            if event.kind == "offer_posted" and all(k in data for k in ("offer_id", "item", "seller_id", "quantity")):
                self.market_open[data["offer_id"]] = (data["item"], data["seller_id"], data["quantity"])
            elif event.kind == "offer_filled":
                offer_id = data.get("offer_id")
                listing = self.market_open.get(offer_id)
                if listing and data.get("quantity", 0) > 0 and data.get("total_price", 0) > 0:
                    item, seller, count = listing
                    quantity = data["quantity"]
                    if data.get("buyer_id") != seller:
                        self.market_sales[item].append((quantity, data["total_price"]))
                    if count <= quantity:
                        self.market_open.pop(offer_id, None)
                    else:
                        self.market_open[offer_id] = (item, seller, count - quantity)
            elif event.kind == "offer_canceled":
                self.market_open.pop(data.get("offer_id"), None)
            ids = participants(event)
            # None represents the legacy single-player (unfiltered) view.
            for actor_id in (*ids, None):
                if event.kind != "hex_journey_started":
                    self.recent[actor_id].append(pos)
                if event.kind in CONTEXT_EVENTS:
                    self.context[actor_id].append(pos)
                if event.kind.startswith("duel_"):
                    self.duels[actor_id].append(pos)
            actor_id = event.data.get("actor_id")
            if isinstance(actor_id, str):
                if event.kind == "site_investigated":
                    self.last_investigation[actor_id] = event.minute
                elif event.kind == "bounty_completed" and isinstance(event.data.get("site_id"), str):
                    self.completed_bounties[actor_id].add(event.data["site_id"])
            if event.kind in NOTICE_EVENTS and isinstance(actor_id, str):
                self.notices[actor_id].append(pos)
            if event.kind in PROGRESS_EVENTS:
                owner = event.data.get("winner_id") if event.kind == "duel_finished" else actor_id
                if isinstance(owner, str):
                    self.progress[owner].apply(event)
        self.cursor = len(source)
        self.tail = source[-1] if source else None
        return self

    def chronicle(self, actor_id, multiplayer, include_notices):
        scope = actor_id if multiplayer else None
        recent = self.recent.get(scope, ())
        cutoff = recent[0] if recent else self.cursor
        positions = set(recent)
        positions.update(self.context.get(scope, ()))
        if include_notices:
            positions.update(self.notices.get(actor_id, ()))
        return ((pos >= cutoff or self.source[pos].kind in QUEST_EVENTS, self.source[pos]) for pos in sorted(positions))

    def duel_events(self, actor_id):
        return (self.source[pos] for pos in reversed(self.duels.get(actor_id, ())))
