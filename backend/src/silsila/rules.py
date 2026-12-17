"""Every action with consequences is checked by Cedar here, whoever asked for it."""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache
from pathlib import Path

import cedarpy

AGENT = 'Agent::"silsila"'


@cache
def _policies() -> str:
    return (Path(__file__).parent / "policies.cedar").read_text(encoding="utf-8")


@dataclass(frozen=True)
class Ruling:
    who: str
    action: str
    about: str
    allowed: bool
    context: dict[str, bool]


class NotAllowed(Exception):
    def __init__(self, ruling: Ruling):
        super().__init__(f"{ruling.who} may not {ruling.action} on {ruling.about}")
        self.ruling = ruling


def person(person_id: str) -> str:
    return f'Person::"{person_id}"'


def decide(who: str, action: str, about: str, **context: bool) -> Ruling:
    request = {
        "principal": who,
        "action": f'Action::"{action}"',
        "resource": f'Thing::"{about}"',
        "context": context,
    }
    result = cedarpy.is_authorized(request, _policies(), [])
    return Ruling(who, action, about, result.decision == cedarpy.Decision.Allow, context)
