# pharmaFlow Backend

## Local Run

```bash
cd backend
python -m venv .venv
```

Activate the virtual environment, then:

```bash
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

## Alembic Migrations

Run all migrations:

```bash
cd backend
alembic upgrade head
```

Create a new migration after intentional model changes:

```bash
cd backend
alembic revision --autogenerate -m "describe_change"
```

Rollback one migration:

```bash
cd backend
alembic downgrade -1
```

## Docker Compose Integration

From repository root:

```bash
docker compose up --build -d
```

Run migrations inside backend container:

```bash
docker compose exec backend alembic upgrade head
```

## Test Database Connection

Check PostgreSQL engine from the database container:

```bash
docker compose exec postgres psql -U pharmaflow_user -d pharmaflow -c "SELECT version();"
```

Check backend health endpoint:

```bash
curl http://localhost:8000/api/v1/health
```

## Article APIs

List articles:

```bash
curl "http://localhost:8000/api/v1/articles"
```

Get the View Article payload for one article:

```bash
curl "http://localhost:8000/api/v1/articles/123/view"
```

The view payload includes article details, stock summary, linked commercial lines,
daily historical consumptions, the current ABC class, and a demand profile only
for family code `900` articles with at least five positive consumption weeks.

## Article Forecast API

Generate or reuse the standard 52-week article forecast:

```bash
curl -X POST \
  "http://localhost:8000/api/v1/articles/123/forecast?horizon_mode=next_year"
```

Generate or extend the stored weekly forecast through the latest commercial
expiry date, with a minimum target of one calendar year after the latest source
consumption date:

```bash
curl -X POST \
  "http://localhost:8000/api/v1/articles/123/forecast?horizon_mode=expiry_date"
```

The expiry horizon uses complete Monday-to-Sunday forecast weeks and includes
the week containing the computed target date. Existing rows with the same model
and source-history signature are reused, and only missing future weeks are
inserted.

## Risks API

Evaluate one paginated page of family `900` article risks:

```bash
curl -X POST \
  "http://localhost:8000/api/v1/risks/evaluate?page=1&page_size=10&search=&sort_by=stock_total&sort_dir=desc"
```

The endpoint uses the latest consumption date as its data reference date. It
searches by article nomenclature, reuses valid forecast cache rows, and returns
article shortage risk, FEFO expiry risk, traditional consumption comparisons,
commercial-line details, and FEFO-allocated forecast quantities. Supported sort
fields are `stock_securite`, `point_cmd`, `stock_total`, `prevision_qte`,
`nearest_expiry_date`, `shortage_level`, and `expiry_percent`, with `asc` or
`desc` direction. Calculated sorting evaluates the filtered candidate set before
pagination so ordering remains global across pages. Without sorting, the
efficient stable nomenclature/article-ID pagination is preserved. Page size is
capped at `20`.

## Dashboard API

Get the dashboard overview:

```bash
curl "http://localhost:8000/api/v1/dashboard/overview"
```

The dashboard overview is read-only. It does not trigger forecast generation.
It returns inventory KPI, historical consumption KPI, chart data, family and
depot distributions, top stock value, top consumption value, forecasting cache
coverage, and risk summaries.

The main consumption-value KPI is calculated from all available historical
consumption data and does not depend on the date range selected in the frontend
consumption chart. The chart total can still change with the selected range.

Coverage-dependent dashboard sections should be displayed only when forecast/risk
coverage is complete enough to evaluate them reliably in the UI:

- expiry deadlines;
- shortage or risk distribution;
- expiry risk distribution.

Dashboard detail rows remain available through:

```bash
curl "http://localhost:8000/api/v1/dashboard/details/shortage_high"
```

## Import APIs (Smart File Upload)

Upload supported file (`.xlsx` only).
The backend auto-detects whether the file is an Article Database file or a Consumption file:

```bash
curl -X POST "http://localhost:8000/api/v1/imports/files" \
  -H "accept: application/json" \
  -H "Content-Type: multipart/form-data" \
  -F "file=@./path/to/file.xlsx"
```

List import batches (latest first, activity-style pagination):

```bash
curl "http://localhost:8000/api/v1/imports?limit=5&offset=0"
```

Get one import batch:

```bash
curl "http://localhost:8000/api/v1/imports/1"
```

Get raw rows for one import batch:

```bash
curl "http://localhost:8000/api/v1/imports/1/raw-data?page=1&page_size=100"
```

Get import analysis summary:

```bash
curl "http://localhost:8000/api/v1/imports/1/analysis"
```

Backward-compatible aliases remain available:

```bash
curl -X POST "http://localhost:8000/api/v1/imports/articles" \
  -H "accept: application/json" \
  -H "Content-Type: multipart/form-data" \
  -F "file=@./path/to/file.xlsx"

curl -X POST "http://localhost:8000/api/v1/imports/consumptions" \
  -H "accept: application/json" \
  -H "Content-Type: multipart/form-data" \
  -F "file=@./path/to/consumptions.xlsx"
```

## Export APIs

Export the dashboard/database workbook as XLSX:

```bash
curl -L \
  -H "Authorization: Bearer <token>" \
  "http://localhost:8000/api/v1/exports/database-xlsx" \
  -o pharmaflow_export.xlsx
```

The response content type is:

```text
application/vnd.openxmlformats-officedocument.spreadsheetml.sheet
```

The generated filename follows this pattern:

```text
pharmaflow_export_<YYYYMMDD_HHMM>.xlsx
```

Access is limited to:

- Administrateur SI;
- Pharmacien hospitalier.

Preparateur and Responsable logistique users are rejected with insufficient
access.

The XLSX contains one workbook with:

- first sheet: `besoins forecasting`, filled from the Excel model;
- following sheets: database tables safe for export.

The model template is stored in:

```text
app/templates/model_besoins_forcasting.xlsx
```

The exported model sheet reads the real headers from the template. The current
model uses `Risk Shortage` and does not use `Forecasting Models`.

Model values are filled from these sources:

- lots, average price, and expiry references from commercial lines;
- ATC, family code, ABC class, nomenclature, and description from articles;
- historical quantity from the existing article/consumption matching logic;
- forecast quantity from `article_risk.prevision_qte` when available;
- expiration risk from `article_risk.risk_expiration_percentage`;
- shortage risk from `article_risk.shortage_level`.

Sensitive columns are excluded from table sheets when their names contain:

```text
password, hash, token, secret
```

Export all raw data as CSV:

```bash
curl -L "http://localhost:8000/api/v1/exports/raw-data" -o raw_data.csv
```

Export one batch raw data as CSV:

```bash
curl -L "http://localhost:8000/api/v1/exports/raw-data/1" -o raw_data_batch_1.csv
```

Export all normalized daily consumptions as CSV:

```bash
curl -L "http://localhost:8000/api/v1/exports/daily-consumptions" -o daily_consumptions.csv
```

Export one batch normalized daily consumptions as CSV:

```bash
curl -L "http://localhost:8000/api/v1/exports/daily-consumptions/1" -o daily_consumptions_batch_1.csv
```

Get raw-data summary:

```bash
curl "http://localhost:8000/api/v1/exports/raw-data/summary"
```

Get normalized summary:

```bash
curl "http://localhost:8000/api/v1/exports/daily-consumptions/summary"
```

Get database summary for safe export tables:

```bash
curl "http://localhost:8000/api/v1/exports/database-summary"
```

Export safe database tables as ZIP of CSV files:

```bash
curl -L "http://localhost:8000/api/v1/exports/database.zip" -o pharmaflow_database.zip
```
