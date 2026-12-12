"""Question screening and row assembly.

A question names one host, a floor on bad quotes and a cap on rows.
Only bad quotes count.

Screening rejects, with a stable reason code, anything that is not a
three-key question: ``spec_shape`` for non-dicts, ``spec_keys`` for missing
or extra keys, ``spec_scope`` for an unknown-shaped host, ``spec_floor`` for
a floor outside 0..4 and ``spec_take`` for a cap outside 1..12.  A row is
one agent of the named host.

Rows rank by more bad readings first, then the deeper measurement chain,
then the agent name; the cap is applied after ranking.  A memo hit is served
straight from the store and charges no work units.
"""

from __future__ import annotations

import re

from . import Tally

_HOST = re.compile(r"^host-[0-9]{2}$")

_FLOOR_MIN, _FLOOR_MAX = 0, 4
_TAKE_MIN, _TAKE_MAX = 1, 12
_SPEC_KEYS = frozenset(("host", "min_bad", "take"))


def valid(spec):
    """Return ``(ok, reason)`` for a question."""
    if not isinstance(spec, dict):
        return False, "spec_shape"
    if set(spec) != _SPEC_KEYS:
        return False, "spec_keys"
    host = spec["host"]
    if not isinstance(host, str) or not _HOST.match(host):
        return False, "spec_scope"
    floor = spec["min_bad"]
    if not isinstance(floor, int) or isinstance(floor, bool) or not (
        _FLOOR_MIN <= floor <= _FLOOR_MAX
    ):
        return False, "spec_floor"
    take = spec["take"]
    if not isinstance(take, int) or isinstance(take, bool) or not (
        _TAKE_MIN <= take <= _TAKE_MAX
    ):
        return False, "spec_take"
    return True, ""


def _rank(row):
    return (-row["bad"], -row["depth"], row["agent"])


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
    bad_groups = index["groups"].get(host, {})
    rows = []
    for name in index["roster"].get(host, ()):
        tally.charge(1)
        ids = bad_groups.get(name, ())
        count = 0
        deepest = 0
        for rid in ids:
            tally.charge(1)
            record = by_id[rid]
            count += 1
            if record["depth"] > deepest:
                deepest = record["depth"]
        if count < floor:
            continue
        rows.append({"agent": name, "bad": count, "depth": deepest})
    rows.sort(key=_rank)
    rows = rows[:take]
    memo.hold(key, rows)
    return rows
