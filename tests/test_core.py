import json
from datetime import date

import httpx

from app.classifier import classify_with_ai, classify_with_rules, diagnose, guess_domain
from app.scheduler import after_review, first_review

D0 = date(2026, 12, 17)


# ---------------------------------------------------------------- scheduler

def test_new_mistake_comes_back_tomorrow():
    s = first_review(D0)
    assert s.due == date(2026, 12, 18) and s.stage == 0 and not s.mastered


def test_correct_reviews_grow_the_gap_until_mastered():
    s = first_review(D0)
    gaps = []
    day = s.due
    for _ in range(3):
        s = after_review(s, True, day)
        gaps.append((s.due - day).days)
        day = s.due
    assert gaps == [3, 7, 14]
    s = after_review(s, True, day)
    assert s.mastered and s.due is None


def test_a_miss_restarts_the_cycle_and_counts_a_lapse():
    s = after_review(first_review(D0), True, date(2026, 12, 18))
    s = after_review(s, False, date(2026, 12, 21))
    assert s.stage == 0 and s.due == date(2026, 12, 22) and s.lapses == 1


# ---------------------------------------------------------------- rule-based diagnosis

def rules(my, right, secs=None, conf="unsure", section="math", q="Solve for x", domain="algebra"):
    return classify_with_rules(section, domain, q, my, right, secs, conf)


def test_opposite_sign_is_careless():
    assert rules("-7", "7").error_type == "careless"


def test_close_number_is_careless():
    assert rules("33.5", "34").error_type == "careless"


def test_solving_for_x_instead_of_6x_is_misread():
    assert rules("5", "30").error_type == "misread"


def test_too_slow_is_time_pressure_even_if_close():
    assert rules("-7", "7", secs=200).error_type == "time_pressure"


def test_sure_but_wrong_choice_is_trap():
    assert rules("B", "C", conf="sure", section="rw", domain="conventions").error_type == "trap_answer"


def test_far_off_guess_is_concept_gap():
    d = rules("12pi", "36pi", conf="guess", domain="geometry_trig")
    assert d.error_type == "concept_gap" and "Geometry & Trigonometry" in d.tip


def test_domain_is_guessed_from_question_words():
    assert guess_domain("math", "A circle has radius 6. Find the area") == "geometry_trig"
    assert guess_domain("rw", "Which choice uses correct punctuation with a semicolon?") == "conventions"


# ---------------------------------------------------------------- AI diagnosis (Gemini mocked)

def gemini_client(payload, status=200):
    def handler(request: httpx.Request):
        assert request.headers["x-goog-api-key"] == "test-key"
        text = payload if isinstance(payload, str) else json.dumps(payload)
        return httpx.Response(status, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})
    return httpx.Client(transport=httpx.MockTransport(handler))


ARGS = ("math", None, "A $40 jacket is 15% off. Sale price?", "6", "34", 70, "unsure")


def test_valid_ai_answer_is_used():
    client = gemini_client({"error_type": "misread", "domain": "data_analysis",
                            "explanation": "You found the discount, not the sale price.",
                            "tip": "Re-read what the question asks for."})
    d = classify_with_ai(*ARGS, api_key="test-key", model="m", client=client)
    assert d.source == "ai" and d.error_type == "misread" and d.domain == "data_analysis"


def test_ai_with_unknown_label_is_rejected():
    client = gemini_client({"error_type": "bad_luck", "domain": "data_analysis", "explanation": "x", "tip": "y"})
    assert classify_with_ai(*ARGS, api_key="test-key", model="m", client=client) is None


def test_ai_with_wrong_section_domain_is_rejected():
    client = gemini_client({"error_type": "careless", "domain": "conventions", "explanation": "x", "tip": "y"})
    assert classify_with_ai(*ARGS, api_key="test-key", model="m", client=client) is None


def test_ai_failure_falls_back_to_rules(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    d = diagnose(*ARGS, client=gemini_client("not json", status=500))
    assert d.source == "rules"


def test_no_key_uses_rules(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert diagnose(*ARGS).source == "rules"
