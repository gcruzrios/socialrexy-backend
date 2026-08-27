# Backend Specification — Social Media Autopilot SaaS (v2.0)

> **Changelog v2.0 (vs v1):** Added Tenant Isolation Strategy (§4), Token Lifecycle Management (§6b), Meta Platform Compliance (§6c), Content Safety Layer (§10b), Rate Limiting & Fair Queuing (§14b), Billing & Usage Enforcement (§19b), Data Protection & Compliance (§20b), Testing Strategy (§27), CI/CD & Environments (§28). Revised: Multi-Tenancy, Security, Observability, MVP phasing.

## 1. Purpose
Backend for a multi-tenant SaaS specialized in AI-assisted and automated publishing to Facebook Pages, Instagram Professional accounts and WordPress.

The product takes the automation philosophy demonstrated by TrySoro — business onboarding, brand understanding, automated content generation, scheduling, publishing and integrations — but shifts the center of gravity from SEO/GEO to Social Media Operations. TrySoro publicly describes a workflow of adding a website, learning its content/voice, generating content and publishing automatically.

This v2 closes the gaps identified in the v1 review: token lifecycle, Meta platform compliance, tenant isolation depth, AI cost/safety governance, fair-queue rate limiting, billing enforcement, data protection, and delivery discipline (testing/CI-CD).

## 2. Technical Stack
- Python 3.12+
- FastAPI
- Pydantic v2
- SQLAlchemy 2.x
- Alembic
- PostgreSQL 15+ (with Row-Level Security enabled on tenant tables)
- Redis
- Celery or ARQ for background jobs
- JWT access/refresh tokens
- OAuth 2.0 / OpenID Connect
- S3-compatible object storage
- FFmpeg for video processing
- Docker + Docker Compose (local), Terraform (infra as code, production)
- pytest, pytest-asyncio, coverage
- httpx (test client + outbound calls)
- structlog
- OpenTelemetry (traces + metrics) — **now mandatory, not optional**
- Sentry (error tracking)
- Stripe (billing)

## 3. Product Architecture
```text
React + Tailwind
        |
     HTTPS
        |
   FastAPI API  ---- OpenTelemetry ----> Collector
        |
  ---------------------
  |         |         |
Postgres   Redis    Object Storage
 (RLS)       |          (S3/CDN)
             |
          Workers
             |
     ----------------------------
     |       |      |           |
    Meta  WordPress AI Providers Stripe
```

The core domain object is a Content Campaign. One campaign can produce Facebook Posts, Instagram Posts, Carousels, Stories (capability-gated), Reels and optional WordPress articles.

## 4. Multi-Tenancy & Isolation Strategy
Support:
- Organizations
- Clients/brands
- Teams
- Users
- Roles
- Social accounts
- WordPress sites
- Campaigns
- Content
- Media
- Analytics

Every business record must contain `organization_id`. Suggested roles: OWNER, ADMIN, EDITOR, APPROVER, VIEWER.

**Defense in depth (new in v2):** application-layer tenant filtering (service/repository layer, authorization dependencies) is necessary but not sufficient at agency scale. Add **PostgreSQL Row-Level Security** policies on every tenant-scoped table, keyed to a session variable (`SET app.current_org_id`) set per request/worker task. This guarantees that a bug in one query path cannot leak cross-tenant data — a real risk when dozens of agency clients share infrastructure.

```sql
ALTER TABLE content_items ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON content_items
  USING (organization_id = current_setting('app.current_org_id')::uuid);
```

Index every tenant-scoped table on `(organization_id, created_at)` at minimum; add composite indexes for calendar queries (`organization_id, scheduled_at, status`).

## 5. Authentication
### Email/password
Registration, verification, Argon2 password hashing, login, refresh tokens, password reset and logout/revocation.

### Google
Use Google OAuth 2.0 / OpenID Connect. Google identity tokens are for identity validation; application sessions use the SaaS session/token system.

### Facebook/Meta
Treat Meta login as an external account-connection flow. After OAuth, discover Pages and linked Instagram Professional accounts.

Current Meta documentation supports Instagram publishing for Professional accounts; the Facebook Login flow can discover Pages and linked Instagram professional accounts. Personal/consumer Instagram accounts are not supported by that flow.

## 6. Meta Connector
Create an isolated integration layer:
- MetaAuthService
- MetaPageService
- InstagramService
- FacebookPublishingService
- InstagramPublishingService
- MetaInsightsService
- MetaWebhookService
- **MetaComplianceService** (new — see §6c)

Data model:
```text
MetaConnection
  id
  organization_id
  provider
  meta_user_id
  encrypted_access_token
  encrypted_refresh_context   # long-lived token exchange metadata
  token_expires_at
  last_refreshed_at
  scopes
  status                      # active | expiring_soon | expired | revoked
  created_at
  updated_at
```

```text
SocialAccount
  id
  organization_id
  connection_id
  platform
  external_account_id
  name
  username
  account_type
  profile_image_url
  status
  metadata_json
```

Never expose provider tokens to the React application.

### 6b. Token Lifecycle Management (new)
Meta long-lived tokens have a real expiry window and no silent renewal. Treat this as a first-class background process, not an edge case:

- **Daily `TokenHealthWorker`** scans `MetaConnection` rows where `token_expires_at < now() + 7 days`, attempts a refresh where the flow supports it, and otherwise marks `status = expiring_soon`.
- When a connection reaches `expired`/`revoked`, **pause all future `PublicationJob`s** tied to its `SocialAccount`s (set to `FAILED` with `error_code = TOKEN_EXPIRED`, not silently dropped) and fire a `notification` + email to the organization owner.
- Expose `GET /api/v1/meta/connections/health` so the frontend can render a "reconnect" banner proactively instead of the user discovering it via a failed publish.

### 6c. Meta Platform Compliance (new)
Required for App Review and for staying in good standing — not optional hardening:

- **Webhook signature verification**: every inbound Meta webhook must be validated against `X-Hub-Signature-256` using the app secret before processing; reject unsigned/invalid payloads with `403`.
- **Deauthorization callback** (`/api/v1/meta/deauthorize`): Meta calls this when a user removes the app from their Facebook settings. Must mark the corresponding `MetaConnection` as `revoked` and pause dependent jobs.
- **Data Deletion Request callback** (`/api/v1/meta/data-deletion`): must accept Meta's signed request, enqueue deletion of that user's Meta-derived data, and return a status URL + confirmation code per Meta's platform requirements.
- **Business Verification & App Review timeline risk**: flag explicitly in project planning — Meta's review process is a hard external dependency with unpredictable turnaround (days to weeks) and should be started in parallel with MVP-1/2 development, not after.

## 7. Instagram Publishing
Use a dedicated publisher abstraction:
```python
class InstagramPublisher:
    async def create_container(...)
    async def check_container_status(...)
    async def publish_container(...)
    async def publish_image(...)
    async def publish_carousel(...)
    async def publish_reel(...)
```

Meta's current documentation supports publishing single images, videos, Reels and carousels for Instagram Professional accounts. Media must be publicly accessible at publishing time.

**Stories — explicit risk flag (revised in v2):** Meta has periodically restricted or removed programmatic Stories publishing for parts of the Content Publishing API depending on account type and API version. Do not assume Stories publishing is available by default: implement a `CapabilityProbe` that checks the current API configuration for the specific connected account **before** exposing the Stories composer in the frontend, and degrade gracefully (hide the option, don't error at schedule time).

The backend should enforce its own rate controls. Meta currently documents a rolling limit of 100 API-published Instagram posts per 24 hours for a professional account; validate the current limit before production release. See §14b for the fair-queuing design that sits on top of this constraint.

## 8. Facebook Pages
Only publish to Pages the authorized Meta user is allowed to manage.

Flow:
```text
Meta OAuth
 -> discover Pages
 -> select Page
 -> store Page ID
 -> create publication job
 -> publish
 -> store external post ID
```

Keep Meta API versions behind the connector.

## 9. WordPress
Support:
1. WordPress REST API (Application Passwords for self-hosted; OAuth where the host supports it).
2. Optional lightweight WordPress plugin (BeMANTIS Connector).

Soro's current WordPress plugin uses an API key, receives content and can automatically publish articles according to its schedule, providing a useful architectural reference.

Features:
- create draft
- publish/update post
- upload media
- featured image
- categories
- tags
- slug
- excerpt
- author
- status
- custom metadata

**Security note (new):** Application Passwords must be encrypted at rest identically to Meta tokens (§20). Validate the connection with a lightweight test call (`/wp-json/wp/v2/users/me`) at connect-time and periodically, surfacing broken connections the same way as §6b for Meta.

## 10. Social Content Engine
This is not an SEO engine. Its objective is social engagement, brand consistency and publishing frequency.

Input:
```json
{
  "business": "Boutique Hotel",
  "location": "Guanacaste",
  "audience": "couples and families",
  "campaign_goal": "increase direct bookings",
  "promotion": "weekend package",
  "channels": ["instagram", "facebook"],
  "formats": ["post", "story", "reel"]
}
```

Output:
- hook
- caption
- CTA
- hashtags
- visual brief
- Reel script
- Story sequence
- optional WordPress article

### 10b. Content Safety & Compliance Layer (new)
The single biggest reputational risk flagged in the TrySoro benchmark was generic/unverifiable AI content reaching publication unreviewed. Add a mandatory QA pass between generation and `APPROVED`/auto-publish:

- **Claims filter**: flag unverifiable superlatives and regulated-industry language ("cura", "garantizado", "mejor de Costa Rica") for review rather than blocking silently — the goal is visibility, not censorship.
- **Prohibited/required vocabulary** enforcement from `BrandProfile` (already modeled in §11) actually applied at generation time, not just stored as preference.
- **Duplicate/near-duplicate detection** against the client's last N published items (embedding similarity) to prevent the "filler content" pattern that damaged TrySoro's reputation.
- **Cost governance**: per-organization monthly AI token budget (`usage_counters`), soft-warn at 80%, hard-stop at 100% with a clear upgrade prompt — never silently degrade generation quality.
- **Response caching**: cache generation for identical `(brand_profile_hash, prompt_template, inputs)` tuples for a short TTL to avoid paying twice for retried requests.

## 11. Brand Intelligence
Each client has a BrandProfile:
- business description
- industry
- products
- services
- location
- audience
- tone
- prohibited language
- preferred vocabulary
- CTA rules
- emoji rules
- hashtag rules
- languages
- content pillars
- examples of good/bad copy

## 12. Content Pillars
Examples:
`EDUCATIONAL`, `PROMOTIONAL`, `ENTERTAINMENT`, `COMMUNITY`, `TESTIMONIAL`, `BEHIND_THE_SCENES`, `PRODUCT`, `SEASONAL`, `LOCAL`, `UGC`.

Allow percentage targets per client.

## 13. Content Lifecycle
```text
IDEA
DRAFT
REVIEW
APPROVED
SCHEDULED
PROCESSING
PUBLISHED
FAILED
RETRY
CANCELLED
```
Every transition is audited.

## 14. Scheduler
`PublicationJob`:
- id
- content_id
- social_account_id
- scheduled_at
- timezone
- status
- attempt_count
- locked_at
- next_retry_at
- external_id
- error_code
- error_message

Requirements:
- idempotency
- retries with exponential backoff
- dead-letter state
- duplicate protection
- timezone awareness
- rate limiting
- worker locking

### 14b. Rate Limiting & Fair Queuing (new)
Two distinct constraints must both be modeled, not merged into one generic "rate limit":

1. **Provider limits** (external, hard): e.g. Meta's rolling per-account publish cap. Implement as a token bucket keyed by `social_account_id`, refilled on the provider's documented window, checked before a job is dequeued for execution.
2. **Fair scheduling** (internal, product decision): in agency mode, many clients' content is often scheduled for the same popular hours (9am, 6pm). A naive FIFO queue lets one large client's burst delay a smaller client's post. Use a **weighted round-robin per organization** at the worker-dequeue step so no single tenant can starve others during peak windows.

Also add a **dead-letter inspection surface**: jobs that exhaust retries move to `FAILED` with full error context retained (not deleted), queryable via `/api/v1/publications?status=failed` for both support staff and the client-facing error UI (§33 in frontend spec).

## 15. Media Service
Support JPG, PNG, WebP, MP4 and MOV.

Video processing:
- 9:16 normalization
- resolution validation
- codec validation
- duration validation
- thumbnails
- optional subtitles
- optional watermark
- compression
- poster frame

Store originals and processed assets separately.

Because Meta retrieves Instagram media from public URLs during publishing, use object storage/CDN URLs compatible with the publication workflow.

**New:** run uploaded media through a lightweight malware/content scan before it enters the processing pipeline (defense against malicious file uploads in a multi-tenant system with public-facing CDN URLs).

## 16. AI Provider Abstraction
Do not hard-code a single model:
```python
class AIProvider(Protocol):
    async def generate_text(...)
    async def generate_structured(...)
    async def analyze_image(...)
```
Implement OpenAIProvider, AnthropicProvider and GeminiProvider.

Track `prompt_template_version` alongside every generation so that prompt regressions are diagnosable and A/B testable — store this on `content_variants`, not just the final output.

## 17. Analytics
Store snapshots rather than querying providers for every dashboard request.

Entities:
- AnalyticsSnapshot
- AnalyticsMetric
- PublicationMetric
- AccountMetric

Possible metrics:
- impressions
- reach
- likes
- comments
- shares
- saves
- video views
- engagement rate
- clicks
- follower change

Instagram analytics depend on current account type, permissions and API capabilities.

## 18. API Structure
```text
/api/v1/auth
/api/v1/users
/api/v1/organizations
/api/v1/clients
/api/v1/brands
/api/v1/campaigns
/api/v1/content
/api/v1/media
/api/v1/calendar
/api/v1/schedules
/api/v1/publications
/api/v1/social
/api/v1/meta
/api/v1/meta/deauthorize
/api/v1/meta/data-deletion
/api/v1/wordpress
/api/v1/analytics
/api/v1/ai
/api/v1/billing
/api/v1/usage
/api/v1/webhooks
/api/v1/admin        # internal ops only, separate auth scope
/health  /ready  /metrics
```

Example endpoints:
```text
POST /api/v1/auth/login
POST /api/v1/auth/register
GET  /api/v1/auth/google/start
GET  /api/v1/auth/google/callback

GET  /api/v1/meta/connect
GET  /api/v1/meta/callback
GET  /api/v1/meta/pages
POST /api/v1/meta/pages/{page_id}/connect
GET  /api/v1/meta/connections/health

GET    /api/v1/social/accounts
DELETE /api/v1/social/accounts/{id}

POST /api/v1/content/generate
POST /api/v1/content/{id}/approve
POST /api/v1/content/{id}/schedule

POST /api/v1/publications/{id}/publish
GET  /api/v1/publications/{id}
GET  /api/v1/publications?status=failed

POST /api/v1/wordpress/connect
POST /api/v1/wordpress/{site_id}/test

GET /api/v1/analytics/overview
GET /api/v1/analytics/publications

GET  /api/v1/usage/current
GET  /api/v1/billing/invoices
POST /api/v1/billing/checkout-session
POST /api/v1/webhooks/stripe
```

**API versioning policy (new):** breaking changes require a new `/api/v2` namespace with a minimum 6-month deprecation window and a `Sunset` header on `/v1` responses once v2 ships.

## 19. PostgreSQL Core Tables
```text
organizations
users
organization_members
roles
clients
brand_profiles
content_pillars
campaigns
content_items
content_variants
media_assets
social_connections
social_accounts
wordpress_sites
publication_jobs
publication_results
analytics_snapshots
approvals
audit_logs
notifications
subscriptions
usage_counters
oauth_states
webhook_events
data_deletion_requests   # new — tracks Meta + user-initiated deletion
```

Use UUID primary keys. Use JSONB for provider-specific metadata, not for core relational fields. Enable Row-Level Security per §4 on every table carrying `organization_id`.

### 19b. Billing & Usage Enforcement (new)
`subscriptions` and `usage_counters` existed in v1 as tables but had no described enforcement path. Close the loop:

- Every action that consumes quota (publish, AI generation, video processing minute) increments the relevant `usage_counters` row **before** the action executes (reserve-then-commit, with rollback on failure) — prevents race conditions from bursts exceeding plan limits.
- A `PlanLimitsService` checks current usage against the organization's `subscriptions.plan` before allowing content generation, scheduling, or adding a new social account/brand beyond plan caps — returns a typed `402 PLAN_LIMIT_REACHED` the frontend can render as an upgrade prompt, not a generic error.
- Stripe webhooks (`invoice.paid`, `invoice.payment_failed`, `customer.subscription.updated`) drive `subscriptions.status`; a failed payment moves the org to a `past_due` grace state (read-only calendar, no new scheduling) before suspension — never a hard cutoff with no warning.

## 20. Security
Mandatory:
- HTTPS
- Argon2 passwords
- encrypted OAuth tokens (AES-256 at rest)
- secure cookies where applicable
- CSRF protection for OAuth state
- OAuth state expiration
- tenant isolation (app layer + RLS, §4)
- RBAC
- audit logs
- rate limiting
- file validation
- file size limits
- secret management (Vault / cloud secrets manager — **not** `.env` in production)
- no tokens in frontend
- no secrets in Git
- dependency vulnerability scanning in CI (§28)
- webhook signature verification (§6c)

### 20b. Data Protection & Compliance (new)
BeMANTIS operates from Costa Rica and will hold personal data (client contacts, end-customer engagement data via analytics, uploaded media that may contain identifiable people). Treat this as a compliance requirement, not an afterthought:

- Map data handling against **Ley N.º 8968** (Protección de la Persona frente al tratamiento de sus datos personales, Costa Rica) and, for any EU-based agency clients, GDPR-equivalent obligations.
- Implement `GET /api/v1/users/me/export` (data portability) and `POST /api/v1/organizations/{id}/delete` (right to erasure) as real, tested flows — not just documented intent.
- Define and enforce a retention policy for `audit_logs` and `analytics_snapshots` (e.g., 24 months rolling), documented in the org's settings.
- `data_deletion_requests` table (added in §19) tracks both Meta-initiated and user-initiated deletions with a status machine (`requested → processing → completed`) and a confirmation URL, satisfying Meta's platform requirement and general good practice simultaneously.

## 21. Background Workers
Workers handle:
- AI generation
- media processing
- Meta publishing
- WordPress publishing
- analytics synchronization
- token health checks (§6b)
- webhook processing
- notifications
- scheduled campaigns
- billing reconciliation (§19b)

FastAPI routes should enqueue long-running tasks. Add a **circuit breaker per external provider** (Meta, WordPress site, AI provider) so a provider outage degrades gracefully (jobs move to `RETRY` with backoff) instead of cascading failures across all tenants.

## 22. Observability
Every publication receives:
- correlation ID
- tenant ID
- content ID
- channel
- provider
- external ID
- attempt number
- duration
- final status

Endpoints:
`/health`, `/ready`, `/metrics`.

**SLOs (new):** define and track explicit targets — e.g. 99.5% of `SCHEDULED` jobs transition to `PUBLISHED` or a user-visible `FAILED` within 5 minutes of `scheduled_at`; p95 API latency < 400ms. Alert on SLO burn rate, not just raw error counts.

## 23. MVP
### MVP-1
Authentication, Google login, organizations, clients, Brand Profile, content generation (with §10b safety layer from day one — not bolted on later), calendar, media library.

### MVP-2
Meta OAuth, Facebook Pages, Instagram Professional, image posts, carousels, Reels, publishing queue, token health monitoring (§6b). **Start Meta App Review / Business Verification in parallel with this phase**, not after.

### MVP-3
Stories where capability-probed as supported, WordPress, analytics, approval workflow, billing enforcement (§19b).

### MVP-4
Agency dashboard, admin/ops panel (§18), templates, white-label and advanced reporting, data export/erasure flows (§20b).

## 24. Non-Goals
First release should not attempt to become:
- full SEO suite
- backlink platform
- CRM
- advertising manager
- full video editor
- social listening platform
- replacement for Meta Ads Manager

The product is a **Social Content Operations SaaS**.

## 25. Success Criteria
A user can create an organization, add a client, configure Brand Profile, connect Facebook, select a Page, connect Instagram Professional, generate a 30-day calendar, edit content, upload/generate media, approve, schedule, publish automatically, see status/analytics and optionally add WordPress — with the system proactively surfacing token expiry, plan limits, and content-safety flags rather than failing silently.

## 26. Product Principle
> **Create once. Adapt automatically. Approve once. Publish everywhere.**

## 27. Testing Strategy (new)
Given none was specified in v1, this closes a real delivery risk:

| Layer | Tool | Target |
|---|---|---|
| Unit | pytest | Service/domain logic, ≥80% coverage on `services/` |
| Integration | pytest + httpx + testcontainers (Postgres/Redis) | Every API route, real DB, mocked external providers |
| Contract | pytest + recorded fixtures (VCR-style) | Meta Graph API, WordPress REST, AI providers — pin against documented response shapes |
| Load | Locust or k6 | Scheduler throughput at peak publish hours (thundering-herd scenario) |
| Security | pip-audit / Bandit in CI | Every PR |

## 28. CI/CD & Environments (new)
- Environments: `local` (Docker Compose) → `staging` (mirrors prod, sandbox Meta app) → `production`.
- Pipeline: lint → type-check → unit tests → integration tests → security scan → build image → deploy to staging → smoke test → manual promote to production.
- Infrastructure as code (Terraform) for all cloud resources; no manual console changes to production.
- Feature flags for risky rollouts (e.g., new AI provider, new publishing capability) so they can be disabled per-organization without a deploy.
