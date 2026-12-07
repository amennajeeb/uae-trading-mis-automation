"""
04_einvoice_check.py
--------------------
E-invoicing READINESS check on the SIMULATED invoice data.

Important: this uses a simplified checklist written for this portfolio project.
It is NOT the official UAE Federal Tax Authority e-invoice data schema.
The 14-business-day issue rule is as reported in public commentary on
Ministerial Decision 197 of 2026; confirm it on the FTA website before relying on it.

Checks per invoice
  HIGH   : mandatory fields present, buyer TRN = 15 digits, VAT = 5% of net (every line),
           total = net + VAT, invoice number unique
  MEDIUM : invoice issued within 14 business days of delivery (UAE weekend Sat-Sun,
           public holidays excluded)

Outputs: ../outputs/einvoice_check_results.csv   one row per invoice with pass/fail per check
         ../outputs/einvoice_readiness_summary.csv  readiness % by branch and month
         ../outputs/exceptions/einvoice_failures.csv

Run from the project folder:
  py python/04_einvoice_check.py
"""

from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CLEAN = ROOT / "data" / "clean"
RAW = ROOT / "data" / "raw"
OUT = ROOT / "outputs"
EXC = OUT / "exceptions"
EXC.mkdir(parents=True, exist_ok=True)

lines = pd.read_csv(CLEAN / "sales_lines.csv", dtype={"trn": str, "sku": str},
                    parse_dates=["invoice_date", "delivery_date"])
cal = pd.read_csv(CLEAN / "calendar.csv", parse_dates=["date"])
holidays = cal.loc[cal["is_uae_public_holiday"], "date"].values.astype("datetime64[D]")

lines["trn"] = lines["trn"].fillna("")
REQUIRED = ["invoice_no", "invoice_date", "trn", "item_name", "qty", "net_aed", "vat_aed", "total_aed"]

lines["line_missing_field"] = lines[REQUIRED].isna().any(axis=1) | (lines["trn"].str.strip() == "")
lines["line_trn_invalid"] = (lines["trn"] != "") & ~lines["trn"].str.fullmatch(r"\d{15}")
lines["line_vat_wrong"] = (lines["vat_aed"] - (lines["net_aed"] * 0.05).round(2)).abs() > 0.01
lines["line_total_wrong"] = (lines["total_aed"] - (lines["net_aed"] + lines["vat_aed"])).abs() > 0.01

inv = (lines.groupby("invoice_no")
       .agg(invoice_date=("invoice_date", "first"), delivery_date=("delivery_date", "first"),
            branch=("branch", "first"), customer_id=("customer_id", "first"),
            total_aed=("total_aed", "sum"),
            fail_missing_field=("line_missing_field", "any"), fail_trn_format=("line_trn_invalid", "any"),
            fail_vat_rate=("line_vat_wrong", "any"), fail_total=("line_total_wrong", "any"))
       .reset_index())

# duplicate invoice numbers in the raw ERP export (same number, different header data)
raw = pd.read_csv(RAW / "erp_sales.csv", dtype={"trn": str}).drop_duplicates()
hdr = raw.groupby("invoice_no")[["invoice_date", "customer_id"]].nunique()
dup_numbers = set(hdr[(hdr > 1).any(axis=1)].index)
inv["fail_duplicate_number"] = inv["invoice_no"].isin(dup_numbers)

# issue timing in UAE business days (Mon-Fri, holidays excluded)
inv["business_days_to_issue"] = np.busday_count(
    inv["delivery_date"].values.astype("datetime64[D]"),
    inv["invoice_date"].values.astype("datetime64[D]"),
    weekmask="1111100", holidays=holidays)
inv["fail_issue_timing"] = inv["business_days_to_issue"] > 14

HIGH = ["fail_missing_field", "fail_trn_format", "fail_vat_rate", "fail_total", "fail_duplicate_number"]
inv["high_fails"] = inv[HIGH].sum(axis=1)
inv["medium_fails"] = inv["fail_issue_timing"].astype(int)
inv["ready"] = (inv["high_fails"] == 0) & (inv["medium_fails"] == 0)
inv["month"] = inv["invoice_date"].dt.to_period("M").astype(str)
inv.to_csv(OUT / "einvoice_check_results.csv", index=False)

fails = inv[~inv["ready"]].copy()
reason_map = {"fail_missing_field": "Missing mandatory field (buyer TRN)", "fail_trn_format": "TRN not 15 digits",
              "fail_vat_rate": "VAT not 5% of net", "fail_total": "Total not net + VAT",
              "fail_duplicate_number": "Duplicate invoice number",
              "fail_issue_timing": "Issued > 14 business days after delivery"}
fails["reasons"] = fails.apply(lambda r: "; ".join(v for k, v in reason_map.items() if r[k]), axis=1)
fails[["invoice_no", "invoice_date", "branch", "customer_id", "total_aed", "business_days_to_issue",
       "reasons"]].to_csv(EXC / "einvoice_failures.csv", index=False)

summary = (inv.groupby(["month", "branch"])
           .agg(invoices=("invoice_no", "count"), ready=("ready", "sum"),
                missing_field=("fail_missing_field", "sum"), trn_format=("fail_trn_format", "sum"),
                vat_rate=("fail_vat_rate", "sum"), issue_timing=("fail_issue_timing", "sum"))
           .reset_index())
summary["readiness_pct"] = (summary["ready"] / summary["invoices"] * 100).round(1)
summary.to_csv(OUT / "einvoice_readiness_summary.csv", index=False)

print("\nE-invoicing readiness check (simplified project checklist, not the official FTA schema)\n")
print(f"  Invoices checked:   {len(inv):,}")
print(f"  Ready (pass all):   {inv['ready'].sum():,}  ({inv['ready'].mean() * 100:.1f}%)")
print(f"  Not ready:          {(~inv['ready']).sum():,}  (AED {fails['total_aed'].sum():,.0f})\n")
for k, v in reason_map.items():
    print(f"  {v:<45}{int(inv[k].sum()):>6,}")
print("\nReadiness by branch:")
print((inv.groupby("branch")["ready"].mean() * 100).round(1).to_string())
