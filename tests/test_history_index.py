"""Derived history must match event semantics and survive rolled-back branches."""
from copy import deepcopy
from unittest import TestCase
from medieval_world_sim.core.engine import WorldEngine
from medieval_world_sim.core.entities import Actor, WorldEvent
from medieval_world_sim.core.transactions import history_memo
from medieval_world_sim.systems.merits import pve_progress
from medieval_world_sim.web.projection import activity_projection


class HistoryIndexTests(TestCase):
    def setUp(self):
        self.w = WorldEngine([Actor("a", "human"), Actor("b", "human")])

    def event(self, kind, **data):
        self.w.events.append(WorldEvent(0, kind, (), len(self.w.events)+1, data=data))

    def test_progress_and_rollback_same_length(self):
        w = self.w
        self.event("encounter_finished", actor_id="a", outcome="won", site_id="one", tier=2)
        self.event("caravan_player_battle", actor_id="a", caravan_id="c", side="escort",
                   survived=True, defeated=True, damage=0, taken=3)
        self.event("caravan_player_battle", actor_id="a", caravan_id="c", side="escort",
                   survived=True, defeated=False, damage=2)
        self.event("caravan_player_battle", actor_id="b", caravan_id="c", side="raid",
                   survived=False, defeated=False, damage=9)
        self.assertEqual(pve_progress(w, "a"), {"victories":1,"bounties":0,"sites":1,"tier":{2}})
        self.assertEqual(len(w.history_index.progress["a"].protections), 1)
        self.assertEqual(len(w.history_index.progress["a"].legacy_protections), 1)
        self.assertEqual(len(w.history_index.progress["b"].raids), 1)
        old = deepcopy(w.state, history_memo(w.state))
        self.event("bounty_completed", actor_id="a")
        self.assertEqual(pve_progress(w, "a")["bounties"], 1)
        w.state = old
        self.event("bounty_completed", actor_id="b")
        self.assertEqual(pve_progress(w, "a")["bounties"], 0)
        self.assertEqual(pve_progress(w, "b")["bounties"], 1)

    def test_bounded_private_recent_history_and_incremental_cursor(self):
        self.event("trade_proposed", maker_id="a", recipient_id="b", trade_id=1)
        for _ in range(800):
            self.event("combat_trained", actor_id="b", attribute="precision", gain=1, stamina=5)
        self.event("arrived", actor_id="a", city="crownreach")
        idx = self.w.history_index
        self.assertEqual(len(idx.recent["b"]), 500)
        self.assertEqual(len(idx.recent["a"]), 2)
        previous = idx.cursor
        self.event("combat_trained", actor_id="a", attribute="precision", gain=1, stamina=5)
        self.assertIs(self.w.history_index, idx)
        self.assertEqual(idx.cursor, previous+1)
        self.assertEqual(len(idx.recent["a"]), 3)
        self.assertTrue(idx.progress["a"].arrived)
        self.assertFalse(idx.progress["b"].arrived)
