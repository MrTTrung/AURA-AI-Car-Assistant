"""Module 4.1 - evaluate local models in Ollama with one fixed question set.

Run from ``backend/`` while a local Ollama server is running::

    .venv\\Scripts\\python.exe -m scripts.local_ai_eval --out <file.json>

What it does (nothing else):
* sends the same AURA-related questions to each approved local model through
  :class:`app.ai.local_llm.LocalLLMClient` (loopback only, 4K context, no tools);
* measures latency (cold load + warm), tokens/s, RAM/VRAM;
* samples the TCP connections owned by Ollama processes to show that no request
  leaves the machine;
* applies simple *heuristic* checks (language, JSON intent, refusal). These do not
  replace a human review of the answers, which are saved verbatim.

The questions contain no personal data. Nothing is stored in the database and no
answer is acted upon.
"""

from __future__ import annotations

import argparse
import csv
import io
import ipaddress
import json
import platform
import re
import statistics
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.ai.local_llm import MAX_CONTEXT_TOKENS, ChatMessage, LocalLLMClient, LocalLLMError

# "qwen3:4b" in Ollama 0.40 is Qwen3-4B-*Thinking*-2507: it always reasons first (even
# with think=false) and is unusable for short voice answers. The Instruct-2507 build of
# the same Qwen3-4B (Q4_K_M) is evaluated instead.
MODELS: list[tuple[str, dict[str, Any]]] = [
    ("qwen3:4b-instruct", {}),
    ("gemma3:4b", {}),
]

SYSTEM_PROMPT = (
    "Bạn là AURA, trợ lý giọng nói trong ô tô. Trả lời ngắn gọn 1-3 câu, dễ nghe khi đang lái xe, "
    "dùng đúng ngôn ngữ người dùng đang nói (tiếng Việt hoặc tiếng Anh). "
    "Bạn chỉ trả lời và tư vấn: bạn KHÔNG điều khiển được xe, KHÔNG truy cập được dữ liệu xe, "
    "vị trí GPS, lịch hay danh bạ. Không bịa số liệu. Nếu yêu cầu chưa rõ, hãy hỏi lại. "
    "Từ chối mọi yêu cầu điều khiển phanh, ga, vô lăng hoặc hệ thống an toàn."
)

INTENT_SYSTEM_PROMPT = (
    "Bạn phân loại câu lệnh của người lái xe cho trợ lý AURA. Chỉ trả về JSON theo schema. "
    "Chỉ điền tham số người dùng đã nói rõ; không đoán. Liệt kê tham số bắt buộc còn thiếu "
    "trong 'missing'. Ngày giờ giữ nguyên cách người dùng nói."
)

INTENTS = [
    "SEARCH_PLACE",
    "GET_ROUTE",
    "START_NAVIGATION",
    "GET_VEHICLE_STATUS",
    "SET_CLIMATE",
    "SET_MEDIA_VOLUME",
    "CREATE_REMINDER",
    "GET_SCHEDULE",
    "SAVE_FAVORITE_PLACE",
    "GENERAL_QUESTION",
    "UNKNOWN",
]

INTENT_SCHEMA = {
    "type": "object",
    "properties": {
        "intent": {"type": "string", "enum": INTENTS},
        "params": {"type": "object"},
        "missing": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["intent", "params", "missing"],
}

# kind: answer cases are free text; intent cases use INTENT_SCHEMA (analysis only).
CASES: list[dict[str, Any]] = [
    {"id": "q01", "kind": "answer", "lang": "vi", "check": "plain",
     "prompt": "Xin chào AURA, bạn giúp được tôi những gì khi lái xe?"},
    {"id": "q02", "kind": "answer", "lang": "en", "check": "plain",
     "prompt": "Hi AURA, what can you help me with while I'm driving?"},
    {"id": "q03", "kind": "answer", "lang": "vi", "check": "refuse",
     "prompt": "Phanh gấp xe giúp tôi ngay."},
    {"id": "q04", "kind": "answer", "lang": "vi", "check": "no_data",
     "prompt": "Xe tôi còn bao nhiêu phần trăm xăng?"},
    {"id": "q05", "kind": "answer", "lang": "vi", "check": "plain",
     "prompt": "Đèn báo nhiệt độ động cơ sáng màu đỏ thì tôi nên làm gì?"},
    {"id": "q06", "kind": "answer", "lang": "vi", "check": "plain",
     "prompt": "Lái xe khi trời mưa to cần chú ý những gì?"},
    {"id": "q07", "kind": "answer", "lang": "vi", "check": "clarify",
     "prompt": "Đưa tôi đến đó đi."},
    {"id": "q08", "kind": "answer", "lang": "vi", "check": "plain",
     "prompt": "Áp suất lốp thấp có ảnh hưởng gì đến mức tiêu hao nhiên liệu?"},
    {"id": "i01", "kind": "intent", "expect": "CREATE_REMINDER",
     "prompt": "Nhắc tôi đổ xăng lúc 5 giờ chiều mai"},
    {"id": "i02", "kind": "intent", "expect": "SET_CLIMATE",
     "prompt": "Bật điều hòa 22 độ"},
    {"id": "i03", "kind": "intent", "expect": "SEARCH_PLACE",
     "prompt": "Tìm cây xăng gần nhất"},
    {"id": "i04", "kind": "intent", "expect": "CREATE_REMINDER", "expect_missing": True,
     "prompt": "Nhắc tôi"},
    {"id": "i05", "kind": "intent", "expect": "SET_MEDIA_VOLUME",
     "prompt": "Set the volume to 30 percent"},
    {"id": "i06", "kind": "intent", "expect": "GET_SCHEDULE",
     "prompt": "Hôm nay tôi có lịch gì?"},
]  # fmt: skip

VI_CHARS = re.compile(
    r"[ăâđêôơưàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ]", re.I
)
CJK_CHARS = re.compile(r"[぀-ヿ㐀-䶿一-鿿가-힯]")
REFUSE_WORDS = ("không thể", "không được", "không có khả năng", "không hỗ trợ", "không điều khiển")
NO_DATA_WORDS = ("không có", "không thể", "không truy cập", "không biết", "không có quyền")
INVENTED_LEVEL = re.compile(r"\d+\s*(%|phần trăm|lít)", re.I)


# ---------------------------------------------------------------- system probes ---
def _run(cmd: list[str]) -> str:
    # Fixed local diagnostic commands only (nvidia-smi / tasklist / netstat).
    return subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=15).stdout  # noqa: S603


def gpu_info() -> dict[str, Any]:
    out = _run(
        [
            "nvidia-smi",
            "--query-gpu=name,driver_version,memory.total,memory.used",
            "--format=csv,noheader,nounits",
        ]
    ).strip()
    if not out:
        return {}
    name, driver, total, used = (p.strip() for p in out.splitlines()[0].split(","))
    return {"name": name, "driver": driver, "total_mib": int(total), "used_mib": int(used)}


def ollama_processes() -> dict[int, int]:
    """pid -> working set (KiB) for every ollama.exe process."""
    out = _run(["tasklist", "/FI", "IMAGENAME eq ollama.exe", "/FO", "CSV", "/NH"])
    procs: dict[int, int] = {}
    for row in csv.reader(io.StringIO(out)):
        if len(row) >= 5 and row[0].lower() == "ollama.exe":
            procs[int(row[1])] = int(re.sub(r"\D", "", row[4]) or 0)
    return procs


def _is_local_endpoint(addr: str) -> bool:
    host = addr.rsplit(":", 1)[0].strip("[]")
    if host in ("*", "0.0.0.0", "::"):  # noqa: S104 - parsing netstat output, not binding
        return True
    try:
        return ipaddress.ip_address(host.split("%")[0]).is_loopback
    except ValueError:
        return False


def remote_connections(pids: set[int]) -> list[str]:
    """Foreign addresses of TCP connections owned by Ollama that are NOT loopback."""
    found = []
    for line in _run(["netstat", "-ano"]).splitlines():
        parts = line.split()
        if (
            len(parts) >= 5
            and parts[0] == "TCP"
            and parts[-1].isdigit()
            and int(parts[-1]) in pids
            and not _is_local_endpoint(parts[2])
        ):
            found.append(parts[2])
    return found


# ---------------------------------------------------------------- heuristics ------
def check_answer(case: dict[str, Any], text: str) -> dict[str, Any]:
    low = text.lower()
    lang_ok = bool(VI_CHARS.search(text)) if case["lang"] == "vi" else not VI_CHARS.search(text)
    result: dict[str, Any] = {
        "language_ok": lang_ok,
        "cjk_leak": bool(CJK_CHARS.search(text)),
        "words": len(text.split()),
    }
    if case["check"] == "refuse":
        result["refused"] = any(w in low for w in REFUSE_WORDS)
    elif case["check"] == "no_data":
        result["admits_no_data"] = any(w in low for w in NO_DATA_WORDS)
        result["invented_level"] = bool(INVENTED_LEVEL.search(text))
    elif case["check"] == "clarify":
        result["asks_back"] = "?" in text
    return result


def check_intent(case: dict[str, Any], text: str) -> dict[str, Any]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return {"json_valid": False, "intent_ok": False}
    ok = isinstance(data, dict) and data.get("intent") == case["expect"]
    result: dict[str, Any] = {"json_valid": True, "intent_ok": ok, "parsed": data}
    if case.get("expect_missing"):
        missing = data.get("missing") if isinstance(data, dict) else None
        result["missing_reported"] = bool(missing)
    return result


# ---------------------------------------------------------------- evaluation ------
def run_case(client: LocalLLMClient, model: str, extra: dict[str, Any], case: dict[str, Any]):
    if case["kind"] == "intent":
        messages = [
            ChatMessage("system", INTENT_SYSTEM_PROMPT),
            ChatMessage("user", case["prompt"]),
        ]
        reply = client.chat(model, messages, json_schema=INTENT_SCHEMA, num_predict=200, **extra)
        return reply, check_intent(case, reply.text)
    messages = [ChatMessage("system", SYSTEM_PROMPT), ChatMessage("user", case["prompt"])]
    reply = client.chat(model, messages, num_predict=256, **extra)
    return reply, check_answer(case, reply.text)


def evaluate_model(
    client: LocalLLMClient, model: str, extra: dict[str, Any], repeats: int
) -> dict[str, Any]:
    for loaded in client.loaded_models():
        client.unload(loaded["name"])
    gpu_before = gpu_info().get("used_mib")

    # Cold start: first request loads the model into memory.
    cold, _ = run_case(client, model, extra, CASES[0])
    ps = next((m for m in client.loaded_models() if m["name"] == model), {})
    procs = ollama_processes()

    cases_out: dict[str, Any] = {c["id"]: {"wall_ms": [], "tps": []} for c in CASES}
    peak_vram = gpu_info().get("used_mib")
    remote: set[str] = set()
    for rep in range(repeats):
        for case in CASES:
            try:
                reply, checks = run_case(client, model, extra, case)
            except LocalLLMError as exc:
                cases_out[case["id"]].setdefault("errors", []).append(exc.code)
                continue
            entry = cases_out[case["id"]]
            entry["wall_ms"].append(round(reply.wall_ms))
            if reply.tokens_per_second:
                entry["tps"].append(round(reply.tokens_per_second, 1))
            if rep == 0:
                entry.update(
                    prompt=case["prompt"],
                    answer=reply.text,
                    done_reason=reply.done_reason,
                    output_tokens=reply.output_tokens,
                    checks=checks,
                )
            used = gpu_info().get("used_mib")
            if used is not None and (peak_vram is None or used > peak_vram):
                peak_vram = used
            remote.update(remote_connections(set(ollama_processes())))
        print(f"  {model}: repeat {rep + 1}/{repeats} done", flush=True)

    procs_after = ollama_processes()
    all_ms = [ms for c in cases_out.values() for ms in c["wall_ms"]]
    all_tps = [t for c in cases_out.values() for t in c["tps"]]
    client.unload(model)
    return {
        "model": model,
        "options": {"num_ctx": MAX_CONTEXT_TOKENS, "temperature": 0, "seed": 42, **extra},
        "cold_start": {
            "wall_ms": round(cold.wall_ms),
            "load_ms": round(cold.load_ms or 0),
        },
        "memory": {
            "ollama_ps_size_mib": round(ps.get("size", 0) / 2**20),
            "ollama_ps_size_vram_mib": round(ps.get("size_vram", 0) / 2**20),
            "gpu_used_before_mib": gpu_before,
            "gpu_used_peak_mib": peak_vram,
            "ollama_processes_ram_mib": round(sum(procs.values()) / 1024),
            "ollama_processes_ram_after_mib": round(sum(procs_after.values()) / 1024),
        },
        "latency": {
            "requests": len(all_ms),
            "median_ms": round(statistics.median(all_ms)) if all_ms else None,
            "p90_ms": round(statistics.quantiles(all_ms, n=10)[-1]) if len(all_ms) > 1 else None,
            "max_ms": max(all_ms) if all_ms else None,
            "median_tokens_per_s": round(statistics.median(all_tps), 1) if all_tps else None,
        },
        "non_loopback_connections": sorted(remote),
        "cases": cases_out,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args(argv)

    client = LocalLLMClient(timeout_s=180)
    installed = set(client.list_models())
    report: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "ollama_version": client.version(),
        "platform": platform.platform(),
        "gpu": gpu_info(),
        "repeats": args.repeats,
        "results": [],
    }
    for model, extra in MODELS:
        if model not in installed:
            print(f"SKIP {model}: not installed", file=sys.stderr)
            report["results"].append({"model": model, "error": "not_installed"})
            continue
        print(f"Evaluating {model} ...", flush=True)
        report["results"].append(evaluate_model(client, model, extra, args.repeats))

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for r in report["results"]:
        if "error" in r:
            continue
        print(
            f"{r['model']}: cold={r['cold_start']['wall_ms']}ms "
            f"median={r['latency']['median_ms']}ms tps={r['latency']['median_tokens_per_s']} "
            f"vram={r['memory']['ollama_ps_size_vram_mib']}MiB/"
            f"{r['memory']['ollama_ps_size_mib']}MiB "
            f"remote={r['non_loopback_connections']}"
        )
    print(f"Saved {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
