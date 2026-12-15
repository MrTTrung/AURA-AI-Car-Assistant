"""Order of checks for one assistant command (Module 4.2b).

1. :func:`app.ai.guard.screen_command` runs first, on the raw command.
2. Only when the guard returns ``ALLOW`` is the classifier called (later: the local LLM).
3. The classifier's raw output is validated by :func:`app.ai.intent.parse_intent_output`,
   with the command, so values the user did not say are removed before the conflict check.

The classifier is passed in as a plain callable, so this module has no dependency on the
LLM client, the database or any vehicle service, and it executes nothing.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.ai.guard import GuardResult, screen_command
from app.ai.intent import IntentResult, parse_intent_output

Classifier = Callable[[str], str]
"""Takes the user's command, returns the model's raw JSON text."""


@dataclass(frozen=True)
class Interpretation:
    guard: GuardResult
    # None when the guard stopped the command: the classifier was not called.
    intent: IntentResult | None = None


def interpret_command(command: str, classify: Classifier) -> Interpretation:
    guard = screen_command(command)
    if not guard.allowed:
        return Interpretation(guard)
    command = command.strip()
    # The command is passed so that unsaid values are removed before conflicts (B-04).
    return Interpretation(guard, parse_intent_output(classify(command), command))
