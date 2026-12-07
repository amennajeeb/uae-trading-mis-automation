-- =====================================================================
-- 02_views.sql  -  Reporting views for the SIMULATED trading company
-- Database: uae_trading_mis (MySQL 8)
-- Run:  mysql -u root -p uae_trading_mis < sql\02_views.sql
-- Reporting date for aging and stock: 2026-11-30
-- =====================================================================

-- ---------------------------------------------------------------------
-- 1. Sales vs budget vs last year, by month, branch and category
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_sales_vs_budget AS
WITH sales AS (
    SELECT DATE_FORMAT(s.invoice_date, '%Y-%m') AS month,
           s.branch,
           p.category,
           SUM(s.net_aed)                       AS sales_aed,
           SUM(s.qty * p.unit_cost_aed)         AS cogs_aed
    FROM fact_sales_line s
    JOIN dim_product p ON p.sku = s.sku
    GROUP BY 1, 2, 3
)
SELECT b.month,
       b.branch,
       b.category,
       COALESCE(s.sales_aed, 0)                                         AS sales_aed,
       b.budget_sales_aed,
       COALESCE(s.sales_aed, 0) - b.budget_sales_aed                    AS variance_aed,
       ROUND((COALESCE(s.sales_aed, 0) - b.budget_sales_aed)
             / b.budget_sales_aed * 100, 1)                             AS variance_pct,
       ly.sales_aed                                                     AS sales_last_year_aed,
       ROUND((COALESCE(s.sales_aed, 0) - ly.sales_aed) / ly.sales_aed * 100, 1) AS growth_vs_ly_pct,
       ROUND((COALESCE(s.sales_aed, 0) - COALESCE(s.cogs_aed, 0))
             / NULLIF(s.sales_aed, 0) * 100, 1)                         AS gross_margin_pct
FROM fact_budget b
LEFT JOIN sales s  ON s.month = b.month AND s.branch = b.branch AND s.category = b.category
LEFT JOIN sales ly ON ly.month = DATE_FORMAT(DATE_SUB(STR_TO_DATE(CONCAT(b.month, '-01'), '%Y-%m-%d'),
                                                      INTERVAL 1 YEAR), '%Y-%m')
                  AND ly.branch = b.branch AND ly.category = b.category;

-- ---------------------------------------------------------------------
-- 2. AR aging by customer (open invoices after reconciliation)
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_ar_aging AS
SELECT c.customer_id,
       c.customer_name,
       c.emirate,
       c.customer_type,
       c.salesman_id,
       c.payment_terms_days,
       c.credit_limit_aed,
       SUM(CASE WHEN s.aging_bucket = 'Current' THEN s.balance ELSE 0 END) AS current_aed,
       SUM(CASE WHEN s.aging_bucket = '1-30'    THEN s.balance ELSE 0 END) AS d1_30_aed,
       SUM(CASE WHEN s.aging_bucket = '31-60'   THEN s.balance ELSE 0 END) AS d31_60_aed,
       SUM(CASE WHEN s.aging_bucket = '61-90'   THEN s.balance ELSE 0 END) AS d61_90_aed,
       SUM(CASE WHEN s.aging_bucket = '90+'     THEN s.balance ELSE 0 END) AS d90_plus_aed,
       SUM(s.balance)                                                     AS total_open_aed,
       CASE WHEN c.credit_limit_aed > 0 AND SUM(s.balance) > c.credit_limit_aed
            THEN 'OVER LIMIT' ELSE '' END                                 AS credit_flag
FROM fact_invoice_status s
JOIN dim_customer c ON c.customer_id = s.customer_id
WHERE s.status <> 'PAID'
GROUP BY c.customer_id, c.customer_name, c.emirate, c.customer_type, c.salesman_id,
         c.payment_terms_days, c.credit_limit_aed;

-- ---------------------------------------------------------------------
-- 3. PDC register with live status
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_pdc_register AS
SELECT p.salesman_id,
       p.customer,
       p.cheque_no,
       p.cheque_amount,
       p.received_date,
       p.cheque_date,
       CASE
           WHEN EXISTS (SELECT 1 FROM fact_bank_txn b
                        WHERE b.cheque_no = p.cheque_no AND b.txn_type = 'returned_cheque') THEN 'Returned'
           WHEN EXISTS (SELECT 1 FROM fact_bank_txn b
                        WHERE b.cheque_no = p.cheque_no AND b.txn_type <> 'returned_cheque') THEN 'Cleared'
           WHEN p.cheque_date > '2026-11-30' THEN 'Held - not yet due'
           ELSE 'Not deposited'
       END AS pdc_status,
       DATEDIFF(p.cheque_date, '2026-11-30') AS days_to_cheque_date
FROM fact_pdc p;

-- ---------------------------------------------------------------------
-- 4. Salesman performance: invoiced vs collected vs target, with commission
--    Rules (simulated): collected < 80% of target = 0; 80-100% = 1%; > 100% = 1.5%
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_salesman_monthly AS
WITH invoiced AS (
    SELECT salesman_id, DATE_FORMAT(invoice_date, '%Y-%m') AS month, SUM(net_aed) AS invoiced_aed
    FROM fact_sales_line GROUP BY 1, 2
),
collected AS (
    SELECT c.salesman_id, DATE_FORMAT(a.value_date, '%Y-%m') AS month,
           SUM(a.amount_aed) / 1.05 AS collected_net_aed          -- remove VAT
    FROM fact_recon_allocation a
    JOIN dim_customer c ON c.customer_id = a.customer_id
    GROUP BY 1, 2
)
SELECT i.month,
       sm.salesman_id,
       sm.salesman_name,
       sm.branch,
       sm.monthly_target_aed,
       ROUND(i.invoiced_aed, 2)                                        AS invoiced_aed,
       ROUND(COALESCE(c.collected_net_aed, 0), 2)                      AS collected_net_aed,
       ROUND(COALESCE(c.collected_net_aed, 0) / sm.monthly_target_aed * 100, 1) AS achievement_pct,
       CASE WHEN COALESCE(c.collected_net_aed, 0) / sm.monthly_target_aed >= 1.0 THEN 0.015
            WHEN COALESCE(c.collected_net_aed, 0) / sm.monthly_target_aed >= 0.8 THEN 0.010
            ELSE 0 END                                                 AS commission_rate,
       ROUND(COALESCE(c.collected_net_aed, 0) *
             CASE WHEN COALESCE(c.collected_net_aed, 0) / sm.monthly_target_aed >= 1.0 THEN 0.015
                  WHEN COALESCE(c.collected_net_aed, 0) / sm.monthly_target_aed >= 0.8 THEN 0.010
                  ELSE 0 END, 2)                                       AS commission_aed
FROM invoiced i
JOIN dim_salesman sm ON sm.salesman_id = i.salesman_id
LEFT JOIN collected c ON c.salesman_id = i.salesman_id AND c.month = i.month;

-- ---------------------------------------------------------------------
-- 5. Stock on hand, aging and dead / slow stock (as of 2026-11-30)
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_stock_health AS
WITH soh AS (
    SELECT sku, branch, SUM(qty) AS qty_on_hand,
           MAX(CASE WHEN movement_type = 'SALE' THEN date END) AS last_sale_date
    FROM fact_stock_movement GROUP BY sku, branch
),
sales90 AS (
    SELECT sku, branch, -SUM(qty) / 90 AS avg_daily_sales
    FROM fact_stock_movement
    WHERE movement_type = 'SALE' AND date > DATE_SUB('2026-11-30', INTERVAL 90 DAY)
    GROUP BY sku, branch
)
SELECT s.sku,
       p.item_name_en,
       p.category,
       s.branch,
       s.qty_on_hand,
       ROUND(s.qty_on_hand * p.unit_cost_aed, 2)                       AS stock_value_aed,
       s.last_sale_date,
       DATEDIFF('2026-11-30', COALESCE(s.last_sale_date, '2025-06-01')) AS days_since_last_sale,
       ROUND(COALESCE(d.avg_daily_sales, 0), 2)                        AS avg_daily_sales_90d,
       ROUND(s.qty_on_hand / NULLIF(d.avg_daily_sales, 0), 0)          AS days_of_cover,
       p.lead_time_days,
       CASE
           WHEN s.qty_on_hand < 0 THEN 'Negative stock - check postings'
           WHEN DATEDIFF('2026-11-30', COALESCE(s.last_sale_date, '2025-06-01')) > 180 THEN 'Dead stock'
           WHEN DATEDIFF('2026-11-30', COALESCE(s.last_sale_date, '2025-06-01')) > 90  THEN 'Slow moving'
           WHEN s.qty_on_hand / NULLIF(d.avg_daily_sales, 0) < p.lead_time_days       THEN 'Reorder now'
           ELSE 'Healthy'
       END AS stock_status
FROM soh s
JOIN dim_product p ON p.sku = s.sku
LEFT JOIN sales90 d ON d.sku = s.sku AND d.branch = s.branch;

-- ---------------------------------------------------------------------
-- 6. One list of everything finance must act on
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_exceptions_all AS
SELECT 'Reconciliation' AS area, type AS exception_type, txn_id AS reference,
       customer_id, amount_aed, value_date AS event_date, detail
FROM fact_recon_exception
UNION ALL
SELECT 'E-invoicing', 'NOT_READY', invoice_no, customer_id, total_aed, invoice_date,
       CONCAT_WS('; ',
                 IF(fail_missing_field = 1, 'Missing buyer TRN', NULL),
                 IF(fail_trn_format = 1, 'TRN not 15 digits', NULL),
                 IF(fail_vat_rate = 1, 'VAT not 5%', NULL),
                 IF(fail_issue_timing = 1, 'Issued > 14 business days late', NULL))
FROM fact_einvoice_check
WHERE ready = 0
UNION ALL
SELECT 'Credit control', 'OVER_CREDIT_LIMIT', customer_id, customer_id, total_open_aed, '2026-11-30',
       CONCAT('Open AR ', ROUND(total_open_aed), ' vs limit ', credit_limit_aed)
FROM vw_ar_aging
WHERE credit_flag = 'OVER LIMIT';

-- ---------------------------------------------------------------------
-- 7. Monthly KPI snapshot (feeds the Excel Monthly Summary and the memo)
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_kpi_monthly AS
SELECT v.month,
       ROUND(SUM(v.sales_aed))                                            AS sales_aed,
       ROUND(SUM(v.budget_sales_aed))                                     AS budget_aed,
       ROUND((SUM(v.sales_aed) - SUM(v.budget_sales_aed)) / SUM(v.budget_sales_aed) * 100, 1) AS vs_budget_pct,
       ROUND((SUM(v.sales_aed) - SUM(v.sales_last_year_aed)) / NULLIF(SUM(v.sales_last_year_aed), 0) * 100, 1)
                                                                          AS vs_last_year_pct,
       (SELECT ROUND(SUM(a.amount_aed)) FROM fact_recon_allocation a
        WHERE DATE_FORMAT(a.value_date, '%Y-%m') = v.month)               AS collections_aed,
       (SELECT ROUND(r.readiness_pct * 1, 1) FROM (
            SELECT month, SUM(ready) / SUM(invoices) * 100 AS readiness_pct
            FROM rpt_einvoice_readiness GROUP BY month) r
        WHERE r.month = v.month)                                          AS einvoice_ready_pct
FROM vw_sales_vs_budget v
GROUP BY v.month;
