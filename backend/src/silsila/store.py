"""Where neighbourhoods are kept.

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


class Memory:
    """For tests and local runs. Stores the saved form, so it behaves like the real one."""

    def __init__(self) -> None:
        self.towns: dict[str, bytes] = {}
        self.handled: set[tuple[str, str]] = set()
        self.outbox: list[Sent] = []

    def get(self, town_id: str) -> Town:
        if town_id not in self.towns:
            raise Missing(town_id)
        return load(self.towns[town_id])

    def add(self, town: Town, days: int | None = None) -> None:
        self.towns[town.id] = dump(town)

    def change(self, town_id: str, change: Change, once: str | None = None) -> Town | None:
        if once and (town_id, once) in self.handled:
            return None
        town = self.get(town_id)
        sent = change(town)
        self.towns[town_id] = dump(town)
        self.outbox += sent
        if once:
            self.handled.add((town_id, once))
        return town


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
