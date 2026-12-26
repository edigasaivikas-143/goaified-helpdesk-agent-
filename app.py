"""FastAPI Backend for GoAified HR/IT Helpdesk AI Agent (RAG + Postgres MCP + Guardrails + Voice)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from agent import HelpdeskAgent
from db import HelpdeskDatabase
from eval.run_eval import run_evaluation
from mcp_server import HelpdeskMCPServer
from rag_engine import PolicyRAGEngine

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

db = HelpdeskDatabase()
rag = PolicyRAGEngine()
mcp = HelpdeskMCPServer(db)
agent = HelpdeskAgent(db, rag, mcp)

app = FastAPI(
    title="GoAified HR/IT Helpdesk AI Agent",
    description="Voice-enabled RAG + PostgreSQL/SQLite MCP + Guardrails Helpdesk Agent",
    version="1.0.0",
)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class ChatRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)
    employee_id: str = Field(default="EMP001")


@app.get("/", include_in_schema=False)
async def serve_ui() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/status")
async def get_status() -> Dict[str, Any]:
    return {
        "status": "ONLINE",
        "db_backend": db.backend_name,
        "indexed_chunks": len(rag.chunks),
        "mcp_tools": [t["name"] for t in mcp.list_tools()],
    }


@app.post("/api/chat")
async def chat(req: ChatRequest) -> Dict[str, Any]:
    resp = agent.respond(req.query, employee_id=req.employee_id)
    return agent.to_dict(resp)


@app.post("/mcp")
async def mcp_jsonrpc(request: Request) -> Dict[str, Any]:
    """MCP JSON-RPC 2.0 endpoint supporting `tools/list` and `tools/call`."""
    payload = await request.json()
    return mcp.handle_jsonrpc(payload)


@app.get("/api/audit")
async def get_audit_logs(limit: int = 20) -> Dict[str, Any]:
    return {"logs": db.get_audit_logs(limit=limit)}


@app.get("/api/eval")
async def run_eval_endpoint() -> Dict[str, Any]:
    return run_evaluation()


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", "8010"))
    uvicorn.run("app:app", host=os.getenv("HOST", "127.0.0.1"), port=port, reload=False)
