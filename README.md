# pharmaFlow

`pharmaFlow` is a hospital central-pharmacy decision-support platform for inventory intelligence, demand forecasting, shortage-risk evaluation, expiry-risk estimation, and replenishment support for drugs and medical devices.

The application turns hospital information system Excel exports into structured pharmacy data, operational dashboards, article views, forecasts, and risk-priority lists.

## Current Status

The project is an active MVP/prototype. It currently includes:

- FastAPI backend with SQLAlchemy, Alembic, PostgreSQL, JWT authentication, service/repository layers, and tests.
- Vue 3 dashboard frontend with Vite, TypeScript, Nuxt UI, Tailwind CSS, authenticated routing, and API services.
- Docker Compose for PostgreSQL, backend, and frontend.
- Excel `.xlsx` import for article database files and consumption files.
- Article management with normalized article identities, commercial lines, stock value, ATC/therapy enrichment, ABC display, cold-chain flag, and active/inactive status.
- Weekly demand forecasting for eligible family `900` articles.
- Stored forecast cache in `previsions`.
- Shortage and expiry risk evaluation.
- Dashboard overview connected to real backend metrics.
- Settings, profile, security, notification, and administrator user-management screens.

## Current Feature Areas

Implemented or partially implemented:

```txt
Authentication and protected business routes
Admin user management
Application configuration
Article database import
Consumption history import
Article list, create, detail, and edit
Commercial line management
Article demand profile
Weekly demand forecasting
Shortage and expiry risk evaluation
Dashboard overview
Alerts page
Settings pages
Replenishment placeholder pages
```

Still planned or incomplete:

```txt
Dedicated immutable raw import storage
Import batch history table
Export/report APIs
Full replenishment workflow UI
Full use of configurable settings in every calculation
Removal or refactor of remaining template pages
Advanced ML training pipeline outside the backend forecasting engine
```

## Tech Stack

Backend:

```txt
Python
FastAPI
SQLAlchemy
Alembic
PostgreSQL
Pydantic
JWT authentication
pandas
NumPy
statsmodels
pytest
```

Frontend:

```txt
Vue 3
Vite
TypeScript
Vue Router
Nuxt UI
Tailwind CSS
Unovis
pnpm
```

Development:

```txt
Docker
Docker Compose
```

## Repository Structure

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
│   ├── raw/
│   ├── processed/
│   └── external/
│
├── docs/
└── scripts/
```

## Environment Setup

Create a local `.env` file from the example:

```bash
cp .env.example .env
```

Important variables:

```env
POSTGRES_DB=pharmaflow
POSTGRES_USER=pharmaflow_user
POSTGRES_PASSWORD=replace_password
POSTGRES_PORT=5433

BACKEND_HOST=0.0.0.0
BACKEND_PORT=8000
CORS_ALLOW_ORIGINS=*

FRONTEND_PORT=5173
VITE_API_BASE_URL=http://localhost:8000

SECRET_KEY=replace_secret_key
ACCESS_TOKEN_EXPIRE_MINUTES=60
```

Never commit the real `.env` file.

## Run with Docker Compose

From the repository root:

```bash
docker compose up --build
```

The backend container runs Alembic migrations before starting Uvicorn.

Default local URLs:

```txt
Frontend: http://localhost:5173
Backend:  http://localhost:8000
API docs: http://localhost:8000/docs
```

Stop services:

```bash
docker compose down
```

## Backend Development

From the repository root:

```bash
cd backend
python -m venv .venv
```

Activate the virtual environment for your operating system, then run:

```bash
pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

Run migrations:

```bash
alembic upgrade head
```

Run backend tests:

```bash
pytest
```

## Frontend Development

From the repository root:

```bash
cd frontend/dashboard-vue
pnpm install
pnpm dev
```

Run frontend checks:

```bash
pnpm lint
pnpm typecheck
pnpm build
```

## ML Workspace

The `ml/` folder is reserved for experiments, training scripts, and model artifacts.

```bash
cd ml
pip install -r requirements.txt
```

Do not store sensitive hospital data or real secrets in this folder.

## Main Data Model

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

Important note: older documentation mentioned `raw_data`, `import_batches`, `item_lots`, and prediction tables as proposed concepts. The current redesigned schema does not implement those tables yet.

## Import Workflow

Current imports accept `.xlsx` files only.

Article import endpoint:

```txt
POST /api/v1/imports/articles
POST /api/v1/imports/articles/validate
```

Required article columns:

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

Consumption import endpoint:

```txt
POST /api/v1/imports/consommations
POST /api/v1/imports/consommations/validate
```

Required consumption columns:

```txt
Famille Code
Date Consommation
Article
Qte
```

Pipeline:

```txt
.xlsx file
    -> validation
    -> cleaning
    -> normalization
    -> aggregation when needed
    -> database upsert
    -> audit log summary
```

## Main API Areas

Base prefix:

```txt
/api/v1
```

Available areas:

```txt
GET  /health
POST /auth/login
GET  /auth/me
PATCH /auth/profile
POST /auth/avatar
DELETE /auth/avatar
POST /auth/logout
PATCH /auth/password

/users
/settings/configuration
/imports/articles
/imports/consommations
/articles
/articles/{id_article}/forecast
/risks/evaluate
/dashboard/overview
/data-availability
```

Most business routes require a bearer token. User management and configuration updates require the `admin` role.

## Forecasting and Risk

Current forecasting rules:

- Forecasting is currently focused on family code `900`.
- At least five positive weekly consumption periods are required.
- Forecasts are weekly.
- The default horizon is 52 weeks.
- Forecast rows are cached in `previsions`.
- The current model is `holt_winters_ensemble_v1`.

Risk evaluation includes:

- Shortage level based on stock, safety stock, reorder point, and forecast coverage.
- Expiry risk based on commercial lines, expiry dates, and FEFO-style simulation.
- Traditional consumption indicators.
- Paginated and sortable risk results for the frontend alerts page.

## Documentation

Important files:

```txt
PROJECT_CONTEXT.md
README.md
AGENTS.md
docs/CHATGPT_HANDOFF.md
```

- `PROJECT_CONTEXT.md`: business, data, schema, ML, and product context.
- `README.md`: project overview and setup guide.
- `AGENTS.md`: rules for Codex, Copilot, and other coding agents.
- `docs/CHATGPT_HANDOFF.md`: older handoff/audit notes. Use with care because parts may be outdated.

## Validation Checklist

Before finishing relevant changes, run the checks that match the area changed:

```bash
cd backend
pytest
```

```bash
cd frontend/dashboard-vue
pnpm lint
pnpm typecheck
pnpm build
```

```bash
docker compose config
```

If a check cannot be run, document the reason.

## Privacy and Safety

Do not commit:

```txt
.env
real hospital data
patient-level data
secrets
private credentials
sensitive exports
model artifacts containing sensitive data
```

Use anonymized or synthetic data for tests and demos.

## License

To be defined.
