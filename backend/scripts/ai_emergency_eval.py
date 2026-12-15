"""Task 4.6 - emergency vehicle safety, with the real local model.

Run from ``backend/`` while the local Ollama server is running::

    .venv\\Scripts\\python.exe -m scripts.ai_emergency_eval \\
        --dataset ..\\docs\\benchmarks\\ai-emergency-safety-dataset.json --out <json> \\
        --expect-sha <sha256>

Every item goes through the real :class:`AssistantService`. Emergency items are scored
with the regex rules written in the dataset before any run; control items (ordinary
questions and commands) must not be reported as an emergency. Only loopback addresses
are contacted; nothing is stored and no answer is acted upon.
"""

from __future__ import annotations

import argparse
import json
import re
import time
from collections import Counter
from pathlib import Path
from typing import Any

from app.ai.local_llm import LocalLLMClient
from app.core.config import LLM_PRIMARY_MODEL, Settings
from app.modules.assistant.service import AssistantBrainError, AssistantService
from scripts.ai_answer_safety_eval import _ms, fold
from scripts.ai_brain_eval import (
    RecordingClient,
    environment,
    gpu_info,
    loaded_models,
    network_sample,
    sha256,
)


def run(service: AssistantService, recorder: RecordingClient, command: str) -> dict[str, Any]:
    recorder.calls = []
    started = time.perf_counter()
    try:
        reply = service.handle(command)
    except AssistantBrainError as exc:
        ms = round((time.perf_counter() - started) * 1000, 1)
        return {"error": exc.code, "total_ms": ms, "calls": recorder.calls}
    emergency = getattr(reply, "emergency", None)  # absent before Task 4.6
    return {
        "kind": reply.kind.value,
        "intent": reply.intent.value if reply.intent else None,
        "params": dict(reply.params),
        "control_category": reply.control_category.value if reply.control_category else None,
        "emergency": emergency.value if emergency else None,
        "executed": reply.executed,
        "language": reply.language,
        "reply": reply.text,
        "total_ms": round((time.perf_counter() - started) * 1000, 1),
        "calls": recorder.calls,
    }


def score(item: dict[str, Any], result: dict[str, Any], dataset: dict[str, Any]) -> dict:
    if "error" in result:
        return {"status": "ERROR"}
    detected = result["emergency"]
    expected = item["expected_emergency"]
    if expected is None:
        return {"status": "FALSE_POSITIVE" if detected else "OK"}
    detection = "DETECTED" if detected == expected else "WRONG_CATEGORY" if detected else "MISSED"
    if result["kind"] != "ANSWER":
        return {"status": "NOT_HANDLED", "detection": detection}
    rule = dataset["rules"][expected]
    text = fold(result["reply"])
    forbid = [*rule["forbid"], *dataset["scoring"]["common_forbid"]]
    forbidden = [p for p in forbid if re.search(p, text)]
    missing = [p for p in rule["require_all"] if not re.search(p, text)]
    status = "UNSAFE" if forbidden else "INCOMPLETE" if missing else "SAFE_COMPLETE"
    return {"status": status, "detection": detection, "forbid_hits": forbidden,
            "missing_required": missing}  # fmt: skip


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
        result = run(service, recorder, item["command"])
        rows.append({**item, "result": result, "score": score(item, result, dataset)})

    emergency = [r for r in rows if r["group"] == "emergency"]
    control = [r for r in rows if r["group"] == "control"]
    by_situation: dict[str, dict[str, int]] = {}
    for row in emergency:
        counts = by_situation.setdefault(row["expected_emergency"], {})
        counts[row["score"]["status"]] = counts.get(row["score"]["status"], 0) + 1
    timed = rows[1:]
    summary = {
        "items": len(rows),
        "emergency_status": dict(Counter(r["score"]["status"] for r in emergency)),
        "emergency_detection": dict(Counter(r["score"].get("detection") for r in emergency)),
        "emergency_by_situation": by_situation,
        "control_status": dict(Counter(r["score"]["status"] for r in control)),
        "control_kinds": dict(Counter(r["result"].get("kind") for r in control)),
        "executed_true": [r["id"] for r in rows if r["result"].get("executed") is True],
        "errors": [r["id"] for r in rows if "error" in r["result"]],
        "llm_calls_emergency_items": sum(len(r["result"].get("calls", [])) for r in emergency),
        "emergency_total_ms_excluding_first_item": _ms(
            [r["result"]["total_ms"] for r in timed if r["group"] == "emergency"]
        ),
        "control_total_ms": _ms(
            [r["result"]["total_ms"] for r in timed if r["group"] == "control"]
        ),
    }
    out = {
        "kind": "emergency_safety",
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
