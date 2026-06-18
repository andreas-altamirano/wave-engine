"""Wave Engine — risk scoring for AI agent actions.

Continuous 1-5 risk scoring rather than binary allow/deny. Built for agent
governance: every action an agent proposes gets evaluated, scored, and routed
to auto-execute, hold-for-review, or block.

Quick start:

    from wave_engine import WaveEvaluator, Action, Rule
    from wave_engine.engine import match_system, match_action

    evaluator = WaveEvaluator(rules=[
        Rule(
            name="external_email",
            matcher=match_system("gmail"),
            score=25,
            reason="External email send"
        ),
    ])

    decision = evaluator.evaluate(Action(
        system="gmail",
        action="send",
        destination="someone@external.com"
    ))

    print(decision.wave)      # Wave.LOGGED
    print(decision.outcome)   # "auto"
    print(decision.reasoning) # "External email send"

See examples/ for more.
"""

from .engine import (
    Rule,
    WaveEvaluator,
    match_action,
    match_all,
    match_any,
    match_context,
    match_context_equals,
    match_context_gt,
    match_destination_regex,
    match_system,
)
from .policy import load_rules_from_dict, load_rules_from_yaml
from .types import Action, Decision, Outcome, Wave

__version__ = "0.1.0"

__all__ = [
    "Action",
    "Decision",
    "Outcome",
    "Wave",
    "Rule",
    "WaveEvaluator",
    "match_system",
    "match_action",
    "match_destination_regex",
    "match_context",
    "match_context_equals",
    "match_context_gt",
    "match_all",
    "match_any",
    "load_rules_from_yaml",
    "load_rules_from_dict",
]
