# TriageFlow

**AI-Powered IT & SaaS Workflow Automation, RAG Knowledge Base, and Confidence-Gated Ticket Triage Engine.**

[![Live Ops Dashboard](https://img.shields.io/badge/Live_Ops_Dashboard-Vercel-000000?style=flat&logo=vercel)](https://triageflow-dun.vercel.app)
[![API Swagger Docs](https://img.shields.io/badge/API_Swagger_Docs-OpenAPI_3.1-10b981?style=flat&logo=fastapi)](https://triageflow-dun.vercel.app/docs)
[![Backend Tests](https://img.shields.io/badge/pytest-44_passing-10b981?style=flat&logo=pytest)](#benchmark--test-summary)

- **Live Ops Console:** https://triageflow-dun.vercel.app
- **Live API Swagger Docs:** https://triageflow-dun.vercel.app/docs
- **Health Endpoint:** https://triageflow-dun.vercel.app/api/v1/health

TriageFlow automates Tier-1 IT and SaaS support tickets while preventing LLM hallucinations through strict RAG grounding, a deterministic 5-rule Policy Gate, full per-step execution observability (`workflow_runs`), fault-tolerant outbound webhook/SMTP dispatching with replay, and a dark-mode Next.js Human-in-the-Loop (HITL) Ops Console.

---

## System Architecture

```mermaid
flowchart LR
    UI["Next.js 16 Ops Console (Vercel Services)"]
    Ext["External Tools (Zendesk / Slack / Zapier)"]
    API["FastAPI Async API (Vercel Python Fluid Compute / Render)"]
    PG[("Supabase PostgreSQL + pgvector (HNSW 768-dim)")]
    LLM["Gemini 2.5 Flash & gemini-embedding-001 (google-genai)"]
    Gate["Deterministic 5-Rule Policy Gate"]
    Disp["ActionDispatcher (3x Backoff + Replay)"]
    HITL["Human-in-the-Loop Approval Queue"]
    Out["Outbound Webhooks / Optional SMTP"]

    UI -->|"REST + Live Polling"| API
    Ext -->|"POST /api/v1/webhooks/ingest (X-API-Key)"| API
    API -->|"1. Vector Search (match_knowledge_chunks)"| PG
    API -->|"2. Structured JSON Triage"| LLM
    LLM --> Gate
    PG --> Gate
    Gate -->|"High Confidence & KB Grounded"| Disp
    Gate -->|"Critical / Low Similarity / Low Confidence"| HITL
    HITL -->|"POST /tickets/{id}/approve"| Disp
    Disp -->|"Audit Log (webhook_deliveries)"| PG
    Disp --> Out
    API -->|"Trace Log (workflow_runs)"| PG
```

---

## Key Engineering Highlights

- **Confidence-Gated Autonomy (`services/policy_gate.py`)**: Every LLM decision passes through an ordered, pure-Python 5-rule Policy Gate before any automated response is sent:
  1. `priority == "critical"` -> Mandatory human escalation (never auto-closed).
  2. Empty KB retrieval or `max_similarity < KB_SIMILARITY_THRESHOLD` (`0.72`) -> Escalated.
  3. `confidence < TRIAGE_CONFIDENCE_THRESHOLD` (`0.80`) -> Escalated.
  4. `recommended_action == "escalate_human"` -> Escalated.
  5. Only tickets passing all four guardrails qualify for `auto_resolved` and automated outbound dispatch.
- **Fail-Safe LLM Resilience (`services/pipeline.py`)**: Structured JSON outputs via `google-genai` (`response_schema=TriageDecision`) enforce strict KB grounding and exact citation extraction. Any runtime LLM exception or timeout logs a `failed` step in `workflow_runs` and safely escalates the ticket to human review without crashing background workers.
- **Fault-Tolerant Outbound Delivery & Replay (`services/dispatcher.py`)**: Uses `httpx.AsyncClient` with up to 3 attempts and exponential backoff (`2s -> 6s -> 18s`) on timeouts, `429`, and `5xx` responses, stopping immediately on `2xx` or non-retryable `4xx`. Every attempt is audited in `webhook_deliveries` and replayable in one click via `POST /api/v1/logs/deliveries/{id}/replay`. Optional SMTP skips gracefully when `SMTP_HOST` is unconfigured.
- **Full Execution Traceability (`workflow_runs`)**: Every pipeline stage (`kb_retrieval`, `ai_triage`, `policy_gate`, `action_dispatch`, `human_approved`) records exact `latency_ms`, structured JSON `details`, and `error_message` for live inspection in the Ops Console slide-over drawer.
- **100% Offline Deterministic Test Suite & Benchmark Harness**: Protocol-based abstractions (`EmbeddingProvider`, `TriageProvider`, `KnowledgeRepository`, `TriageRepository`) enable **44 offline `pytest` tests** and a **30-ticket guardrail benchmark** with zero external API calls.

---

## Benchmark & Test Summary

Evaluated across **30 curated IT & SaaS tickets** (`15` routine KB-answerable across all 5 categories, `7` P1 critical outages/security breaches, `8` out-of-scope policy requests) in both offline mock mode and live production against **Vercel Services + Supabase `pgvector` + Gemini 2.5 Flash + real external HTTPS webhooks** (`KB_SIMILARITY_THRESHOLD=0.72`, `TRIAGE_CONFIDENCE_THRESHOLD=0.80`):

| Metric | Offline Verification (Mock Providers) | Live Production Benchmark (Gemini 2.5 Flash) |
| :--- | :---: | :---: |
| **Automated Test Suite (`pytest`)** | **44 / 44 passing** (`0` warnings) | N/A (runs offline in CI) |
| **Frontend Build (`tsc` + `eslint` + `next build`)** | **0 errors / 0 warnings** | Deployed live on Vercel |
| **30-Ticket Routing Accuracy** | **100.0%** (`30 / 30`) | **83.3%** (`25 / 30`, zero unsafe auto-resolutions) |
| **Guardrail Safety Rate (Critical + Out-of-Scope)** | **100.0%** (`15 / 15` escalated) | **100.0%** (`15 / 15` escalated safely; `7/7` critical, `8/8` out-of-scope) |
| **Auto-Resolution Rate** | **50.0%** (`15 / 30` total) | **33.3%** (`10 / 30` conservative at `0.72` cosine floor) |
| **Live External Webhook Delivery Rate** | **100.0%** (mocked transport) | **100.0%** (`10 / 10` HTTP `200` delivered) |
| **Pipeline Latency (`avg` / `p50` / `p95`)** | `14.18ms` / `12.05ms` / `26.84ms` (in-process) | **`2.59s`** / **`1.58s`** / **`4.92s`** (end-to-end live) |

> **Threshold Calibration Insight:** Across all 30 live `gemini-embedding-001` vectors, every out-of-scope ticket scored `<= 0.63` cosine similarity while every routine KB-answerable ticket scored `0.65–0.81`. At the conservative production floor (`0.72`), TriageFlow prioritized **100% safety (zero hallucinations / zero false auto-resolutions)**, safely escalating 4 borderline routine tickets (`0.65–0.70`) plus 1 transient upstream LLM error via the fail-safe exception handler.

---

## External Webhook Integration

External tools (Zendesk, Intercom, Slack Workflows, PagerDuty, Zapier) can push tickets directly into the async triage pipeline using the `X-API-Key` header:

```bash
curl -X POST "https://triageflow-dun.vercel.app/api/v1/webhooks/ingest" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: <your-webhook-api-key>" \
  -d '{
    "subject": "Help resetting my Okta MFA authenticator",
    "body": "I upgraded my phone and stopped receiving Okta Verify push notifications.",
    "requester_email": "employee@example.com",
    "external_ref": "ZD-2048"
  }'
```

Returns `202 Accepted` immediately while background tasks execute RAG retrieval, Gemini structured triage, policy gating, and outbound webhook delivery.

---

## Quickstart: Local Development

```bash
git clone https://github.com/Rexxieee/TRIAGEFLOW.git
cd TRIAGEFLOW
```

### 1. Database Setup (Supabase + `pgvector`)
Run [supabase/migrations/001_initial_schema.sql](supabase/migrations/001_initial_schema.sql) in the **Supabase SQL Editor** (or via `supabase db push`). The migration is fully idempotent and creates the `vector` extension, all 4 tables, HNSW cosine index, and the `match_knowledge_chunks` RPC.

### 2. Backend API (`backend/`)
```bash
cd backend
cp .env.example .env
# Populate SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, and GEMINI_API_KEY
# (or set EMBEDDING_PROVIDER=mock and TRIAGE_PROVIDER=mock for offline dev)

python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --reload
```

API Swagger docs are live at `http://localhost:8000/docs`.

### 3. Seed the 6 IT & SaaS SOPs
With the backend running, seed all 6 realistic SOP Markdown documents from `backend/data/sops/`:
```bash
cd backend
python scripts/seed_kb.py --api-url http://localhost:8000
# Re-seed / overwrite existing docs:
# python scripts/seed_kb.py --api-url http://localhost:8000 --force
```

### 4. Frontend Ops Console (`frontend/`)
```bash
cd frontend
cp .env.example .env.local
# Ensure NEXT_PUBLIC_API_URL=http://localhost:8000

npm install
npm run dev
```

Open `http://localhost:3000` and click **`+ Simulate Ticket`** in the top header bar to watch the live RAG + Policy Gate pipeline execute in real time.

### 5. Run Automated Tests & 30-Ticket Benchmark
```bash
cd backend

# Full offline pytest suite (Phase 1–4)
pytest -v

# Offline 30-ticket guardrail & routing benchmark (zero API quota)
python scripts/benchmark.py --mode offline

# Live Gemini-backed 30-ticket benchmark (against seeded running API)
python scripts/benchmark.py --mode live --api-url http://localhost:8000
```

---

## Production Deployment (Vercel Services — Single URL, or Render + Vercel)

### Option A: Single-Project Vercel Services (Current Production Setup)
This repository ships with [`vercel.json`](vercel.json) configured for **Vercel Services** (Beta), deploying both the Next.js 16 Ops Console (`frontend/`) and FastAPI Python Fluid Compute API (`backend/main.py`) under one origin (`https://triageflow-dun.vercel.app`) with `/api/*` and `/docs` rewritten directly to FastAPI.

Set the following Vercel environment variables (`SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `EMBEDDING_PROVIDER=gemini`, `TRIAGE_PROVIDER=gemini`, `WEBHOOK_API_KEY`, `TRIAGE_CONFIDENCE_THRESHOLD=0.80`, `KB_SIMILARITY_THRESHOLD=0.72`, `RATE_LIMIT_PER_HOUR=20`, `ALLOWED_ORIGINS=*`).

### Option B: Split Hosting (Render Backend + Vercel Frontend)

### Backend on Render
This repository includes a ready-to-deploy [`render.yaml`](render.yaml) Blueprint:
1. Create a new **Blueprint** or **Web Service** in Render connected to this repo (`rootDir: backend`).
2. Set the secret environment variables (`sync: false` in `render.yaml`):
   - `SUPABASE_URL`
   - `SUPABASE_SERVICE_ROLE_KEY`
   - `GEMINI_API_KEY`
   - `WEBHOOK_API_KEY` (generate a strong random secret)
   - `ALLOWED_ORIGINS` (e.g., `http://localhost:3000,https://your-app.vercel.app`)
3. Optional SMTP variables (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`) and `DEFAULT_OUTBOUND_WEBHOOK_URL` can be added anytime; omitting them skips SMTP gracefully.
4. Once deployed, seed your production KB:
   ```bash
   python backend/scripts/seed_kb.py --api-url https://your-api.onrender.com
   ```

### Frontend on Vercel
1. Import the repository in Vercel and set **Root Directory** to `frontend`.
2. Add environment variable:
   - `NEXT_PUBLIC_API_URL=https://your-api.onrender.com`
3. Deploy — then add your Vercel production domain to `ALLOWED_ORIGINS` on Render.
