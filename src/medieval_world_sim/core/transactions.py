"""Atomic in-memory world actions and one auditable gold transfer primitive.

The snapshot approach is intentionally simple for this small test harness.
The multiplayer adapter adds a durable SQLite journal, asset/escrow records,
receipts and checkpoints in its outer transaction. This in-memory rollback
copies live mutable state, but shares detached, append-only historical entries.
"""
from copy import deepcopy
from functools import wraps
from ..errors import ActionError


def history_memo(state):
    """Copy the history container, not each detached append-only audit entry.

    WorldEngine._emit detaches event payloads from live mutable state.
    Historical events are read-only after emission; rollback must drop new
    entries but must not recopy all prior payloads on every command or tick.
    Chat messages are frozen scalar records and receipts are detached when
    stored; only their containers need copies. Live mutable world fields
    still receive a normal deepcopy.
    """
    return {
        id(state.events): list(state.events),
        id(state.chat_messages): list(state.chat_messages),
        id(state.command_receipts): dict(state.command_receipts),
    }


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
            original = deepcopy(self.state, history_memo(self.state))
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
