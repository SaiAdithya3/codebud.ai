# CodeBud - AI Organization Code Intelligence & PR Review System

## Project Overview
Monorepo hackathon project: AI-powered platform that understands entire org codebases and performs intelligent PR reviews using multi-agent AI.

## Tech Stack
- **Backend**: Python 3.12+ / FastAPI
- **Frontend**: Next.js 14+ (App Router, TypeScript, Tailwind, shadcn/ui)
- **Database**: PostgreSQL 16 (primary store + adjacency-based dependency graph)
- **Cache/Queue**: Redis 7 + ARQ (async task queue)
- **Git Provider**: Gitea (primary connector)
- **AI Providers**: Claude (primary), OpenAI, Gemini, Mistral, Groq
- **Code Parsing**: Tree-sitter (AST-based indexing)
- **Auth**: Gitea OAuth2
- **Deployment**: Docker Compose (each service has its own Dockerfile)

## Monorepo Structure
See [monorepo-structure.md](monorepo-structure.md) for full layout.
- `/backend` — FastAPI app
- `/frontend` — Next.js app
- `/workers` — ARQ background workers
- `/docker` — Dockerfiles and compose
- `/docs` — Documentation

## Key Specs
- [architecture.md](architecture.md) — System architecture & data flow
- [database.md](database.md) — Database schema
- [api-spec.md](api-spec.md) — API endpoints
- [agents.md](agents.md) — Multi-agent review system design

## Conventions
- **Python**: snake_case, type hints everywhere, pydantic models for all API I/O
- **TypeScript**: camelCase, strict mode, prefer server components
- **API**: RESTful, versioned (`/api/v1/`), consistent error envelope `{error, message, details}`
- **DB**: Alembic migrations, never raw SQL in route handlers
- **Git**: Conventional commits (`feat:`, `fix:`, `chore:`, `docs:`)
- **Environment**: All secrets via `.env` files (never committed)
- **Testing**: pytest (backend), vitest (frontend)
