# pharmaFlow

`pharmaFlow` is an AI-powered hospital pharmacy decision-support platform for inventory intelligence, demand forecasting, shortage risk prediction, expiry risk detection, and replenishment support for drugs and medical devices.

The project transforms raw hospital information system exports into structured, actionable dashboards and predictive insights for pharmacy managers.

## Project Status

This repository is under active development.

Current stage:

```txt
MVP / prototype development
```

The first priority is to build a stable foundation:

- Clean project structure.
- Docker Compose environment.
- FastAPI backend.
- PostgreSQL database.
- SQLAlchemy models.
- Vue dashboard frontend.
- Excel data import.
- Raw and cleaned data storage.
- Initial dashboards and analytics.

## Main Goals

`pharmaFlow` aims to help hospital pharmacy teams:

- Monitor pharmacy inventory.
- Analyze consumption history.
- Forecast future demand.
- Detect shortage risk.
- Detect expiry risk at lot level.
- Support reorder point and safety stock decisions.
- Reduce reactive decision-making.
- Improve visibility across drugs and medical devices.

## Main Users

The first version is designed mainly for:

- Head of pharmacy manager.
- Pharmacy manager assistants.
- Central pharmacy staff.

## Key Features

Planned features:

```txt
Authentication and multi-user access
Medication and medical device management
Excel import from HIS exports
Raw data preservation
Data cleaning and preprocessing
Consumption aggregation
Inventory dashboard
Demand forecasting
Shortage risk alerts
Expiry risk alerts
Replenishment recommendations
Reports and data export
```

## Tech Stack

### Backend

```txt
Python
FastAPI
SQLAlchemy
Alembic
PostgreSQL
Pydantic
JWT authentication
```

### Frontend

```txt
Vue 3
Vite
TypeScript
Nuxt UI components
Tailwind CSS
pnpm
```

### Data Science / Machine Learning

```txt
Python
pandas
NumPy
scikit-learn
time-series forecasting models
classification models
ML artifacts
```

### DevOps

```txt
Docker
Docker Compose
```

## Recommended Repository Structure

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

## Getting Started

### 1. Clone the repository

```bash
git clone <repository-url>
cd pharmaFlow
```

### 2. Create the environment file

Copy the example environment file:

```bash
cp .env.example .env
```

Example variables:

```env
POSTGRES_DB=pharmaflow
POSTGRES_USER=pharmaflow_user
POSTGRES_PASSWORD=change_me
DATABASE_URL=postgresql+psycopg://pharmaflow_user:change_me@postgres:5432/pharmaflow

BACKEND_HOST=0.0.0.0
BACKEND_PORT=8000
CORS_ALLOW_ORIGINS=*
SECRET_KEY=change_me
ACCESS_TOKEN_EXPIRE_MINUTES=60

# Leave empty to auto-detect the current host and call backend on :8000
VITE_API_BASE_URL=
```

Never commit the real `.env` file.

## Run with Docker Compose

From the project root:

```bash
docker compose up --build
```

The services should include:

```txt
backend
frontend
postgres
```

Stop the environment:

```bash
docker compose down
```

## Backend Development

Go to the backend folder:

```bash
cd backend
```

Create a virtual environment:

```bash
python -m venv .venv
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Run the backend:

```bash
python -m uvicorn app.main:app --reload
```

Run tests:

```bash
pytest
```

Run migrations:

```bash
alembic upgrade head
```

## Frontend Development

Go to the frontend folder:

```bash
cd frontend/dashboard-vue
```

Install dependencies:

```bash
pnpm install
```

Run the frontend:

```bash
pnpm dev
```

Run checks:

```bash
pnpm lint
pnpm typecheck
pnpm build
```

## Data Workflow

The expected data workflow is:

```txt
Excel export from HIS
    ↓
Import batch registration
    ↓
Raw data storage
    ↓
Cleaning and normalization
    ↓
Structured pharmacy tables
    ↓
Daily consumption aggregation
    ↓
Forecasting and risk prediction
    ↓
Dashboard, alerts, and reports
```

The project keeps both:

```txt
raw imported data
processed / cleaned data
```

## Import / Export Workflow (Current)

- Article Database imports use `POST /api/v1/imports/articles`.
- Accepted upload format is currently strict `.xlsx` only.
- Raw imported rows are append-only in `raw_data`.
- Cleaned/upserted article records are written to `article_items` using `his_article_id = idarticulo`.
- Import analysis is stored in `audit_logs.metadata` and can be retrieved with:
  - `GET /api/v1/imports/{import_batch_id}/analysis`
- Safe database exports:
  - `GET /api/v1/exports/database-summary`
  - `GET /api/v1/exports/database.zip`

Legacy consumption import/export endpoints are still present for compatibility but are not used by the updated Import / Export page workflow.

## Main Data Entities

Planned database entities:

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

## AI Modules

### Demand Forecasting

Forecast expected consumption over several horizons:

```txt
7 days
15 days
1 month
3 months
6 months
1 year
```

### Shortage Risk Prediction

Estimate the probability or risk level of stockout:

```txt
low
medium
high
```

### Expiry Risk Prediction

Estimate whether a lot may expire before being consumed and suggest actions.

Example outputs:

```txt
probability_expire_before_use
risk_level
recommended_action
```

## Documentation

Important documentation files:

```txt
README.md
AGENTS.md
PROJECT_CONTEXT.md
```

- `README.md`: human-readable project presentation and setup.
- `AGENTS.md`: rules and instructions for Codex, Copilot, and AI coding agents.
- `PROJECT_CONTEXT.md`: business, data, and ML context of the project.

## Development Roadmap

### Phase 1 — Foundation

- Repository structure.
- Docker Compose.
- PostgreSQL.
- FastAPI backend.
- Frontend base layout.
- Authentication.
- SQLAlchemy models.

### Phase 2 — Data Import

- Excel upload.
- Import batches.
- Raw data storage.
- Data validation.
- Basic preprocessing.

### Phase 3 — Core Application

- Medications/items page.
- Services page.
- Stock movements.
- Consumption dashboard.
- Import/export page.

### Phase 4 — Analytics and AI

- Demand forecasting.
- Shortage risk prediction.
- Expiry risk prediction.
- Replenishment rules.

### Phase 5 — Reporting

- Alerts.
- Exportable reports.
- Dashboard improvements.
- Cost and stock value analysis.

## Important Notes

This project should use anonymized, synthetic, or non-sensitive data in demos and tests.

Do not commit:

```txt
.env
real hospital data
secrets
private credentials
sensitive exports
```

## License

To be defined.
