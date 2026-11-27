# ProteinAI

AI-assisted alternative-protein intelligence for African producers and consumers.
React + Vite frontend, FastAPI backend, Amazon Bedrock (Converse API), SQLite for the local MVP.

The full design, data model and roadmap are in **[architecture.md](architecture.md)**. This file is for running the project.

## What works today

- **Protein analysis** from a photo, a written description, or both. Custom protein names are always accepted.
  Visual observations are kept separate from user reports and from AI suggestions. It is a screening aid, not a diagnosis.
- **Field guide** (under every analysis, on request): varieties, where the crop does well, soils or growing conditions,
  recommendations and advice for your location. It is written by AI from general knowledge (no live web search),
  labelled as such, and doses are withheld.
- **Farmer Guide**: practical production guidance. Pesticide and fertiliser doses are withheld until verified sources exist.
- **Accounts (optional)**: register as a farmer or consumer, sign in, keep farm details (for example a 20-acre farm in Kisumu).
  The analysis tools and the Farmer Guide still work without an account.
- **Consumer portal (Shop)**: browse farmers' listings. Each product page shows its source (farmer, farm, county, lot code),
  protein information, nutritional benefits, an AI recipe, and a way to message the farmer. Messages go through the platform,
  so email and phone stay private unless the farmer chooses to share an email.
- **Dashboards**: farmers manage listings and see enquiries. Consumers see their conversations. Both link to the analysis tools.
- **Farm plans (farmers)**: split your land (for example 20 acres) between enterprises by priority, keep a reserve for paths and water,
  enter your own costs, yield and price, and see cost, margin, break-even and a price/yield sensitivity table.
  Areas and money are calculated, never written by the AI. The AI suggests priorities and explains the results.
- **Trust labels** on every AI answer: verified, seen in the photo, reported by you, calculated, AI suggestion, demo.
- **Reference data**: Kenya, its 47 counties, units, a starter protein list, and starter production profiles (structure only).

Anything not listed here is planned, not built. See architecture.md section 15.

## Architecture in one picture

```
Browser (React)  ->  FastAPI  ->  Amazon Bedrock (existing, pay per call)
                        |
                        +-> SQLite file (data/proteinai.db), PostgreSQL later
```

```
backend/
  main.py            app factory
  core/              config, database, security, rate limits, errors, migrations
  integrations/      bedrock.py, auth/ (local now, Cognito later)
  ai/                prompts, image handling, orchestrator, capabilities, validators, run recorder
  domains/           identity, geography, catalogue, production, knowledge (tables)
  api/               legacy.py (original endpoints), v1/ (accounts, farms, reference data, sources)
  seeds/             reference data
  migrations/        Alembic
  tests/
frontend/src/        components, auth/, i18n/, locales/, styles/
```

## Run it locally

Requires Python 3.11+ and Node 20+. No AWS resources are created. Bedrock uses your existing AWS credentials.

```bash
# 1. Backend
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
export AWS_REGION=us-east-1                      # the model ID default is in backend/core/config.py
.venv/bin/uvicorn backend.main:app --host 0.0.0.0 --port 8010

# 2. Frontend (served by the backend from frontend/dist)
cd frontend && npm ci && npm run build
```

On first start the app creates `data/proteinai.db`, applies migrations and loads the reference data.
API docs: `http://localhost:8010/docs`.

For frontend development with hot reload: `cd frontend && npm run dev` (proxies `/api` to port 8000).

> **Note:** `frontend/node_modules` must be installed on the machine that builds (`npm ci`). Binaries from another
> CPU type (for example ARM) will not run on x86.

## Configuration (environment variables)

| Variable | Default | Purpose |
|---|---|---|
| `AWS_REGION` | `us-east-1` | Bedrock region |
| `BEDROCK_MODEL_ID` | `us.amazon.nova-pro-v1:0` | Model used for all AI calls |
| `APP_ENV` | `development` | `production` makes the app refuse to start without `JWT_SECRET` and sets the `Secure` cookie flag |
| `JWT_SECRET` | (none) | Signing key, at least 32 characters. **Required in production.** In development a temporary key is generated, so sign-ins end on restart. |
| `DATABASE_URL` | `sqlite:///data/proteinai.db` | Database. PostgreSQL URL later. |
| `AUTO_MIGRATE` | `true` in development | Apply migrations and seed data at start-up |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Allowed browser origins (cookies are used, so keep this list tight) |
| `RATE_LIMIT_ENABLED` | `true` | Per-client request limits |
| `AI_LIMIT_ANON_PER_MIN` / `_PER_DAY` | 30 / 300 | AI endpoints, not signed in |
| `AI_LIMIT_USER_PER_MIN` / `_PER_DAY` | 60 / 1000 | AI endpoints, signed in |
| `AUTH_LIMIT_PER_MIN` | 30 | Sign-in and registration only (refresh and logout are not limited) |
| `TRUST_PROXY_HEADERS` | `false` | Read the client address from `X-Forwarded-For`. Turn on **only** behind a proxy you control, otherwise clients can fake it. |
| `ACCESS_TOKEN_MINUTES` / `REFRESH_TOKEN_DAYS` | 15 / 30 | Session lengths |
| `LOGIN_MAX_FAILURES` / `LOGIN_LOCK_MINUTES` | 5 / 15 | Account lockout |

Never commit secrets. `.env` files are ignored by git.

## Database

```bash
.venv/bin/python -m backend.cli init-db                                   # migrate and load reference data
PROTEINAI_PASSWORD='a long passphrase' .venv/bin/python -m backend.cli create-user --email you@example.com --role reviewer
.venv/bin/alembic -c alembic.ini upgrade head                              # migrations only
.venv/bin/alembic -c alembic.ini revision --autogenerate -m "describe change"
```

`reviewer` and `admin` accounts cannot be created through the public API, only with the command above.

**Backup** (safe while the app runs):

```bash
.venv/bin/python -c "import sqlite3; s=sqlite3.connect('data/proteinai.db'); d=sqlite3.connect('backup.db'); s.backup(d); d.close(); s.close()"
```

Encrypt backups before they leave the machine. `data/` is git-ignored.

**Moving to PostgreSQL later** (not yet tested against PostgreSQL):

1. Install a PostgreSQL driver and set `DATABASE_URL=postgresql+psycopg://user:pass@host/dbname`.
2. Run `python -m backend.cli init-db` to create the schema from the same migrations.
3. Copy existing data once (for example with a small script or pgloader).
4. Run `pytest` against a PostgreSQL database before relying on it. The schema avoids SQLite-only features
   (UUID keys, UTC timestamps, generic JSON, named constraints), but this has not been proven yet.

## Tests

```bash
.venv/bin/pip install -r backend/requirements-dev.txt
.venv/bin/python -m pytest                       # backend: Bedrock is always mocked, no AWS calls
cd frontend && npm test                          # frontend logic and rendering
```

`backend/tests/test_prompt_pins.py` pins the exact wording of the scientific prompts. If it fails, a prompt changed.
Change a prompt deliberately by updating its hash in the same commit and explaining why.

## API

Original endpoints (unchanged request fields; responses only gained fields):

- `GET /api/health`
- `POST /api/analyze` multipart: optional `image`, `description`, `protein_context`, `location_context`
- `POST /api/analyze-image` multipart: `image`, optional `protein_context`, `location_context`, `description`
- `POST /api/farmer-guidance` multipart: `question`, optional `protein_type`, `location`, `production_stage`

New under `/api/v1` (interactive docs at `/docs`): `auth/register|login|refresh|logout|me`, `farmers/me`, `farms`,
`countries`, `regions`, `units`, `currencies`, `proteins`, `production-profiles`, `sources`, `listings`,
`listings/{id}/enquiries`, `enquiries`, `dashboard`, `proteins/{slug}/nutrition`, `ai/consumer/nutrition`, `ai/consumer/recipe`,
`ai/knowledge/profile`, `farm-plans`, `farm-plans/allocate`, `farm-plans/{id}/allocations/{allocation_id}/assumptions`, `ai/farmer/plan`, `ai/farmer/cost`.

AI responses include `run_id`, `capability`, `claims` (each with a trust label), `evidence` and `flags`.

## USSD (basic phones)

`POST /api/ussd` is the Africa's Talking USSD callback. It reads the form fields `sessionId`, `serviceCode`, `phoneNumber` and `text`
and replies in plain text that starts with `CON ` (session continues) or `END ` (session ends). Menu: 1 Crop guidance, 2 Market prices,
3 Production costs, 4 Farm progress, 5 Greenhouse advice, 6 Harvest and storage, 0 Exit. In any sub-menu, `0` goes back and `00` returns to the main menu.

- **No invented data.** Market prices, production costs, farm progress and greenhouse readings have no data source yet, so those screens say so.
  Guidance (crop, greenhouse, harvest and storage) comes from the existing Bedrock integration with fixed questions, no numbers, and doses withheld.
  It is general AI advice, ends with "Confirm with an extension officer", and is cached for 24 hours.
- **Protection.** The callback is not signed by Africa's Talking, so set `USSD_CALLBACK_SECRET` and use `https://HOST/api/ussd?token=SECRET`
  as the callback URL (production refuses to start without it). Also available: a service-code check, an IP allow-list, input validation,
  per-phone and global rate limits, and separate limits for AI calls. The access log contains the URL, so treat the token as a secret and rotate it if logs are shared.
- **Sessions** are held in memory (one server process, lost on restart, 5 minute idle expiry, 20000 sessions). After a restart or expiry the caller sees
  "Expired" and the main menu. For several workers use a shared store (Redis or DynamoDB) behind the same four methods in `domains/ussd/session.py`.
- **Limits.** Replies are at most `USSD_MAX_CHARS` (160) characters. Long answers are split into pages ("1. More").
- **Try it locally:** `curl -X POST 'http://localhost:8010/api/ussd?token=SECRET' -d 'sessionId=a1' -d 'serviceCode=*384*1#' -d 'phoneNumber=+254712345678' -d 'text='`
  then repeat with `text=1`, `text=1*3`, and so on (the whole path joined with `*`). For the Africa's Talking sandbox you need a public HTTPS URL for the callback.
- **Sandbox setup, step by step:** see [docs/USSD_SANDBOX.md](docs/USSD_SANDBOX.md). Settings are in `.env.example`.
- **Moving to real phones in Kenya** (codes, costs, approvals, consent, test plan): see [docs/USSD_LIVE_PILOT.md](docs/USSD_LIVE_PILOT.md).
- Not yet built: Swahili, SMS follow-up, linking a phone number to a farmer account, and free-text questions.

## Nutrition values: estimates and verified values

By default a protein's nutrition comes from the AI as a **labelled estimate** (a range, with the weight basis stated, for example
"47 to 60% of dry weight"). It is stored once and reused. It is never shown as a measured value.

A **verified** value needs a source from the registry and two people:

1. A reviewer or admin adds the source: `POST /api/v1/sources`, and a second reviewer approves it (`PATCH /api/v1/sources/{id}` with `{"status":"approved"}`).
2. A reviewer enters the value: `POST /api/v1/proteins/{slug}/nutrition` with `source_id`, `basis` and `protein_percent`.
3. A different reviewer approves it: `PATCH /api/v1/nutrition/{id}/approve`.

Consumers then see the verified value with its source, in place of the estimate. Reviewer accounts are created with the CLI.

## Security notes

- Passwords: Argon2id. Access tokens are short-lived and kept in memory. The refresh token is an HttpOnly,
  SameSite=Strict cookie, stored hashed, rotated on every use, and revoked as a family if an old one is replayed.
- Sign-in failures give one message whether or not the account exists. Accounts lock after repeated failures.
- A farmer can only see and change their own farms. Another user's farm looks like a missing one.
- AI calls are rate limited and recorded as metadata only (no prompts, answers or images).
- Uploaded images are validated, re-encoded, and never stored.

## Important scientific limitation

ProteinAI is a screening aid, not a diagnostic laboratory. A photograph or a description cannot confirm a pathogen,
toxin, food safety or disease. A lack of visible symptoms does not prove a sample is safe. Use expert and laboratory
confirmation for consequential decisions. Starter protein names, production profiles and county data are marked
unreviewed or draft until a reviewer approves them.
