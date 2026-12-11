"""Public checks for the attestation quote log.

The material is generated deterministically, so a failure is reproducible.
These checks pin what a batch says about itself, what a row looks like, how the
floor trims a row list, that a broken line never reaches the table, and that the
summary keeps its eleven columns.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import random
import re

from atg import pipeline

CORPUS = 280
BAD = 14
SEED = 3500

SCOPES = ('host-01', 'host-02', 'host-03', 'host-04', 'host-05', 'host-06')
UNITS = ('agent-ward', 'agent-quill', 'agent-pike', 'agent-bell', 'agent-rune', 'agent-cole', 'agent-holt', 'agent-moss')
FLOORS = (0, 1, 2, 3, 4)

ROW_FIELDS = ("agent", "bad", "depth")

EXPECTED_FIELDS = {
    "accepted",
    "rejected",
    "reject_reasons",
    "records",
    "hosts",
    "requests",
    "served",
    "memo_hits",
    "memo_misses",
    "top_hosts",
    "version",
}

SCOPE_RE = re.compile("^host-[0-9]{2}$")
UNIT_RE = re.compile("^agent-[a-z]{3,8}$")
DEC_RE = re.compile("^[0-9]{1,4}$")
DIGEST_RE = re.compile("^[0-9a-f]{12}$")


def honest(host, agent, bank):
    seed = "%s|%s|%d" % (host, agent, bank)
    return hmac.new(b"attest-agent", seed.encode("utf-8"),
                    "sha256").hexdigest()[:12]


def make_lines(seed, n):
    rng = random.Random(seed)
    out = []
    for position in range(n):
        host = SCOPES[position] if position < len(SCOPES) else rng.choice(SCOPES)
        agent = rng.choice(UNITS)
        bank = rng.randint(0, 23)
        quote = honest(host, agent, bank)
        if rng.random() >= 0.55:
            quote = "".join(rng.choice("0123456789abcdef") for _ in range(12))
        depth = rng.randint(1, 64)
        clean = quote == honest(host, agent, bank)
        if rng.random() < 0.72:
            claim = "good" if clean else "bad"
        else:
            claim = "bad" if clean else "good"
        out.append(",".join([host, agent, str(bank), quote, str(depth), claim]))
    return out


BAD_LINES = ['a,b,c', 'host-07,agent-ward,1,0a1b2c3d4e5f', 'HOST-07,agent-ward,1,0a1b2c3d4e5f,12,good', 'host-07,AGENT-WARD,1,0a1b2c3d4e5f,12,good', 'host-07,agent-ward,24,0a1b2c3d4e5f,12,good', 'host-07,agent-ward,1,0a1b2c3d4e5f,0,good', 'host-07,agent-ward,1,0A1B2C3D4E5F,12,good', 'host-07,agent-ward,1,0a1b2c3d4e5f,12,', 'host-07,agent-ward,,0a1b2c3d4e5f,12,good', '', '   ', 'host-07,agent-ward,1,0a1b2c3d4e5f,12,good,x', ',agent-ward,1,0a1b2c3d4e5f,12,good', 'host-07,1agent-ward,1,0a1b2c3d4e5f,12,good']


def bad_lines():
    return list(BAD_LINES)


def parse_reference(lines):
    records = []
    for line in lines:
        parts = line.strip().split(",")
        if len(parts) != 6:
            continue
        host, agent, bank_text, quote, depth_text, claim = parts
        if not SCOPE_RE.match(host) or not UNIT_RE.match(agent):
            continue
        if not DEC_RE.match(bank_text) or not DEC_RE.match(depth_text):
            continue
        bank, depth = int(bank_text), int(depth_text)
        if bank > 23 or not 1 <= depth <= 64:
            continue
        if not DIGEST_RE.match(quote):
            continue
        if claim not in ("good", "bad"):
            continue
        records.append(
            {
                "id": len(records),
                "host": host,
                "agent": agent,
                "bank": bank,
                "depth": depth,
                "claim": claim,
                "state": "good" if quote == honest(host, agent, bank) else "bad",
            }
        )
    return records


def rank(row):
    return (-row["bad"], -row["depth"], row["agent"])


def reference_rows(records, spec):
    slots = {}
    for record in records:
        if record["host"] != spec["host"]:
            continue
        slot = slots.setdefault(record["agent"], {"bad": 0, "depth": 0})
        if record["state"] != "bad":
            continue
        slot["bad"] += 1
        if record["depth"] > slot["depth"]:
            slot["depth"] = record["depth"]
    rows = [
        {"agent": name, "bad": slot["bad"], "depth": slot["depth"]}
        for name, slot in slots.items()
        if slot["bad"] >= spec["min_bad"]
    ]
    rows.sort(key=rank)
    return rows[: spec["take"]]


def spec_at(host, floor, take):
    return {"host": host, "min_bad": floor, "take": take}


def test_counts_and_reasons():
    lines = make_lines(SEED + 11, CORPUS - BAD) + bad_lines()
    state = pipeline.open_batch(lines)
    report = pipeline.summary(state)
    assert report["accepted"] == CORPUS - BAD
    assert report["rejected"] == BAD
    assert report["records"] == CORPUS - BAD
    assert sum(report["reject_reasons"].values()) == BAD


def test_row_shape_and_ranking():
    lines = make_lines(SEED + 12, CORPUS)
    reference = parse_reference(lines)
    state = pipeline.open_batch(lines)
    spec = spec_at(SCOPES[0], 1, 5)
    answer = pipeline.ask(state, spec)
    assert answer["ok"] is True
    rows = answer["rows"]
    assert isinstance(rows, list)
    assert rows
    assert len(rows) <= 5
    for row in rows:
        assert set(row) == set(ROW_FIELDS)
        assert isinstance(row["bad"], int) and not isinstance(row["bad"], bool)
        assert isinstance(row["depth"], int)
        assert row["bad"] >= 1
        assert row["depth"] >= 1
    assert [tuple(row[field] for field in ROW_FIELDS) for row in rows] == [
        tuple(row[field] for field in ROW_FIELDS) for row in reference_rows(reference, spec)
    ]
    order = [rank(row) for row in rows]
    assert order == sorted(order)


def test_floor_trims_rows():
    lines = make_lines(SEED + 13, CORPUS)
    reference = parse_reference(lines)
    state = pipeline.open_batch(lines)
    for floor in FLOORS:
        spec = spec_at(SCOPES[1], floor, min(12, 12))
        got = pipeline.ask(state, spec)["rows"]
        assert got == reference_rows(reference, spec), floor
        assert all(row["bad"] >= floor for row in got), floor


def test_broken_lines_never_reach_table():
    good = make_lines(SEED + 14, 32)
    lines = good[:16] + bad_lines() + good[16:]
    state = pipeline.open_batch(lines)
    report = pipeline.summary(state)
    assert report["accepted"] == 32
    assert report["rejected"] == BAD
    assert report["records"] == 32
    assert len(state["index"]["records"]) == 32


def test_summary_columns_and_text():
    lines = make_lines(SEED + 15, 64)
    state = pipeline.open_batch(lines)
    report = pipeline.summary(state)
    assert set(report) == EXPECTED_FIELDS
    assert report["version"] == "1"
    assert report["accepted"] == 64
    assert isinstance(report["top_hosts"], list)
    assert len(report["top_hosts"]) <= 3
    assert json.loads(pipeline.text(state)) == report
