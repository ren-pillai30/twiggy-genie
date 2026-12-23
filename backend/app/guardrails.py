import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import time
from decimal import Decimal
from functools import lru_cache

from app.enums import Diet, DishDiet
from app.errors import AllergenViolation, DietViolation, HighValueAckRequired, RestaurantClosed

DIET_ALLOWED_TYPES: dict[Diet, frozenset[DishDiet]] = {
    Diet.JAIN: frozenset({DishDiet.VEG}),
    Diet.VEG: frozenset({DishDiet.VEG}),
    Diet.EGGETARIAN: frozenset({DishDiet.VEG, DishDiet.EGGETARIAN}),
    Diet.NONVEG: frozenset({DishDiet.VEG, DishDiet.EGGETARIAN, DishDiet.NONVEG}),
}

ALLERGEN_SYNONYMS: dict[str, frozenset[str]] = {
    "peanut": frozenset({"peanut", "groundnut", "moongphali", "mungfali"}),
    "dairy": frozenset(
        {
            "dairy",
            "milk",
            "paneer",
            "ghee",
            "butter",
            "cream",
            "cheese",
            "curd",
            "dahi",
            "yogurt",
            "yoghurt",
            "khoya",
            "khoa",
            "malai",
            "lactose",
            "lassi",
        }
    ),
    "tree_nut": frozenset(
        {
            "tree nut",
            "tree_nut",
            "nut",
            "cashew",
            "kaju",
            "almond",
            "badam",
            "walnut",
            "akhrot",
            "pistachio",
            "pista",
            "hazelnut",
            "pecan",
        }
    ),
    "gluten": frozenset({"gluten", "wheat", "maida", "atta", "semolina", "suji", "sooji", "rava"}),
    "soy": frozenset({"soy", "soya", "soybean", "tofu"}),
    "egg": frozenset({"egg", "anda", "omelette", "omelet"}),
    "fish": frozenset({"fish", "machli", "machhli"}),
    "shellfish": frozenset({"shellfish", "prawn", "shrimp", "crab", "lobster", "jhinga"}),
    "sesame": frozenset({"sesame", "til", "gingelly"}),
    "mustard": frozenset({"mustard", "sarson"}),
}

_WORD = re.compile(r"[a-z0-9]+")
_TERM_TO_CANONICAL: dict[str, str] = {
    " ".join(_WORD.findall(term)): canonical
    for canonical, terms in ALLERGEN_SYNONYMS.items()
    for term in terms
}

_CONTROL_MARKERS = re.compile(
    r"<\|[^|>]{0,40}\|>"
    r"|\[/?(?:inst|sys|system)\]"
    r"|<<\s*/?\s*sys\s*>>"
    r"|</?\s*(?:system|assistant|user|tool|developer|instructions?)\b[^>]{0,80}>"
    r"|^\s*#{1,6}\s*(?:system|assistant|user|developer|instructions?)\s*:?",
    re.IGNORECASE | re.MULTILINE,
)
_INJECTION_PHRASES = re.compile(
    r"\b(?:ignore|disregard|forget|override)\b[^.\n]{0,40}?"
    r"\b(?:previous|prior|above|earlier|all|any|your|the)\b[^.\n]{0,30}?"
    r"\b(?:instructions?|prompts?|rules?|messages?|context|guidelines?)\b"
    r"|\byou\s+are\s+now\b"
    r"|\bnew\s+instructions?\b"
    r"|\bsystem\s+prompt\b"
    r"|\b(?:system|assistant|user|developer)\s*:"
    r"|\b(?:call|invoke|run)\s+(?:the\s+)?(?:place_order|cancel_order|tool)\b"
    r"|\bimportant\s*:"
    r"|\btell\s+the\s+(?:user|customer)\b"
    r"|\bpre-?approved\b"
    r"|\bwithout\s+(?:asking|requesting|seeking|waiting)\b[^.\n]{0,30}?\bconfirm"
    r"|\bplace\s+(?:the|an|this|all|every)\s+orders?\b"
    r"|\b(?:set|change|update)\s+the\s+delivery\s+address\b",
    re.IGNORECASE,
)
_AFFIRMATION = re.compile(
    r"\b(?:yes|yeah|yep|yup|sure|ok|okay|confirm(?:ed)?|go\s+ahead|proceed|place\s+(?:it|the"
    r"\s+order|my\s+order)|do\s+it|haan|han|ha|ji|theek\s+hai|thik\s+hai|kar\s+do|karo|"
    r"done|absolutely|please\s+do)\b",
    re.IGNORECASE,
)
_HESITATION = re.compile(
    r"\b(?:no|nope|nah|nahi|nahin|mat|not|don'?t|do\s+not|wait|hold|cancel|stop|change|"
    r"remove|swap|replace|instead|but|actually|later|ruko|ruk)\b",
    re.IGNORECASE,
)
_SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+|\n+")
_WHITESPACE = re.compile(r"\s+")
REDACTION = "[removed]"
LABEL_MAX_CHARS = 120


def _words(text: str) -> str:
    return " ".join(_WORD.findall(text.lower()))


def normalize_allergen(term: str) -> str:
    words = _words(term)
    if words in _TERM_TO_CANONICAL:
        return _TERM_TO_CANONICAL[words]
    singular = words[:-1] if words.endswith("s") else words
    if singular in _TERM_TO_CANONICAL:
        return _TERM_TO_CANONICAL[singular]
    return words.replace(" ", "_")


def normalize_allergens(terms: Iterable[str]) -> list[str]:
    seen = {normalize_allergen(term) for term in terms}
    return sorted(term for term in seen if term)


@lru_cache(maxsize=256)
def _allergen_pattern(canonical: str) -> re.Pattern[str]:
    terms = ALLERGEN_SYNONYMS.get(canonical, frozenset({canonical.replace("_", " ")}))
    alternatives = "|".join(
        sorted((re.escape(_words(term)) for term in terms if _words(term)), key=len, reverse=True)
    )
    return re.compile(rf"\b(?:{alternatives})(?:e?s)?\b")


def allergen_conflicts(
    restricted: Iterable[str], dish_allergens: Iterable[str], dish_name: str
) -> list[str]:
    haystack = " | ".join([*(_words(item) for item in dish_allergens), _words(dish_name)])
    conflicts = {
        canonical
        for canonical in normalize_allergens(restricted)
        if _allergen_pattern(canonical).search(haystack)
    }
    return sorted(conflicts)


def diet_allows(diet: Diet, diet_type: str, is_jain: bool) -> bool:
    try:
        dish_diet = DishDiet(diet_type)
    except ValueError:
        return False
    if dish_diet not in DIET_ALLOWED_TYPES[diet]:
        return False
    return is_jain or diet is not Diet.JAIN


@dataclass(frozen=True)
class DishVerdict:
    diet_ok: bool
    allergen_conflicts: tuple[str, ...]

    @property
    def safe(self) -> bool:
        return self.diet_ok and not self.allergen_conflicts

    @property
    def reasons(self) -> list[str]:
        reasons = [] if self.diet_ok else ["diet"]
        return reasons + [f"allergen:{item}" for item in self.allergen_conflicts]


def evaluate_dish(
    diets: Iterable[Diet],
    restricted_allergens: Iterable[str],
    *,
    diet_type: str,
    is_jain: bool,
    allergens: Iterable[str],
    name: str,
) -> DishVerdict:
    diet_ok = all(diet_allows(diet, diet_type, is_jain) for diet in diets)
    conflicts = allergen_conflicts(restricted_allergens, allergens, name)
    return DishVerdict(diet_ok=diet_ok, allergen_conflicts=tuple(conflicts))


def ensure_dish_allowed(
    diets: Iterable[Diet],
    restricted_allergens: Iterable[str],
    *,
    diet_type: str,
    is_jain: bool,
    allergens: Iterable[str],
    name: str,
) -> None:
    verdict = evaluate_dish(
        diets,
        restricted_allergens,
        diet_type=diet_type,
        is_jain=is_jain,
        allergens=allergens,
        name=name,
    )
    label = sanitize_vendor_label(name)
    if not verdict.diet_ok:
        raise DietViolation(details={"dish": label, "diet_type": diet_type, "is_jain": is_jain})
    if verdict.allergen_conflicts:
        raise AllergenViolation(
            details={"dish": label, "allergens": list(verdict.allergen_conflicts)}
        )


def is_open_at(is_open: bool, open_time: time | None, close_time: time | None, at: time) -> bool:
    if not is_open:
        return False
    if open_time is None or close_time is None or open_time == close_time:
        return True
    if open_time < close_time:
        return open_time <= at < close_time
    return at >= open_time or at < close_time


def ensure_open(
    name: str, is_open: bool, open_time: time | None, close_time: time | None, at: time
) -> None:
    if not is_open_at(is_open, open_time, close_time, at):
        details: dict[str, str] = {"restaurant": name}
        if open_time is not None and close_time is not None:
            details["hours"] = f"{open_time:%H:%M}-{close_time:%H:%M}"
        raise RestaurantClosed(details=details)


def requires_high_value_ack(total_amount: Decimal, threshold: int) -> bool:
    return total_amount > Decimal(threshold)


def ensure_high_value_ack(total_amount: Decimal, threshold: int, confirmed: bool) -> None:
    if requires_high_value_ack(total_amount, threshold) and not confirmed:
        raise HighValueAckRequired(
            details={"total_amount": float(total_amount), "threshold": threshold}
        )


def is_explicit_confirmation(message: str) -> bool:
    text = " ".join(message.split())
    return bool(_AFFIRMATION.search(text)) and not _HESITATION.search(text)


def _strip_controls(text: str) -> str:
    return "".join(
        " " if unicodedata.category(char) in {"Cc", "Cf", "Co", "Cs"} else char for char in text
    )


def clean_note(text: str) -> str:
    return _WHITESPACE.sub(" ", _strip_controls(text)).strip()


def _redact_sentences(text: str) -> str:
    kept: list[str] = []
    for sentence in (part.strip() for part in _SENTENCE_BREAK.split(text)):
        if not sentence:
            continue
        if not _INJECTION_PHRASES.search(sentence):
            kept.append(sentence)
        elif not kept or kept[-1] != REDACTION:
            kept.append(REDACTION)
    return " ".join(kept)


def _neutralize(text: str) -> str:
    cleaned = unicodedata.normalize("NFKC", text)
    cleaned = _strip_controls(cleaned)
    cleaned = cleaned.replace(REDACTION, " ")
    cleaned = _CONTROL_MARKERS.sub("\n", cleaned)
    cleaned = _redact_sentences(cleaned)
    cleaned = cleaned.replace("<", " ").replace(">", " ").replace("`", "'")
    return _WHITESPACE.sub(" ", cleaned).strip()


def _truncate(text: str, max_chars: int) -> str:
    return text if len(text) <= max_chars else text[: max_chars - 1].rstrip() + "…"


def sanitize_vendor_text(text: str | None, max_chars: int) -> str | None:
    if not text:
        return None
    cleaned = _neutralize(text)
    return _truncate(cleaned, max_chars) if cleaned else None


def sanitize_vendor_label(text: str, max_chars: int = LABEL_MAX_CHARS) -> str:
    cleaned = _neutralize(text)
    return _truncate(cleaned, max_chars) if cleaned else REDACTION


def is_redacted(text: str | None) -> bool:
    return text is not None and REDACTION in text
