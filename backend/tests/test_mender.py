from dataclasses import replace
from datetime import timedelta

import pytest
from factory import person, story
from scripted import brain
from test_book import NOW, started

from silsila import rules
from silsila.agent import answer
from silsila.book import COLD_NIGHT, NORMAL, Past
from silsila.mender import Mender, _plain, lessons, odds, pass_time
from silsila.run import RuleBroken, Trouble
from silsila.town import Town, dump, load

ZOYA = person("zoya", needs="10", gives="8", at=(0.005, 0))
YUSUF = person("yusuf", needs="8", gives="6", at=(0.004, 0), completed=3)
GIVE_UP = NOW + NORMAL.give_up


def quiet_kabir(*extra):
    """Everyone has said yes except Kabir, who is in the middle of the chain."""
    b, _ = started([*story(), *extra])
    for pid in ("aarav", "riya", "meena", "guddi"):
        b.yes(pid, NOW)
    return b


def tools(steps):
    return [s.tool for s in steps]


def test_the_mender_chooses_its_own_steps():
    b, _ = started([*story(), ZOYA, YUSUF])
    b.members["zoya"] = replace(b.members["zoya"], dropped=2)
    model, spy = brain(
        [("decline", {})],
        # The mender runs inside the tool call, so its turns come next.
        [("find_ways", {}), ("past_repairs", {})],
        [("check_person", {"person": 5})],
        [("find_ways", {"without": [5]})],
        [("choose_repair", {"way": 3, "reason": "It is shorter, and person 6 has always come through."})],
    )
    reply = answer(b, "kabir", "nahi ho payega", NOW, models=[model])
    assert tools(reply.steps) == ["decline", "find_ways", "past_repairs", "check_person", "find_ways", "choose_repair"]
    assert "zoya" not in b.runs["chain-1"].people and b.runs["chain-1"].people[-1] == "guddi"
    assert b.events[-1].note == "It is shorter, and someone has always come through."
    told = str([turn["messages"] for turn in spy.seen[1:]])
    assert not any(name.title() in told for name in b.members), "it never sees a name"


def test_its_history_is_what_it_sees():
    b, _ = started([*story(), ZOYA, YUSUF])
    b.members["zoya"] = replace(b.members["zoya"], dropped=2, quiet=1)
    broken = b.trouble("kabir", Trouble.DECLINED, NOW)
    model, spy = brain([("find_ways", {})], [("check_person", {"person": n}) for n in range(1, 8)], RuntimeError())
    Mender(b, [model], NOW).choose(broken, b.choices("chain-1"))
    said = str(spy.seen[2]["messages"][-1])
    assert "pulled out twice after saying yes, went quiet once" in said and "3 handovers done, never let anybody down" in said
    assert "They always come first" in said and "nobody with that number" in said


@pytest.mark.parametrize(
    "turns",
    [
        [[("choose_repair", {"way": 9, "reason": "?"})], "done"],
        [[("find_ways", {"longest": 1})], "I would pick the first one."],
        [RuntimeError("down")],
        [[("find_ways", {})]] * 12,
    ],
)
def test_a_mender_that_never_decides_is_replaced_by_the_best_repair(turns):
    b = quiet_kabir(replace(ZOYA, completed=4), YUSUF)
    _, steps = pass_time(b, GIVE_UP, [brain(*turns)[0]])
    assert "zoya" in b.runs["chain-1"].people and tools(steps) == ["choose_repair"]


def test_the_estimate_prefers_steady_people():
    b, _ = started([*story(), replace(ZOYA, completed=0), YUSUF])
    b.members["zoya"] = replace(b.members["zoya"], dropped=2)
    broken = b.trouble("kabir", Trouble.DECLINED, NOW)
    assert "zoya" not in [x.receiver for x in Mender(b, [], NOW).choose(broken, b.choices("chain-1"))[0].links]
    steady = replace(b.members["zoya"], dropped=0)
    b.members["zoya"] = replace(steady, person=replace(steady.person, completed=4))
    assert Mender(b, [], NOW).choose(broken, b.choices("chain-1"))[0].links[0].receiver == "zoya"


def test_odds_move_with_what_people_do():
    b, _ = started()
    new = b.members["kabir"]
    steady, shaky = replace(new, person=replace(new.person, completed=5)), replace(new, dropped=2)
    assert odds(shaky, False) < odds(new, False) == 0.75 < odds(steady, False) < odds(steady, True) < 1
    assert odds(new, False, silent=True) < odds(new, False)


def test_it_cannot_give_up_somebody_outside():
    """Sana is close by and easy, but choosing her would leave the person outside with nothing."""
    b = quiet_kabir(ZOYA, person("sana", needs="10"))
    model, _ = brain(
        [("find_ways", {"longest": 1})],
        [("choose_repair", {"way": 1, "reason": "Shortest."})],
        [("find_ways", {})],
        [("choose_repair", {"way": 4, "reason": "It reaches the person outside."})],
    )
    _, steps = pass_time(b, GIVE_UP, [model])
    assert [s.ok for s in steps if s.tool == "choose_repair"] == [False, True]
    assert b.runs["chain-1"].people[-1] == "guddi"


def test_it_can_ask_a_quiet_person_once_more():
    b = quiet_kabir(ZOYA)
    b.members["kabir"] = replace(b.members["kabir"], person=replace(b.members["kabir"].person, completed=4))
    model, _ = brain([("check_person", {"person": 1})], [("ask_again", {"minutes": 30, "reason": "They always come through."})])
    messages, steps = pass_time(b, GIVE_UP, [model])
    assert (messages[-1].to, messages[-1].kind) == ("kabir", "still_there") and steps[-1].ok
    assert b.runs["chain-1"].people[2] == "kabir" and b.tick(GIVE_UP + timedelta(minutes=29))[1] == []
    b.yes("kabir", GIVE_UP + timedelta(minutes=5))
    assert [(p.what, p.ended) for p in b.past] == [("wait", "answered")]


def test_waiting_twice_is_not_allowed():
    b = quiet_kabir(ZOYA)
    wait = [("ask_again", {"minutes": 10, "reason": "Once more."})]
    pass_time(b, GIVE_UP, [brain(wait)[0]])
    later = GIVE_UP + timedelta(minutes=11)
    _, steps = pass_time(b, later, [brain(wait, [("find_ways", {})], [("choose_repair", {"way": 1, "reason": "ok"})])[0]])
    assert [(s.tool, s.ok) for s in steps] == [("ask_again", False), ("find_ways", True), ("choose_repair", True)]
    assert "zoya" in b.runs["chain-1"].people
    assert [(p.what, p.ended) for p in b.past] == [("wait", "silent"), ("repair", "")] and b.members["kabir"].quiet == 1


def test_nobody_outside_waits_for_a_quiet_person_on_a_dangerous_night():
    b = quiet_kabir(ZOYA)
    b.cold_night = True
    model, _ = brain([("ask_again", {"minutes": 30, "reason": "One more chance."})], [("find_ways", {})],
                     [("choose_repair", {"way": 1, "reason": "Someone is outside tonight."})])  # fmt: skip
    pass_time(b, NOW + COLD_NIGHT.give_up, [model])
    ruling = next(r for r in b.rulings if r.action == "WaitLonger")
    assert not ruling.allowed and ruling.context == {"askedTwice": False, "coldNight": True, "outsideWaiting": True}
    assert "zoya" in b.runs["chain-1"].people


def test_with_no_other_way_a_quiet_person_is_asked_again_without_a_model():
    b = quiet_kabir()
    for pid in ("meena", "guddi"):  # nobody else fits a size 10 or 8
        b.members[pid] = replace(b.members[pid], person=replace(b.members[pid].person, need=None))
    messages, _ = pass_time(b, GIVE_UP, [])
    assert messages[-1].kind == "still_there"


def test_only_the_agent_may_wait_and_only_within_the_rules():
    fine = {"askedTwice": False, "coldNight": True, "outsideWaiting": False}
    assert rules.decide(rules.AGENT, "WaitLonger", "x", **fine).allowed
    assert not rules.decide(rules.person("x"), "WaitLonger", "x", **fine).allowed


def test_saying_no_when_first_asked_is_not_held_against_anybody():
    b, _ = started([*story(), ZOYA])
    b.trouble("kabir", Trouble.DECLINED, NOW)
    b.carry_on("chain-1", b.choices("chain-1")[0], NOW)
    assert b.members["kabir"].dropped == 0
    b.yes("zoya", NOW)
    b.trouble("zoya", Trouble.DECLINED, NOW)
    assert b.members["zoya"].dropped == 1
    assert [(p.what, p.who, p.ended) for p in b.past] == [("repair", "zoya", "broke")]


def test_a_chain_that_reaches_the_end_is_remembered():
    b, _ = started([*story(), ZOYA])
    b.trouble("kabir", Trouble.DECLINED, NOW)
    b.carry_on("chain-1", b.choices("chain-1")[0], NOW)
    for pid in ("aarav", "riya", "zoya", "meena", "guddi"):
        b.yes(pid, NOW)
    for pid in ("riya", "zoya", "meena", "guddi"):
        b.received(pid, NOW)
    assert lessons(b) == ["Repairs that added 3 or more: 1 of 1 reached the end"]
    again = load(dump(Town("t", b))).book
    assert again.past == b.past and again.members == b.members


def test_a_town_saved_before_this_existed_still_opens():
    import json

    b, _ = started()
    old = json.loads(dump(Town("t", b)))
    del old["past"], old["lowest"]
    for member in old["members"].values():
        del member["dropped"], member["quiet"]
    for *_, asked in old["asked"]:
        del asked["until"]
    assert load(json.dumps(old)).book.members["riya"].dropped == 0


def test_a_repair_is_checked_link_by_link():
    b, _ = started([*story(), ZOYA, person("far", needs="10", at=(0.2, 0))])
    b.trouble("kabir", Trouble.DECLINED, NOW)
    good = b.choices("chain-1")[0]
    first = good.links[0]
    for bad in (
        replace(good, links=good.links[1:]),
        replace(good, links=(replace(first, receiver="kabir"), *good.links[1:])),
        replace(good, links=(replace(first, receiver="far"),)),
        replace(good, links=(first, first)),
        replace(good, links=()),
    ):
        with pytest.raises(RuleBroken):
            b.carry_on("chain-1", bad, NOW)
    b.carry_on("chain-1", good, NOW)


def test_lessons_need_an_ending():
    b, _ = started()
    b.past = [Past(NOW, "a", "repair", "x", 2), Past(NOW, "b", "repair", "x", 2, "broke"), Past(NOW, "c", "wait", "x", 1, "answered")]
    assert lessons(b) == ["Repairs that added 1 or 2 people: 0 of 1 reached the end", "Asking again: 1 of 1 answered"]


@pytest.mark.parametrize(
    "said,kept",
    [
        ("person 3 is closer than person 12.", "Someone is closer than someone."),
        ("Way 2 reaches 3 more people tonight.", "This way reaches 3 more people tonight."),
        ("It keeps persons 3 and 4 warm.", "It keeps someone warm."),
    ],
)
def test_numbers_for_people_never_reach_people(said, kept):
    assert _plain(said) == kept
