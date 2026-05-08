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
