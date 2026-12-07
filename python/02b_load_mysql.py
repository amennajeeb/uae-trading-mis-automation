"""
02b_load_mysql.py
-----------------
Loads the clean CSVs from ../data/clean, and the Day 3 results from ../outputs
(reconciliation and e-invoicing check, if they exist), into the MySQL database
`uae_trading_mis`, then adds primary keys and indexes so the SQL views run fast.
Run it again after 03_reconcile.py and 04_einvoice_check.py.

Your password is asked when you run the script and is never saved in the code.

Run from the project folder:
  py python/02b_load_mysql.py
"""

import os
from pathlib import Path
from getpass import getpass
from urllib.parse import quote_plus
import pandas as pd
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[1]
CLEAN = ROOT / "data" / "clean"
OUT = ROOT / "outputs"

USER = os.environ.get("MYSQL_USER", "root")
HOST = "localhost"
PORT = 3306
DB = "uae_trading_mis"

pwd = os.environ.get("MYSQL_PWD") or getpass(f"MySQL password for {USER}: ")
engine = create_engine(f"mysql+pymysql://{USER}:{quote_plus(pwd)}@{HOST}:{PORT}/{DB}")

TABLES = {  # file : (table name, date columns, primary key or None)
    "customers.csv": ("dim_customer", [], "customer_id"),
    "customer_id_map.csv": ("map_customer_id", [], "customer_id"),
    "products.csv": ("dim_product", [], "sku"),
    "suppliers.csv": ("dim_supplier", [], "supplier_id"),
    "salesmen.csv": ("dim_salesman", [], "salesman_id"),
    "calendar.csv": ("dim_date", ["date"], "date"),
    "budget.csv": ("fact_budget", [], None),
    "sales_lines.csv": ("fact_sales_line", ["invoice_date", "delivery_date", "due_date"], None),
    "invoices.csv": ("fact_invoice", ["invoice_date", "delivery_date", "due_date"], "invoice_no"),
    "bank_transactions.csv": ("fact_bank_txn", ["value_date"], "txn_id"),
    "crm_quotations.csv": ("fact_crm_quotation", ["date"], None),
    "pdc_register.csv": ("fact_pdc", ["received_date", "cheque_date"], None),
    "stock_movements.csv": ("fact_stock_movement", ["date"], None),
    "purchase_orders.csv": ("fact_purchase_order", ["order_date", "expected_date", "received_date"], None),
    # Day 3 results (in ../outputs)
    "recon_invoice_status.csv": ("fact_invoice_status", ["invoice_date", "delivery_date", "due_date"], "invoice_no"),
    "recon_allocations.csv": ("fact_recon_allocation", ["value_date"], None),
    "recon_summary.csv": ("rpt_recon_summary", [], None),
    "exceptions/recon_exceptions.csv": ("fact_recon_exception", ["value_date"], None),
    "einvoice_check_results.csv": ("fact_einvoice_check", ["invoice_date", "delivery_date"], "invoice_no"),
    "einvoice_readiness_summary.csv": ("rpt_einvoice_readiness", [], None),
}
TEXT_KEYS = {"customer_id", "master_customer_id", "original_customer_id", "sku", "supplier_id",
             "salesman_id", "invoice_no", "txn_id", "trn", "branch", "month", "po_no", "cheque_no"}

with engine.begin() as con:
    for f, (table, dates, pk) in TABLES.items():
        path = CLEAN / f if (CLEAN / f).exists() else OUT / f
        if not path.exists():
            print(f"  skip {f} (not found)")
            continue
        df = pd.read_csv(path, dtype={c: str for c in TEXT_KEYS}, parse_dates=dates)
        df.to_sql(table, con, if_exists="replace", index=False, chunksize=2000)
        if pk:
            col_type = "DATE" if pk in dates else "VARCHAR(40)"
            con.execute(text(f"ALTER TABLE {table} MODIFY `{pk}` {col_type} NOT NULL"))
            con.execute(text(f"ALTER TABLE {table} ADD PRIMARY KEY (`{pk}`)"))
        print(f"  {table:<22}{len(df):>8,} rows")

    for table, col in [("fact_sales_line", "invoice_no"), ("fact_sales_line", "customer_id"),
                       ("fact_sales_line", "sku"), ("fact_bank_txn", "invoice_no_found"),
                       ("fact_stock_movement", "sku"), ("fact_recon_allocation", "invoice_no"),
                       ("fact_invoice_status", "customer_id")]:
        if not con.execute(text(f"SHOW TABLES LIKE '{table}'")).fetchall():
            continue
        con.execute(text(f"ALTER TABLE {table} MODIFY `{col}` VARCHAR(40)"))
        con.execute(text(f"CREATE INDEX ix_{table}_{col} ON {table} (`{col}`)"))

print(f"\nLoaded into MySQL database `{DB}`.")
