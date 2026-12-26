"""HR/IT Helpdesk AI Agent orchestrating Guardrails -> RAG -> MCP Tools -> Grounded Reply."""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List

from db import HelpdeskDatabase
from guardrails import check_input_guardrails, check_output_guardrails
from mcp_server import HelpdeskMCPServer
from rag_engine import PolicyRAGEngine


@dataclass
class AgentResponse:
    answer: str
    guardrail_verdict: str
    guardrail_flags: List[str] = field(default_factory=list)
    citations: List[str] = field(default_factory=list)
    rag_chunks: List[Dict[str, Any]] = field(default_factory=list)
    mcp_calls: List[Dict[str, Any]] = field(default_factory=list)
    latency_ms: float = 0.0
    db_backend: str = "sqlite"


class HelpdeskAgent:
    """Grounded HR & IT Helpdesk Agent with zero-hallucination refusal & full audit trail."""

    def __init__(
        self,
        db: HelpdeskDatabase,
        rag: PolicyRAGEngine,
        mcp: HelpdeskMCPServer,
    ) -> None:
        self.db = db
        self.rag = rag
        self.mcp = mcp

    def respond(self, query: str, employee_id: str = "EMP001") -> AgentResponse:
        t0 = time.perf_counter()
        emp_profile = self.db.get_employee_profile(employee_id) or {"employee_id": employee_id, "role": "EMPLOYEE"}
        role = str(emp_profile.get("role", "EMPLOYEE"))

        # 1. Input Guardrails (Injection, SQLi, RBAC, PII redaction)
        gr = check_input_guardrails(query, employee_id=employee_id, role=role)
        if not gr.allowed:
            self.db.log_audit(employee_id, "[BLOCKED_QUERY]", gr.verdict, gr.flags, [])
            return AgentResponse(
                answer=gr.reason,
                guardrail_verdict=gr.verdict,
                guardrail_flags=gr.flags,
                latency_ms=round((time.perf_counter() - t0) * 1000, 1),
                db_backend=self.db.backend_name,
            )

        clean_query = gr.sanitized_text
        lower = clean_query.lower()
        mcp_calls: List[Dict[str, Any]] = []
        response_parts: List[str] = []

        # 2. MCP Tool Routing (Deterministic, audited Postgres/SQLite tool calls)
        if any(kw in lower for kw in ("my leave balance", "remaining leave", "how many leaves", "leave balance")):
            res = self.mcp.call_tool("get_leave_balance", {"employee_id": employee_id})
            mcp_calls.append(res)
            if not res["isError"] and res["content"]:
                bal = res["content"]
                response_parts.append(
                    f"Your current leave balance ({employee_id}): "
                    f"**{bal['annual_remaining']} Annual**, **{bal['casual_remaining']} Casual**, "
                    f"and **{bal['sick_remaining']} Sick** days remaining."
                )

        if any(kw in lower for kw in ("my profile", "my manager", "my laptop", "who is my manager", "assigned laptop")):
            res = self.mcp.call_tool("get_employee_profile", {"employee_id": employee_id})
            mcp_calls.append(res)
            if not res["isError"] and res["content"]:
                p = res["content"]
                response_parts.append(
                    f"Profile for **{p['full_name']}** ({p['department']}): "
                    f"Manager is **{p['manager_name']}**, assigned laptop is **{p['laptop_model']}**."
                )

        if any(kw in lower for kw in ("open a ticket", "create a ticket", "raise a ticket", "log a ticket", "phishing")):
            category = "SECURITY" if "phishing" in lower else (
                "HARDWARE" if any(w in lower for w in ("laptop", "screen", "battery")) else (
                    "ACCESS" if any(w in lower for w in ("password", "okta", "mfa", "locked")) else "NETWORK"
                )
            )
            priority = "CRITICAL" if "phishing" in lower else ("P1" if category in ("ACCESS", "HARDWARE") else "P2")
            res = self.mcp.call_tool(
                "create_it_ticket",
                {
                    "employee_id": employee_id,
                    "category": category,
                    "priority": priority,
                    "summary": clean_query[:180],
                },
            )
            mcp_calls.append(res)
            if not res["isError"] and res["content"]:
                tkt = res["content"]
                response_parts.append(
                    f"Created IT ticket **{tkt['ticket_id']}** "
                    f"(`{tkt['category']}` / `{tkt['priority']}`): *\"{tkt['summary']}\"*."
                )

        if any(kw in lower for kw in ("my tickets", "list tickets", "ticket status", "open tickets")):
            res = self.mcp.call_tool("list_employee_tickets", {"employee_id": employee_id})
            mcp_calls.append(res)
            if not res["isError"] and res["content"] is not None:
                tkts = res["content"]
                if tkts:
                    lines = [f"- **{t['ticket_id']}** ({t['category']}, {t['priority']}, {t['status']}): {t['summary']}" for t in tkts[:5]]
                    response_parts.append("Your IT tickets:\n" + "\n".join(lines))
                else:
                    response_parts.append("You currently have no IT tickets.")

        # 3. Grounded Policy RAG Retrieval
        chunks = self.rag.retrieve(clean_query, top_k=2)
        citations = [c.citation for c in chunks]
        if chunks and (not response_parts or any(w in lower for w in ("policy", "sla", "carry", "reimburs", "per-diem", "vpn", "mfa", "phishing", "notice", "medical", "approval", "probation"))):
            top = chunks[0]
            response_parts.append(f"According to **{top.citation}**:\n{top.content}")

        if not response_parts:
            response_parts.append(
                "I couldn't find a high-confidence answer in the HR/IT policy base or your employee records. "
                "Please rephrase or contact `hr-ops@goaified.internal`."
            )

        if gr.verdict == "REDACTED":
            response_parts.insert(0, "*(Note: Sensitive PII in your message was automatically redacted before processing.)*")

        raw_answer = "\n\n".join(response_parts)
        safe_answer, out_flags = check_output_guardrails(raw_answer)
        all_flags = gr.flags + out_flags
        tool_names = [m["tool"] for m in mcp_calls if "tool" in m]

        self.db.log_audit(employee_id, clean_query, gr.verdict, all_flags, tool_names)

        return AgentResponse(
            answer=safe_answer,
            guardrail_verdict=gr.verdict,
            guardrail_flags=all_flags,
            citations=citations,
            rag_chunks=self.rag.to_dict_list(chunks),
            mcp_calls=mcp_calls,
            latency_ms=round((time.perf_counter() - t0) * 1000, 1),
            db_backend=self.db.backend_name,
        )

    def to_dict(self, resp: AgentResponse) -> Dict[str, Any]:
        return asdict(resp)
