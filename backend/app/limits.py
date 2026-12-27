"""A token bucket: short bursts are fine, a flood is not."""
from dataclasses import dataclass


@dataclass
class Bucket:
    tokens: float = 10
    updated: float = 0
    capacity: float = 10
    per_second: float = 3

    def allow(self, now: float) -> bool:
        refill = (now - self.updated) * self.per_second
        self.tokens, self.updated = min(self.capacity, self.tokens + refill), now
        if self.tokens < 1:
            return False
        self.tokens -= 1
        return True
