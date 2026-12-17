"""Runs a chain, one handover at a time, and repairs it when something goes wrong.

The order rule: you give yours away only after yours has arrived. Every change goes
through this module, so a break can never leave someone colder than they started.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from enum import StrEnum

from .domain import Chain, Item, Link, Person, distance_km
from .finder import MAX_KM, MAX_PEOPLE, Finder, Score, score_chain


class Trouble(StrEnum):
    DECLINED = "declined"
    NO_REPLY = "no_reply"
    DID_NOT_FIT = "did_not_fit"
    BAD_ITEM = "bad_item"
    KEPT_IT = "kept_it"


class RuleBroken(Exception):
    """The step is not allowed right now."""


@dataclass(frozen=True)
class Run:
    """A live chain. The first `done` links have been handed over and confirmed."""

    id: str
    links: tuple[Link, ...]
    done: int = 0
    said_yes: frozenset[tuple[int, str]] = frozenset()

    @property
    def current(self) -> Link | None:
        return self.links[self.done] if self.done < len(self.links) else None

    @property
    def finished(self) -> bool:
        return self.current is None

    @property
    def people(self) -> tuple[str, ...]:
        return Chain(self.links).people

    @property
    def waiting(self) -> tuple[str, ...]:
        """People promised something who have not received it yet."""
        return tuple(link.receiver for link in self.links[self.done :])

    def agreed(self, index: int) -> bool:
        link = self.links[index]
        return {(index, link.giver), (index, link.receiver)} <= self.said_yes


@dataclass(frozen=True)
class Repair:
    """One way to carry on: the new links that replace the broken part."""

    links: tuple[Link, ...]
    score: Score
    kept: tuple[str, ...]  # people from the old plan who still get something


@dataclass(frozen=True)
class Break:
    """Where the chain snapped. `item` is None when there is nothing left to pass on."""

    run: Run
    at: int
    holder: str
    item: Item | None
    lost: tuple[str, ...]
    unavailable: frozenset[str]
    promised: frozenset[tuple[Link, str]] = frozenset()  # handovers people had already agreed to


def start(run_id: str, chain: Chain) -> Run:
    if not chain.links:
        raise RuleBroken("a chain needs at least one handover")
    return Run(run_id, chain.links)


def say_yes(run: Run, index: int, person_id: str) -> Run:
    if not run.done <= index < len(run.links):
        raise RuleBroken("that handover is not open")
    link = run.links[index]
    if person_id not in (link.giver, link.receiver):
        raise RuleBroken("only the two people in a handover can agree to it")
    return replace(run, said_yes=run.said_yes | {(index, person_id)})


def confirm(run: Run, index: int, person_id: str) -> Run:
    """The receiver says the item has arrived."""
    if index != run.done or run.finished:
        raise RuleBroken("the handover before this one has not happened yet")
    if person_id != run.links[index].receiver:
        raise RuleBroken("only the person receiving can confirm")
    if not run.agreed(index):
        raise RuleBroken("both people have to say yes first")
    return replace(run, done=run.done + 1)


def snap(run: Run, person_id: str, trouble: Trouble) -> Break:
    """Cuts the chain where `person_id` was and works out who still holds what."""
    receiving = next(
        (i for i in range(run.done, len(run.links)) if run.links[i].receiver == person_id), None
    )
    if receiving is not None and trouble != Trouble.KEPT_IT:
        link = run.links[receiving]
        usable = trouble != Trouble.BAD_ITEM
        gone = frozenset() if trouble in (Trouble.DID_NOT_FIT, Trouble.BAD_ITEM) else frozenset({person_id})
        return _cut(run, receiving, link.giver, link.item if usable else None, gone)

    giving = run.current
    if giving is not None and giving.giver == person_id:
        # They hold an item but will not, or cannot, pass it on.
        return _cut(run, run.done, person_id, None, frozenset({person_id}))
    raise RuleBroken("that person has no open handover in this chain")


def _cut(run: Run, at: int, holder: str, item: Item | None, gone: frozenset[str]) -> Break:
    kept = replace(
        run,
        links=run.links[:at],
        said_yes=frozenset((i, p) for i, p in run.said_yes if i < at),
    )
    lost = tuple(link.receiver for link in run.links[at:])
    promised = frozenset((run.links[i], p) for i, p in run.said_yes if i >= at)
    return Break(kept, at, holder, item, lost, gone, promised)


def repairs(
    broken: Break,
    people: Iterable[Person],
    busy: Iterable[str] = (),
    limit: int = 3,
    max_people: int = MAX_PEOPLE,
    longest: int | None = None,
) -> list[Repair]:
    """The best few ways to carry on, best first. Empty means the chain ends here.

    `people` must be up to date, including any size that was just corrected.
    `busy` is everyone already in another live chain. `longest` caps how many more people it reaches.
    """
    if broken.item is None:
        return []
    finder = Finder(people, max_people=max_people)
    holder = finder.people.get(broken.holder)
    room = min(finder.max_links - broken.at, longest or MAX_PEOPLE)
    if holder is None or room < 1:
        return []
    blocked = _unavailable(broken, busy)
    found = []
    for receiver, km in finder.options(holder, broken.item):
        if receiver.id in blocked:
            continue
        first = Link(holder.id, receiver.id, broken.item, round(km, 3))
        rest = None
        if receiver.passes_on and room > 1:
            rest = finder.best_from(receiver.id, receiver.passes_on, blocked | {holder.id}, room - 1)
        chain = Chain((first, *(rest.links if rest else ())))
        reached = {link.receiver for link in chain.links}
        kept = tuple(pid for pid in broken.lost if pid in reached)
        found.append(Repair(chain.links, score_chain(chain, finder.people), kept))
    # Same order as choosing a chain, then prefer keeping promises already made.
    found.sort(key=lambda r: (*(-x for x in r.score[:3]), -len(r.kept), -r.score[3], r.links[0].receiver))
    return found[:limit]


def _unavailable(broken: Break, busy: Iterable[str]) -> frozenset[str]:
    return (frozenset(busy) | broken.unavailable | set(broken.run.people)) - {broken.holder}


def holds_up(broken: Break, repair: Repair, people: Iterable[Person], busy: Iterable[str] = ()) -> bool:
    """Checks a repair link by link, without trusting the search or whoever chose it."""
    by_id = {p.id: p for p in people}
    out = _unavailable(broken, busy) | {broken.holder}
    giver, item = broken.holder, broken.item
    if not repair.links or broken.at + len(repair.links) > MAX_PEOPLE - 1:
        return False
    for link in repair.links:
        receiver = by_id.get(link.receiver)
        if receiver is None or receiver.id in out or (link.giver, link.item) != (giver, item) or item is None:
            return False
        if receiver.need is None or not receiver.need.fits(item) or distance_km(by_id[giver], receiver) > MAX_KM:
            return False
        out |= {receiver.id}
        giver, item = receiver.id, receiver.passes_on
    return True


def mend(broken: Break, repair: Repair | None) -> Run:
    """Joins a repair on. With no repair, the chain simply ends where it snapped.

    Anyone whose handover is exactly the same as before does not have to say yes again.
    """
    if repair is None:
        return broken.run
    first = repair.links[0]
    if first.giver != broken.holder or first.item != broken.item:
        raise RuleBroken("this repair does not start where the chain snapped")
    links = (*broken.run.links, *repair.links)
    still = {(i, p) for i, link in enumerate(links) if i >= broken.at for old, p in broken.promised if old == link}
    return replace(broken.run, links=links, said_yes=broken.run.said_yes | still)
