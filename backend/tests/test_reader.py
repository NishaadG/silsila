import pytest

from silsila.domain import Kind
from silsila.reader import read

S, J, SH, B = Kind.SWEATER, Kind.JACKET, Kind.SHAWL, Kind.BLANKET

# message, intent, kind, size, missing
CASES = [
    ("beti ka sweater chhota ho gaya, 8 saal ki hai", "outgrown", S, "8", ()),
    ("बेटी का स्वेटर छोटा हो गया, आठ साल की है", "outgrown", S, "8", ()),
    ("My son's jacket is too small, he is 11 years old", "outgrown", J, "12", ()),
    ("bete ki jacket choti ho gayi", "outgrown", J, None, ("size",)),
    ("ek extra kambal hai", "offer", B, None, ()),
    ("एक कंबल देना है", "offer", B, None, ()),
    ("I have a spare jacket, size M", "offer", J, "M", ()),
    ("sweater de sakta hoon, size 10", "offer", S, "10", ()),
    ("purana sweater dena hai", "offer", S, None, ("size",)),
    ("i can give a shawl", "offer", SH, None, ()),
    ("kuch extra kapde hain", "offer", None, None, ("kind", "size")),
    ("mujhe kambal chahiye", "need", B, None, ()),
    ("मुझे जैकेट चाहिए, साइज L", "need", J, "L", ()),
    ("need a sweater for a 5 year old", "need", S, "6", ()),
    ("sweater nahi hai, das saal ka hai", "need", S, "10", ()),
    ("station ke paas ek aadmi so raha hai, kambal chahiye", "outside", B, None, ()),
    ("फुटपाथ पर दो लोग सो रहे हैं, ठंड है", "outside", B, None, ()),
    ("a kid is sleeping on the street, 6 years old, needs a sweater", "outside", S, "6", ()),
    ("haan", "yes", None, None, ()),
    ("हाँ जी", "yes", None, None, ()),
    ("ok theek hai", "yes", None, None, ()),
    ("nahi", "no", None, None, ()),
    ("नहीं", "no", None, None, ()),
    ("nahi chahiye", "no", None, None, ()),
    ("sorry, can't", "no", None, None, ()),
    ("mil gaya, shukriya", "received", None, None, ()),
    ("मिल गया", "received", None, None, ()),
    ("got it thanks!", "received", None, None, ()),
    ("fit nahi hua, size 12 chahiye", "problem", None, "12", ()),
    ("it doesn't fit", "problem", None, None, ("size",)),
    ("sweater phata hua hai", "problem", None, None, ()),
    ("stop", "stop", None, None, ()),
    ("message mat karo", "stop", None, None, ()),
    ("मैसेज मत करो", "stop", None, None, ()),
    ("kya hua?", "status", None, None, ()),
    ("good morning", "unclear", None, None, ()),
]


@pytest.mark.parametrize("message,intent,kind,size,missing", CASES)
def test_reading(message, intent, kind, size, missing):
    r = read(message)
    assert (r.intent, r.missing) == (intent, missing)
    if kind or intent in ("offer", "need", "outgrown", "outside"):
        assert r.kind == kind
    assert r.size == size


def test_an_adult_age_is_not_turned_into_a_size():
    assert read("sweater chahiye, 45 saal").missing == ("size",)


@pytest.mark.parametrize("text", ["woh aaya hi nahi", "abhi tak nahi mila", "it has not arrived", "वो आया ही नहीं"])
def test_still_waiting_is_not_dropping_out(text):
    assert read(text).intent == "status"
