"""RT-05 - Step 1: clean and normalise feedback text.

This file is shared by training and prediction, so both see the same text.
It never changes the organiser's original CSV. It adds new columns only.
"""

import re

import pandas as pd

# ---------------------------------------------------------------- patterns
SPEAKER_TAG = re.compile(r"\b(agent|customer|cust|caller|rep|executive|advisor)\s*[:\-]", re.I)
URL = re.compile(r"https?://\S+|www\.\S+")
EMAIL = re.compile(r"\S+@\S+\.\S+")
PHONE = re.compile(r"\b(?:\+?91[\s-]?)?[6-9]\d{9}\b")
DIGITS = re.compile(r"\d+")
# a letter repeated 3 or more times: "coollll" -> "cooll"
REPEAT = re.compile(r"(.)\1{2,}")
SPACES = re.compile(r"\s+")
# keep latin letters and the Indian scripts that may appear in the data
KEEP = re.compile(r"[^a-z\u0900-\u097F\u0B80-\u0BFF\u0C00-\u0C7F\u0A80-\u0AFF ]")

# ------------------------------------------------- keyword flags for safety
# These words must never depend on the model being confident.
# We add them as extra tokens, so the TF-IDF model can use them too.
KEYWORDS = {
    "kwfoodsafety": [
        "expired", "expiry", "stale", "rotten", "rot", "fungus", "mould", "mold",
        "worm", "insect", "pest", "cockroach", "rat", "contamination", "contaminated",
        "foreign object", "glass piece", "stone", "hair in", "foul smell", "bad smell",
    ],
    "kwallergen": [
        "allergen", "allergy", "peanut", "gluten", "lactose", "ingredient",
        "label", "labelling", "non veg", "nonveg", "veg mark",
    ],
    "kwhygeine": [
        "dirty", "unclean", "hygiene", "washroom", "toilet", "garbage", "trash", "smelly",
    ],
    "kwmisconduct": [
        "rude", "misbehav", "abusive", "harass", "cheat", "shout", "argue", "insult", "threat",
    ],
    "kwcoldchain": [
        "freezer", "fridge", "refrigerat", "cold chain", "not cooling", "temperature",
        "melted", "ice cream", "dairy",
    ],
    "kwsafety": [
        "wet floor", "slippery", "wire", "wiring", "shock", "fire", "fell", "falling",
        "injur", "accident", "leak",
    ],
    "kwdelivery": [
        "delivery", "deliver", "late", "slot", "courier", "missing item", "wrong item",
    ],
    "kwbilling": [
        "billing", "bill", "queue", "counter", "cashier", "checkout", "double scan",
        "price mismatch", "overcharge",
    ],
}


# Map Unicode emojis observed in store feedback to text tokens before stripping
# non-Latin punctuation, so sentiment and urgency signals survive cleaning.
EMOJI_MAP = {
    "😡": "emojifury",
    "🤬": "emojifury",
    "😠": "emojifury",
    "😤": "emojifury",
    "🤢": "emojidisgust",
    "👎": "emojineg",
    "😞": "emojineg",
    "😒": "emojineg",
    "😢": "emojineg",
    "😱": "emojishock",
    "😳": "emojishock",
    "🙄": "emojineg",
    "😐": "emojineutral",
    "🤔": "emojineutral",
    "🔥": "emojipos",
    "❤": "emojipos",
    "👌": "emojipos",
    "👍": "emojipos",
    "😊": "emojipos",
    "😍": "emojipos",
    "🙏": "emojipos",
}


def _emoji_tokens(text: str) -> str:
    """Return deduplicated sentiment/urgency tokens for emojis present in raw text."""
    if not isinstance(text, str) or not text:
        return ""
    tokens = []
    seen = set()
    for ch in text:
        tok = EMOJI_MAP.get(ch)
        if tok and tok not in seen:
            seen.add(tok)
            tokens.append(tok)
    return " ".join(tokens)


def _flags(text: str) -> str:
    """Return the keyword flag tokens that the text matches."""
    found = []
    for flag, words in KEYWORDS.items():
        if any(w in text for w in words):
            found.append(flag)
    return " ".join(found)


def clean_text(text) -> str:
    """Lowercase, remove noise, keep words from all languages."""
    if not isinstance(text, str):
        return ""
    t = text.lower()
    t = SPEAKER_TAG.sub(" ", t)
    t = URL.sub(" ", t)
    t = EMAIL.sub(" ", t)
    t = PHONE.sub(" ", t)
    t = DIGITS.sub(" ", t)
    t = REPEAT.sub(r"\1\1", t)
    t = KEEP.sub(" ", t)
    t = SPACES.sub(" ", t).strip()
    return t


def model_text(text) -> str:
    """The exact string the model sees: cleaned text, emoji tokens, and safety flags."""
    c = clean_text(text)
    emo = _emoji_tokens(text)
    if not c and not emo:
        return "kwempty"
    flags = _flags(c)
    parts = [p for p in (c, emo, flags) if p]
    return " ".join(parts).strip()


def prepare(df: pd.DataFrame, text_col: str = "text") -> pd.DataFrame:
    """Add clean_text and model_text columns. Copy of the input, not in place."""
    out = df.copy()
    out["clean_text"] = out[text_col].apply(clean_text)
    out["model_text"] = out[text_col].apply(model_text)
    return out


if __name__ == "__main__":
    demo = [
        "F&V wastage adhigam, guavas azhugudhu",
        "AC not working since yesterday!!!",
        "Agent: namaskar, billing counter pe bahut bheed thi",
        "Freezer near dairy section not cooling",
    ]
    for d in demo:
        print(f"{d!r}\n  -> {model_text(d)!r}")
