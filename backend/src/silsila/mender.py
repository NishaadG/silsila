"""The mender: an agent that works out what to do when a chain is in trouble.

It is not given a list to pick from. It starts with the facts of the break and decides its own
next steps: search for ways to carry on, search again for a shorter chain or around somebody,
look at what a person did before, see how earlier repairs in this neighbourhood turned out,
check how cold tonight is, and ask somebody who went quiet once more.

The agent does no arithmetic. Code estimates what each way is likely to reach, from what people did
before, and the agent weighs that against what the numbers leave out.

Whatever it decides is checked by code that does not trust it:
  - a repair is checked link by link against the book
  - a way that reaches somebody outside is never given up for one that does not
  - waiting longer needs a yes from the Cedar rules
  - if it fails, dawdles or never decides, the way with the best estimate is used

It never sees a name, a place or a contact. People are numbers to it.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from textwrap import shorten

from strands import Agent, tool
from strands.tools.executors import SequentialToolExecutor
from strands.types.agent import Limits

from .book import Book, Member, Message
from .desk import mend_chain
from .domain import Priority
from .models import Brain, Step, thinkers
from .rules import NotAllowed
from .run import Break, Repair, RuleBroken, Trouble, snap

log = logging.getLogger(__name__)
TURNS = 7
PATIENCE = 14  # seconds. Someone is waiting for the answer
WARMTH = {Priority.OUTSIDE: "outside in the cold", Priority.VULNERABLE: "a child or older person", Priority.STANDARD: "an adult"}
WHAT = {
    Trouble.DECLINED: "said they cannot take part",
    Trouble.NO_REPLY: "has not answered for a long time",
    Trouble.DID_NOT_FIT: "says it does not fit",
    Trouble.BAD_ITEM: "says the item is not usable",
    Trouble.KEPT_IT: "will not pass theirs on",
}

PROMPT = """You keep chains of warm clothes going. One person's old jacket goes to the next, whose \
old one goes to the next, and the last person often has nothing. This chain is in trouble, and you \
decide what happens now. You choose your own steps and there is no fixed order.

The search tells you what each way is likely to reach. Code worked that out from what people did \
before, assuming nobody else steps in. Trust its numbers and do no sums of your own. Weigh two things:
- how many people are likely to get something warm. A longer way through steady people is worth \
taking, because the whole point is to reach more people.
- the chance for somebody outside in the cold, who matters most. Give up a little of that chance for \
more people, but not a lot: around fifteen points is a lot on a dangerously cold night, around \
twenty-five on an ordinary one.
The numbers do not know how earlier repairs in this neighbourhood turned out, or how cold tonight is. \
If long repairs kept breaking here, lean towards a short one. If they usually held, lean towards more people.

Find out what you need and no more. Two or three rounds are enough, and you can use several tools in \
one round. Start with the search. If a way looks shaky, find out who makes it shaky and search without them.
{waiting}
Then decide once. Give the reason in one plain sentence of at most 20 words that the people in the \
chain could read: no names, no numbers for people, no blame."""
MAY_WAIT = """
The person has only gone quiet, so you could also ask them once more. Compare the estimate for that \
with the best way round. Ask again only if it is clearly better, because it costs the others time.
"""


@dataclass(frozen=True)
class Decision:
    """Carry on with a repair, or wait. Neither means the chain ends where it broke."""

    repair: Repair | None
    why: str
    waiting: tuple[Message, ...] | None = None


class Mender:
    """One piece of trouble at a time. `steps` is everything it did, for the live screen."""

    def __init__(self, book: Book, models: list[Brain], now: datetime):
        self.book, self.models, self.now = book, models, now
        self.steps: list[Step] = []
        self._numbers: dict[str, int] = {}

    # What the rest of the code calls

    def choose(self, broken: Break, options: list[Repair]) -> tuple[Repair, str]:
        """Somebody said no, or something did not fit. Waiting cannot help, so find a repair."""
        decision = self.decide(broken, options)
        return decision.repair, decision.why

    def decide(self, broken: Break, options: list[Repair], quiet: str | None = None) -> Decision:
        """`quiet` is somebody who has not answered and could be asked once more."""
        if quiet and not options:
            return self._ask_once_more(quiet) or Decision(None, "")
        nothing_to_weigh = len(options) == 1 and len(options[0].links) == 1 and not quiet
        until = time.monotonic() + PATIENCE
        options = sorted(options, key=lambda r: -self._worth(r, broken))
        for brain in [] if nothing_to_weigh else self.models:
            if time.monotonic() > until:
                break
            if decision := self._investigate(brain, broken, options, quiet, until):
                return decision
        self.steps.append(Step("choose_repair", f"{self._who(options[0])}: took the best estimate"))
        return Decision(options[0], "It is the way most likely to keep the most people warm, coldest first.")

    def _ask_once_more(self, quiet: str) -> Decision | None:
        """There is no other way to carry on, so there is nothing to lose by asking again."""
        why = "There is no other way to carry on yet."
        try:
            messages = self.book.ask_again(quiet, 30, self.now, why)
        except (NotAllowed, RuleBroken):
            return None
        self.steps.append(Step("ask_again", f"gave <{quiet}> 30 more minutes"))
        return Decision(None, why, tuple(messages))

    # What the agent sees

    def _number(self, pid: str) -> int:
        return self._numbers.setdefault(pid, len(self._numbers) + 1)

    def _who(self, repair: Repair) -> str:
        return ", ".join(f"<{link.receiver}>" for link in repair.links)

    def situation(self, broken: Break, trouble: str, about: str, quiet: bool = False) -> str:
        members = self.book.members
        item = f"a {broken.item.kind} {broken.item.size or ''}".strip() if broken.item else "nothing"
        waiting = [pid for pid in broken.lost if pid != about]
        promised = {pid for _, pid in broken.promised}
        lines = [
            f"Person {self._number(about)} ({WARMTH[members[about].person.priority]}) {trouble}.",
            f"The chain is fine as far as person {self._number(broken.holder)}, who has {item} to pass on.",
        ]
        for pid in waiting:
            yes = "said yes" if pid in promised else "has not answered yet"
            lines.append(f"Waiting behind them: person {self._number(pid)}, {WARMTH[members[pid].person.priority]}, {yes}.")
        if quiet:
            lines.append(f"If you ask them once more and wait: {self._if_we_wait(broken, about)}.")
        return "\n".join(lines)

    def _likely(self, pids: list[str], promised: set[str], silent: str | None = None) -> tuple[float, float | None]:
        """People likely to get something if nobody else steps in, and the chance for the one outside."""
        chance, people, outside = 1.0, 0.0, None
        for pid in pids:
            member = self.book.members[pid]
            chance *= odds(member, pid in promised, pid == silent)
            people += chance
            if member.person.priority == Priority.OUTSIDE:
                outside = chance
        return people, outside

    def _if_we_wait(self, broken: Break, quiet: str) -> str:
        """The old chain, if the person who went quiet answers after all."""
        everybody = [quiet, *(pid for pid in broken.lost if pid != quiet)]
        return self._estimate(*self._likely(everybody, {p for _, p in broken.promised}, silent=quiet))

    def _worth(self, repair: Repair, broken: Break) -> float:
        people, outside = self._likely([x.receiver for x in repair.links], {p for _, p in broken.promised})
        return people + (3 if self.book.cold_night else 1.5) * (outside or 0)

    @staticmethod
    def _estimate(people: float, outside: float | None) -> str:
        end = f", {outside:.0%} chance for the person outside" if outside is not None else ", reaches nobody outside"
        return f"likely to warm {people:.1f} people{end}"

    def _describe(self, n: int, repair: Repair, broken: Break) -> str:
        stops, promised = [], {p for _, p in broken.promised}
        for link in repair.links:
            member = self.book.members[link.receiver]
            yes = ", already said yes" if link.receiver in promised else ""
            stops.append(f"person {self._number(link.receiver)} ({WARMTH[member.person.priority]}, {link.km:.1f} km{yes})")
        more = len(repair.links)
        likely = self._estimate(*self._likely([x.receiver for x in repair.links], promised))
        return f"Way {n}, {more} more {'person' if more == 1 else 'people'}, {likely}: " + " then ".join(stops)

    def _investigate(
        self, brain: Brain, broken: Break, options: list[Repair], quiet: str | None, until: float
    ) -> Decision | None:
        book, members = self.book, self.book.members
        found: list[Repair] = []
        decided: list[Decision] = []
        looked_back: list[bool] = []
        waiting = self._if_we_wait(broken, quiet) if quiet else ""
        person_of = lambda n: next((pid for pid, number in self._numbers.items() if number == n), None)  # noqa: E731
        reach_outside = max((r.score[0] for r in options), default=0)

        def note(name: str, result: str, ok: bool = True) -> None:
            self.steps.append(Step(name, result, ok))

        def late() -> str | None:
            return "There is no time to look further. Decide now." if time.monotonic() > until - 4 and found else None

        @tool
        def find_ways(longest: int = 5, without: list[int] = []) -> str:  # noqa: B006 - the schema needs a plain default
            """Search for ways to carry on from the person holding the item. Use it again with other limits to compare.

            Args:
                longest: The most people to include, 1 to 5. Lower gives shorter, steadier chains.
                without: Numbers of people to leave out of this search.
            """
            if told := late():
                return told
            skip = [pid for n in without if (pid := person_of(n))]
            ways = book.ways(broken, min(max(longest, 1), 5), skip)
            limits = [f"at most {longest} more {'person' if longest == 1 else 'people'}"] if longest < 5 else []
            limits += [f"without {' or '.join(f'<{p}>' for p in skip)}"] if skip else []
            best = max((len(w.links) for w in ways), default=0)
            note("find_ways", f"{', '.join(limits) or 'any length'}: {len(ways)} found, up to {best} more people")
            lines = []
            for way in ways:
                if way not in found:
                    found.append(way)
                lines.append(self._describe(found.index(way) + 1, way, broken))
            if quiet:
                lines.append(f"Or ask person {self._number(quiet)} once more and wait: {waiting}.")
            if lessons(book) and not looked_back:
                lines.append("These numbers do not count how earlier repairs here turned out. past_repairs tells you.")
            return "\n".join(lines) or "Nothing with those limits."

        @tool
        def check_person(person: int) -> str:
            """What somebody did in earlier chains.

            Args:
                person: Their number.
            """
            pid = person_of(person)
            if pid is None:
                return "There is nobody with that number. Search for ways first."
            member = members[pid]
            if member.person.priority == Priority.OUTSIDE:
                return "They are outside and somebody else answers for them. They always come first."
            done = member.person.completed
            did = [f"{done} handover{'' if done == 1 else 's'} done"]
            did += [f"pulled out {_times(member.dropped)} after saying yes"] if member.dropped else []
            did += [f"went quiet {_times(member.quiet)}"] if member.quiet else []
            if len(did) == 1:
                did.append("never let anybody down" if done else "new here")
            note("check_person", f"<{pid}>: {', '.join(did)}")
            return ", ".join(did) + "."

        @tool
        def past_repairs() -> str:
            """How earlier decisions in this neighbourhood turned out: repairs of different lengths, and waiting."""
            looked_back.append(True)
            lines = lessons(book)
            note("past_repairs", "; ".join(lines) or "nothing to learn from yet")
            return ". ".join(lines) or "This is the first time here. There is nothing to learn from yet."

        @tool
        def check_tonight() -> str:
            """How cold tonight gets, and how late it is."""
            cold = f"lowest {book.lowest:.0f} °C" if book.lowest is not None else "no forecast yet"
            cold += ", dangerously cold" if book.cold_night else ", not dangerous"
            note("check_tonight", cold)
            return f"It is {self.now:%H:%M}. Tonight: {cold}."

        @tool
        def ask_again(minutes: int, reason: str) -> str:
            """Ask the person who went quiet once more, and let the others wait. This decides.

            Args:
                minutes: How long to wait, 10 to 60.
                reason: One plain sentence of at most 20 words, with no names.
            """
            if decided:
                return "Already decided."
            try:
                messages = book.ask_again(quiet, minutes, self.now, _plain(reason))
            except NotAllowed as no:
                why = "they were already asked twice" if no.ruling.context["askedTwice"] else (
                    "somebody is outside on a dangerously cold night")  # fmt: skip
                note("ask_again", f"not allowed: {why}", ok=False)
                return f"The rules do not allow waiting: {why}. Choose a way to carry on."
            except RuleBroken as problem:
                note("ask_again", str(problem), ok=False)
                return f"Not possible: {problem}."
            note("ask_again", f"gave <{quiet}> {min(max(minutes, 10), 60)} more minutes")
            decided.append(Decision(None, _plain(reason), tuple(messages)))
            agent.cancel(after_current_tools=True)
            return "Decided."

        @tool
        def choose_repair(way: int, reason: str) -> str:
            """Carry on with one of the ways you found. This decides.

            Args:
                way: The number of the way.
                reason: One plain sentence of at most 20 words, with no names.
            """
            if decided:
                return "Already decided."
            if not 1 <= way <= len(found):
                return f"You have found {len(found)} ways so far." if found else "Search for ways first."
            repair = found[way - 1]
            if repair.score[0] < reach_outside:
                note("choose_repair", "not allowed: it would leave out somebody outside who can be reached", ok=False)
                return "Not allowed: another way reaches somebody outside and this one does not."
            decided.append(Decision(repair, _plain(reason)))
            note("choose_repair", self._who(repair))
            agent.cancel(after_current_tools=True)
            return "Decided."

        about = quiet or next(iter(broken.lost), broken.holder)
        trouble = WHAT[Trouble.NO_REPLY] if quiet else self._trouble_of(broken)
        tools = [find_ways, check_person, past_repairs, check_tonight, choose_repair, *([ask_again] if quiet else [])]
        before, stop = len(self.steps), threading.Timer(0, lambda: None)
        try:
            agent = Agent(
                model=brain.make(), tools=tools, system_prompt=PROMPT.format(waiting=MAY_WAIT if quiet else ""),
                callback_handler=None, retry_strategy=None, tool_executor=SequentialToolExecutor(),
            )  # fmt: skip
            stop = threading.Timer(until - time.monotonic(), agent.cancel)
            stop.daemon = True
            stop.start()
            agent(self.situation(broken, trouble, about, bool(quiet)), limits=Limits(turns=TURNS))
        except Exception as problem:
            log.warning("%s failed while mending: %s", brain.name, type(problem).__name__)
        finally:
            stop.cancel()
        if not decided:
            self.steps = self.steps[:before]  # the next model starts again
        return decided[0] if decided else None

    def _trouble_of(self, broken: Break) -> str:
        last = next((e for e in reversed(self.book.events) if e.run == broken.run.id and e.kind == "snapped"), None)
        return WHAT.get(last.note if last else "", "dropped out")


def odds(member: Member, said_yes: bool, silent: bool = False) -> float:
    """How likely somebody is to come through. Everybody starts at three in four, and it moves with what
    they do. These weights are a starting guess and have not been fitted to real chains."""
    if member.contact:  # whoever saw them outside is going back there anyway
        return 0.9
    good, bad = 3 + member.person.completed, 1 + 1.5 * member.dropped + member.quiet + silent
    chance = good / (good + bad)
    return 1 - (1 - chance) * 0.4 if said_yes else chance


def lessons(book: Book) -> list[str]:
    """How it went before, in numbers small enough to read."""
    known = [p for p in book.past if p.ended]
    out = []
    for name, fits in (
        ("Repairs that added 1 or 2 people", lambda p: p.what == "repair" and p.more <= 2),
        ("Repairs that added 3 or more", lambda p: p.what == "repair" and p.more > 2),
    ):
        if group := [p for p in known if fits(p)]:
            out.append(f"{name}: {sum(p.ended == 'finished' for p in group)} of {len(group)} reached the end")
    if waits := [p for p in known if p.what == "wait"]:
        out.append(f"Asking again: {sum(p.ended == 'answered' for p in waits)} of {len(waits)} answered")
    return out


def _times(n: int) -> str:
    return {1: "once", 2: "twice"}.get(n, f"{n} times")


def _plain(reason: str) -> str:
    """The agent only knows people by number, and those mean nothing to anybody else."""
    reason = re.sub(r"\b(?:[Pp]ersons?|[Pp]eople) \d+(?:(?:, | and )\d+)*(?! more)\b", "someone", reason)
    reason = re.sub(r"\b[Ww]ay \d+\b", "this way", reason).strip()
    reason = reason[:1].upper() + reason[1:]
    return shorten(reason, 160, placeholder="…")


def pass_time(book: Book, now: datetime, models: list[Brain] | None = None) -> tuple[list[Message], list[Step]]:
    """Reminders, then a decision about anyone who has not answered in time: ask again, or go around them."""
    mender = Mender(book, thinkers() if models is None else models, now)
    messages, silent = book.tick(now)
    for person_id in silent:
        run = book.run_of(person_id)
        if run is None or run.id in book.open_breaks or not book._open_for(run, person_id):
            continue
        trouble = Trouble.NO_REPLY if person_id in run.waiting else Trouble.KEPT_IT
        broken = snap(run, person_id, trouble)  # what it would mean. Nothing has changed yet
        decision = mender.decide(broken, book.ways(broken), quiet=person_id)
        if decision.waiting is not None:
            messages += decision.waiting
            continue
        book.trouble(person_id, trouble, now, quiet=True)
        messages += mend_chain(book, run.id, now, lambda *_, d=decision: (d.repair, d.why))
    return messages, mender.steps

