"""Every message Silsila sends. Hindi, Hinglish and English are here, the rest in more_words.py.

Messages to the other people in a chain always come from here, never from the model. The
model speaks only to the person who just wrote, so it cannot pass anybody's details on.
"""

from __future__ import annotations

import re

from .book import Book, Message
from .domain import Link
from .more_words import MEANS, MORE
from .reader import AGE_WORDS

LANGUAGES = ("hi", "hinglish", "en", *MORE)

KINDS = {
    "hi": {"sweater": "स्वेटर", "jacket": "जैकेट", "shawl": "शॉल", "blanket": "कंबल"},
    "hinglish": {"sweater": "sweater", "jacket": "jacket", "shawl": "shawl", "blanket": "kambal"},
    "en": {"sweater": "sweater", "jacket": "jacket", "shawl": "shawl", "blanket": "blanket"},
    **{language: words["kinds"] for language, words in MORE.items()},
}

# Hindi, Hinglish, English
TEXTS: dict[str, tuple[str, str, str]] = {
    # To the other people in a chain
    "join_gets_and_gives": (
        "{giver} {gets} दे सकते हैं, जो {subject_hi}ठीक आएगा। वो मिलने के बाद आपका {gives} {next} को जाएगा। पहले आपका आएगा, फिर आप देंगे। ठीक है?",
        "{giver} ke paas {gets} hai jo {subject_hg}fit aayega. Woh milne ke baad aapka {gives} {next} ko jaayega. Pehle aapka aayega, phir aap doge. Theek hai?",
        "{giver} has a {gets} that fits{subject_en}. Once it reaches you, your {gives} goes to {next}. Yours arrives first, then you give. Is that okay?",
    ),
    "join_gets": (
        "{giver} {gets} दे सकते हैं, जो {subject_hi}ठीक आएगा। बदले में कुछ नहीं देना है। ठीक है?",
        "{giver} ke paas {gets} hai jo {subject_hg}fit aayega. Badle mein kuch nahi dena. Theek hai?",
        "{giver} has a {gets} that fits{subject_en}. There is nothing to give back. Is that okay?",
    ),
    "join_gives": (
        "आपका {gives} {next} को ठीक आएगा। उसके बाद {after} और लोगों तक गर्म कपड़े पहुँचेंगे। दे सकते हैं?",
        "Aapka {gives} {next} ko fit aayega. Uske baad {after} aur logon tak garam kapde pahunchenge. De sakte ho?",
        "Your {gives} fits {next}. After that, {after} more people get something warm. Can you give it?",
    ),
    "join_gives_last": (
        "आपका {gives} {next} को ठीक आएगा। दे सकते हैं?",
        "Aapka {gives} {next} ko fit aayega. De sakte ho?",
        "Your {gives} fits {next}. Can you give it?",
    ),
    "go_meet": (
        "दोनों तैयार हैं। {next} {area} में हैं, लगभग {km} किमी दूर। मिलने का समय और जगह बताइए, मैं पूछ लूँगी।",
        "Dono ready hain. {next} {area} mein hain, lagbhag {km} km door. Kab aur kahan milna hai batao, main pooch lungi.",
        "You both said yes. {next} is in {area}, about {km} km away. Tell me a time and a place to meet and I will ask.",
    ),
    "go_meet_outside": (
        "सब तैयार हैं। वे {area} में हैं, लगभग {km} किमी दूर: {map}\n{contact} ने उन्हें देखा था और वहाँ मिलेंगे। मिलने का समय बताइए, मैं पूछ लूँगी।",
        "Sab ready hain. Woh {area} mein hain, lagbhag {km} km door: {map}\n{contact} ne unko dekha tha aur wahan milenge. Kab aur kahan milna hai batao, main pooch lungi.",
        "Everyone said yes. They are in {area}, about {km} km away: {map}\n{contact} saw them and will meet you there. Tell me a time and a place and I will ask.",
    ),
    "someone_is_coming": (
        "{giver} {gets} लेकर आएँगे। मिलने का समय तय होते ही बताऊँगी। मिल जाए तो \"मिल गया\" लिखिए।",
        "{giver} {gets} lekar aayenge. Time fix hote hi bataungi. Mil jaaye toh \"mil gaya\" likhna.",
        "{giver} is bringing the {gets}. I will tell you when the time is set. Once you have it, write \"got it\".",
    ),
    "meeting_suggested": (
        "{by} {when}, {place} पर मिल सकते हैं। ठीक है?",
        "{by} {when}, {place} par mil sakte hain. Theek hai?",
        "{by} can meet {when} at {place}. Does that work?",
    ),
    "meeting_agreed": (
        "तय हो गया: {when}, {place}।",
        "Pakka: {when}, {place}.",
        "It's set: {when}, {place}.",
    ),
    "did_it_arrive": (
        "क्या आपको मिल गया? मिल गया हो तो \"मिल गया\" लिखिए।",
        "Mil gaya kya? Mil gaya ho toh \"mil gaya\" likhna.",
        "Did it reach you? If it did, write \"got it\".",
    ),
    "reminder": (
        "बस याद दिला रही हूँ, आपके जवाब का इंतज़ार है। हाँ या ना?",
        "Bas yaad dila rahi hoon, aapke jawab ka wait hai. Haan ya na?",
        "A small reminder, we are waiting for your answer. Yes or no?",
    ),
    "still_there": (
        "आपसे एक बार और पूछ रही हूँ, क्योंकि आपके बाद और लोग इंतज़ार कर रहे हैं। क्या आप अब भी शामिल हैं? न हो पाए तो भी बता दीजिए, कोई बात नहीं।",
        "Ek baar aur pooch rahi hoon, kyunki aapke baad aur log wait kar rahe hain. Kya aap abhi bhi saath hain? Na ho paaye toh bhi bata do, koi baat nahi.",
        "I am asking once more, because others are waiting after you. Are you still able to take part? If not, just say so. That is all right.",
    ),
    "thank_you": (
        "{next} को मिल गया। शुक्रिया!",
        "{next} ko mil gaya. Shukriya!",
        "{next} has it now. Thank you!",
    ),
    "still_on_the_list": (
        "कोई बीच में रुक गया, इसलिए इस बार नहीं हो पाया। आप सूची में हैं, मैं और ढूँढ रही हूँ।",
        "Koi beech mein ruk gaya, isliye is baar nahi ho paaya. Aap list mein ho, main aur dhoondh rahi hoon.",
        "Someone dropped out, so it did not reach you this time. You are still on the list and I am looking again.",
    ),
    # To the person who wrote
    "offer_saved": (
        "{kind} लिख लिया। जिसे ठीक आएगा, मिलते ही बताऊँगी।",
        "{kind} note kar liya. Jisko fit aayega, milte hi bataungi.",
        "I have noted the {kind}. I will tell you as soon as I find who it fits.",
    ),
    "offer_saved_after": (
        "{kind} लिख लिया। पहले आपका आएगा, उसके बाद ही आप यह देंगे।",
        "{kind} note kar liya. Pehle aapka aayega, uske baad hi aap yeh doge.",
        "I have noted the {kind}. You only give it once yours has arrived.",
    ),
    "need_saved": (
        "{kind} की ज़रूरत लिख ली। मिलते ही बताऊँगी।",
        "{kind} ki zaroorat note kar li. Milte hi bataungi.",
        "I have noted that you need a {kind}. I will tell you as soon as I find one.",
    ),
    "outside_saved": (
        "{area} में एक व्यक्ति के लिए {kind} लिख लिया। उन्हें सबसे पहले रखूँगी। बात आपसे ही करूँगी।",
        "{area} mein ek insaan ke liye {kind} note kar liya. Unko sabse pehle rakhungi. Baat aapse hi karungi.",
        "I have noted a {kind} for someone in {area}. They go to the top of the list. I will message you, not them.",
    ),
    "agreed": (
        "शुक्रिया! दूसरे से भी पूछकर बताती हूँ।",
        "Shukriya! Doosre se bhi pooch kar batati hoon.",
        "Thank you! I will check with the other person and tell you.",
    ),
    "received": (
        "बहुत अच्छा! अब यह आपका है।",
        "Bahut badhiya! Ab yeh aapka hai.",
        "Lovely. It is yours now.",
    ),
    "received_now_give": (
        "बहुत अच्छा! अब आपकी बारी है, आपका {gives} {next} को जाएगा।",
        "Bahut badhiya! Ab aapki baari, aapka {gives} {next} ko jaayega.",
        "Lovely. Now it is your turn: your {gives} goes to {next}.",
    ),
    "asked_meeting": (
        "{when}, {place}। मैं पूछकर बताती हूँ।",
        "{when}, {place}. Main pooch kar batati hoon.",
        "{when}, {place}. I will ask and tell you.",
    ),
    "noted": (
        "कोई बात नहीं। मैं दूसरा रास्ता ढूँढ रही हूँ।",
        "Koi baat nahi. Main doosra raasta dhoondh rahi hoon.",
        "That's all right. I am finding another way.",
    ),
    "left": (
        "ठीक है, अब कोई संदेश नहीं आएगा। आपकी जानकारी हटा दी गई है।",
        "Theek hai, ab koi message nahi aayega. Aapki details hata di hain.",
        "All right, you will get no more messages. Your details have been removed.",
    ),
    "no_chain": (
        "अभी कोई जोड़ नहीं मिला। मिलते ही बताऊँगी।",
        "Abhi koi match nahi mila. Milte hi bataungi.",
        "There is no match yet. I will tell you as soon as there is.",
    ),
    "in_chain": (
        "{of} में से {done} लोगों तक पहुँच चुका है। आपसे पहले {before_you} और हैं।",
        "{of} mein se {done} logon tak pahunch chuka hai. Aapse pehle {before_you} aur hain.",
        "{done} of {of} handovers are done. {before_you} to go before yours.",
    ),
    "hello": (
        "नमस्ते! मैं सिलसिला हूँ। मैं गर्म कपड़े एक से दूसरे तक पहुँचाती हूँ: आपका पुराना किसी के काम आता है, किसी और का आपके।\n\nपहले अपनी लोकेशन भेज दीजिए, ताकि पास के लोग ढूँढ सकूँ। दूसरों को सिर्फ़ आपका नाम और इलाक़ा दिखता है। भाषा बदलने के लिए /language, बंद करने के लिए /stop लिखिए।",
        "Namaste! Main Silsila hoon. Garam kapde ek se doosre tak pahunchati hoon: aapka purana kisi ke kaam aata hai, kisi aur ka aapke.\n\nPehle apni location bhej do, taaki paas ke log dhoondh sakun. Doosron ko sirf aapka naam aur ilaaka dikhta hai. Language badalne ke liye /language, band karne ke liye /stop likho.",
        "Hello! I am Silsila. I pass warm clothes from one person to the next: your old one helps somebody, and somebody else's helps you.\n\nPlease send your location first, so I can look nearby. Others see only your name and rough area. To change the language write /language, and to leave write /stop.",
    ),
    "language_set": (
        "ठीक है, अब से हिन्दी में बात करूँगी। बदलने के लिए /language लिखिए।",
        "Theek hai, ab se Hinglish mein baat karungi. Badalne ke liye /language likho.",
        "All right, I will use English from now on. To change it, write /language.",
    ),
    "ask_size": ("कौन सा साइज़? बच्चा है तो उम्र बता दीजिए।", "Kaunsa size? Bachcha hai toh umar bata do.", "Which size? For a child, the age is enough."),
    "ask_old_size": (
        "और पुराना वाला किस साइज़ का है? आपका नया आने के बाद वह किसी और के काम आएगा।",
        "Aur purana wala kis size ka hai? Naya aane ke baad woh kisi aur ke kaam aayega.",
        "And what size is the old one? Once yours arrives, it can go to someone else.",
    ),
    "ask_kind": ("क्या चीज़ है: स्वेटर, जैकेट, शॉल या कंबल?", "Kya cheez hai: sweater, jacket, shawl ya kambal?", "What is it: a sweater, jacket, shawl or blanket?"),
    "ask_place": (
        "वे कहाँ हैं? लोकेशन भेज दीजिए। उनकी फ़ोटो मत लीजिए।",
        "Woh kahan hain? Location bhej do. Unki photo mat lena.",
        "Where are they? Please send the location. Please don't take their photo.",
    ),
    "ask_location": (
        "पहले अपनी लोकेशन भेज दीजिए, ताकि पास के लोग ढूँढ सकूँ।",
        "Pehle apni location bhej do, taaki paas ke log dhoondh sakun.",
        "Please send your location first, so I can look nearby.",
    ),
    "not_understood": (
        "माफ़ कीजिए, समझ नहीं आया। आपके पास कुछ देने को है, या कुछ चाहिए?",
        "Sorry, samajh nahi aaya. Aapke paas kuch dene ko hai, ya kuch chahiye?",
        "Sorry, I did not follow. Do you have something to give, or do you need something?",
    ),
    "nothing_open": (
        "अभी आपके लिए कोई सवाल बाकी नहीं है। कुछ देना है या चाहिए तो लिखिए।",
        "Abhi aapke liye kuch pending nahi hai. Kuch dena hai ya chahiye toh likho.",
        "Nothing is waiting on you right now. If you have something to give or need something, just write.",
    ),
    "wait_your_turn": (
        "अभी नहीं। पहले आपसे पहले वाला पूरा होगा, फिर आपकी बारी।",
        "Abhi nahi. Pehle aapse pehle wala poora hoga, phir aapki baari.",
        "Not yet. The handover before yours has to finish first.",
    ),
    "too_early": (
        "इसे अभी पूरा नहीं लिख सकती। पहले आपसे पहले वाले सब पूरे होंगे, और दोनों तरफ़ से हाँ चाहिए।",
        "Isko abhi done nahi likh sakti. Pehle aapse pehle wale poore honge, aur dono taraf se haan chahiye.",
        "I can't mark that as done yet. Everyone before you has to finish first, and both sides have to say yes.",
    ),
    "only_they_can_say": (
        "शुक्रिया! मिल गया या नहीं, यह सिर्फ़ {next} बता सकते हैं। मैं उनसे पूछ रही हूँ।",
        "Shukriya! Mil gaya ya nahi, yeh sirf {next} bata sakte hain. Main unse pooch rahi hoon.",
        "Thank you! Only {next} can confirm that it arrived, so I am asking them.",
    ),
}

HINGLISH = (
    r"hai|hain|ka|ki|ke|ko|mera|meri|mujhe|chahiye|chaiye|haan|nahi|nahin|aur|kya|mil|gaya|gayi|dena|beta|beti|"
    r"bacha|bachcha|theek|thik|kal|aaj|ho|purana|purani|chhota|chota|ek|do|bahut|thand|kambal|raha|rahi|" + AGE_WORDS
)


SCRIPTS = {"[\u0a00-\u0a7f]": "pa", "[\u0980-\u09ff]": "bn", "[\u0a80-\u0aff]": "gu"}
MARATHI = set(
    "आहे आहेत नाही मला पाहिजे आणि होय हवा हवं हवी हवे झालं झाला झाली झाले मिळालं मिळाला मिळाली माझ्या माझा माझं माझी "
    "माझ्याकडे तुमच्या नको मुलगा मुलाला मुलीला मुलीचं मुलाचं शकतो शकते लहान जुनं जुना आम्हाला उद्या बसत".split()
)
HINDI = set("है हैं नहीं का की के को मुझे चाहिए मेरे मेरी मेरा और हाँ हां गया गई कल साल".split())


def language_of(text: str, before: str = "hinglish") -> str:
    """The language somebody just wrote in. Short replies like "ok" keep the one before."""
    for script, language in SCRIPTS.items():
        if re.search(script, text):
            return language
    if re.search(r"[\u0900-\u097f]", text):
        # Hindi and Marathi share a script, so look for words only one of them has.
        words = set(re.findall(r"[\u0900-\u097f]+", text))
        if words & MARATHI:
            return "mr"
        return "mr" if before == "mr" and not words & HINDI else "hi"
    words = re.findall(r"[a-z']+", text.lower())
    hinglish = {"year", "years", "yrs", "yr", "yo"}
    if any(re.fullmatch(HINGLISH, w) and w not in hinglish for w in words):
        return "hinglish"
    return "en" if len(words) >= 3 else before


def say(key: str, language: str, **data) -> str:
    if language in MORE:
        text = MORE[language]["texts"][key]
    else:
        text = TEXTS[key][LANGUAGES.index(language if language in LANGUAGES else "hinglish")]
    text = text.format(**data)
    return text[0].upper() + text[1:]


def kind_word(kind: str, language: str) -> str:
    return KINDS.get(language, KINDS["hinglish"])[str(kind)]


def _name(book: Book, pid: str, language: str) -> str:
    if book.members[pid].contact:
        if language in MORE:
            return MORE[language]["outside"]
        return ("बाहर सो रहे एक व्यक्ति", "bahar so rahe ek insaan", "someone outside")[LANGUAGES.index(language)]
    return book.members[pid].person.name


def put(book: Book, message: Message) -> str:
    """The words for a message the book wants sent."""
    d = message.data
    lang = d["language"] if d["language"] in LANGUAGES else "hinglish"
    link: Link | None = d.get("link")
    words = {}
    if link:
        words = {
            "giver": _name(book, link.giver, lang),
            "next": _name(book, link.receiver, lang),
            "gets": kind_word(link.item.kind, lang),
            "km": f"{max(link.km, 0.1):.1f}",
        }
    if message.kind != "join_chain":
        by = {"by": _name(book, d["by"], lang)} if "by" in d else {}
        extra = {k: d[k] for k in ("area", "when", "place") if k in d}
        kind = message.kind
        if kind == "go_meet" and (contact := book.members[link.receiver].contact):
            # Nobody outside has an address, so the giver needs the spot itself.
            kind = "go_meet_outside"
            extra |= {"contact": _name(book, contact, lang), "map": f"https://maps.google.com/?q={d['lat']:.5f},{d['lon']:.5f}"}
        return say(kind, lang, **words, **by, **extra)

    gets, gives = d["gets"], d["gives"]
    run = book.runs[d["run"]]
    for_other = d["about"] != message.to
    words = {
        "subject_hi": "उन्हें " if for_other else "",
        "subject_hg": "unko " if for_other else "",
        "subject_en": " them" if for_other else "",
        "subject": MORE[lang]["them"] if for_other and lang in MORE else "",
    }
    if gets:
        words |= {"giver": _name(book, gets.giver, lang), "gets": kind_word(gets.item.kind, lang)}
    if gives:
        after = len(run.links) - run.links.index(gives) - 1
        words |= {"next": _name(book, gives.receiver, lang), "gives": kind_word(gives.item.kind, lang), "after": after}
    if gets and gives:
        return say("join_gets_and_gives", lang, **words)
    if gets:
        return say("join_gets", lang, **words)
    return say("join_gives" if words["after"] else "join_gives_last", lang, **words)


BUTTONS = {
    "yes_no": (("हाँ", "नहीं"), ("Haan", "Nahi"), ("Yes", "No"), ("होय", "नाही"), ("ਹਾਂ", "ਨਹੀਂ"), ("হ্যাঁ", "না"), ("હા", "ના")),
    "got_it": (
        ("मिल गया", "फिट नहीं आ रहा"), ("Mil gaya", "Fit nahi aa raha"), ("Got it", "It doesn't fit"),
        ("मिळालं", "बसत नाही"), ("ਮਿਲ ਗਿਆ", "ਫਿੱਟ ਨਹੀਂ ਆ ਰਿਹਾ"), ("পেয়ে গেছি", "মাপে হচ্ছে না"), ("મળી ગયું", "બરાબર નથી આવતું"),
    ),
    "location": (
        ("लोकेशन भेजें",), ("Location bhejo",), ("Send location",),
        ("लोकेशन पाठवा",), ("ਲੋਕੇਸ਼ਨ ਭੇਜੋ",), ("লোকেশন পাঠান",), ("લોકેશન મોકલો",),
    ),
}  # fmt: skip
ASKS = {
    "join_chain": "yes_no", "reminder": "yes_no", "still_there": "yes_no", "meeting_suggested": "yes_no",
    "meeting_agreed": "got_it", "someone_is_coming": "got_it", "did_it_arrive": "got_it",
}  # fmt: skip


# What each person sees when choosing, in the order of LANGUAGES.
PICKS = dict(zip(("हिन्दी", "Hinglish", "English", "मराठी", "ਪੰਜਾਬੀ", "বাংলা", "ગુજરાતી"), LANGUAGES, strict=True))
WHICH_LANGUAGE = "Namaste! भाषा चुनिए · भाषा निवडा · ਭਾਸ਼ਾ ਚੁਣੋ · ভাষা বেছে নিন · ભાષા પસંદ કરો\n\nChoose your language:"


def meaning(text: str) -> str:
    """A button in any language, as the keyword reader knows it. Other text is left alone."""
    return MEANS.get(text.strip(" !.।"), text)


def buttons(book: Book, message: Message) -> tuple[str, ...]:
    """Quick answers to offer with a message."""
    which = ASKS.get(message.kind)
    link = message.data.get("link")
    if which == "got_it" and link and book.members[link.giver].reach == message.to:
        return ()  # the giver is not the one receiving
    lang = message.data["language"] if message.data["language"] in LANGUAGES else "hinglish"
    return BUTTONS[which][LANGUAGES.index(lang)] if which else ()
