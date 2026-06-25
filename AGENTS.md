# AGENTS.md

## Purpose

This file gives coding-agent instructions for the `pharmaFlow` repository.

`AGENTS.md` is for Codex, Copilot, and other AI coding agents. It explains how to work safely in this project, which commands to use, which conventions to respect, and which files must be read before changing business logic.

Before changing domain logic, database models, data import behavior, dashboard metrics, forecasting, risk calculations, or machine learning code, read:

```txt
PROJECT_CONTEXT.md
```

## Project Summary

`pharmaFlow` is a hospital central-pharmacy management and decision-support platform.

The goal is to help pharmacy teams import hospital information system exports, normalize article and consumption data, monitor inventory, forecast demand, evaluate shortage risk, estimate expiry risk, and support replenishment decisions for drugs and medical devices.

The project is both a professional software prototype and a data science internship project.

## Current Product Scope

The current application focuses on:

- Central pharmacy inventory intelligence.
- Drugs, medical devices, and other pharmacy-managed products.
- Excel `.xlsx` imports from hospital information system exports.
- Normalized article and commercial-line management.
- Historical consumption processing.
- Demand profile and weekly forecasting for eligible family `900` articles.
- Shortage and expiry risk evaluation.
- Dashboard metrics, alerts, settings, authentication, and user management.
- Replenishment support as a planned workflow, with placeholder pages already present.

## Current Repository Layout

Important current structure:

```txt
pharmaFlow/
├── AGENTS.md
├── PROJECT_CONTEXT.md
├── README.md
├── .env.example
├── docker-compose.yml
│
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   ├── repositories/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── ml/
│   │   └── utils/
│   ├── alembic/
│   ├── tests/
│   ├── requirements.txt
│   └── Dockerfile
│
├── frontend/
│   └── dashboard-vue/
│       ├── src/
│       ├── public/
│       ├── package.json
│       ├── pnpm-lock.yaml
│       ├── vite.config.ts
│       └── Dockerfile
│
├── ml/
│   ├── src/
│   ├── artifacts/
│   ├── requirements.txt
│   └── README.md
│
├── data/
├── docs/
└── scripts/
```

## Technology Stack

Backend:

- Python.
- FastAPI.
- SQLAlchemy.
- Alembic.
- PostgreSQL.
- Pydantic schemas.
- JWT authentication.
- pandas, NumPy, statsmodels.
- pytest.

Frontend:

- Vue 3.
- Vite.
- TypeScript.
- Vue Router.
- Nuxt UI components.
- Tailwind CSS.
- Unovis charts.
- pnpm.

Deployment/local development:

- Docker Compose for PostgreSQL, backend, and frontend.
- `.env.example` documents required variables without real secrets.

## Commands

### Full Project with Docker Compose

From repository root:

```bash
docker compose up --build
```

Stop services:

```bash
docker compose down
```

Validate Compose config:

```bash
docker compose config
```

### Backend Local Development

From repository root:

```bash
cd backend
python -m venv .venv
```

Activate the virtual environment, then:

```bash
pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

Run backend tests:

```bash
cd backend
pytest
```

Run Alembic migrations:

```bash
cd backend
alembic upgrade head
```

Create a new Alembic migration only when the database model change is intentional:

```bash
cd backend
alembic revision --autogenerate -m "describe_change"
```

### Frontend Local Development

```bash
cd frontend/dashboard-vue
pnpm install
pnpm dev
```

Frontend checks:

```bash
cd frontend/dashboard-vue
pnpm lint
pnpm typecheck
pnpm build
```

### ML Local Development

```bash
cd ml
pip install -r requirements.txt
```

Use notebooks or experiments for exploration, but move reusable production-style logic into `.py` files.

## Agent Workflow Rules

1. Always inspect the existing code before editing.
2. Read `PROJECT_CONTEXT.md` before changing business logic, models, imports, dashboard metrics, forecast logic, risk logic, or ML code.
3. Prefer small focused changes over broad rewrites.
4. Preserve existing behavior unless the user clearly requests a behavior change.
5. Follow the current service/repository/schema patterns.
6. Keep FastAPI endpoints thin; put business rules in services.
7. Update related schemas, services, routes, tests, and documentation when adding a feature.
8. Never silently remove existing functionality.
9. Never introduce fake production data. Demo data must be clearly synthetic or sample data.
10. Do not treat old documentation as more authoritative than current code.

## Current Backend Architecture

Use these layers:

```txt
api/endpoints/  -> FastAPI route handlers
schemas/        -> request/response schemas
models/         -> SQLAlchemy models
repositories/   -> database query helpers
services/       -> business logic and calculations
core/           -> config, database, security, exceptions
ml/             -> forecasting/model helpers used by backend
utils/          -> small reusable helpers
```

Endpoint functions should:

- Validate request input through schemas and query parameters.
- Use dependencies for database sessions and authentication.
- Call services for business logic.
- Return response schemas.
- Avoid direct complex business queries when a repository/service function is better.

Services should:

- Contain business rules.
- Handle transformations and calculations.
- Be testable.
- Keep database writes explicit and transactional.

Repositories should:

- Hold reusable query logic.
- Avoid business decisions that belong in services.

## Current Database Domain Rules

Current implemented tables include:

```txt
users
audit_logs
depots
therapies
atc_codes
articles
commercials
consommations
previsions
application_settings
```

Important notes:

- `articles` is the normalized product identity table.
- `commercials` represents HIS/commercial article lines, stock, price, depot, lot, and expiry date.
- `consommations` stores daily consumption history.
- `previsions` stores weekly forecast rows and forecast metadata.
- `application_settings` stores non-secret global settings.
- Older proposed tables such as `raw_data`, `import_batches`, `item_lots`, `item_prices`, `stock_movements`, `inventory_snapshots`, and prediction tables are not current implemented tables.

Schema-change rules:

- Use `snake_case` table and column names when adding new database objects.
- Use explicit foreign keys when possible.
- Use Alembic migrations for intentional schema changes.
- Do not drop tables or columns without explicit user approval.
- If adding raw import traceability, preserve the current normalized workflow and add immutable storage carefully.
- Explain the reason for every schema change in the final response.

## Import and Data Rules

Current imports support `.xlsx` only.

Current import classes:

```txt
articles
consommations
```

Article import required columns:

```txt
Id Articulo
Articulo
Stock
Prix
Lot
Date peremption
DCI
Famille code
Depot
```

Consumption import required columns:

```txt
Famille Code
Date Consommation
Article
Qte
```

Import workflow:

```txt
validation
-> cleaning
-> processing / normalization
-> aggregation when needed
-> insertion or update
-> audit log summary
```

Important rules:

- Do not change accepted file formats unless the user asks or tests are updated.
- Do not assume CSV support; current code accepts `.xlsx`.
- Keep cleaning rules explicit and tested.
- Preserve article normalization behavior unless intentionally changing it.
- Negative consumption quantities are ignored by current aggregation behavior.
- Article import requires positive stock and positive price for normalized insertion.
- Import summaries are stored in `audit_logs`, but the current redesigned schema does not include dedicated raw-row storage.

## Forecasting and Risk Rules

Current forecasting:

- Forecasts are weekly.
- Forecasting is currently limited to family code `900`.
- At least five positive consumption weeks are required.
- The default horizon is 52 weeks.
- Forecasts use `holt_winters_ensemble_v1`.
- Forecast rows are cached in `previsions` by source-history signature.
- Forecast generation also calculates `stock_securite` and `point_cmd`.

Current demand profile:

- Uses weekly aggregation.
- Uses ADI and CV2.
- Classes are `smooth`, `erratic`, `intermittent`, and `lumpy`.

Current risk evaluation:

- Uses forecast cache or generated forecasts.
- Evaluates shortage risk from stock, safety stock, reorder point, and coverage days.
- Evaluates expiry risk from commercial lines, expiry dates, FEFO simulation, and forecast/historical fallback.
- Returns paginated, searchable, sortable article risk rows.

Dashboard rule:

- Dashboard overview must remain read-only.
- Do not trigger forecast generation from dashboard services.

## Authentication and Authorization Rules

Current auth behavior:

- `/auth/login` and `/health` are public.
- Business routes require a bearer token.
- `/users` endpoints require `admin`.
- Updating `/settings/configuration` requires `admin`.
- The frontend stores and sends the bearer token through the API client.
- The frontend redirects unauthenticated users to `/login`.

When adding backend routes:

- Decide whether the route is public, authenticated, or administrator-only.
- Use existing auth dependencies from `backend/app/api/dependencies/auth.py`.
- Never expose password hashes or secret values in responses.

## Frontend Architecture Rules

The frontend lives under:

```txt
frontend/dashboard-vue/
```

Current product pages include:

```txt
/
/login
/articles
/articles/new
/articles/:id
/articles/:id.edit
/import-export
/alerts
/settings
/settings/members
/settings/notifications
/settings/security
/settings/configuration
/replenishment
```

Legacy/template pages may still exist, such as inbox, customers, and older medication pages. Do not use them as the product source of truth unless the task is specifically to refactor or remove them.

Frontend rules:

- Use TypeScript.
- Avoid `any` unless there is no reasonable alternative.
- Keep components focused.
- Prefer composables for reusable state or logic.
- Keep user-facing errors safe and understandable.
- Follow existing API service patterns in `src/services/`.
- Follow existing page organization and route naming.
- Keep documentation in English.
- For UI text, follow the existing page language and avoid mixing languages within the same screen unless the user asks for a language migration.
- Keep the design professional, clean, and suitable for healthcare software.

## Code Style

Python:

- Use type hints where reasonable.
- Keep functions small and focused.
- Use clear names such as `id_article`, `idarticulo`, `date_consommation`, `risk_level`, and `qte_prevue`.
- Use explicit error handling for imports, parsing, database operations, and calculations.
- Keep calculation logic deterministic and covered by tests.

TypeScript/Vue:

- Use typed service responses and request payloads.
- Keep API calls in `src/services/`.
- Keep shared state in composables when reused.
- Do not display raw technical errors to end users.
- Preserve authenticated routing behavior.

SQL/Database:

- Keep schema names consistent with current models.
- Add migrations for schema changes.
- Keep reference data migrations deterministic.
- Avoid destructive database changes without explicit approval.

## Testing and Validation

Before finishing a coding task, run the most relevant checks if dependencies are available:

Backend:

```bash
cd backend
pytest
```

Frontend:

```bash
cd frontend/dashboard-vue
pnpm lint
pnpm typecheck
pnpm build
```

Docker:

```bash
docker compose config
```

Use focused tests for small changes. Broaden test coverage when changing shared services, schema, imports, dashboard metrics, forecast logic, risk logic, auth, or frontend API contracts.

If a check cannot be run, state why in the final response.

## Documentation Rules

Update documentation when changing:

- Project structure.
- Setup commands.
- Environment variables.
- Database schema.
- API behavior.
- Authentication/authorization behavior.
- Data import workflow.
- Forecast or risk logic.
- Dashboard metrics.
- Major frontend modules.

Keep documentation in simple, clear, professional English.

## Security and Privacy Rules

- Never commit secrets.
- Never commit real `.env` files.
- Only commit `.env.example`.
- Never expose sensitive hospital, patient, staff, supplier, or institution-specific data in code, docs, examples, screenshots, tests, or generated outputs.
- Use anonymized or synthetic sample data for tests and demos.
- Do not include patient-level data unless explicit privacy requirements are defined first.
- Avoid mentioning specific institutions in generated documentation unless explicitly requested.
- Do not store sensitive model artifacts in git.

## Git and Change Management

- Make focused changes.
- Do not create unrelated files.
- Do not reformat entire files unless required.
- Do not rename major folders without approval.
- Do not delete raw data, migrations, or configuration files without approval.
- Do not revert user changes unless explicitly requested.
- If adding dependencies, explain why.
- If changing schema, include or update Alembic migrations and tests.

## When Unsure

Choose the safest minimal implementation and document the assumption.

For project/domain questions, prefer `PROJECT_CONTEXT.md` and the current code over older handoff notes.
