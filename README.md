# Millworks | Manufacturing sales and margin intelligence

A sales manager sees a widening gap between revenue and plan. Which territories account for the shortfall? Did higher discounts coincide with weaker margins? Millworks connects monthly plan comparisons to individual synthetic orders and lets an analyst test alternative pricing assumptions.

## Run locally

Use Python 3.11 or 3.12. From the repository root on macOS or Linux run

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python etl.py
python -m streamlit run app.py
```

Open the local address printed by Streamlit. No credentials or external model required. The generator recreates the fictional source files. Use a dedicated project directory. Generated datasets stay out of Git. See [data contracts and seeded events](DATA.md).

## What to try

1. Open pipeline health. The reference run starts with 13,832 raw lines. Eight rejected rows retain their original file and row number. Excluding 143 cancellations leaves 13,681 eligible lines.
2. Check 2025 on the overview. Posted sales total $10,680,045.42 and gross margin totals $3,341,643.62. Cards round to dollars. Compare a region with plan. Filtering to a segment or channel hides plan because no allocation exists at those levels.
3. Select Pumps and July to September 2025. The July discount rate reached 25.83% against a six-month median of 7.86%. Margin rate fell to 14.41%. Inspect customer and SKU mix and drill into the orders before drawing conclusions.
4. Ask the analyst for the largest territory gap. Inspect the signed evidence and prior window. Five approved pandas queries run locally on Gold. No prompts or data leave the process. The draft download requires reviewer confirmation.
5. Clear filters. Add two discount points on the scenario page. List price scales gross sales, volume and account growth compound, and the discount rate stays within 0–100%. Product mix and cost per unit stay fixed. This is illustrative arithmetic.

## Architecture and deployment

Synthetic CSVs → Bronze snapshots with lineage → validated Silver and quarantine → posted Gold facts, dimensions and monthly summaries → Streamlit and approved queries.

The [Fabric guide](fabric/README.md) explains how to recreate the Data Factory pipeline, import the notebook, publish Delta tables, run SQL checks and build the Power BI model and report with the supplied DAX. The local dashboard reads CSV snapshots. Cloud execution, native report authoring and tenant reconciliation remain separate steps. No PBIX or deployed service is included.

## Validation

```bash
python -m pytest -q
python smoke_app.py
```

Tests cover generated data, replay, quarantine, plan reconciliation, holdout isolation, anomaly thresholds, scenario math and query evidence. The Streamlit smoke test exercises six pages and the analyst choices after ETL.

Flags compare family metrics to the preceding six continuous months. The threshold is three scaled median absolute deviations with a minimum of four percentage points for rates or 30% of median revenue. High severity exceeds twice the threshold. Changes in mix or seasonality can trigger alerts.

Forecasts repeat the corresponding months from the prior year. At least 15 months are required. The last three months are reserved for comparison against the final training month held constant. Missing interior months count as zero. Sparse slices end at their last active month. WAPE divides summed absolute errors by summed absolute actuals. MAE is in USD.

| Oct–Dec 2025 holdout | Seasonal WAPE | Last month WAPE |
|---|---:|---:|
| Net sales | 7.11% | 9.85% |
| Gross margin | 8.44% | 7.98% |

The seasonal estimate performed better for sales. The simpler baseline performed better for margin. The short synthetic holdout cannot establish performance on real manufacturing data.
