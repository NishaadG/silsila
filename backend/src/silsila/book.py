"""The neighbourhood's book: who is in it, which chains are live, what happens next.

No network, clock or model in here. Callers pass the time in, and the book hands back the
messages to send. That makes every conversation repeatable in a test.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta

from . import rules
from .domain import Item, Link, Need, Person, Priority
from .finder import Finder
from .run import Break, Repair, RuleBroken, Run, Trouble, confirm, holds_up, mend, repairs, say_yes, snap, start


@dataclass(frozen=True)
class Waits:
    remind: timedelta
    give_up: timedelta


NORMAL = Waits(timedelta(minutes=30), timedelta(hours=2, minutes=30))
COLD_NIGHT = Waits(timedelta(minutes=10), timedelta(minutes=40))


@dataclass(frozen=True)
class Member:
    """A person plus what only we should know about them."""

    person: Person
    area: str
    language: str = "hi"
    chose_language: bool = False  # if not, we answer in whatever they last wrote
    contact: str | None = None  # whoever reported them, if they cannot be messaged
    stopped: bool = False
    warmed: bool = False
    dropped: int = 0  # said yes, then pulled out. Saying no when first asked never counts
    quiet: int = 0  # never answered

    @property
    def reach(self) -> str:
        return self.contact or self.person.id


@dataclass(frozen=True)
class Message:
    to: str
    kind: str
    data: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Event:
    at: datetime
    run: str | None
    kind: str
    who: str | None = None
    note: str = ""


@dataclass(frozen=True)
class Asked:
    at: datetime
    reminded: bool = False
    until: datetime | None = None  # asked once more, and given this long


@dataclass(frozen=True)
class Meeting:
    by: str
    when: str
    place: str
    agreed: bool = False


@dataclass(frozen=True)
class Past:
    """A decision made when a chain was in trouble, and how it turned out."""

    at: datetime
    run: str
    what: str  # "repair" or "wait"
    who: str
    more: int  # people it was meant to reach
    ended: str = ""  # "finished" or "broke", "answered" or "silent". Empty while we do not know


class Book:
    def __init__(self) -> None:
        self.members: dict[str, Member] = {}
        self.runs: dict[str, Run] = {}
        self.asked: dict[tuple[str, str], Asked] = {}
        self.meetings: dict[tuple[str, str], Meeting] = {}  # (chain, receiver)
        self.open_breaks: dict[str, Break] = {}
        self.unfinished: dict[str, tuple[str, str | None]] = {}  # person: (what they started, kind)
        self.events: list[Event] = []
        self.rulings: list[rules.Ruling] = []
        self.cold_night = False
        self.lowest: float | None = None  # Celsius, from tonight's forecast
        self.past: list[Past] = []

    # People

    def save(self, member: Member) -> None:
        if self.run_of(member.person.id) and member.person.id in self.members:
            raise RuleBroken("details cannot change in the middle of a chain")
        self.members[member.person.id] = member

    def run_of(self, person_id: str) -> Run | None:
        """The live chain this person still has something to do in."""
        for run in self.runs.values():
            if run.id in self.open_breaks and person_id in self.open_breaks[run.id].lost:
                return run
            if run.finished and run.id not in self.open_breaks:
                continue
            if person_id in run.waiting or (run.current and run.current.giver == person_id):
                return run
        return None

    def _busy(self, leave_out: str | None = None) -> set[str]:
        busy = {m.person.id for m in self.members.values() if m.stopped or m.warmed}
        for run in self.runs.values():
            if run.id != leave_out and (not run.finished or run.id in self.open_breaks):
                busy.update(run.people)
        return busy

    # Rules

    def _allow(self, who: str, action: str, about: str, **context: bool) -> None:
        ruling = rules.decide(who, action, about, **context)
        self.rulings.append(ruling)
        if not ruling.allowed:
            raise rules.NotAllowed(ruling)

    def _message(self, person_id: str, kind: str, **data) -> list[Message]:
        member = self.members[person_id]
        reach = self.members.get(member.reach, member)
        ruling = rules.decide(rules.AGENT, "SendMessage", reach.person.id, stopped=reach.stopped)
        self.rulings.append(ruling)
        if not ruling.allowed:
            return []
        return [Message(reach.person.id, kind, {"about": person_id, "language": reach.language, **data})]

    def _log(self, now: datetime, run: str | None, kind: str, who: str | None = None, note: str = "") -> None:
        self.events.append(Event(now, run, kind, who, note))

    # Starting chains

    def start_chains(self, now: datetime) -> list[Message]:
        people = [m.person for m in self.members.values()]
        out: list[Message] = []
        for chain in Finder(people).plan(self._busy()):
            run = start(f"chain-{len(self.runs) + 1}", chain)
            for link in run.links:
                self._propose(link)
            self.runs[run.id] = run
            self._log(now, run.id, "started", run.people[0])
            out += self._ask(run, range(len(run.links)), now)
        return out

    def _propose(self, link: Link) -> None:
        receiver = self.members[link.receiver]
        self._allow(
            rules.AGENT,
            "ProposeHandover",
            f"{link.giver}>{link.receiver}",
            receiverNeedsIt=bool(receiver.person.need and receiver.person.need.fits(link.item)),
            receiverBusy=receiver.person.id in self._busy(),
        )

    def _ask(self, run: Run, indexes: Iterable[int], now: datetime) -> list[Message]:
        """One question per person, covering what they get and what they pass on."""
        out, asked = [], set()
        for index in indexes:
            link = run.links[index]
            for pid in (link.giver, link.receiver):
                if pid in asked or not self._open_for(run, pid):
                    continue
                asked.add(pid)
                self.asked[(run.id, pid)] = Asked(now)
                gets = next((x for x in run.links[run.done :] if x.receiver == pid), None)
                gives = next((x for x in run.links[run.done :] if x.giver == pid), None)
                out += self._message(pid, "join_chain", run=run.id, gets=gets, gives=gives)
        return out

    def _open_for(self, run: Run, pid: str) -> list[int]:
        """Handovers this person has not agreed to yet."""
        return [
            i
            for i in range(run.done, len(run.links))
            if pid in (run.links[i].giver, run.links[i].receiver) and (i, pid) not in run.said_yes
        ]

    # Replies

    def yes(self, person_id: str, now: datetime) -> list[Message]:
        run = self._need_run(person_id)
        for index in self._open_for(run, person_id):
            run = say_yes(run, index, person_id)
        self.runs[run.id] = run
        self.asked.pop((run.id, person_id), None)
        self._learn(run.id, "wait", "answered", person_id)
        self._log(now, run.id, "said_yes", person_id)
        return self._open_current(run, now)

    def _open_current(self, run: Run, now: datetime) -> list[Message]:
        """Once both have agreed, the giver gets the address."""
        link = run.current
        if link is None or not run.agreed(run.done):
            return []
        key = (run.id, f"handover-{link.receiver}")
        if key in self.asked:
            return []
        self._share_location(run, run.done, link.giver)
        self.asked[key] = Asked(now)
        receiver = self.members[link.receiver]
        return [
            *self._message(
                link.giver, "go_meet", link=link, lat=receiver.person.lat, lon=receiver.person.lon, area=receiver.area
            ),
            *self._message(link.receiver, "someone_is_coming", link=link),
        ]

    def _share_location(self, run: Run, index: int, to: str) -> None:
        link = run.links[index]
        self._allow(
            rules.AGENT,
            "ShareLocation",
            link.receiver,
            bothSaidYes=run.agreed(index),
            toTheGiver=to == link.giver,
            earlierHandoversDone=index == run.done,
        )

    def meeting_for(self, person_id: str) -> tuple[Run, Link, Meeting | None]:
        """The handover this person is in the middle of, and any plan to meet."""
        run = self._need_run(person_id)
        link = run.current
        if link is None or person_id not in (link.giver, link.receiver) or not run.agreed(run.done):
            raise RuleBroken("both people have to say yes before planning where to meet")
        return run, link, self.meetings.get((run.id, link.receiver))

    def suggest_meeting(self, person_id: str, when: str, place: str, now: datetime) -> list[Message]:
        run, link, _ = self.meeting_for(person_id)
        self.meetings[(run.id, link.receiver)] = Meeting(person_id, when, place)
        self._log(now, run.id, "meeting_suggested", person_id)
        other = link.receiver if person_id == link.giver else link.giver
        return self._message(other, "meeting_suggested", link=link, by=person_id, when=when, place=place)

    def agree_meeting(self, person_id: str, now: datetime) -> list[Message]:
        run, link, meeting = self.meeting_for(person_id)
        if meeting is None or meeting.agreed or meeting.by == person_id:
            raise RuleBroken("the other person has not suggested a time and place")
        self.meetings[(run.id, link.receiver)] = replace(meeting, agreed=True)
        self._log(now, run.id, "meeting_agreed", person_id)
        return self._message(meeting.by, "meeting_agreed", link=link, when=meeting.when, place=meeting.place)

    def handed_to(self, giver: str, now: datetime, said_by: str) -> list[Message]:
        """The giver says it has arrived. The rules decide whether their word is enough."""
        run = self._need_run(giver)
        link = next((x for x in run.links[run.done :] if x.giver == giver), None)
        if link is None:
            raise RuleBroken("they are not giving anything now")
        return self.received(link.receiver, now, said_by=said_by)

    def ask_if_it_arrived(self, giver: str) -> list[Message]:
        """Once per handover, so nobody is pestered."""
        run = self._need_run(giver)
        receiver = run.current.receiver
        asked = self.asked.get((run.id, f"handover-{receiver}"))
        if asked is None or asked.reminded:
            return []
        self.asked[(run.id, f"handover-{receiver}")] = replace(asked, reminded=True)
        return self._message(receiver, "did_it_arrive", run=run.id)

    def received(self, person_id: str, now: datetime, said_by: str | None = None) -> list[Message]:
        """`said_by` is who sent the message: the person, or whoever reported them."""
        run = self._need_run(person_id)
        index = next((i for i, x in enumerate(run.links) if x.receiver == person_id and i >= run.done), None)
        if index is None:
            raise RuleBroken("nothing is on its way to this person")
        speaker = said_by or person_id
        self._allow(
            rules.person(speaker) if speaker != "agent" else rules.AGENT,
            "CompleteHandover",
            f"{run.id}/{index}",
            isReceiver=speaker in (person_id, self.members[person_id].contact),
            bothSaidYes=run.agreed(index),
            earlierHandoversDone=index == run.done,
        )
        link = run.links[index]
        run = confirm(run, index, person_id)
        self.runs[run.id] = run
        self.asked.pop((run.id, f"handover-{person_id}"), None)
        self.meetings.pop((run.id, person_id), None)
        self._log(now, run.id, "handed_over", person_id, link.item.kind)
        member, giver = self.members[person_id], self.members[link.giver]
        self.members[person_id] = replace(
            member, warmed=True, person=replace(member.person, completed=member.person.completed + 1)
        )
        self.members[link.giver] = replace(
            giver, warmed=True, person=replace(giver.person, completed=giver.person.completed + 1)
        )
        out = self._message(link.giver, "thank_you", link=link)
        if run.finished:
            self._learn(run.id, "repair", "finished")
            self._log(now, run.id, "finished")
            return out
        return out + self._open_current(run, now)

    def trouble(self, person_id: str, trouble: Trouble, now: datetime, size: str | None = None, quiet: bool = False) -> Break:
        """Snaps the chain. The caller then picks from `choices` and calls `carry_on`."""
        run = self._need_run(person_id)
        broken = snap(run, person_id, trouble)
        member = self._remember(run, person_id, trouble, quiet)
        if trouble == Trouble.DID_NOT_FIT and size:
            need = replace(member.person.need, size=size)
            self.members[person_id] = replace(member, person=replace(member.person, need=need))
        if trouble == Trouble.BAD_ITEM:
            holder = self.members[broken.holder]
            self.members[broken.holder] = replace(holder, person=replace(holder.person, passes_on=None))
        self.runs[run.id] = broken.run
        self.open_breaks[run.id] = broken
        for key in [k for k in self.asked if k[0] == run.id]:
            del self.asked[key]
        for key in [k for k in self.meetings if k[0] == run.id]:
            del self.meetings[key]
        self._log(now, run.id, "snapped", person_id, trouble)
        return broken

    def _remember(self, run: Run, person_id: str, trouble: Trouble, quiet: bool) -> Member:
        """What this says about the person, and about the last decision made for this chain."""
        member = self.members[person_id]
        promised = any(who == person_id for i, who in run.said_yes if i >= run.done)
        if trouble == Trouble.NO_REPLY or quiet:
            member = replace(member, quiet=member.quiet + 1)
        elif trouble in (Trouble.DECLINED, Trouble.KEPT_IT) and promised:
            member = replace(member, dropped=member.dropped + 1)
        self.members[person_id] = member
        self._learn(run.id, "wait", "silent", person_id)
        self._learn(run.id, "repair", "broke")
        return member

    def _learn(self, run_id: str, what: str, ended: str, who: str | None = None) -> None:
        self.past = [
            replace(p, ended=ended) if (p.run, p.what, p.ended) == (run_id, what, "") and who in (None, p.who) else p
            for p in self.past
        ]

    def choices(self, run_id: str) -> list[Repair]:
        return self.ways(self.open_breaks[run_id])

    def ways(self, broken: Break, longest: int | None = None, without: Iterable[str] = ()) -> list[Repair]:
        """Ways to carry on. Nobody outside can be left out on purpose."""
        left_out = {p for p in without if self.members[p].person.priority != Priority.OUTSIDE}
        busy = self._busy(leave_out=broken.run.id) | left_out
        return repairs(broken, [m.person for m in self.members.values()], busy, longest=longest)

    def ask_again(self, person_id: str, minutes: int, now: datetime, why: str = "") -> list[Message]:
        """Gives somebody who went quiet one more chance. The rules decide whether the others can wait."""
        run = self._need_run(person_id)
        key = (run.id, person_id)
        asked = self.asked.get(key)
        if asked is None:
            raise RuleBroken("nothing is waiting for this person's answer")
        self._allow(
            rules.AGENT,
            "WaitLonger",
            person_id,
            askedTwice=asked.until is not None,
            coldNight=self.cold_night,
            outsideWaiting=any(self.members[p].person.priority == Priority.OUTSIDE for p in run.waiting),
        )
        minutes = min(max(minutes, 10), 60)
        self.asked[key] = replace(asked, reminded=True, until=now + timedelta(minutes=minutes))
        self.past.append(Past(now, run.id, "wait", person_id, len(run.waiting)))
        self._log(now, run.id, "waited", person_id)
        if why:
            self._log(now, run.id, "why", person_id, why)
        return self._message(person_id, "still_there", run=run.id)

    def carry_on(self, run_id: str, repair: Repair | None, now: datetime) -> list[Message]:
        people = [m.person for m in self.members.values()]
        if repair and not holds_up(self.open_breaks[run_id], repair, people, self._busy(leave_out=run_id)):
            raise RuleBroken("that repair would not work any more")
        broken = self.open_breaks.pop(run_id)
        run = mend(broken, repair)
        out: list[Message] = []
        if repair is not None:
            self.runs[run_id] = run
            self._log(now, run_id, "repaired", repair.links[0].receiver)
            self.past.append(Past(now, run_id, "repair", repair.links[0].receiver, len(repair.links)))
            out += self._ask(run, range(run.done, len(run.links)), now)
        else:
            self.runs[run_id] = run
            self._log(now, run_id, "ended_early" if run.finished else "shortened", broken.holder)
            out += self._ask(run, range(run.done, len(run.links)), now)
        for pid in broken.lost:
            if pid not in broken.unavailable and pid not in run.people:
                out += self._message(pid, "still_on_the_list")
        return out + self._open_current(run, now)

    def stop(self, person_id: str, now: datetime) -> list[Message]:
        """They are out at once. Any chain they were in repairs itself."""
        run = self.run_of(person_id)
        out: list[Message] = []
        if run and run.id not in self.open_breaks:
            receiving = person_id in run.waiting
            self.trouble(person_id, Trouble.DECLINED if receiving else Trouble.KEPT_IT, now)
            self.members[person_id] = replace(self.members[person_id], stopped=True)
            options = self.choices(run.id)
            out = self.carry_on(run.id, options[0] if options else None, now)
        self._forget(person_id)
        self._log(now, None, "left", person_id)
        for other in [m for m in self.members.values() if m.contact == person_id and not m.stopped]:
            out += self.stop(other.person.id, now)  # nobody is left to answer for them
        return out

    def _forget(self, person_id: str) -> None:
        """Keeps only an ID, so finished chains still add up and nobody writes to them again."""
        blank = Person(person_id, "Someone", 0.0, 0.0)
        self.members[person_id] = Member(blank, area="", contact=self.members[person_id].contact, stopped=True)

    # Time passing

    def tick(self, now: datetime) -> tuple[list[Message], list[str]]:
        """Sends reminders. Returns them with the people who have run out of time."""
        waits = COLD_NIGHT if self.cold_night else NORMAL
        out, silent = [], []
        for (run_id, who), asked in list(self.asked.items()):
            waited = now - asked.at
            if who.startswith("handover-"):
                # Something may already be in their hands, so a person has to answer.
                if waited >= waits.give_up and not asked.reminded:
                    self.asked[(run_id, who)] = replace(asked, reminded=True)
                    out += self._message(who.removeprefix("handover-"), "did_it_arrive", run=run_id)
            elif asked.until and now < asked.until:
                continue
            elif waited >= waits.give_up:
                silent.append(who)
            elif waited >= waits.remind and not asked.reminded:
                self.asked[(run_id, who)] = replace(asked, reminded=True)
                out += self._message(who, "reminder", run=run_id)
        return out, silent

    def _need_run(self, person_id: str) -> Run:
        run = self.run_of(person_id)
        if run is None:
            raise RuleBroken("there is no open handover for this person")
        if run.id in self.open_breaks:
            raise RuleBroken("this chain is being repaired")
        return run


__all__ = ["Asked", "Book", "Event", "Item", "Member", "Message", "Need", "Priority"]
