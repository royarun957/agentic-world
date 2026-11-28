"""Overall evaluation: retrieval metrics plus answer-quality judging.

    uv run tests/evals.py [test_row_number] [--backend openevals|deepeval|both] [--limit N] [--workers N] [--langsmith [--refresh]]

With a test number, evaluates that one scenario in detail. Without it, runs all scenarios
(or the first --limit), --workers at a time, and prints one final combined summary.

Retrieval metrics live in retrieval_eval.py. Answer quality is scored by one or both
LLM-judge backends (answer_eval_openevals.py, answer_eval_deepeval.py).
"""

import argparse
import importlib
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from dotenv import load_dotenv

# Allow `uv run tests/evals.py <n>` from the rag_incident_leveling directory.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from eval_types import MetricResult  # noqa: E402
from retrieval_eval import RetrievalEval, evaluate_retrieval, evaluate_all_retrieval  # noqa: E402,F401
from src.answer import answer_question  # noqa: E402
from test_runner import TestQuestion, load_tests  # noqa: E402

load_dotenv(override=True)

BACKENDS = {
    "openevals": "answer_eval_openevals",
    "deepeval": "answer_eval_deepeval",
}

GATING_METRICS = {"correctness", "completeness"}  # a scenario "passes" only if these pass


def _resolve_backends(backend: str) -> list[str]:
    return list(BACKENDS) if backend == "both" else [backend]


def evaluate_answer(
    test: TestQuestion, backend: str = "openevals"
) -> tuple[dict[str, dict[str, MetricResult]], str, list]:
    """
    Generate the answer once, then score it with the chosen backend(s).

    Args:
        test: TestQuestion with the question, history and expected answer
        backend: "openevals", "deepeval" or "both"

    Returns:
        Tuple of ({backend: {metric: MetricResult}}, generated_answer, retrieved_docs)
    """
    generated_answer, retrieved_docs = answer_question(test.question, test.history)

    results = {}
    for name in _resolve_backends(backend):
        # Imported lazily, so a backend's package is only needed when you choose it.
        module = importlib.import_module(BACKENDS[name])
        results[name] = module.score_answer(test, generated_answer, retrieved_docs)
    return results, generated_answer, retrieved_docs


def evaluate_all_answers(backend: str = "openevals"):
    """Evaluate the answer to every test."""
    tests = load_tests()
    total_tests = len(tests)
    for index, test in enumerate(tests):
        result = evaluate_answer(test, backend)[0]
        progress = (index + 1) / total_tests
        yield test, result, progress


def run_cli_evaluation(test_number: int, backend: str = "openevals"):
    """Run evaluation for a specific test."""
    tests = load_tests()

    if test_number < 0 or test_number >= len(tests):
        print(f"Error: test_row_number must be between 0 and {len(tests) - 1}")
        sys.exit(1)

    test = tests[test_number]

    # Print test info
    print(f"\n{'=' * 80}")
    print(f"Test #{test_number}")
    print(f"{'=' * 80}")
    print(f"Question: {test.question}")
    print(f"Keywords: {test.must_contain}")
    print(f"Category: {test.category}")
    print(f"Expected Answer: {test.expected_answer}")

    # Retrieval Evaluation
    print(f"\n{'=' * 80}")
    print("Retrieval Evaluation")
    print(f"{'=' * 80}")

    retrieval_result = evaluate_retrieval(test)

    print(f"MRR: {retrieval_result.mrr:.4f}")
    print(f"nDCG: {retrieval_result.ndcg:.4f}")
    print(f"Keywords Found: {retrieval_result.keywords_found}/{retrieval_result.total_keywords}")
    print(f"Keyword Coverage: {retrieval_result.keyword_coverage:.1f}%")

    # Answer Evaluation
    results, generated_answer, _ = evaluate_answer(test, backend)

    print(f"\nGenerated Answer:\n{generated_answer}")
    for name, metrics in results.items():
        print(f"\n{'=' * 80}")
        print(f"Answer Evaluation ({name})")
        print(f"{'=' * 80}")
        print("\nScores:")
        for metric, r in metrics.items():
            print(f"  {metric}: {r.score:.2f} ({'PASS' if r.passed else 'FAIL'})")
        print("\nFeedback:")
        for metric, r in metrics.items():
            print(f"  [{metric}] {r.reason}")
    print(f"\n{'=' * 80}\n")


def _evaluate_scenario(index: int, test: TestQuestion, backend: str) -> dict:
    """Retrieval + answer evaluation for one scenario. Never raises, so one failure can't stop a run."""
    try:
        retrieval = evaluate_retrieval(test)
        results, _, _ = evaluate_answer(test, backend)
        return {"index": index, "retrieval": retrieval, "results": results, "error": None}
    except Exception as e:
        error = f"{type(e).__name__}: {str(e)[:150]}"
        return {"index": index, "retrieval": None, "results": None, "error": error}


def _scenario_passed(outcome: dict) -> bool:
    """Retrieval found every keyword AND every gating answer metric passed on every backend."""
    retrieval = outcome["retrieval"]
    if retrieval.total_keywords and retrieval.keywords_found < retrieval.total_keywords:
        return False
    return all(
        r.passed
        for metrics in outcome["results"].values()
        for metric, r in metrics.items()
        if metric in GATING_METRICS
    )


def run_all_evaluation(backend: str = "openevals", limit: int | None = None, workers: int = 1):
    """Run every scenario (or the first `limit`), `workers` at a time, and print one summary.

    workers=1 is sequential. Higher values evaluate scenarios concurrently in threads.
    """
    tests = load_tests()[:limit]
    total = len(tests)
    workers = max(1, min(workers, total)) if total else 1
    started = time.time()

    # Import the backend modules up front, in the main thread, so threads don't race on them.
    for name in _resolve_backends(backend):
        importlib.import_module(BACKENDS[name])

    print(f"Running {total} scenarios, {workers} at a time, backend={backend}\n", flush=True)

    outcomes: dict[int, dict] = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(_evaluate_scenario, i, t, backend) for i, t in enumerate(tests)]
        for done, future in enumerate(as_completed(futures), start=1):
            outcome = future.result()
            index = outcome["index"]
            outcomes[index] = outcome
            label = f"[{done}/{total}] #{index} ({tests[index].category})"
            if outcome["error"]:
                print(f"{label} ERROR: {outcome['error']}", flush=True)
                continue
            bad = [
                f"{name}:{metric}"
                for name, metrics in outcome["results"].items()
                for metric, r in metrics.items()
                if not r.passed
            ]
            print(
                f"{label} MRR {outcome['retrieval'].mrr:.2f} | "
                f"{'all metrics pass' if not bad else 'FAIL ' + ', '.join(bad)}",
                flush=True,
            )

    # ---- Final combined summary, in scenario order regardless of completion order ----
    elapsed = time.time() - started
    ok = [outcomes[i] for i in sorted(outcomes) if not outcomes[i]["error"]]
    errored = [outcomes[i] for i in sorted(outcomes) if outcomes[i]["error"]]

    print(f"\n{'=' * 80}")
    print(f"FINAL SUMMARY  ({len(ok)}/{total} scenarios evaluated, {workers} workers, {elapsed:.0f}s)")
    print(f"{'=' * 80}")

    passed = [o for o in ok if _scenario_passed(o)]
    print(
        f"\nOverall: {len(passed)}/{len(ok)} scenarios passed "
        f"(all retrieval keywords found + {' and '.join(sorted(GATING_METRICS))} "
        f"passing on {', '.join(_resolve_backends(backend))})"
    )

    by_category: dict[str, list[bool]] = {}
    for o in ok:
        by_category.setdefault(tests[o["index"]].category, []).append(_scenario_passed(o))
    print(f"\n  {'category':<28}{'passed':>8}{'total':>7}")
    for category, flags in by_category.items():
        print(f"  {category:<28}{sum(flags):>8}{len(flags):>7}")

    with_keywords = [o["retrieval"] for o in ok if o["retrieval"].total_keywords]
    if with_keywords:
        n = len(with_keywords)
        full = sum(r.keywords_found == r.total_keywords for r in with_keywords)
        print(f"\nRetrieval (over {n} scenarios with keywords)")
        print(f"  all keywords found: {full}/{n}")
        print(f"  mean MRR:           {sum(r.mrr for r in with_keywords) / n:.3f}")
        print(f"  mean nDCG:          {sum(r.ndcg for r in with_keywords) / n:.3f}")
        print(f"  mean coverage:      {sum(r.keyword_coverage for r in with_keywords) / n:.1f}%")

    answer_metrics: dict[str, dict[str, list[MetricResult]]] = {}
    for o in ok:
        for name, metrics in o["results"].items():
            for metric, r in metrics.items():
                answer_metrics.setdefault(name, {}).setdefault(metric, []).append(r)
    for name, metrics in answer_metrics.items():
        print(f"\nAnswer quality ({name})")
        print(f"  {'metric':<22}{'pass rate':>10}{'mean score':>12}")
        for metric, rs in metrics.items():
            pass_rate = 100 * sum(r.passed for r in rs) / len(rs)
            mean_score = sum(r.score for r in rs) / len(rs)
            print(f"  {metric:<22}{pass_rate:>9.0f}%{mean_score:>12.2f}")

    failing = [o for o in ok if not _scenario_passed(o)]
    if failing:
        print("\nScenarios that did not pass")
        for o in failing:
            index = o["index"]
            reasons = []
            r = o["retrieval"]
            if r.total_keywords and r.keywords_found < r.total_keywords:
                reasons.append(f"retrieval {r.keywords_found}/{r.total_keywords} keywords")
            reasons += [
                f"{name}:{metric}"
                for name, metrics in o["results"].items()
                for metric, res in metrics.items()
                if metric in GATING_METRICS and not res.passed
            ]
            print(f"  #{index:<3} [{tests[index].category}] {', '.join(reasons)}")
            print(f"        {tests[index].question[:100]}")

    if errored:
        print("\nScenarios that errored")
        for o in errored:
            print(f"  #{o['index']}: {o['error']}")
    print()


def main():
    """CLI: evaluate one scenario by row number, or all scenarios if none is given."""
    parser = argparse.ArgumentParser(description="Evaluate scenarios from scenarios.jsonl")
    parser.add_argument(
        "test_number",
        type=int,
        nargs="?",
        help="row number (0-based) in scenarios.jsonl; omit to run all scenarios",
    )
    parser.add_argument(
        "--backend",
        choices=[*BACKENDS, "both"],
        default="openevals",
        help="which LLM-judge backend scores the answer (default: openevals)",
    )
    parser.add_argument(
        "--limit", type=int, help="when running all scenarios, only run the first N"
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=1,
        help="when running all scenarios, how many to evaluate concurrently (default: 1)",
    )
    parser.add_argument(
        "--langsmith",
        action="store_true",
        help="run all scenarios as a LangSmith experiment (openevals judges) and view it in the UI",
    )
    parser.add_argument(
        "--refresh", action="store_true", help="with --langsmith: rebuild the dataset from scenarios.jsonl"
    )
    args = parser.parse_args()

    if args.langsmith:
        if args.test_number is not None or args.backend != "openevals":
            parser.error("--langsmith runs all scenarios with the openevals judges only")
        from langsmith_eval import run_langsmith

        run_langsmith(args.limit, args.workers, refresh=args.refresh)
        return

    if args.test_number is None:
        run_all_evaluation(args.backend, args.limit, args.workers)
    else:
        run_cli_evaluation(args.test_number, args.backend)


if __name__ == "__main__":
    main()
