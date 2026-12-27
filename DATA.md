# Millworks data contract

Run `python etl.py` to regenerate seed 71 and publish the 2023–25 snapshot. Use `python etl.py --existing` to ingest the existing seven source CSVs. Run one writer at a time. Every run adds a Bronze directory of raw parsed fields with run UUID, UTC start, source file and CSV record number (header counts as 1). Silver and Gold replace tables, with gold/run.json written last. Files are individually overwritten, so rerun after an interrupted write before reading.

| Table | Grain and business rules |
|---|---|
| sales_order_lines | Order ID and line ID. First occurrence reserves the key. Order date determines sales month. Ship date cannot precede it. Product, territory, channel and customer keys must exist. |
| budget_monthly | One plan per first-of-month, product family ID and territory ID. Budget units and revenue in USD. No margin plan. Plan filters below this grain are unsupported. |
| dim_customer | 32 fictional customer IDs with name, segment, industry and activity flag. |
| dim_product | 48 product IDs with SKU, display name, family ID and name, launch date and activity flag. |
| dim_territory | Eight territories in four regions. Geography is stable. Effective dates and current flag describe territory validity. Recorded orders preserve historical assignments. |
| dim_channel | Channel ID for Direct, Distributor or Online. |
| dim_date | One row per day with month start, year-month label, quarter and year. Fiscal calendar matches the calendar year. |
| monthly_sales | Gold plan grain with aggregated posted values, units_sold and plan columns. Missing actuals become zero. Never sum budget after joining to individual lines. |
| quarantine | Gold audit extract. First rejection reason on each invalid raw order line with Bronze lineage. |

## Promotion

The 13,832 input rows include eight seeded invalid lines. The remaining 13,824 Silver lines include 143 cancellations excluded from 13,681 posted Gold lines. USD only. Reject unsupported statuses including returns, missing costs, nonpositive or fractional quantities, prices above $10,000 list, net prices outside (0, list], prelaunch sales and mismatched extensions. Warnings become blocking above 1% rejected source lines. Missing or duplicate plan combinations, invalid dimension keys in master data and zero posted volume block publication. Inspect the matching Bronze folder on failure.

For posted quantities, gross sales equal units times list price. Authoritative net sales and COGS are extended net sales and extended cost. Both must match units times corresponding unit values to within half a cent. Discounts equal gross less net. Gross margin equals net less standard costs and excludes overhead, freight and rebates. Divide sums for rates, leaving nonpositive denominators blank. Revenue variance equals net sales less planned revenue, positive favorable.

## Seeded review cases

- January 2025 swaps C4 and C8 territory assignments.
- April 2025 introduces P47 in Belts.
- July through September 2025 adds 18 discount percentage points on Pumps.
- October 2025 reduces Atlas Works from five times normal volume to normal volume.

Monthly volume includes seasonal variation and trend. Events are illustrative, and observed aggregate changes can reflect multiple factors.
