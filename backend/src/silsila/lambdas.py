"""Where AWS calls in.

  Telegram -> web -> queue (in order, once) -> worker -> table, in one transaction
  table stream -> sender -> Telegram
  one Step Functions run per chain: wait, check, wait, check, until the chain is over
  every evening: for every town, is it dangerously cold tonight?
"""

from __future__ import annotations

import hmac
import json
import logging
import os
from dataclasses import replace
from datetime import datetime
from zoneinfo import ZoneInfo

import boto3

log = logging.getLogger()
log.setLevel(logging.INFO)
INDIA = ZoneInfo("Asia/Kolkata")
LOBBY = "lobby"  # for people who have not said where they are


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

from . import places, telegram, voice, weather  # noqa: E402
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
    if said := telegram.Incoming.read(update):
        boto3.client("sqs").send_message(
            QueueUrl=os.environ["QUEUE"],
            MessageBody=json.dumps(update),
            MessageGroupId=store.home(said.chat) or LOBBY,  # one town is handled in order
            MessageDeduplicationId=str(update["update_id"]),
        )
    return {"statusCode": 200}


def worker(event: dict, _context) -> None:
    bot = telegram.from_environment()
    for record in event["Records"]:
        said = telegram.Incoming.read(json.loads(record["body"]))
        try:
            bot.typing(said.chat)
        except Exception:
            log.info("could not show typing")
        if said.voice:
            words = voice.transcribe(bot.voice(said.voice), store.language(said.chat)) or ""
            said = replace(said, text=words[:1000], voice=None)
        town = _deliver(said)
        if town:
            _watch(town)


def _deliver(said: telegram.Incoming) -> Town | None:
    """Hands a message to the right town. A location from a new district moves the person there."""
    if language := telegram.picked(said):
        store.choose_language(said.chat, language)
    said = replace(said, language=language or store.language(said.chat))
    home = store.home(said.chat)
    if said.at is None:
        return _handle(home or LOBBY, said)
    place = places.look_up(*said.at)
    said = replace(said, area=place.area)
    if not place.town or (home and home != place.town and _must_stay(home, said.chat)):
        return _handle(home or LOBBY, said)
    store.open(place.town, *said.at)
    old = store.get(home).book.members.get(said.chat) if home and home != place.town else None
    town = _handle(place.town, said, old)
    if home != place.town:
        store.move(said.chat, place.town)
        if old:
            store.change(home, lambda t: t.send(t.book.stop(said.chat, now()), now()), once=f"{said.id}-left")
    return town


def _must_stay(home: str, chat: str) -> bool:
    """In the middle of a handover, or telling us where somebody else is."""
    book = store.get(home).book
    return bool(book.run_of(chat)) or book.unfinished.get(chat, ("",))[0] == "outside"


def _handle(town_id: str, said: telegram.Incoming, arriving=None) -> Town | None:
    def change(town: Town) -> list[Sent]:
        if arriving and not arriving.stopped:
            town.book.members.setdefault(said.chat, arriving)  # what they have and need comes along
        return telegram.handle(town, said, now())

    if town_id == LOBBY:
        try:
            store.get(LOBBY)
        except Missing:
            store.add(Town(LOBBY))
    town = store.change(town_id, change, once=said.id)
    member = town.book.members.get(said.chat) if town else None
    if member and member.stopped:
        store.move(said.chat, None)
    return town


def _watch(town: Town) -> None:
    """Starts one waiting run per live chain. Starting it twice does nothing."""
    machine = os.environ.get("CHAIN_MACHINE")
    if not machine:
        return
    steps = boto3.client("stepfunctions")
    began = {e.run: e.at for e in town.book.events if e.kind == "started"}
    for run in town.book.runs.values():
        if run.finished:
            continue
        try:
            steps.start_execution(
                stateMachineArn=machine,
                name=f"{town.id}-{run.id}-{began.get(run.id, datetime.min):%y%m%d%H%M%S}",
                input=json.dumps({"town": town.id, "chain": run.id}),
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


def towns(_event: dict, _context) -> list[dict]:
    """Every town somebody has written from. The evening run looks at each one."""
    return store.towns()


def evening(event: dict, _context) -> dict:
    """Runs for one town before dark. On a dangerously cold night, waits are shorter."""
    lowest = weather.lowest_tonight(event["lat"], event["lon"], now())

    def change(town: Town) -> list[Sent]:
        town.book.cold_night, town.book.lowest = lowest <= weather.COLD, lowest
        return town.look_for_chains(now())

    town = store.change(event["town"], change)
    _watch(town)
    log.info("%s: lowest tonight %.1f, cold night %s", town.id, lowest, town.book.cold_night)
    return {"town": town.id, "lowest": lowest, "cold": town.book.cold_night}
