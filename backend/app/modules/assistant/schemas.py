"""Request/response schemas for ``POST /api/assistant/command`` (Module 4.2d)."""

import unicodedata
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.ai.guard import MAX_COMMAND_CHARS, ControlCategory
from app.ai.intent import Intent
from app.modules.assistant.service import ReplyKind


def _reject_abnormal_chars(value: str) -> str:
    for ch in value:
        category = unicodedata.category(ch)
        if (category == "Cc" and ch not in "\t\n\r") or category in ("Cs", "Co"):
            raise ValueError("must not contain control or invalid characters")
    return value


CommandText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_COMMAND_CHARS),
    AfterValidator(_reject_abnormal_chars),
]


class AssistantCommandRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    command: CommandText = Field(
        description="What the user typed or said (1-500 characters).",
        examples=["Tìm cây xăng gần nhất"],
    )


class AssistantCommandResponse(BaseModel):
    kind: ReplyKind = Field(
        description="ANSWER, CLARIFY, NOT_EXECUTED, NOT_UNDERSTOOD or UNSUPPORTED."
    )
    reply: str = Field(description="Text to show (and optionally read aloud).")
    language: Literal["vi", "en"]
    intent: Intent | None = Field(
        description="Validated intent; null when refused or not understood."
    )
    params: dict[str, str | int | float | bool] = Field(
        description="Validated parameters of the intent (approved contract)."
    )
    missing: list[str] = Field(description="Required parameters still missing (backend-computed).")
    control_category: ControlCategory | None = Field(
        description="Set when a Level 4 control request was refused."
    )
    executed: Literal[False] = Field(
        description="Always false: this endpoint never executes any action."
    )


class AssistantErrorResponse(BaseModel):
    detail: str
    code: str | None = None
    correlation_id: str
