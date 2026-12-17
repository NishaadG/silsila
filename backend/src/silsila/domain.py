"""People, items and chains. Plain data, no I/O."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum, StrEnum
from math import asin, cos, radians, sin, sqrt


class Kind(StrEnum):
    SWEATER = "sweater"
    JACKET = "jacket"
    SHAWL = "shawl"
    BLANKET = "blanket"


SIZED = frozenset({Kind.SWEATER, Kind.JACKET})

# Children's sizes are ages, then adult sizes. Order matters: later is bigger.
SIZES = ("2", "4", "6", "8", "10", "12", "14", "S", "M", "L", "XL", "XXL")


class Priority(IntEnum):
    STANDARD = 0
    VULNERABLE = 1  # a child or an older person
    OUTSIDE = 2  # sleeping or working in the cold


@dataclass(frozen=True)
class Item:
    id: str
    kind: Kind
    size: str | None = None

    def __post_init__(self) -> None:
        if self.kind in SIZED and self.size not in SIZES:
            raise ValueError(f"{self.kind} needs a size from {SIZES}, got {self.size!r}")


@dataclass(frozen=True)
class Need:
    kinds: frozenset[Kind]
    size: str | None = None

    def __post_init__(self) -> None:
        if not self.kinds:
            raise ValueError("a need must accept at least one kind of item")
        if self.kinds & SIZED and self.size not in SIZES:
            raise ValueError(f"this need requires a size from {SIZES}, got {self.size!r}")

    def fits(self, item: Item) -> bool:
        """The right size or one bigger. Never smaller."""
        if item.kind not in self.kinds:
            return False
        if item.kind not in SIZED:
            return True
        return SIZES.index(item.size) - SIZES.index(self.size) in (0, 1)


@dataclass(frozen=True)
class Person:
    """`passes_on` is what they can give away, but only once their need is met."""

    id: str
    name: str
    lat: float
    lon: float
    need: Need | None = None
    passes_on: Item | None = None
    priority: Priority = Priority.STANDARD
    completed: int = 0

    @property
    def can_start(self) -> bool:
        return self.need is None and self.passes_on is not None


@dataclass(frozen=True)
class Link:
    giver: str
    receiver: str
    item: Item
    km: float


@dataclass(frozen=True)
class Chain:
    links: tuple[Link, ...] = field(default_factory=tuple)

    @property
    def people(self) -> tuple[str, ...]:
        if not self.links:
            return ()
        return (self.links[0].giver, *(link.receiver for link in self.links))

    @property
    def km(self) -> float:
        return sum(link.km for link in self.links)


def distance_km(a: Person, b: Person) -> float:
    dlat, dlon = radians(b.lat - a.lat), radians(b.lon - a.lon)
    h = sin(dlat / 2) ** 2 + cos(radians(a.lat)) * cos(radians(b.lat)) * sin(dlon / 2) ** 2
    return 2 * 6371 * asin(sqrt(h))
