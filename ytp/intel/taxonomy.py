"""Relevance rules. A video is kept only if it is clearly in Moonheart's niche, in English or Hindi,
and not one of the formats we never make. Everything else is counted and discarded, never stored.

Category keys match ytp.schemas.Category so research can use the numbers directly.
"""
from __future__ import annotations

import re

LABELS = {
    "space": "Space & astronomy",
    "earth_weather": "Earth, weather & disasters",
    "physics": "Physics & energy",
    "chemistry": "Chemistry & materials",
    "technology": "Technology & gadgets inside",
    "internet_computing": "Internet, computers & AI",
    "engineering": "Engineering & machines",
    "biology_nature": "Animals, life & nature",
    "human_body": "Human body & brain",
    "everyday_life": "Everyday science",
    "history_of_science": "Inventions & history of science",
}

# keyword -> weight. Title hits count double; tags count once.
KEYWORDS: dict[str, list[str]] = {
    "space": ["space", "planet", "galaxy", "black hole", "universe", "nasa", "isro", "astronaut", "rocket",
              "mars", "jupiter", "saturn", "asteroid", "comet", "telescope", "solar system", "orbit", "nebula",
              "supernova", "moon", "moon landing", "spacex", "exoplanet", "cosmos", "big bang", "star",
              "अंतरिक्ष", "ब्रह्मांड", "ग्रह", "तारा", "चंद्रमा", "सूर्य", "ब्लैक होल", "नासा", "इसरो"],
    "earth_weather": ["volcano", "earthquake", "tsunami", "hurricane", "cyclone", "tornado", "lightning",
                      "weather", "climate", "ocean", "glacier", "desert", "river", "monsoon", "plate tectonics",
                      "earth's core", "cloud", "rain", "flood", "ज्वालामुखी", "भूकंप", "मौसम", "पृथ्वी", "समुद्र"],
    "physics": ["physics", "quantum", "gravity", "relativity", "atom", "electricity", "magnet", "light speed",
                "speed of light", "energy", "nuclear", "radiation", "laser", "sound wave", "time travel",
                "particle", "einstein", "newton", "thermodynamics", "भौतिकी", "गुरुत्वाकर्षण", "परमाणु", "ऊर्जा"],
    "chemistry": ["chemistry", "chemical", "element", "periodic table", "reaction", "molecule", "acid",
                  "metal", "glass", "plastic", "explosive", "crystal", "rust", "रसायन", "तत्व"],
    "technology": ["how it works", "smartphone", "phone works", "battery", "chip", "semiconductor", "camera",
                   "touchscreen", "microwave", "refrigerator", "gps", "wifi", "bluetooth", "5g", "led",
                   "solar panel", "electric car", "ev battery", "तकनीक", "टेक्नोलॉजी"],
    "internet_computing": ["internet", "computer", "artificial intelligence", "ai ", "chatgpt", "algorithm",
                           "coding", "hacker", "cyber", "data center", "processor", "quantum computer",
                           "software", "robot", "इंटरनेट", "कंप्यूटर"],
    "engineering": ["engineering", "engine", "bridge", "skyscraper", "airplane", "aircraft", "jet", "train",
                    "ship", "submarine", "tunnel", "dam", "machine", "turbine", "factory", "how it's made",
                    "how is it made", "mega project", "construction", "इंजीनियरिंग", "मशीन"],
    "biology_nature": ["animal", "evolution", "dinosaur", "insect", "species", "dna", "gene", "cell",
                       "bacteria", "virus", "plant", "tree", "shark", "whale", "octopus", "bird", "fossil",
                       "wildlife", "nature", "जानवर", "जीव", "पौधे", "डायनासोर"],
    "human_body": ["human body", "brain", "sleep", "dream", "memory", "eyes", "heart beats", "blood",
                   "immune", "muscle", "bones", "why we", "psychology", "neuroscience", "शरीर", "दिमाग", "नींद"],
    "everyday_life": ["why does", "why do", "why is", "how does", "how do", "what happens if", "what if",
                      "everyday", "kitchen", "food science", "colour", "color", "fire", "ice", "water",
                      "क्यों", "कैसे", "क्या होगा"],
    "history_of_science": ["invention", "invented", "inventor", "history of", "ancient", "discovery",
                           "scientist", "who invented", "first ever", "आविष्कार", "इतिहास", "वैज्ञानिक"],
}

EXPLAINER = ["how", "why", "what", "explained", "explain", "science", "works", "facts", "truth",
             "कैसे", "क्यों", "क्या", "रहस्य", "विज्ञान"]

# Formats or subjects we never make; a title with any of these is discarded.
EXCLUDE = ["official video", "music video", "lyrics", "song", "trailer", "teaser", "gameplay", "minecraft",
           "fortnite", "gta", "free fire", "bgmi", "unboxing", "review", "price in", "sale", "deal",
           "live stream", "livestream", "cricket", "ipl", "match highlights", "election", "politics", "modi",
           "trump", "prank", "asmr", "nursery", "rhymes", "for kids", "cocomelon", "kids song", "earn money",
           "make money", "crypto", "stock market", "trading", "conspiracy", "flat earth", "horoscope",
           "astrology", "rashifal", "vastu", "giveaway", "reaction video", "vs ", "comparison"]

# YouTube's own categories we ignore outright: Film, Autos, Music, Pets(kids-heavy), Sports, Gaming,
# People & Blogs vlogs are allowed through keywords only; News & Politics, Comedy, Entertainment shows.
EXCLUDE_YT_CATEGORIES = {"1", "2", "10", "17", "20", "23", "25", "30", "43", "44"}
NICHE_YT_CATEGORIES = {"27", "28"}  # Education, Science & Technology

DEVANAGARI = re.compile(r"[\u0900-\u097F]")
LATIN = re.compile(r"[A-Za-z]")
_patterns: dict[str, list[tuple[re.Pattern, str]]] = {}


def _compiled(cat: str) -> list[tuple[re.Pattern, str]]:
    if cat not in _patterns:
        out = []
        for k in KEYWORDS[cat]:
            if DEVANAGARI.search(k):
                out.append((re.compile(re.escape(k)), k))
            else:
                out.append((re.compile(r"(?<![a-z])" + re.escape(k.strip()) + r"(?:s|es)?(?![a-z])"), k))
        _patterns[cat] = out
    return _patterns[cat]


def language(title: str, audio_lang: str | None, default_lang: str | None) -> str | None:
    """'en', 'hi' or None (other language: discarded)."""
    for code in (audio_lang, default_lang):
        if code:
            c = code.lower()[:2]
            if c in ("en", "hi"):
                return c
            if c not in ("zx", "un"):  # a declared other language
                return None
    dev, lat = len(DEVANAGARI.findall(title)), len(LATIN.findall(title))
    if dev >= 3 and dev >= lat * 0.3:
        return "hi"
    letters = sum(ch.isalpha() for ch in title)
    if letters and lat / letters > 0.85:
        return "en"
    return None


def classify(title: str, tags: list[str] | None, yt_category: str | None) -> tuple[str | None, str]:
    """Return (category, reason). category None means discard; reason says why."""
    t = " " + title.lower() + " "
    if yt_category in EXCLUDE_YT_CATEGORIES:
        return None, "off-niche YouTube category"
    for x in EXCLUDE:
        if x in t:
            return None, "format we never make"
    tag_text = " " + " ".join(tags or [])[:600].lower() + " "
    scores: dict[str, float] = {}
    for cat in KEYWORDS:
        sc = 0.0
        for pat, _ in _compiled(cat):
            if pat.search(t):
                sc += 2
            elif pat.search(tag_text):
                sc += 1
        if sc:
            scores[cat] = sc
    if not scores:
        return None, "not about science or technology"
    best = max(scores, key=lambda c: (scores[c], c != "everyday_life"))  # generic words lose ties
    need = 1 if yt_category in NICHE_YT_CATEGORIES else 2
    # "everyday_life" words (why/how) alone are too generic outside Education/Science channels
    if scores[best] < need or (best == "everyday_life" and yt_category not in NICHE_YT_CATEGORIES
                               and len(scores) == 1):
        return None, "not about science or technology"
    return best, "kept"


def is_explainer(title: str) -> bool:
    t = title.lower()
    return any(re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", t) if LATIN.search(w) else w in t
               for w in EXPLAINER)


# Search queries, rotated: every category is searched in English and Hindi about once a day.
QUERIES: list[tuple[str, str, str]] = [  # (category, language, query)
    ("space", "en", "space explained"), ("space", "en", "how big is the universe"),
    ("space", "hi", "अंतरिक्ष के रहस्य"),
    ("earth_weather", "en", "how volcanoes work"), ("earth_weather", "en", "why earthquakes happen"),
    ("earth_weather", "hi", "पृथ्वी के रहस्य"),
    ("physics", "en", "physics explained simply"), ("physics", "en", "quantum physics explained"),
    ("physics", "hi", "भौतिकी आसान भाषा में"),
    ("chemistry", "en", "chemistry explained"), ("chemistry", "hi", "रसायन विज्ञान रोचक तथ्य"),
    ("technology", "en", "how does it work technology"), ("technology", "en", "how smartphones work"),
    ("technology", "hi", "यह कैसे काम करता है"),
    ("internet_computing", "en", "how the internet works"), ("internet_computing", "en", "how ai works explained"),
    ("internet_computing", "hi", "इंटरनेट कैसे काम करता है"),
    ("engineering", "en", "engineering explained"), ("engineering", "en", "how it's made machine"),
    ("engineering", "hi", "इंजीनियरिंग कमाल"),
    ("biology_nature", "en", "evolution explained"), ("biology_nature", "en", "amazing animals science"),
    ("biology_nature", "hi", "जानवरों के रोचक तथ्य"),
    ("human_body", "en", "how the brain works"), ("human_body", "en", "human body explained"),
    ("human_body", "hi", "मानव शरीर के रहस्य"),
    ("everyday_life", "en", "why does it happen science"), ("everyday_life", "en", "what if science"),
    ("everyday_life", "hi", "ऐसा क्यों होता है विज्ञान"),
    ("history_of_science", "en", "history of inventions"), ("history_of_science", "en", "who invented"),
    ("history_of_science", "hi", "महान आविष्कार की कहानी"),
]

TREND_REGIONS = ["US", "IN", "GB", "CA", "AU", "PH", "NG", "PK", "AE", "SG"]
