"""Question screening and row assembly.

A question names one host, a floor on bad quotes and a cap on rows.
Only bad quotes count.

A refused question never reaches the row stage: the host name must match the
host shape, the floor is 0..4, the cap is 1..12, and no extra keys are
allowed.  A row is one agent of the named host, even one with no bad
measurements when the floor is zero.
"""

from __future__ import annotations

import re

from . import Tally

_HOST = re.compile(r"^host-[0-9]{2}$")

_MIN_BAD_MIN, _MIN_BAD_MAX = 0, 4
_TAKE_MIN, _TAKE_MAX = 1, 12
_ALLOWED_KEYS = frozenset(("host", "min_bad", "take"))


def valid(spec):
    """Return ``(ok, reason)`` for a question."""
    if not isinstance(spec, dict):
        return False, "spec_shape"
    if set(spec) != _ALLOWED_KEYS:
        return False, "spec_keys"
    host = spec["host"]
    if not isinstance(host, str) or not _HOST.match(host):
        return False, "spec_scope"
    floor = spec["min_bad"]
    if type(floor) is not int or not _MIN_BAD_MIN <= floor <= _MIN_BAD_MAX:
        return False, "spec_floor"
    take = spec["take"]
    if type(take) is not int or not _TAKE_MIN <= take <= _TAKE_MAX:
        return False, "spec_take"
    return True, ""


def run(index, memo, spec, tally=None):
    """Assemble the rows for an already screened question."""
    tally = Tally() if tally is None else tally
    host = spec["host"]
    floor = spec["min_bad"]
    take = spec["take"]
    key = (host, floor, take)
    ready = memo.take(key)
    if ready is not None:
        return ready

    by_id = index["by_id"]
    slots = {}
    for name, ids in index["groups"].get(host, {}).items():
        tally.charge(1)
        slot = slots.setdefault(name, {"bad": 0, "depth": 0})
        for rid in ids:
            record = by_id[rid]
            if record["state"] != "bad":
                continue
            tally.charge(1)
            slot["bad"] += 1
            if record["depth"] > slot["depth"]:
                slot["depth"] = record["depth"]

    rows = [
        {"agent": name, "bad": slot["bad"], "depth": slot["depth"]}
        for name, slot in slots.items()
        if slot["bad"] >= floor
    ]
    rows.sort(key=lambda row: (-row["bad"], -row["depth"], row["agent"]))
    rows = rows[:take]
    memo.hold(key, rows)
    return rows
