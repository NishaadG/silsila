"""A neighbourhood as it is saved: the book, everyone's chat, and a feed of what happened."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from pydantic import TypeAdapter

from . import agent, mender, rules
from .agent import Reply
from .book import Asked, Book, Event, Meeting, Member, Message, Past
from .models import Brain, Step
from .run import Break, Run
from .words import buttons, put

KEEP = 60  # chat lines, steps and rulings kept per neighbourhood


@dataclass
class Line:
    who: str  # "user" or "assistant"
    text: str
    at: datetime
    by: str = ""


@dataclass
class Note:
    """Something the agent did, with the moment it did it."""

    at: datetime
    tool: str
    result: str
    ok: bool
    by: str


@dataclass
class Sent:
    to: str
    text: str
    buttons: tuple[str, ...] = ()


@dataclass
class Town:
    id: str
    book: Book = field(default_factory=Book)
    chats: dict[str, list[Line]] = field(default_factory=dict)
    notes: list[Note] = field(default_factory=list)
    now: datetime | None = None  # set only in the demo, which has its own clock
    you: str | None = None
    turns: int = 0

    def hear(
        self, sender: str, text: str, now: datetime, models: list[Brain] | None = None, plan: bool = True
    ) -> list[Sent]:
        """One message in, and everything to be sent because of it."""
        history = [(line.who, line.text) for line in self.chats.get(sender, [])]
        self._write(sender, Line("user", text, now))
        reply = agent.answer(self.book, sender, text, now, history, models)
        return self.after(sender, reply, now, plan)

    def after(self, sender: str, reply: Reply, now: datetime, plan: bool = True) -> list[Sent]:
        self.note(reply.steps, reply.by, now)
        self._write(sender, Line("assistant", reply.text, now, reply.by))
        sent = [Sent(sender, reply.text), *self.send(reply.messages, now)]
        return [*sent, *self.look_for_chains(now)] if plan else sent

    def trim(self) -> None:
        self.book.rulings = self.book.rulings[-KEEP:]
        self.book.events = self.book.events[-400:]
        self.book.past = self.book.past[-200:]

    def look_for_chains(self, now: datetime) -> list[Sent]:
        return self.send(self.book.start_chains(now), now)

    def pass_time(self, now: datetime, models: list[Brain] | None = None) -> list[Sent]:
        messages, steps = mender.pass_time(self.book, now, models)
        self.note(steps, "", now)
        return [*self.send(messages, now), *self.look_for_chains(now)]

    def send(self, messages: list[Message], now: datetime) -> list[Sent]:
        sent = []
        for message in messages:
            if self._out_of_date(message):
                continue
            text = put(self.book, message)
            self._write(message.to, Line("assistant", text, now, "message"))
            sent.append(Sent(message.to, text, buttons(self.book, message)))
        return sent

    def _out_of_date(self, message: Message) -> bool:
        """Two breaks in one go can leave a question about a handover that has changed since."""
        if message.kind != "join_chain":
            return False
        run = self.book.runs[message.data["run"]]
        links = [x for x in (message.data["gets"], message.data["gives"]) if x]
        return not links or not set(links) <= set(run.links[run.done :])

    def note(self, steps: list[Step], by: str, now: datetime) -> None:
        self.notes = [*self.notes, *(Note(now, s.tool, s.result, s.ok, by) for s in steps)][-KEEP:]

    def _write(self, person: str, line: Line) -> None:
        self.chats[person] = [*self.chats.get(person, []), line][-KEEP:]


@dataclass
class Saved:
    """A town with every key a plain string, ready for JSON."""

    id: str
    members: dict[str, Member]
    runs: dict[str, Run]
    asked: list[tuple[str, str, Asked]]
    meetings: list[tuple[str, str, Meeting]]
    open_breaks: dict[str, Break]
    unfinished: dict[str, tuple[str, str | None]]
    events: list[Event]
    rulings: list[rules.Ruling]
    cold_night: bool
    chats: dict[str, list[Line]]
    notes: list[Note]
    now: datetime | None
    you: str | None
    turns: int
    lowest: float | None = None
    past: list[Past] = field(default_factory=list)


_SAVED = TypeAdapter(Saved)


def dump(town: Town) -> bytes:
    town.trim()
    b = town.book
    # Nobody's messages are kept after they leave.
    chats = {p: lines for p, lines in town.chats.items() if p not in b.members or not b.members[p].stopped}
    return _SAVED.dump_json(
        Saved(
            town.id, b.members, b.runs, [(*k, v) for k, v in b.asked.items()],
            [(*k, v) for k, v in b.meetings.items()], b.open_breaks, b.unfinished, b.events,
            b.rulings, b.cold_night, chats, town.notes, town.now, town.you, town.turns, b.lowest, b.past,
        )  # fmt: skip
    )


def load(data: bytes | str) -> Town:
    s = _SAVED.validate_json(data)
    book = Book()
    book.members, book.runs, book.open_breaks, book.unfinished = s.members, s.runs, s.open_breaks, s.unfinished
    book.asked = {(run, who): asked for run, who, asked in s.asked}
    book.meetings = {(run, who): meeting for run, who, meeting in s.meetings}
    book.events, book.rulings, book.cold_night = s.events, s.rulings, s.cold_night
    book.lowest, book.past = s.lowest, s.past
    return Town(s.id, book, s.chats, s.notes, s.now, s.you, s.turns)
