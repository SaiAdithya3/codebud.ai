# Architecture

## System Overview

```
┌─────────────┐     ┌──────────────┐     ┌─────────────┐
│   Gitea      │────▶│  Webhooks    │────▶│  Backend    │
│   Instance   │     │  (PR events) │     │  (FastAPI)  │
└─────────────┘     └──────────────┘     └──────┬──────┘
                                                │
                          ┌─────────────────────┼─────────────────────┐
                          │                     │                     │
                    ┌─────▼─────┐      ┌───────▼───────┐    ┌───────▼───────┐
                    │ PostgreSQL │      │    Redis      │    │   ARQ Workers │
                    │ (data +   │      │ (cache +      │    │ (background   │
                    │  graph)   │      │  task queue)  │    │  processing)  │
                    └───────────┘      └───────────────┘    └───────┬───────┘
                                                                    │
                                                          ┌─────────▼─────────┐
                                                          │  AI Agent System  │
                                                          │  (Orchestrator)   │
                                                          └─────────┬─────────┘
                                              ┌───────┬───────┬─────┴────┬────────┐
                                              ▼       ▼       ▼          ▼        ▼
                                          Context  Security  Quality   Logic   Dependency
                                          Agent    Agent     Agent     Agent   Agent
                                              │       │       │          │        │
                                              └───────┴───────┴──────────┴────────┘
                                                              │
                                                     ┌────────▼────────┐
                                                     │   Aggregator    │
                                                     │   Agent         │
                                                     └────────┬────────┘
                                                              │
                                                     ┌────────▼────────┐
                                                     │  Post Review    │
                                                     │  to Gitea PR    │
                                                     └─────────────────┘

┌──────────────┐
│  Next.js     │──────▶ Backend API (/api/v1/)
│  Dashboard   │
└──────────────┘
```

## Data Flow

### 1. Organization Onboarding
1. User authenticates via Gitea OAuth2
2. Backend fetches all org repos via Gitea API
3. ARQ worker queued: `sync_repos` — stores repo metadata in Postgres
4. ARQ worker queued: `index_repo` (per repo) — Tree-sitter parses code, extracts entities
5. ARQ worker queued: `build_graph` — builds dependency edges between code entities
6. Repo complexity/importance scores computed and stored

### 2. PR Review Pipeline
1. Gitea webhook fires on PR open/update → hits `POST /api/v1/webhooks/gitea`
2. Backend validates webhook signature, creates PR record
3. ARQ task `review_pr` enqueued with PR metadata
4. Worker fetches full diff from Gitea API
5. **Orchestrator** kicks off agents concurrently:
   - **Context Agent**: Gathers repo context, affected files, dependency graph neighbors
   - **Security Agent**: Scans diff for vulnerabilities (hardcoded secrets, injection, etc.)
   - **Code Quality Agent**: Style, complexity, maintainability issues
   - **Logic Agent**: Potential logic bugs, edge cases, race conditions
   - **Dependency Agent**: Package changes, version impacts
   - **Policy Agent**: Checks org-defined rules
   - **Suggestion Agent**: Generates code fix suggestions
6. **Aggregator Agent**: Merges all findings, deduplicates, assigns severity, produces final review
7. Review posted to Gitea PR as comment (summary) + inline comments (specific lines)
8. Review stored in Postgres for dashboard

### 3. AI Provider Strategy
- Each agent specifies its preferred model tier (fast/balanced/powerful)
- Provider router maps tier to actual model:
  - **Fast**: Groq (llama), Mistral
  - **Balanced**: Claude Haiku, GPT-4o-mini, Gemini Flash
  - **Powerful**: Claude Sonnet/Opus, GPT-4o, Gemini Pro
- Fallback chain: if primary provider fails, try next in tier
- Token usage tracked per review for cost monitoring

### 4. Dependency Graph Model
Stored in Postgres using adjacency tables (no Neo4j needed):
- `code_entities` — nodes (functions, classes, modules, files)
- `dependencies` — edges (imports, calls, inherits, uses)
- Graph queries via recursive CTEs for blast radius analysis
- Materialized views for frequently accessed paths

## Key Design Decisions
- **Postgres over Neo4j**: Simpler stack, recursive CTEs handle graph queries well enough for org-scale
- **ARQ over Celery**: Native async, lighter weight, perfect for FastAPI
- **Tree-sitter for indexing**: Language-agnostic AST parsing, supports 100+ languages
- **Concurrent agents**: All agents run in parallel via asyncio.gather, not sequential
- **Gitea-first**: Simplest API to integrate, self-hostable for demo, easy to extend to GitHub/GitLab later
