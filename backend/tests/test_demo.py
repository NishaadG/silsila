import random

import pytest
from scripted import brain

from silsila import demo
from silsila.reader import find_meeting
from silsila.run import RuleBroken
from silsila.town import dump, load


def reload(town):
    again = load(dump(town))  # dump trims, so it runs first
    assert (vars(again.book), again.chats, again.notes) == (vars(town.book), town.chats, town.notes), "saving loses nothing"
    return again


def settle(town):
    while demo.step(town):
        pass


def joined():
    town = demo.new_town("t")
    demo.talk(town, "Beti ka sweater chhota ho gaya, ab 12 saal ki hai", [])
    assert not town.book.runs, "waits for the size of the old one"
    demo.talk(town, "10 size ka hai", [])
    return town


def test_the_whole_story_with_a_dropout_and_no_model():
    town = joined()
    assert town.book.runs["chain-1"].people == ("aarav", "riya", "kabir", "meena", "child")
    settle(town)
    for text in ("haan", "haan", "mil gaya"):
        demo.talk(town, text, [])
        settle(town)
        town = reload(town)
    demo.drop(town, "kabir", [])
    assert "zoya" in town.book.runs["chain-1"].people
    settle(town)
    for text in ("haan", "aaj 9 baje, Garware bridge"):
        demo.talk(town, text, [])
        settle(town)
        town = reload(town)
    run = town.book.runs["chain-1"]
    assert run.finished and run.people[-1] == "child"
    assert not demo.step(town)


def test_a_visitor_with_nothing_to_pass_on_does_not_displace_the_child_outside():
    town = demo.new_town("t")
    demo.talk(town, "Beti ko sweater chahiye, 12 saal ki hai", [])
    demo.talk(town, "purana wala nahi hai", [])
    assert town.book.runs["chain-1"].people[-1] == "child" and town.book.members["riya"].person.need


def test_only_people_still_waiting_can_drop_out():
    town = joined()
    with pytest.raises(RuleBroken):
        demo.drop(town, "aarav", [])


def test_a_model_chooses_the_repair_in_the_demo():
    town = joined()
    mender, _ = brain([("find_ways", {})], [("choose_repair", {"way": 1, "reason": "It still reaches the child outside."})], "done")
    demo.drop(town, "kabir", [mender])
    assert town.notes[-1].tool == "choose_repair" and "still reaches" in town.book.events[-1].note


@pytest.mark.parametrize("seed", range(40))
def test_any_order_of_clicks_is_safe(seed):
    rng, town = random.Random(seed), joined()
    for _ in range(60):
        if rng.random() < 0.2 and demo.can_drop(town):
            demo.drop(town, rng.choice(demo.can_drop(town)), [])
        elif rng.random() < 0.15:
            demo.wait(town, 60, [])
        elif rng.random() < 0.6:
            demo.step(town)
        elif town.turns < demo.TURN_LIMIT:
            demo.talk(town, rng.choice(["haan", "nahi", "mil gaya", "aaj 9 baje, Nal Stop", "status", "xyz", "fit nahi aa raha 14 saal"]), [])
        town = reload(town)
        assert not town.book.open_breaks


@pytest.mark.parametrize(
    "text,expected",
    [
        ("kal 6 baje, Garware bridge", ("kal 6 baje", "Garware bridge")),
        ("aaj shaam 7 baje Nal Stop par milte hain", ("aaj shaam 7 baje", "Nal Stop")),
        ("6:30 pm tomorrow at the park gate", ("6:30 pm tomorrow", "the park gate")),
        ("कल 6 बजे चौक पर", ("कल 6 बजे", "चौक")),
        ("kal milte hain", None),
        ("haan 6 baje", None),
    ],
)
def test_reading_a_time_and_place(text, expected):
    assert find_meeting(text) == expected


@pytest.mark.parametrize("city", demo.CITIES)
def test_the_story_works_in_every_city(city):
    town = demo.new_town("t", city)
    demo.talk(town, "Beti ka sweater chhota ho gaya, ab 12 saal ki hai", [])
    demo.talk(town, "10 size", [])
    run = next(iter(town.book.runs.values()))
    assert run.people == ("aarav", "riya", "kabir", "meena", "child")
    assert demo.city_of(town).name == demo.CITIES[city].name
    assert set(demo.CITIES[city].areas) == set(town.book.members)
