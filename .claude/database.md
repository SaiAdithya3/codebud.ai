# Database Schema

All tables use UUID primary keys, `created_at`/`updated_at` timestamps.

## Core Tables

### users
| Column | Type | Notes |
|--------|------|-------|
| id | UUID | PK |
| gitea_id | INTEGER | Unique, from Gitea |
| username | VARCHAR(255) | |
| email | VARCHAR(255) | |
| avatar_url | TEXT | |
| access_token | TEXT | Encrypted Gitea token |
| refresh_token | TEXT | Encrypted |
| is_active | BOOLEAN | Default true |

### organizations
| Column | Type | Notes |
|--------|------|-------|
| id | UUID | PK |
| gitea_id | INTEGER | Unique |
| name | VARCHAR(255) | |
| description | TEXT | |
| avatar_url | TEXT | |
| settings | JSONB | AI config, default model tier, etc. |
| indexed_at | TIMESTAMP | Last full index time |

### org_members
| Column | Type | Notes |
|--------|------|-------|
| id | UUID | PK |
| org_id | UUID | FK → organizations |
| user_id | UUID | FK → users |
| role | VARCHAR(50) | admin, member |

### repositories
| Column | Type | Notes |
|--------|------|-------|
| id | UUID | PK |
| org_id | UUID | FK → organizations |
| gitea_id | INTEGER | |
| name | VARCHAR(255) | |
| full_name | VARCHAR(500) | org/repo |
| description | TEXT | |
| default_branch | VARCHAR(255) | |
| language | VARCHAR(100) | Primary language |
| languages | JSONB | {lang: bytes} |
| clone_url | TEXT | |
| is_private | BOOLEAN | |
| is_archived | BOOLEAN | |
| complexity_score | FLOAT | 0-100 |
| importance_score | FLOAT | 0-100 |
| last_indexed_at | TIMESTAMP | |
| index_status | VARCHAR(50) | pending, indexing, indexed, failed |

## Code Intelligence Tables

### code_entities
| Column | Type | Notes |
|--------|------|-------|
| id | UUID | PK |
| repo_id | UUID | FK → repositories |
| entity_type | VARCHAR(50) | file, module, class, function, method, variable |
| name | VARCHAR(500) | |
| qualified_name | VARCHAR(1000) | full.module.path.ClassName.method |
| file_path | TEXT | Relative path in repo |
| start_line | INTEGER | |
| end_line | INTEGER | |
| language | VARCHAR(100) | |
| signature | TEXT | Function/method signature |
| docstring | TEXT | |
| complexity | INTEGER | Cyclomatic complexity |
| metadata | JSONB | Extra parsed data |

**Indexes**: (repo_id, file_path), (repo_id, entity_type), (qualified_name)

### dependencies
| Column | Type | Notes |
|--------|------|-------|
| id | UUID | PK |
| source_entity_id | UUID | FK → code_entities |
| target_entity_id | UUID | FK → code_entities |
| dependency_type | VARCHAR(50) | imports, calls, inherits, implements, uses |
| is_cross_repo | BOOLEAN | Default false |
| metadata | JSONB | |

**Indexes**: (source_entity_id), (target_entity_id), (is_cross_repo)

### package_dependencies
| Column | Type | Notes |
|--------|------|-------|
| id | UUID | PK |
| repo_id | UUID | FK → repositories |
| package_name | VARCHAR(500) | |
| version_spec | VARCHAR(255) | |
| current_version | VARCHAR(100) | |
| latest_version | VARCHAR(100) | |
| ecosystem | VARCHAR(50) | pip, npm, go, cargo, etc. |
| is_dev | BOOLEAN | |

## PR & Review Tables

### pull_requests
| Column | Type | Notes |
|--------|------|-------|
| id | UUID | PK |
| repo_id | UUID | FK → repositories |
| gitea_number | INTEGER | PR number in Gitea |
| title | TEXT | |
| description | TEXT | |
| author | VARCHAR(255) | |
| source_branch | VARCHAR(255) | |
| target_branch | VARCHAR(255) | |
| status | VARCHAR(50) | open, closed, merged |
| diff_stats | JSONB | {files_changed, additions, deletions} |
| complexity_score | FLOAT | 0-100 |
| risk_score | FLOAT | 0-100 |
| affected_entities | JSONB | List of impacted code_entity IDs |
| blast_radius | JSONB | Graph of impacted downstream entities |

### reviews
| Column | Type | Notes |
|--------|------|-------|
| id | UUID | PK |
| pr_id | UUID | FK → pull_requests |
| commit_sha | VARCHAR(40) | Commit that triggered this review |
| status | VARCHAR(50) | pending, running, completed, failed |
| started_at | TIMESTAMP | |
| completed_at | TIMESTAMP | |
| summary | TEXT | Final aggregated review summary |
| overall_score | FLOAT | 0-100 |
| risk_level | VARCHAR(20) | low, medium, high, critical |
| token_usage | JSONB | {provider: {input, output, cost}} |

### review_findings
| Column | Type | Notes |
|--------|------|-------|
| id | UUID | PK |
| review_id | UUID | FK → reviews |
| agent_type | VARCHAR(50) | security, quality, logic, etc. |
| severity | VARCHAR(20) | info, warning, error, critical |
| category | VARCHAR(100) | e.g., sql_injection, unused_variable |
| title | VARCHAR(500) | Short description |
| description | TEXT | Detailed explanation |
| file_path | TEXT | |
| start_line | INTEGER | |
| end_line | INTEGER | |
| suggestion | TEXT | Code fix suggestion (if any) |
| confidence | FLOAT | 0-1 |

### review_comments
| Column | Type | Notes |
|--------|------|-------|
| id | UUID | PK |
| review_id | UUID | FK → reviews |
| gitea_comment_id | INTEGER | Posted comment ID |
| comment_type | VARCHAR(50) | summary, inline |
| body | TEXT | Markdown content |
| file_path | TEXT | For inline comments |
| line_number | INTEGER | For inline comments |
| posted_at | TIMESTAMP | |

## Policy Tables

### policies
| Column | Type | Notes |
|--------|------|-------|
| id | UUID | PK |
| org_id | UUID | FK → organizations |
| name | VARCHAR(255) | |
| description | TEXT | |
| rules | JSONB | Structured policy rules |
| is_active | BOOLEAN | |
| severity | VARCHAR(20) | warning, error, blocking |

## Analytics Tables

### review_analytics
| Column | Type | Notes |
|--------|------|-------|
| id | UUID | PK |
| org_id | UUID | FK → organizations |
| period | VARCHAR(20) | daily, weekly, monthly |
| period_start | DATE | |
| total_prs | INTEGER | |
| total_reviews | INTEGER | |
| avg_review_score | FLOAT | |
| findings_by_severity | JSONB | |
| findings_by_agent | JSONB | |
| total_tokens | INTEGER | |
| total_cost | FLOAT | |
