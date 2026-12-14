"""Shared validation for free-text input fields.

PostgreSQL cannot store NUL (0x00) in text columns: without this check such
input reaches the database and fails there (reported as 503) instead of being
rejected as invalid input (422). Other C0 control characters and DEL are
rejected too; tab, line feed and carriage return are allowed.
"""

import re

from pydantic import AfterValidator

_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def reject_control_chars(value: str) -> str:
    if _CONTROL_CHARS.search(value):
        raise ValueError("must not contain control characters")
    return value


NoControlChars = AfterValidator(reject_control_chars)
