import random

from silsila.domain import SIZES, Item, Kind, Need, Person, Priority

PUNE = (18.5204, 73.8567)
TOPS = frozenset({Kind.SWEATER, Kind.JACKET})


def top(id, size, kind=Kind.SWEATER):
    return Item(id, kind, size)


def person(id, *, needs=None, gives=None, at=(0.0, 0.0), **extra):
    """`needs` and `gives` are sizes. `at` is an offset in degrees (0.01 is about 1 km)."""
    return Person(
        id=id,
        name=id.title(),
        lat=PUNE[0] + at[0],
        lon=PUNE[1] + at[1],
        need=Need(TOPS, needs) if needs else None,
        passes_on=top(f"{id}-top", gives) if gives else None,
        **extra,
    )


def story():
    return [
        person("aarav", gives="12"),
        person("riya", needs="12", gives="10"),
        person("kabir", needs="10", gives="8"),
        person("meena", needs="8", gives="6"),
        person("guddi", needs="6", priority=Priority.OUTSIDE),
    ]


def neighbourhood(seed, size, spread=0.02):
    rng = random.Random(seed)
    people = []
    for n in range(size):
        at = (rng.uniform(-spread, spread), rng.uniform(-spread, spread))
        roll, step = rng.random(), rng.randrange(1, len(SIZES))
        if roll < 0.15:
            people.append(person(f"p{n:03}", gives=SIZES[step], at=at))
        elif roll < 0.3:
            people.append(person(f"p{n:03}", needs=SIZES[step], at=at, priority=Priority.OUTSIDE))
        else:
            people.append(
                person(
                    f"p{n:03}", needs=SIZES[step], gives=SIZES[step - rng.randrange(0, 2)], at=at,
                    priority=Priority.VULNERABLE if step < 5 else Priority.STANDARD,
                )
            )
    return people
