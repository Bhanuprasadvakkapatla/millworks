-- Run in SalesMarginLakehouse SQL analytics endpoint after metadata sync.
-- Both exception sets should be empty.
SELECT order_id,line_id,COUNT_BIG(*) copies FROM dbo.gold_sales_order_lines
GROUP BY order_id,line_id HAVING COUNT_BIG(*)<>1;

SELECT order_id,line_id FROM dbo.gold_sales_order_lines
WHERE ABS(net_sales-quantity*unit_net_price)>0.01
   OR ABS(gross_sales-net_sales-discount_amount)>0.01
   OR ABS(cogs-extended_cost)>0.01
   OR ABS(gross_margin-net_sales+cogs)>0.01
   OR unit_standard_cost IS NULL OR quantity<=0;

-- Aggregate each grain independently. Replace scope with the report window.
WITH actual AS (
 SELECT period,product_family_id,territory_id,SUM(net_sales) sales,
 SUM(gross_sales) gross,SUM(gross_margin) margin,SUM(quantity) units
 FROM dbo.gold_sales_order_lines GROUP BY period,product_family_id,territory_id
), bridge AS (
 SELECT COALESCE(a.period,b.period) period, COALESCE(a.product_family_id,b.product_family_id) family,
 COALESCE(a.territory_id,b.territory_id) territory, COALESCE(sales,0) sales,
 COALESCE(gross,0) gross, COALESCE(margin,0) margin, COALESCE(units,0) units, b.budget_revenue plan_usd
 FROM actual a FULL JOIN dbo.gold_budget_monthly b ON a.period=b.period
 AND a.territory_id=b.territory_id AND a.product_family_id=b.product_family_id
)
SELECT family,territory,SUM(units) units,SUM(sales) sales,SUM(margin) margin,
 SUM(margin)/NULLIF(SUM(sales),0) margin_rate,
 (SUM(gross)-SUM(sales))/NULLIF(SUM(gross),0) discount_rate,
 SUM(sales)/NULLIF(SUM(units),0) average_price,
 SUM(plan_usd) plan_usd,SUM(sales)-SUM(plan_usd) variance_usd,
 (SUM(sales)-SUM(plan_usd))/NULLIF(SUM(plan_usd),0) variance_rate
FROM bridge WHERE period >= '2025-01-01' AND period < '2026-01-01'
GROUP BY family,territory ORDER BY variance_usd;
