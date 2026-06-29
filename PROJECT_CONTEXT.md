# pharmaFlow Project Context

## Project Name

`pharmaFlow`

## One-Sentence Description

`pharmaFlow` is a hospital central-pharmacy decision-support platform for importing pharmacy exports, structuring inventory and consumption data, forecasting demand, evaluating shortage risk, estimating expiry risk, and supporting replenishment decisions for drugs and medical devices.

## Project Type

This project is both:

- A professional hospital pharmacy management prototype.
- A data science internship project focused on hospital pharmaceutical supply-chain optimization.

## Current Implementation Status

The repository is in active MVP development. The current codebase is no longer only a scaffold or proposal. It now includes:

- A FastAPI backend with SQLAlchemy models, repositories, services, schemas, and tests.
- PostgreSQL migrations managed by Alembic.
- JWT-based authentication with protected business routes.
- User profile, password, avatar, and administrator user-management workflows.
- Excel `.xlsx` import for article database files and consumption-history files.
- Cleaning, normalization, aggregation, insertion, and audit logging for imports.
- Article management with list, create, detail, edit, activation, cold-chain flag, commercial lines, stock value, ABC display, ATC matching, and demand profile support.
- Weekly demand forecasting for eligible family `900` articles.
- Stored forecast cache in `previsions`.
- Shortage and expiry risk evaluation using forecast cache/generation, stock thresholds, FEFO simulation, and traditional consumption indicators.
- Dashboard overview API and frontend page connected to real backend metrics.
- Alerts page connected to risk evaluation.
- Settings pages for profile, security, notifications, users, and global configuration.
- Placeholder replenishment pages for safety stock and reorder point review.

## Product Vision

The vision of `pharmaFlow` is to help central pharmacy teams move from reactive stock management to proactive, data-driven decisions.

The platform should help pharmacy managers answer questions such as:

- Which articles are at risk of shortage?
- Which commercial lines or lots may expire before use?
- What demand should we expect in the next weeks or months?
- Which articles require urgent replenishment review?
- Which products represent high stock value or high wastage risk?
- How can hospital information system exports be transformed into useful pharmacy intelligence?

## Main Users and Roles

Primary users:

- Head pharmacy manager.
- Pharmacy manager assistants.
- Central pharmacy staff.

Implemented application roles:

- `admin`: administrator access, including user management and configuration updates.
- `chef_service`: complete business access.
- `assistant`: partial business access.

Possible future users:

- Ward pharmacy users.
- Inventory officers.
- Hospital administration.
- Supply-chain decision-makers.

## Business Scope

The hospital information system may export information from many services and depots. The application scope remains centered on the central pharmacy because it is the main reception and distribution hub for drugs and medical devices.

The platform must support both:

- Medicines.
- Medical devices and other pharmacy-managed products.

The current data model keeps medicines and devices in the same article/commercial structure. Family codes and article normalization rules are used to classify and process different types of products.

## Business Problems

Hospital pharmacy inventory management can face:

- Drug and medical-device shortages.
- Expiry and overstock.
- Complex stock across depots and commercial lines.
- Limited visibility on consumption trends.
- Difficult manual transformation of HIS exports into usable data.
- Limited predictive support for demand, shortage, and expiry risks.
- Need for reorder point, safety stock, and replenishment support.
- Need for dashboards and alerts that pharmacy managers can understand quickly.

## Business Objectives

The platform should support:

- Better visibility of inventory status.
- Better understanding of consumption patterns.
- Demand forecasting over useful pharmacy horizons.
- Early shortage-risk detection.
- Early expiry-risk detection.
- Stock value and price-based analysis when price data is available.
- Better replenishment decisions.
- Traceable import processing from HIS Excel exports.
- Clean dashboards and reports for pharmacy management.

## Data Source

The expected data source is:

```txt
Excel exports from the hospital information system.
```

The known historical data period is approximately:

```txt
February 2021 to April 2026
```

The implemented import endpoints currently accept `.xlsx` files only.

## Current Import Classes

### Article Database Import

The article import represents the current stock and commercial article database.

Required columns:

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

Current behavior:

- Validates required columns.
- Rejects unsupported file formats.
- Cleans depots, family codes, stock, price, and expiry dates.
- Keeps only authorized depot and family codes.
- Requires positive stock and positive price for normalized article import.
- Removes duplicate `idarticulo` values by keeping the last valid occurrence.
- Normalizes commercial article labels and DCI values.
- Builds a normalized article identity from DCI, nomenclature, and family code.
- Upserts normalized `articles`.
- Upserts commercial lines into `commercials`.
- Writes an import audit summary into `audit_logs`.

### Consumption Import

The consumption import represents historical consumption or dispensing movements.

Required columns:

```txt
Famille Code
Date Consommation
Article
Qte
```

Current behavior:

- Validates required columns.
- Cleans family code, date, article label, and quantity.
- Ignores negative quantities instead of subtracting them.
- Converts valid dates to Python dates.
- Normalizes article labels using the same article-normalization rules.
- Aggregates duplicate consumption rows by family code, article, and date.
- Upserts daily consumption rows into `consommations`.
- Adds article-matching diagnostics against the current article reference.
- Writes an import audit summary into `audit_logs`.

## Current Data Pipeline

The implemented import pipeline follows this flow:

```txt
.xlsx HIS export
    -> validation
    -> cleaning
    -> article/consumption processing
    -> aggregation when needed
    -> database insertion or update
    -> audit log summary
    -> dashboard, article, forecast, and risk workflows
```

Important current limitation:

- The redesigned schema does not currently include dedicated `raw_data` or `import_batches` tables.
- Raw-row preservation remains an important domain principle, but the current implementation stores normalized operational tables and an import summary in `audit_logs`.
- If stronger traceability is required, future work should add immutable raw import storage without overwriting the current normalized workflow.

## Implemented Database Tables

Current SQLAlchemy models and Alembic migrations define these main tables:

### `users`

Application users.

Important fields:

```txt
id_user
username
role
email
hashed_password
derniere_connexion
display_name
avatar_path
```

### `audit_logs`

Audit trail for user and import actions.

Important fields:

```txt
id_audit
id_user
action
date_action
```

### `depots`

Reference table for pharmacy depots and storage locations.

Important fields:

```txt
code_depot
depot
```

### `therapies`

ATC level-2 therapeutic class reference table.

Important fields:

```txt
niveau_2
classe
```

### `atc_codes`

ATC reference table used to enrich articles from DCI values.

Important fields:

```txt
id_atc
atc
dci
niveau_2
```

### `articles`

Normalized pharmacy article identity.

Important fields:

```txt
id_article
dci
nomenclature
famille_code
image_path
chaine_froid
active
```

`image_path` stores only an optional local filesystem path entered by the user. The image file itself is not stored in the database.

### `commercials`

Commercial/HIS article state, including stock, price, depot, lot, and expiry.

Important fields:

```txt
idarticulo
articulo
stock
prix
lot
date_peremption
code_depot
id_article
```

### `consommations`

Daily consumption time series.

Important fields:

```txt
id_consommation
famille_code
article
qte
date_consommation
```

### `previsions`

Stored weekly forecast rows for one article and one source-history signature.

Important fields:

```txt
id_prevision
id_article
week_start
week_end
qte_prevue
model_name
classe
history_until_week_end
source_consumption_count
source_consumption_total_qte
stock_securite
point_cmd
created_at
```

### `application_settings`

Global non-secret configuration used by the app.

Important settings:

```txt
forecastable_family_code
forecastable_family_label
expiry_critical_percentage
near_expiry_horizon_days
default_forecast_horizon_weeks
dashboard_priority_limit
notification_priority_limit
```

## Domain Concepts Still Planned or Evolving

The previous project proposal mentioned tables such as:

```txt
raw_data
import_batches
item_lots
item_prices
stock_movements
inventory_snapshots
reorder_parameters
demand_forecasts
shortage_risk_predictions
expiry_risk_predictions
```

These concepts remain useful for the long-term product vision, but they are not the current implemented schema. Future schema changes should align them with the redesigned `articles`, `commercials`, `consommations`, and `previsions` model.

## Current Backend API Areas

Base prefix:

```txt
/api/v1
```

Implemented API areas:

- `GET /health`
- `/auth` for login, current user, profile, avatar, logout, and password changes.
- `/users` for administrator user management.
- `/settings/configuration` for global configuration.
- `/imports/articles` and `/imports/consommations` for `.xlsx` imports.
- `/imports/articles/validate` and `/imports/consommations/validate` for validation-only checks.
- `/articles` for list, create, detail, edit, commercial lines, and article forecast.
- `/risks/evaluate` for paginated shortage and expiry risk evaluation.
- `/dashboard/overview` for dashboard metrics.
- `/data-availability` for frontend navigation gating.

Public routes:

- Health check.
- Login.

Protected business routes require a bearer token. Administrator-only endpoints include user management and configuration updates.

## Current Frontend Modules

Current Vue application modules include:

- Login.
- Main dashboard connected to `/dashboard/overview`.
- Article list, creation, detail, edit, cold-chain toggle, active/inactive filtering, sorting, and forecast actions.
- Import page for articles and consumptions.
- Alerts page connected to `/risks/evaluate`.
- Settings pages for profile, security, notifications, users, and configuration.
- Replenishment placeholder pages for safety stock and reorder point.

Legacy/template pages may still exist in the repository, such as inbox, customers, and old medication routes. They should not be treated as the product source of truth unless they are explicitly refactored into pharmaFlow modules.

## Forecasting Logic

Current forecasting is article-level and weekly.

Implemented rules:

- Forecasting is currently available for family code `900`.
- At least five positive consumption weeks are required to generate a forecast.
- Demand profile is based on ADI and CV2 and can be classified as `smooth`, `erratic`, `intermittent`, or `lumpy`.
- The default forecast horizon is 52 weeks.
- An `expiry_date` horizon mode can extend forecasts through the latest commercial expiry date, with at least one year from the latest source consumption date.
- Forecast rows are cached in `previsions` using the article, model name, source history end date, source row count, source quantity total, and week start.
- The current model name is `holt_winters_ensemble_v1`.

Forecast outputs include:

- Weekly predicted quantity.
- Demand class.
- Safety stock.
- Reorder point.
- Forecast source metadata.
- Cache status.

## Shortage Risk Logic

Current shortage risk evaluation uses:

- Current total stock.
- Stored or generated forecast rows.
- Safety stock.
- Reorder point.
- Expected stock coverage in days.
- Forecasted stockout date when applicable.

Risk levels:

```txt
high
medium
low
```

General rules:

- Stock at or below safety stock is high risk.
- Coverage below 30 days is high risk.
- Stock at or below reorder point is medium risk.
- Coverage below 90 days is medium risk.
- Better coverage is low risk.

## Expiry Risk Logic

Current expiry risk uses commercial lines, lot/expiry information, and FEFO-style simulation.

The logic considers:

- Commercial line stock.
- Expiry date.
- Forecasted demand.
- Remaining quantity at expiry.
- Missing expiry dates.
- Expiry beyond the forecast horizon.
- Historical fallback when forecast coverage is not enough.

Outputs include:

- Worst expiry score and percent by article.
- Line-level remaining quantity at expiry.
- Line-level shortage/rupture context.
- Calculation status such as `forecast`, `historical_fallback`, `beyond_forecast_horizon`, or `missing_expiry`.

## Dashboard Goals

The implemented dashboard overview should provide:

- Inventory counts.
- Family `900` article count.
- Commercial-line count.
- Total stock and stock value.
- Total and last-12-month consumption.
- Forecast cache coverage.
- Risk coverage.
- Shortage and expiry risk counts.
- Expiry horizon buckets.
- Monthly consumption chart data.
- Top stock-value articles.
- Stock by depot.
- Priority shortage and expiry items.

Dashboard services must stay read-only. They should not trigger forecast generation.

## Replenishment Logic

The product goal is to support:

- Safety stock review.
- Reorder point review.
- Expected days until stockout.
- Replenishment priority list.
- Stock value and cost impact.

Current implementation:

- Forecast generation calculates `stock_securite` and `point_cmd`.
- Risk evaluation uses these values for shortage prioritization.
- Dedicated replenishment pages exist as placeholders and still need full backend integration.

Basic concept:

```txt
reorder_point = expected_demand_during_lead_time + safety_stock
```

The formula can evolve as lead-time, supplier, order, and service-level data improve.

## Security and Privacy Principles

The project must never expose:

- Real secrets.
- Real `.env` files.
- Sensitive hospital data.
- Patient-level data.
- Staff or supplier private data.
- Institution-specific details unless explicitly approved.

Use anonymized or synthetic data in tests, demos, screenshots, and documentation.

## Current Known Limitations

- Import supports `.xlsx` only.
- Dedicated immutable raw-row storage is not implemented in the redesigned schema.
- Export/report generation is not implemented as active API behavior in the current router.
- Replenishment pages are placeholders.
- Some frontend labels and messages still use French while documentation is written in English.
- Some legacy template pages still exist and should be refactored or removed later.
- Advanced ML training scripts in `ml/src/` are still mostly workspace placeholders compared with the backend forecasting engine.
- The current forecasting scope is family `900` articles with sufficient positive weekly history.
- Application settings are stored and editable, but some settings are not yet fully wired into every calculation path.

## Recommended Next Priorities

1. Add immutable raw import storage or a clear import-batch model if full traceability is required.
2. Complete export/reporting workflows.
3. Connect replenishment pages to backend calculations.
4. Apply application settings consistently across forecasting, dashboard, notification, and risk logic.
5. Continue replacing legacy template UI with pharmaFlow-specific screens.
6. Expand tests when adding schema changes, import behavior, or calculation logic.
7. Keep documentation aligned with the implemented schema and API, not only the long-term proposal.

## Documentation Rule

Documentation should be written in simple, clear, professional English. Domain names from source files, database fields, or imported columns may keep their existing French or HIS naming when that is the actual source of truth.
