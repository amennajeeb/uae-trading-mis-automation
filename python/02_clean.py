"""
02_clean.py
-----------
Cleans the raw SIMULATED exports in ../data/raw and writes clean files to ../data/clean.

What it does
  1. Customers  : finds duplicate customer records (same TRN + fuzzy name match) and maps
                  every duplicate to one master customer_id.
  2. ERP sales  : removes exact duplicate lines, moves lines with a missing SKU or qty <= 0
                  to an exceptions file, maps customers to their master id, and adds
                  data-quality flags (TRN and VAT) for the Day 3 e-invoicing check.
  3. Bank       : parses dates, pulls invoice numbers out of the free-text description,
                  and separates receipts from returned cheques.
  4. CRM        : combines all salesman tabs, standardises the mixed date formats and
                  status spelling, and matches hand-typed customer names to master data.
  5. Writes data_quality_summary.csv: rows in, rows out and every fix applied.

Run from the project folder:
  py python/02_clean.py
"""

from pathlib import Path
import re
import pandas as pd
from rapidfuzz import process, fuzz

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
CLEAN = ROOT / "data" / "clean"
EXC = ROOT / "outputs" / "exceptions"
CLEAN.mkdir(parents=True, exist_ok=True)
EXC.mkdir(parents=True, exist_ok=True)

dq = []  # data-quality log


def log(table, check, rows, action):
    dq.append({"table": table, "check": check, "rows_affected": int(rows), "action": action})


def norm_name(s: pd.Series) -> pd.Series:
    """Upper-case, drop punctuation and legal suffixes so names can be compared."""
    s = s.fillna("").str.upper().str.replace(r"[^A-Z0-9 ]", " ", regex=True)
    s = s.str.replace(r"\bCONT\b", "CONTRACTING", regex=True)
    s = s.str.replace(r"\bTRDG\b", "TRADING", regex=True)
    s = s.str.replace(r"\b(L L C|LLC|CO)\b", " ", regex=True)
    return s.str.split().str.join(" ")


# ---------------------------------------------------------------------------
# 1. Customers: find duplicates and build a master-id map
# ---------------------------------------------------------------------------
cust = pd.read_csv(RAW / "customers.csv", dtype={"trn": str})
cust["name_key"] = norm_name(cust["customer_name"])

# rule 1: same TRN -> same company; keep the lowest customer_id as master
cust = cust.sort_values("customer_id")
cust["master_customer_id"] = cust.groupby("trn")["customer_id"].transform("first")
dup_by_trn = (cust["customer_id"] != cust["master_customer_id"]).sum()

# rule 2 (review list): names that look alike but have different TRNs
masters = cust[cust["customer_id"] == cust["master_customer_id"]]
review = []
keys = masters["name_key"].tolist()
for i, row in masters.iterrows():
    match = process.extract(row["name_key"], keys, scorer=fuzz.token_sort_ratio, limit=2)
    for other, score, _ in match:
        if other != row["name_key"] and 90 <= score < 100:
            review.append({"customer_id": row["customer_id"], "name": row["customer_name"],
                           "similar_to": other, "score": round(score, 1)})
pd.DataFrame(review).to_csv(EXC / "customer_names_to_review.csv", index=False)

cust_map = cust.set_index("customer_id")["master_customer_id"]
cust_master = cust[cust["customer_id"] == cust["master_customer_id"]].drop(
    columns=["master_customer_id", "name_key"])
cust_master.to_csv(CLEAN / "customers.csv", index=False)
cust[["customer_id", "master_customer_id", "customer_name"]].to_csv(
    CLEAN / "customer_id_map.csv", index=False)
log("customers", "Duplicate customer records (same TRN)", dup_by_trn, "Mapped to master_customer_id")
log("customers", "Similar names with different TRN", len(review),
    "Listed in customer_names_to_review.csv for manual review")

# ---------------------------------------------------------------------------
# 2. ERP sales
# ---------------------------------------------------------------------------
erp = pd.read_csv(RAW / "erp_sales.csv", dtype={"trn": str, "sku": str})
rows_in = len(erp)

dups = erp.duplicated().sum()
erp = erp.drop_duplicates().copy()
log("erp_sales", "Exact duplicate lines", dups, "Removed")

for c in ["invoice_date", "delivery_date", "due_date"]:
    erp[c] = pd.to_datetime(erp[c], errors="coerce")

bad_sku = erp["sku"].isna() | (erp["sku"].str.strip() == "")
bad_qty = erp["qty"] <= 0
excluded = erp[bad_sku | bad_qty].copy()
excluded["reason"] = (bad_sku[bad_sku | bad_qty].map({True: "missing SKU", False: ""}) + " " +
                      bad_qty[bad_sku | bad_qty].map({True: "qty <= 0", False: ""})).str.strip()
excluded.to_csv(EXC / "erp_excluded_lines.csv", index=False)
erp = erp[~(bad_sku | bad_qty)].copy()
log("erp_sales", "Missing SKU", bad_sku.sum(), "Excluded to erp_excluded_lines.csv")
log("erp_sales", "Zero or negative quantity", bad_qty.sum(), "Excluded to erp_excluded_lines.csv")

remapped = (erp["customer_id"].map(cust_map) != erp["customer_id"]).sum()
erp["original_customer_id"] = erp["customer_id"]
erp["customer_id"] = erp["customer_id"].map(cust_map)
erp["customer_name"] = erp["customer_id"].map(cust_master.set_index("customer_id")["customer_name"])
log("erp_sales", "Lines on duplicate customer ids", remapped, "Re-pointed to master customer")

# flags for the e-invoicing check (kept, not fixed: finance must correct them at source)
erp["trn"] = erp["trn"].fillna("")
erp["flag_trn_missing"] = erp["trn"].str.strip() == ""
erp["flag_trn_invalid"] = ~erp["flag_trn_missing"] & ~erp["trn"].str.fullmatch(r"\d{15}")
erp["flag_vat_wrong"] = (erp["vat_aed"] - (erp["net_aed"] * 0.05).round(2)).abs() > 0.01
log("erp_sales", "Missing buyer TRN", erp["flag_trn_missing"].sum(), "Flagged for e-invoicing check")
log("erp_sales", "Invalid TRN format", erp["flag_trn_invalid"].sum(), "Flagged for e-invoicing check")
log("erp_sales", "VAT not 5% of net", erp["flag_vat_wrong"].sum(), "Flagged for e-invoicing check")

erp.to_csv(CLEAN / "sales_lines.csv", index=False)
log("erp_sales", "Rows in -> rows out", rows_in - len(erp),
    f"{rows_in:,} raw lines -> {len(erp):,} clean lines")

invoices = (erp.groupby("invoice_no")
            .agg(invoice_date=("invoice_date", "first"), delivery_date=("delivery_date", "first"),
                 due_date=("due_date", "first"), branch=("branch", "first"),
                 customer_id=("customer_id", "first"), salesman_id=("salesman_id", "first"),
                 net_aed=("net_aed", "sum"), vat_aed=("vat_aed", "sum"), total_aed=("total_aed", "sum"),
                 lines=("sku", "count"))
            .reset_index())
invoices[["net_aed", "vat_aed", "total_aed"]] = invoices[["net_aed", "vat_aed", "total_aed"]].round(2)
invoices.to_csv(CLEAN / "invoices.csv", index=False)

# ---------------------------------------------------------------------------
# 3. Bank statement
# ---------------------------------------------------------------------------
bank = pd.read_csv(RAW / "bank_statement.csv", dtype={"cheque_no": str})
bank["value_date"] = pd.to_datetime(bank["value_date"], errors="coerce")
bank["txn_id"] = [f"BNK{i:06d}" for i in range(1, len(bank) + 1)]
bank["invoice_no_found"] = bank["description"].str.extract(r"INV (\d{5})")[0].radd("INV-")
bank["payer_text"] = (bank["description"]
                      .str.replace(r"^(TRF FROM|CHQ DEP \d+|CASH DEP)\s*", "", regex=True)
                      .str.replace(r"\s+(INV \d+|MULTIPLE INV)$", "", regex=True).str.strip())
bank["txn_type"] = "receipt"
bank.loc[bank["description"].str.startswith("RETURNED CHQ"), "txn_type"] = "returned_cheque"
bank.loc[bank["description"].str.contains("MULTIPLE INV"), "txn_type"] = "receipt_combined"
bank.to_csv(CLEAN / "bank_transactions.csv", index=False)
log("bank", "Receipts with invoice number in description", bank["invoice_no_found"].notna().sum(),
    "Extracted to invoice_no_found")
log("bank", "Receipts without invoice number", (bank["invoice_no_found"].isna() &
                                                (bank["amount_aed"] > 0)).sum(),
    "To be matched on customer + amount + date (Day 3)")
log("bank", "Returned cheques", (bank["txn_type"] == "returned_cheque").sum(), "Marked returned_cheque")

# ---------------------------------------------------------------------------
# 4. CRM workbook
# ---------------------------------------------------------------------------
FORMATS = ["%d/%m/%Y", "%m-%d-%y", "%d-%b-%Y", "%Y.%m.%d", "%d %B %Y", "%d-%m-%Y"]


def parse_mixed(s: pd.Series) -> pd.Series:
    s = s.astype(str).str.strip()
    out = pd.Series(pd.NaT, index=s.index)
    for f in FORMATS:
        out = out.fillna(pd.to_datetime(s, format=f, errors="coerce"))
    return out


sheets = pd.read_excel(RAW / "crm_salesman.xlsx", sheet_name=None, dtype=str)
quotes, pdcs = [], []
for name, df in sheets.items():
    sid = name.split()[0]
    df["salesman_id"] = sid
    (pdcs if name.endswith("PDCs") else quotes).append(df)
crm = pd.concat(quotes, ignore_index=True)
pdc = pd.concat(pdcs, ignore_index=True) if pdcs else pd.DataFrame()

raw_dates = crm["date"].copy()
crm["date"] = parse_mixed(crm["date"])
log("crm", "Dates in non-standard formats",
    (~raw_dates.str.fullmatch(r"\d{2}/\d{2}/\d{4}")).sum(), "Parsed to ISO date")
log("crm", "Dates that could not be parsed", crm["date"].isna().sum(), "Left blank; check manually")

before = crm["status"].copy()
crm["status"] = crm["status"].str.strip().str.title()
log("crm", "Status spelling (lost/PENDING)", (before != crm["status"]).sum(), "Normalised to Title case")
crm["quoted_amount"] = pd.to_numeric(crm["quoted_amount"], errors="coerce")

# match hand-typed names to master customers
choices = dict(zip(cust_master["customer_id"], norm_name(cust_master["customer_name"])))
crm_keys = norm_name(crm["customer"])
matched, scores = [], []
cache = {}
for k in crm_keys:
    if k not in cache:
        m = process.extractOne(k, choices, scorer=fuzz.token_sort_ratio)
        cache[k] = (m[2], m[1]) if m and m[1] >= 85 else (None, m[1] if m else 0)
    matched.append(cache[k][0])
    scores.append(round(cache[k][1], 1))
crm["customer_id"] = matched
crm["match_score"] = scores
log("crm", "Customer names matched to master (score >= 85)", crm["customer_id"].notna().sum(),
    "customer_id added")
log("crm", "Customer names not matched", crm["customer_id"].isna().sum(),
    "Listed in crm_unmatched_customers.csv")
crm[crm["customer_id"].isna()].to_csv(EXC / "crm_unmatched_customers.csv", index=False)
crm.to_csv(CLEAN / "crm_quotations.csv", index=False)

if not pdc.empty:
    pdc["PDC received"] = pd.to_datetime(pdc["PDC received"], format="%d/%m/%Y", errors="coerce")
    pdc["cheque_date"] = pd.to_datetime(pdc["cheque_date"], format="%d-%m-%Y", errors="coerce")
    pdc["cheque_amount"] = pd.to_numeric(pdc["cheque_amount"], errors="coerce")
    pdc = pdc.rename(columns={"PDC received": "received_date", "PDC customer": "customer"})
    pdc.to_csv(CLEAN / "pdc_register.csv", index=False)
    log("crm", "PDC register rows", len(pdc), "Combined from salesman PDC tabs")

# ---------------------------------------------------------------------------
# 5. Other tables: parse dates and copy
# ---------------------------------------------------------------------------
for f, dates in [("products.csv", []), ("suppliers.csv", []), ("salesmen.csv", []),
                 ("budget.csv", []), ("calendar.csv", ["date"]),
                 ("stock_movements.csv", ["date"]),
                 ("purchase_orders.csv", ["order_date", "expected_date", "received_date"])]:
    df = pd.read_csv(RAW / f)
    for c in dates:
        df[c] = pd.to_datetime(df[c], errors="coerce")
    df.to_csv(CLEAN / f, index=False)

# ---------------------------------------------------------------------------
# 6. Data-quality summary
# ---------------------------------------------------------------------------
dq_df = pd.DataFrame(dq)
dq_df.to_csv(CLEAN / "data_quality_summary.csv", index=False)
print("\nCleaning complete. Clean files in:", CLEAN)
print("Exceptions in:", EXC, "\n")
print(dq_df.to_string(index=False))
