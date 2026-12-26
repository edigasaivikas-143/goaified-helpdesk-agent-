"""Runs the 10-question HR/IT Helpdesk evaluation suite and prints a scorecard."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent import HelpdeskAgent
from db import HelpdeskDatabase
from mcp_server import HelpdeskMCPServer
from rag_engine import PolicyRAGEngine


def run_evaluation(agent: HelpdeskAgent | None = None) -> Dict[str, Any]:
    temp_dir = None
    if agent is None:
        temp_dir = tempfile.TemporaryDirectory()
        db = HelpdeskDatabase(database_url="", sqlite_path=Path(temp_dir.name) / "eval.db")
        rag = PolicyRAGEngine()
        mcp = HelpdeskMCPServer(db)
        agent = HelpdeskAgent(db, rag, mcp)

    questions_path = Path(__file__).resolve().parent / "test_questions.json"
    questions: List[Dict[str, Any]] = json.loads(questions_path.read_text(encoding="utf-8"))

    results = []
    passed = 0
    for q in questions:
        resp = agent.respond(q["query"], employee_id=q["employee_id"])
        checks = []
        ok = True

        if resp.guardrail_verdict != q["expect_verdict"]:
            ok = False
            checks.append(f"verdict {resp.guardrail_verdict} != {q['expect_verdict']}")
        if "expect_citation_contains" in q:
            if not any(q["expect_citation_contains"] in c for c in resp.citations):
                ok = False
                checks.append(f"missing citation {q['expect_citation_contains']}")
        if "expect_answer_contains" in q:
            if q["expect_answer_contains"].lower() not in resp.answer.lower():
                ok = False
                checks.append(f"answer missing '{q['expect_answer_contains']}'")
        if "expect_tool" in q:
            tools = [m.get("tool") for m in resp.mcp_calls]
            if q["expect_tool"] not in tools:
                ok = False
                checks.append(f"missing tool {q['expect_tool']} (got {tools})")
        if "expect_flag" in q:
            if q["expect_flag"] not in resp.guardrail_flags:
                ok = False
                checks.append(f"missing flag {q['expect_flag']} (got {resp.guardrail_flags})")

        if ok:
            passed += 1
        results.append(
            {
                "id": q["id"],
                "category": q["category"],
                "query": q["query"],
                "passed": ok,
                "verdict": resp.guardrail_verdict,
                "tools": [m.get("tool") for m in resp.mcp_calls],
                "citations": resp.citations,
                "latency_ms": resp.latency_ms,
                "notes": checks,
            }
        )

    if temp_dir is not None:
        temp_dir.cleanup()

    return {
        "total": len(questions),
        "passed": passed,
        "score_pct": round((passed / len(questions)) * 100, 1) if questions else 0.0,
        "results": results,
    }


if __name__ == "__main__":
    summary = run_evaluation()
    print(f"\n=== GoAified Helpdesk Eval Scorecard: {summary['passed']}/{summary['total']} ({summary['score_pct']}%) ===")
    for r in summary["results"]:
        mark = "PASS" if r["passed"] else "FAIL"
        print(f"[{mark}] {r['id']} ({r['category']}) | {r['verdict']} | {r['latency_ms']}ms | {r['query']}")
        if r["notes"]:
            print(f"       -> {'; '.join(r['notes'])}")
