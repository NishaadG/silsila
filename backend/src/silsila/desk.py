"""What one person can do, whether the agent, a button or the keyword reader asks for it.

A desk is tied to the account the message came from. Nothing here takes a person's name or
ID from the message, so nobody can act for somebody else by claiming to be them.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime

from .book import Book, Member, Message
from .domain import SIZED, SIZES, Item, Kind, Need, Person, Priority
from .reader import Reading, find_meeting, read, size_for_age, with_item
from .run import Break, Repair, RuleBroken, Trouble

Chooser = Callable[[Break, list[Repair]], tuple[Repair, str]]


def take_the_first(_broken: Break, options: list[Repair]) -> tuple[Repair, str]:
    return options[0], "It reaches the most people, coldest first."


@dataclass
class Outcome:
    """`say` is a plain fact for the sender, put into words by the agent or a template."""

    say: str
    data: dict
    messages: list[Message]


class Desk:
    def __init__(self, book: Book, sender: str, now: datetime, choose: Chooser = take_the_first):
        self.book, self.sender, self.now, self.choose = book, sender, now, choose

    @property
    def me(self) -> Member:
        if self.sender not in self.book.members:
            raise RuleBroken("share your location first, so we know who is nearby")
        return self.book.members[self.sender]

    def _subject(self) -> str:
        """The person this sender is answering for: themselves, or someone they reported."""
        if self.book.run_of(self.sender):
            return self.sender
        for member in self.book.members.values():
            if member.contact == self.sender and self.book.run_of(member.person.id):
                return member.person.id
        raise RuleBroken("there is no open handover for you right now")

    @staticmethod
    def _check(kind: str, size: str | None) -> tuple[Kind, str | None]:
        try:
            kind = Kind(kind)
        except ValueError:
            raise RuleBroken(f"we pass on {', '.join(Kind)} only") from None
        if kind not in SIZED:
            return kind, None
        if size not in SIZES:
            raise RuleBroken(f"the size is missing or unclear. Sizes are {', '.join(SIZES)}")
        return kind, size

    def save_offer(self, kind: str, size: str | None = None) -> Outcome:
        kind, size = self._check(kind, size)
        person = replace(self.me.person, passes_on=Item(f"{self.sender}-{kind}-{self.now:%m%d%H%M%S}", kind, size))
        self.book.save(replace(self.me, person=person, warmed=False))
        self.book.unfinished.pop(self.sender, None)
        waits = person.need is not None
        return Outcome("offer_saved", {"kind": kind, "size": size, "after_yours_arrives": waits}, [])

    def save_need(self, kind: str, size: str | None = None, child_or_elder: bool = False) -> Outcome:
        kind, size = self._check(kind, size)
        # A sweater and a jacket both do the job, and so do a shawl and a blanket.
        kinds = SIZED if kind in SIZED else frozenset({Kind.SHAWL, Kind.BLANKET})
        young = size in SIZES[:7]
        priority = Priority.VULNERABLE if child_or_elder or young else Priority.STANDARD
        person = replace(self.me.person, need=Need(kinds, size), priority=priority)
        self.book.save(replace(self.me, person=person, warmed=False))
        return Outcome("need_saved", {"kind": kind, "size": size}, [])

    def outgrown(self, kind: str, size: str | None, old_size: str | None = None) -> Outcome:
        """They need the new size now, and can pass the old one on once the new one arrives."""
        needed = self.save_need(kind, size, True)
        if old_size in SIZES or needed.data["kind"] not in SIZED:
            return self.save_offer(kind, old_size)
        # We know what fits now, not what the old one was. That has to be asked.
        self.book.unfinished[self.sender] = ("offer", needed.data["kind"])
        return Outcome("ask", {"missing": "old_size", "intent": "outgrown", "kind": needed.data["kind"]}, [])

    def report_outside(
        self, kind: str, size: str | None, lat: float, lon: float, area: str, language: str = "hi"
    ) -> Outcome:
        kind, size = self._check(kind, size)
        kinds = SIZED if kind in SIZED else frozenset({Kind.SHAWL, Kind.BLANKET})
        pid = f"outside-{len(self.book.members) + 1}"
        person = Person(pid, "Someone outside", lat, lon, need=Need(kinds, size), priority=Priority.OUTSIDE)
        self.book.save(Member(person, area, language, contact=self.sender))
        return Outcome("outside_saved", {"kind": kind, "size": size, "area": area}, [])

    def suggest_meeting(self, when: str, place: str) -> Outcome:
        when, place = plain(when), plain(place)
        messages = self.book.suggest_meeting(self._subject(), when, place, self.now)
        return Outcome("meeting_suggested", {"when": when, "place": place}, messages)

    def agree_meeting(self) -> Outcome:
        _, _, meeting = self.book.meeting_for(self._subject())
        messages = self.book.agree_meeting(self._subject(), self.now)
        return Outcome("meeting_agreed", {"when": meeting.when, "place": meeting.place}, messages)

    def ask_where(self, kind: str | None = None) -> Outcome:
        """The next location they send is where that person is, not where they are."""
        self.book.unfinished[self.sender] = ("outside", kind)
        return Outcome("ask", {"missing": "place", "intent": "outside", "kind": kind}, [])

    def agree(self) -> Outcome:
        subject = self._subject()
        run = self.book.run_of(subject)
        if not self.book._open_for(run, subject):
            return self.agree_meeting()
        return Outcome("agreed", {}, self.book.yes(self._subject(), self.now))

    def received(self) -> Outcome:
        return Outcome("received", {}, self.book.received(self._subject(), self.now, said_by=self.sender))

    def handed_over(self) -> Outcome:
        """The sender says the other person has it now."""
        return Outcome("received", {}, self.book.handed_to(self._subject(), self.now, said_by=self.sender))

    def not_yet(self) -> Outcome:
        """The rules refused to close a handover. Says why, and asks the one person who can close it."""
        subject = self._subject()
        run = self.book.run_of(subject)
        if run.current.giver == subject and run.agreed(run.done):
            return Outcome("only_they_can_say", {"who": run.current.receiver}, self.book.ask_if_it_arrived(subject))
        return Outcome("too_early", {}, [])

    def decline(self) -> Outcome:
        return self._break(Trouble.DECLINED)

    def problem(self, trouble: str, size: str | None = None) -> Outcome:
        kind = Trouble(trouble)
        if kind == Trouble.DID_NOT_FIT and size not in SIZES:
            raise RuleBroken("ask which size would fit")
        return self._break(kind, size)

    def _break(self, trouble: Trouble, size: str | None = None) -> Outcome:
        subject = self._subject()
        run = self.book.run_of(subject)
        if trouble == Trouble.DECLINED and subject not in run.waiting:
            trouble = Trouble.KEPT_IT
        self.book.trouble(subject, trouble, self.now, size)
        return Outcome("noted", {"trouble": trouble}, mend_chain(self.book, run.id, self.now, self.choose))

    def giving(self) -> bool:
        """Theirs has arrived, or they needed nothing, and they have not passed their own on."""
        subject = self._subject()
        run = self.book.run_of(subject)
        return any(x.giver == subject for x in run.links[run.done :]) and subject not in {x.receiver for x in run.links[run.done :]}

    def status(self) -> Outcome:
        run = self.book.run_of(self.sender)
        if run is None:
            return Outcome("no_chain", {"warmed": self.me.warmed}, [])
        ahead = [link.receiver for link in run.links[run.done :]]
        place = ahead.index(self.sender) if self.sender in ahead else 0
        return Outcome("in_chain", {"done": run.done, "of": len(run.links), "before_you": place}, [])

    def leave(self) -> Outcome:
        return Outcome("left", {}, self.book.stop(self.sender, self.now))

    def follow(self, message: str) -> Outcome:
        """The no-model path: act on what the keyword reader is sure about."""
        meeting = find_meeting(message)
        if meeting:
            return self.suggest_meeting(*meeting)
        reading = read(message)
        started = self.book.unfinished.pop(self.sender, None)
        if started and reading.intent in ("unclear", "outside", "need", "offer"):
            reading = finish(started, reading, message)
        return self.act(reading)

    def certain(self, message: str) -> Reading | None:
        """Something to save that is plain from the words alone. Nothing is changed."""
        reading = read(message)
        started = self.book.unfinished.get(self.sender)
        if started and started[0] != "outside" and reading.intent in ("unclear", "need", "offer"):
            reading = finish(started, reading, message)
        sure = reading.intent in ("offer", "need", "outgrown", "outside") and not reading.missing
        return reading if sure else None

    def act(self, r: Reading) -> Outcome:
        if r.missing:
            self.book.unfinished[self.sender] = (r.intent, r.kind)
            return Outcome("ask", {"missing": r.missing[0], "intent": r.intent, "kind": r.kind}, [])
        match r.intent:
            case "yes":
                return self.agree()
            case "no":
                return self.decline()
            case "received":
                return self.handed_over() if self.giving() else self.received()
            case "stop":
                return self.leave()
            case "status":
                return self.status()
            case "problem":
                return self.problem(r.trouble, r.size)
            case "offer":
                return self.save_offer(r.kind, r.size)
            case "need":
                return self.save_need(r.kind, r.size)
            case "outgrown":
                return self.outgrown(r.kind, r.size)
            case "outside":
                return self.ask_where(r.kind)
        return Outcome("not_understood", {}, [])


def finish(started: tuple[str, str | None], answer: Reading, message: str) -> Reading:
    """Joins an answer like "size 10" to what the person was telling us about."""
    intent, kind = started
    kind = kind or answer.kind
    bare = re.fullmatch(r"\D{0,12}(\d{1,2})\D{0,12}", message.strip())
    size = answer.size or (size_for_age(int(bare.group(1))) if bare else None)
    trouble = "did_not_fit" if intent == "problem" else None
    return with_item(intent, Kind(kind) if kind else None, size, trouble)


def plain(words: str) -> str:
    """Words one person sends to another: short, with no links and no phone numbers."""
    words = re.sub(r"\s+", " ", words).strip()
    if not words or len(words) > 60:
        raise RuleBroken("keep the time and the place short")
    if re.search(r"https?:|www\.|\w\.(?:com|in|org|net)\b|@|(?:\d[\s-]?){7,}", words.lower()):
        raise RuleBroken("links, usernames and phone numbers are not passed on")
    return words


def mend_chain(book: Book, run_id: str, now: datetime, choose: Chooser = take_the_first) -> list[Message]:
    """Lets whoever is choosing look for a repair, and checks the one they come back with."""
    broken, options = book.open_breaks[run_id], book.choices(run_id)
    if not options:
        return book.carry_on(run_id, None, now)
    try:
        repair, why = choose(broken, options)
        if repair is None:
            raise ValueError("nothing was chosen")
        messages = book.carry_on(run_id, repair, now)
    except Exception:  # a confused or unavailable model must never block a repair
        repair, why = take_the_first(broken, options)
        messages = book.carry_on(run_id, repair, now)
    book._log(now, run_id, "why", repair.links[0].receiver, why)
    return messages
