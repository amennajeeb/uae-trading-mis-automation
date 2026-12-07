"""
05_export_mis_data.py
---------------------
Exports the MIS report tables from the MySQL views into ../outputs/mis/*.csv.
The Excel MIS pack reads these CSVs with Power Query, so the monthly routine is:

    1. py python/05_export_mis_data.py      (refresh the CSVs from MySQL)
    2. Excel -> Data -> Refresh All          (refresh every sheet)

Report date: defaults to 2026-11-30 (end of the simulated data).
Use another date like this:  py python/05_export_mis_data.py 2026-10-31

Run from the project folder:
  py python/05_export_mis_data.py
"""

import os
import sys
from getpass import getpass
from pathlib import Path
from urllib.parse import quote_plus

import pandas as pd
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[1]
MIS = ROOT / "outputs" / "mis"
MIS.mkdir(parents=True, exist_ok=True)

REPORT_DATE = pd.Timestamp(sys.argv[1] if len(sys.argv) > 1 else "2026-11-30")
USER = os.environ.get("MYSQL_USER", "root")
pwd = os.environ.get("MYSQL_PWD") or getpass(f"MySQL password for {USER}: ")
engine = create_engine(f"mysql+pymysql://{USER}:{quote_plus(pwd)}@localhost:3306/uae_trading_mis")

d = REPORT_DATE.strftime("%Y-%m-%d")
m = REPORT_DATE.strftime("%Y-%m")
p = {"d": d, "m": m}

QUERIES = {
    # 1. Daily flash: one row per branch for the report date and month to date
    "daily_flash": """
        WITH day_sales AS (
            SELECT branch, SUM(net_aed) AS sales_today
            FROM fact_sales_line WHERE DATE(invoice_date) = :d GROUP BY branch),
        mtd_sales AS (
            SELECT branch, SUM(net_aed) AS sales_mtd
            FROM fact_sales_line
            WHERE DATE_FORMAT(invoice_date, '%Y-%m') = :m AND DATE(invoice_date) <= :d GROUP BY branch),
        budget AS (
            SELECT branch, SUM(budget_sales_aed) AS budget_month FROM fact_budget WHERE month = :m GROUP BY branch),
        coll AS (
            SELECT i.branch,
                   SUM(CASE WHEN DATE(a.value_date) = :d THEN a.amount_aed ELSE 0 END) AS collected_today,
                   SUM(a.amount_aed) AS collected_mtd
            FROM fact_recon_allocation a JOIN fact_invoice i ON i.invoice_no = a.invoice_no
            WHERE DATE_FORMAT(a.value_date, '%Y-%m') = :m AND DATE(a.value_date) <= :d
            GROUP BY i.branch)
        SELECT b.branch,
               :d AS report_date,
               ROUND(COALESCE(ds.sales_today, 0))   AS sales_today_aed,
               ROUND(COALESCE(ms.sales_mtd, 0))     AS sales_mtd_aed,
               ROUND(b.budget_month)                AS budget_month_aed,
               ROUND(COALESCE(ms.sales_mtd, 0) / b.budget_month * 100, 1) AS mtd_vs_month_budget_pct,
               ROUND(COALESCE(c.collected_today, 0)) AS collected_today_aed,
               ROUND(COALESCE(c.collected_mtd, 0))   AS collected_mtd_aed
        FROM budget b
        LEFT JOIN day_sales ds ON ds.branch = b.branch
        LEFT JOIN mtd_sales ms ON ms.branch = b.branch
        LEFT JOIN coll c       ON c.branch = b.branch
        ORDER BY b.branch""",

    # 2. PDCs falling due in the next 7 days or already returned this month
    "pdc_due_next_7_days": """
        SELECT * FROM vw_pdc_register
        WHERE cheque_date BETWEEN :d AND DATE_ADD(:d, INTERVAL 7 DAY)
           OR (pdc_status = 'Returned' AND DATE_FORMAT(cheque_date, '%Y-%m') = :m)
        ORDER BY cheque_date""",

    # 3. Salesman performance for the report month
    "weekly_salesman": """
        SELECT s.*, COALESCE(ar.overdue_90_plus_aed, 0) AS customers_overdue_90_plus_aed
        FROM vw_salesman_monthly s
        LEFT JOIN (SELECT salesman_id, ROUND(SUM(d90_plus_aed)) AS overdue_90_plus_aed
                   FROM vw_ar_aging GROUP BY salesman_id) ar ON ar.salesman_id = s.salesman_id
        WHERE s.month = :m
        ORDER BY s.achievement_pct DESC""",

    # 4. Monthly KPI trend and sales vs budget detail
    "monthly_summary": "SELECT * FROM vw_kpi_monthly ORDER BY month",
    "sales_vs_budget": "SELECT * FROM vw_sales_vs_budget ORDER BY month, branch, category",

    # 5. Credit control
    "ar_aging": "SELECT * FROM vw_ar_aging ORDER BY d90_plus_aed DESC, total_open_aed DESC",
    "pdc_register": "SELECT * FROM vw_pdc_register ORDER BY cheque_date DESC",

    # 6. Everything finance must act on
    "exceptions": "SELECT * FROM vw_exceptions_all ORDER BY area, amount_aed DESC",

    # 7. Stock
    "stock_health": """SELECT * FROM vw_stock_health
                       ORDER BY FIELD(stock_status, 'Negative stock - check postings', 'Dead stock',
                                      'Reorder now', 'Slow moving', 'Healthy'), stock_value_aed DESC""",
}

print(f"\nExporting MIS data for report date {d} to {MIS}\n")
with engine.connect() as con:
    for name, sql in QUERIES.items():
        df = pd.read_sql(text(sql), con, params=p)
        df.to_csv(MIS / f"{name}.csv", index=False)
        print(f"  {name + '.csv':<28}{len(df):>6,} rows")

pd.DataFrame([{"report_date": d, "report_month": m, "company": "Qamar Building Supplies Trading LLC (simulated)"}]) \
    .to_csv(MIS / "report_info.csv", index=False)
print("\nDone. Now open the Excel MIS pack and click Data -> Refresh All.")
