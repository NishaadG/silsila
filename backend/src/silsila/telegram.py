"""Telegram in and out. Everything that decides anything lives in the town, not here."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, replace
from datetime import datetime

import httpx

from .agent import Brain
from .book import Member
from .desk import Desk
from .domain import Person
from .more_words import MORE
from .run import RuleBroken
from .town import Line, Sent, Town
from .words import BUTTONS, LANGUAGES, PICKS, WHICH_LANGUAGE, kind_word, say

log = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)  # it logs every URL, and ours hold the bot token

ABROAD = "Abhi Silsila sirf India mein chalta hai. Silsila only works in India for now."
SAVED = {
    "hi": "{area} लिख लिया। आपके पास देने को क्या है, या क्या चाहिए? बोलकर भी भेज सकते हैं।",
    "hinglish": "{area} note kar liya. Aapke paas dene ko kya hai, ya kya chahiye? Voice note bhi chalega.",
    "en": "Noted, {area}. What do you have to give, or what do you need? A voice note is fine too.",
    **{language: words["texts"]["saved"] for language, words in MORE.items()},
}


@dataclass(frozen=True)
class Incoming:
    """The parts of a Telegram update we use."""

    id: str
    chat: str
    name: str
    text: str = ""
    voice: str | None = None
    at: tuple[float, float] | None = None
    area: str = ""  # the rough area of `at`, or empty if it is outside India
    language: str | None = None  # the one they chose, if they have

    @classmethod
    def read(cls, update: dict) -> Incoming | None:
        message = update.get("message")
        if not message or message.get("chat", {}).get("type") != "private":
            return None
        spot = message.get("location")
        voice = message.get("voice")
        if voice and voice.get("duration", 0) > 60:
            voice = None
        return cls(
            id=str(update["update_id"]),
            chat=str(message["chat"]["id"]),
            name=(message.get("from", {}).get("first_name") or "Someone")[:30],
            text=(message.get("text") or "")[:1000],
            voice=voice["file_id"] if voice else None,
            at=(spot["latitude"], spot["longitude"]) if spot else None,
        )


def picked(said: Incoming) -> str | None:
    """The language button they just pressed."""
    return PICKS.get(said.text.strip())


def _hello(said: Incoming) -> Sent:
    language = said.language or "hinglish"
    return Sent(said.chat, say("hello", language), BUTTONS["location"][LANGUAGES.index(language)])


def handle(town: Town, said: Incoming, now: datetime, models: list[Brain] | None = None) -> list[Sent]:
    """One Telegram message, already turned into text if it was spoken."""
    member = town.book.members.get(said.chat)
    here = member is not None and not member.stopped
    if language := picked(said):
        if not here:
            return [_hello(replace(said, language=language))]
        town.book.members[said.chat] = replace(member, language=language, chose_language=True)
        return [Sent(said.chat, say("language_set", language))]
    if said.text.startswith(("/start", "/language")) or (not here and said.at is None and not said.language):
        return [Sent(said.chat, WHICH_LANGUAGE, tuple(PICKS))]
    if not here and said.at is None:
        return [_hello(said)]
    if said.text.startswith("/stop"):
        return town.hear(said.chat, "stop", now, [])
    if said.at and not said.area:
        return [Sent(said.chat, ABROAD)]
    if said.at:
        return _located(town, said, member, now)
    if not said.text.strip():
        return [Sent(said.chat, say("not_understood", member.language))]
    return town.hear(said.chat, said.text, now, models)


def _located(town: Town, said: Incoming, member: Member | None, now: datetime) -> list[Sent]:
    lat, lon = said.at
    area = said.area
    started = town.book.unfinished.get(said.chat)
    if member and not member.stopped and started and started[0] == "outside":
        # They were telling us about somebody else, so this is where that person is.
        del town.book.unfinished[said.chat]
        desk = Desk(town.book, said.chat, now)
        # Nobody's size is guessed. Without one we look for a blanket or a shawl, which fit anyone.
        kind = started[1] if started[1] in ("blanket", "shawl") else "blanket"
        desk.report_outside(kind, None, lat, lon, area, member.language)
        text = say("outside_saved", member.language, area=area, kind=kind_word(kind, member.language))
        town._write(said.chat, Line("assistant", text, now, "message"))
        return [Sent(said.chat, text), *town.look_for_chains(now)]

    language = said.language or (member.language if member else "hinglish")
    if member and town.book.run_of(said.chat):
        return [Sent(said.chat, say("nothing_open", language))]
    person = Person(said.chat, said.name, lat, lon)
    if member and not member.stopped:
        person = replace(member.person, lat=lat, lon=lon)
    try:
        town.book.save(Member(person, area, language, said.language is not None))
    except RuleBroken:
        return [Sent(said.chat, say("nothing_open", language))]
    return [Sent(said.chat, SAVED[language].format(area=area)), *town.look_for_chains(now)]


class Telegram:
    def __init__(self, token: str, http: httpx.Client | None = None):
        self._token = token
        self.http = http or httpx.Client(timeout=15)

    def _call(self, method: str, **body) -> dict:
        answer = self.http.post(f"https://api.telegram.org/bot{self._token}/{method}", json=body)
        if answer.status_code != 200:
            # Never log the URL: the token is in it.
            raise RuntimeError(f"Telegram refused {method}: {answer.status_code}")
        return answer.json()["result"]

    def send(self, message: Sent) -> None:
        body: dict = {"chat_id": message.to, "text": message.text, "link_preview_options": {"is_disabled": True}}
        if message.buttons:
            wants_location = message.buttons in BUTTONS["location"]
            keys = [{"text": b, **({"request_location": True} if wants_location else {})} for b in message.buttons]
            rows = [keys] if len(keys) <= 3 else [keys[i : i + 2] for i in range(0, len(keys), 2)]
            body["reply_markup"] = {"keyboard": rows, "resize_keyboard": True, "one_time_keyboard": True}
        else:
            body["reply_markup"] = {"remove_keyboard": True}
        self._call("sendMessage", **body)

    def typing(self, chat: str) -> None:
        self._call("sendChatAction", chat_id=chat, action="typing")

    def voice(self, file_id: str) -> bytes:
        path = self._call("getFile", file_id=file_id)["file_path"]
        answer = self.http.get(f"https://api.telegram.org/file/bot{self._token}/{path}")
        if answer.status_code != 200:
            raise RuntimeError(f"Telegram refused the voice note: {answer.status_code}")
        return answer.content


def from_environment() -> Telegram | None:
    token = os.environ.get("TELEGRAM_TOKEN")
    return Telegram(token) if token else None

