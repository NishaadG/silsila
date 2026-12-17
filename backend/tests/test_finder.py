import random
import time

import pytest
from factory import neighbourhood, person, story, top

from silsila import finder as finder_module
from silsila.domain import Chain, Kind, Link, Need, Priority
from silsila.finder import Finder, score_chain, score_plan


def test_one_free_jacket_reaches_the_child_outside():
    [chain] = Finder(story()).plan()
    assert chain.people == ("aarav", "riya", "kabir", "meena", "guddi")


def test_an_item_may_be_one_size_big_but_never_small():
    need = Need(frozenset({Kind.SWEATER}), "8")
    assert need.fits(top("a", "8")) and need.fits(top("b", "10"))
    assert not need.fits(top("c", "6")) and not need.fits(top("d", "12"))


def test_a_sized_item_without_a_size_is_refused():
    with pytest.raises(ValueError):
        top("a", None)


def test_the_person_outside_comes_before_a_longer_chain():
    people = [
        person("giver", gives="10"),
        person("outside", needs="10", priority=Priority.OUTSIDE),
        person("b", needs="10", gives="8"),
        person("c", needs="8", gives="6"),
        person("d", needs="6"),
    ]
    [chain] = Finder(people).plan()
    assert chain.people == ("giver", "outside")


def test_people_too_far_away_are_left_out():
    assert Finder([person("a", gives="8"), person("b", needs="8", at=(0.5, 0))]).plan() == []


def test_same_size_people_cannot_loop():
    people = [person("a", gives="M"), *(person(x, needs="M", gives="M") for x in "bcd")]
    [chain] = Finder(people).plan()
    assert len(chain.people) == len(set(chain.people)) == 4


def test_nobody_is_in_two_chains_and_every_link_fits():
    people = neighbourhood(1, 120)
    by_id = {p.id: p for p in people}
    chains = Finder(people).plan()
    everyone = [pid for chain in chains for pid in chain.people]
    assert chains and len(everyone) == len(set(everyone))
    for chain in chains:
        assert len(chain.people) <= finder_module.MAX_PEOPLE
        assert by_id[chain.people[0]].can_start
        for link in chain.links:
            assert by_id[link.receiver].need.fits(link.item)
            assert by_id[link.giver].passes_on == link.item


def test_input_order_does_not_change_the_answer():
    people = neighbourhood(7, 60)
    shuffled = people[:]
    random.Random(3).shuffle(shuffled)
    assert Finder(people).plan() == Finder(shuffled).plan()


def every_chain(finder, holder, item, seen, left):
    """Plain brute force, to check the real search against."""
    yield ()
    if item is None or left == 0:
        return
    for other, km in finder.options(holder, item):
        if other.id not in seen:
            link = Link(holder.id, other.id, item, km)
            for rest in every_chain(finder, other, other.passes_on, seen | {other.id}, left - 1):
                yield (link, *rest)


def test_the_search_matches_trying_everything():
    checked = 0
    for seed in range(60):
        finder = Finder(neighbourhood(seed, 25))
        for p in finder.people.values():
            if p.can_start:
                chains = every_chain(finder, p, p.passes_on, {p.id}, finder.max_links)
                best = max(score_chain(Chain(links), finder.people) for links in chains)
                ours = finder.best_from(p.id, p.passes_on) or Chain()
                assert score_chain(ours, finder.people) == pytest.approx(best)
                checked += 1
    assert checked > 150


def best_possible(finder, starters, used=frozenset()):
    """Every combination of chains. Only for tiny cases."""
    if not starters:
        return (0, 0, 0)
    head, *tail = starters
    best = best_possible(finder, tail, used)

    def walk(holder, item, taken, score):
        nonlocal best
        rest = best_possible(finder, tail, taken)
        best = max(best, tuple(a + b for a, b in zip(score, rest)))
        if item is None:
            return
        for other, _ in finder.options(holder, item):
            if other.id not in taken:
                gained = (other.priority == Priority.OUTSIDE, other.priority == Priority.VULNERABLE, 1)
                walk(other, other.passes_on, taken | {other.id}, tuple(a + b for a, b in zip(score, gained)))

    walk(head, head.passes_on, used | {head.id}, (0, 0, 0))
    return best


def test_whole_plan_is_close_to_the_best_possible():
    same, cases = 0, 60
    for seed in range(cases):
        people = neighbourhood(seed, 9)
        finder = Finder(people, max_people=9)
        starters = [p for p in finder.people.values() if p.can_start]
        ours = score_plan(finder.plan(), finder.people)[:3]
        best = best_possible(finder, starters)
        assert ours <= best
        same += ours == best
    assert same >= cases * 0.95, f"only {same} of {cases} matched"


def test_two_hundred_people_take_under_two_seconds():
    started = time.perf_counter()
    Finder(neighbourhood(2, 200)).plan()
    assert time.perf_counter() - started < 2


@pytest.mark.parametrize("seed", range(12))
def test_longer_chains_never_cost_someone_outside_their_place(seed):
    people = neighbourhood(seed, 120)
    direct, chains = Finder(people, max_people=2), Finder(people)
    direct_score = score_plan(direct.plan(), direct.people)
    chain_score = score_plan(chains.plan(), chains.people)
    assert chain_score[0] >= direct_score[0]
    assert chain_score[2] >= direct_score[2]
