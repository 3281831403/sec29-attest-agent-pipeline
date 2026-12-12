"""Intake for the attestation quote log.

Six fields separated by a comma: the attested host, the measuring
agent, the register bank, the twelve hex digit quote tag, how deep the
measurement chain went, and what the agent claims happened.

A line is taken whole or refused under the first rule it broke; a refused line
never reaches the table.  The seven refusal codes are, in screening order:
``bad_shape``, ``bad_host``, ``bad_agent``, ``bad_bank``, ``bad_depth``,
``bad_quote`` and ``bad_claim``.  Each line costs one unit, each admitted
reading two more.

The agent claim is advisory: the real state is decided by recomputing the
honest HMAC tag, never by the claim field.
"""

from __future__ import annotations

import hmac
import re

from . import CLAIMS, Tally

_HOST = re.compile(r"^host-[0-9]{2}$")
_AGENT = re.compile(r"^agent-[a-z]{3,8}$")
_DEC = re.compile(r"^[0-9]{1,4}$")
_QUOTE = re.compile(r"^[0-9a-f]{12}$")


def honest(host, agent, bank):
    """The quote a clean measuring agent leaves behind."""
    seed = "%s|%s|%d" % (host, agent, bank)
    return hmac.new(b"attest-agent", seed.encode("utf-8"),
                    "sha256").hexdigest()[:12]


def read(lines, tally=None):
    """Split raw lines into records; returns ``(records, refused)``."""
    tally = Tally() if tally is None else tally
    records = []
    refused = {}

    def refuse(code):
        refused[code] = refused.get(code, 0) + 1

    for line in lines:
        tally.charge(1)
        parts = line.strip().split(",")
        if len(parts) != 6:
            refuse("bad_shape")
            continue
        host, agent, bank_text, quote, depth_text, claim = parts
        if not _HOST.match(host):
            refuse("bad_host")
            continue
        if not _AGENT.match(agent):
            refuse("bad_agent")
            continue
        if not _DEC.match(bank_text):
            refuse("bad_bank")
            continue
        bank = int(bank_text)
        if bank > 23:
            refuse("bad_bank")
            continue
        if not _DEC.match(depth_text):
            refuse("bad_depth")
            continue
        depth = int(depth_text)
        if depth < 1 or depth > 64:
            refuse("bad_depth")
            continue
        if not _QUOTE.match(quote):
            refuse("bad_quote")
            continue
        if claim not in CLAIMS:
            refuse("bad_claim")
            continue
        state = "good" if hmac.compare_digest(
            quote, honest(host, agent, bank)) else "bad"
        tally.charge(2)
        records.append(
            {
                "id": len(records),
                "host": host,
                "agent": agent,
                "bank": bank,
                "quote": quote,
                "depth": depth,
                "claim": claim,
                "state": state,
            }
        )
    return records, refused
