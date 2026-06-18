"""YAML policy loader.

Lets users declare rules in a YAML file rather than Python. Example:

    rules:
      - name: high_value_refund
        match:
          system: stripe
          action: refund
          context:
            amount: { gt: 100 }
        score: 30
        min_wave: 4
        reason: "Refund over $100"

      - name: external_email_with_attachment
        match:
          system: gmail
          action: send
          destination_regex: "@(?!acme\\.com$)"
          context:
            has_attachment: true
        score: 25
        reason: "External recipient with attachment"

Supported match clauses:
    system:                glob pattern or list of glob patterns
    action:                glob pattern or list of glob patterns
    destination_regex:     regex matched against action.destination
    context:               dict where each value is either a literal (equals)
                          or a dict with `gt:`, `lt:`, `eq:`, `in:` operators

Outputs a list of Rule objects ready to feed into WaveEvaluator.
"""

from __future__ import annotations

from typing import Any, Dict, List

from .engine import (
    Matcher,
    Rule,
    match_action,
    match_all,
    match_context,
    match_destination_regex,
    match_system,
)
from .types import Outcome, Wave


def _to_list(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _build_context_matcher(key: str, spec: Any) -> Matcher:
    """Turn a context spec into a matcher.

    spec can be:
        - a literal: value must equal it
        - a dict with one of {eq, gt, lt, gte, lte, in, not_eq}
    """
    if isinstance(spec, dict):
        if "eq" in spec:
            target = spec["eq"]
            return match_context(key, lambda v: v == target)
        if "not_eq" in spec:
            target = spec["not_eq"]
            return match_context(key, lambda v: v != target)
        if "gt" in spec:
            target = spec["gt"]
            return match_context(key, lambda v: isinstance(v, (int, float)) and v > target)
        if "gte" in spec:
            target = spec["gte"]
            return match_context(key, lambda v: isinstance(v, (int, float)) and v >= target)
        if "lt" in spec:
            target = spec["lt"]
            return match_context(key, lambda v: isinstance(v, (int, float)) and v < target)
        if "lte" in spec:
            target = spec["lte"]
            return match_context(key, lambda v: isinstance(v, (int, float)) and v <= target)
        if "in" in spec:
            options = set(spec["in"])
            return match_context(key, lambda v: v in options)
        raise ValueError(f"Unknown context operator in rule for key '{key}': {spec}")
    # literal equality
    return match_context(key, lambda v: v == spec)


def _build_matcher(spec: Dict[str, Any]) -> Matcher:
    matchers: List[Matcher] = []

    if "system" in spec:
        patterns = _to_list(spec["system"])
        matchers.append(match_system(*patterns))

    if "action" in spec:
        patterns = _to_list(spec["action"])
        matchers.append(match_action(*patterns))

    if "destination_regex" in spec:
        matchers.append(match_destination_regex(spec["destination_regex"]))

    if "context" in spec:
        for key, ctx_spec in spec["context"].items():
            matchers.append(_build_context_matcher(key, ctx_spec))

    if not matchers:
        # An empty matcher always matches — useful for default rules.
        return lambda action: True
    return match_all(*matchers)


def load_rules_from_dict(data: Dict[str, Any]) -> List[Rule]:
    """Parse a policy dict (already loaded from YAML or JSON) into Rule objects."""
    raw_rules = data.get("rules", [])
    rules: List[Rule] = []
    for raw in raw_rules:
        name = raw["name"]
        match_spec = raw.get("match", {})
        matcher = _build_matcher(match_spec)

        min_wave = None
        if "min_wave" in raw:
            min_wave = Wave(int(raw["min_wave"]))

        force_outcome = None
        if "force_outcome" in raw:
            value = raw["force_outcome"]
            if value not in (Outcome.AUTO, Outcome.REVIEW, Outcome.BLOCK):
                raise ValueError(
                    f"Rule '{name}': force_outcome must be 'auto', 'review', or 'block'"
                )
            force_outcome = value

        rules.append(Rule(
            name=name,
            matcher=matcher,
            score=float(raw.get("score", 0)),
            min_wave=min_wave,
            force_outcome=force_outcome,
            reason=raw.get("reason", ""),
        ))
    return rules


def load_rules_from_yaml(path: str) -> List[Rule]:
    """Load rules from a YAML file at the given path."""
    try:
        import yaml
    except ImportError as e:
        raise ImportError(
            "Loading YAML policies requires PyYAML. Install with: pip install wave-engine[yaml]"
        ) from e
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return load_rules_from_dict(data)
