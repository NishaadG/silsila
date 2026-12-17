"""Where towns are kept.

A change is all or nothing. One DynamoDB transaction writes the new book, marks the incoming
message as handled, and queues everything to be sent. So:
  - two people accepting the same jacket at the same moment cannot both win: the second
    write sees an old version, reloads, and decides again
  - a message delivered twice is handled once
  - nothing is sent for a change that was not saved
"""

from __future__ import annotations

import gzip
import os
import time
from collections.abc import Callable
from typing import Protocol
from uuid import uuid4

from .town import Sent, Town, dump, load

DAY = 24 * 3600
Change = Callable[[Town], list[Sent]]


class Missing(KeyError):
    """No such neighbourhood."""


class Conflict(Exception):
    """Somebody else changed this neighbourhood first."""


class Store(Protocol):
    def get(self, town_id: str) -> Town: ...
    def add(self, town: Town, days: int | None = None) -> None: ...
    def change(self, town_id: str, change: Change, once: str | None = None) -> Town | None: ...
    def home(self, person: str) -> str | None: ...
    def move(self, person: str, town_id: str | None) -> None: ...
    def language(self, person: str) -> str | None: ...
    def choose_language(self, person: str, language: str) -> None: ...
    def open(self, town_id: str, lat: float, lon: float) -> None: ...
    def towns(self) -> list[dict]: ...


class Memory:
    """For tests and local runs. Stores the saved form, so it behaves like the real one."""

    def __init__(self) -> None:
        self.saved: dict[str, bytes] = {}
        self.handled: set[tuple[str, str]] = set()
        self.outbox: list[Sent] = []
        self.homes: dict[str, str] = {}
        self.languages: dict[str, str] = {}
        self.opened: dict[str, dict] = {}

    def get(self, town_id: str) -> Town:
        if town_id not in self.saved:
            raise Missing(town_id)
        return load(self.saved[town_id])

    def add(self, town: Town, days: int | None = None) -> None:
        self.saved[town.id] = dump(town)

    def change(self, town_id: str, change: Change, once: str | None = None) -> Town | None:
        if once and (town_id, once) in self.handled:
            return None
        town = self.get(town_id)
        sent = change(town)
        self.saved[town_id] = dump(town)
        self.outbox += sent
        if once:
            self.handled.add((town_id, once))
        return town

    def home(self, person: str) -> str | None:
        return self.homes.get(person)

    def move(self, person: str, town_id: str | None) -> None:
        if town_id:
            self.homes[person] = town_id
        else:
            self.homes.pop(person, None)
            self.languages.pop(person, None)

    def language(self, person: str) -> str | None:
        return self.languages.get(person)

    def choose_language(self, person: str, language: str) -> None:
        self.languages[person] = language

    def open(self, town_id: str, lat: float, lon: float) -> None:
        if town_id not in self.saved:
            self.add(Town(town_id))
        self.opened.setdefault(town_id, _spot(town_id, lat, lon))

    def towns(self) -> list[dict]:
        return list(self.opened.values())


class Dynamo:
    TRIES = 4

    def __init__(self, table: str, client=None) -> None:
        import boto3

        self.table = table
        self.db = client or boto3.client("dynamodb")

    @staticmethod
    def _key(town_id: str, part: str) -> dict:
        return {"pk": {"S": f"TOWN#{town_id}"}, "sk": {"S": part}}

    def _read(self, town_id: str) -> tuple[Town, int, dict]:
        item = self.db.get_item(TableName=self.table, Key=self._key(town_id, "BOOK"), ConsistentRead=True).get("Item")
        if not item or int(item.get("ttl", {"N": "99999999999"})["N"]) < time.time():
            raise Missing(town_id)
        return load(gzip.decompress(item["body"]["B"])), int(item["version"]["N"]), item

    def get(self, town_id: str) -> Town:
        return self._read(town_id)[0]

    def add(self, town: Town, days: int | None = None) -> None:
        item = {**self._key(town.id, "BOOK"), "version": {"N": "1"}, "body": {"B": gzip.compress(dump(town))}}
        if days:
            item["ttl"] = {"N": str(int(time.time()) + days * DAY)}
        self.db.put_item(TableName=self.table, Item=item, ConditionExpression="attribute_not_exists(pk)")

    def change(self, town_id: str, change: Change, once: str | None = None) -> Town | None:
        """Returns None if this message was already handled."""
        for attempt in range(self.TRIES):
            town, version, item = self._read(town_id)
            sent = change(town)
            writes = [
                {
                    "Put": {
                        "TableName": self.table,
                        "Item": {
                            **item,
                            "version": {"N": str(version + 1)},
                            "body": {"B": gzip.compress(dump(town))},
                        },
                        "ConditionExpression": "version = :seen",
                        "ExpressionAttributeValues": {":seen": {"N": str(version)}},
                    }
                }
            ]
            soon = {"N": str(int(time.time()) + 2 * DAY)}
            if once:
                writes.append(
                    {
                        "Put": {
                            "TableName": self.table,
                            "Item": {**self._key(town_id, f"SEEN#{once}"), "ttl": soon},
                            "ConditionExpression": "attribute_not_exists(pk)",
                        }
                    }
                )
            for to, text, buttons in _by_person(sent):
                out = {
                    **self._key(town_id, f"OUT#{time.time_ns()}-{uuid4().hex[:6]}"),
                    "ttl": soon,
                    "to": {"S": to},
                    "text": {"S": text},
                    "buttons": {"L": [{"S": b} for b in buttons]},
                }
                writes.append({"Put": {"TableName": self.table, "Item": out}})
            try:
                self.db.transact_write_items(TransactItems=writes)
                return town
            except self.db.exceptions.TransactionCanceledException as problem:
                reasons = [r.get("Code") for r in problem.response.get("CancellationReasons", [])]
                if once and len(reasons) > 1 and reasons[1] == "ConditionalCheckFailed":
                    return None
                time.sleep(0.05 * 2**attempt)
        raise Conflict(town_id)

    # Which town somebody is in, and which towns there are.

    @staticmethod
    def _person(person: str) -> dict:
        return {"pk": {"S": f"PERSON#{person}"}, "sk": {"S": "HOME"}}

    def _about(self, person: str, what: str) -> str | None:
        item = self.db.get_item(TableName=self.table, Key=self._person(person), ConsistentRead=True).get("Item", {})
        return item[what]["S"] if what in item else None

    def _note(self, person: str, what: str, value: str) -> None:
        self.db.update_item(
            TableName=self.table, Key=self._person(person), UpdateExpression="SET #what = :value",
            ExpressionAttributeNames={"#what": what}, ExpressionAttributeValues={":value": {"S": value}},
        )  # fmt: skip

    def home(self, person: str) -> str | None:
        return self._about(person, "town")

    def move(self, person: str, town_id: str | None) -> None:
        """Nothing about them is kept here once they have no town."""
        if town_id:
            self._note(person, "town", town_id)
        else:
            self.db.delete_item(TableName=self.table, Key=self._person(person))

    def language(self, person: str) -> str | None:
        return self._about(person, "language")

    def choose_language(self, person: str, language: str) -> None:
        self._note(person, "language", language)

    def open(self, town_id: str, lat: float, lon: float) -> None:
        """Starts a town the first time somebody from there writes."""
        try:
            self.add(Town(town_id))
        except self.db.exceptions.ConditionalCheckFailedException:
            pass
        spot = _spot(town_id, lat, lon)
        try:
            self.db.put_item(
                TableName=self.table,
                Item={
                    "pk": {"S": "TOWNS"}, "sk": {"S": town_id},
                    "lat": {"N": str(spot["lat"])}, "lon": {"N": str(spot["lon"])},
                },
                ConditionExpression="attribute_not_exists(pk)",
            )  # fmt: skip
        except self.db.exceptions.ConditionalCheckFailedException:
            pass

    def towns(self) -> list[dict]:
        pages = self.db.get_paginator("query").paginate(
            TableName=self.table, KeyConditionExpression="pk = :t", ExpressionAttributeValues={":t": {"S": "TOWNS"}}
        )
        return [
            {"town": i["sk"]["S"], "lat": float(i["lat"]["N"]), "lon": float(i["lon"]["N"])}
            for page in pages
            for i in page["Items"]
        ]


def _spot(town_id: str, lat: float, lon: float) -> dict:
    """Near enough for the weather, too rough to find anybody: one decimal is about 11 km."""
    return {"town": town_id, "lat": round(lat, 1), "lon": round(lon, 1)}


def _by_person(sent: list[Sent]) -> list[tuple[str, str, tuple[str, ...]]]:
    """One message per person, in the order things happened. The last question's buttons win."""
    joined: dict[str, tuple[list[str], tuple[str, ...]]] = {}
    for message in sent:
        texts, buttons = joined.get(message.to, ([], ()))
        joined[message.to] = ([*texts, message.text], message.buttons or buttons)
    return [(to, "\n\n".join(texts), buttons) for to, (texts, buttons) in joined.items()]


def open_store() -> Store:
    table = os.environ.get("TABLE")
    return Dynamo(table) if table else Memory()
