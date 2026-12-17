"""Chooses chains. Deterministic: the same people always give the same chains.

A chain is scored in this order:
  1. people reached who are outside in the cold
  2. children and older people reached
  3. everyone reached
  4. less distance, then people who have completed handovers before

The search is branch and bound. For each person we first work out the most that could
still follow them if people were allowed to repeat. That can only overestimate, so any
branch whose estimate cannot beat the best chain so far is skipped safely.

Planning many chains at once has a trap: a long chain can use up the people another chain
needed to reach someone outside. So the plan first matches as many people outside as
possible directly, then rebuilds one chain at a time around the others. A chain is only
replaced by a better one, so lengthening chains never costs a person outside their place.
"""

from __future__ import annotations

from collections.abc import Iterable

from .domain import Chain, Item, Link, Person, Priority, distance_km

MAX_PEOPLE = 6
MAX_KM = 5.0
MAX_STEPS = 5_000  # a safety stop for crowds where everyone wears the same size

MAX_ROUNDS = 6

Score = tuple[int, int, int, float, int]


def _worth(receiver: Person, km: float) -> int:
    """The scoring order packed into one number, so chains can be added and compared."""
    counts = 1 + 10 * (receiver.priority == Priority.VULNERABLE) + 100 * (receiver.priority == Priority.OUTSIDE)
    return counts * 10**9 - round(km * 1000) * 1000 + min(receiver.completed, 99)


def score_chain(chain: Chain, people: dict[str, Person]) -> Score:
    reached = [people[link.receiver] for link in chain.links]
    return (
        sum(p.priority == Priority.OUTSIDE for p in reached),
        sum(p.priority == Priority.VULNERABLE for p in reached),
        len(reached),
        -round(chain.km, 3),
        sum(min(p.completed, 99) for p in reached),
    )


def score_plan(chains: Iterable[Chain], people: dict[str, Person]) -> Score:
    scores = [score_chain(chain, people) for chain in chains]
    if not scores:
        return (0, 0, 0, 0.0, 0)
    return tuple(round(sum(column), 3) for column in zip(*scores))  # type: ignore[return-value]


class Finder:
    def __init__(self, people: Iterable[Person], max_people: int = MAX_PEOPLE, max_km: float = MAX_KM):
        if max_people > 10:
            raise ValueError("chains are scored for at most 10 people")
        self.people = {p.id: p for p in sorted(people, key=lambda p: p.id)}
        self.max_links = max_people - 1
        self.max_km = max_km
        self._options: dict[tuple[str, Item], tuple[tuple[Person, float], ...]] = {}
        self._open: dict[frozenset[str], tuple[dict, dict]] = {}

    def options(self, giver: Person, item: Item) -> tuple[tuple[Person, float], ...]:
        """Everyone who could take this item from this person."""
        key = (giver.id, item)
        if key not in self._options:
            found = []
            for other in self.people.values():
                if other.id == giver.id or other.need is None or not other.need.fits(item):
                    continue
                km = distance_km(giver, other)
                if km <= self.max_km:
                    found.append((other, round(km, 3)))
            self._options[key] = tuple(found)
        return self._options[key]

    def _choices(self, holder: Person, item: Item, blocked: frozenset[str]) -> list[tuple[int, Person, float]]:
        """Open options with their worth, kept for each set of blocked people."""
        memo = self._open.setdefault(blocked, ({}, {}))[0]
        key = (holder.id, item.id)
        if key not in memo:
            memo[key] = [
                (_worth(other, km), other, km)
                for other, km in self.options(holder, item)
                if other.id not in blocked
            ]
        return memo[key]

    def _bound(self, holder: Person, left: int, blocked: frozenset[str]) -> int:
        """The most that could follow `holder`, allowing repeats. Never too low."""
        if left == 0 or holder.passes_on is None:
            return 0
        memo = self._open.setdefault(blocked, ({}, {}))[1]
        key = (holder.id, left)
        if key not in memo:
            memo[key] = max(
                (
                    worth + self._bound(other, left - 1, blocked)
                    for worth, other, _ in self._choices(holder, holder.passes_on, blocked)
                ),
                default=0,
            )
        return memo[key]

    def best_from(
        self,
        holder_id: str,
        item: Item,
        blocked: Iterable[str] = (),
        max_links: int | None = None,
    ) -> Chain | None:
        """The best chain for an item that `holder_id` has in hand right now."""
        blocked = frozenset(blocked)
        limit = self.max_links if max_links is None else max_links
        best: tuple[int, tuple[Link, ...]] = (0, ())
        steps = 0

        def walk(holder: Person, item: Item, links: tuple[Link, ...], seen: frozenset[str], worth: int) -> None:
            nonlocal best, steps
            branches = []
            for gain, other, km in self._choices(holder, item, blocked):
                if other.id in seen:
                    continue
                now = worth + gain
                most = now + self._bound(other, limit - len(links) - 1, blocked)
                branches.append((-most, other.id, now, other, km))
            for minus_most, _, now, other, km in sorted(branches, key=lambda b: b[:2]):
                steps += 1
                if -minus_most <= best[0] or steps > MAX_STEPS:
                    return
                grown = (*links, Link(holder.id, other.id, item, km))
                if now > best[0]:
                    best = (now, grown)
                if other.passes_on is not None and len(grown) < limit:
                    walk(other, other.passes_on, grown, seen | {other.id}, now)

        if limit > 0:
            walk(self.people[holder_id], item, (), frozenset({holder_id}), 0)
        return Chain(best[1]) if best[1] else None

    def plan(self, blocked: Iterable[str] = ()) -> list[Chain]:
        """Chains for every free item, with nobody in two chains."""
        taken = frozenset(blocked)
        starters = [p for p in self.people.values() if p.can_start and p.id not in taken]
        chains = self._reach_outside(starters, taken)
        free = taken | {p.id for p in starters}
        for _ in range(MAX_ROUNDS):
            changed = False
            for starter in starters:
                others = free.union(*(c.people for pid, c in chains.items() if pid != starter.id))
                better = self.best_from(starter.id, starter.passes_on, others)
                if better and self._beats(better, chains.get(starter.id)):
                    chains[starter.id] = better
                    changed = True
            if not changed:
                break
        return sorted(
            chains.values(),
            key=lambda c: (tuple(-x for x in score_chain(c, self.people)), c.people[0]),
        )

    def _beats(self, new: Chain, old: Chain | None) -> bool:
        return old is None or score_chain(new, self.people) > score_chain(old, self.people)

    def _reach_outside(self, starters: list[Person], blocked: frozenset[str]) -> dict[str, Chain]:
        """The most people outside that can be given something directly (maximum matching)."""
        taken_by: dict[str, Person] = {}

        def place(starter: Person, tried: set[str]) -> bool:
            nearest = sorted(self.options(starter, starter.passes_on), key=lambda o: (o[1], o[0].id))
            for other, _ in nearest:
                if other.priority != Priority.OUTSIDE or other.id in blocked or other.id in tried:
                    continue
                tried.add(other.id)
                if other.id not in taken_by or place(taken_by[other.id], tried):
                    taken_by[other.id] = starter
                    return True
            return False

        for starter in starters:
            place(starter, set())
        chains = {}
        for pid, starter in taken_by.items():
            km = next(km for other, km in self.options(starter, starter.passes_on) if other.id == pid)
            chains[starter.id] = Chain((Link(starter.id, pid, starter.passes_on, km),))
        return chains
