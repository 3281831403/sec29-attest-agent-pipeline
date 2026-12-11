"""A question starts at one host, so the table keeps that host's agents
and, under each agent, the quote ids in arrival order.

The packed form keeps one flat list per reading: id, host slot, agent,
bank, depth and state slot, with the agent lists written alongside so a
reader can skip the rebuild.
"""

from __future__ import annotations

import json

from . import STATES, Tally

_MAGIC = "AT1"


def build(records, tally=None):
    """Group admitted readings by host, then by agent."""
    tally = Tally() if tally is None else tally
    groups = {}
    for record in records:
        tally.charge(2)
        buckets = groups.setdefault(record["host"], {})
        ids = buckets.setdefault(record["agent"], [])
        if not ids:
            ids.append(record["id"])
        tally.charge(2)
    return {
        "records": list(records),
        "by_id": {record["id"]: record for record in records},
        "groups": groups,
        "keys": sorted(groups),
    }


def serialize(index, tally=None):
    """Write the table out as bytes."""
    tally = Tally() if tally is None else tally
    names = index["keys"]
    place = {name: position for position, name in enumerate(names)}
    rows = []
    for record in index["records"]:
        tally.charge(1)
        rows.append(
            {
                "id": record["id"],
                "host": place[record["host"]],
                "agent": record["agent"],
                "bank": record["bank"],
                "depth": record["depth"],
                "state": STATES.index(record["state"]),
            }
        )
    payload = {
        "m": _MAGIC,
        "k": names,
        "r": rows,
        "g": {
            name: {unit: list(ids) for unit, ids in sorted(index["groups"][name].items())}
            for name in names
        },
    }
    return json.dumps(payload, sort_keys=True, indent=1).encode("utf-8")


def deserialize(data):
    """Rebuild a table from :func:`serialize` output."""
    payload = json.loads(data.decode("utf-8"))
    if payload.get("m") != _MAGIC:
        raise ValueError("unknown table payload")
    names = list(payload["k"])
    records = []
    groups = {}
    for packed in payload["r"]:
        rid = packed["id"]
        host = names[packed["host"]]
        unit = packed["agent"]
        records.append(
            {
                "id": int(rid),
                "host": host,
                "agent": unit,
                "bank": int(packed["bank"]),
                "quote": "",
                "depth": int(packed["depth"]),
                "claim": "",
                "state": STATES[packed["state"]],
            }
        )
        groups.setdefault(host, {}).setdefault(unit, []).append(int(rid))
    return {
        "records": records,
        "by_id": {record["id"]: record for record in records},
        "groups": groups,
        "keys": sorted(groups),
    }
