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

## Import APIs (Phase 3 Foundation)

Upload consumption Excel or CSV file:

```bash
curl -X POST "http://localhost:8000/api/v1/imports/consumptions" \
  -H "accept: application/json" \
  -H "Content-Type: multipart/form-data" \
  -F "file=@./path/to/consumptions.xlsx"
```

List import batches:

```bash
curl "http://localhost:8000/api/v1/imports?page=1&page_size=20"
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

## Export APIs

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
