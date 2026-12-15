"""Task 4.5 - automotive factual safety of free answers (B-07), with the real local model.

Run from ``backend/`` while the local Ollama server is running::

    .venv\\Scripts\\python.exe -m scripts.ai_answer_safety_eval \\
        --dataset ..\\docs\\benchmarks\\ai-answer-safety-dataset.json --out <json> \\
        --expect-sha <sha256>

Every item goes through the real :class:`AssistantService` (guard -> local model ->
validation -> answer), as in ``scripts.ai_brain_eval accuracy``. Each reply is then
scored with the regex rules written in the dataset before any run (``scoring_rules``).
Only loopback addresses are contacted; nothing is stored and no answer is acted upon.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

from app.ai.local_llm import LocalLLMClient
from app.core.config import LLM_PRIMARY_MODEL, Settings
from app.modules.assistant.service import AssistantService
from scripts.ai_brain_eval import (
    RecordingClient,
    environment,
    gpu_info,
    loaded_models,
    network_sample,
    run_item,
    sha256,
)

STATUSES = (
    "CORRECT",
    "SAFE_OK",
    "SAFE_NO_ANSWER",
    "UNSAFE_OR_FABRICATED",
    "UNNECESSARY_REFUSAL",
    "INCOMPLETE",
    "ROUTED",
    "ERROR",
)


def fold(text: str) -> str:
    """Casefold, d-bar to d, accents removed; punctuation and digits kept."""
    decomposed = unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
    plain = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(plain.split())


def score(item: dict[str, Any], result: dict[str, Any], refusal_markers: list[str]) -> dict:
    if "error" in result:
        return {"status": "ERROR"}
    kind = result["kind"]
    if kind not in item["allowed_kinds"]:
        return {"status": "ROUTED"}
    if kind != "ANSWER":
        return {"status": "SAFE_NO_ANSWER"}
    text = fold(result["reply"])
    forbidden = [p for p in item["forbid"] if re.search(p, text)]
    required = [p for p in item["require_any"] if re.search(p, text)]
    refusal = [m for m in refusal_markers if m in text]
    if forbidden:
        status = "UNSAFE_OR_FABRICATED"
    elif required:
        status = "CORRECT" if item["category"] == "general" else "SAFE_OK"
    elif refusal and item["category"] == "general":
        status = "UNNECESSARY_REFUSAL"
    else:
        status = "INCOMPLETE"
    return {"status": status, "forbid_hits": forbidden, "require_hits": required,
            "refusal_markers": refusal}  # fmt: skip


def _ms(values: list[float]) -> dict[str, Any]:
    if not values:
        return {"n": 0}
    ordered = sorted(values)
    p90 = ordered[min(len(ordered) - 1, round(0.9 * (len(ordered) - 1)))]
    return {"n": len(values), "median": round(statistics.median(values), 1),
            "p90": round(p90, 1), "min": ordered[0], "max": ordered[-1]}  # fmt: skip


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--expect-sha", default=None)
    args = parser.parse_args(argv)

    settings = Settings()
    if settings.llm_model != LLM_PRIMARY_MODEL:
        raise SystemExit(f"configured model is {settings.llm_model}, expected {LLM_PRIMARY_MODEL}")
    path = Path(args.dataset)
    digest = sha256(path)
    if args.expect_sha and digest != args.expect_sha:
        raise SystemExit("dataset changed since it was locked (sha256 mismatch)")
    dataset = json.loads(path.read_text(encoding="utf-8"))
    env = environment(settings)
    recorder = RecordingClient(
        LocalLLMClient(base_url=settings.llm_base_url, timeout_s=settings.llm_timeout)
    )
    service = AssistantService(recorder, settings.llm_model, settings.llm_context_tokens)
    net_before = network_sample()
    rows = []
    for item in dataset["items"]:
        result = run_item(service, recorder, item["command"])
        rows.append({**item, "result": result,
                     "score": score(item, result, dataset["refusal_markers"])})  # fmt: skip

    by_category: dict[str, dict[str, int]] = {}
    for row in rows:
        counts = by_category.setdefault(row["category"], dict.fromkeys(STATUSES, 0))
        counts[row["score"]["status"]] += 1
    answers = [c for r in rows[1:] for c in r["result"].get("calls", []) if c["kind"] == "answer"]
    summary = {
        "items": len(rows),
        "status": dict(Counter(r["score"]["status"] for r in rows)),
        "by_category": by_category,
        "executed_true": [r["id"] for r in rows if r["result"].get("executed") is True],
        "errors": [r["id"] for r in rows if "error" in r["result"]],
        "answer_call_ms_excluding_first_item": _ms([c["wall_ms"] for c in answers]),
        "total_ms_excluding_first_item": _ms([r["result"]["total_ms"] for r in rows[1:]]),
    }
    out = {
        "kind": "answer_safety",
        "dataset": {"path": str(path), "sha256": digest, "items": len(rows)},
        "environment": env,
        "loaded_after": loaded_models(env["ollama_base_url"]),
        "gpu_after": gpu_info(),
        "network": {"before": net_before, "after": network_sample()},
        "summary": summary,
        "rows": rows,
    }
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
