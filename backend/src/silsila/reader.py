"""Reads simple Hindi, Hinglish and English messages without a model.

This is the safety net when every model is down. It only reports what it is sure of, and
lists what is missing instead of guessing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .domain import SIZED, SIZES, Kind

KINDS = {
    Kind.SWEATER: r"sweaters?|swetar|swater|cardigan|hoodie|sweatshirt|स्वेटर|स्वैटर",
    Kind.JACKET: r"jackets?|jaket|jacket|coats?|जैकेट|जाकेट|कोट",
    Kind.SHAWL: r"shawls?|shaal|shal|chadd?ar|शॉल|शाल|चादर",
    Kind.BLANKET: r"blankets?|kamb(?:a|)l|razai|rajai|quilt|कंबल|कम्बल|रजाई|रज़ाई",
}
NUMBERS = {
    "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6, "che": 6, "saat": 7,
    "aath": 8, "nau": 9, "das": 10, "gyarah": 11, "barah": 12, "terah": 13, "chaudah": 14,
    "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6, "छः": 6, "सात": 7, "आठ": 8, "नौ": 9,
    "दस": 10, "ग्यारह": 11, "बारह": 12, "तेरह": 13, "चौदह": 14,
    "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
}
DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
AGE_WORDS = r"saal|sal|year|years|yrs?|yo|baras|साल|वर्ष|बरस"


def _has(pattern: str, text: str) -> bool:
    # \b does not work around Hindi vowel signs, so look for spaces and punctuation.
    return re.search(rf"(?:^|[\s,.!?।'\"-])(?:{pattern})(?=$|[\s,.!?।'\"-])", text) is not None


@dataclass(frozen=True)
class Reading:
    intent: str  # offer, need, outgrown, outside, yes, no, received, problem, stop, status, unclear
    kind: Kind | None = None
    size: str | None = None
    trouble: str | None = None
    missing: tuple[str, ...] = field(default_factory=tuple)


def size_for_age(age: int) -> str | None:
    """Children's sizes go up in twos, so odd ages take the size above."""
    if not 1 <= age <= 14:
        return None
    return str(age + age % 2)


def find_size(text: str) -> str | None:
    spelled = "|".join(sorted(NUMBERS, key=len, reverse=True))
    age = re.search(rf"(?:^|\s)(\d{{1,2}}|{spelled})\s*-?\s*(?:{AGE_WORDS})", text)
    if age:
        value = age.group(1)
        return size_for_age(int(value) if value.isdigit() else NUMBERS[value])
    sized = re.search(r"(?:size|साइज़|साइज)\s*(?:is|hai|:|-)?\s*(\d{1,2}|xxl|xl|l|m|s)(?=$|[\s,.!?।])", text)
    sized = sized or re.search(r"(?:^|\s)(\d{1,2}|xxl|xl|l|m|s)\s*(?:size|साइज़|साइज)", text)
    if sized:
        value = sized.group(1).upper()
        return value if value in SIZES else None
    if _has(r"xxl", text):
        return "XXL"
    if _has(r"xl|extra large", text):
        return "XL"
    for word, size in (("small", "S"), ("medium", "M"), ("large", "L")):
        if _has(word, text):
            return size
    return None


def find_meeting(message: str) -> tuple[str, str] | None:
    """A time and a place, such as "kal 6 baje, Garware bridge". Both or nothing."""
    text = re.sub(r"\s+", " ", message.translate(DIGITS)).strip(" .!?।")
    day = r"(?:(?:aaj|kal|today|tomorrow|आज|कल)\s*)?(?:(?:shaam|subah|raat|evening|morning|शाम|सुबह|रात)\s*(?:ko|को)?\s*)?"
    clock = r"(?:at\s*)?\d{1,2}(?:[:.]\d{2})?\s*(?:baje|bje|am|pm|o'?clock|बजे)"
    found = re.match(rf"({day}{clock}(?:\s*(?:today|tomorrow))?)\s*(?:,|par|pe|at|near|-)?\s+(\S.{{2,50}})$", text, re.I)
    if not found:
        return None
    place = re.sub(r"\s*(?:par|pe|mein|पर|में)(?:\s+(?:milte hain|milenge|मिलते हैं|मिलेंगे))?$", "", found.group(2), flags=re.I)
    return found.group(1).strip(), place.strip(" ,")


def find_kind(text: str) -> Kind | None:
    found = [kind for kind, words in KINDS.items() if _has(words, text)]
    return found[0] if len(found) == 1 else None


def read(message: str) -> Reading:
    text = re.sub(r"\s+", " ", message.translate(DIGITS).lower()).strip()
    kind, size = find_kind(text), find_size(text)

    if _has(r"stop|band karo|hata do|remove me|leave me|message mat|बंद करो|हटा दो|मैसेज मत", re.sub(r"bus[ -]?stop", "", text)):
        return Reading("stop")
    if _has(r"fit nahi\w*|nahi aa raha|doesn'?t fit|does not fit|too small for|chhota pad|chota pad|फिट नहीं|छोटा पड़", text):
        return Reading("problem", size=size, trouble="did_not_fit", missing=() if size else ("size",))
    if _has(r"phata|fata|phati|torn|dirty|ganda|toota|फटा|गंदा", text):
        return Reading("problem", trouble="bad_item")
    if re.search(r"(?:aaya|aayi|mila|mili) (?:hi )?nahi|nahi (?:aaya|aayi|mila|mili)|not (?:come|arrived)|(?:आया|आई|मिला|मिली) (?:ही )?नहीं|नहीं (?:आया|आई|मिला|मिली)", text):
        return Reading("status")  # still waiting, which is not the same as dropping out
    if _has(r"mil gaya|mil gayi|mil gya|de diya|de di hai|dediya|got it|handed over|gave it|received|दे दिया|दे दी है|aa gaya hai|मिल गया|मिल गई|मिल गयी", text):
        return Reading("received")

    outside = r"footpath|station|sadak|road|bahar so|sleeping outside|flyover|pul ke neeche|street|फुटपाथ|स्टेशन|सड़क|बाहर सो"
    if _has(outside, text) and _has(
        r"so raha|so rahi|so rahe|soya|soyi|thand|sleeping|cold|kaanp|shivering|सो रहा|सो रही|सो रहे|ठंड|कांप", text
    ):
        return with_item("outside", kind or Kind.BLANKET, size)
    if _has(r"chhota ho|chota ho|chhoti ho|choti ho|outgrown|outgrew|too small|छोटा हो|छोटी हो", text):
        return with_item("outgrown", kind, size)
    if _has(
        r"dena hai|de sakt\w+|dena chaht\w+|extra|spare|donate|give away|can give|faltu|देना है|दे सकत\S+|देना चाहत\S+|फालतू",
        text,
    ):
        return with_item("offer", kind, size)
    if _has(r"chahiye|chaiye|need|needs|zaroorat|zarurat|nahi hai|don'?t have|चाहिए|ज़रूरत|जरूरत|नहीं है", text):
        if not _has(r"nahi chahiye|नहीं चाहिए|don'?t need", text):
            return with_item("need", kind, size)
    if _has(r"nahi|nahin|no|nope|can'?t|cannot|nahi chahiye|नहीं|ना", text):
        return Reading("no")
    if _has(r"kahan tak|status|kya hua|what happened|my chain|kab|when|कहाँ तक|कहां तक|क्या हुआ|कब", text):
        return Reading("status")
    if _has(r"haan?|ha|han|yes|yep|ok|okay|theek hai|thik hai|sure|done|हाँ|हां|ठीक है|जी", text):
        return Reading("yes")
    return Reading("unclear", kind, size)


def with_item(intent: str, kind: Kind | None, size: str | None, trouble: str | None = None) -> Reading:
    missing = []
    if kind is None and not trouble:
        missing.append("kind")
    if size is None and (kind is None or kind in SIZED):
        missing.append("size")
    return Reading(intent, kind, size, trouble, tuple(missing))
