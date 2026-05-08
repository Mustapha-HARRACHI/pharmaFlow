# PROJECT_CONTEXT.md

## Project Name

`pharmaFlow`

## One-Sentence Description

`pharmaFlow` is an AI-powered hospital pharmacy decision-support platform for analyzing inventory data, forecasting demand, predicting shortage risk, detecting expiry risk, and supporting optimized replenishment for drugs and medical devices.

## Project Type

This project is both:

- A professional hospital management platform prototype.
- A data science internship project focused on hospital pharmaceutical supply chain optimization.

## Vision

The vision of `pharmaFlow` is to help hospital pharmacy teams move from reactive inventory management to proactive, data-driven decision-making.

The platform should help the pharmacy team answer questions such as:

- Which items are at risk of shortage?
- Which lots may expire before being consumed?
- How much demand should we expect in the next days or months?
- Which items require replenishment?
- Which products generate high stock value or high wastage risk?
- How can raw HIS exports be transformed into useful pharmacy intelligence?

## Main Users

Primary users:

- Head of pharmacy manager.
- Pharmacy manager assistants.
- Central pharmacy staff.

Possible future users:

- Ward pharmacy users.
- Inventory officers.
- Hospital administration.
- Decision-makers responsible for supply chain performance.

## Business Scope

The hospital information system may export data related to many hospital departments and services. However, the application scope is centered on the central pharmacy because it is the key reception and distribution hub for drugs and medical devices in the hospital supply chain.

The application is not limited to medicines only. It must also support medical devices.

## Business Problems

Hospital pharmacy inventory management can face several operational problems:

1. Drug and medical device shortages.
2. Expiry and overstock.
3. Complex inventory across multiple hospital locations and services.
4. Limited visibility on consumption trends.
5. Difficulty transforming raw HIS exports into decision-ready data.
6. Lack of predictive tools for demand, shortage, and expiry risk.
7. Need for better reorder point, safety stock, and replenishment support.
8. Need for dashboards and alerts understandable by pharmacy managers.

## Business Objectives

The platform should support:

- Better visibility of inventory status.
- Better understanding of consumption patterns.
- Demand forecasting over multiple horizons.
- Early detection of shortage risks.
- Early detection of expiry risks.
- Cost and stock value analysis when price data is available.
- Better replenishment decisions.
- Traceable data import from HIS Excel exports.
- Clean dashboards and reports for pharmacy management.

## Data Source

The current expected data source is:

```txt
Excel exports from the hospital information system.
```

The current historical period is approximately:

```txt
February 2021 to April 2026
```

The system must keep both:

```txt
Raw imported data
Cleaned / structured data
```

Raw data preservation is important for traceability, auditability, and debugging.

## Current Raw Data Examples

### Medication / Inventory Extract

Example columns:

```txt
Depot
code DCI
dci
idarticulo
familia
grupo
subgrupo
Article
Lot
Date permp
Date 1er entree
Point Cmd
stockminimo
stockmaximo
Stock
```

Example meaning:

- `Depot`: storage depot/location identifier.
- `code DCI`: DCI code.
- `dci`: international nonproprietary name or missing value such as "Pas de Dci".
- `idarticulo`: HIS article/item identifier.
- `familia`: family code.
- `grupo`: group code.
- `subgrupo`: subgroup code.
- `Article`: item label/name.
- `Lot`: lot/batch number.
- `Date permp`: expiry date when available.
- `Date 1er entree`: first entry date.
- `Point Cmd`: reorder point from the source system.
- `stockminimo`: minimum stock.
- `stockmaximo`: maximum stock.
- `Stock`: current stock quantity.

### Consumption Extract

Example columns:

```txt
code dci
dci
numero
fecha
idarticulo
familia
grupo
subgrupo
article
qte
Service
```

Example meaning:

- `code dci`: DCI code.
- `dci`: DCI name.
- `numero`: transaction or document number.
- `fecha`: transaction date and time.
- `idarticulo`: HIS article/item identifier.
- `familia`: family code.
- `grupo`: group code.
- `subgrupo`: subgroup code.
- `article`: item label/name.
- `qte`: delivered or consumed quantity.
- `Service`: receiving hospital service/department, when available.

## Missing / Future Data Columns

The current data may need additional fields for more advanced analytics:

- Service receiving the consumption/distribution.
- Lot number used in each consumption movement.
- Unit price or purchase price.
- Supplier information.
- Lead time.
- Orders and deliveries.
- Backorders.
- Returns.
- Wastage / expired quantities.

These fields are important for:

- Expiry risk prediction.
- Cost of stock calculation.
- Reorder point optimization.
- Shortage risk analysis.
- Better traceability.

## Data Management Principles

The data pipeline should follow this logic:

```txt
Excel HIS export
    ↓
import_batches
    ↓
raw_data
    ↓
cleaning and normalization
    ↓
article_items, services, lots, prices, movements
    ↓
daily_consumptions and inventory snapshots
    ↓
forecasting, risk prediction, replenishment logic
    ↓
dashboards, alerts, reports
```

Important rules:

- Never delete raw imported rows.
- Every raw row must be linked to an import batch.
- Cleaning must be reproducible.
- Normalized tables must be generated from raw data using clear transformation logic.
- Store both item-level and lot-level information when possible.
- Keep drugs and medical devices in the same item model unless a strong reason appears to split them.

## Proposed Database Tables

The following schema is a first proposal and may evolve.

### `import_batches`

Purpose: track each imported file.

Columns:

```txt
id
file_name
imported_at
rows_count
```

### `raw_data`

Purpose: preserve raw consumption/import rows exactly as imported from HIS exports.

Columns:

```txt
id
import_batch_id
code_dci
dci
numero
fecha
idarticulo
familia
grupo
subgrupo
article
qte
service
created_at
```

### `article_items`

Purpose: normalized item master table for drugs and medical devices.

Columns:

```txt
id
his_article_id
name
dci_code
dci_name
family_code
group_code
subgroup_code
created_at
updated_at
```

### `services`

Purpose: hospital service/department receiving items.

Columns:

```txt
id
name
```

### `item_lots`

Purpose: manage lot/batch-level stock and expiry tracking.

Columns:

```txt
id
item_id
lot_number
manufacture_date
received_date
expiry_date
initial_quantity
current_quantity
created_at
updated_at
```

### `item_prices`

Purpose: store item or lot price for stock value and cost analysis.

Columns:

```txt
id
item_id
lot_id
unit_price
```

### `stock_movements`

Purpose: track stock movements such as reception, distribution, adjustment, or consumption.

Columns:

```txt
id
item_id
service_id
lot_id
quantity
total_cost
created_at
```

### `daily_consumptions`

Purpose: aggregated daily consumption by item and service.

Columns:

```txt
id
consumption_date
item_id
service_id
total_quantity
total_cost
created_at
updated_at
```

### `inventory_snapshots`

Purpose: store stock state at a given date.

Columns:

```txt
id
snapshot_date
item_id
lot_id
unit_price
stock_value
created_at
```

### `reorder_parameters`

Purpose: store inventory decision parameters.

Columns:

```txt
id
item_id
lead_time_days
safety_stock
reorder_point
min_stock
max_stock
service_level
updated_at
```

### `demand_forecasts`

Purpose: store demand forecasting outputs.

Columns:

```txt
id
item_id
forecast_date
target_date
horizon_days
predicted_quantity
lower_bound
upper_bound
model_name
created_at
```

### `shortage_risk_predictions`

Purpose: store item-level shortage risk predictions.

Columns:

```txt
id
item_id
prediction_date
current_stock
forecasted_demand
expected_days_until_stockout
risk_probability
risk_level
model_name
created_at
```

### `expiry_risk_predictions`

Purpose: store lot-level expiry risk predictions and recommended actions.

Columns:

```txt
id
item_id
lot_id
prediction_date
expiry_date
current_lot_quantity
expected_consumption_before_expiry
probability_expire_before_use
risk_level
recommended_action
model_name
created_at
```

## Functional Modules

The application can be developed phase by phase.

Recommended modules:

```txt
Dashboard
Medications / Items
Import / Export
Stock Movements
Inventory Snapshots
Consumption Analysis
Demand Forecasting
Shortage Risk
Expiry Risk
Replenishment
Alerts and Notifications
Settings
Authentication and Users
```

## Dashboard Goals

The dashboard should provide a clear overview of:

- Total number of items.
- Current stock value when price data is available.
- Top consumed items.
- Items with low stock.
- Items at high shortage risk.
- Lots at high expiry risk.
- Consumption trends.
- Forecasted demand.
- Recent imports.
- Alerts by severity.
- Replenishment priorities.

## Import / Export Goals

The import/export module should allow the user to:

- Upload Excel files exported from HIS.
- Preview imported rows.
- Validate columns.
- Store import batch metadata.
- Store raw data.
- Run preprocessing.
- Export cleaned data.
- Export reports.

## AI / ML Modules

### 1. Demand Forecasting

Goal: predict future demand for each item.

Possible horizons:

```txt
7 days
15 days
1 month
3 months
6 months
1 year
```

Possible target:

```txt
daily or aggregated consumed quantity
```

Possible models:

```txt
Moving average
Exponential smoothing
ARIMA / SARIMA
Prophet
Random Forest
XGBoost
LSTM
TCN
Chronos or other time-series foundation models
```

Evaluation metrics:

```txt
MAE
RMSE
MAPE / sMAPE
WAPE
Bias
```

### 2. Shortage Risk Prediction

Goal: classify or estimate the probability that an item will face stockout risk.

Possible outputs:

```txt
low
medium
high
```

Possible features:

- Current stock.
- Forecasted demand.
- Recent consumption.
- Lead time.
- Reorder point.
- Safety stock.
- Historical shortage indicators.
- Criticality.
- Item family/group.
- Seasonality.
- Supplier/order data when available.

Possible metrics:

```txt
Accuracy
Precision
Recall
F1-score
ROC-AUC
Confusion matrix
```

Recall is especially important for high-risk shortages.

### 3. Expiry Risk Prediction

Goal: estimate whether an item lot may expire before being used.

Important inputs:

- Lot number.
- Expiry date.
- Current lot quantity.
- Expected consumption before expiry.
- Average daily consumption.
- Service-level consumption if available.
- Substitution or redistribution options.
- Unit price for cost impact.

Possible outputs:

```txt
probability_expire_before_use
risk_level
recommended_action
```

Example recommended actions:

- Internal redistribution.
- External redistribution if allowed.
- Prioritize consumption of near-expiry lots.
- Review reorder quantity.
- Consider therapeutic or dosage-unit alternatives if medically and legally appropriate.
- Flag for manager review.

## Replenishment Logic

The platform should support:

- Safety stock calculation.
- Dynamic reorder point.
- Minimum and maximum stock monitoring.
- Expected days until stockout.
- Replenishment priority list.
- Stock value and cost impact.

Basic concepts:

```txt
reorder_point = expected_demand_during_lead_time + safety_stock
```

The formula can evolve depending on data quality and availability.

## User Roles

Possible roles:

```txt
admin
pharmacy_manager
pharmacy_assistant
viewer
```

Early MVP can start with a simple multi-user authentication system and role-based access control.

## UI Language

All application UI text and documentation should be in English unless a specific page requires another language.

## Design Direction

The UI should be:

- Clean.
- Professional.
- Healthcare-oriented.
- Light mode by default.
- Dashboard-focused.
- Easy for pharmacy managers to understand.
- Not overloaded with unnecessary technical ML details.

## MVP Recommendation

### Phase 1 — Foundation

- Finalize repository structure.
- Set up Docker Compose.
- Set up PostgreSQL.
- Set up FastAPI backend.
- Set up SQLAlchemy models and Alembic.
- Connect frontend and backend.
- Create authentication basics.

### Phase 2 — Data Import and Normalization

- Build import batch logic.
- Upload Excel file.
- Store raw data.
- Normalize article items and services.
- Create daily consumption aggregates.
- Display import history.

### Phase 3 — Dashboard and CRUD

- Medications/items page.
- Services page.
- Stock overview.
- Consumption dashboard.
- Basic filtering and search.

### Phase 4 — Analytics and ML

- Demand forecasting baseline.
- Shortage risk rules and first ML model.
- Expiry risk rule-based model.
- Replenishment calculations.

### Phase 5 — Alerts and Reporting

- Shortage alerts.
- Expiry alerts.
- Export reports.
- Improve dashboard visualization.
- Add model evaluation tracking.

## Important Assumptions

- The project should not expose sensitive hospital or institution-specific information in public documentation.
- Raw data may be messy and inconsistent.
- Some columns needed for advanced expiry/cost prediction may be added later.
- The database schema is a starting proposal and can evolve.
- The first version should prioritize a working, clear, stable MVP over complex advanced ML.
