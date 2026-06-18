"""Core types for the Wave engine.

An Action is a proposed thing an agent wants to do on a real system.
A Decision is what the engine says about it: a wave score (1-5) and an outcome.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any, Dict, Optional


class Wave(IntEnum):
    """Risk score from 1 (routine) to 5 (critical).

    Waves are tiers, not raw probabilities. The engine maps from accumulated
    risk signals to one of these five tiers via the configured policy.
    """
    ROUTINE = 1
    LOGGED = 2
    EVALUATED = 3
    REVIEW = 4
    CRITICAL = 5

    @property
    def label(self) -> str:
        return self.name.lower()


class Outcome(str):
    """What the engine recommends doing with the action.

    Subclasses str so it serializes naturally to JSON and config.
    """
    AUTO = "auto"        # execute immediately
    REVIEW = "review"    # hold for human approval
    BLOCK = "block"      # reject outright


@dataclass(frozen=True)
class Action:
    """A proposed action by an agent.

    Fields:
        system: target system identifier (e.g. "slack", "github", "stripe").
        action: what is being done (e.g. "send_message", "delete_repo").
        destination: where the action lands (e.g. recipient email, repo name,
                    channel id). Optional — many actions have no clear destination.
        context: arbitrary dict of additional context the policy may use.
                 Common keys: env ("prod" | "dev"), agent_id, actor_id,
                 amount, visibility, sensitive_data.
        actor_id: identifier of the agent or principal making the request.
                  Helpful for per-agent baselines and audit. Optional.
    """
    system: str
    action: str
    destination: Optional[str] = None
    context: Dict[str, Any] = field(default_factory=dict)
    actor_id: Optional[str] = None


@dataclass(frozen=True)
class Decision:
    """Engine's verdict on an action.

    Fields:
        wave: the computed risk tier (1-5).
        outcome: AUTO, REVIEW, or BLOCK.
        reasoning: short human-readable explanation of why this wave was assigned.
        matched_rules: list of rule names that fired during evaluation.
        score: the raw cumulative score before tier mapping. Useful for telemetry.
    """
    wave: Wave
    outcome: str
    reasoning: str
    matched_rules: list = field(default_factory=list)
    score: float = 0.0

    @property
    def is_held(self) -> bool:
        return self.outcome == Outcome.REVIEW

    @property
    def is_auto(self) -> bool:
        return self.outcome == Outcome.AUTO

    @property
    def is_blocked(self) -> bool:
        return self.outcome == Outcome.BLOCK

    def to_dict(self) -> Dict[str, Any]:
        return {
            "wave": int(self.wave),
            "wave_label": self.wave.label,
            "outcome": self.outcome,
            "reasoning": self.reasoning,
            "matched_rules": list(self.matched_rules),
            "score": self.score,
        }
