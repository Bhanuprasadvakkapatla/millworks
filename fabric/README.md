# Deploy the Millworks demo

These are source assets and a manual build sheet. Validate in a Fabric workspace with active capacity, permission to create Lakehouses, pipelines and Spark notebooks, plus Power BI authoring and publishing rights. Check tenant licensing and billing first. Use fictional input only.

## OneLake and Data Factory

1. Run python etl.py locally. Create SalesMarginLakehouse in the workspace using the default dbo schema. Upload the seven generated CSVs from source to Files/inbox/demo. Upload reviewed etl.py and analytics.py into Files/code with write access limited to maintainers.
2. Import nb_sales_margin_transform.ipynb, attach SalesMarginLakehouse as the default and set the first cell as parameter cell. Select a PySpark runtime with the Python dependencies of etl and analytics installed. The notebook snapshots input before running the shared pandas rules on the driver. Spark casts, promotes to Delta, builds shared dimensions and verifies published counts and amounts. This driver approach fits demo volumes. Use distributed validation before scaling.
3. Create pl_sales_margin_ingest. Add string pipeline parameter batch with default demo. Use unique alphanumeric batch names for distinct inputs. Add Copy data with the Lakehouse Files connection at both ends. Binary copy nonrecursive wildcard *.csv from directory expression `@concat('inbox/',pipeline().parameters.batch)` to `@concat('landing/',pipeline().parameters.batch)`. Preserve names and verify the seven CSVs land directly in this folder.
4. On Copy success run the notebook with string parameters batch = `@pipeline().parameters.batch` and pipeline_id = `@pipeline().RunId`. Configure two retries 60 seconds apart on both activities. Attach a Fail activity to each failure path with the pipeline run ID and distinct CopyFailed or TransformFailed code. Monitor by run ID. Schedule serial execution after source arrival.
5. Rejected lines up to 1% trigger inspection. Empty Gold, higher reject rates and failed reconciliations block successful completion. For failed attempts inspect Monitor and Files/snapshots. Delta Bronze and qa_runs append on successful reruns, so use ingest_run_id for counts. Silver, Gold and quarantine replace snapshots. Each table commits independently. After partial failure rerun the same batch before refreshing reports. Verify stable counts and sums twice.
6. Wait for SQL endpoint synchronization. Run checks.sql. Compare the two exception outputs and annual family × territory amounts with the local CSVs. Use the SQL endpoint for import to avoid duplicating facts in a Warehouse.

## SalesMarginModel

Connect Power BI Desktop to the Lakehouse SQL analytics endpoint via its SQL connection string with organizational credentials. Import gold_sales_order_lines, gold_budget_monthly, the five gold_dim tables, gold_month, gold_family, gold_forecast, gold_backtest, gold_signals, qa_runs and qa_quarantine. Disable auto date/time and remove auto relationships. Set date columns to Date. Use single-direction one-to-many relationships.

| One side | Many side |
|---|---|
| gold_month.period | Both facts on period |
| gold_family.product_family_id | Both facts on product_family_id |
| gold_dim_territory.territory_id | Both facts on territory_id |
| gold_dim_product.product_id | Sales on product_id |
| gold_dim_customer.customer_id | Sales on customer_id |
| gold_dim_channel.channel_id | Sales on channel_id |
| gold_dim_date.date | Sales on order_date |

Keep QA, signals, forecast and backtest disconnected. Mark the daily date table using date. Use gold_month for reporting periods and gold_family for family slicers. Hide fact keys and duplicate family fields. Add four disconnected calculated tables using `PricePct = GENERATESERIES(-25,25,1)`, repeating with VolumePct, GrowthPct and DiscountPts. Rename each Value column to its table name. Add measures.dax one paragraph per measure. Format USD with two decimals and rates as percentages. Prior uses an equal contiguous span immediately preceding selection. YoY shifts twelve months. Both require complete calendar coverage. Budget measures blank below their grain. No margin budget is supplied.

## SalesMarginOverview

Build these pages. Sync a between slicer on month start plus region, territory, family, segment and channel across commercial visuals only. Show filter context, USD, synthetic data and gross margin exclusions on each page. Use readable contrast, descriptive alt text and signed values alongside colors.

1. Executive. Cards for net sales, gross margin, GM rate, units, average price, discount rate and variance. Plot sales and plan by month with margin line. Add region × family matrix with prior and YoY measures. Rank customers and products by sales and margin using top and bottom five visual filters.
2. Product and customer. Expand family to SKU in a matrix of units, sales, discounts, margin and rate. Show customer shares via percentage of grand total and monthly margin trends. Add hidden drillthrough page keyed to customer and SKU listing order_id, line_id, order_date, quantity, sales and COGS.
3. Investigation. Chart monthly discount rate by customer, territory or family using a field parameter. Use territory variance waterfall and family sales and margin contributions. Show gold_signals with all baseline, period, direction, deviation and threshold fields. Label these company-wide family signals and use independent period and family selectors.
4. Forecast. Chart gold_forecast sales and margin by period with gold_backtest error table including model, dates, MAE and WAPE. Label these full-company estimates. In a separate panel compare selected historical sales and margin against scenario measures using the four single-select controls defaulted to zero. Discounts shift by points and volume and growth compound at fixed mix and unit cost. No causal interpretation.
5. Quality. Filter qa_runs to latest completed_at with Top 1 by maximum completed_at on a run ID table. Show counts, timestamps and batch, plus rejected rows grouped by reason and source row from qa_quarantine. Link operators to pipeline Monitor for blocked attempts.

Publish and name the report and model. Configure import credentials and refresh only after successful publication and endpoint synchronization. Test 2025 totals, one quarter-region combination, customer budget suppression, zero scenario changes, and displayed quarantine rows against the corresponding local snapshot. The local assistant runs separately over the equivalent generated Gold data. Tenant execution, native report creation and reconciliation are pending until performed in Fabric.
