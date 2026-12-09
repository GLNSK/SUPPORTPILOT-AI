# SupportPilot AI

**Intelligent Multi-Tenant Customer Support & Automation SaaS Platform**

SupportPilot AI combines enterprise ticket lifecycle management, tenant-isolated Retrieval-Augmented Generation (`pgvector`), explainable AI triage (decoupled sentiment vs. operational urgency), an interactive Human-in-the-Loop AI Copilot, rule-based automation, live SQL analytics, and Razorpay SaaS billing.

---

## Core Architecture

- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, React Router, TanStack React Query, Lucide React, Recharts
- **Backend:** Python, FastAPI, Pydantic v2, SQLAlchemy 2.0 (async), Alembic
- **Database:** PostgreSQL 16 + `pgvector` (with SQLite async local fallback for zero-Docker development)
- **AI & ML:** `scikit-learn` TF-IDF/LogisticRegression intent classifier, decoupled sentiment & urgency scoring, 384-dim embeddings, configurable low-cost LLM Gateway (`Gemini Flash`, `OpenAI-compatible`, `Ollama`, or `Deterministic Grounded Fallback`)
- **Workers & Cache:** Redis + Celery (plus eager mode for local development)

---

## Quick Start (Local Windows / macOS / Linux without Docker)

### 1. Configure Environment
```bash
copy .env.example .env
```

### 2. Backend Setup
```bash
cd backend
.venv\Scripts\python.exe -m alembic upgrade head
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```
OpenAPI docs: `http://localhost:8000/docs`

### 3. Frontend Setup
```bash
cd frontend
npm install
npm run dev
```
App URL: `http://localhost:5173`

### 4. Run Automated Tests
```bash
# Backend (15+ unit, integration, RBAC, tenant-isolation, RAG, security & webhook tests)
cd backend
.venv\Scripts\python.exe -m pytest -v

# Frontend (Vitest component tests + TypeScript production build)
cd frontend
npm run test
npm run build
```

---

## Docker Compose (PostgreSQL + pgvector + Redis + Celery + Nginx)

```bash
copy .env.example .env
docker compose up --build
```

- Frontend & API Proxy: `http://localhost`
- Backend API Docs: `http://localhost:8000/docs`

---

## Documentation

- [Deployment Guide](docs/DEPLOYMENT.md)
- [Demo & Presentation Workflow](docs/DEMO_WORKFLOW.md)
- [Project Report](docs/PROJECT_REPORT.md)
