import argparse
import asyncio
import sys
from pathlib import Path

import httpx

from twiggy_evals.config import DATA_DIR, RESULTS_JSON, RESULTS_MD, EvalSettings
from twiggy_evals.intents import IntentFormatError, find_intent_file, load_intents
from twiggy_evals.report import write_reports
from twiggy_evals.runner import run_all
from twiggy_evals.scoring import IntentOutcome, summarize
from twiggy_evals.traps import run_traps, score_intents


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run Twiggy Genie intent evals end to end.")
    parser.add_argument("--base-url", default=None, help="API base URL (default EVAL_BASE_URL)")
    parser.add_argument("--concurrency", type=int, default=5)
    parser.add_argument("--limit", type=int, default=None, help="Run only the first N intents")
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument(
        "--delay", type=float, default=0.0, help="Seconds to wait after each intent"
    )
    parser.add_argument(
        "--retries",
        type=int,
        default=3,
        help="Retries per intent on LLM_UNAVAILABLE or HTTP 429",
    )
    parser.add_argument(
        "--backoff", type=float, default=10.0, help="Base seconds for exponential retry backoff"
    )
    return parser.parse_args(argv)


def _progress(outcome: IntentOutcome) -> None:
    mark = "PASS" if outcome.success else "FAIL"
    retried = f" (attempts: {outcome.attempts})" if outcome.attempts > 1 else ""
    print(f"[{mark}] {outcome.intent.id}: {outcome.reason}{retried}", flush=True)


async def _reachable(base_url: str) -> bool:
    try:
        async with httpx.AsyncClient(base_url=base_url, timeout=10.0) as http:
            response = await http.get("/health")
    except httpx.HTTPError:
        return False
    return response.status_code == 200


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    source = find_intent_file(args.data_dir)
    if source is None:
        print(
            f"No intents file found in {args.data_dir} "
            "(expected intents.json, intents.jsonl or intents.csv). Nothing to evaluate."
        )
        return 0
    try:
        intents = load_intents(source)
    except (IntentFormatError, ValueError) as exc:
        print(f"Could not read {source.name}: {exc}", file=sys.stderr)
        return 2
    if args.limit is not None:
        intents = intents[: max(0, args.limit)]
    if not intents:
        print(f"{source.name} contains no intents. Nothing to evaluate.")
        return 0
    settings = EvalSettings.from_env(
        base_url=args.base_url,
        concurrency=args.concurrency,
        limit=args.limit,
        delay_s=args.delay,
        max_retries=args.retries,
        backoff_s=args.backoff,
    )
    if not asyncio.run(_reachable(settings.base_url)):
        print(f"API at {settings.base_url} is not healthy; start it first.", file=sys.stderr)
        return 1
    print(f"Running {len(intents)} intents from {source.name} against {settings.base_url}")
    traps = asyncio.run(run_traps(intents, settings, args.data_dir))
    outcomes = asyncio.run(run_all(intents, settings, progress=_progress))
    score_intents(outcomes, traps)
    summary = summarize(outcomes, settings.input_price_per_mtok, settings.output_price_per_mtok)
    print()
    print(write_reports(summary, outcomes, source, RESULTS_JSON, RESULTS_MD, traps))
    print(f"Wrote {RESULTS_JSON.name} and {RESULTS_MD.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
