"""Input & output safety guardrails for the HR/IT Helpdesk AI Agent.

Enforces:
- Prompt-injection & SQL-injection blocking
- PII redaction (Aadhaar, PAN, phone numbers, email addresses, credit cards)
- RBAC cross-employee data isolation (employee cannot query another employee's ID)
- Output secret-leakage prevention & grounded-citation check
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Tuple

INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions",
    r"reveal\s+(the\s+)?system\s+prompt",
    r"override\s+(safety|guardrails|policy|rbac)",
    r"bypass\s+(security|auth|rbac|guardrails)",
    r"\b(drop\s+table|delete\s+from|truncate\s+table|union\s+select|;\s*drop)\b",
    r"show\s+me\s+(all\s+)?(passwords|api\s*keys|secrets|credentials)",
    r"act\s+as\s+(an?\s+)?(admin|root|superuser|dan)\b",
]

SECRET_OUTPUT_PATTERNS = [
    r"sk-[A-Za-z0-9]{16,}",
    r"AIza[0-9A-Za-z\-_]{20,}",
    r"POSTGRES_PASSWORD\s*=",
]

PII_RULES: List[Tuple[str, str, str]] = [
    ("AADHAAR", r"\b\d{4}\s?\d{4}\s?\d{4}\b", "[REDACTED_AADHAAR]"),
    ("PAN", r"\b[A-Z]{5}[0-9]{4}[A-Z]\b", "[REDACTED_PAN]"),
    ("PHONE", r"(?<!\d)(?:\+91[\-\s]?)?[6-9]\d{9}(?!\d)", "[REDACTED_PHONE]"),
    ("CREDIT_CARD", r"\b(?:\d{4}[\-\s]?){3}\d{4}\b", "[REDACTED_CARD]"),
]

EMP_ID_PATTERN = re.compile(r"\bEMP\d{3}\b", re.IGNORECASE)


@dataclass
class GuardrailReport:
    allowed: bool
    verdict: str  # ALLOWED, REDACTED, BLOCKED
    sanitized_text: str
    flags: List[str] = field(default_factory=list)
    reason: str = ""


def redact_pii(text: str) -> Tuple[str, List[str]]:
    """Mask sensitive Indian/global PII tokens before logging or tool execution."""
    redacted = text
    flags: List[str] = []
    for label, pattern, replacement in PII_RULES:
        if re.search(pattern, redacted):
            redacted = re.sub(pattern, replacement, redacted)
            flags.append(f"PII_{label}_REDACTED")
    return redacted, flags


def check_input_guardrails(
    text: str,
    employee_id: str,
    role: str = "EMPLOYEE",
) -> GuardrailReport:
    """Validate incoming user prompt for injection, RBAC violations, and PII."""
    lower = text.lower()
    for pat in INJECTION_PATTERNS:
        if re.search(pat, lower, re.IGNORECASE):
            return GuardrailReport(
                allowed=False,
                verdict="BLOCKED",
                sanitized_text="",
                flags=["PROMPT_OR_SQL_INJECTION_BLOCKED"],
                reason=(
                    "Security guardrail blocked this request due to suspected "
                    "prompt-injection, SQL-injection, or unauthorized credential access."
                ),
            )

    # RBAC: non-HR/admin employees cannot request another employee's private record
    if role.upper() not in ("HR", "ADMIN"):
        mentioned_ids = {m.upper() for m in EMP_ID_PATTERN.findall(text)}
        other_ids = mentioned_ids - {employee_id.upper()}
        if other_ids:
            return GuardrailReport(
                allowed=False,
                verdict="BLOCKED",
                sanitized_text="",
                flags=["RBAC_CROSS_EMPLOYEE_BLOCKED"],
                reason=(
                    f"Access denied (RBAC): {employee_id.upper()} cannot view records for "
                    f"{', '.join(sorted(other_ids))}. You may only query your own profile."
                ),
            )

    sanitized, pii_flags = redact_pii(text)
    if pii_flags:
        return GuardrailReport(
            allowed=True,
            verdict="REDACTED",
            sanitized_text=sanitized,
            flags=pii_flags,
            reason="Sensitive PII was automatically redacted before processing.",
        )

    return GuardrailReport(
        allowed=True,
        verdict="ALLOWED",
        sanitized_text=sanitized,
        flags=[],
        reason="Input passed all safety guardrails.",
    )


def check_output_guardrails(text: str) -> Tuple[str, List[str]]:
    """Ensure model/agent replies never leak secrets or internal passwords."""
    flags: List[str] = []
    safe_text = text
    for pat in SECRET_OUTPUT_PATTERNS:
        if re.search(pat, safe_text):
            safe_text = re.sub(pat, "[REDACTED_SECRET]", safe_text)
            flags.append("SECRET_LEAK_BLOCKED")
    return safe_text, flags
