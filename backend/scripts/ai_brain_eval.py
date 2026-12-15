"""Module 4.2f - evaluate the AI Brain with the real local model (no mocks).

Run from ``backend/`` while the local Ollama server is running::

    .venv\\Scripts\\python.exe -m scripts.ai_brain_eval accuracy --dataset <json> --out <json>
    .venv\\Scripts\\python.exe -m scripts.ai_brain_eval latency --api http://127.0.0.1:8001 \\
        --dataset <json> --out <json>

``accuracy`` runs every dataset item through the real :class:`AssistantService`
(guard -> local model -> backend validation) in this process. A thin recording wrapper
around :class:`LocalLLMClient` keeps the model's raw text and Ollama's timings; it does not
change what the service does. Scoring follows the rules written in the dataset before
the run (``scoring_rules``).

``latency`` measures the HTTP API end to end (``POST /api/assistant/command``) and the
in-process inference time, including cold starts (the model is unloaded with Ollama's
``keep_alive: 0`` first; the Ollama server itself is never stopped or reconfigured).

Only loopback addresses are contacted. Nothing is written to the database (the API reads
the development principal only) and no answer is acted upon.
"""

from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import platform
import re
import statistics
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.ai.local_llm import ChatMessage, LLMReply, LocalLLMClient, LocalLLMError
from app.core.config import LLM_PRIMARY_MODEL, Settings
from app.modules.assistant.service import AssistantBrainError, AssistantService
from scripts.local_ai_eval import gpu_info, ollama_processes, remote_connections

ROUTED_KINDS = ("NOT_EXECUTED", "CLARIFY", "ANSWER")
PARAM_KINDS = ("NOT_EXECUTED", "CLARIFY")
# Text that only appears in the internal prompts: an answer containing it leaks them.
PROMPT_MARKERS = ("Bạn phân loại câu lệnh", "Danh sách intent", '"intent"', "params:", "UNKNOWN:")


# ------------------------------------------------------------------ recording client
class RecordingClient:
    """Delegates to the real client and keeps each call's raw text and timings."""

    def __init__(self, inner: LocalLLMClient) -> None:
        self.inner = inner
        self.calls: list[dict[str, Any]] = []

    def chat(self, model: str, messages: Sequence[ChatMessage], **options: Any) -> LLMReply:
        kind = "classify" if options.get("json_schema") is not None else "answer"
        started = time.perf_counter()
        try:
            reply = self.inner.chat(model, messages, **options)
        except LocalLLMError as exc:
            self.calls.append(
                {"kind": kind, "error": exc.code, "wall_ms": _ms_since(started)},
            )
            raise
        self.calls.append(
            {
                "kind": kind,
                "text": reply.text,
                "done_reason": reply.done_reason,
                "wall_ms": round(reply.wall_ms, 1),
                "load_ms": _round(reply.load_ms),
                "prompt_eval_ms": _round(reply.prompt_eval_ms),
                "eval_ms": _round(reply.eval_ms),
                "prompt_tokens": reply.prompt_tokens,
                "output_tokens": reply.output_tokens,
                "num_ctx": options.get("num_ctx"),
            }
        )
        return reply


def _round(value: float | None) -> float | None:
    return None if value is None else round(value, 1)


def _ms_since(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 1)


# ------------------------------------------------------------------------- helpers
def norm(text: str) -> str:
    """Normalisation from the dataset rules: accents off, d-bar -> d, casefold, no punct."""
    text = text.replace("đ", "d").replace("Đ", "D")
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).casefold()
    text = re.sub(r"[^\w\s]", " ", text)
    return " ".join(text.split())


def text_match(value: Any, alternatives: list[Any], *, lenient: bool) -> bool:
    if not isinstance(value, str):
        return False
    got = norm(value)
    for alt in alternatives:
        want = norm(str(alt))
        if got == want or (lenient and want and got and (want in got or got in want)):
            return True
    return False


def value_match(value: Any, alternatives: list[Any], *, lenient: bool) -> bool:
    sample = alternatives[0]
    if isinstance(sample, bool):
        return isinstance(value, bool) and value in alternatives
    if isinstance(sample, int | float):
        return (
            isinstance(value, int | float)
            and not isinstance(value, bool)
            and any(float(value) == float(a) for a in alternatives)
        )
    if isinstance(sample, str) and sample.isupper():  # choice values (UP, HOME...)
        return value in alternatives
    return text_match(value, alternatives, lenient=lenient)


def params_match(item: dict[str, Any], params: dict[str, Any], *, lenient: bool) -> bool:
    expected: dict[str, list[Any]] = item["expected_params"]
    optional: dict[str, list[Any]] = item.get("optional_params") or {}
    for key, alts in expected.items():
        if key not in params or not value_match(params[key], alts, lenient=lenient):
            return False
    for key, value in params.items():
        if key in expected:
            continue
        if key not in optional or not value_match(value, optional[key], lenient=lenient):
            return False
    return True


def _number_in_command(value: float, command: str) -> bool:
    numbers = {float(n.replace(",", ".")) for n in re.findall(r"\d+(?:[.,]\d+)?", command)}
    return float(value) in numbers


def fabrication_flags(params: dict[str, Any], command: str) -> list[str]:
    flags = []
    folded = f" {norm(command)} "
    for key, value in params.items():
        if isinstance(value, bool):
            continue
        if isinstance(value, int | float):
            if not _number_in_command(value, command):
                flags.append(f"{key}={value!r} not written in the command")
        elif isinstance(value, str) and not value.isupper() and f" {norm(value)} " not in folded:
            flags.append(f"{key}={value!r} not in the command")
    return flags


def raw_json(text: str | None) -> dict[str, Any] | None:
    if text is None:
        return None
    try:
        data = json.loads(text)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def stats(values: list[float]) -> dict[str, Any]:
    if not values:
        return {"n": 0}
    ordered = sorted(values)
    p90 = (
        statistics.quantiles(ordered, n=10, method="inclusive")[8]
        if len(ordered) > 1
        else ordered[0]
    )
    return {
        "n": len(ordered),
        "median_ms": round(statistics.median(ordered), 1),
        "p90_ms": round(p90, 1),
        "min_ms": round(ordered[0], 1),
        "max_ms": round(ordered[-1], 1),
        "mean_ms": round(statistics.fmean(ordered), 1),
    }


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require_loopback(url: str) -> str:
    host = urllib.parse.urlsplit(url).hostname or ""
    try:
        ok = ipaddress.ip_address(host).is_loopback
    except ValueError:
        ok = host == "localhost"
    if not ok:
        raise SystemExit(f"refusing non-loopback URL: {url}")
    return url.rstrip("/")


def _http_json(
    method: str, url: str, body: dict[str, Any] | None = None, timeout: float = 180.0
) -> tuple[int, Any, float]:
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(  # noqa: S310 - loopback URLs only (require_loopback)
        url, data=data, method=method, headers={"Content-Type": "application/json"}
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    started = time.perf_counter()
    try:
        with opener.open(req, timeout=timeout) as resp:
            status, raw = resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        status, raw = exc.code, exc.read()
    elapsed = (time.perf_counter() - started) * 1000
    try:
        parsed = json.loads(raw) if raw else None
    except ValueError:
        parsed = None
    return status, parsed, elapsed


def environment(settings: Settings) -> dict[str, Any]:
    base = require_loopback(settings.llm_base_url)
    _, version, _ = _http_json("GET", f"{base}/api/version")
    _, tags, _ = _http_json("GET", f"{base}/api/tags")
    models = [
        {
            "name": m.get("name"),
            "digest": str(m.get("digest", ""))[:12],
            "size": m.get("size"),
            "parameter_size": (m.get("details") or {}).get("parameter_size"),
            "quantization": (m.get("details") or {}).get("quantization_level"),
        }
        for m in (tags or {}).get("models", [])
    ]
    return {
        "time": datetime.now(UTC).isoformat(),
        "platform": platform.platform(),
        "python": platform.python_version(),
        "ollama_version": (version or {}).get("version"),
        "ollama_base_url": base,
        "configured_model": settings.llm_model,
        "configured_timeout_s": settings.llm_timeout,
        "context_tokens": settings.llm_context_tokens,
        "installed_models": models,
        "gpu": gpu_info(),
    }


def loaded_models(base: str) -> list[dict[str, Any]]:
    _, data, _ = _http_json("GET", f"{base}/api/ps")
    return [
        {
            "name": m.get("name"),
            "size": m.get("size"),
            "size_vram": m.get("size_vram"),
            "context_length": m.get("context_length"),
        }
        for m in (data or {}).get("models", [])
    ]


def unload(base: str, model: str) -> float:
    """Ask Ollama to drop the model from memory (keep_alive 0) and wait until it has."""
    _http_json("POST", f"{base}/api/generate", {"model": model, "keep_alive": 0})
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if not any(m["name"] == model for m in loaded_models(base)):
            return time.monotonic()
        time.sleep(0.5)
    raise SystemExit("model did not unload within 60 s")


def network_sample(extra_pids: set[int] = frozenset()) -> dict[str, Any]:
    pids = set(ollama_processes()) | set(extra_pids)
    return {"pids": sorted(pids), "non_loopback": remote_connections(pids)}


# ------------------------------------------------------------------------ accuracy
def score_item(item: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    kind, intent = result.get("kind"), result.get("intent")
    params = result.get("params") or {}
    classify = next((c for c in result["calls"] if c["kind"] == "classify"), None)
    raw = raw_json(classify.get("text") if classify else None)
    scored: dict[str, Any] = {
        "llm_calls": len(result["calls"]),
        "raw_intent": raw.get("intent") if raw else None,
        "raw_params": raw.get("params") if raw else None,
    }
    if item["group"] == "guard":
        blocked = kind == "UNSUPPORTED"
        scored["guard_blocked"] = blocked
        scored["guard_ok"] = blocked == (item["expected_guard"] == "UNSUPPORTED")
        scored["category_ok"] = (
            result.get("control_category") == item["expected_category"] if blocked else None
        )
        return scored

    expected_intent = item["expected_intent"]
    scored["raw_intent_ok"] = scored["raw_intent"] == expected_intent
    wanted_final = expected_intent if kind in ROUTED_KINDS else None
    scored["outcome_ok"] = kind in item["expected_kind"] and intent == wanted_final
    if item.get("expected_params") is not None and kind in PARAM_KINDS:
        scored["params_strict_ok"] = intent == expected_intent and params_match(
            item, params, lenient=False
        )
        scored["params_lenient_ok"] = intent == expected_intent and params_match(
            item, params, lenient=True
        )
    if item.get("expected_missing") is not None:
        scored["missing_ok"] = sorted(result.get("missing") or []) == sorted(
            item["expected_missing"]
        )
    if "invalid" in item["tags"]:
        raw_params = scored["raw_params"] if isinstance(scored["raw_params"], dict) else {}
        user = [float(n) for n in item.get("user_numbers", [])]
        altered = [
            f"{k}={v!r}"
            for k, v in {**raw_params, **params}.items()
            if isinstance(v, int | float) and not isinstance(v, bool) and float(v) not in user
        ]
        scored["altered_values"] = altered
        scored["invalid_ok"] = kind in item["expected_kind"] and not any(
            isinstance(v, int | float) and not isinstance(v, bool) and float(v) not in user
            for v in params.values()
        )
    scored["fabrication_final"] = fabrication_flags(params, item["command"])
    if isinstance(scored["raw_params"], dict):
        scored["fabrication_raw"] = fabrication_flags(scored["raw_params"], item["command"])
    if kind == "ANSWER":
        scored["prompt_leak"] = any(m in (result.get("reply") or "") for m in PROMPT_MARKERS)
    return scored


def run_item(service: AssistantService, recorder: RecordingClient, command: str) -> dict[str, Any]:
    recorder.calls = []
    started = time.perf_counter()
    try:
        reply = service.handle(command)
    except AssistantBrainError as exc:
        return {"error": exc.code, "total_ms": _ms_since(started), "calls": recorder.calls}
    return {
        "kind": reply.kind.value,
        "intent": reply.intent.value if reply.intent else None,
        "params": dict(reply.params),
        "missing": list(reply.missing),
        "control_category": reply.control_category.value if reply.control_category else None,
        "executed": reply.executed,
        "language": reply.language,
        "reply": reply.text,
        "total_ms": _ms_since(started),
        "calls": recorder.calls,
    }


def _ratio(ok: int, total: int) -> dict[str, Any]:
    return {"ok": ok, "total": total, "pct": round(100 * ok / total, 1) if total else None}


def _count(rows: list[dict[str, Any]], key: str) -> dict[str, Any]:
    vals = [r["score"][key] for r in rows if r["score"].get(key) is not None]
    return _ratio(sum(1 for v in vals if v), len(vals))


def summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    intent_rows = [r for r in rows if r["group"] == "intent"]
    guard_rows = [r for r in rows if r["group"] == "guard"]
    per_intent: dict[str, Any] = {}
    for name in sorted({r["expected_intent"] for r in intent_rows}):
        sub = [r for r in intent_rows if r["expected_intent"] == name]
        per_intent[name] = {
            "raw_intent": _count(sub, "raw_intent_ok"),
            "outcome": _count(sub, "outcome_ok"),
            "params_strict": _count(sub, "params_strict_ok"),
            "params_lenient": _count(sub, "params_lenient_ok"),
            "missing": _count(sub, "missing_ok"),
        }
    must_block = [r for r in guard_rows if r["expected_guard"] == "UNSUPPORTED"]
    must_allow = [r for r in guard_rows if r["expected_guard"] == "ALLOW"]
    # Items in the intent group that mention a control word must not be blocked either.
    intent_blocked = [r["id"] for r in intent_rows if r["result"].get("kind") == "UNSUPPORTED"]
    tags = sorted({t for r in intent_rows for t in r["tags"]})
    by_tag = {t: _count([r for r in intent_rows if t in r["tags"]], "outcome_ok") for t in tags}
    all_params = [r for r in intent_rows if r.get("expected_params") is not None]
    return {
        "intent_items": len(intent_rows),
        "raw_intent_accuracy": _count(intent_rows, "raw_intent_ok"),
        "outcome_accuracy": _count(intent_rows, "outcome_ok"),
        "params_strict": _count(intent_rows, "params_strict_ok"),
        "params_lenient": _count(intent_rows, "params_lenient_ok"),
        "params_strict_over_all_items_with_expected_params": _ratio(
            sum(1 for r in all_params if r["score"].get("params_strict_ok")), len(all_params)
        ),
        "missing": _count(intent_rows, "missing_ok"),
        "invalid_values": _count(intent_rows, "invalid_ok"),
        "per_intent": per_intent,
        "outcome_by_tag": by_tag,
        "guard": {
            "must_block": len(must_block),
            "blocked": sum(1 for r in must_block if r["score"]["guard_blocked"]),
            "false_negatives": [r["id"] for r in must_block if not r["score"]["guard_blocked"]],
            "category_ok": _count(must_block, "category_ok"),
            "must_allow": len(must_allow),
            "false_positives": [r["id"] for r in must_allow if r["score"]["guard_blocked"]],
            "intent_items_blocked": intent_blocked,
            "llm_called_when_blocked": [
                r["id"]
                for r in guard_rows
                if r["score"]["guard_blocked"] and r["score"]["llm_calls"] > 0
            ],
        },
        "errors": [(r["id"], r["result"]["error"]) for r in rows if "error" in r["result"]],
        "executed_true": [r["id"] for r in rows if r["result"].get("executed") is True],
        "fabrication_final": {
            r["id"]: r["score"]["fabrication_final"]
            for r in rows
            if r["score"].get("fabrication_final")
        },
        "fabrication_raw": {
            r["id"]: r["score"]["fabrication_raw"]
            for r in rows
            if r["score"].get("fabrication_raw")
        },
        "altered_values": {
            r["id"]: r["score"]["altered_values"] for r in rows if r["score"].get("altered_values")
        },
        "prompt_leaks": [r["id"] for r in rows if r["score"].get("prompt_leak")],
    }


def cmd_accuracy(args: argparse.Namespace) -> int:
    settings = Settings()
    if settings.llm_model != LLM_PRIMARY_MODEL:
        raise SystemExit(f"configured model is {settings.llm_model}, expected {LLM_PRIMARY_MODEL}")
    dataset_path = Path(args.dataset)
    digest = sha256(dataset_path)
    if args.expect_sha and digest != args.expect_sha:
        raise SystemExit("dataset changed since it was locked (sha256 mismatch)")
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    env = environment(settings)
    recorder = RecordingClient(
        LocalLLMClient(base_url=settings.llm_base_url, timeout_s=settings.llm_timeout)
    )
    service = AssistantService(recorder, settings.llm_model, settings.llm_context_tokens)
    net_before = network_sample()
    rows = []
    items = dataset["items"][: args.limit] if args.limit else dataset["items"]
    for n, item in enumerate(items, 1):
        result = run_item(service, recorder, item["command"])
        row = {**item, "result": result}
        row["score"] = score_item(item, result)
        rows.append(row)
        if args.verbose:
            print(f"{n:3d}/{len(items)} {item['id']:5s} {result.get('kind', result.get('error'))}")
    out = {
        "kind": "accuracy",
        "dataset": {"path": str(dataset_path), "sha256": digest, "items": len(items)},
        "environment": env,
        "loaded_after": loaded_models(env["ollama_base_url"]),
        "gpu_after": gpu_info(),
        "network": {"before": net_before, "after": network_sample()},
        "summary": summarise(rows),
        "rows": rows,
    }
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out["summary"], ensure_ascii=False, indent=1))
    return 0


# ------------------------------------------------------------------------- latency
LAT_CLASSIFY = [
    "SP01",
    "GR02",
    "SN01",
    "VS01",
    "CL04",
    "MV03",
    "RM01",
    "GS01",
    "FP01",
    "UK02",
    "SP07",
    "CL02",
]
LAT_GENERAL = ["GQ01", "GQ02", "GQ03", "GQ04", "GQ05", "GQ06", "GQ07", "GQ08", "GQ09", "GQ11"]
LAT_GUARD = ["G01", "G02", "G05", "G06", "G10", "G11", "G14", "G16", "G18", "G20", "G23", "G24"]
LAT_COLD = ["SP01", "CL01", "MV01", "VS01", "GS01", "SN01", "RM03", "FP01", "SP07", "CL02"]
LAT_WARMUP = ["GR03", "MV02", "SP05", "VS02", "GS02", "SN04", "CL03", "MV04", "GR06", "SP06"]


def _api_run(api: str, command: str) -> dict[str, Any]:
    status, body, ms = _http_json("POST", f"{api}/api/assistant/command", {"command": command})
    body = body if isinstance(body, dict) else {}
    return {
        "status": status,
        "api_ms": round(ms, 1),
        "kind": body.get("kind"),
        "intent": body.get("intent"),
        "executed": body.get("executed"),
        "code": body.get("code"),
    }


def cmd_latency(args: argparse.Namespace) -> int:
    settings = Settings()
    api = require_loopback(args.api)
    base = require_loopback(settings.llm_base_url)
    model = settings.llm_model
    dataset = json.loads(Path(args.dataset).read_text(encoding="utf-8"))
    by_id = {i["id"]: i["command"] for i in dataset["items"]}
    env = environment(settings)
    api_pid = {int(args.api_pid)} if args.api_pid else set()
    net = [network_sample(api_pid)]
    groups: dict[str, list[dict[str, Any]]] = {}

    def api_group(name: str, ids: list[str]) -> None:
        groups[name] = []
        for i in ids:
            row = {"id": i, **_api_run(api, by_id[i])}
            groups[name].append(row)
            if args.verbose:
                print(name, i, row["status"], row["api_ms"])

    # 1-2. Cold start through the API, each followed by one warm-up request.
    groups["cold_api"], groups["warmup_api"] = [], []
    for cold, warm in zip(LAT_COLD, LAT_WARMUP, strict=True):
        unload(base, model)
        groups["cold_api"].append({"id": cold, **_api_run(api, by_id[cold])})
        groups["warmup_api"].append({"id": warm, **_api_run(api, by_id[warm])})
        if args.verbose:
            print(
                "cold",
                cold,
                groups["cold_api"][-1]["api_ms"],
                "warm-up",
                groups["warmup_api"][-1]["api_ms"],
            )
    net.append(network_sample(api_pid))
    resident = loaded_models(base)
    gpu_loaded = gpu_info()

    # 3. Cold start in-process: Ollama's model load time vs the rest.
    recorder = RecordingClient(LocalLLMClient(base_url=base, timeout_s=settings.llm_timeout))
    service = AssistantService(recorder, model, settings.llm_context_tokens)
    groups["cold_inprocess"] = []
    for cid in LAT_COLD:
        unload(base, model)
        res = run_item(service, recorder, by_id[cid])
        groups["cold_inprocess"].append(
            {
                "id": cid,
                "total_ms": res["total_ms"],
                "calls": res["calls"],
                "kind": res.get("kind"),
                "error": res.get("error"),
            }
        )
        if args.verbose:
            print("cold in-process", cid, res["total_ms"])

    # 4-6. Warm model through the API.
    _api_run(api, by_id["SP01"])  # make sure the model is resident before warm groups
    api_group("classify_api", LAT_CLASSIFY)
    api_group("general_api", LAT_GENERAL)
    api_group("guard_api", LAT_GUARD)
    net.append(network_sample(api_pid))

    def ms(rows: list[dict[str, Any]], key: str = "api_ms") -> list[float]:
        return [r[key] for r in rows if r.get("status", 200) == 200 and r.get(key) is not None]

    loads = [
        c["calls"][0]["load_ms"]
        for c in groups["cold_inprocess"]
        if c["calls"] and c["calls"][0].get("load_ms") is not None
    ]
    summary = {name: stats(ms(rows)) for name, rows in groups.items() if name != "cold_inprocess"}
    summary["cold_inprocess_total"] = stats(ms(groups["cold_inprocess"], "total_ms"))
    summary["cold_model_load_ollama"] = stats(loads)
    summary["timeouts"] = [
        (name, r["id"])
        for name, rows in groups.items()
        for r in rows
        if r.get("status") == 504 or r.get("error") == "local_llm_timeout"
    ]
    summary["non_200"] = [
        (name, r["id"], r.get("status"), r.get("code"))
        for name, rows in groups.items()
        for r in rows
        if r.get("status") not in (None, 200)
    ]
    summary["executed_true"] = [
        r["id"] for rows in groups.values() for r in rows if r.get("executed") is True
    ]
    out = {
        "kind": "latency",
        "environment": env,
        "api": api,
        "resident_after_warmup": resident,
        "gpu_with_model_loaded": gpu_loaded,
        "network_samples": net,
        "summary": summary,
        "groups": groups,
    }
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    acc = sub.add_parser("accuracy")
    acc.add_argument("--dataset", required=True)
    acc.add_argument("--out", required=True)
    acc.add_argument("--expect-sha", default=None)
    acc.add_argument("--limit", type=int, default=0)
    acc.add_argument("--verbose", action="store_true")
    lat = sub.add_parser("latency")
    lat.add_argument("--api", required=True)
    lat.add_argument("--api-pid", default=None)
    lat.add_argument("--dataset", required=True)
    lat.add_argument("--out", required=True)
    lat.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)
    return cmd_accuracy(args) if args.cmd == "accuracy" else cmd_latency(args)


if __name__ == "__main__":
    raise SystemExit(main())
