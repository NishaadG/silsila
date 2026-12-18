import pytest

from silsila import voice


class Answer:
    def raise_for_status(self): ...

    def json(self):
        return {"text": " ek kambal hai "}


@pytest.fixture
def asked(monkeypatch):
    sent = []
    monkeypatch.delenv("VOICE_BUCKET", raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "test")
    monkeypatch.setattr(voice.httpx, "post", lambda _url, **given: sent.append(given["data"]) or Answer())
    return sent


@pytest.mark.parametrize("language", ["mr", "pa", "bn", "gu"])
def test_the_picked_language_is_passed_on(asked, language):
    assert voice.transcribe(b"sound", language) == "ek kambal hai"
    assert asked[0]["language"] == language
    assert asked[0]["prompt"] == voice.EXPECT[language]


@pytest.mark.parametrize("language", ["hi", "hinglish", "en", None])
def test_people_who_mix_hindi_and_english_are_not_forced_into_one(asked, language):
    voice.transcribe(b"sound", language)
    assert "language" not in asked[0]


def test_no_words_when_nothing_can_listen(monkeypatch):
    monkeypatch.delenv("VOICE_BUCKET", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert voice.transcribe(b"sound", "mr") is None
