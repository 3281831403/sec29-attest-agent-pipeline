"""Question screening and row assembly.

A question names one host, a floor on bad quotes and a cap on rows.
Only bad quotes count.

Screening checks the host name; the floor and the cap are read with their
documented defaults.  A row is one agent of the named host.
"""

from __future__ import annotations

import re

from . import Tally

_HOST = re.compile(r"^host-[0-9]{2}$")


def valid(spec):
    """Return ``(ok, reason)`` for a question."""
    if not isinstance(spec, dict):
        return False, "spec_shape"
    if not set(spec) >= {"host"}:
        return False, "spec_keys"
    host = spec["host"]
    if not isinstance(host, str) or not _HOST.match(host):
        return False, "spec_scope"
    return True, ""


def run(index, memo, spec, tally=None):
    """Assemble the rows for an already screened question."""
    tally = Tally() if tally is None else tally
    host = spec.get("host", "")
    floor = spec.get("min_bad", 0)
    take = spec.get("take", 0)
    key = (host, floor, take)
    ready = memo.take(key)
    if ready is not None:
        return ready
    by_id = index["by_id"]
    rows = []
    for name, ids in index["groups"].get(host, {}).items():
        tally.charge(2)
        count = 0
        deepest = 0
        for rid in ids:
            tally.charge(2)
            record = by_id[rid]
            count += 1
            if record["depth"] > deepest:
                deepest = record["depth"]
        if count < floor:
            continue
        rows.append({"agent": name, "bad": count, "depth": deepest})
    rows = rows[:take]
    rows.sort(key=lambda row: row["agent"])
    memo.hold(key, rows)
    return rows
