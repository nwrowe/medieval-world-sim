"""Atomic in-memory world actions and one auditable gold transfer primitive.

The snapshot approach is intentionally simple for this small test harness.
The multiplayer adapter adds a durable SQLite journal, asset/escrow records,
receipts and checkpoints in its outer transaction. This in-memory rollback
still incurs a full state copy; replacing it with granular mutations belongs
to the later scaling work.
"""
from copy import deepcopy
from functools import wraps
from ..errors import ActionError


def practice_history_memo(state):
    """Spell practice only appends audit events; it never edits prior events.

    Copy the list itself so rollback discards new events while reusing past
    entries. All other mutable world fields still receive a normal deepcopy.
    Keep this narrowly scoped: other actions may touch data referenced by
    historical events, and must retain their original full rollback copy.
    """
    return {id(state.events): list(state.events)}


def atomic_action(method):
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self._action_lock:
            # In multiplayer, the outer serialized SQLite transaction already
            # owns a complete rollback snapshot. A second deepcopy here only
            # multiplies memory/CPU cost as the world and event log grow.
            # Exceptions must propagate to that outer owner for rollback.
            if getattr(self, "_durable_tx_owns_rollback", False):
                result = method(self, *args, **kwargs)
                self.assert_invariants()
                return result
            original = (deepcopy(self.state, practice_history_memo(self.state))
                        if method.__name__ == "practice_magic" else deepcopy(self.state))
            try:
                result = method(self, *args, **kwargs)
                self.assert_invariants()
                return result
            except Exception:
                self.state = original
                raise
    return wrapped


def transfer_gold(world, payer, payee, amount: int) -> None:
    """Move gold between actor/company accounts; None denotes the crown treasury."""
    if isinstance(amount, bool) or not isinstance(amount, int) or amount < 0:
        raise ActionError("Invalid gold amount")
    if payer is payee:
        raise ActionError("Self-payment is not a transfer")
    available = world.crown_gold if payer is None else payer.gold
    if available < amount:
        raise ActionError("Insufficient gold")
    if payer is None:
        world.crown_gold -= amount
    else:
        payer.gold -= amount
    if payee is None:
        world.crown_gold += amount
    else:
        payee.gold += amount
