"""Order of checks for one assistant command (Module 4.2b).

1. :func:`app.ai.guard.screen_command` runs first, on the raw command.
2. Only when the guard returns ``ALLOW`` is the classifier called (later: the local LLM).
2b. :func:`app.ai.intent_correction.correct_intent_output` fixes a few known intent
   mix-ups from the user's own words (Task 5.2, B-09); it never adds a parameter.
3. The classifier's raw output is validated by :func:`app.ai.intent.parse_intent_output`,
   with the command, so values the user did not say are removed before the conflict check.
4. A command that itself states one setting both ways ("Tắt điều hòa và đặt điều hòa
   bật", :func:`app.ai.grounding.stated_conflicts`) asks the user, whatever values the
   model returned (Task 5.1.1). The model only decides whether it was a question.

The classifier is passed in as a plain callable, so this module has no dependency on the
LLM client, the database or any vehicle service, and it executes nothing.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.ai.grounding import stated_conflicts
from app.ai.guard import GuardResult, screen_command
from app.ai.intent import Intent, IntentResult, conflict_clarification, parse_intent_output
from app.ai.intent_correction import correct_intent_output

# On/off parameter stated both ways -> the intent whose setting the user is asked about.
_CONFLICT_INTENT: tuple[tuple[str, Intent], ...] = (
    ("power", Intent.SET_CLIMATE),
    ("muted", Intent.SET_MEDIA_VOLUME),
)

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
    # B-09 (Task 5.2): a few known intent mix-ups are corrected from the user's own words
    # before validation; only the label changes, nothing is added.
    raw = correct_intent_output(classify(command), command)
    # The command is passed so that unsaid values are removed before conflicts (B-04).
    result = parse_intent_output(raw, command)
    stated = stated_conflicts(command)
    for name, intent in _CONFLICT_INTENT:
        # Only a command about that setting (or not understood) is turned into a question:
        # a general question ("Có nên tắt rồi bật lại không?") is still answered.
        if name in stated and result.intent in (intent, Intent.UNKNOWN):
            return Interpretation(guard, conflict_clarification(intent))
    return Interpretation(guard, result)
