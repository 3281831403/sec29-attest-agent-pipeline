"""Quotes submitted by the attestation agents on each host.

Stages exchange plain dicts; these shapes are the frozen contract:

    Record = {"id": int, "host": str, "agent": str, "bank": int,
              "quote": str, "depth": int, "claim": str, "state": str}
    Row    = {"agent": str, "bad": int, "depth": int}
    Spec   = {"host": str, "min_bad": int, "take": int}

A quote tag is honest when it is the first twelve hex digits of the
HMAC-SHA256, keyed with ``attest-agent``, of ``<host>|<agent>|<bank>``;
every other tag came from an agent that never measured the bank.  The
agent claim is advisory and never decides a reading.

Every stage charges abstract work units for what it touches; a caller may hand
in a :class:`Tally`, otherwise the stage keeps a throw-away counter.
"""

from __future__ import annotations

__all__ = ["Tally", "STATES", "CLAIMS", "__version__"]

__version__ = "1"

STATES = ("good", "bad")
CLAIMS = ("good", "bad")


class Tally:
    """Counts abstract work units charged by the stages that touch a host."""

    __slots__ = ("units",)

    def __init__(self):
        self.units = 0

    def charge(self, amount=1):
        amount = int(amount)
        if amount > 0:
            self.units += amount

    def reset(self):
        self.units = 0

    def __repr__(self):  # pragma: no cover - debugging aid
        return "Tally(units=%d)" % self.units
