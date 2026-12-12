"""A question starts at one host, so the table keeps that host's agents
and, under each agent, the ids of the *bad* readings in arrival order.

The agent roster of a host lists every agent that ever measured there,
even agents with no bad readings, so a question with a floor of zero still
shows them.  Each reading costs two units while the table is built.

The packed form is a compact, deterministic byte document: a magic header,
the sorted host names, the sorted agent names, and one fixed-width little
endian slot per reading (id, host slot, agent slot, bank, depth, state slot).
The host/agent rosters and the bad-id groups can all be rebuilt from those
slots, so a reader never needs a separate index section.
"""

from __future__ import annotations

import struct

from . import Tally

_MAGIC = b"AT1"
_HEADER = struct.Struct(">BH")
_SLOT = struct.Struct(">HBBBBB")


def build(records, tally=None):
    """Group admitted readings by host, then by agent."""
    tally = Tally() if tally is None else tally
    groups = {}
    roster = {}
    for record in records:
        tally.charge(2)
        host = record["host"]
        unit = record["agent"]
        agents = roster.setdefault(host, set())
        if unit not in agents:
            agents.add(unit)
        if record["state"] == "bad":
            groups.setdefault(host, {}).setdefault(unit, []).append(
                record["id"])
    groups = {
        host: {unit: list(ids) for unit, ids in sorted(buckets.items())}
        for host, buckets in sorted(groups.items())
    }
    return {
        "records": list(records),
        "by_id": {record["id"]: record for record in records},
        "groups": groups,
        "roster": {host: sorted(agents) for host, agents in sorted(
            roster.items())},
        "keys": sorted(roster),
    }


def _state_slot(record):
    return 1 if record["state"] == "bad" else 0


def serialize(index, tally=None):
    """Write the table out as deterministic bytes."""
    tally = Tally() if tally is None else tally
    names = list(index["keys"])
    host_place = {name: position for position, name in enumerate(names)}
    agent_names = sorted({record["agent"] for record in index["records"]})
    agent_place = {name: position for position, name in enumerate(agent_names)}

    parts = [_MAGIC, _HEADER.pack(len(names), len(agent_names))]
    for name in names:
        encoded = name.encode("utf-8")
        parts.append(struct.pack(">B", len(encoded)))
        parts.append(encoded)
    for name in agent_names:
        encoded = name.encode("utf-8")
        parts.append(struct.pack(">B", len(encoded)))
        parts.append(encoded)

    parts.append(struct.pack(">I", len(index["records"])))
    for record in index["records"]:
        tally.charge(1)
        parts.append(
            _SLOT.pack(
                record["id"],
                host_place[record["host"]],
                agent_place[record["agent"]],
                record["bank"],
                record["depth"],
                _state_slot(record),
            )
        )
    return b"".join(parts)


def deserialize(data):
    """Rebuild a table from :func:`serialize` output."""
    if data[: len(_MAGIC)] != _MAGIC:
        raise ValueError("unknown table payload")
    offset = len(_MAGIC)
    host_count, agent_count = _HEADER.unpack_from(data, offset)
    offset += _HEADER.size

    def read_name():
        nonlocal offset
        (length,) = struct.unpack_from(">B", data, offset)
        offset += 1
        name = data[offset: offset + length].decode("utf-8")
        offset += length
        return name

    names = [read_name() for _ in range(host_count)]
    agent_names = [read_name() for _ in range(agent_count)]
    (record_count,) = struct.unpack_from(">I", data, offset)
    offset += 4

    records = []
    groups = {}
    roster = {}
    for _ in range(record_count):
        rid, host_slot, agent_slot, bank, depth, state_slot = _SLOT.unpack_from(
            data, offset)
        offset += _SLOT.size
        host = names[host_slot]
        unit = agent_names[agent_slot]
        records.append(
            {
                "id": int(rid),
                "host": host,
                "agent": unit,
                "bank": int(bank),
                "quote": "",
                "depth": int(depth),
                "claim": "",
                "state": "bad" if state_slot else "good",
            }
        )
        roster.setdefault(host, set()).add(unit)
        if state_slot:
            groups.setdefault(host, {}).setdefault(unit, []).append(int(rid))

    groups = {
        host: {unit: list(ids) for unit, ids in sorted(buckets.items())}
        for host, buckets in sorted(groups.items())
    }
    return {
        "records": records,
        "by_id": {record["id"]: record for record in records},
        "groups": groups,
        "roster": {host: sorted(agents) for host, agents in sorted(
            roster.items())},
        "keys": sorted(roster),
    }
