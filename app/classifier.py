"""Work out WHY a student got a question wrong.

If GEMINI_API_KEY is set, the mistake is sent to Gemini, which answers in a
strict JSON format. Anything invalid (network error, bad JSON, unknown label)
falls back to transparent rule-based checks, so the app always works, even
offline and without a key.
"""

import json
import os
import re
from dataclasses import dataclass
from fractions import Fraction

import httpx

from .taxonomy import DOMAINS, ERROR_TYPES, tip_for

# Rough per-question budget on the digital SAT is ~95 s (Math) and ~71 s (R&W).
PACE_SECONDS = {"math": 95, "rw": 71}
SLOW_SECONDS = {"math": 150, "rw": 110}

# Off by a small whole factor (x vs 2x, x vs 6x) usually means the wrong quantity was solved for.
MISREAD_RATIOS = {Fraction(n) for n in range(2, 7)} | {Fraction(1, n) for n in range(2, 7)}

DOMAIN_KEYWORDS = {
    "geometry_trig": ["triangle", "circle", "angle", "radius", "area", "volume", "sin", "cos", "tan", "perimeter", "diameter"],
    "data_analysis": ["percent", "%", "probability", "mean", "median", "average", "ratio", "rate", "table", "survey", "sample"],
    "advanced_math": ["quadratic", "x^2", "x²", "exponential", "polynomial", "parabola", "f(x)", "vertex", "root"],
    "algebra": ["solve", "equation", "linear", "slope", "inequality", "system", "=", "x"],
    "conventions": ["punctuation", "comma", "semicolon", "grammar", "verb", "tense", "pronoun", "conventions"],
    "expression": ["transition", "rhetorical", "goal", "notes", "however", "therefore"],
    "craft_structure": ["word", "meaning", "most nearly", "purpose", "structure", "function", "text 2"],
    "info_ideas": ["main idea", "evidence", "claim", "support", "infer", "conclusion", "quotation", "graph"],
}


@dataclass(frozen=True)
class Diagnosis:
    error_type: str
    domain: str
    explanation: str
    tip: str
    source: str  # "ai" or "rules"


# ---------------------------------------------------------------- rules

def _to_number(text: str) -> Fraction | None:
    cleaned = text.strip().replace(" ", "").replace(",", "")
    if not re.fullmatch(r"-?\d+(\.\d+)?(/-?\d+(\.\d+)?)?", cleaned):
        return None
    try:
        return Fraction(cleaned)
    except (ValueError, ZeroDivisionError):
        return None


def guess_domain(section: str, question: str) -> str:
    text = question.lower()
    candidates = [d for d, (s, _) in DOMAINS.items() if s == section]
    best, best_hits = candidates[0], 0
    for domain in candidates:
        hits = sum(1 for word in DOMAIN_KEYWORDS.get(domain, []) if word in text)
        if hits > best_hits:
            best, best_hits = domain, hits
    return best


def classify_with_rules(section: str, domain: str | None, question: str, my_answer: str,
                        correct_answer: str, time_spent_sec: int | None,
                        confidence: str | None) -> Diagnosis:
    domain = domain or guess_domain(section, question)
    mine, right = _to_number(my_answer), _to_number(correct_answer)

    if time_spent_sec is not None and time_spent_sec >= SLOW_SECONDS[section]:
        error_type = "time_pressure"
        why = f"You spent {time_spent_sec} s, well above the ~{PACE_SECONDS[section]} s per question the SAT allows."
    elif mine and right and (mine / right) in MISREAD_RATIOS:
        error_type = "misread"
        why = f"Your answer {my_answer} is a simple multiple of {correct_answer}, which usually means you solved for a different quantity."
    elif mine is not None and right is not None and (
        mine == -right or (right != 0 and abs(mine - right) / abs(right) <= Fraction(1, 10))
    ):
        error_type = "careless"
        why = f"Your answer {my_answer} is very close to {correct_answer} (or has the opposite sign), so the method was likely right."
    elif confidence == "sure":
        error_type = "trap_answer"
        why = "You felt sure but were wrong, a classic sign of a tempting distractor."
    else:
        error_type = "concept_gap"
        why = "Your answer is far from the correct one, which points to a gap in the underlying idea."

    return Diagnosis(error_type=error_type, domain=domain,
                     explanation=f"{ERROR_TYPES[error_type]['meaning']} {why}",
                     tip=tip_for(error_type, domain), source="rules")


# ---------------------------------------------------------------- AI

PROMPT = """You are an SAT tutor. A student got a question wrong. Diagnose WHY.

Section: {section}
Domain given by student: {domain}
Question: {question}
Student's answer: {my_answer}
Correct answer: {correct_answer}
Time spent (seconds): {time}
Student confidence: {confidence}

Choose exactly one error_type from: {types}
Choose exactly one domain from: {domains}

Reply with JSON only, in this shape:
{{"error_type": "...", "domain": "...", "explanation": "2 short sentences for the student, specific to this question", "tip": "1 concrete action for next time"}}"""


def classify_with_ai(section: str, domain: str | None, question: str, my_answer: str,
                     correct_answer: str, time_spent_sec: int | None, confidence: str | None,
                     api_key: str, model: str, client: httpx.Client | None = None) -> Diagnosis | None:
    allowed_domains = [d for d, (s, _) in DOMAINS.items() if s == section]
    prompt = PROMPT.format(
        section=section, domain=domain or "unknown", question=question, my_answer=my_answer,
        correct_answer=correct_answer, time=time_spent_sec if time_spent_sec is not None else "unknown",
        confidence=confidence or "unknown", types=", ".join(ERROR_TYPES), domains=", ".join(allowed_domains),
    )
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2},
    }
    own_client = client is None
    client = client or httpx.Client(timeout=15)
    try:
        response = client.post(url, json=body, headers={"x-goog-api-key": api_key})
        response.raise_for_status()
        text = response.json()["candidates"][0]["content"]["parts"][0]["text"]
        data = json.loads(text)
        error_type, ai_domain = data["error_type"], data["domain"]
        explanation, tip = str(data["explanation"]).strip(), str(data["tip"]).strip()
        if error_type not in ERROR_TYPES or ai_domain not in allowed_domains or not explanation or not tip:
            return None
        return Diagnosis(error_type=error_type, domain=domain or ai_domain,
                         explanation=explanation[:600], tip=tip[:300], source="ai")
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
        return None
    finally:
        if own_client:
            client.close()


def diagnose(section: str, domain: str | None, question: str, my_answer: str, correct_answer: str,
             time_spent_sec: int | None, confidence: str | None,
             client: httpx.Client | None = None) -> Diagnosis:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if api_key:
        model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip()
        result = classify_with_ai(section, domain, question, my_answer, correct_answer,
                                  time_spent_sec, confidence, api_key, model, client)
        if result is not None:
            return result
    return classify_with_rules(section, domain, question, my_answer, correct_answer,
                               time_spent_sec, confidence)
