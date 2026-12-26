"""Database layer supporting PostgreSQL (via DATABASE_URL) with zero-setup SQLite fallback.

Tables:
- employees
- leave_balances
- it_tickets
- audit_logs
"""

from __future__ import annotations

import contextlib
import json
import os
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

IST = timezone(timedelta(hours=5, minutes=30))
DEFAULT_SQLITE_PATH = Path(__file__).resolve().parent / "data" / "helpdesk.db"


class HelpdeskDatabase:
    """Unified repository interface over PostgreSQL or SQLite."""

    def __init__(
        self,
        database_url: Optional[str] = None,
        sqlite_path: Optional[Path] = None,
    ) -> None:
        self.database_url = (database_url if database_url is not None else os.getenv("DATABASE_URL", "")).strip()
        self.use_postgres = self.database_url.startswith("postgres")
        self.sqlite_path = sqlite_path or DEFAULT_SQLITE_PATH
        if not self.use_postgres:
            self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema_and_seed()

    @property
    def backend_name(self) -> str:
        return "postgresql" if self.use_postgres else "sqlite"

    @contextlib.contextmanager
    def _connect(self):
        if self.use_postgres:
            import psycopg  # type: ignore
            from psycopg.rows import dict_row  # type: ignore

            conn = psycopg.connect(self.database_url, row_factory=dict_row)
        else:
            conn = sqlite3.connect(self.sqlite_path)
            conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def _placeholder(self) -> str:
        return "%s" if self.use_postgres else "?"

    def _init_schema_and_seed(self) -> None:
        p = self._placeholder()
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS employees (
                    employee_id TEXT PRIMARY KEY,
                    full_name TEXT NOT NULL,
                    email TEXT NOT NULL,
                    department TEXT NOT NULL,
                    role TEXT NOT NULL,
                    manager_name TEXT NOT NULL,
                    laptop_model TEXT NOT NULL
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS leave_balances (
                    employee_id TEXT PRIMARY KEY,
                    annual_remaining INTEGER NOT NULL,
                    casual_remaining INTEGER NOT NULL,
                    sick_remaining INTEGER NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS it_tickets (
                    ticket_id TEXT PRIMARY KEY,
                    employee_id TEXT NOT NULL,
                    category TEXT NOT NULL,
                    priority TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_logs (
                    log_id TEXT PRIMARY KEY,
                    employee_id TEXT NOT NULL,
                    query TEXT NOT NULL,
                    guardrail_verdict TEXT NOT NULL,
                    flags_json TEXT NOT NULL,
                    tools_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )

            # Seed sample employees idempotently
            now_str = datetime.now(IST).isoformat()
            employees = [
                ("EMP001", "Ediga Sai Vikas", "edigasaivikas@gmail.com", "AI Engineering", "EMPLOYEE", "Ananya Rao", "ThinkPad X1 Carbon Gen 12"),
                ("EMP002", "Rohan Kulkarni", "rohan.k@goaified.internal", "Platform", "EMPLOYEE", "Vikram Menon", "MacBook Pro M3 Pro"),
                ("EMP003", "Priya Sharma", "priya.hr@goaified.internal", "People Ops", "HR", "Meera Nair", "Dell Latitude 7440"),
            ]
            for emp in employees:
                if self.use_postgres:
                    cur.execute(
                        """
                        INSERT INTO employees (employee_id, full_name, email, department, role, manager_name, laptop_model)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (employee_id) DO NOTHING
                        """,
                        emp,
                    )
                else:
                    cur.execute(
                        """
                        INSERT OR IGNORE INTO employees (employee_id, full_name, email, department, role, manager_name, laptop_model)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        emp,
                    )

            balances = [
                ("EMP001", 12, 5, 8, now_str),
                ("EMP002", 9, 3, 10, now_str),
                ("EMP003", 15, 6, 9, now_str),
            ]
            for bal in balances:
                if self.use_postgres:
                    cur.execute(
                        """
                        INSERT INTO leave_balances (employee_id, annual_remaining, casual_remaining, sick_remaining, updated_at)
                        VALUES (%s, %s, %s, %s, %s)
                        ON CONFLICT (employee_id) DO NOTHING
                        """,
                        bal,
                    )
                else:
                    cur.execute(
                        """
                        INSERT OR IGNORE INTO leave_balances (employee_id, annual_remaining, casual_remaining, sick_remaining, updated_at)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        bal,
                    )

            # Seed one initial IT ticket for EMP001
            if self.use_postgres:
                cur.execute(
                    """
                    INSERT INTO it_tickets (ticket_id, employee_id, category, priority, summary, status, created_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (ticket_id) DO NOTHING
                    """,
                    ("TKT-1001", "EMP001", "NETWORK", "P2", "Intermittent VPN disconnect on home Wi-Fi", "OPEN", now_str),
                )
            else:
                cur.execute(
                    """
                    INSERT OR IGNORE INTO it_tickets (ticket_id, employee_id, category, priority, summary, status, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    ("TKT-1001", "EMP001", "NETWORK", "P2", "Intermittent VPN disconnect on home Wi-Fi", "OPEN", now_str),
                )
            conn.commit()

    def get_employee_profile(self, employee_id: str) -> Optional[Dict[str, Any]]:
        p = self._placeholder()
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(f"SELECT * FROM employees WHERE employee_id = {p}", (employee_id.upper(),))
            row = cur.fetchone()
            return dict(row) if row else None

    def get_leave_balance(self, employee_id: str) -> Optional[Dict[str, Any]]:
        p = self._placeholder()
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(f"SELECT * FROM leave_balances WHERE employee_id = {p}", (employee_id.upper(),))
            row = cur.fetchone()
            return dict(row) if row else None

    def create_it_ticket(
        self,
        employee_id: str,
        category: str,
        priority: str,
        summary: str,
    ) -> Dict[str, Any]:
        p = self._placeholder()
        ticket_id = f"TKT-{uuid.uuid4().hex[:6].upper()}"
        now_str = datetime.now(IST).isoformat()
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                f"""
                INSERT INTO it_tickets (ticket_id, employee_id, category, priority, summary, status, created_at)
                VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p})
                """,
                (ticket_id, employee_id.upper(), category.upper(), priority.upper(), summary.strip(), "OPEN", now_str),
            )
            conn.commit()
        return {
            "ticket_id": ticket_id,
            "employee_id": employee_id.upper(),
            "category": category.upper(),
            "priority": priority.upper(),
            "summary": summary.strip(),
            "status": "OPEN",
            "created_at": now_str,
        }

    def list_employee_tickets(self, employee_id: str) -> List[Dict[str, Any]]:
        p = self._placeholder()
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                f"SELECT * FROM it_tickets WHERE employee_id = {p} ORDER BY created_at DESC",
                (employee_id.upper(),),
            )
            return [dict(r) for r in cur.fetchall()]

    def log_audit(
        self,
        employee_id: str,
        query: str,
        guardrail_verdict: str,
        flags: List[str],
        tools: List[str],
    ) -> Dict[str, Any]:
        p = self._placeholder()
        log_id = f"AUD-{uuid.uuid4().hex[:8].upper()}"
        now_str = datetime.now(IST).isoformat()
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                f"""
                INSERT INTO audit_logs (log_id, employee_id, query, guardrail_verdict, flags_json, tools_json, created_at)
                VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p})
                """,
                (log_id, employee_id.upper(), query, guardrail_verdict, json.dumps(flags), json.dumps(tools), now_str),
            )
            conn.commit()
        return {"log_id": log_id, "created_at": now_str}

    def get_audit_logs(self, limit: int = 20) -> List[Dict[str, Any]]:
        p = self._placeholder()
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(f"SELECT * FROM audit_logs ORDER BY created_at DESC LIMIT {p}", (int(limit),))
            rows = []
            for r in cur.fetchall():
                d = dict(r)
                d["flags"] = json.loads(d.pop("flags_json", "[]"))
                d["tools"] = json.loads(d.pop("tools_json", "[]"))
                rows.append(d)
            return rows
