"""The Wave engine's rule system.

A Rule is a predicate-plus-effect: if some condition matches the action, apply
an effect to the running score. Rules are deterministic and ordered.

Effects can:
    - add a fixed amount to the score (positive raises risk)
    - set a minimum wave tier (force at least Wave N)
    - set an outcome directly (rare — usually used for BLOCK)

The default tier mapping converts cumulative score to a Wave tier:
    score >= 80 → CRITICAL (5)
    score >= 60 → REVIEW (4)
    score >= 40 → EVALUATED (3)
    score >= 20 → LOGGED (2)
    else       → ROUTINE (1)

You can override the mapping by passing tier_thresholds to the evaluator.
"""

from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from .types import Action, Decision, Outcome, Wave


# A matcher returns True if the action matches the rule's condition.
Matcher = Callable[[Action], bool]


@dataclass
class Rule:
    """A single evaluation rule.

    Fields:
        name: unique identifier for the rule (used in audit logs).
        matcher: callable that takes an Action and returns True if it applies.
        score: amount to add to the cumulative score when it matches.
        min_wave: if set, force the final wave to at least this tier.
        force_outcome: if set (Outcome.BLOCK usually), override the outcome.
        reason: short text shown in the Decision.reasoning when this rule fires.
    """
    name: str
    matcher: Matcher
    score: float = 0.0
    min_wave: Optional[Wave] = None
    force_outcome: Optional[str] = None
    reason: str = ""


# ----- Matcher constructors -----
# These build common matchers without forcing users to write lambdas.

def match_system(*patterns: str) -> Matcher:
    """Matches if action.system matches any of the glob patterns."""
    def _m(action: Action) -> bool:
        return any(fnmatch.fnmatchcase(action.system, p) for p in patterns)
    return _m


def match_action(*patterns: str) -> Matcher:
    """Matches if action.action matches any of the glob patterns."""
    def _m(action: Action) -> bool:
        return any(fnmatch.fnmatchcase(action.action, p) for p in patterns)
    return _m


def match_destination_regex(pattern: str) -> Matcher:
    """Matches if action.destination matches the regex (case-insensitive)."""
    rx = re.compile(pattern, re.IGNORECASE)
    def _m(action: Action) -> bool:
        return action.destination is not None and bool(rx.search(action.destination))
    return _m


def match_context(key: str, predicate: Callable[[Any], bool]) -> Matcher:
    """Matches if action.context[key] exists and predicate(value) is True."""
    def _m(action: Action) -> bool:
        return key in action.context and predicate(action.context[key])
    return _m


def match_context_equals(key: str, value: Any) -> Matcher:
    """Matches if action.context[key] equals value."""
    return match_context(key, lambda v: v == value)


def match_context_gt(key: str, threshold: float) -> Matcher:
    """Matches if action.context[key] is a number greater than threshold."""
    return match_context(key, lambda v: isinstance(v, (int, float)) and v > threshold)


def match_all(*matchers: Matcher) -> Matcher:
    """Logical AND of multiple matchers."""
    def _m(action: Action) -> bool:
        return all(m(action) for m in matchers)
    return _m


def match_any(*matchers: Matcher) -> Matcher:
    """Logical OR of multiple matchers."""
    def _m(action: Action) -> bool:
        return any(m(action) for m in matchers)
    return _m


# ----- The evaluator -----

DEFAULT_TIER_THRESHOLDS = {
    Wave.CRITICAL: 80,
    Wave.REVIEW: 60,
    Wave.EVALUATED: 40,
    Wave.LOGGED: 20,
}

DEFAULT_OUTCOME_FOR_WAVE = {
    Wave.ROUTINE: Outcome.AUTO,
    Wave.LOGGED: Outcome.AUTO,
    Wave.EVALUATED: Outcome.AUTO,
    Wave.REVIEW: Outcome.REVIEW,
    Wave.CRITICAL: Outcome.REVIEW,
}


@dataclass
class WaveEvaluator:
    """Evaluates actions against an ordered list of rules.

    Construct with a list of Rule objects, evaluate actions by calling
    .evaluate(action). The same evaluator is safe to call from multiple
    threads (rules are read-only after construction).
    """
    rules: List[Rule] = field(default_factory=list)
    tier_thresholds: Dict[Wave, float] = field(
        default_factory=lambda: dict(DEFAULT_TIER_THRESHOLDS)
    )
    outcome_for_wave: Dict[Wave, str] = field(
        default_factory=lambda: dict(DEFAULT_OUTCOME_FOR_WAVE)
    )

    def add_rule(self, rule: Rule) -> "WaveEvaluator":
        """Append a rule. Returns self for chaining."""
        self.rules.append(rule)
        return self

    def evaluate(self, action: Action) -> Decision:
        """Score an action against all rules and return a Decision."""
        score = 0.0
        matched: List[str] = []
        reasons: List[str] = []
        min_wave: Optional[Wave] = None
        forced_outcome: Optional[str] = None

        for rule in self.rules:
            try:
                hit = rule.matcher(action)
            except Exception:
                # A buggy matcher should not crash evaluation. Treat as no-match.
                hit = False
            if not hit:
                continue
            matched.append(rule.name)
            if rule.reason:
                reasons.append(rule.reason)
            score += rule.score
            if rule.min_wave is not None:
                if min_wave is None or rule.min_wave > min_wave:
                    min_wave = rule.min_wave
            if rule.force_outcome is not None:
                # Last-write-wins; BLOCK wins over REVIEW wins over AUTO via ordering.
                forced_outcome = rule.force_outcome

        # Map score → wave tier
        wave = self._score_to_wave(score)
        if min_wave is not None and min_wave > wave:
            wave = min_wave

        outcome = self.outcome_for_wave.get(wave, Outcome.AUTO)
        if forced_outcome is not None:
            outcome = forced_outcome

        reasoning = "; ".join(reasons) if reasons else f"score={score:.1f}, wave={int(wave)}"

        return Decision(
            wave=wave,
            outcome=outcome,
            reasoning=reasoning,
            matched_rules=matched,
            score=score,
        )

    def _score_to_wave(self, score: float) -> Wave:
        # Iterate from highest tier down so the first match wins.
        for wave in [Wave.CRITICAL, Wave.REVIEW, Wave.EVALUATED, Wave.LOGGED]:
            threshold = self.tier_thresholds.get(wave)
            if threshold is not None and score >= threshold:
                return wave
        return Wave.ROUTINE
