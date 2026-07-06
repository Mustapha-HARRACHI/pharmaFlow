# PharmaFlow Frontend

Vue 3 dashboard frontend for the PharmaFlow hospital pharmacy application.

The app uses Vite, TypeScript, Vue Router, Nuxt UI, Tailwind CSS, and pnpm. It
talks to the backend API through `VITE_API_BASE_URL`.

## Setup

Install dependencies:

```bash
pnpm install
```

Start the development server:

```bash
pnpm dev
```

The dev server runs on:

```text
http://localhost:5173
```

Configure the backend base URL with:

```bash
VITE_API_BASE_URL=http://localhost:8000
```

## Quality Checks

Run the usual frontend checks:

```bash
pnpm lint
pnpm typecheck
pnpm build
```

## Dashboard

The Dashboard page loads data from:

```text
GET /api/v1/dashboard/overview
```

The main KPI `Valeur de consommation` is historical and fixed. It is calculated
by the backend on all available historical consumption data and does not change
when the user changes the start/end dates in the consumption chart.

The consumption chart keeps its own selected date range. Its displayed total can
change with that range.

Coverage-dependent sections are hidden when forecast/risk coverage is not
complete:

- `Echeances de peremption`;
- `Repartition des ruptures`;
- `Repartition des peremptions`.

The other dashboard sections remain visible, including main KPI, consumption
chart, family distribution, depot distribution, top stock value, and top
consumption value.

## Dashboard Export

The Dashboard `Exporter` button downloads:

```text
GET /api/v1/exports/database-xlsx
```

The backend returns one `.xlsx` workbook named with this pattern:

```text
pharmaflow_export_<YYYYMMDD_HHMM>.xlsx
```

The frontend downloads the blob directly and displays a clear toast error if the
request fails.

Export access is limited to:

- Administrateur SI;
- Pharmacien hospitalier.

The button is hidden for users without global export permission.

## Excel Templates

The public model template used by the export workflow is stored at:

```text
public/templates/model_besoins_forcasting.xlsx
```

This file must stay in the repository. The root `.gitignore` keeps regular data
Excel files ignored, but explicitly allows Excel files in this templates folder.

The current model sheet uses the `Risk Shortage` column and does not use the old
`Forecasting Models` column.

## Build

Create a production build:

```bash
pnpm build
```

Preview the production build locally:

```bash
pnpm preview
```
