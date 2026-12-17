"""Where AWS calls in.

  Telegram -> web -> queue (in order, once) -> worker -> table, in one transaction
  table stream -> sender -> Telegram
  one Step Functions run per chain: wait, check, wait, check, until the chain is over
  every evening: is it dangerously cold tonight?
"""

from __future__ import annotations

import hmac
import json
import logging
import os
from datetime import datetime
from zoneinfo import ZoneInfo

import boto3

log = logging.getLogger()
log.setLevel(logging.INFO)
INDIA = ZoneInfo("Asia/Kolkata")
TOWN = os.environ.get("TOWN", "pune")


def _load_secrets() -> None:
    """Keys live in Parameter Store and are read once per cold start."""
    prefix = os.environ.get("SECRETS")
    if not prefix:
        return
    found = boto3.client("ssm").get_parameters_by_path(Path=prefix, WithDecryption=True)["Parameters"]
    for parameter in found:
        os.environ.setdefault(parameter["Name"].rsplit("/", 1)[1], parameter["Value"])


_load_secrets()

from mangum import Mangum  # noqa: E402

from . import telegram, voice, weather  # noqa: E402
from .app import app, store  # noqa: E402
from .store import Missing  # noqa: E402
from .town import Sent, Town  # noqa: E402

web = Mangum(app, lifespan="off")


def now() -> datetime:
    return datetime.now(INDIA).replace(tzinfo=None)


def webhook(event: dict, _context) -> dict:
    """Takes a Telegram update and queues it. Answers fast so Telegram does not resend."""
    given = {k.lower(): v for k, v in event.get("headers", {}).items()}.get("x-telegram-bot-api-secret-token", "")
    expected = os.environ.get("TELEGRAM_SECRET", "")
    if not expected or not hmac.compare_digest(given, expected):
        return {"statusCode": 403}
    update = json.loads(event["body"])
    if telegram.Incoming.read(update):
        boto3.client("sqs").send_message(
            QueueUrl=os.environ["QUEUE"],
            MessageBody=json.dumps(update),
            MessageGroupId=TOWN,  # one neighbourhood is handled in order
            MessageDeduplicationId=str(update["update_id"]),
        )
    return {"statusCode": 200}


def _town() -> None:
    try:
        store.get(TOWN)
    except Missing:
        store.add(Town(TOWN))


def worker(event: dict, _context) -> None:
    bot = telegram.from_environment()
    _town()
    for record in event["Records"]:
        said = telegram.Incoming.read(json.loads(record["body"]))
        try:
            bot.typing(said.chat)
        except Exception:
            log.info("could not show typing")
        if said.voice:
            words = voice.transcribe(bot.voice(said.voice)) or ""
            said = telegram.Incoming(said.id, said.chat, said.name, words[:1000])
        town = store.change(TOWN, lambda t, s=said: telegram.handle(t, s, now()), once=said.id)
        if town:
            _watch(town)


def _watch(town: Town) -> None:
    """Starts one waiting run per live chain. Starting it twice does nothing."""
    machine = os.environ.get("CHAIN_MACHINE")
    if not machine:
        return
    steps = boto3.client("stepfunctions")
    for run in town.book.runs.values():
        if run.finished:
            continue
        try:
            steps.start_execution(
                stateMachineArn=machine, name=f"{town.id}-{run.id}", input=json.dumps({"town": town.id, "chain": run.id})
            )
        except steps.exceptions.ExecutionAlreadyExists:
            pass


def check(event: dict, _context) -> dict:
    """One look at a chain: remind, repair, and say how long to wait before the next look."""
    town = store.change(event["town"], lambda t: t.pass_time(now()))
    run = town.book.runs[event["chain"]]
    _watch(town)
    return {**event, "over": run.finished, "wait": 120 if town.book.cold_night else 300}


def send(event: dict, _context) -> dict:
    """Sends what the table stream says was queued. A failed message is retried alone."""
    bot = telegram.from_environment()
    failed = []
    for record in event["Records"]:
        item = record["dynamodb"].get("NewImage", {})
        if record["eventName"] != "INSERT" or not item["sk"]["S"].startswith("OUT#"):
            continue
        if not item["to"]["S"].lstrip("-").isdigit():
            continue  # somebody in a demo
        buttons = tuple(b["S"] for b in item.get("buttons", {}).get("L", []))
        try:
            bot.send(Sent(item["to"]["S"], item["text"]["S"], buttons))
        except Exception as problem:
            log.error("could not send: %s", problem)
            failed.append({"itemIdentifier": record["dynamodb"]["SequenceNumber"]})
            break  # keep the order
    return {"batchItemFailures": failed}


def evening(_event: dict, _context) -> dict:
    """Runs before dark. On a dangerously cold night, waits are shorter."""
    _town()
    lowest = weather.lowest_tonight(18.5204, 73.8567, now())

    def change(town: Town) -> list[Sent]:
        town.book.cold_night = lowest <= weather.COLD
        return town.look_for_chains(now())

    town = store.change(TOWN, change)
    _watch(town)
    log.info("lowest tonight %.1f, cold night %s", lowest, town.book.cold_night)
    return {"lowest": lowest, "cold": town.book.cold_night}
