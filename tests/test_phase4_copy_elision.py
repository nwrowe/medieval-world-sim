"""Phase 4 rollback ownership: one world snapshot, unchanged atomic guarantees."""
from realm_fixtures import CapitalStartFixture
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from medieval_world_sim.core.engine import WorldEngine
from medieval_world_sim.core.entities import Actor
from medieval_world_sim.errors import ActionError
from medieval_world_sim.web.multiplayer import MultiplayerGame


class TransactionCopyElisionTests(CapitalStartFixture, TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.game = MultiplayerGame(Path(self.temp.name) / "world.sqlite3",
                                    require_invites=False, dev_fast_forward=True)
        self.player = self.game.register("alice", "secure test password", "Alice River")

    def tearDown(self):
        self.game.close()
        self.temp.cleanup()

    def test_single_copy_for_multiplayer_action_and_world_tick(self):
        from medieval_world_sim.web import multiplayer as service
        from medieval_world_sim.core import transactions as engine_tx
        outer_copy = service.deepcopy
        inner_copy = engine_tx.deepcopy
        with patch.object(service, "deepcopy", wraps=outer_copy) as outer, patch.object(
                engine_tx, "deepcopy", wraps=inner_copy) as inner:
            self.game.action(self.player, "send_chat", {
                "kind": "global", "target": "", "message": "hi"}, "copy-one")
            self.assertEqual(outer.call_count, 1)
            self.assertEqual(inner.call_count, 0)
            self.game.advance(self.player, 3, "copy-tick")
            self.assertEqual(outer.call_count, 2)
            self.assertEqual(inner.call_count, 0)
        self.assertFalse(self.game.world._durable_tx_owns_rollback)

    def test_committed_retry_skips_both_rollback_copies(self):
        self.game.action(self.player, "send_chat", {
            "kind": "global", "target": "", "message": "first"}, "retry-me")
        from medieval_world_sim.web import multiplayer as service
        from medieval_world_sim.core import transactions as engine_tx
        with patch.object(service, "deepcopy", wraps=service.deepcopy) as outer, patch.object(
                engine_tx, "deepcopy", wraps=engine_tx.deepcopy) as inner:
            result = self.game.action(self.player, "send_chat", {
                "kind": "global", "target": "", "message": "first"}, "retry-me")
            self.assertEqual(result["posted"], True)
            self.assertEqual(outer.call_count, 0)
            self.assertEqual(inner.call_count, 0)
            with self.assertRaises(ActionError):
                self.game.action(self.player, "send_chat", {
                    "kind": "global", "target": "", "message": "changed"}, "retry-me")
            self.assertEqual(outer.call_count, 0)

    def test_engine_standalone_still_has_atomic_rollback(self):
        world = WorldEngine([Actor("solo", "human")])
        before = world.actors["solo"].gold
        from medieval_world_sim.core import transactions
        original = transactions.deepcopy
        with patch.object(transactions, "deepcopy", wraps=original) as copied:
            with self.assertRaises(ActionError):
                world.buy_starter_gear("solo", "not-a-real-item")
            self.assertGreaterEqual(copied.call_count, 1)
        self.assertEqual(world.actors["solo"].gold, before)
        world.assert_invariants()

    def test_sql_failure_restores_world_and_disables_elision(self):
        from medieval_world_sim.web import ledger
        original = ledger.persist
        initial = self.game.world.actors[self.player].gold

        def fail_write(game):
            original(game)
            raise OSError("simulated write failure")

        with patch("medieval_world_sim.web.multiplayer.ledger.persist",
                   side_effect=fail_write):
            with self.assertRaisesRegex(OSError, "simulated write"):
                self.game.advance(self.player, 2, "bad-tick")
        self.assertFalse(self.game.world._durable_tx_owns_rollback)
        self.assertEqual(self.game.world.minute, 0)
        self.assertEqual(self.game.world.actors[self.player].gold, initial)
        self.assertIsNone(self.game.db.execute(
            "SELECT 1 FROM durable_receipts WHERE request_id='bad-tick'").fetchone())
        self.game.advance(self.player, 2, "bad-tick")
        self.assertEqual(self.game.world.minute, 2)
        self.game.world.assert_invariants()

    def test_invalid_action_restores_snapshot_and_next_action_works(self):
        with self.assertRaises(ActionError):
            self.game.action(self.player, "buy_starter_gear",
                             {"kind": "nonexistent"}, "invalid")
        self.assertFalse(self.game.world._durable_tx_owns_rollback)
        self.game.action(self.player, "send_chat", {
            "kind": "global", "target": "", "message": "still here"}, "good")
        self.assertEqual(len(self.game.world.state.chat_messages), 1)

    def test_magic_practice_reuses_past_events_and_rolls_back_new_progress(self):
        from copy import deepcopy
        from medieval_world_sim.web import ledger
        from medieval_world_sim.web.multiplayer import deepcopy as service_copy
        node = {"node_id": "restoration.soothe_wounds"}
        self.game.action(self.player, "unlock_magic", node, "study")
        original_event_list = self.game.world.events
        old_events = tuple(original_event_list)
        old_time = dict(self.game.event_times)
        actor_before = deepcopy(self.game.world.actors[self.player])
        original = ledger.persist

        def fail_write(game):
            original(game)
            raise OSError("simulated practice storage failure")

        with patch("medieval_world_sim.web.multiplayer.ledger.persist", side_effect=fail_write):
            with patch("medieval_world_sim.web.multiplayer.deepcopy", wraps=service_copy) as copied:
                with self.assertRaisesRegex(OSError, "practice storage failure"):
                    self.game.action(self.player, "practice_magic", node, "practice")
                # Reuse the historic entries, not the list holding them.
                memo = copied.call_args_list[0].args[1]
                copied_events = memo[id(original_event_list)]
                self.assertIsNot(copied_events, original_event_list)
                self.assertTrue(all(a is b for a, b in zip(copied_events, old_events)))
        self.assertEqual(tuple(self.game.world.events), old_events)
        self.assertTrue(all(a is b for a, b in zip(self.game.world.events, old_events)))
        self.assertEqual(self.game.event_times, old_time)
        self.assertEqual(self.game.world.actors[self.player], actor_before)
        self.assertIsNone(self.game.db.execute(
            "SELECT 1 FROM durable_receipts WHERE request_id='practice'").fetchone())

        result = self.game.action(self.player, "practice_magic", node, "practice")
        self.assertEqual(result["xp_gained"], 1)
        self.assertEqual(len(self.game.world.events), len(old_events) + 1)
        self.assertEqual(self.game.action(self.player, "practice_magic", node, "practice"), result)
        self.assertEqual(len(self.game.world.events), len(old_events) + 1)
        self.game.world.assert_invariants()

    def test_every_regular_action_shares_detached_history_and_rolls_back(self):
        self.game.action(self.player, "send_chat", {
            "kind": "global", "target": "", "message": "before"}, "before")
        w = self.game.world
        # The emitter, not rollback, is responsible for capturing mutable data.
        nested = {"items": ["old"]}
        w._emit("caravan_defensive_hit", self.player, "test-caravan", nested)
        historic = w.events[-1]
        nested["items"].append("new")
        self.assertEqual(historic.data["strike"], {"items": ["old"]})
        receipts = dict(w.state.command_receipts)
        messages = tuple(w.state.chat_messages)
        with patch("medieval_world_sim.web.multiplayer.ledger.persist",
                   side_effect=OSError("storage failed")):
            with self.assertRaisesRegex(OSError, "storage failed"):
                self.game.action(self.player, "send_chat", {
                    "kind": "global", "target": "", "message": "after"}, "after")
        self.assertIs(w.events[-1], historic)
        self.assertEqual(w.state.command_receipts, receipts)
        self.assertEqual(tuple(w.state.chat_messages), messages)
        for key, receipt in receipts.items():
            self.assertIs(w.state.command_receipts[key], receipt)
        self.assertIs(w.state.chat_messages[0], messages[0])

    def test_engine_receipts_are_detached_from_returned_results(self):
        w = self.game.world
        params = {"kind": "global", "target": "", "message": "original"}
        result = w.execute(self.player, "send_chat", params, "receipt")
        result["posted"] = False
        again = w.execute(self.player, "send_chat", params, "receipt")
        self.assertTrue(again["posted"])
        again["posted"] = False
        self.assertTrue(w.execute(self.player, "send_chat", params, "receipt")["posted"])
