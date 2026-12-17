"""The "Try it" neighbourhood: invented people in a city the visitor picks. The visitor is Riya's parent.

The neighbours answer by themselves, one step at a time, using the same desk as everybody
else. Nothing here is special-cased in the engine.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from math import cos, radians

from .agent import Reply, say_outcome
from .book import Member, Past
from .desk import Desk
from .domain import Item, Kind, Need, Person, Priority
from .mender import Mender
from .models import Brain, Step, thinkers
from .run import RuleBroken
from .town import Line, Town

YOU = "riya"
START = datetime(2026, 12, 19, 19, 30)
TURN_LIMIT = 60
WARM = frozenset({Kind.SWEATER, Kind.JACKET})

# id, name, km east and north of the middle, needs, gives, what they give, priority, handovers done before
CAST = [
    ("aarav", "Aarav", -0.7, 1.2, None, "12", Kind.JACKET, Priority.STANDARD, 2),
    ("riya", "Riya", -0.7, -0.2, None, None, None, Priority.STANDARD, 0),
    ("kabir", "Kabir", 0.0, 1.5, "10", "8", Kind.SWEATER, Priority.VULNERABLE, 1),
    ("meena", "Meena", 1.0, 0.3, "8", "6", Kind.SWEATER, Priority.VULNERABLE, 0),
    ("zoya", "Zoya", 3.3, -0.7, "10", "8", Kind.JACKET, Priority.VULNERABLE, 5),
    ("yusuf", "Yusuf", 2.0, -0.9, "8", "6", Kind.SWEATER, Priority.VULNERABLE, 3),
    ("sana", "Sana", -0.1, -0.8, "8", None, None, Priority.VULNERABLE, 0),
    ("dev", "Dev", -1.6, -1.0, "6", None, None, Priority.VULNERABLE, 0),
    ("asha", "Asha", 0.2, 1.7, None, None, None, Priority.STANDARD, 5),
]
OUTSIDE = ("child", "A child", 0.2, 1.6, "6")
# How earlier trouble turned out, as invented as the people: days ago, what was done, people it added, the end
BEFORE = [(9, "repair", 2, "finished"), (7, "repair", 2, "broke"), (6, "wait", 2, "answered"), (4, "repair", 3, "finished"), (2, "repair", 1, "finished")]


@dataclass(frozen=True)
class City:
    """Real area names for invented people. Where exactly they live is made up."""

    name: str
    middle: tuple[float, float]
    areas: dict[str, str]
    meet: dict[str, str]  # where each person likes to meet


IDS = [c[0] for c in CAST]


def _city(name: str, lat: float, lon: float, areas: str, station: str, meet: str) -> City:
    named = dict(zip(IDS, areas.split(", "), strict=True)) | {"child": station}
    places = dict(zip(IDS[1:8], meet.split(", "), strict=True)) | {"child": f"{station} gate 1"}
    return City(name, (lat, lon), named, places)


CITIES = {
    "delhi": _city(
        "Delhi", 28.6450, 77.2010,
        "Patel Nagar, Karol Bagh, Paharganj, Daryaganj, Jama Masjid, Chandni Chowk, Rajinder Nagar, Jhandewalan, Paharganj",
        "New Delhi station",
        "Karol Bagh metro, Paharganj main bazaar, Delhi Gate metro, Jama Masjid metro, Chandni Chowk metro, Rajinder Place metro, Jhandewalan metro",
    ),
    "lucknow": _city(
        "Lucknow", 26.8500, 80.9300,
        "Alambagh, Hazratganj, Charbagh, Aminabad, Chowk, Kaiserbagh, Lalbagh, Husainganj, Charbagh",
        "Charbagh station",
        "Hazratganj metro, Charbagh bus stand, Aminabad market, Chowk crossing, Kaiserbagh bus stand, Lalbagh crossing, Husainganj metro",
    ),
    "amritsar": _city(
        "Amritsar", 31.6330, 74.8723,
        "Ranjit Avenue, Lawrence Road, Putligarh, Hall Bazaar, Sultanwind, Katra Ahluwalia, Mall Road, Chheharta, Putligarh",
        "Amritsar Junction",
        "Lawrence Road market, Putligarh chowk, Hall Gate, Sultanwind Gate, Town Hall, Mall Road crossing, Chheharta chowk",
    ),
    "ranchi": _city(
        "Ranchi", 23.3600, 85.3250,
        "Harmu, Lalpur, Doranda, Upper Bazaar, Kanke Road, Hindpiri, Kokar, Bariatu, Doranda",
        "Ranchi Junction",
        "Lalpur chowk, Doranda market, Upper Bazaar gate, Kanke Road crossing, Firayalal chowk, Kokar chowk, Bariatu crossing",
    ),
    "pune": _city(
        "Pune", 18.5185, 73.8480,
        "Model Colony, Deccan, Shivajinagar, Kasba Peth, Camp, Bhawani Peth, Sadashiv Peth, Erandwane, Shivajinagar",
        "Shivajinagar station",
        "Garware bridge, Balgandharva chowk, Kasba Ganpati, MG Road corner, Bhawani Mata chowk, SP College gate, Nal Stop",
    ),
}  # fmt: skip


def city_of(town: Town) -> City:
    """Saved in the town's ID: try-delhi-1f3a..."""
    return CITIES[town.id.split("-")[1]]


def new_town(name: str, city: str = "delhi") -> Town:
    town = Town(f"try-{city}-{name}", now=START, you=YOU)
    lat, lon = CITIES[city].middle

    def at(east: float, north: float) -> tuple[float, float]:
        return round(lat + north / 111.2, 5), round(lon + east / (111.2 * cos(radians(lat))), 5)

    areas = CITIES[city].areas
    for pid, name_, east, north, needs, gives, kind, priority, done in CAST:
        item = Item(f"{pid}-{kind}", kind, gives) if gives else None
        need = Need(WARM, needs) if needs else None
        person = Person(pid, name_, *at(east, north), need=need, passes_on=item, priority=priority, completed=done)
        town.book.save(Member(person, areas[pid], "hinglish"))
    pid, name_, east, north, size = OUTSIDE
    child = Person(pid, name_, *at(east, north), need=Need(WARM, size), priority=Priority.OUTSIDE)
    town.book.save(Member(child, areas[pid], "hinglish", contact="asha"))
    town.book.members["yusuf"] = replace(town.book.members["yusuf"], dropped=2)
    town.book.lowest = 12.0
    town.book.past = [Past(START - timedelta(days=d), f"old-{d}", what, "", more, ended) for d, what, more, ended in BEFORE]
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
                return giver, f"aaj {_clock(town, 40)}, {city_of(town).meet.get(link.receiver, 'chowk')}", "suggest"
        elif not meeting.agreed:
            other = receiver if meeting.by == link.giver else giver
            if other != YOU:
                return other, "Haan, aa jaunga" if other in ("aarav", "kabir", "yusuf", "dev") else "Haan, aa jaungi", "agree"
        elif receiver != YOU:
            return receiver, "Mil gaya!", "received"
    return None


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
    mender = Mender(town.book, thinkers() if models is None else models, town.now)
    desk = Desk(town.book, who, town.now, mender.choose)
    outcome = desk.decline()
    _as(town, desk, "Sorry, ab nahi ho payega", outcome, mender.steps, "silsila")


def wait(town: Town, minutes: int, models: list[Brain] | None = None) -> None:
    town.now += timedelta(minutes=min(max(minutes, 5), 180))
    town.pass_time(town.now, models)


def make_it_cold(town: Town) -> None:
    town.book.cold_night, town.book.lowest = True, 4.0

