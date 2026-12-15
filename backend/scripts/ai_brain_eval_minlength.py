"""Task 4.2g comparison run: the AI Brain evaluation with a ``minLength: 1`` params schema.

Measurement only. The product schema (:data:`app.ai.intent.INTENT_OUTPUT_SCHEMA`) is NOT
changed: this script swaps, in its own process only, the schema object the
``AssistantService`` sends to Ollama as ``format``, so that every string parameter must
have at least one character. Everything else (model, 4096 context, prompt, dataset, SHA
check, scoring) is exactly ``scripts.ai_brain_eval accuracy``.

Usage (from ``backend``):
    .venv\\Scripts\\python.exe -m scripts.ai_brain_eval_minlength accuracy --dataset ...
"""

from __future__ import annotations

from types import MappingProxyType
from typing import Any

import app.modules.assistant.service as service_module
from app.ai.intent import INTENT_OUTPUT_SCHEMA
from scripts.ai_brain_eval import main

MINLENGTH_PARAMS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": {
        "anyOf": [
            {"type": "string", "minLength": 1},
            {"type": "number"},
            {"type": "boolean"},
        ]
    },
}


def minlength_schema() -> MappingProxyType[str, Any]:
    schema = dict(INTENT_OUTPUT_SCHEMA)
    schema["properties"] = {**schema["properties"], "params": MINLENGTH_PARAMS_SCHEMA}
    return MappingProxyType(schema)


if __name__ == "__main__":
    service_module.INTENT_OUTPUT_SCHEMA = minlength_schema()  # type: ignore[misc]
    raise SystemExit(main())
