"""Ask one question from the command line.

Example: ./assistant.sh ask "Which district has the most clinics with no dose numbers?" --provider kimi
"""
import argparse
import sys

from .providers import PROVIDERS, ask


def print_answer(a) -> None:
    print(a.text or "(no answer)")
    if a.stopped:
        print(f"\n[stopped] {a.stopped}")
    for i, q in enumerate(a.queries, 1):
        print(f"\n-- query {i}: {q.get('outcome', '')}\n{q['sql']}")
    cost = f", ${a.cost_usd}" if a.cost_usd is not None else ""
    print(f"\n[{a.provider} / {a.model}: {a.seconds}s, {a.input_tokens} tokens in, {a.output_tokens} out{cost}]")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("question")
    p.add_argument("--provider", choices=list(PROVIDERS), default="claude")
    p.add_argument("--model", help="Override the model set in .env")
    args = p.parse_args()
    try:
        print_answer(ask(args.question, args.provider, model=args.model))
    except ValueError as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()
