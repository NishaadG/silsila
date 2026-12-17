import random
from datetime import datetime, timedelta

import pytest
from factory import neighbourhood, person, story

from silsila import rules
from silsila.book import COLD_NIGHT, NORMAL, Book, Member
from silsila.domain import Priority
from silsila.run import RuleBroken, Trouble

NOW = datetime(2026, 12, 19, 20, 0)


def book(people, **contacts):
    b = Book()
    for p in people:
        b.save(Member(p, area="Shivajinagar", contact=contacts.get(p.id)))
    return b


def started(people=None, **contacts):
    b = book(people or story(), **contacts)
    return b, b.start_chains(NOW)


def test_everyone_gets_one_question():
    b, messages = started()
    assert sorted(m.to for m in messages) == ["aarav", "guddi", "kabir", "meena", "riya"]
    assert {m.kind for m in messages} == {"join_chain"}


def test_a_child_outside_is_reached_through_whoever_reported_them():
    people = [*story(), person("asha")]
    b, messages = started(people, guddi="asha")
    assert any(m.to == "asha" and m.data["about"] == "guddi" for m in messages)
    assert not any(m.to == "guddi" for m in messages)


def test_the_address_is_shared_only_after_both_say_yes():
    b, _ = started()
    assert b.yes("riya", NOW) == []
    messages = b.yes("aarav", NOW)
    assert [(m.to, m.kind) for m in messages] == [("aarav", "go_meet"), ("riya", "someone_is_coming")]
    assert "lat" not in messages[1].data


def test_cedar_refuses_to_give_the_address_to_anyone_else():
    b, _ = started()
    b.yes("riya", NOW), b.yes("aarav", NOW)
    with pytest.raises(rules.NotAllowed):
        b._share_location(b.runs["chain-1"], 0, "kabir")


def test_cedar_refuses_an_early_address():
    b, _ = started()
    with pytest.raises(rules.NotAllowed):
        b._share_location(b.runs["chain-1"], 0, "aarav")
    assert b.rulings[-1].allowed is False


def test_the_agent_cannot_close_a_handover():
    b, _ = started()
    b.yes("riya", NOW), b.yes("aarav", NOW)
    with pytest.raises(rules.NotAllowed):
        b.received("riya", NOW, said_by="agent")
    assert b.runs["chain-1"].done == 0


def test_a_whole_chain():
    b, _ = started()
    for pid in ("aarav", "riya", "kabir", "meena", "guddi"):
        b.yes(pid, NOW)
    for pid in ("riya", "kabir", "meena", "guddi"):
        b.received(pid, NOW)
    assert b.runs["chain-1"].finished and b.events[-1].kind == "finished"
    assert b.start_chains(NOW) == []


def test_silence_is_reminded_then_repaired():
    b, _ = started([*story(), person("zoya", needs="10", gives="8", at=(0.005, 0))])
    for pid in ("aarav", "riya", "meena", "guddi"):
        b.yes(pid, NOW)
    b.received("riya", NOW)
    messages, silent = b.tick(NOW + NORMAL.remind)
    assert [m.to for m in messages] == ["kabir"] and silent == []
    assert b.tick(NOW + NORMAL.remind)[0] == [], "only one reminder"
    _, silent = b.tick(NOW + NORMAL.give_up)
    assert silent == ["kabir"]
    broken = b.trouble("kabir", Trouble.NO_REPLY, NOW)
    messages = b.carry_on("chain-1", b.choices("chain-1")[0], NOW)
    assert b.runs["chain-1"].people == ("aarav", "riya", "zoya", "meena", "guddi")
    assert {"riya", "zoya", "meena"} <= {m.to for m in messages}, "new pairs are asked again"
    assert broken.holder == "riya"


def test_cold_nights_wait_less():
    b, _ = started()
    b.cold_night = True
    assert len(b.tick(NOW + COLD_NIGHT.give_up)[1]) == 5


def test_a_handover_in_progress_is_never_taken_away_for_silence():
    b, _ = started()
    b.yes("aarav", NOW), b.yes("riya", NOW)
    messages, silent = b.tick(NOW + timedelta(days=2))
    assert "riya" not in silent and ("riya", "did_it_arrive") in [(m.to, m.kind) for m in messages]


def test_stop_is_immediate_and_final():
    b, _ = started()
    b.stop("kabir", NOW)
    assert b._message("kabir", "reminder") == []
    assert all("kabir" not in r.people for r in b.runs.values())
    assert all("kabir" not in r.people for r in b.runs.values() if b.start_chains(NOW) is not None)


def test_a_late_yes_is_turned_away_politely():
    b, _ = started()
    b.trouble("kabir", Trouble.NO_REPLY, NOW)
    b.carry_on("chain-1", None, NOW)
    with pytest.raises(RuleBroken, match="no open handover"):
        b.yes("kabir", NOW)


@pytest.mark.parametrize("seed", range(60))
def test_random_evenings_always_settle(seed):
    """Random replies, silence, refusals and stops. Nobody is double-booked or stuck."""
    rng = random.Random(seed)
    b, _ = started(neighbourhood(seed, 40))
    now = NOW
    for _ in range(400):
        live = [r for r in b.runs.values() if not r.finished]
        if not live:
            break
        now += timedelta(minutes=5)
        run = rng.choice(live)
        link, roll = run.current, rng.random()
        who = rng.choice((link.giver, link.receiver))
        if run.agreed(run.done) and roll < 0.7:
            b.received(link.receiver, now)
        elif roll < 0.75:
            b.yes(who, now)
        elif roll < 0.8:
            b.stop(who, now)
        elif roll < 0.95:
            b.trouble(link.receiver, rng.choice([Trouble.DECLINED, Trouble.BAD_ITEM, Trouble.NO_REPLY]), now)
            options = b.choices(run.id)
            b.carry_on(run.id, rng.choice(options) if options else None, now)
        open_people = [p for r in b.runs.values() if not r.finished for p in {r.current.giver, *r.waiting}]
        assert len(open_people) == len(set(open_people)), "someone is in two live chains"
    assert all(r.finished for r in b.runs.values()) and not b.open_breaks


def test_a_repair_does_not_ask_again_about_handovers_that_did_not_change():
    b, _ = started([*story(), person("zoya", needs="10", gives="8", at=(0.005, 0)), person("asha")], guddi="asha")
    for pid in ("aarav", "riya", "kabir", "meena", "guddi"):
        b.yes(pid, NOW)
    b.trouble("kabir", Trouble.DECLINED, NOW)
    messages = b.carry_on("chain-1", b.choices("chain-1")[0], NOW)
    assert sorted(m.to for m in messages if m.kind == "join_chain") == ["meena", "riya", "zoya"]


def test_a_giver_cannot_say_they_received_something():
    b, _ = started()
    b.yes("riya", NOW), b.yes("aarav", NOW)
    with pytest.raises(RuleBroken, match="on its way"):
        b.received("aarav", NOW)
