import random
from collections import Counter
from dataclasses import replace

import pytest
from factory import TOPS, neighbourhood, person, story

from silsila.domain import SIZES, Need
from silsila.finder import Finder
from silsila.run import Repair, RuleBroken, Trouble, confirm, mend, repairs, say_yes, snap, start


def live(people):
    return start("c1", Finder(people).plan()[0])


def hand_over(run):
    link = run.current
    run = say_yes(say_yes(run, run.done, link.giver), run.done, link.receiver)
    return confirm(run, run.done, link.receiver)


def test_a_chain_runs_to_the_end():
    run = live(story())
    for _ in range(4):
        run = hand_over(run)
    assert run.finished and run.waiting == ()


def test_you_cannot_skip_ahead():
    run = live(story())
    run = say_yes(say_yes(run, 1, "riya"), 1, "kabir")
    with pytest.raises(RuleBroken, match="before this one"):
        confirm(run, 1, "kabir")


def test_a_handover_needs_a_yes_from_both():
    run = say_yes(live(story()), 0, "aarav")
    with pytest.raises(RuleBroken, match="both people"):
        confirm(run, 0, "riya")


def test_the_giver_cannot_confirm_for_the_receiver():
    run = live(story())
    run = say_yes(say_yes(run, 0, "aarav"), 0, "riya")
    with pytest.raises(RuleBroken, match="receiving"):
        confirm(run, 0, "aarav")


def test_strangers_cannot_agree_to_a_handover():
    with pytest.raises(RuleBroken):
        say_yes(live(story()), 0, "guddi")


def test_the_story_kabir_stops_replying_and_the_chain_finds_another_way():
    people = [*story(), person("zoya", needs="10", gives="8", at=(0.005, 0))]
    run = hand_over(live(people))
    broken = snap(run, "kabir", Trouble.NO_REPLY)
    assert broken.holder == "riya"
    best = repairs(broken, people)[0]
    run = mend(broken, best)
    assert run.people == ("aarav", "riya", "zoya", "meena", "guddi")
    assert best.kept == ("meena", "guddi")
    while not run.finished:
        run = hand_over(run)


def test_a_wrong_size_is_corrected_and_the_person_can_still_get_something():
    people = [
        person("a", gives="10"),
        person("b", needs="10", gives="8"),
        person("c", needs="8"),
        person("d", needs="10"),
    ]
    run = live(people)
    broken = snap(run, "b", Trouble.DID_NOT_FIT)
    fixed = [replace(p, need=Need(TOPS, "14")) if p.id == "b" else p for p in people]
    assert all(r.links[0].receiver != "b" for r in repairs(broken, fixed))


def test_a_torn_item_ends_the_chain_there():
    run = hand_over(live(story()))
    broken = snap(run, "kabir", Trouble.BAD_ITEM)
    assert repairs(broken, story()) == []
    assert mend(broken, None).finished


def test_someone_who_keeps_both_stops_the_chain_but_costs_nobody():
    run = hand_over(live(story()))
    broken = snap(run, "riya", Trouble.KEPT_IT)
    assert broken.lost == ("kabir", "meena", "guddi") and repairs(broken, story()) == []


def test_repairs_leave_out_people_in_other_chains():
    people = [*story(), person("zoya", needs="10", gives="8")]
    broken = snap(hand_over(live(people)), "kabir", Trouble.DECLINED)
    assert all("zoya" not in {x.receiver for x in r.links} for r in repairs(broken, people, busy={"zoya"}))


def test_a_repair_from_somewhere_else_is_refused():
    people = [*story(), person("zoya", needs="10", gives="8")]
    run = hand_over(live(people))
    option = repairs(snap(run, "kabir", Trouble.DECLINED), people)[0]
    other = snap(run, "meena", Trouble.DECLINED)
    with pytest.raises(RuleBroken):
        mend(other, Repair(option.links, option.score, option.kept))


@pytest.mark.parametrize("seed", range(300))
def test_nobody_ever_ends_up_colder(seed):
    """Random trouble at random moments. Counts every garment each person has."""
    rng = random.Random(seed)
    people = {p.id: p for p in neighbourhood(seed, 40)}
    plan = Finder(people.values()).plan()
    runs = [start(f"c{i}", chain) for i, chain in enumerate(plan)]
    has = Counter({p.id: 1 if p.passes_on else 0 for p in people.values()})
    before = Counter(has)
    starters = {run.people[0] for run in runs}
    served, gone = set(), set()

    for index in range(len(runs)):
        for _ in range(60):
            run = runs[index]
            if run.finished:
                break
            if rng.random() < 0.65:
                link = run.current
                runs[index] = hand_over(run)
                has[link.giver] -= 1
                has[link.receiver] += 1
                served.add(link.receiver)
            else:
                trouble = rng.choice(list(Trouble))
                who = run.current.giver if trouble == Trouble.KEPT_IT else rng.choice(run.waiting)
                broken = snap(run, who, trouble)
                if trouble == Trouble.DID_NOT_FIT:
                    kinds = people[who].need.kinds
                    people[who] = replace(people[who], need=Need(kinds, rng.choice(SIZES)))
                gone |= broken.unavailable
                busy = served | gone | {p for j, r in enumerate(runs) if j != index for p in r.people}
                options = repairs(broken, people.values(), busy)
                runs[index] = mend(broken, rng.choice(options) if options else None)
            for pid in has:
                if pid not in starters:
                    assert has[pid] >= before[pid], f"{pid} ended up colder"
            assert min(has.values()) >= 0
        assert runs[index].finished
    everyone = [link.receiver for run in runs for link in run.links]
    assert len(everyone) == len(set(everyone)), "someone was served twice"
