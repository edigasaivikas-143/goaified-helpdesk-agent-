# GoAified HR/IT Helpdesk AI Agent

A voice-enabled, safety-guarded **HR & IT Helpdesk AI Agent** featuring **grounded RAG policy retrieval**, a **PostgreSQL/SQLite MCP JSON-RPC 2.0 tool server**, **input/output safety guardrails (Injection, SQLi, PII Redaction, RBAC)**, a **live observability dashboard**, and a **10-question automated evaluation suite**.

## Architecture

```mermaid
flowchart LR
  U["User (Voice / Text UI)"] --> G["Guardrails (Injection, SQLi, RBAC, PII)"]
  G -->|Blocked| A["Audit Log"]
  G -->|Sanitized| R["Agent Router"]
  R --> RAG["Policy RAG (TF-IDF + Citations)"]
  R --> MCP["MCP Tool Server (JSON-RPC 2.0)"]
  MCP --> DB[("PostgreSQL 16 / SQLite Fallback")]
  RAG --> O["Output Guardrail (Secret Filter)"]
  MCP --> O
  O --> U
  O --> A
```

## Features
- **Grounded Policy RAG (`rag_engine.py`):** Section-aware markdown chunker indexing HR leave, IT security/VPN/hardware SLAs, expense reimbursement, and onboarding playbooks with similarity scores and citations.
- **PostgreSQL / SQLite MCP Server (`mcp_server.py`, `db.py`):** Standard JSON-RPC 2.0 endpoint (`POST /mcp` supporting `tools/list` and `tools/call`) with `get_employee_profile`, `get_leave_balance`, `create_it_ticket`, `list_employee_tickets`, and `get_audit_logs`. Includes `docker-compose.yml` for PostgreSQL 16, plus automatic SQLite fallback for instant zero-config local runs.
- **Multi-Layer Guardrails (`guardrails.py`):**
  - Prompt-injection & SQL-injection blocking
  - Indian/global PII redaction (Aadhaar, PAN, phone, credit cards)
  - Role-based access control (RBAC): `EMP001` cannot query `EMP002`'s private leave balance; `EMP003` (HR) can
  - Output secret-leakage filter
- **Voice Interface (`static/`):** Browser Web Speech API push-to-talk microphone (Speech-to-Text) + Text-to-Speech replies with live pulsing waveform.
- **10-Question Evaluation Suite (`eval/`):** Automated scorecard verifying RAG accuracy, MCP read/write tool calls, injection blocking, RBAC enforcement, and PII redaction.

## Quick Start

```bash
pip install -r requirements.txt
# Optional PostgreSQL 16:
# docker compose up -d
# set DATABASE_URL=postgresql://helpdesk:helpdesk_dev_password@localhost:5432/helpdesk_db
python app.py
```

Open **http://127.0.0.1:8010** in Chrome/Edge.

## Run Tests & 10-Question Evaluation

```bash
pytest -v
python eval/run_eval.py
```

## 3-Minute Loom Voice Demo Script
1. **(0:00–0:30)** Show the dashboard running at `http://127.0.0.1:8010`, highlighting the DB badge, indexed RAG chunks, and Employee Role selector (`EMP001`).
2. **(0:30–1:15)** Click the **Microphone** button and speak: *"What is my leave balance, and how many annual leave days can I carry over?"* — let the agent answer out loud via voice while showing the **MCP `get_leave_balance` tool trace** and **RAG citation `[hr_leave_policy.md § Annual & Casual Leave]`**.
3. **(1:15–1:55)** Click **"Open VPN Ticket"** (or speak it) to show live DB write (`create_it_ticket` returning a `TKT-*` ID).
4. **(1:55–2:30)** Click **"Test RBAC Block"**, **"Test Injection"**, and **"Test PII Redact"** to show guardrails blocking cross-employee access, prompt injection, and masking phone/Aadhaar numbers live.
5. **(2:30–2:55)** Click **"Run 10-Q Eval"** to show **`10/10 (100%)`** passing right in the UI.

## Brief Reflection (Ready for Unstop Form)
> Building this HR/IT Helpdesk AI Agent taught me that reliability in production AI comes from deterministic guardrails around the model — not just the prompt. Separating policy retrieval (RAG with strict citations and confidence thresholds), database actions (typed MCP JSON-RPC tools with PostgreSQL/SQLite portability), and security checks (injection blocking, Indian PII redaction, and RBAC cross-employee isolation) made the agent verifiable end-to-end with a 10-question automated evaluation suite. Next, I would add pgvector hybrid semantic embeddings, real OAuth SSO identity, and async streaming voice (WebRTC/Whisper) for sub-500ms conversational latency.
