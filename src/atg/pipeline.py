"""End to end wiring for one attestation quote log.

``open_batch`` turns raw lines into the state later calls work
against; ``ask`` answers one question; ``summary`` and ``text``
expose the summary.

The intake tally handed in by the caller only meters reading and table
building; questions charge the state's own query tally.  A refused
question returns before any counter, memo or tally is touched, so the
report and the on-disk bytes are identical before and after the refusal.
"""

from __future__ import annotations

from . import Tally
from . import index as index_mod
from . import ingest as ingest_mod
from . import query as query_mod
from . import report as report_mod
from .cache import Memo

DEFAULT_CAPACITY = 8


def open_batch(lines, capacity=DEFAULT_CAPACITY, tally=None):
    """Build the state for a batch of raw lines."""
    intake_tally = Tally() if tally is None else tally
    records, refused = ingest_mod.read(lines, intake_tally)
    table = index_mod.build(records, intake_tally)
    accepted = len(records)
    return {
        "capacity": max(0, int(capacity)),
        "records": records,
        "index": table,
        "memo": Memo(capacity),
        "tally": Tally(),
        "stats": {
            "seen": len(lines),
            "accepted": accepted,
            "rejected": sum(refused.values()),
            "reject_reasons": dict(sorted(refused.items())),
            "requests": 0,
            "served": 0,
        },
    }


def ask(state, spec):
    """Answer one question; ``{"ok": bool, "reason": str, "rows": [...]}``."""
    ok, reason = query_mod.valid(spec)
    if not ok:
        return {"ok": False, "reason": reason, "rows": []}
    rows = query_mod.run(state["index"], state["memo"], spec, state["tally"])
    state["stats"]["requests"] += 1
    state["stats"]["served"] += len(rows)
    return {"ok": True, "reason": "", "rows": rows}


def summary(state):
    """Return the batch summary for a state."""
    return report_mod.build(state)


def text(state):
    """Return the rendered batch summary for a state."""
    return report_mod.render(report_mod.build(state))
