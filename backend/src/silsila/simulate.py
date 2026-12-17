"""Compares chains with ordinary one-to-one giving, on made-up neighbourhoods.

    uv run python -m silsila.simulate

Everything here is simulated. The people, sizes and dropouts are random, and the numbers
say how the method behaves, not how many people have been helped.
"""

from __future__ import annotations

import json
import random
from collections.abc import Iterable
from dataclasses import replace
from pathlib import Path
from statistics import mean

from .domain import SIZES, Chain, Item, Kind, Need, Person, Priority
from .finder import Finder
from .run import Trouble, mend, repairs, snap, start

CENTRE = (18.5204, 73.8567)
SPREAD = 0.02  # degrees, about 2 km each way
TOPS = frozenset({Kind.SWEATER, Kind.JACKET})


def neighbourhood(seed: int, size: int) -> list[Person]:
    """15% have something spare, 15% are outside with nothing, the rest have outgrown theirs."""
    rng = random.Random(seed)
    people = []
    for n in range(size):
        step = rng.randrange(1, len(SIZES))
        place = {"lat": CENTRE[0] + rng.uniform(-SPREAD, SPREAD), "lon": CENTRE[1] + rng.uniform(-SPREAD, SPREAD)}
        roll, pid = rng.random(), f"p{n:03}"
        spare = Item(f"{pid}-item", Kind.SWEATER, SIZES[step])
        if roll < 0.15:
            people.append(Person(pid, pid, **place, passes_on=spare))
        elif roll < 0.30:
            people.append(Person(pid, pid, **place, need=Need(TOPS, SIZES[step]), priority=Priority.OUTSIDE))
        else:
            outgrown = Item(f"{pid}-item", Kind.SWEATER, SIZES[step - rng.randrange(0, 2)])
            priority = Priority.VULNERABLE if step < 5 else Priority.STANDARD
            people.append(Person(pid, pid, **place, need=Need(TOPS, SIZES[step]), passes_on=outgrown, priority=priority))
    return people


def play(
    people: Iterable[Person],
    dropout: float,
    seed: int,
    max_people: int,
    repair: bool,
    plan: list[Chain] | None = None,
) -> dict[str, int]:
    """Runs every chain to its end. Each receiver drops out with probability `dropout`."""
    by_id = {p.id: p for p in people}
    unreliable = {pid for pid in by_id if random.Random(f"{seed}-{pid}").random() < dropout}
    if plan is None:
        plan = Finder(by_id.values(), max_people=max_people).plan()
    runs = [start(str(i), chain) for i, chain in enumerate(plan)]
    warmed: set[str] = set()
    gone: set[str] = set()
    for index in range(len(runs)):
        while (link := runs[index].current) is not None:
            if link.receiver not in unreliable:
                warmed.add(link.receiver)
                runs[index] = _hand_over(runs[index])
                continue
            broken = snap(runs[index], link.receiver, Trouble.NO_REPLY)
            gone.add(link.receiver)
            others = {p for j, r in enumerate(runs) if j != index for p in r.people}
            options = repairs(broken, by_id.values(), warmed | gone | others, 1, max_people) if repair else []
            runs[index] = mend(broken, options[0] if options else None)
    return {
        "warmer": len(warmed),
        "outside": sum(by_id[p].priority == Priority.OUTSIDE for p in warmed),
    }


def _hand_over(run):
    return replace(run, done=run.done + 1)


METHODS = {
    "one_to_one": {"max_people": 2, "repair": True},
    "chains_without_repair": {"max_people": 6, "repair": False},
    "chains": {"max_people": 6, "repair": True},
}


def compare(size: int = 200, neighbourhoods: int = 20, dropouts: tuple[float, ...] = (0.0, 0.1, 0.2, 0.3)) -> dict:
    rows = []
    groups = [neighbourhood(seed, size) for seed in range(neighbourhoods)]
    plans = {
        length: [Finder(group, max_people=length).plan() for group in groups]
        for length in {how["max_people"] for how in METHODS.values()}
    }
    for dropout in dropouts:
        row: dict = {"dropout": dropout}
        for name, how in METHODS.items():
            played = [
                play(group, dropout, seed, **how, plan=plans[how["max_people"]][seed])
                for seed, group in enumerate(groups)
            ]
            row[name] = {key: round(mean(p[key] for p in played), 1) for key in ("warmer", "outside")}
        rows.append(row)
    return {
        "simulated": True,
        "people": size,
        "neighbourhoods": neighbourhoods,
        "spare_items": round(mean(sum(p.can_start for p in g) for g in groups), 1),
        "people_outside": round(mean(sum(p.priority == Priority.OUTSIDE for p in g) for g in groups), 1),
        "rows": rows,
    }


if __name__ == "__main__":
    result = compare()
    out = Path("results/simulation.json")
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
