"""What the screens show. Built from the saved town, with nothing the public should not see."""

from __future__ import annotations

import re

from . import demo
from .demo import YOU
from .domain import Link, Priority
from .town import Town

RULES = {
    "ShareLocation": "Share where somebody is",
    "CompleteHandover": "Mark a handover as done",
    "ProposeHandover": "Suggest a handover",
    "SendMessage": "Send a message",
    "WaitLonger": "Let the others wait longer",
}
EVENTS = {
    "started": "A chain of {n} people was found",
    "said_yes": "{who} said yes",
    "meeting_suggested": "{who} suggested where to meet",
    "meeting_agreed": "{who} agreed to meet",
    "handed_over": "{who} has something warm",
    "snapped": "The chain broke at {who}",
    "repaired": "A new way through {who}",
    "why": "{note}",
    "waited": "{who} was asked once more",
    "shortened": "The chain ends with {who}",
    "ended_early": "The chain ends with {who}",
    "finished": "The chain is complete",
    "left": "Someone left. Their details were deleted",
}


def _name(town: Town, pid: str | None) -> str:
    return town.book.members[pid].person.name if pid in town.book.members else "Someone"


def _named(town: Town, text: str) -> str:
    """Notes keep IDs, so a name is gone from them as soon as its owner leaves."""
    return re.sub(r"<([\w-]+)>", lambda m: _name(town, m[1]), text)


def link_state(town: Town, run, index: int) -> str:
    if index < run.done:
        return "done"
    if index == run.done and run.agreed(index):
        meeting = town.book.meetings.get((run.id, run.links[index].receiver))
        return "meeting" if meeting and meeting.agreed else "agreed"
    return "agreed" if run.agreed(index) else "asked"


def _link(town: Town, run, index: int, link: Link) -> dict:
    return {
        "from": link.giver,
        "to": link.receiver,
        "kind": link.item.kind,
        "size": link.item.size,
        "km": round(link.km, 1),
        "state": link_state(town, run, index),
        "yes": sorted(pid for i, pid in run.said_yes if i == index),
    }


def replies(town: Town) -> list[str]:
    """Things the visitor might want to say now. They can always type something else."""
    me, book, meet = town.book.members[YOU], town.book, demo.city_of(town).meet
    if me.stopped:
        return []
    if me.person.need is None and me.person.passes_on is None and not me.warmed:
        return [
            "Beti ka sweater chhota ho gaya, ab 12 saal ki hai",
            "My daughter has outgrown her sweater, she is 12 now",
            "बेटी का स्वेटर छोटा हो गया, अब 12 साल की है",
        ]
    run = book.run_of(YOU)
    if run is None:
        waiting_for_size = YOU in book.unfinished or (me.person.need and not me.person.passes_on and not me.warmed)
        return ["Purana wala 10 size ka hai", "The old one is size 10"] if waiting_for_size else []
    if book._open_for(run, YOU):
        return ["Haan, theek hai", "Nahi, abhi nahi"]
    link = run.current
    if link is None or YOU not in (link.giver, link.receiver) or not run.agreed(run.done):
        return ["Kahan tak pahuncha?"]
    meeting = book.meetings.get((run.id, link.receiver))
    if meeting is None:
        return [f"Aaj 9 baje, {meet[YOU]}", f"Kal 8 baje, {meet['dev']}", "De diya, done kar do"] if link.giver == YOU else ["Kahan tak pahuncha?"]
    if not meeting.agreed and meeting.by != YOU:
        return ["Haan, theek hai", f"Aaj 9 baje, {meet[YOU]}"]
    if link.receiver == YOU:
        return ["Mil gaya!", "Fit nahi aa raha, 14 saal ka chahiye", "Phata hua hai"]
    return ["Kahan tak pahuncha?"]


def demo_view(town: Town) -> dict:
    book = town.book
    people = []
    for pid, member in book.members.items():
        p = member.person
        people.append(
            {
                "id": pid,
                "name": p.name,
                "area": member.area,
                "lat": p.lat,
                "lon": p.lon,
                "outside": p.priority == Priority.OUTSIDE,
                "child": p.priority == Priority.VULNERABLE,
                "through": member.contact,
                "needs": p.need.size if p.need else None,
                "gives": {"kind": p.passes_on.kind, "size": p.passes_on.size} if p.passes_on else None,
                "warm": member.warmed,
                "stopped": member.stopped,
            }
        )
    events = [
        {
            "kind": e.kind,
            "who": e.who,
            "at": e.at.isoformat(),
            "text": EVENTS[e.kind].format(
                who=_name(town, e.who), note=e.note, n=len(book.runs[e.run].people) if e.run else 0
            ),
        }
        for e in book.events[-40:]
        if e.kind in EVENTS
    ]
    return {
        "id": town.id.removeprefix("try-"),
        "city": town.id.split("-")[1],
        "cities": {key: city.name for key, city in demo.CITIES.items()},
        "now": town.now.isoformat(),
        "cold": book.cold_night,
        "you": YOU,
        "people": people,
        "chains": [
            {
                "id": run.id,
                "people": run.people,
                "done": run.done,
                "finished": run.finished,
                "links": [_link(town, run, i, link) for i, link in enumerate(run.links)],
            }
            for run in book.runs.values()
        ],
        "chats": {
            pid: [{"who": x.who, "text": x.text, "at": x.at.isoformat(), "by": x.by} for x in lines]
            for pid, lines in town.chats.items()
        },
        "steps": [{"at": n.at.isoformat(), "tool": n.tool, "result": _named(town, n.result), "ok": n.ok, "by": n.by} for n in town.notes[-30:]],
        "events": events,
        "rulings": [
            {
                "action": RULES[r.action],
                "allowed": r.allowed,
                "by": "agent" if r.who.startswith("Agent") else "person",
                "because": r.context,
            }
            for r in book.rulings[-40:]
        ],
        "replies": replies(town),
        "can_drop": demo.can_drop(town),
        "busy": demo.waiting_for_neighbours(town),
        "turns_left": demo.TURN_LIMIT - town.turns,
    }  # fmt: skip
