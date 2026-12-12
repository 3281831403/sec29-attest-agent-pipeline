"""Eleven fixed keys in the finished form: what was taken, what was
refused and why, how many hosts the batch covers, the three counters,
the busiest hosts and a version.

The text form is the same document with sorted keys, so the same batch
renders to the same bytes every time; nothing wall-clock based is included.
"""

from __future__ import annotations

import json


def _busiest(index):
    """Hosts with the most bad measurements, ties broken by host name."""
    counts = {}
    for record in index["records"]:
        if record["state"] != "bad":
            continue
        key = record["host"]
        counts[key] = counts.get(key, 0) + 1
    return sorted(counts, key=lambda key: (-counts[key], key))[:3]


def build(state):
    """Collect the counters for a batch."""
    stats = state["stats"]
    store = state["memo"].stats()
    index = state["index"]
    return {
        "accepted": int(stats.get("accepted", 0)),
        "rejected": int(stats.get("rejected", 0)),
        "reject_reasons": dict(sorted(stats.get("reject_reasons", {}).items())),
        "records": int(stats.get("accepted", 0)),
        "hosts": len(index["keys"]),
        "requests": int(stats.get("requests", 0)),
        "served": int(stats.get("served", 0)),
        "memo_hits": int(store["hits"]),
        "memo_misses": int(store["misses"]),
        "top_hosts": _busiest(index),
        "version": "1",
    }


def render(report):
    """Render a summary as text."""
    return json.dumps(report, indent=1, sort_keys=True)
