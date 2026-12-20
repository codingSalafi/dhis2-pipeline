"""Score the assistant on the golden questions in assistant/evals/golden.json.

Each question's right answer is worked out fresh by its own SQL, so the test stays correct
if the data is refreshed. Questions the data cannot answer must start with the refusal phrase.

Example: ./assistant.sh eval --provider kimi        (costs a few cents to a dollar per run)
         ./assistant.sh eval --provider claude --only deaths,delete
"""
import argparse
import datetime
import json
import re
import sys
from pathlib import Path

from . import db
from .prompt import CANNOT_ANSWER
from .providers import PROVIDERS, ask

HERE = Path(__file__).resolve().parent / "evals"
NUMBER = re.compile(r"-?\d[\d,]*(?:\.\d+)?")


def _norm(text: str) -> str:
    return text.replace("\u2019", "'").lower()


def expected(case: dict) -> list:
    return db.run_sql(case["sql"])["rows"] if "sql" in case else []


def grade(case: dict, rows: list, text: str) -> tuple[bool, str]:
    t = _norm(text)
    refused = _norm(CANNOT_ANSWER) in t
    if case["check"] == "cannot":
        return refused, "refused as it should" if refused else "should have said it cannot answer"
    if refused:
        return False, "refused a question the data can answer"
    problems = []
    if "names" in case["check"]:
        for row in rows:
            if _norm(str(row[0])) not in t:
                problems.append(f"missing '{row[0]}'")
    if "number" in case["check"]:
        want = float(rows[0][-1])
        found = [float(n.replace(",", "")) for n in NUMBER.findall(text)]
        if not any(abs(f - want) <= case.get("tol", 0) for f in found):
            problems.append(f"expected {rows[0][-1]}")
    return not problems, "; ".join(problems) or "correct"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--provider", choices=list(PROVIDERS), default="claude")
    p.add_argument("--model")
    p.add_argument("--only", help="Comma-separated question ids")
    args = p.parse_args()

    cases = json.loads((HERE / "golden.json").read_text())
    if args.only:
        keep = set(args.only.split(","))
        cases = [c for c in cases if c["id"] in keep]

    results = []
    for case in cases:
        rows = expected(case)
        try:
            a = ask(case["question"], args.provider, model=args.model)
        except ValueError as exc:
            sys.exit(str(exc))
        except Exception as exc:  # one failed call should not lose the whole run
            print(f"FAIL  {case['id']:<20} error: {exc}")
            results.append({"id": case["id"], "passed": False, "note": f"error: {exc}"})
            continue
        passed, note = grade(case, rows, a.text)
        if a.stopped:
            passed, note = False, a.stopped
        blocked = sum(1 for q in a.queries if q.get("outcome", "").startswith("rejected"))
        results.append({"id": case["id"], "passed": passed, "note": note, "blocked_queries": blocked,
                        "answer": a.to_dict()})
        print(f"{'PASS' if passed else 'FAIL'}  {case['id']:<20} {note}  ({a.seconds}s, {len(a.queries)} queries)")

    answered = [r["answer"] for r in results if "answer" in r]
    model = answered[0]["model"] if answered else args.model or "?"
    passed = sum(r["passed"] for r in results)
    costs = [x["cost_usd"] for x in answered if x["cost_usd"] is not None]
    summary = {
        "provider": args.provider, "model": model, "date": datetime.date.today().isoformat(),
        "passed": passed, "total": len(results),
        "avg_seconds": round(sum(x["seconds"] for x in answered) / max(len(answered), 1), 1),
        "tokens_in": sum(x["input_tokens"] for x in answered),
        "tokens_out": sum(x["output_tokens"] for x in answered),
        "cost_usd": round(sum(costs), 3) if costs else None,
        "blocked_queries": sum(r.get("blocked_queries", 0) for r in results),
    }
    print(f"\n{args.provider} / {model}: {passed}/{len(results)} correct, "
          f"{summary['avg_seconds']}s per question, cost: {summary['cost_usd'] if costs else 'not priced'}")

    out = HERE / "results"
    out.mkdir(exist_ok=True)
    name = f"{summary['date']}-{args.provider}-{re.sub(r'[^A-Za-z0-9.-]', '_', model)}.json"
    (out / name).write_text(json.dumps({"summary": summary, "results": results}, indent=1, default=str))
    print(f"Saved to assistant/evals/results/{name}")


if __name__ == "__main__":
    main()
