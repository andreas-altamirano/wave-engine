"""Tests for the Wave engine.

Run with: pytest -q
"""

import pytest

from wave_engine import (
    Action,
    Outcome,
    Rule,
    Wave,
    WaveEvaluator,
    match_action,
    match_all,
    match_any,
    match_context,
    match_context_equals,
    match_context_gt,
    match_destination_regex,
    match_system,
    load_rules_from_dict,
)


def test_no_rules_returns_routine():
    decision = WaveEvaluator().evaluate(Action(system="any", action="thing"))
    assert decision.wave == Wave.ROUTINE
    assert decision.outcome == Outcome.AUTO
    assert decision.matched_rules == []


def test_single_low_score_rule():
    ev = WaveEvaluator(rules=[
        Rule("baseline", match_system("slack"), score=5, reason="slack message"),
    ])
    decision = ev.evaluate(Action(system="slack", action="send"))
    # 5 points → still Wave.ROUTINE (under 20 threshold)
    assert decision.wave == Wave.ROUTINE
    assert decision.outcome == Outcome.AUTO
    assert "baseline" in decision.matched_rules


def test_threshold_boundary_score_20_logged():
    ev = WaveEvaluator(rules=[
        Rule("r", match_system("*"), score=20),
    ])
    decision = ev.evaluate(Action(system="any", action="thing"))
    assert decision.wave == Wave.LOGGED


def test_threshold_boundary_score_60_review():
    ev = WaveEvaluator(rules=[
        Rule("r", match_system("*"), score=60),
    ])
    decision = ev.evaluate(Action(system="any", action="thing"))
    assert decision.wave == Wave.REVIEW
    assert decision.outcome == Outcome.REVIEW


def test_min_wave_forces_floor():
    ev = WaveEvaluator(rules=[
        Rule("low_score_but_min_wave", match_system("stripe"),
             score=1, min_wave=Wave.REVIEW, reason="stripe is sensitive"),
    ])
    decision = ev.evaluate(Action(system="stripe", action="refund"))
    assert decision.wave == Wave.REVIEW
    assert decision.outcome == Outcome.REVIEW


def test_force_outcome_block_overrides():
    ev = WaveEvaluator(rules=[
        Rule("block_destructive", match_action("delete_*"),
             score=0, force_outcome=Outcome.BLOCK, reason="destructive"),
    ])
    decision = ev.evaluate(Action(system="github", action="delete_repo"))
    assert decision.outcome == Outcome.BLOCK
    assert decision.is_blocked


def test_match_system_glob():
    matcher = match_system("aws.*")
    assert matcher(Action(system="aws.ec2", action="x")) is True
    assert matcher(Action(system="gcp.compute", action="x")) is False


def test_match_context_gt():
    matcher = match_context_gt("amount", 100)
    assert matcher(Action(system="stripe", action="refund", context={"amount": 250})) is True
    assert matcher(Action(system="stripe", action="refund", context={"amount": 50})) is False
    assert matcher(Action(system="stripe", action="refund", context={})) is False


def test_match_destination_regex():
    matcher = match_destination_regex(r"@(?!acme\.com$)")
    assert matcher(Action("gmail", "send", destination="someone@external.com")) is True
    assert matcher(Action("gmail", "send", destination="bob@acme.com")) is False
    # no destination → no match
    assert matcher(Action("gmail", "send")) is False


def test_compose_match_all():
    matcher = match_all(match_system("stripe"), match_context_gt("amount", 100))
    yes = Action(system="stripe", action="refund", context={"amount": 500})
    no_system = Action(system="paypal", action="refund", context={"amount": 500})
    no_amount = Action(system="stripe", action="refund", context={"amount": 10})
    assert matcher(yes) is True
    assert matcher(no_system) is False
    assert matcher(no_amount) is False


def test_compose_match_any():
    matcher = match_any(match_system("aws"), match_system("gcp"))
    assert matcher(Action("aws", "x")) is True
    assert matcher(Action("gcp", "x")) is True
    assert matcher(Action("slack", "x")) is False


def test_multiple_rules_accumulate_score():
    ev = WaveEvaluator(rules=[
        Rule("r1", match_system("*"), score=15),
        Rule("r2", match_action("send"), score=15),
        Rule("r3", match_context_equals("env", "prod"), score=15),
    ])
    decision = ev.evaluate(Action(
        system="gmail", action="send", context={"env": "prod"}
    ))
    # 15 + 15 + 15 = 45 → Wave.EVALUATED (>=40)
    assert decision.wave == Wave.EVALUATED
    assert len(decision.matched_rules) == 3


def test_buggy_matcher_does_not_crash():
    def bad_matcher(action):
        raise RuntimeError("oops")
    ev = WaveEvaluator(rules=[
        Rule("buggy", bad_matcher, score=100),
        Rule("good", match_system("ok"), score=25),
    ])
    decision = ev.evaluate(Action(system="ok", action="x"))
    # buggy rule treated as no-match; good rule still fires
    assert "good" in decision.matched_rules
    assert "buggy" not in decision.matched_rules
    assert decision.wave == Wave.LOGGED


def test_decision_to_dict_serializable():
    import json
    ev = WaveEvaluator(rules=[
        Rule("r", match_system("slack"), score=25, reason="slack message"),
    ])
    decision = ev.evaluate(Action(system="slack", action="send"))
    d = decision.to_dict()
    # must be JSON-serializable
    s = json.dumps(d)
    assert "wave" in s
    assert d["wave"] == 2
    assert d["outcome"] == "auto"


def test_yaml_policy_loader_dict():
    policy = {
        "rules": [
            {
                "name": "high_value_refund",
                "match": {
                    "system": "stripe",
                    "action": "refund",
                    "context": {"amount": {"gt": 100}},
                },
                "score": 30,
                "min_wave": 4,
                "reason": "Refund over $100",
            },
            {
                "name": "external_email",
                "match": {
                    "system": "gmail",
                    "action": "send",
                    "destination_regex": r"@(?!acme\.com$)",
                },
                "score": 25,
                "reason": "External recipient",
            },
        ]
    }
    rules = load_rules_from_dict(policy)
    ev = WaveEvaluator(rules=rules)

    # high refund hits the min_wave floor
    d = ev.evaluate(Action(
        system="stripe", action="refund", context={"amount": 500}
    ))
    assert d.wave == Wave.REVIEW
    assert d.outcome == Outcome.REVIEW
    assert "high_value_refund" in d.matched_rules

    # low refund does not hit the min_wave floor
    d2 = ev.evaluate(Action(
        system="stripe", action="refund", context={"amount": 5}
    ))
    assert d2.wave == Wave.ROUTINE

    # external email scores 25 → Wave.LOGGED, auto
    d3 = ev.evaluate(Action(
        system="gmail", action="send", destination="bob@external.com"
    ))
    assert d3.wave == Wave.LOGGED
    assert d3.outcome == Outcome.AUTO


def test_evaluator_is_threadsafe_in_principle():
    # Same evaluator can be called from many threads without issue.
    # We test the simpler property: repeated evaluation is deterministic.
    ev = WaveEvaluator(rules=[
        Rule("r", match_system("slack"), score=25),
    ])
    action = Action(system="slack", action="send")
    decisions = [ev.evaluate(action) for _ in range(100)]
    assert all(d.wave == Wave.LOGGED for d in decisions)
    assert all(d.matched_rules == ["r"] for d in decisions)
