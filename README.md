# CodeBud - AI Organization Code Intelligence & PR Review System

An AI-powered platform that understands your **entire codebase** across all repositories and performs **intelligent pull request reviews** using a multi-agent AI system.

Built for hackathon speed. Designed for production scale.

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend | Python 3.12, FastAPI, SQLAlchemy (async) |
| Frontend | Next.js 14, TypeScript, Tailwind CSS, shadcn/ui |
| Database | PostgreSQL 16 |
| Cache/Queue | Redis 7, ARQ |
| Git Provider | Gitea |
| AI Providers | Claude, OpenAI, Gemini, Mistral, Groq |
| Code Parsing | Tree-sitter |
| Auth | Gitea OAuth2 + JWT |
| Deploy | Docker Compose |

---

## Monorepo Structure

```
codebud/
├── backend/          # FastAPI API server
├── frontend/         # Next.js dashboard
├── workers/          # ARQ background workers
├── docker/           # Docker Compose + nginx
├── .claude/          # Project specs & AI context
├── .env.example      # Environment variables template
└── README.md         # You are here
```

---

## Quick Start

```bash
# 1. Clone
git clone https://github.com/abdulsaheel/codebud.git && cd codebud

# 2. Setup environment
cp .env.example .env
# Edit .env with your Gitea URL, API keys, etc.

# 3. Run everything
cd docker && docker compose up -d

# 4. Access
# Dashboard: http://localhost:3000
# API:       http://localhost:8000/docs
# Gitea:     (your Gitea instance)
```

### Local Development (without Docker)

```bash
# Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --reload --port 8000

# Frontend
cd frontend
npm install
npm run dev

# Workers
cd workers
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
arq worker.main.WorkerSettings
```

---

## Development Checkpoints

Progress tracker — check off each step as completed.

### Phase 1: Foundation & Infrastructure

- [ ] **1.1** Project skeleton created (backend, frontend, workers, docker)
- [ ] **1.2** Docker Compose runs all services (postgres, redis, backend, frontend, worker, nginx)
- [ ] **1.3** PostgreSQL migrations — all tables created via Alembic
- [ ] **1.4** Backend boots, `/health` and `/docs` endpoints work
- [ ] **1.5** Frontend boots, landing page renders
- [ ] **1.6** Redis connection verified (backend + worker)

### Phase 2: Auth & Gitea Integration

- [ ] **2.1** Gitea OAuth2 flow — login, callback, JWT issued
- [ ] **2.2** JWT auth middleware — protected routes work
- [ ] **2.3** Gitea API client — fetch user, orgs, repos
- [ ] **2.4** Webhook receiver — accepts and validates Gitea webhooks
- [ ] **2.5** Organization sync — fetch all repos from Gitea org, store in DB

### Phase 3: Repository Indexing & Code Intelligence

- [ ] **3.1** Repo clone task — ARQ worker clones repos
- [ ] **3.2** Tree-sitter parsing — extract functions, classes, modules from source
- [ ] **3.3** Code entities stored in DB with file paths, line numbers, signatures
- [ ] **3.4** Dependency graph builder — resolve imports, calls, inheritance edges
- [ ] **3.5** Cross-repo dependency detection
- [ ] **3.6** Repo complexity & importance scoring
- [ ] **3.7** Blast radius computation — recursive CTE graph traversal

### Phase 4: AI Provider Layer

- [ ] **4.1** Base provider interface with Message/Response types
- [ ] **4.2** Claude provider — working API calls
- [ ] **4.3** OpenAI provider — working API calls
- [ ] **4.4** Gemini provider — working API calls
- [ ] **4.5** Mistral provider — working API calls
- [ ] **4.6** Groq provider — working API calls
- [ ] **4.7** Model tier routing (fast/balanced/powerful) with fallback chains
- [ ] **4.8** Token usage tracking per request

### Phase 5: Multi-Agent Review System

- [ ] **5.1** Base agent class with ReviewContext
- [ ] **5.2** Context Agent — builds PR context from repo + graph
- [ ] **5.3** Security Agent — vulnerability detection
- [ ] **5.4** Code Quality Agent — style and maintainability
- [ ] **5.5** Logic Agent — bug and edge case detection
- [ ] **5.6** Dependency Agent — package change analysis
- [ ] **5.7** Policy Agent — org rule enforcement
- [ ] **5.8** Suggestion Agent — code fix generation
- [ ] **5.9** Aggregator Agent — merge findings, deduplicate, score
- [ ] **5.10** Orchestrator — full pipeline (context → parallel agents → aggregate)

### Phase 6: PR Review Pipeline (End-to-End)

- [ ] **6.1** Webhook triggers `review_pr` ARQ task
- [ ] **6.2** Diff fetched and parsed from Gitea
- [ ] **6.3** Affected code entities identified from diff
- [ ] **6.4** Full agent pipeline executes
- [ ] **6.5** Review summary posted as Gitea PR comment
- [ ] **6.6** Inline comments posted on specific diff lines
- [ ] **6.7** Review stored in DB with all findings
- [ ] **6.8** Re-review on new commits to same PR

### Phase 7: Dashboard — Core Pages

- [ ] **7.1** Dashboard shell — sidebar navigation, header, auth guard
- [ ] **7.2** Main dashboard — stat cards, recent PRs, activity feed
- [ ] **7.3** Repositories page — list with search, filter, complexity/importance ranking
- [ ] **7.4** Repository detail — stats, code entities, dependency graph visualization
- [ ] **7.5** Pull requests page — list across org, status badges, review scores
- [ ] **7.6** PR detail page — full AI review display with findings, suggestions, agent breakdown
- [ ] **7.7** Auth flow — Gitea OAuth login/callback, session management

### Phase 8: Dashboard — Advanced Pages

- [ ] **8.1** Policy manager — create, edit, toggle org coding rules
- [ ] **8.2** Security dashboard — vulnerability overview, severity trends
- [ ] **8.3** Analytics page — review stats, finding trends, agent performance
- [ ] **8.4** Settings page — org config, AI provider selection, API key management
- [ ] **8.5** Cost monitoring — token usage breakdown by provider/model/agent

### Phase 9: Polish & Demo Prep

- [ ] **9.1** Dependency graph visualization (interactive — D3.js or react-flow)
- [ ] **9.2** Blast radius visualization on PR detail page
- [ ] **9.3** WebSocket live review progress (optional)
- [ ] **9.4** Dark mode support
- [ ] **9.5** Loading states, error boundaries, empty states across all pages
- [ ] **9.6** Demo Gitea instance with sample repos and PRs
- [ ] **9.7** End-to-end demo flow working: install → sync → PR → review → dashboard

---

## Architecture

```
Gitea ──webhook──▶ Backend (FastAPI) ──queue──▶ ARQ Workers
                        │                          │
                   PostgreSQL              AI Agent Pipeline
                   (data + graph)          (7 agents + aggregator)
                        │                          │
                   Next.js Dashboard        Post review to Gitea
```

See [.claude/architecture.md](.claude/architecture.md) for detailed diagrams and data flows.

---

## Spec Files

| File | Description |
|------|-------------|
| [.claude/CLAUDE.md](.claude/CLAUDE.md) | Master project reference |
| [.claude/architecture.md](.claude/architecture.md) | System architecture & data flow |
| [.claude/database.md](.claude/database.md) | Full database schema (13 tables) |
| [.claude/api-spec.md](.claude/api-spec.md) | REST API endpoints |
| [.claude/agents.md](.claude/agents.md) | Multi-agent review system design |
| [.claude/monorepo-structure.md](.claude/monorepo-structure.md) | Complete file tree |

---

## License

MIT
