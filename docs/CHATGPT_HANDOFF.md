# CHATGPT Handoff Report (pharmaFlow)

Audit date: May 10, 2026

## 1. Project Identity

- Project name: `pharmaFlow`
- Project type: hospital central-pharmacy decision-support platform
- Main purpose: import HIS data, preserve raw traceability, clean/normalize data, and support a future dashboard, alerts, forecasting, shortage risk, expiry risk, and replenishment decisions.
- Scope: medicines and medical devices
- Main users: head pharmacy manager and pharmacy assistants

## 2. Existing Context Files

- `AGENTS.md`: operational rules for coding agents (workflow, safety constraints, architecture, style, and validation expectations).
- `PROJECT_CONTEXT.md`: business/domain context, data source assumptions, central-pharmacy scope, proposed schema, and target ML modules.
- `README.md`: high-level project overview, setup, stack, roadmap, and development workflow.

For a new ChatGPT conversation, upload or paste these files together with this handoff file:

- `AGENTS.md`
- `PROJECT_CONTEXT.md`
- `README.md`
- `docs/CHATGPT_HANDOFF.md`

## 3. Current Repository Structure

Important current structure (trimmed, excluding caches/build artifacts like `node_modules`, `.venv`, `__pycache__`, `.pnpm-store`, `dist`):

```txt
pharmaFlow/
+-- AGENTS.md
+-- PROJECT_CONTEXT.md
+-- README.md
+-- .env.example
+-- docker-compose.yml
+-- docs/
¦   +-- README.md
¦   +-- CHATGPT_HANDOFF.md
+-- backend/
¦   +-- app/
¦   ¦   +-- main.py
¦   ¦   +-- api/
¦   ¦   ¦   +-- router.py
¦   ¦   ¦   +-- endpoints/
¦   ¦   ¦       +-- health.py
¦   ¦   ¦       +-- imports.py
¦   ¦   ¦       +-- exports.py
¦   ¦   +-- core/
¦   ¦   +-- models/
¦   ¦   +-- repositories/
¦   ¦   +-- schemas/
¦   ¦   +-- services/
¦   ¦   +-- ml/
¦   ¦   +-- utils/
¦   +-- alembic/
¦   ¦   +-- env.py
¦   ¦   +-- versions/
¦   ¦       +-- 20260508_0001_phase2_minimal_schema.py
¦   ¦       +-- 20260508_0002_daily_consumptions_traceability.py
¦   +-- tests/
¦   ¦   +-- conftest.py
¦   ¦   +-- test_phase3_import_export_api.py
¦   +-- requirements.txt
¦   +-- alembic.ini
¦   +-- Dockerfile
+-- frontend/
¦   +-- dashboard-vue/
¦       +-- src/
¦       ¦   +-- pages/
¦       ¦   ¦   +-- index.vue
¦       ¦   ¦   +-- medications.vue
¦       ¦   ¦   +-- import-export.vue
¦       ¦   ¦   +-- inbox.vue
¦       ¦   ¦   +-- customers.vue
¦       ¦   ¦   +-- settings.vue
¦       ¦   ¦   +-- settings/
¦       ¦   +-- layouts/default.vue
¦       ¦   +-- services/importExportApi.ts
¦       ¦   +-- components/
¦       +-- package.json
¦       +-- pnpm-lock.yaml
¦       +-- vite.config.ts
¦       +-- Dockerfile
+-- ml/
¦   +-- README.md
¦   +-- requirements.txt
¦   +-- artifacts/.gitkeep
¦   +-- notebooks/.gitkeep
¦   +-- src/
¦       +-- data_preprocessing.py
¦       +-- feature_engineering.py
¦       +-- evaluation.py
¦       +-- train_forecast.py
¦       +-- train_shortage.py
¦       +-- train_expiry.py
+-- data/
¦   +-- raw/.gitkeep
¦   +-- processed/.gitkeep
¦   +-- external/.gitkeep
+-- scripts/
    +-- seed_db.py
    +-- load_data.py
    +-- export_reports.py
```

## 4. Completed Phases

### Phase 1 (foundation) - implemented

- Monorepo scaffold in place.
- Docker Compose file with `postgres`, `backend`, `frontend` services.
- Backend FastAPI app bootstrapped.
- Frontend Vue/Vite app bootstrapped.
- PostgreSQL container configured.
- Health endpoint implemented: `GET /api/v1/health`.

### Phase 2 (DB + ORM) - implemented in code/migrations

- SQLAlchemy setup present.
- Alembic setup present with two migrations.
- Initial PostgreSQL schema defined in migration `20260508_0001`.
- Tables implemented in migrations/models:
  - `users`
  - `audit_logs`
  - `import_batches`
  - `raw_data`
  - `article_items`
  - `services`
  - `daily_consumptions`
- Traceability relationship improvement implemented in migration `20260508_0002`:
  - `daily_consumptions.import_batch_id`
  - unique constraint updated to include batch.

### Phase 3 (import/export backend foundation) - implemented

- Import/export API foundation implemented under:
  - `backend/app/api/endpoints/imports.py`
  - `backend/app/api/endpoints/exports.py`
- Excel import support implemented.
- CSV import support implemented (`.csv` accepted; tested in `test_phase3_import_export_api.py`).
- Raw data preservation implemented (`raw_data` inserts for each parsed row).
- Import analysis implemented (stored in `audit_logs.metadata` and retrievable).
- Raw export implemented.
- Cleaned export (`daily_consumptions`) implemented.
- Audit log creation implemented for import actions.
- `daily_consumptions.import_batch_id` traceability improvement implemented.

### Phase 4 (frontend Import & Export) - implemented with partial app-wide maturity

- `Import & Export` page exists at route `/import-export`.
- Sidebar integration exists (`default.vue` includes the link).
- Upload interface implemented with single-file flow.
- Import Activity list implemented.
- Per-batch `View analysis` action implemented.
- Per-batch `Export raw` and `Export cleaned` actions implemented.
- Current refinement status: this page is significantly more focused than template pages and already uses backend API hooks.

### Known UI Issues (current reality)

- Old global sections such as overall `Export`/`Summary`/legacy import-result blocks are not present on current `import-export.vue`; current design is batch-centric.
- Other core pages are still template-like or not connected to pharmaFlow backend data:
  - `medications.vue` still uses template customer-style table and external demo API.
  - `index.vue` (Home) still uses template dashboard widgets.
- Sidebar includes `Alerts` and `Replenishment` links, but no matching page files currently exist in `src/pages` for those routes.

## 5. Current Database Schema

Source of truth in repo: SQLAlchemy models + Alembic migrations (`20260508_0001`, `20260508_0002`).

Current target tables:

- `users`
  - `id`, `email`, `full_name`, `role`, `hashed_password`, `is_active`, `created_at`, `updated_at`, `last_login_at`

- `audit_logs`
  - `id`, `user_id`, `action`, `entity_type`, `entity_id`, `description`, `ip_address`, `user_agent`, `metadata` (JSONB), `created_at`

- `import_batches`
  - `id`, `file_name`, `imported_at`, `rows_count`, `imported_by_user_id`

- `raw_data`
  - `id`, `import_batch_id`, `code_dci`, `dci`, `numero`, `fecha`, `idarticulo`, `familia`, `grupo`, `subgrupo`, `article`, `qte`, `service`, `created_at`

- `article_items`
  - `id`
  - `his_article_id`
  - `name`
  - `dci_code`
  - `dci_name`
  - `family_code`
  - `group_code`
  - `subgroup_code`
  - `created_at`
  - `updated_at`

- `services`
  - `id`, `name`

- `daily_consumptions`
  - `id`, `import_batch_id`, `consumption_date`, `item_id`, `service_id`, `total_quantity`, `total_cost`, `created_at`, `updated_at`

- `alembic_version`
  - managed by Alembic after migrations are applied.

Important interpretation:

- `article_items` currently represents central inventory articles that can include both medicines and medical devices.
- No explicit `item_type` column exists yet; this can be added later if business rules require strict categorization.

Runtime note from this audit:

- The currently running database had no relations at audit time (`\dt` returned no tables), meaning migrations were not yet applied in that DB instance.

## 6. Current Backend API Endpoints

Base prefix: `/api/v1`

### Health

- `GET /api/v1/health`

### Imports

- `POST /api/v1/imports/consumptions`
- `GET /api/v1/imports`
- `GET /api/v1/imports/{import_batch_id}`
- `GET /api/v1/imports/{import_batch_id}/raw-data`
- `GET /api/v1/imports/{import_batch_id}/analysis`

### Exports

- `GET /api/v1/exports/raw-data`
- `GET /api/v1/exports/raw-data/{import_batch_id}`
- `GET /api/v1/exports/daily-consumptions`
- `GET /api/v1/exports/daily-consumptions/{import_batch_id}`
- `GET /api/v1/exports/raw-data/summary`
- `GET /api/v1/exports/daily-consumptions/summary`

Endpoint limitations (current):

- No auth/authorization checks yet on these endpoints.
- Import accepts one file per request (`file: UploadFile`).
- Cleaned export depends on successful normalization into `daily_consumptions`.
- If migrations are not applied, data endpoints return `500` (observed during this audit).

## 7. Current Frontend Pages

Current page files include:

- `Home` (`/`)
- `Medications` (`/medications`)
- `Import & Export` (`/import-export`)
- `Settings` (`/settings` and nested)
- Template pages still present: `/inbox`, `/customers`

Requested module status:

- Home: exists, still template-style dashboard widgets.
- Medications: exists, still template-style and not wired to real `article_items` backend.
- Import & Export: exists and is backend-integrated.
- Alerts: sidebar links exist, but no dedicated page files currently in `src/pages`.
- Replenishment: sidebar links exist, but no dedicated page files currently in `src/pages`.
- Settings: exists (profile/members/notifications/security template sections).

Import & Export page behavior (`/import-export`):

- Uses single-file upload (`Upload one file at a time`).
- Supports extensions: `.xlsx`, `.xlsm`, `.xltx`, `.xltm`, `.csv`.
- Shows Import Activity list with per-batch actions.
- `View analysis` loads import summary + raw preview head(5).
- `Export raw` and `Export cleaned` are per-batch actions.
- Old global export/summary blocks are removed from this page.

## 8. Import / Export Workflow

Current implemented flow:

```txt
Local Excel/CSV file
-> POST /api/v1/imports/consumptions
-> import_batches
-> raw_data
-> article_items / services / daily_consumptions (when row validation passes)
-> audit_logs (IMPORT_FILE metadata)
-> frontend Import Activity
-> View analysis
-> Export raw CSV or cleaned CSV
```

Operational rules reflected in code:

- Raw rows are preserved in `raw_data` as traceability layer.
- Every import creates a new `import_batch`.
- Deleting the original local source file does not remove imported database records.
- Raw export should remain available whenever raw rows exist.
- Cleaned export availability depends on normalization success (`normalized_rows_inserted > 0`).

## 9. Current Validation Status

Commands were run non-destructively on May 10, 2026.

### Docker and services

- `docker compose config`: valid and resolved correctly.
- `docker compose up -d`: services started successfully.
- Active containers (`docker compose -p pharmaflow ps`):
  - `postgres`: up and healthy
  - `backend`: up
  - `frontend`: up

### Backend health endpoint

- `GET http://localhost:8000/api/v1/health` returned:
  - `{"status":"ok","service":"pharmaFlow API","version":"0.1.0"}`

### Frontend `/import-export`

- HTTP status on `http://localhost:5173/import-export`: `200`.
- Note: this confirms frontend serving; it does not guarantee all API-backed widgets are healthy.

### Alembic current/head status

- `alembic heads` (inside backend container): `20260508_0002 (head)`.
- `alembic current`: no current revision shown.
- Direct DB table listing (`\dt` inside postgres): `Did not find any relations.`
- Interpretation: migrations are present in repo but were not applied to the running DB instance.

### PostgreSQL health

- PostgreSQL container reported healthy.

### Backend tests

- Local host run (`python -m pytest -q`) failed before test execution due dependency/runtime mismatch (`python-multipart` missing in active local Python environment).
- Container run (`python -m pytest -q`) failed because `pytest` is not installed in backend image.

### Frontend checks

- `pnpm typecheck`: passed.
- `pnpm build`: passed.
- `pnpm lint`: failed due missing flat ESLint config (`eslint.config.js` not found for ESLint v10).

## 10. Known Issues and Limitations

- ESLint flat config missing (`eslint.config.js`), so lint currently fails.
- Authentication UI is not implemented.
- Backend auth exists only as base scaffolding; import/export endpoints are effectively open.
- ML pipeline integration is not implemented in backend workflows.
- `ml/src/*` scripts are placeholders (no training logic yet).
- Dashboard Home is still template-driven (not connected to real backend pharmacy metrics).
- Medications page is still template-driven and not connected to `article_items` API.
- Alerts/Replenishment page routes are linked in sidebar but not implemented as actual page files.
- No ZIP/multi-batch export package flow currently.
- Performance limits for very large historical imports are not yet benchmarked/documented.
- Critical runtime dependency: if migrations are not applied, import/export and summary endpoints return `500`.

## 11. Important Design Decisions

- Medicines and medical devices are kept together in `article_items` for now.
- `raw_data` is the immutable traceability layer.
- `import_batches` tracks every uploaded file as a separate batch.
- `audit_logs` stores business/audit events (including import analysis metadata).
- `daily_consumptions` stores normalized aggregated consumption output.
- Original uploaded files are not required to be retained permanently for system traceability; imported content is preserved in DB tables.
- New imports create new batches instead of overwriting old imports.
- Preprocessing should always read from raw history and write cleaned outputs without destroying raw records.

## 12. Recommended Next Phases

1. Phase 4 QA/fix hardening:
   - Apply migrations in runtime environments and validate end-to-end import/export behavior.
   - Resolve frontend lint config and route consistency gaps.
2. Phase 5: preprocessing pipeline design + implementation from `raw_data` to robust normalized outputs.
3. Phase 6: connect Medications page to real `article_items` backend APIs.
4. Phase 7: connect dashboard widgets to real backend metrics.
5. Phase 8: implement stock/lot/price/inventory snapshot domain entities and workflows.
6. Phase 9: add alert and replenishment business rules.
7. Phase 10: implement ML forecasting, shortage risk, and expiry risk modules with traceable model outputs.

## 13. What to Upload to a New ChatGPT Conversation

Checklist:

1. `AGENTS.md`
2. `PROJECT_CONTEXT.md`
3. `README.md`
4. `docs/CHATGPT_HANDOFF.md`
5. Current repository tree (if separate)
6. Latest Codex audit/summary message (optional but useful)
7. Any current preprocessing code you want reviewed

## 14. Starter Message for New ChatGPT Chat

Copy/paste this:

```txt
I am continuing my pharmaFlow project. Please read AGENTS.md, PROJECT_CONTEXT.md, README.md, and CHATGPT_HANDOFF.md first. Then help me continue from the current state. I want simple, clear, beginner-friendly explanations and strong Codex prompts. Do not assume missing implementation details; ask or audit first when needed.
```

## Update - May 12, 2026

### 1) Root cause fixed: "Save Article" not creating records

- Root cause was a frontend runtime type mismatch in article form fields (`family_code`, `stock`, dates).
- Some UI values can arrive as non-string at runtime, while submit logic used direct `.trim()` calls.
- This could break submit before API call.

Implemented fixes:
- Defensive value coercion/normalization added in article form validation and submit flow.
- Date normalization now accepts both `dd/mm/yyyy` and `yyyy-mm-dd`.
- Create/Edit payload builders now safely coerce values before building API payload.
- Result: successful create/update shows success toast and redirects to `/articles`.

### 2) Stock rule hardening across app

Business rule requested: stock must always be strictly positive integer.

Implemented:
- Article API schema validation enforces positive integer stock.
- Article import normalization now accepts stock only when it is a positive integer.
- Invalid stock values (decimal/zero/negative) are ignored in normalized `article_items.stock` while raw values remain preserved in `raw_data`.

### 3) Articles table and UX

- Added backend-driven sorting (asc/desc) for key article columns:
  - `HIS Id`, `Name`, `Batch`, `Stock`, `Pareto`, `ATC`, `Cold Chain`
- Added sortable headers with directional icons.
- Pareto display updated to badge-style A/B/C.
- Label normalized from `HIS ID` to `HIS Id` (form/list/detail).

### 4) Routing/rooting audit and fixes

- Sidebar route targets aligned to canonical section index paths:
  - `Alerts` -> `/alerts/`
  - `Replenishment` -> `/replenishment/`
- Audited all `router.push`, `router.replace`, and navigation `to:` links for consistency.

### 5) Import validation and legacy analysis fixes

- Restored `/api/v1/imports/articles/validate` support for:
  - `.csv`, `.xlsx`, `.xls`, `.xlsm`, `.xltx`, `.xltm`
- Fixed article-analysis endpoint behavior for legacy consumption audit logs:
  - legacy `IMPORT_FILE` metadata no longer leaks consumption columns into article-analysis response contract.

### 6) Verification

- Backend: `python -m pytest` -> **49 passed**
- Frontend: `pnpm typecheck` -> passed
- Frontend: `pnpm build` -> passed
