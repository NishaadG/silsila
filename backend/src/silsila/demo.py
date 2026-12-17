"""The "Try it" neighbourhood: invented people in Pune. The visitor is Riya's parent.

The neighbours answer by themselves, one step at a time, using the same desk as everybody
else. Nothing here is special-cased in the engine.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from .agent import Brain, Mender, Reply, Step, brains, say_outcome
from .book import Member
from .desk import Desk
from .domain import Item, Kind, Need, Person, Priority
from .run import RuleBroken
from .town import Line, Town

YOU = "riya"
START = datetime(2026, 12, 19, 19, 30)
TURN_LIMIT = 60
WARM = frozenset({Kind.SWEATER, Kind.JACKET})

# id, name, area, lat, lon, needs, gives, what they give, priority, handovers done before
CAST = [
    ("aarav", "Aarav", "Model Colony", 18.5292, 73.8412, None, "12", Kind.JACKET, Priority.STANDARD, 2),
    ("riya", "Riya", "Deccan", 18.5167, 73.8411, None, None, None, Priority.STANDARD, 0),
    ("kabir", "Kabir", "Shivajinagar", 18.5314, 73.8480, "10", "8", Kind.SWEATER, Priority.VULNERABLE, 1),
    ("meena", "Meena", "Kasba Peth", 18.5209, 73.8577, "8", "6", Kind.SWEATER, Priority.VULNERABLE, 0),
    ("zoya", "Zoya", "Camp", 18.5122, 73.8790, "10", "8", Kind.JACKET, Priority.VULNERABLE, 0),
    ("yusuf", "Yusuf", "Bhawani Peth", 18.5098, 73.8672, "8", "6", Kind.SWEATER, Priority.VULNERABLE, 3),
    ("sana", "Sana", "Sadashiv Peth", 18.5105, 73.8475, "8", None, None, Priority.VULNERABLE, 0),
    ("dev", "Dev", "Erandwane", 18.5089, 73.8330, "6", None, None, Priority.VULNERABLE, 0),
    ("asha", "Asha", "Shivajinagar", 18.5330, 73.8500, None, None, None, Priority.STANDARD, 5),
]
OUTSIDE = ("child", "A child", "Shivajinagar station", 18.5321, 73.8497, "6")


def new_town(town_id: str) -> Town:
    town = Town(town_id, now=START, you=YOU)
    for pid, name, area, lat, lon, needs, gives, kind, priority, done in CAST:
        item = Item(f"{pid}-{kind}", kind, gives) if gives else None
        need = Need(WARM, needs) if needs else None
        person = Person(pid, name, lat, lon, need=need, passes_on=item, priority=priority, completed=done)
        town.book.save(Member(person, area, "hinglish"))
    pid, name, area, lat, lon, size = OUTSIDE
    child = Person(pid, name, lat, lon, need=Need(WARM, size), priority=Priority.OUTSIDE)
    town.book.save(Member(child, area, "hinglish", contact="asha"))
    return town


def talk(town: Town, text: str, models: list[Brain] | None = None) -> None:
    """One message from the visitor. Chains start once we know what they have and need."""
    if town.turns >= TURN_LIMIT:
        raise RuleBroken("this demo has had a long evening. Start a new one")
    town.turns += 1
    town.now += timedelta(minutes=1)
    had_a_need = town.book.members[YOU].person.need is not None
    town.hear(YOU, text, town.now, models, plan=False)
    me = town.book.members[YOU].person
    if me.passes_on or had_a_need:
        town.look_for_chains(town.now)


def _next(town: Town) -> tuple[str, str, str] | None:
    """The next neighbour with something to do: (who, what they write, action)."""
    book = town.book
    for run in book.runs.values():
        if run.finished or run.id in book.open_breaks:
            continue
        for pid in run.people:
            voice = book.members[pid].reach
            if voice != YOU and not book.members[voice].stopped and book._open_for(run, pid):
                if pid in run.waiting or (run.current and run.current.giver == pid):
                    return voice, "Haan, theek hai", "agree"
        link = run.current
        if not run.agreed(run.done):
            continue
        giver, receiver = book.members[link.giver].reach, book.members[link.receiver].reach
        meeting = book.meetings.get((run.id, link.receiver))
        if meeting is None:
            if giver != YOU:
                return giver, f"aaj {_clock(town, 40)}, {MEET.get(link.receiver, 'chowk')}", "suggest"
        elif not meeting.agreed:
            other = receiver if meeting.by == link.giver else giver
            if other != YOU:
                return other, "Haan, aa jaunga" if other in ("aarav", "kabir", "yusuf", "dev") else "Haan, aa jaungi", "agree"
        elif receiver != YOU:
            return receiver, "Mil gaya!", "received"
    return None


MEET = {
    "riya": "Garware bridge bus stop", "kabir": "Balgandharva chowk", "meena": "Kasba Ganpati",
    "zoya": "MG Road corner", "yusuf": "Bhawani Mata chowk", "sana": "SP College gate",
    "dev": "Nal Stop", "child": "Shivajinagar station gate 2",
}  # fmt: skip


def _clock(town: Town, minutes: int) -> str:
    at = town.now + timedelta(minutes=minutes)
    return (at - timedelta(minutes=at.minute % 15)).strftime("%I:%M").lstrip("0") + " baje"


def waiting_for_neighbours(town: Town) -> bool:
    return _next(town) is not None


def step(town: Town) -> bool:
    """Lets one neighbour act. False when everyone is waiting for the visitor, or all is done."""
    turn = _next(town)
    if turn is None:
        return False
    who, text, action = turn
    town.now += timedelta(minutes=25 if action == "received" else 2)
    desk = Desk(town.book, who, town.now)
    if action == "suggest":
        when, place = text.split(", ")
        outcome = desk.suggest_meeting(when, place)
    else:
        outcome = desk.received() if action == "received" else desk.agree()
    _as(town, desk, text, outcome)
    return True


def _as(town: Town, desk: Desk, text: str, outcome, steps: list[Step] = (), by: str = "neighbour") -> None:
    town._write(desk.sender, Line("user", text, town.now))
    reply = Reply(say_outcome(outcome, "hinglish", desk), outcome.messages, by, "hinglish", list(steps))
    town.after(desk.sender, reply, town.now)


def can_drop(town: Town) -> list[str]:
    """Neighbours still waiting for something, who could pull out now."""
    return [
        pid
        for run in town.book.runs.values()
        for pid in run.waiting
        if town.book.members[pid].reach not in (YOU,) and town.book.members[pid].contact is None
    ]


def drop(town: Town, who: str, models: list[Brain] | None = None) -> None:
    """A neighbour pulls out. The agent chooses how to carry on."""
    if who not in can_drop(town):
        raise RuleBroken("they are not waiting for anything right now")
    town.now += timedelta(minutes=2)
    mender = Mender(town.book, brains() if models is None else models)
    desk = Desk(town.book, who, town.now, mender.choose)
    outcome = desk.decline()
    _as(town, desk, "Sorry, ab nahi ho payega", outcome, mender.steps, "silsila")


def wait(town: Town, minutes: int, models: list[Brain] | None = None) -> None:
    town.now += timedelta(minutes=min(max(minutes, 5), 180))
    town.pass_time(town.now, models)


def make_it_cold(town: Town) -> None:
    town.book.cold_night = True

