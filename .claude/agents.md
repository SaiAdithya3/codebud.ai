# Multi-Agent AI Review System

## Architecture

```
                    ┌──────────────────┐
                    │   Orchestrator   │
                    │  (coordinates)   │
                    └────────┬─────────┘
                             │
              asyncio.gather (concurrent)
                             │
        ┌────────┬───────┬───┴────┬────────┬────────┬──────────┐
        ▼        ▼       ▼        ▼        ▼        ▼          ▼
    Context  Security  Quality  Logic  Dependency  Policy  Suggestion
    Agent    Agent     Agent    Agent  Agent       Agent   Agent
        │        │       │        │        │        │          │
        └────────┴───────┴────────┴────────┴────────┴──────────┘
                                  │
                          ┌───────▼───────┐
                          │  Aggregator   │
                          │  Agent        │
                          └───────────────┘
```

## Base Agent Interface

```python
class BaseAgent(ABC):
    name: str
    description: str
    model_tier: Literal["fast", "balanced", "powerful"]

    async def analyze(self, context: ReviewContext) -> AgentResult:
        """Run analysis and return findings."""
        ...

    def build_prompt(self, context: ReviewContext) -> list[Message]:
        """Build the prompt for the AI model."""
        ...
```

## ReviewContext (shared input to all agents)

```python
@dataclass
class ReviewContext:
    pr: PullRequest
    diff: ParsedDiff              # Structured diff with file changes
    repo: Repository
    affected_entities: list[CodeEntity]  # Entities touched by the diff
    dependency_graph: SubGraph     # Relevant portion of dep graph
    org_policies: list[Policy]     # Active policies for this org
    repo_context: dict             # README, contributing guidelines, etc.
    recent_reviews: list[Review]   # Past reviews for learning
```

## Agent Specifications

### 1. Context Agent
- **Purpose**: Build rich context for other agents
- **Model tier**: fast
- **Input**: PR metadata, repo structure
- **Output**: Summary of what the PR does, affected areas, related files not in diff
- **Key**: This runs FIRST (before other agents), its output is appended to ReviewContext

### 2. Security Agent
- **Purpose**: Detect security vulnerabilities
- **Model tier**: powerful
- **Checks**:
  - Hardcoded secrets/credentials
  - SQL injection, XSS, command injection
  - Insecure deserialization
  - Auth/authz bypass potential
  - Sensitive data exposure
  - Dependency vulnerabilities (CVEs)
  - Insecure crypto usage
- **Output**: Findings with severity (critical/high/medium/low), CWE references

### 3. Code Quality Agent
- **Purpose**: Maintainability and style
- **Model tier**: balanced
- **Checks**:
  - Code complexity (deeply nested, long functions)
  - Naming conventions
  - Dead code / unused imports
  - Duplicated code patterns
  - Missing error handling
  - Type safety issues
  - Documentation gaps (only for public APIs)
- **Output**: Findings with specific file:line references

### 4. Logic Agent
- **Purpose**: Detect logic errors and edge cases
- **Model tier**: powerful
- **Checks**:
  - Off-by-one errors
  - Null/undefined handling
  - Race conditions
  - Incorrect boolean logic
  - Missing edge cases
  - Infinite loops / recursion without base case
  - State mutation issues
- **Output**: Findings with explanation of the bug and suggested fix

### 5. Dependency Agent
- **Purpose**: Analyze dependency/package changes
- **Model tier**: fast
- **Checks**:
  - New dependencies added (necessity check)
  - Version changes (breaking versions)
  - Known vulnerable versions
  - License compatibility
  - Bundle size impact (for JS)
  - Deprecated packages
- **Input**: Diff filtered to package files (requirements.txt, package.json, go.mod, etc.)
- **Output**: Dependency change summary with risk assessment

### 6. Policy Agent
- **Purpose**: Enforce org-specific coding rules
- **Model tier**: balanced
- **Input**: Org policies (JSONB rules) + diff
- **Example rules**:
  - "All API endpoints must have authentication"
  - "No direct database queries in route handlers"
  - "All new functions must have type hints"
  - "Max file length: 500 lines"
  - "Required reviewers for paths: auth/*, payments/*"
- **Output**: Policy violations with references to which rule was broken

### 7. Suggestion Agent
- **Purpose**: Generate concrete code improvements
- **Model tier**: powerful
- **Input**: Findings from all other agents + diff
- **Output**: Code suggestions in unified diff format that can be applied as commits
- **Key**: Only generates suggestions for high-confidence findings

## Aggregator Agent

- **Purpose**: Combine all agent results into coherent review
- **Model tier**: balanced
- **Process**:
  1. Collect all findings from all agents
  2. Deduplicate overlapping findings
  3. Resolve conflicting findings
  4. Assign final severity scores
  5. Compute overall PR risk score (0-100)
  6. Generate review summary in markdown
  7. Format inline comments for Gitea
- **Output**: Final `Review` object ready to post

## AI Provider Router

```python
MODEL_TIERS = {
    "fast": [
        ("groq", "llama-3.3-70b-versatile"),
        ("mistral", "mistral-small-latest"),
        ("claude", "claude-haiku-4-5-20251001"),
    ],
    "balanced": [
        ("claude", "claude-sonnet-4-6"),
        ("openai", "gpt-4o-mini"),
        ("gemini", "gemini-2.0-flash"),
    ],
    "powerful": [
        ("claude", "claude-sonnet-4-6"),
        ("openai", "gpt-4o"),
        ("gemini", "gemini-2.5-pro"),
    ],
}
```

Each tier has a priority-ordered list. On failure, falls back to next provider.

## Review Output Format

### Summary Comment (posted as PR comment)
```markdown
## 🔍 CodeBud AI Review

**Risk Level**: 🟡 Medium (Score: 62/100)
**Complexity**: Moderate (14 files, 342 lines changed)

### Summary
This PR adds a new payment processing endpoint with Stripe integration...

### Findings
| Severity | Category | Count |
|----------|----------|-------|
| 🔴 Critical | Security | 1 |
| 🟠 Warning | Code Quality | 3 |
| 🔵 Info | Suggestions | 5 |

### Critical Issues
1. **SQL Injection in payment query** (security)
   `src/payments/handler.py:45` — User input directly interpolated...

### Suggestions
- Consider using parameterized queries... [View suggestion](#)

---
*Reviewed by CodeBud AI • 8 agents • 12.3s • claude-sonnet-4-6*
```

### Inline Comments (posted on specific lines)
Posted directly on the relevant file/line in the PR diff.

## Execution Pipeline

```python
async def review_pr(pr_id: UUID):
    # 1. Build context
    context = await build_review_context(pr_id)

    # 2. Run context agent first (enriches context)
    context_result = await ContextAgent().analyze(context)
    context.enriched_summary = context_result.summary

    # 3. Run all other agents concurrently
    agents = [SecurityAgent(), QualityAgent(), LogicAgent(),
              DependencyAgent(), PolicyAgent(), SuggestionAgent()]
    results = await asyncio.gather(*[a.analyze(context) for a in agents])

    # 4. Aggregate
    final_review = await AggregatorAgent().aggregate(context, results)

    # 5. Post to Gitea
    await post_review_to_gitea(pr_id, final_review)

    # 6. Store
    await save_review(pr_id, final_review)
```
