from app.router import decision
from app.router.decision import TIERS, decide, is_answer_too_short, tier_up
from tests.fakes import COMPLEX_PROMPT, SIMPLE_PROMPT


def test_simple_prompt_routes_to_simple_tier():
    d = decide(SIMPLE_PROMPT)
    assert d.tier == "simple"
    assert d.classifier_tier == "simple"
    assert d.confidence > 0.55
    assert not d.low_confidence_bump


def test_complex_prompt_routes_to_complex_tier():
    d = decide(COMPLEX_PROMPT)
    assert d.tier == "complex"
    assert 0.5 < d.score <= 1.0


def test_decision_reports_score_confidence_and_top_features():
    d = decide("Write a Python function that checks whether a string is a palindrome.")
    assert d.tier in TIERS
    assert 0.0 <= d.score <= 1.0
    assert abs(sum(d.probabilities.values()) - 1.0) < 1e-3
    assert d.confidence == max(d.probabilities.values())
    assert 1 <= len(d.top_features) <= 3
    for f in d.top_features:
        assert {"name", "label", "value", "contribution"} <= set(f)
    assert "confidence" in d.reasoning


def _fake_scores(probabilities):
    def fake(prompt):
        predicted = max(probabilities, key=probabilities.get)
        features = {"char_length": 1.0}
        return {"predicted": predicted, "probabilities": probabilities, "features": features,
                "contributions": {"char_length": 0.4}}
    return fake


def test_low_confidence_routes_one_tier_up(monkeypatch):
    monkeypatch.setattr(decision, "score_prompt", _fake_scores({"simple": 0.45, "medium": 0.35, "complex": 0.20}))
    monkeypatch.setattr(decision, "top_features", lambda c, f, k=3: [
        {"name": "char_length", "label": "character length", "value": 1.0, "contribution": 0.4}])
    d = decide("anything", low_confidence=0.55)
    assert d.classifier_tier == "simple"
    assert d.tier == "medium"
    assert d.low_confidence_bump
    assert "one tier up" in d.reasoning


def test_confident_prediction_is_not_bumped(monkeypatch):
    monkeypatch.setattr(decision, "score_prompt", _fake_scores({"simple": 0.80, "medium": 0.15, "complex": 0.05}))
    monkeypatch.setattr(decision, "top_features", lambda c, f, k=3: [])
    d = decide("anything", low_confidence=0.55)
    assert d.tier == "simple" and not d.low_confidence_bump


def test_low_confidence_complex_stays_complex(monkeypatch):
    monkeypatch.setattr(decision, "score_prompt", _fake_scores({"simple": 0.2, "medium": 0.35, "complex": 0.45}))
    monkeypatch.setattr(decision, "top_features", lambda c, f, k=3: [])
    d = decide("anything", low_confidence=0.55)
    assert d.tier == "complex" and not d.low_confidence_bump


def test_score_weights():
    assert decision.SCORE_WEIGHTS == {"simple": 0.0, "medium": 0.5, "complex": 1.0}


def test_tier_up_and_short_answers():
    assert tier_up("simple") == "medium"
    assert tier_up("medium") == "complex"
    assert tier_up("complex") is None
    assert is_answer_too_short("", 5)
    assert is_answer_too_short("  ok  ", 5)
    assert not is_answer_too_short("Paris", 5)
