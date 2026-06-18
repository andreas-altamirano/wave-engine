"""Example: Same policy as 01_support_agent.py, but loaded from YAML.

The point of this example: compliance teams shouldn't need to write Python
to express policy. They edit a YAML file. The Python code that runs the
agent doesn't change when policy changes.

Run with:  python examples/02_yaml_policy.py
"""

import os

from wave_engine import Action, WaveEvaluator, load_rules_from_yaml


def main():
    policy_path = os.path.join(os.path.dirname(__file__), "support_policy.yaml")
    rules = load_rules_from_yaml(policy_path)
    policy = WaveEvaluator(rules=rules)

    candidate_actions = [
        Action(system="gmail", action="send",
               destination="customer@acme.com",
               context={"env": "prod", "has_attachment": False}),
        Action(system="stripe", action="refund",
               destination="cus_456",
               context={"amount": 500, "env": "prod"}),
        Action(system="gmail", action="send",
               destination="lawyer@external.com",
               context={"env": "prod", "has_attachment": True}),
    ]

    print(f"Policy loaded from {policy_path}\n")
    print(f"{'Action':<60}  {'Wave':<6}  {'Outcome':<8}  Reasoning")
    print("-" * 130)
    for action in candidate_actions:
        decision = policy.evaluate(action)
        descr = f"{action.system}.{action.action} → {action.destination}"
        print(f"{descr:<60}  {int(decision.wave):<6}  {decision.outcome:<8}  {decision.reasoning}")


if __name__ == "__main__":
    main()
