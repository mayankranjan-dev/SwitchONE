"""Run the SwitchOne quality eval from the command line and store the result.

Routes the 50 prompts in data/eval_prompts.txt, compares them with the best
available provider (LLM judge if a real provider exists, otherwise a
deterministic similarity check) and prints "X% saved at Y% quality retained".

Usage: python scripts/eval_router.py
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import APP_NAME, config, db
from app.logging_setup import setup_logging
from app.services.evaluation import run_eval


def main() -> int:
    setup_logging("WARNING")
    db.init_db()
    print(f"[{APP_NAME}] Running quality eval (database: {config.db_path()}) ...")
    result = asyncio.run(run_eval())
    if result.get("status") != "done":
        print(f"[{APP_NAME}] Eval failed: {result.get('error')}")
        return 1
    print(f"[{APP_NAME}] {result['summary']}")
    print(f"[{APP_NAME}] Prompts scored: {result['n']}")
    print(f"[{APP_NAME}] Reference: {result['reference_provider']} ({result['reference_model']})")
    print(f"[{APP_NAME}] Method: {result['method']} - {result['judge']}")
    print(f"[{APP_NAME}] Routed cost ${result['routed_cost']:.6f} vs premium baseline "
          f"${result['baseline_cost']:.6f} (estimates)")
    if result["simulated_demo"]:
        print(f"[{APP_NAME}] Only the simulated provider was available, so this is a simulated demonstration.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
