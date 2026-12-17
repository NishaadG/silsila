import boto3
import pytest
from moto import mock_aws

from silsila import demo
from silsila.store import Dynamo, Memory, Missing
from silsila.town import Sent


@pytest.fixture(params=["memory", "dynamo"])
def store(request, monkeypatch):
    if request.param == "memory":
        yield Memory()
        return
    for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
        monkeypatch.setenv(name, "testing")
    with mock_aws():
        yield Dynamo("silsila", table())


def table():
    db = boto3.client("dynamodb", region_name="ap-south-1")
    keys = [("pk", "HASH"), ("sk", "RANGE")]
    db.create_table(
        TableName="silsila", BillingMode="PAY_PER_REQUEST",
        KeySchema=[{"AttributeName": n, "KeyType": t} for n, t in keys],
        AttributeDefinitions=[{"AttributeName": n, "AttributeType": "S"} for n, _ in keys],
    )  # fmt: skip
    return db


def talk(town):
    demo.talk(town, "Beti ka sweater chhota ho gaya, ab 12 saal ki hai", [])
    return [Sent("riya", "one"), Sent("riya", "two")]


def test_a_change_is_kept(store):
    store.add(demo.new_town("a"), days=1)
    store.change("try-delhi-a", talk)
    assert store.get("try-delhi-a").book.members["riya"].person.need.size == "12"


def test_the_same_message_is_handled_once(store):
    store.add(demo.new_town("a"))
    assert store.change("try-delhi-a", talk, once="m1") is not None
    assert store.change("try-delhi-a", talk, once="m1") is None
    assert store.get("try-delhi-a").turns == 1


def test_an_unknown_town(store):
    with pytest.raises(Missing):
        store.get("nowhere")


@mock_aws
def test_the_slower_of_two_changes_decides_again(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    db = table()
    store = Dynamo("silsila", db)
    store.add(demo.new_town("a"))
    seen = []

    def slow(town):
        seen.append(town.turns)
        if len(seen) == 1:
            store.change("try-delhi-a", lambda t: demo.talk(t, "status", []) or [])
        town.turns += 10
        return [Sent("riya", "hello")]

    store.change("try-delhi-a", slow)
    assert seen == [0, 1] and store.get("try-delhi-a").turns == 11
    items = db.scan(TableName="silsila")["Items"]
    queued = [i for i in items if i["sk"]["S"].startswith("OUT#")]
    assert len(queued) == 1, "the attempt that lost sent nothing"


@mock_aws
def test_messages_to_one_person_go_out_together(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    db = table()
    store = Dynamo("silsila", db)
    store.add(demo.new_town("a"))
    store.change("try-delhi-a", talk)
    out = [i for i in db.scan(TableName="silsila")["Items"] if i["sk"]["S"].startswith("OUT#")]
    assert [i["text"]["S"] for i in out] == ["one\n\ntwo"]


def test_people_have_a_town_and_towns_are_listed_once(store):
    assert store.home("7") is None
    store.open("jh-ranchi", 23.3441, 85.3096)
    store.open("jh-ranchi", 23.40, 85.40)
    store.move("7", "jh-ranchi")
    assert store.home("7") == "jh-ranchi" and store.get("jh-ranchi").id == "jh-ranchi"
    assert store.towns() == [{"town": "jh-ranchi", "lat": 23.3, "lon": 85.3}], "never the exact point"
    store.move("7", None)
    assert store.home("7") is None


def test_the_chosen_language_outlives_a_move_but_not_leaving(store):
    store.choose_language("7", "mr")
    store.move("7", "mh-pune")
    assert (store.home("7"), store.language("7")) == ("mh-pune", "mr")
    store.move("7", None)
    assert store.language("7") is None
