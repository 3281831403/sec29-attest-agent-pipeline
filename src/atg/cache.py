"""Bounded store for answered row lists.

Keys are the triple a caller asks with.  The store is a strict LRU: a hit
moves its key to the most recently used end and an insertion past capacity
drops the least recently used key.  A capacity of zero holds nothing at all.

Rows cross the boundary as copies, so a caller that mutates the list it got
back cannot change what the store answers next time.
"""

from __future__ import annotations

from collections import OrderedDict


def _snapshot(rows):
    return [dict(row) for row in rows]


class Memo:
    """A bounded store for assembled answers."""

    def __init__(self, capacity=8):
        self.capacity = max(0, int(capacity))
        self._items = OrderedDict()
        self.hits = 0
        self.misses = 0

    def take(self, key):
        if key in self._items:
            self.hits += 1
            self._items.move_to_end(key)
            return _snapshot(self._items[key])
        self.misses += 1
        return None

    def hold(self, key, rows):
        snapshot = _snapshot(rows)
        if self.capacity == 0:
            return
        self._items[key] = snapshot
        self._items.move_to_end(key)
        while len(self._items) > self.capacity:
            self._items.popitem(last=False)

    def stats(self):
        return {"hits": self.hits, "misses": self.misses, "size": len(self._items)}
