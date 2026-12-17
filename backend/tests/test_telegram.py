import json

import boto3
import httpx
import pytest
from moto import mock_aws
from test_book import NOW
from test_store import table

from silsila.telegram import Incoming, Telegram, handle
from silsila.town import Sent, Town

DECCAN = {"latitude": 18.5167, "longitude": 73.8411}


def update(n, chat, text=None, location=None, name="Asha", **extra):
    message = {"chat": {"id": chat, "type": "private"}, "from": {"first_name": name}, **extra}
    if text:
        message["text"] = text
    if location:
        message["location"] = location
    return {"update_id": n, "message": message}


def tell(town, chat, text=None, location=None, name="Asha"):
    return handle(town, Incoming.read(update(1, chat, text, location, name)), NOW, [])


def test_the_first_question_is_where_they_are():
    town = Town("t")
    sent = tell(town, 1, "ek kambal hai")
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


def test_stop_deletes_the_chat_when_saved():
    from silsila.town import dump, load

    town = Town("t")
    tell(town, 1, location=DECCAN)
    tell(town, 1, "ek extra kambal hai")
    tell(town, 1, "stop")
    again = load(dump(town))
    assert "1" not in again.chats and again.book.members["1"].person.name == "Someone"


@mock_aws
def test_from_webhook_to_outgoing_message(monkeypatch):
    for name, value in {
        "AWS_ACCESS_KEY_ID": "testing", "AWS_SECRET_ACCESS_KEY": "testing", "AWS_DEFAULT_REGION": "ap-south-1",
        "TELEGRAM_SECRET": "s3cret", "TELEGRAM_TOKEN": "1:x",
    }.items():  # fmt: skip
        monkeypatch.setenv(name, value)
    for name in ("GEMINI_API_KEY", "GROQ_API_KEY", "BEDROCK_MODEL"):
        monkeypatch.delenv(name, raising=False)
    db = table()
    sqs = boto3.client("sqs")
    queue = sqs.create_queue(QueueName="q.fifo", Attributes={"FifoQueue": "true"})["QueueUrl"]
    monkeypatch.setenv("QUEUE", queue)
    from silsila import lambdas
    from silsila.store import Dynamo

    monkeypatch.setattr(lambdas, "store", Dynamo("silsila", db))
    said = []
    monkeypatch.setattr(Telegram, "_call", lambda self, method, **body: said.append((method, body)))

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
    assert said[-1][0] == "sendMessage" and "Deccan" in said[-1][1]["text"]


def test_lowest_temperature_looks_only_at_tonight():
    from silsila.weather import lowest

    times = ["2026-12-19T06:00", "2026-12-19T23:00", "2026-12-20T05:00", "2026-12-20T23:00"]
    assert lowest(times, [3.0, 14.0, 9.5, 2.0], NOW) == 9.5
