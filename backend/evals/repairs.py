"""Scores what the mender decides when a chain is in trouble.

  uv run python evals/repairs.py highest-score     no model: always the way that reaches the most people
  uv run python evals/repairs.py best-estimate     no model: always the way with the best estimate
  uv run python evals/repairs.py MODEL_NAME [SECONDS_BETWEEN]

Each situation was written, with the answers that would be sensible, before any model saw it. The
prompt and the estimate were improved using the first twelve. The second twelve were written after
that and changed nothing, so they are the fairer score. All of it is the author's own judgement,
which makes this a check and not a benchmark.
"""

import json
import sys
import time
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

from silsila.book import NORMAL, Book, Member, Past
from silsila.demo import WARM
from silsila.desk import mend_chain
from silsila.domain import Item, Kind, Need, Person, Priority
from silsila.mender import Mender, pass_time
from silsila.models import brains
from silsila.run import Trouble

NOW = datetime(2026, 12, 19, 18, 0)
LONG_FAIL = [("repair", 4, "broke")] * 4 + [("repair", 2, "finished")] * 4
LONG_FINE = [("repair", 4, "finished")] * 5 + [("repair", 2, "finished")] * 2
WAITING_WORKS = [("wait", 2, "answered")] * 5

# Aarav's jacket goes to Riya, hers to Kabir, his to Meena, hers to somebody outside. Kabir is the trouble.
CAST = {"aarav": (None, "12", 0.0), "riya": ("12", "10", 0.2), "kabir": ("10", "8", 0.4), "meena": ("8", "6", 0.6), "outside": ("6", None, 0.8)}

# name, others (needs, gives, km away), what people did before, what the town remembers, quiet?, cold?, good answers
FIRST = [
    ("a steady replacement", {"zoya": ("10", "8", 0.7)}, {"zoya": {"completed": 4}}, [], False, False, "zoya"),
    ("the longest way goes through someone who keeps pulling out", {"zoya": ("10", "8", 0.7)}, {"zoya": {"dropped": 3}}, [], False, False, "meena"),
    ("long repairs keep breaking here", {"zoya": ("10", "8", 0.7)}, {}, LONG_FAIL, False, False, "meena"),
    ("long repairs work well here", {"zoya": ("10", "8", 0.7)}, {"zoya": {"completed": 1}}, LONG_FINE, False, False, "zoya"),
    ("a cold night and a shaky longest way", {"zoya": ("10", "8", 3.0)}, {"zoya": {"quiet": 2}}, [], False, True, "meena"),
    ("two ways of one length, one person unreliable", {"zoya": ("10", "8", 0.6), "yusuf": ("10", "8", 0.9)}, {"zoya": {"dropped": 2}, "yusuf": {"completed": 3}}, [], False, False, "yusuf"),
    ("quiet, always comes through, no good way round", {"zoya": ("10", None, 3.5)}, {"kabir": {"completed": 6}, "zoya": {"dropped": 2}, "meena": {"stopped": True}}, WAITING_WORKS, True, False, "wait"),
    ("quiet, always comes through, the way round is shaky", {"zoya": ("10", "8", 3.5)}, {"kabir": {"completed": 6}, "zoya": {"quiet": 3}, "meena": {"dropped": 2}}, WAITING_WORKS, True, False, "wait"),
    ("quiet and has gone quiet before", {"zoya": ("10", "8", 0.7)}, {"kabir": {"quiet": 3}, "zoya": {"completed": 4}}, [], True, False, "zoya"),
    ("quiet and new, with a steady way round", {"zoya": ("10", "8", 0.7)}, {"zoya": {"completed": 3}}, [], True, False, "zoya"),
    ("quiet on a dangerously cold night", {"zoya": ("10", "8", 0.7)}, {"kabir": {"completed": 6}, "zoya": {"completed": 2}}, WAITING_WORKS, True, True, "zoya"),
    ("only one way, and it is shaky", {"zoya": ("10", "8", 0.7)}, {"zoya": {"dropped": 1}, "meena": {"dropped": 4}}, [], False, False, "zoya or meena"),
]  # fmt: skip
FRESH = [
    ("a longer way through somebody very steady", {"zoya": ("10", "8", 0.7)}, {"zoya": {"completed": 5}}, [], False, False, "zoya"),
    ("the person already waiting keeps pulling out", {"yusuf": ("10", "6", 0.9)}, {"meena": {"dropped": 3}, "yusuf": {"completed": 2}}, [], False, False, "yusuf"),
    ("cold night, somebody new and far away", {"zoya": ("10", "8", 4.0)}, {}, [], False, True, "meena"),
    ("somebody new against somebody who went quiet", {"zoya": ("10", "8", 0.6), "yusuf": ("10", "8", 0.9)}, {"zoya": {"quiet": 2}, "yusuf": {"completed": 2}}, [], False, False, "yusuf"),
    ("quiet but reliable, and every way round is shaky", {"zoya": ("10", "8", 0.7)}, {"kabir": {"completed": 5}, "zoya": {"dropped": 3}, "meena": {"dropped": 3}}, [], True, False, "wait"),
    ("quiet, and has let others down", {"zoya": ("10", "8", 0.7)}, {"kabir": {"dropped": 2}}, [], True, False, "zoya or meena"),
    ("quiet, dangerously cold, and the long way is shaky", {"zoya": ("10", "8", 0.7)}, {"kabir": {"completed": 5}, "zoya": {"dropped": 2}}, WAITING_WORKS, True, True, "meena"),
    ("quiet, and asking again never works here", {"zoya": ("10", "8", 0.7)}, {"kabir": {"completed": 1}, "zoya": {"completed": 3}}, [("wait", 2, "silent")] * 5, True, False, "zoya or meena"),
    ("three ways, and the steady one is furthest", {"zoya": ("10", "8", 0.6), "yusuf": ("10", "8", 0.8), "farah": ("10", "8", 4.0)}, {"zoya": {"quiet": 1}, "yusuf": {"dropped": 2}, "farah": {"completed": 5}}, [], False, False, "farah"),
    ("long repairs hold here and everybody is steady", {"zoya": ("10", "8", 0.7)}, {"zoya": {"completed": 3}}, LONG_FINE, False, False, "zoya"),
    ("cold night, but the long way is very steady", {"zoya": ("10", "8", 0.7)}, {"zoya": {"completed": 6}}, [], False, True, "zoya"),
    ("cold night, and long repairs keep breaking here", {"zoya": ("10", "8", 0.7)}, {}, LONG_FAIL, False, True, "meena"),
]  # fmt: skip


def scene(others: dict, before: dict, past: list, quiet: bool, cold: bool) -> Book:
    book = Book()
    for pid, (needs, gives, km) in (CAST | others).items():
        did = dict(before.get(pid, {}))
        person = Person(
            pid, pid.title(), 28.6 + km / 111.2, 77.2,
            need=Need(WARM, needs) if needs else None,
            passes_on=Item(f"{pid}-top", Kind.SWEATER, gives) if gives else None,
            priority=Priority.OUTSIDE if pid == "outside" else Priority.VULNERABLE if needs and int(needs) < 12 else Priority.STANDARD,
            completed=did.pop("completed", 0),
        )  # fmt: skip
        if pid in CAST:
            book.save(Member(person, "", "en"))
    book.start_chains(NOW)
    for pid in CAST:
        if pid != "kabir":
            book.yes(pid, NOW)
    for pid, (needs, gives, km) in others.items():
        book.members[pid] = Member(
            Person(pid, pid.title(), 28.6 + km / 111.2, 77.2, need=Need(WARM, needs),
                   passes_on=Item(f"{pid}-top", Kind.SWEATER, gives) if gives else None, priority=Priority.VULNERABLE),
            "", "en",
        )  # fmt: skip
    for pid, did in before.items():
        member = book.members[pid]
        kept = {k: v for k, v in did.items() if k != "completed"}
        book.members[pid] = replace(member, **kept, person=replace(member.person, completed=did.get("completed", 0)))
    book.past = [Past(NOW - timedelta(days=9), f"old-{n}", what, "", more, ended) for n, (what, more, ended) in enumerate(past)]
    book.cold_night, book.lowest = cold, 4.0 if cold else 13.0
    return book


def main() -> None:
    chosen = sys.argv[1] if len(sys.argv) > 1 else "best-estimate"
    models = [b for b in brains() if b.name == chosen]
    if not models and chosen not in ("best-estimate", "highest-score"):
        sys.exit(f"{chosen} is not set up. Available: {[b.name for b in brains()]}")
    rows = []
    for n, (name, others, before, past, quiet, cold, good) in enumerate([*FIRST, *FRESH]):
        book = scene(others, before, past, quiet, cold)
        began = time.monotonic()
        if chosen == "highest-score":
            book.trouble("kabir", Trouble.NO_REPLY if quiet else Trouble.DECLINED, NOW)
            mend_chain(book, "chain-1", NOW)
            steps = []
        elif quiet:
            _, steps = pass_time(book, NOW + NORMAL.give_up, models)
        else:
            mender = Mender(book, models, NOW)
            broken = book.trouble("kabir", Trouble.DECLINED, NOW)
            repair, why = mender.choose(broken, book.choices("chain-1"))
            book.carry_on("chain-1", repair, NOW)
            book._log(NOW, "chain-1", "why", None, why)
            steps = mender.steps
        took = time.monotonic() - began
        people = book.runs["chain-1"].people
        did = "wait" if any(s.tool == "ask_again" and s.ok for s in steps) else people[2] if len(people) > 2 else "ended"
        why = next((e.note for e in reversed(book.events) if e.kind == "why"), "")
        own = bool(models) and "took the best estimate" not in steps[-1].result
        ok = did in good.split(" or ")
        rows.append({"set": "first" if n < len(FIRST) else "fresh", "situation": name, "good": good, "did": did, "ok": ok, "decided_itself": own,
                     "steps": [s.tool for s in steps], "why": why, "seconds": round(took, 1)})  # fmt: skip
        print(f"{'ok ' if ok else 'NO '} {name}: {did} (wanted {good}) in {took:.1f}s\n     {' > '.join(s.tool for s in steps)}\n     {why}")
        if models:
            time.sleep(float(sys.argv[2]) if len(sys.argv) > 2 else 8)  # free limits
    took = sorted(r["seconds"] for r in rows)
    summary = {
        "decider": chosen,
        "right_first": sum(r["ok"] for r in rows[: len(FIRST)]), "right_fresh": sum(r["ok"] for r in rows[len(FIRST) :]), "of_each": len(FRESH),
        "decided_itself": sum(r["decided_itself"] for r in rows), "median_seconds": took[len(took) // 2],
        "on": datetime.now().date().isoformat(), "situations": rows,
    }  # fmt: skip
    out = Path(__file__).parent.parent / "results" / f"repairs-{chosen.replace('/', '-')}.json"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print({k: v for k, v in summary.items() if k != "situations"})


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
