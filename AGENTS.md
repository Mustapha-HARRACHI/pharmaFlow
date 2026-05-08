# AGENTS.md

## Purpose

This file gives coding-agent instructions for the `pharmaFlow` repository.

`AGENTS.md` is for Codex, Copilot, and other AI coding agents. It tells the agent how to work safely in this project, which commands to use, which conventions to respect, and which files must be read before changing business logic.

Before changing domain logic, database models, data processing, dashboard metrics, or machine learning code, read:

```txt
PROJECT_CONTEXT.md
```

## Project Summary

`pharmaFlow` is a professional hospital pharmacy management and decision-support platform.

The goal is to help the central pharmacy analyze hospital information system exports, structure raw pharmacy data, monitor inventory, forecast demand, predict shortage risk, estimate expiry risk, and support replenishment decisions for drugs and medical devices.

The project is a professional software project and a data science internship project.

## Current Product Scope

The platform focuses on:

- Hospital pharmacy inventory intelligence.
- Drugs and medical devices.
- Central pharmacy workflows as the main operational scope.
- Data imported from hospital information system exports.
- Demand forecasting.
- Shortage risk prediction.
- Expiry risk prediction.
- Reorder point and safety stock decision support.
- Dashboards, alerts, import/export, and reporting.

The raw data may contain hospital-wide consumption and distribution information, but the application is designed around the central pharmacy because it is the main reception and distribution hub in the hospital supply chain.

## Repository Layout

Recommended monorepo structure:

```txt
pharmaFlow/
├── AGENTS.md
├── PROJECT_CONTEXT.md
├── README.md
├── .gitignore
├── .env.example
├── docker-compose.yml
│
├── docs/
│   └── additional project documentation
│
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── core/
│   │   ├── api/
│   │   ├── models/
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
│   ├── notebooks/
│   ├── src/
│   ├── artifacts/
│   ├── requirements.txt
│   └── README.md
│
├── data/
│   ├── raw/
│   ├── processed/
│   └── external/
│
└── scripts/
    ├── seed_db.py
    ├── load_data.py
    └── export_reports.py
```

## Technology Stack

### Backend

- Python.
- FastAPI.
- SQLAlchemy.
- Alembic.
- PostgreSQL.
- Pydantic schemas.
- JWT-based authentication for multi-user access.
- Service-layer architecture.

### Frontend

- Vue 3.
- Vite.
- TypeScript.
- Nuxt UI components.
- Tailwind CSS.
- pnpm.

### Database

- PostgreSQL.
- SQLAlchemy ORM models.
- Alembic migrations.

### Machine Learning

- Python.
- pandas / NumPy / scikit-learn.
- Time-series forecasting models.
- Classification models for shortage risk.
- Expiry risk estimation models.
- Model artifacts stored under `ml/artifacts/` or a backend-compatible model storage path.

### Deployment / Local Development

- Docker Compose for backend, frontend, and PostgreSQL.
- `.env.example` must document all required variables without real secrets.

## Commands

### Full project with Docker Compose

From repository root:

```bash
docker compose up --build
```

Stop services:

```bash
docker compose down
```

### Backend local development

From repository root:

```bash
cd backend
python -m venv .venv
```

Activate the virtual environment depending on the OS, then:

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

### Frontend local development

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

### ML local development

```bash
cd ml
pip install -r requirements.txt
```

Use notebooks for exploration and `ml/src/` for reusable, production-style scripts.

## Agent Workflow Rules

1. Always inspect the existing code before editing.
2. Do not rewrite large parts of the repository when a small focused change is enough.
3. Preserve existing behavior unless the requested task clearly requires a change.
4. Prefer clean, readable, maintainable code over clever code.
5. Keep changes consistent with the current folder structure and naming style.
6. Explain important architectural changes in the final response.
7. When a task affects business logic, database schema, ML logic, or dashboard metrics, read `PROJECT_CONTEXT.md` first.
8. When adding a new feature, update related schemas, services, routes, tests, and documentation where appropriate.
9. Never silently remove existing functionality.
10. Never introduce fake production data. Sample data must be clearly labeled as sample or demo data.

## Code Style

### Python

- Use `snake_case` for files, functions, variables, and database columns.
- Use type hints where reasonable.
- Keep functions small and focused.
- Use service classes or service functions for business logic.
- Keep FastAPI endpoints thin.
- Do not put heavy business logic directly inside route functions.
- Prefer clear names: `item_id`, `lot_id`, `consumption_date`, `risk_level`, `predicted_quantity`.
- Use explicit error handling for data import, parsing, and database operations.

### TypeScript / Vue

- Use TypeScript.
- Avoid `any` unless absolutely necessary.
- Keep components focused.
- Use clear component names.
- Prefer composables for reusable state or logic.
- Keep UI text in English.
- Keep the design professional, clean, and suitable for healthcare software.
- Do not display raw technical errors to end users.

### SQL / Database

- Use `snake_case` table and column names.
- Prefer explicit foreign keys.
- Preserve raw imported data.
- Store cleaned/structured data separately from raw data.
- Use migrations for schema changes.
- Do not drop tables or columns without explicit user approval.
- Do not change database schema freely; explain the reason first.

## Backend Architecture Rules

Recommended backend layers:

```txt
api/endpoints/  -> FastAPI route handlers
schemas/        -> request/response schemas
models/         -> SQLAlchemy models
services/       -> business logic
core/           -> config, database, security
ml/             -> model loading and inference helpers
utils/          -> small reusable helpers
```

Endpoint functions should:

- Validate input through schemas.
- Call services.
- Return response schemas.
- Avoid direct complex queries when a service function is better.

Services should:

- Contain business rules.
- Handle transformations.
- Use repositories/helpers if queries become complex.
- Be testable.

## Frontend Architecture Rules

The frontend currently lives under:

```txt
frontend/dashboard-vue/
```

Use the existing Vue/Vite structure. The current frontend already contains pages such as home, inbox, medications, and settings. New modules should follow the same page/component organization.

Recommended pharmaFlow pages:

```txt
Dashboard
Medications
Import / Export
Alerts
Demand Forecasting
Shortage Risk
Expiry Risk
Replenishment
Settings
```

When adapting existing template pages, remove generic template wording and replace it with pharmaFlow-specific healthcare/pharmacy content.

## Database Domain Rules

The current proposed tables are:

```txt
import_batches
raw_data
article_items
services
item_lots
item_prices
stock_movements
daily_consumptions
inventory_snapshots
reorder_parameters
demand_forecasts
shortage_risk_predictions
expiry_risk_predictions
```

Treat this schema as an evolving proposal. It can change, but schema changes must remain consistent with the project context and must be explained.

Core principles:

- Keep original HIS export rows in `raw_data`.
- Use `import_batches` to trace every imported file.
- Use `article_items` for normalized drugs and medical devices.
- Use `item_lots` for batch/lot and expiry tracking.
- Use `item_prices` for cost calculations.
- Use `daily_consumptions` for aggregated consumption by item/date/service.
- Use prediction tables to store model outputs and audit inference results.

## Data and ML Rules

- The project data comes mainly from Excel exports from the hospital information system.
- Historical data currently covers approximately February 2021 to April 2026.
- Raw data must never be deleted or overwritten.
- Keep raw and processed data separated.
- Data cleaning must be reproducible.
- Notebooks are allowed for exploration, but reusable logic must be moved into `.py` files.
- ML results must include model name, prediction date, horizon, and enough metadata to make outputs traceable.
- Forecasting horizons may include 7 days, 15 days, 1 month, 3 months, 6 months, and 1 year.
- Expiry risk logic depends on lot numbers, expiry dates, current lot quantity, and expected consumption before expiry.
- Cost analysis depends on item prices or lot prices.

## Security and Privacy Rules

- Never commit secrets.
- Never commit `.env` files.
- Only commit `.env.example`.
- Never expose sensitive hospital, patient, staff, supplier, or institution-specific data in code, docs, examples, screenshots, or tests.
- Use anonymized or synthetic sample data for tests and demos.
- Do not include patient-level data unless the project explicitly requires it and privacy rules are defined.
- Avoid mentioning specific institutions in generated documentation unless explicitly requested.

## Testing and Validation

Before finishing a coding task, run the most relevant checks if the tools and dependencies are available:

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

If a check cannot be run, state why.

## Documentation Rules

Update documentation when changing:

- Project structure.
- Setup commands.
- Environment variables.
- Database schema.
- API behavior.
- Data import workflow.
- ML pipeline behavior.
- Major UI modules.

Keep documentation in English.

## Git and Change Management

- Make focused changes.
- Do not create unrelated files.
- Do not reformat entire files unless required.
- Do not rename major folders without approval.
- Do not delete raw data, migrations, or configuration files without approval.
- If changing schema, include or update Alembic migrations.
- If adding dependencies, explain why.

## When Unsure

If a requirement is ambiguous, choose the safest minimal implementation and document the assumption.

For project/domain questions, prefer the information in `PROJECT_CONTEXT.md`.
