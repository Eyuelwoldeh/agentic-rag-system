# Agentic RAG

A knowledge and analytics assistant for a company's own documents, apps and data. People ask questions in plain language. Answers cite their sources and are checked by a second model before anyone sees them. Numbers come with the query that produced them, can be charted and pinned to dashboards, and are delivered on a schedule. Every answer only uses what the person asking is allowed to see.

![Home](docs/screenshots/home.png)

The screenshots below come from a demo workspace for a fictional three-café roaster, "Ridgeline Coffee". It holds 2025–2026 sales, expenses, a handbook, meeting notes, and a confidential owner memo. The files are in [`backend/evals/ridgeline/`](backend/evals/ridgeline). Every answer shown was produced live by the app, using Claude, and none were edited.

## Asking questions

**"How did the business do in 2026 compared with 2025?"** The sales data ends on October 31, so the answer compares January–October of both years instead of a partial year with a full one. It also says so. Revenue is up 5.1% ($2.64M vs $2.51M), with the reasons pulled from the documents.

![Year-over-year answer](docs/screenshots/ask-year-over-year.png)

**"Why did Riverside revenue drop in July and August?"** The numbers come from the spreadsheet: revenue was down 24% and 27%, transactions fell about 25–28%, and the average ticket was flat. The cause comes from an ops update about road construction outside the café, cited as [S2].

![Riverside answer](docs/screenshots/ask-riverside.png)

**"Which channel grew the most this year, and why?"** Online grew 59%, and the answer connects that to the March website relaunch. A chart and table are included, and either can be pinned.

![Channels answer](docs/screenshots/ask-channels.png)

Each answer records how it was produced: which documents were searched, which tables were read, the exact SQL that ran, and the fact-check result.

![How an answer was produced](docs/screenshots/provenance.png)

### Permissions apply to answers

The owner's 2027 memo is uploaded as private. When Sam, a store employee, asks "Are we closing the Riverside café?", the answer is built only from documents Sam can see. That includes meeting notes saying the lease is under review. The memo is never searched on Sam's behalf, so nothing from it can appear in the answer.

![Member view](docs/screenshots/member-view.png)

The same rule covers search, SQL (enforced by Postgres roles, not by prompts), dashboards, reports and connected apps.

## Dashboards, metrics, alerts, reports

Charts pinned from answers re-run their query when opened (cached for 15 minutes), so dashboards stay current without AI cost. Tiles can be shared, commented on, viewed as a table, or exported to CSV.

![Dashboard](docs/screenshots/dashboard.png)

Metrics are named, reviewed definitions such as "Revenue = sum(revenue) from daily sales". The assistant, the Home page, alerts and reports all use them, so the same question gets the same number everywhere.

![Metrics](docs/screenshots/metrics.png)

| Alerts | Scheduled reports |
|---|---|
| ![Alerts](docs/screenshots/alerts.png) | ![Reports](docs/screenshots/reports.png) |

Alerts fire once when a condition starts, for example "a location is down 15% vs last year", not on every check. Reports run a question or dashboard on a schedule, and each recipient's copy is computed with that recipient's own access.

## Knowledge and administration

| Library | Question history |
|---|---|
| ![Library](docs/screenshots/library.png) | ![Question history](docs/screenshots/question-history.png) |

| Connectors | Audit log |
|---|---|
| ![Connectors](docs/screenshots/connectors.png) | ![Audit log](docs/screenshots/audit-log.png) |

| AI model and failover | Groups | Single sign-on |
|---|---|---|
| ![AI settings](docs/screenshots/settings-ai.png) | ![Groups](docs/screenshots/settings-groups.png) | ![SSO](docs/screenshots/settings-sso.png) |

| Search and jump (⌘K) | Dark mode |
|---|---|
| ![Command palette](docs/screenshots/command-palette.png) | ![Dark mode](docs/screenshots/home-dark.png) |

## How it works

```
Next.js ──SSE──▶ FastAPI ──▶ Claude or ChatGPT tool loop (automatic failover between them)
                                ├─ search_documents     → pgvector + full-text (hybrid), filtered by the viewer's access
                                ├─ list_data_sources / describe_tables / run_sql → uploads, BigQuery, Snowflake, Postgres (read-only)
                                ├─ metrics              → shared definitions, computed with the viewer's access
                                ├─ analyze_spreadsheet  → calculated findings + charts (works with no AI too)
                                ├─ create_chart         → chart events → "Pin to dashboard"
                                ├─ MCP servers          → live tools in other apps (admin-allowlisted)
                                └─ web_search, code_execution (Anthropic server tools)
                             ──▶ Fact-check critic ─ fail → rewrite (max 3) ─▶ runs table → history, usage, audit
```

- **Backend:** FastAPI, Postgres 16 with pgvector, a Postgres job queue and worker, psycopg connection pooling.
- **Frontend:** Next.js 15, Tailwind v4.
- **Sources:** uploads (PDF, Word, Markdown, Excel, CSV), 19 connectors (Slack, Google Drive, Microsoft 365, Notion, Confluence, Jira, GitHub, websites, QuickBooks, Xero, Stripe, Shopify, Square, HubSpot, Salesforce, BigQuery, Snowflake, Postgres, MCP).
- **Identity:** passwords or OpenID Connect SSO, SCIM 2.0 provisioning, groups, and an append-only audit log.
- **Operations:** Docker deploy, CI, health endpoint, data retention, deletion sync, and monthly AI spend limits.

## Run it

Needs Docker, [uv](https://docs.astral.sh/uv/), Node 20+ and an Anthropic API key.

```bash
cp .env.example .env          # add ANTHROPIC_API_KEY and a generated SECRETS_KEY
docker compose up -d          # Postgres + pgvector on :5433 (schema migrates on backend start)

cd backend && uv sync
uv run uvicorn app.main:app --reload --port 8000

cd frontend && npm install && npm run dev   # http://localhost:3000
```

Try it with the sample files in `backend/evals/sample/`, or the larger Ridgeline Coffee set in `backend/evals/ridgeline/` (upload them in the UI).

### Background jobs

Connector syncs, the periodic re-sync and the daily retention cleanup run as jobs in a Postgres queue (`jobs` table, `app/jobs.py`).
By default (`WORKER_MODE=inline`) the API processes them itself, so dev needs nothing extra. In production set `WORKER_MODE=external`
on the API and run one or more workers: `cd backend && uv run python -m app.worker`. Admins see recent jobs under Settings, Data and retention.

### Deploy

```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build   # db, api, worker, web
```

Required in `.env.prod`: `POSTGRES_PASSWORD`, `SECRETS_KEY`, `PUBLIC_URL` (API URL, baked into the web build), `FRONTEND_URL`.
The other variables are listed at the top of `docker-compose.prod.yml`. Migrations run when the API or worker starts.
`GET /api/health` (no sign-in) reports database reachability, applied migrations, worker heartbeat age and version.

## AI providers

**Self-hosted model (default when configured).** Set `LOCAL_LLM_URL` to any OpenAI-compatible server, for example llama.cpp:

```bash
llama-server -hf Qwen/Qwen2.5-3B-Instruct-GGUF:Q4_K_M --jinja -c 32768 --port 8091
LOCAL_LLM_URL=http://localhost:8091/v1 LOCAL_LLM_MODEL=qwen2.5-3b-instruct uv run uvicorn app.main:app --port 8000
```

It is tried first. `--jinja` is needed for tool calls.

**Claude and ChatGPT (optional).** Admins add API keys in **Settings → AI model**. Keys are verified before saving, stored encrypted and never shown again; the model list comes from the provider. They are used only when a key is set: after the self-hosted model if there is one, the admin's primary first. If a provider is unreachable, out of credits, or its key fails, the next one takes over automatically, and with none available the app still answers with search results and calculated spreadsheet insights. Web search, code execution and MCP apps are Claude-only.

## Accounts & security

- **First run:** open the app and create the admin account. Admins add teammates in **Settings → Team** (a one-time temporary password is shown once).
- **Roles:** admins manage connectors, sign-in apps and users. Members can chat, upload, delete their own uploads, and see their own runs.
- **Sessions:** HttpOnly, SameSite=Lax cookies (Secure automatically when `PUBLIC_URL` is https). Only a SHA-256 of each session token is stored. Changing your password signs out your other sessions.
- **CSRF:** state-changing requests must carry an `X-Requested-With` header, which forces a CORS preflight that only `FRONTEND_URL` passes.
- **Passwords:** scrypt hashes, a 10-character minimum, and sign-in throttling (8 failures per 15 minutes per email+IP).
- **Secrets at rest:** connector tokens and OAuth client secrets are Fernet-encrypted with `SECRETS_KEY`. They are write-only: the API never returns them.
- **Spreadsheet access is enforced by Postgres:** each user queries as their own database login role, granted `SELECT` only on the sheets they may see (private uploads, Drive sharing, connection access lists), inside a read-only transaction as a single prepared statement. Even SQL run inside functions (`query_to_xml`) can't reach someone else's sheet. Production note: the app's DB user needs `CREATEROLE`.
- **Crawler:** refuses private, loopback and link-local addresses, and re-checks every redirect hop.
- **Single sign-on (Settings → Single sign-on):** any OpenID Connect provider (Okta, Microsoft Entra ID, Google Workspace). Authorization code + PKCE, a single-use state bound to the browser, a nonce, and ID tokens verified against the provider's JWKS (iss, aud, exp, nonce, `email_verified`). People from the allowed email domains get an account on first sign-in with the default role. "Require SSO" refuses password sign-in for members; admins keep it as a break-glass. Redirect URL: `PUBLIC_URL/api/sso/callback`.
- **SCIM 2.0 provisioning** at `PUBLIC_URL/scim/v2` (Users and Groups, the subset Okta and Entra use). An admin generates the bearer token in Settings; it's shown once and stored as a hash. Deactivating a user deletes their sessions and blocks sign-in immediately.
- **Groups (Settings → Groups, or from SCIM):** access lists can name `group:<name>` as well as emails. Every access check compares the list with the viewer's email plus their groups. Deleting a group removes it from access lists, which never makes content public.
- **Audit log (/audit, admins):** sign-ins and failures, people, roles, groups, SCIM, connections and access, uploads, replacements and deletions, settings changes and dashboard sharing, with the client IP. Filter by action, person and dates; export to CSV.

## Connectors

Manage them at **/connectors** (admins). Each connection is indexed into the shared knowledge base and re-synced every `SYNC_INTERVAL_MINUTES`, picking up only what changed.

There are two ways to connect, both from the UI, with no `.env` editing:

1. **"Continue with …" (OAuth).** An admin registers an OAuth app once per provider under **Settings → Sign-in apps**; the page shows the exact redirect URL and scopes to use. After that, connecting is one click. The flow uses a single-use `state` bound to the signed-in user plus PKCE, and Google tokens are refreshed automatically.
2. **Paste a token.** Good for getting started. The token is verified against the provider (who-am-I call) before it's saved encrypted.

| Connector | What's indexed | Paste option |
|---|---|---|
| Slack | One doc per channel per day, threads inlined. Invite the bot to channels. | Bot token (`xoxb-…`) |
| Google Drive | Docs, Sheets (first tab), Slides, PDFs, text | Service-account JSON key (share folders with its email) |
| Notion | Pages shared with the integration | Internal integration secret |
| GitHub | Markdown docs, plus issues and PRs with comments | Fine-grained PAT (read-only Contents + Issues) |
| Website | Same-site pages under a start URL | Nothing needed |
| Microsoft 365 | OneDrive / SharePoint Word, PowerPoint, PDF, text; Excel → tables; per-file sharing | OAuth only (delegated Files.Read.All, Sites.Read.All) |
| Confluence | Pages in chosen spaces, with links | Atlassian API token (+ account email) |
| Jira | One doc per issue: description, status, assignee, comments | Atlassian API token (+ account email) |
| QuickBooks Online | Tables: monthly P&L (24 months), invoices, expenses | OAuth only (Accounting scope) |
| Xero | Tables: invoices, monthly P&L (12 months) | OAuth only (read-only granular scopes) |
| Stripe | Tables: charges, invoices, subscriptions (amounts in major units) | Restricted read-only key |
| Shopify | Tables: orders, order lines, products/variants | Custom-app Admin API token (read_orders, read_products) |
| Square | Tables: locations, payments by location (last 2 years) | Access token |
| HubSpot | Tables: deals, companies, contacts (name/email/company only) | Private app token (CRM read scopes) |
| Salesforce | Tables: opportunities, accounts (SOQL) | OAuth only |
| BigQuery | Live queries (not copied) | Service-account JSON (Data Viewer + Job User) |
| Snowflake | Live queries (not copied) | Programmatic access token for a read-only role |
| PostgreSQL | Live queries (not copied) | Connection URL of a read-only user |
| MCP server | Live tools in another app | Optional bearer token |

Notes: Slack requires an **https** redirect URL, so for local OAuth use a tunnel (e.g. ngrok) and set `PUBLIC_URL` to it; pasting a bot token works locally. GitHub OAuth apps have no read-only scope for private repos (`repo`); a pasted fine-grained token can be strictly read-only.

Business systems (QuickBooks to Salesforce) are re-exported in full on each sync and replace their tables, capped at 200k rows per table.

Adding a connector = one module in `backend/app/connectors/` exposing `LABEL`, `CATEGORY`, `CONFIG`, `OAUTH`, `PASTE`, `whoami(creds)` and `fetch(config, since, creds)`, plus one line in `REGISTRY`.

**Permissions.** Every document and connection can carry an access list (emails and `group:<name>` entries). Search, SQL, dashboards and MCP tools all apply it, so a document is visible only when both its own list and its connection's list allow the viewer. Lists come from:
- **the connection**: "Who can see results from this source?" when connecting; editable any time and effective immediately;
- **the source itself**: Slack private channels → their members; Google Drive → the file's sharing (link/domain-shared = everyone);
- **uploads**: "Only me" or "Everyone".

People are matched by email, so app accounts should use the same email as Slack and Google. Google *groups* are matched by the group's email address only.

**Live data (BigQuery, Snowflake, Postgres).** Nothing is copied. The agent sees schemas and runs one read-only statement at a time:
- Postgres runs a prepared statement (so it can't be chained) inside a read-only transaction with a 15-second timeout.
- BigQuery dry-runs every query and refuses it above the per-query GB cap, which is also enforced server-side via `maximumBytesBilled`.
- Snowflake runs single statements via the SQL API under the role you give it.

Always connect with a read-only account.

**MCP servers.** Paste the server URL (and token, if needed). The connection is verified with an MCP `initialize` handshake. List the allowed tools to switch everything else off, and prefer read-only tools.

**Known limits:** items deleted at the source stay indexed until the connection is removed and re-added; Notion and GitHub don't expose per-page/per-repo readers, so use the connection's access list for those.

## Test and evaluate

```bash
cd backend
uv run python -m pytest tests        # 161 tests: auth, permissions, OAuth, warehouses, MCP, dashboards, retrieval, providers (throwaway DB, no API calls)
uv run python -m evals.run_evals --providers local,anthropic   # answer-quality evals (see below)
```

**Answer-quality evals.** `evals/evalset.json` holds 14 questions over the Ridgeline Coffee kit, asked as the owner or as an
employee, each with the facts a correct answer must contain, the document it should cite, and whether the right behavior is to
answer, to say the documents don't cover it, or to withhold something confidential. The runner loads the kit into a fresh
`rag_eval` database, asks each question through the real agent with one provider at a time (no failover, so scores are
attributable), and scores:

- **facts**: every expected fact appears;
- **citations**: every `[S#]` refers to a passage the run actually retrieved, and the expected document is among them;
- **behavior**: "not found" answers say so, confidential details and documents never reach an employee's answer;
- **judge**: an LLM-as-judge (the self-hosted model by default, `JUDGE_URL`/`JUDGE_MODEL` to change it), reported alongside.

Limits worth knowing: the deterministic checks are generous (in a run where the model server was down, the app's search-only
fallback, which just shows the top passages, passed 11 of 14 of them, so any answer with zero model tokens is now scored as an error);
and a small judge model is lenient (Qwen2.5-3B judged 86% of its own answers correct where the checks passed 50%). Treat the
pass rate as "found and cited the right evidence, and behaved correctly", and read the answers for quality.

Results go to `evals/results/<provider>-<time>.json` and `.md`. A provider without a key or URL is skipped. CI runs the three
`smoke` cases on every push with Qwen2.5-0.5B in llama.cpp and posts the table to the run summary.

Secret scanning: `.pre-commit-config.yaml` runs gitleaks before each commit (`pre-commit install`), and CI scans the full history.

## Config (`.env`)

`WORKER_MODE` (`inline` default, or `external`), `WORKER_CONCURRENCY` (jobs at once per process, default 2), `DB_POOL_MIN` / `DB_POOL_MAX` (database connections per process, default 1 / 10).

`AGENT_MODEL` (default `claude-opus-5-5`), `CRITIC_MODEL` (default `claude-haiku-5-5`), `AGENT_EFFORT` (`low|medium|high`, default `medium`).
Refused requests fall back to another model automatically (`fallbacks: "default"`). If Claude is unreachable (out of credits, bad key) or `AGENT_MODE=search` is set, the app falls back to **search-only mode**: it returns the top cited passages without writing an answer.
