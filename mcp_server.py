"""Model Context Protocol (MCP) compatible tool server backed by PostgreSQL / SQLite.

Exposes:
- `list_tools()`: MCP tool schemas (name, description, inputSchema)
- `call_tool(name, arguments)`: executes typed DB tool call and returns structured result
- `handle_jsonrpc(payload)`: JSON-RPC 2.0 endpoint (`tools/list`, `tools/call`)
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List

from db import HelpdeskDatabase


class HelpdeskMCPServer:
    """Typed MCP tool server for HR & IT helpdesk database operations."""

    def __init__(self, db: HelpdeskDatabase) -> None:
        self.db = db
        self._schemas: List[Dict[str, Any]] = [
            {
                "name": "get_employee_profile",
                "description": "Fetch employee profile, department, manager, and assigned laptop model.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"employee_id": {"type": "string"}},
                    "required": ["employee_id"],
                },
            },
            {
                "name": "get_leave_balance",
                "description": "Fetch remaining Annual, Casual, and Sick leave balances for an employee.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"employee_id": {"type": "string"}},
                    "required": ["employee_id"],
                },
            },
            {
                "name": "create_it_ticket",
                "description": "Create a new IT support ticket (hardware, VPN, access, security).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "employee_id": {"type": "string"},
                        "category": {"type": "string"},
                        "priority": {"type": "string"},
                        "summary": {"type": "string"},
                    },
                    "required": ["employee_id", "category", "priority", "summary"],
                },
            },
            {
                "name": "list_employee_tickets",
                "description": "List all IT tickets opened by the employee.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"employee_id": {"type": "string"}},
                    "required": ["employee_id"],
                },
            },
            {
                "name": "get_audit_logs",
                "description": "Retrieve recent guardrail & MCP tool audit logs.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"limit": {"type": "integer"}},
                },
            },
        ]
        self._handlers: Dict[str, Callable[[Dict[str, Any]], Any]] = {
            "get_employee_profile": lambda a: self.db.get_employee_profile(a["employee_id"]),
            "get_leave_balance": lambda a: self.db.get_leave_balance(a["employee_id"]),
            "create_it_ticket": lambda a: self.db.create_it_ticket(
                employee_id=a["employee_id"],
                category=a["category"],
                priority=a["priority"],
                summary=a["summary"],
            ),
            "list_employee_tickets": lambda a: self.db.list_employee_tickets(a["employee_id"]),
            "get_audit_logs": lambda a: self.db.get_audit_logs(int(a.get("limit", 15))),
        }

    def list_tools(self) -> List[Dict[str, Any]]:
        return list(self._schemas)

    def call_tool(self, name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        handler = self._handlers.get(name)
        if handler is None:
            return {"isError": True, "error": f"Unknown MCP tool: {name}"}
        try:
            result = handler(arguments)
            return {"isError": False, "tool": name, "backend": self.db.backend_name, "content": result}
        except Exception as exc:
            return {"isError": True, "tool": name, "error": str(exc)}

    def handle_jsonrpc(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        req_id = payload.get("id")
        method = payload.get("method", "")
        params = payload.get("params") or {}

        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": self.list_tools()}}
        if method == "tools/call":
            tool_name = str(params.get("name", ""))
            args = params.get("arguments") or {}
            res = self.call_tool(tool_name, args)
            return {"jsonrpc": "2.0", "id": req_id, "result": res}
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }
