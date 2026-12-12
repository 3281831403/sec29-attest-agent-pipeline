"""A question starts at one host, so the table keeps that host's agents
and, under each agent, the quote ids in arrival order.

The packed form is a compact, deterministic byte stream: a host table, an
agent table, then one fixed-width record per reading (id, host slot, agent
slot, bank, depth, state slot).  Rebuilding derives the per-agent id lists
from the records, so the groups never need to be written twice.
"""

from __future__ import annotations

import struct

from . import STATES, Tally

_MAGIC = b"AT1"
_HEADER = struct.Struct(">3sHH")
_NAME = struct.Struct(">H")
_RECORD = struct.Struct(">IHBBHB")


def build(records, tally=None):
    """Group admitted readings by host, then by agent."""
    tally = Tally() if tally is None else tally
    groups = {}
    for record in records:
        tally.charge(2)
        buckets = groups.setdefault(record["host"], {})
        ids = buckets.setdefault(record["agent"], [])
        ids.append(record["id"])
    return {
        "records": list(records),
        "by_id": {record["id"]: record for record in records},
        "groups": groups,
        "keys": sorted(groups),
    }


def serialize(index, tally=None):
    """Write the table out as deterministic bytes."""
    tally = Tally() if tally is None else tally
    names = index["keys"]
    host_slot = {name: position for position, name in enumerate(names)}

    agents = sorted({record["agent"] for record in index["records"]})
    agent_slot = {name: position for position, name in enumerate(agents)}
    state_slot = {name: position for position, name in enumerate(STATES)}

    chunks = [_HEADER.pack(_MAGIC, len(names), len(agents))]
    for name in names:
            chunks.append(_NAME.pack(len(name)))
            chunks.append(name.encode("utf-8"))
    for name in agents:
            chunks.append(_NAME.pack(len(name)))
            chunks.append(name.encode("utf-8"))

    for record in index["records"]:
        tally.charge(1)
        chunks.append(
            _RECORD.pack(
                record["id"],
                host_slot[record["host"]],
                agent_slot[record["agent"]],
                record["bank"],
                record["depth"],
                state_slot[record["state"]],
            )
        )
    return b"".join(chunks)


def deserialize(data):
    """Rebuild a table from :func:`serialize` output."""
    try:
        if data[:3] != _MAGIC:
            raise ValueError("unknown table payload")
        offset = _HEADER.size
        _, host_count, agent_count = _HEADER.unpack_from(data, 0)

        names = []
        for _ in range(host_count):
            (length,) = _NAME.unpack_from(data, offset)
            offset += _NAME.size
            names.append(data[offset:offset + length].decode("utf-8"))
            offset += length

        agents = []
        for _ in range(agent_count):
            (length,) = _NAME.unpack_from(data, offset)
            offset += _NAME.size
            agents.append(data[offset:offset + length].decode("utf-8"))
            offset += length

        records = []
        groups = {}
        record_size = _RECORD.size
        while offset < len(data):
            rid, host_pos, agent_pos, bank, depth, state_pos = _RECORD.unpack_from(
                data, offset
            )
            offset += record_size
            host = names[host_pos]
            unit = agents[agent_pos]
            records.append(
                {
                    "id": int(rid),
                    "host": host,
                    "agent": unit,
                    "bank": int(bank),
                    "quote": "",
                    "depth": int(depth),
                    "claim": "",
                    "state": STATES[state_pos],
                }
            )
            groups.setdefault(host, {}).setdefault(unit, []).append(int(rid))
    except (ValueError, IndexError, struct.error, UnicodeDecodeError) as exc:
        raise ValueError("unknown table payload") from exc

    return {
        "records": records,
        "by_id": {record["id"]: record for record in records},
        "groups": groups,
        "keys": sorted(groups),
    }
