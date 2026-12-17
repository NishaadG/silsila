import json
from dataclasses import replace

import boto3
import httpx
import pytest
from moto import mock_aws
from test_book import NOW
from test_store import table

from silsila.places import Place, read
from silsila.telegram import Incoming, Telegram, handle
from silsila.town import Sent, Town
from silsila.words import LANGUAGES, PICKS, say

DECCAN = {"latitude": 18.5167, "longitude": 73.8411}


def update(n, chat, text=None, location=None, name="Asha", **extra):
    message = {"chat": {"id": chat, "type": "private"}, "from": {"first_name": name}, **extra}
    if text:
        message["text"] = text
    if location:
        message["location"] = location
    return {"update_id": n, "message": message}


def tell(town, chat, text=None, location=None, name="Asha"):
    said = Incoming.read(update(1, chat, text, location, name))
    return handle(town, replace(said, area="Deccan") if said.at else said, NOW, [])


def test_first_the_language_and_then_where_they_are():
    town = Town("t")
    for first in ("/start", "ek kambal hai"):
        assert tell(town, 1, first)[0].buttons == tuple(PICKS)
    sent = tell(town, 1, "Hinglish")
    assert sent[0].buttons == ("Location bhejo",) and not town.book.members
    assert "Deccan" in tell(town, 1, location=DECCAN)[0].text
    tell(town, 1, "ek extra kambal hai")
    assert town.book.members["1"].person.passes_on.kind == "blanket"


def test_a_person_outside_gets_a_blanket_and_the_giver_gets_a_pin():
    town = Town("t")
    tell(town, 1, location=DECCAN, name="Ravi")
    tell(town, 2, location=DECCAN)
    assert "Location" in tell(town, 2, "station ke bahar ek uncle thand mein so rahe hain")[0].text
    tell(town, 2, location={"latitude": 18.5289, "longitude": 73.8744})
    sent = tell(town, 1, "ek extra kambal hai")
    assert {m.to for m in sent if m.buttons} == {"1", "2"}
    first = tell(town, 1, "haan")
    assert not any("maps.google" in m.text for m in first), "no pin before both agree"
    sent = tell(town, 2, "haan")
    pins = [m for m in sent if "maps.google" in m.text]
    assert [m.to for m in pins] == ["1"] and "Asha" in pins[0].text


def test_groups_and_long_voice_notes_are_ignored():
    group = update(1, 5, "hi")
    group["message"]["chat"]["type"] = "group"
    assert Incoming.read(group) is None
    assert Incoming.read(update(1, 5, voice={"file_id": "x", "duration": 300})).voice is None
    assert Incoming.read({"update_id": 1, "edited_message": {}}) is None


def test_the_token_never_appears_in_errors():
    http = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(403, json={})))
    with pytest.raises(RuntimeError) as problem:
        Telegram("123:SECRET", http).send(Sent("1", "hi"))
    assert "SECRET" not in str(problem.value)


def test_the_token_never_appears_in_logs(caplog):
    caplog.set_level("INFO")
    http = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"result": {}})))
    Telegram("123:SECRET", http).send(Sent("1", "hi"))
    assert "SECRET" not in caplog.text


def test_stop_deletes_the_chat_when_saved():
    from silsila.town import dump, load

    town = Town("t")
    tell(town, 1, location=DECCAN)
    tell(town, 1, "ek extra kambal hai")
    tell(town, 1, "stop")
    again = load(dump(town))
    assert "1" not in again.chats and again.book.members["1"].person.name == "Someone"


PLACES = {
    18.5167: Place("mh-pune", "Pune", "Deccan"), 26.85: Place("up-lucknow", "Lucknow", "Hazratganj"),
    24.86: Place(""),
}  # fmt: skip
LUCKNOW, KARACHI = {"latitude": 26.85, "longitude": 80.94}, {"latitude": 24.86, "longitude": 67.0}


@pytest.fixture
def aws(monkeypatch):
    for name, value in {
        "AWS_ACCESS_KEY_ID": "testing", "AWS_SECRET_ACCESS_KEY": "testing", "AWS_DEFAULT_REGION": "ap-south-1",
        "TELEGRAM_SECRET": "s3cret", "TELEGRAM_TOKEN": "1:x",
    }.items():  # fmt: skip
        monkeypatch.setenv(name, value)
    for name in ("GEMINI_API_KEY", "GROQ_API_KEY", "BEDROCK_MODEL"):
        monkeypatch.delenv(name, raising=False)
    with mock_aws():
        db = table()
        sqs = boto3.client("sqs")
        queue = sqs.create_queue(QueueName="q.fifo", Attributes={"FifoQueue": "true"})["QueueUrl"]
        monkeypatch.setenv("QUEUE", queue)
        from silsila import lambdas
        from silsila.store import Dynamo

        monkeypatch.setattr(lambdas, "store", Dynamo("silsila", db))
        monkeypatch.setattr(lambdas.places, "look_up", lambda lat, lon: PLACES[lat])
        lambdas.said = []
        monkeypatch.setattr(Telegram, "_call", lambda self, method, **body: lambdas.said.append((method, body)))
        yield lambdas, db, sqs, queue


def test_from_webhook_to_outgoing_message(aws):
    lambdas, db, sqs, queue = aws
    event = {"headers": {"X-Telegram-Bot-Api-Secret-Token": "s3cret"}, "body": json.dumps(update(7, 1, location=DECCAN))}
    assert lambdas.webhook({**event, "headers": {}}, None)["statusCode"] == 403
    assert lambdas.webhook(event, None)["statusCode"] == 200
    message = sqs.receive_message(QueueUrl=queue)["Messages"][0]
    records = {"Records": [{"body": message["Body"]}]}
    lambdas.worker(records, None)
    lambdas.worker(records, None)  # the queue may deliver twice
    queued = [i for i in db.scan(TableName="silsila")["Items"] if i["sk"]["S"].startswith("OUT#")]
    assert len(queued) == 1
    stream = [{"eventName": "INSERT", "dynamodb": {"NewImage": queued[0], "SequenceNumber": "1"}}]
    assert lambdas.send({"Records": stream}, None) == {"batchItemFailures": []}
    assert lambdas.said[-1][0] == "sendMessage" and "Deccan" in lambdas.said[-1][1]["text"]


def test_every_district_is_its_own_town(aws, monkeypatch):
    lambdas, _, _, _ = aws
    ids = iter(range(100))

    def write(chat, text=None, location=None):
        lambdas.worker({"Records": [{"body": json.dumps(update(next(ids), chat, text, location))}]}, None)

    write(1, "hello")
    assert lambdas.store.home("1") is None, "they have not said where they are"
    write(1, location=KARACHI)
    assert lambdas.store.home("1") is None and lambdas.towns({}, None) == []
    write(1, location=DECCAN)
    write(1, "ek extra kambal hai")
    write(2, location=LUCKNOW)
    write(2, "mujhe kambal chahiye")
    assert (lambdas.store.home("1"), lambdas.store.home("2")) == ("mh-pune", "up-lucknow")
    assert not lambdas.store.get("up-lucknow").book.runs, "nobody is matched across the country"

    write(1, location=LUCKNOW)  # they travel, and what they can give travels with them
    town = lambdas.store.get("up-lucknow")
    assert lambdas.store.home("1") == "up-lucknow" and [r.people for r in town.book.runs.values()] == [("1", "2")]
    assert lambdas.store.get("mh-pune").book.members["1"].stopped

    write(1, location=DECCAN)
    assert lambdas.store.home("1") == "up-lucknow", "not in the middle of a chain"
    write(1, "stop")
    assert lambdas.store.home("1") is None

    monkeypatch.setattr(lambdas.weather, "lowest_tonight", lambda lat, lon, now: 4.0 if lat > 20 else 12.0)
    nights = {t["town"]: lambdas.evening(t, None)["cold"] for t in lambdas.towns({}, None)}
    assert nights == {"mh-pune": False, "up-lucknow": True}


def test_a_chosen_language_stays_until_it_is_changed(aws):
    lambdas, _, _, _ = aws
    ids = iter(range(100))

    def write(text=None, location=None):
        lambdas.worker({"Records": [{"body": json.dumps(update(next(ids), 1, text, location))}]}, None)
        return lambdas.store.get("mh-pune").book.members["1"] if lambdas.store.home("1") else None

    write("/start")
    write("मराठी")
    assert write(location=DECCAN).language == "mr"
    assert write("I have a spare blanket").language == "mr", "they chose, so one English message changes nothing"
    assert lambdas.store.get("mh-pune").chats["1"][-1].text == say("offer_saved", "mr", kind="ब्लँकेट")
    assert write("/language").language == "mr"
    assert write("English").language == "en"


def test_every_language_can_be_chosen():
    assert list(PICKS.values()) == list(LANGUAGES)
    for button, language in PICKS.items():
        sent = tell(Town("t"), 1, button)
        assert sent[0].text == say("hello", language) and len(sent[0].buttons) == 1


def address(code, state, district, city, area, country="IN"):
    return {"Country": {"Code2": country}, "Region": {"Code": code, "Name": state}, "SubRegion": {"Name": district},
            "Locality": city, "District": area}  # fmt: skip


def test_places_across_india():
    assert read(address("BR", "Bihar", "Vaishali", "Patepur", "Ghanipur")) == Place("br-vaishali", "Vaishali", "Ghanipur")
    assert read(address("LA", "Ladakh", "Leh (Ladakh)", "Leh", "Leh")).town == "la-leh-ladakh"
    assert read(address("DL", "Delhi", "Central", "Delhi", "Karol Bagh")) == Place("dl-delhi", "Delhi", "Karol Bagh")
    assert read(address("DL", "Delhi", "Shahdara", "Delhi", "Karkar Duma")).town == "dl-delhi"
    assert read(address("MH", "Maharashtra", "Mumbai Suburban", "Mumbai", "Bandra East")).town == "mh-mumbai"
    assert read(address("S", "Sindh", "Karachi", "Karachi", "Saddar", "PK")) == Place("")


def test_lowest_temperature_looks_only_at_tonight():
    from silsila.weather import lowest

    times = ["2026-12-19T06:00", "2026-12-19T23:00", "2026-12-20T05:00", "2026-12-20T23:00"]
    assert lowest(times, [3.0, 14.0, 9.5, 2.0], NOW) == 9.5
