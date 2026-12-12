"""Bounded store for answered row lists.

Keys are the triple a caller asks with.  The store is a strict LRU: a hit
re-orders the entry, a store beyond capacity drops the oldest entries, and
capacity zero holds nothing.  Row lists cross the boundary as copies, so a
caller mutating an answer cannot change what a later question gets back.
"""

from __future__ import annotations

from collections import OrderedDict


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
            return [dict(row) for row in self._items[key]]
        self.misses += 1
        return None

    def hold(self, key, rows):
        self._items[key] = [dict(row) for row in rows]
        self._items.move_to_end(key)
        while len(self._items) > self.capacity:
            self._items.popitem(last=False)

    def stats(self):
        return {"hits": self.hits, "misses": self.misses, "size": len(self._items)}
