import pytest
from factory import person, story
from test_book import NOW, book, started

from silsila.desk import Desk, mend_chain
from silsila.domain import Kind, Priority
from silsila.run import RuleBroken, Trouble


def test_a_spare_blanket_is_saved():
    b = book([person("asha")])
    assert Desk(b, "asha", NOW).follow("ek extra kambal hai").say == "offer_saved"
    assert b.members["asha"].person.passes_on.kind == Kind.BLANKET


def test_a_missing_size_is_asked_for_not_guessed():
    b = book([person("asha")])
    out = Desk(b, "asha", NOW).follow("purana sweater dena hai")
    assert out.say == "ask" and out.data["missing"] == "size"
    assert b.members["asha"].person.passes_on is None
    with pytest.raises(RuleBroken, match="size"):
        Desk(b, "asha", NOW).save_offer("sweater", "medium-ish")


def test_outgrown_saves_the_need_and_asks_about_the_old_one():
    b = book([person("asha")])
    out = Desk(b, "asha", NOW).follow("beti ka sweater chhota ho gaya, 8 saal ki hai")
    assert out.data["missing"] == "old_size"
    asha = b.members["asha"].person
    assert asha.need.size == "8" and asha.priority == Priority.VULNERABLE and asha.passes_on is None


def test_someone_we_do_not_know_is_asked_for_a_location():
    with pytest.raises(RuleBroken, match="location"):
        Desk(book([]), "new", NOW).follow("ek extra kambal hai")


def test_whoever_reported_someone_answers_for_them():
    b, _ = started([*story(), person("asha")], guddi="asha")
    for pid in ("aarav", "riya", "kabir", "meena"):
        Desk(b, pid, NOW).follow("haan")
    Desk(b, "asha", NOW).follow("haan")
    for pid in ("riya", "kabir", "meena", "asha"):
        Desk(b, pid, NOW).follow("mil gaya")
    assert b.runs["chain-1"].finished


def test_saying_no_repairs_the_chain_at_once():
    b, _ = started([*story(), person("zoya", needs="10", gives="8", at=(0.005, 0))])
    Desk(b, "kabir", NOW).follow("nahi")
    assert b.runs["chain-1"].people == ("aarav", "riya", "zoya", "meena", "guddi")


@pytest.mark.parametrize("choose", [lambda _, options: (None, "?"), lambda _, options: 1 / 0])
def test_a_confused_model_cannot_block_a_repair(choose):
    b, _ = started([*story(), person("zoya", needs="10", gives="8", at=(0.005, 0))])
    b.trouble("kabir", Trouble.DECLINED, NOW)
    mend_chain(b, "chain-1", NOW, choose)
    assert "zoya" in b.runs["chain-1"].people and not b.open_breaks
