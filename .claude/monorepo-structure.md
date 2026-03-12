# Monorepo Structure

```
codebud/
├── .claude/                    # Project specs & AI context
├── backend/
│   ├── Dockerfile
│   ├── pyproject.toml
│   ├── alembic/                # DB migrations
│   │   ├── env.py
│   │   └── versions/
│   ├── app/
│   │   ├── main.py             # FastAPI app entry
│   │   ├── config.py           # Settings (pydantic-settings)
│   │   ├── database.py         # SQLAlchemy async engine & session
│   │   ├── models/             # SQLAlchemy ORM models
│   │   │   ├── __init__.py
│   │   │   ├── organization.py
│   │   │   ├── repository.py
│   │   │   ├── pull_request.py
│   │   │   ├── review.py
│   │   │   ├── user.py
│   │   │   ├── code_entity.py  # Functions, classes, modules
│   │   │   ├── dependency.py   # Dependency graph edges
│   │   │   └── policy.py
│   │   ├── schemas/            # Pydantic request/response models
│   │   │   ├── __init__.py
│   │   │   ├── organization.py
│   │   │   ├── repository.py
│   │   │   ├── pull_request.py
│   │   │   ├── review.py
│   │   │   └── webhook.py
│   │   ├── api/
│   │   │   ├── __init__.py
│   │   │   ├── deps.py         # Dependency injection (db, auth, etc.)
│   │   │   └── v1/
│   │   │       ├── __init__.py
│   │   │       ├── router.py   # Main v1 router
│   │   │       ├── auth.py
│   │   │       ├── organizations.py
│   │   │       ├── repositories.py
│   │   │       ├── pull_requests.py
│   │   │       ├── reviews.py
│   │   │       ├── webhooks.py
│   │   │       ├── policies.py
│   │   │       └── dashboard.py
│   │   ├── services/           # Business logic layer
│   │   │   ├── __init__.py
│   │   │   ├── gitea.py        # Gitea API client
│   │   │   ├── indexer.py      # Repository indexing engine
│   │   │   ├── graph.py        # Dependency graph builder
│   │   │   ├── ranking.py      # Repo complexity/importance scoring
│   │   │   ├── diff_parser.py  # Git diff analysis
│   │   │   └── blast_radius.py # Change impact analysis
│   │   ├── agents/             # AI review agents
│   │   │   ├── __init__.py
│   │   │   ├── orchestrator.py # Agent coordinator
│   │   │   ├── base.py         # Base agent class
│   │   │   ├── context.py      # Context Agent
│   │   │   ├── security.py     # Security Agent
│   │   │   ├── quality.py      # Code Quality Agent
│   │   │   ├── logic.py        # Logic Agent
│   │   │   ├── dependency.py   # Dependency Agent
│   │   │   ├── policy.py       # Policy Agent
│   │   │   ├── suggestion.py   # Suggestion Agent
│   │   │   └── aggregator.py   # Review Aggregator
│   │   ├── providers/          # AI model providers
│   │   │   ├── __init__.py
│   │   │   ├── base.py         # Abstract provider interface
│   │   │   ├── claude.py
│   │   │   ├── openai.py
│   │   │   ├── gemini.py
│   │   │   ├── mistral.py
│   │   │   └── groq.py
│   │   └── core/
│   │       ├── __init__.py
│   │       ├── auth.py         # OAuth2 + JWT utilities
│   │       ├── security.py     # Password hashing, token validation
│   │       └── exceptions.py   # Custom exception classes
│   └── tests/
│       ├── conftest.py
│       ├── test_api/
│       ├── test_services/
│       └── test_agents/
├── frontend/
│   ├── Dockerfile
│   ├── package.json
│   ├── next.config.ts
│   ├── tailwind.config.ts
│   ├── tsconfig.json
│   ├── src/
│   │   ├── app/
│   │   │   ├── layout.tsx
│   │   │   ├── page.tsx            # Landing / login
│   │   │   ├── dashboard/
│   │   │   │   ├── page.tsx        # Main dashboard
│   │   │   │   ├── repositories/
│   │   │   │   │   ├── page.tsx    # Repo list + ranking
│   │   │   │   │   └── [id]/
│   │   │   │   │       └── page.tsx # Repo detail + graph
│   │   │   │   ├── pull-requests/
│   │   │   │   │   ├── page.tsx    # PR review center
│   │   │   │   │   └── [id]/
│   │   │   │   │       └── page.tsx # PR detail + AI review
│   │   │   │   ├── policies/
│   │   │   │   │   └── page.tsx    # Policy manager
│   │   │   │   ├── security/
│   │   │   │   │   └── page.tsx    # Security dashboard
│   │   │   │   ├── analytics/
│   │   │   │   │   └── page.tsx    # Engineering analytics
│   │   │   │   └── settings/
│   │   │   │       └── page.tsx    # Org settings + AI config
│   │   │   └── auth/
│   │   │       └── callback/
│   │   │           └── page.tsx    # Gitea OAuth callback
│   │   ├── components/
│   │   │   ├── ui/                 # shadcn/ui components
│   │   │   ├── layout/
│   │   │   │   ├── sidebar.tsx
│   │   │   │   ├── header.tsx
│   │   │   │   └── dashboard-shell.tsx
│   │   │   ├── repositories/
│   │   │   ├── pull-requests/
│   │   │   ├── reviews/
│   │   │   ├── graphs/             # Dependency graph viz
│   │   │   └── analytics/
│   │   ├── lib/
│   │   │   ├── api.ts              # Backend API client
│   │   │   ├── auth.ts             # Auth helpers
│   │   │   └── utils.ts
│   │   ├── hooks/
│   │   │   ├── use-repositories.ts
│   │   │   ├── use-pull-requests.ts
│   │   │   └── use-reviews.ts
│   │   └── types/
│   │       └── index.ts            # Shared TypeScript types
│   └── tests/
├── workers/
│   ├── Dockerfile
│   ├── pyproject.toml
│   ├── worker/
│   │   ├── main.py                 # ARQ worker entry
│   │   ├── tasks/
│   │   │   ├── __init__.py
│   │   │   ├── index_repo.py       # Repository indexing task
│   │   │   ├── review_pr.py        # PR review pipeline task
│   │   │   ├── sync_repos.py       # Org repo sync task
│   │   │   └── build_graph.py      # Dependency graph build task
│   │   └── config.py
│   └── tests/
├── docker/
│   ├── docker-compose.yml
│   ├── docker-compose.dev.yml
│   └── nginx.conf                  # Reverse proxy config
├── .env.example
├── .gitignore
└── README.md
```
