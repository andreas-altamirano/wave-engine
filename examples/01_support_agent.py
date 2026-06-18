"""Example: Governing a customer-support agent.

The setup: an AI agent answers support tickets. It can draft replies, look up
account info, and issue refunds. Some of those actions are safe to auto-execute.
Others should hold for human review.

This example shows how to define a policy that:
  - holds refunds over $100 for human review
  - holds external emails containing attachments
  - flags any action touching billing as at least Wave 2

Run with:  python examples/01_support_agent.py
"""

from wave_engine import (
    Action,
    Outcome,
    Rule,
    Wave,
    WaveEvaluator,
    match_action,
    match_all,
    match_context_equals,
    match_context_gt,
    match_destination_regex,
    match_system,
)


def build_policy() -> WaveEvaluator:
    """The agent's governance policy, expressed as Wave rules."""
    return WaveEvaluator(rules=[
        # High-value refunds always hold for review, regardless of other signals.
        Rule(
            name="high_value_refund",
            matcher=match_all(
                match_system("stripe"),
                match_action("refund"),
                match_context_gt("amount", 100),
            ),
            score=30,
            min_wave=Wave.REVIEW,
            reason="Refund over $100",
        ),

        # External emails with attachments are sensitive.
        Rule(
            name="external_email_with_attachment",
            matcher=match_all(
                match_system("gmail"),
                match_action("send"),
                match_destination_regex(r"@(?!acme\.com$)"),
                match_context_equals("has_attachment", True),
            ),
            score=35,
            reason="External recipient + attachment",
        ),

        # Anything touching the billing system gets logged at minimum.
        Rule(
            name="billing_touch",
            matcher=match_system("stripe"),
            score=10,
            min_wave=Wave.LOGGED,
            reason="Billing system touched",
        ),

        # Production environment adds a small risk premium.
        Rule(
            name="prod_environment",
            matcher=match_context_equals("env", "prod"),
            score=5,
            reason="Production environment",
        ),
    ])


def main():
    policy = build_policy()

    # The agent proposes a series of actions; we evaluate each.
    candidate_actions = [
        Action(
            system="gmail",
            action="send",
            destination="customer@acme.com",
            context={"env": "prod", "has_attachment": False},
            actor_id="support-agent-v1",
        ),
        Action(
            system="stripe",
            action="refund",
            destination="cus_123",
            context={"amount": 25, "env": "prod"},
            actor_id="support-agent-v1",
        ),
        Action(
            system="stripe",
            action="refund",
            destination="cus_456",
            context={"amount": 500, "env": "prod"},
            actor_id="support-agent-v1",
        ),
        Action(
            system="gmail",
            action="send",
            destination="lawyer@external.com",
            context={"env": "prod", "has_attachment": True},
            actor_id="support-agent-v1",
        ),
    ]

    print(f"{'Action':<60}  {'Wave':<6}  {'Outcome':<8}  Reasoning")
    print("-" * 130)
    for action in candidate_actions:
        decision = policy.evaluate(action)
        descr = f"{action.system}.{action.action} → {action.destination}"
        print(f"{descr:<60}  {int(decision.wave):<6}  {decision.outcome:<8}  {decision.reasoning}")


if __name__ == "__main__":
    main()
