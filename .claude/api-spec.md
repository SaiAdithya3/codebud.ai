# API Specification

Base URL: `/api/v1`

All responses follow envelope: `{ "data": ..., "error": null }` or `{ "data": null, "error": { "code": "...", "message": "..." } }`

Auth: Bearer JWT token (obtained via Gitea OAuth flow)

---

## Auth

| Method | Path | Description |
|--------|------|-------------|
| GET | `/auth/gitea/login` | Redirect to Gitea OAuth |
| GET | `/auth/gitea/callback` | OAuth callback, returns JWT |
| POST | `/auth/refresh` | Refresh JWT token |
| GET | `/auth/me` | Get current user |

---

## Organizations

| Method | Path | Description |
|--------|------|-------------|
| GET | `/organizations` | List user's organizations |
| GET | `/organizations/:id` | Get org details |
| PUT | `/organizations/:id/settings` | Update org settings (AI config, etc.) |
| POST | `/organizations/:id/sync` | Trigger repo sync from Gitea |

---

## Repositories

| Method | Path | Description |
|--------|------|-------------|
| GET | `/organizations/:orgId/repositories` | List repos (with ranking) |
| GET | `/repositories/:id` | Repo detail + stats |
| POST | `/repositories/:id/index` | Trigger re-index |
| GET | `/repositories/:id/entities` | List code entities (paginated, filterable) |
| GET | `/repositories/:id/graph` | Get dependency graph (nodes + edges) |
| GET | `/repositories/:id/graph/blast-radius` | Blast radius for given entity IDs |

---

## Pull Requests

| Method | Path | Description |
|--------|------|-------------|
| GET | `/organizations/:orgId/pull-requests` | List PRs across org (filterable) |
| GET | `/pull-requests/:id` | PR detail + review status |
| POST | `/pull-requests/:id/review` | Manually trigger a review |
| GET | `/pull-requests/:id/reviews` | List all reviews for a PR |
| GET | `/pull-requests/:id/reviews/:reviewId` | Full review with findings |
| GET | `/pull-requests/:id/reviews/:reviewId/findings` | Paginated findings list |

---

## Webhooks

| Method | Path | Description |
|--------|------|-------------|
| POST | `/webhooks/gitea` | Gitea webhook receiver |

No auth required — validated via webhook secret signature.

Events handled:
- `pull_request` (opened, synchronized, closed, merged)
- `repository` (created, deleted)
- `organization` (member_added, member_removed)

---

## Policies

| Method | Path | Description |
|--------|------|-------------|
| GET | `/organizations/:orgId/policies` | List policies |
| POST | `/organizations/:orgId/policies` | Create policy |
| PUT | `/policies/:id` | Update policy |
| DELETE | `/policies/:id` | Delete policy |

---

## Dashboard & Analytics

| Method | Path | Description |
|--------|------|-------------|
| GET | `/organizations/:orgId/dashboard` | Dashboard summary (repo count, PR stats, recent reviews) |
| GET | `/organizations/:orgId/analytics` | Analytics data (filterable by period) |
| GET | `/organizations/:orgId/security/overview` | Security findings summary |
| GET | `/organizations/:orgId/cost` | AI token usage & cost breakdown |

---

## WebSocket (optional, stretch goal)

| Path | Description |
|------|-------------|
| `ws://.../ws/reviews/:reviewId` | Live review progress (agent status updates) |

---

## Pagination
All list endpoints support: `?page=1&per_page=20&sort=created_at&order=desc`

## Filtering
List endpoints support query params per resource (e.g., `?status=open&repo_id=xxx`)
