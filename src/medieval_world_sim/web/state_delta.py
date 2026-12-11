"""Small, versioned patches for authorized projections (never WorldState).

Dictionary changes merge recursively; keyed collections replace changed rows
and carry the new order only when needed. The same patch is safe to apply to
an already-updated list if an SSE packet for the same revision arrived first.
"""


def _keyed(old, new):
    for key in ("id", "node_id", "key", "move"):
        if not old and not new:
            continue
        if all(isinstance(row, dict) and type(row.get(key)) in (str, int)
               for row in (*old, *new)):
            a, b = [row[key] for row in old], [row[key] for row in new]
            if len(set(a)) == len(a) and len(set(b)) == len(b):
                return key, a, b
    return None


def diff(old, new):
    if old == new:
        return None
    if isinstance(old, dict) and isinstance(new, dict):
        fields = {key: change for key, value in new.items()
                  if (change := diff(old[key], value) if key in old else {"value": value}) is not None}
        return {"fields": fields, "remove": [key for key in old if key not in new]}
    if isinstance(old, list) and isinstance(new, list):
        keyed = _keyed(old, new)
        if keyed:
            key, before, after = keyed
            rows = {row[key]: row for row in old}
            result = {"key": key, "upsert": [row for row in new if rows.get(row[key]) != row]}
            if before != after:
                result["order"] = after
            return result
    return {"value": new}


def apply(old, patch):
    """Reference reduction used in protocol equivalence tests."""
    if patch is None:
        return old
    if "value" in patch:
        return patch["value"]
    if "fields" in patch:
        result = dict(old)
        for key in patch["remove"]:
            result.pop(key, None)
        for key, value in patch["fields"].items():
            result[key] = apply(result.get(key), value)
        return result
    key = patch["key"]
    rows = {row[key]: row for row in old}
    order = patch.get("order", [row[key] for row in old])
    rows.update((row[key], row) for row in patch["upsert"])
    return [rows[value] for value in order]
