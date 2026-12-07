"""
01_generate_data.py
-------------------
Generates SIMULATED data for a fictional Sharjah building-materials trading company.
All companies, people, TRNs and transactions are invented. Nothing here is real data.

Outputs (written to ../data/raw/):
  Master data : customers.csv, products.csv, suppliers.csv, salesmen.csv, budget.csv, calendar.csv
  Exports     : erp_sales.csv, bank_statement.csv, crm_salesman.xlsx
  Stock       : stock_movements.csv, purchase_orders.csv
  Answer key  : planted_issues_log.csv  (every data problem planted on purpose, with counts)

Run from the project folder:
  py python/01_generate_data.py
"""

from pathlib import Path
import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Settings - change these if you like
# ---------------------------------------------------------------------------
COMPANY_NAME = "Qamar Building Supplies Trading LLC (simulated)"
SEED = 42
START = pd.Timestamp("2025-06-01")
END = pd.Timestamp("2026-11-30")
N_CUSTOMERS = 300
N_PRODUCTS = 150
N_SUPPLIERS = 20
VAT_RATE = 0.05

rng = np.random.default_rng(SEED)
ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
RAW.mkdir(parents=True, exist_ok=True)

issues = []  # answer key of planted problems


def log_issue(issue, file, count, how_to_detect):
    issues.append({"issue": issue, "file": file, "rows_affected": int(count),
                   "how_to_detect": how_to_detect})


# ---------------------------------------------------------------------------
# 1. Calendar (UAE weekend Sat-Sun since 2022; trading firm works Sat half-day,
#    closed Sunday). Ramadan and holiday dates are approximate.
# ---------------------------------------------------------------------------
RAMADAN = [("2026-02-18", "2026-03-19")]  # Ramadan 2025 (Mar) falls before START
PUBLIC_HOLIDAYS = [
    "2025-06-05", "2025-06-06", "2025-06-07", "2025-06-08",  # Arafat + Eid al-Adha (approx)
    "2025-06-26",                                            # Hijri New Year (approx)
    "2025-09-04",                                            # Prophet's Birthday (approx)
    "2025-12-01", "2025-12-02", "2025-12-03",                # Commemoration + National Day
    "2026-01-01",
    "2026-03-20", "2026-03-21", "2026-03-22",                # Eid al-Fitr (approx)
    "2026-05-26", "2026-05-27", "2026-05-28", "2026-05-29",  # Arafat + Eid al-Adha (approx)
    "2026-06-16",                                            # Hijri New Year (approx)
    "2026-08-25",                                            # Prophet's Birthday (approx)
]
cal = pd.DataFrame({"date": pd.date_range(START, END, freq="D")})
cal["month"] = cal["date"].dt.to_period("M").astype(str)
cal["quarter"] = cal["date"].dt.year.astype(str) + "-Q" + cal["date"].dt.quarter.astype(str)
cal["weekday"] = cal["date"].dt.day_name()
cal["is_ramadan"] = False
for a, b in RAMADAN:
    cal.loc[cal["date"].between(a, b), "is_ramadan"] = True
cal["is_uae_public_holiday"] = cal["date"].isin(pd.to_datetime(PUBLIC_HOLIDAYS))
cal["is_summer_peak"] = cal["date"].dt.month.isin([7, 8])
cal["is_trading_day"] = (cal["weekday"] != "Sunday") & (~cal["is_uae_public_holiday"])
cal.to_csv(RAW / "calendar.csv", index=False)

# ---------------------------------------------------------------------------
# 2. Branches, salesmen, suppliers
# ---------------------------------------------------------------------------
BRANCHES = ["Sharjah - Industrial Area", "Dubai - Al Quoz", "Ajman"]
salesmen = pd.DataFrame({
    "salesman_id": [f"S{i:02d}" for i in range(1, 9)],
    "salesman_name": ["Rashid Khan", "Anil Menon", "Omar Haddad", "Faisal Iqbal",
                      "Joseph Varghese", "Tariq Saeed", "Suresh Pillai", "Bilal Ahmed"],
    "branch": [BRANCHES[0]] * 3 + [BRANCHES[1]] * 3 + [BRANCHES[2]] * 2,
})
salesmen["monthly_target_aed"] = [760000, 700000, 640000, 820000, 720000, 660000, 600000, 560000]
salesmen["commission_rate_note"] = "slab: <80%=0, 80-100%=1%, >100%=1.5% of collected"
salesmen.to_csv(RAW / "salesmen.csv", index=False)

sup_countries = rng.choice(["UAE", "China", "India", "Turkey"], N_SUPPLIERS, p=[0.35, 0.3, 0.25, 0.1])
lead = {"UAE": (3, 10), "China": (35, 60), "India": (20, 35), "Turkey": (25, 40)}
suppliers = pd.DataFrame({
    "supplier_id": [f"SUP{i:03d}" for i in range(1, N_SUPPLIERS + 1)],
    "supplier_name": [f"Supplier {i:02d} ({c})" for i, c in enumerate(sup_countries, 1)],
    "country": sup_countries,
    "lead_time_days": [int(rng.integers(*lead[c])) for c in sup_countries],
})
suppliers.to_csv(RAW / "suppliers.csv", index=False)

# ---------------------------------------------------------------------------
# 3. Products
# ---------------------------------------------------------------------------
CATS = {  # category: (english items, arabic word, unit, cost range AED, margin range)
    "Cement & Aggregates": (["OPC Cement 50kg", "White Cement 40kg", "Sand Washed 1T", "Aggregate 20mm 1T",
                             "Tile Adhesive 20kg", "Ready Plaster 25kg"], "اسمنت", "bag", (12, 180), (0.08, 0.15)),
    "Steel & Rebar": (["Rebar 10mm 12m", "Rebar 12mm 12m", "Rebar 16mm 12m", "Binding Wire 20kg",
                       "MS Angle 50x50", "GI Sheet 1.2mm"], "حديد", "pc", (25, 260), (0.05, 0.10)),
    "Tiles & Ceramics": (["Porcelain Tile 60x60", "Ceramic Wall Tile 30x60", "Granite Tile 60x60",
                          "Tile Grout 5kg", "Mosaic Sheet"], "بلاط", "sqm", (18, 120), (0.20, 0.35)),
    "Paints & Coatings": (["Emulsion Paint 18L", "Enamel Paint 3.6L", "Primer 18L",
                           "Waterproofing 20kg", "Putty 20kg"], "دهان", "can", (35, 420), (0.18, 0.30)),
    "Plumbing": (["UPVC Pipe 110mm", "PPR Pipe 25mm", "Ball Valve 1in", "Water Heater 50L",
                  "WC Set", "Mixer Tap"], "سباكة", "pc", (8, 650), (0.20, 0.35)),
    "Electrical": (["Cable 2.5mm 100m", "Cable 4mm 100m", "MCB 32A", "LED Panel 60x60",
                    "Switch Socket 13A", "Conduit 20mm"], "كهرباء", "pc", (6, 480), (0.18, 0.32)),
}
rows = []
cat_names = list(CATS.keys())
for i in range(N_PRODUCTS):
    cat = cat_names[i % len(cat_names)]
    items, ar, unit, (lo, hi), (mlo, mhi) = CATS[cat]
    base = items[(i // len(cat_names)) % len(items)]
    brand = rng.choice(["Prime", "GulfLine", "Emirates Pro", "BuildMax", "Falcon", "Oasis"])
    cost = round(float(rng.uniform(lo, hi)), 2)
    price = round(cost * (1 + float(rng.uniform(mlo, mhi))), 2)
    sup = suppliers.sample(1, random_state=int(rng.integers(1e9))).iloc[0]
    rows.append({
        "sku": f"SKU{i + 1:04d}",
        "item_name_en": f"{brand} {base}",
        "item_name_ar": f"{ar} - {brand}",
        "category": cat, "brand": brand, "unit": unit,
        "unit_cost_aed": cost, "list_price_aed": price,
        "reorder_level": int(rng.integers(20, 200)),
        "supplier_id": sup["supplier_id"], "lead_time_days": int(sup["lead_time_days"]),
    })
products = pd.DataFrame(rows)
# popularity: a few SKUs sell a lot, some almost never (future dead stock)
popularity = rng.lognormal(0, 1.0, N_PRODUCTS)
dead_skus = rng.choice(N_PRODUCTS, 12, replace=False)
popularity[dead_skus] = 0.0
products["_pop"] = popularity / popularity.sum()
products.drop(columns="_pop").to_csv(RAW / "products.csv", index=False)

# ---------------------------------------------------------------------------
# 4. Customers
# ---------------------------------------------------------------------------
P1 = ["Al Waha", "Golden Sands", "Blue Gulf", "Desert Rose", "Al Mizan", "Palm Coast", "Silver Line",
      "Al Fajr", "Horizon", "Sea Breeze", "Al Reem", "Crescent", "Al Safa", "Emirates Star", "Royal Arch",
      "Al Bustan", "Green Valley", "Pearl Bay", "Skyline", "Al Hamra", "Union", "Bright Way", "Al Manar",
      "Coral", "Summit", "Al Nakheel", "Gateway", "Al Rawda", "Twin Towers", "Metro"]
P2 = {"contractor": ["Contracting LLC", "Building Contracting LLC", "Technical Services LLC",
                     "General Contracting Co."],
      "retailer": ["Building Materials Trading", "Hardware Trading LLC", "Sanitary Ware Trading"],
      "project": ["Real Estate Development", "Projects LLC", "Facilities Management LLC"]}
EMIRATES = ["Sharjah", "Dubai", "Ajman", "Abu Dhabi", "Umm Al Quwain", "Ras Al Khaimah", "Fujairah"]
used, cust = set(), []
i = 0
while len(cust) < N_CUSTOMERS:
    ctype = rng.choice(["contractor", "retailer", "project"], p=[0.6, 0.3, 0.1])
    name = f"{rng.choice(P1)} {rng.choice(P2[ctype])}"
    if name in used:
        continue
    used.add(name)
    i += 1
    branch = rng.choice(BRANCHES, p=[0.45, 0.35, 0.20])
    sm = salesmen[salesmen["branch"] == branch].sample(1, random_state=int(rng.integers(1e9))).iloc[0]
    terms = int(rng.choice([0, 30, 60, 90], p=[0.1, 0.35, 0.35, 0.2]))
    cust.append({
        "customer_id": f"C{i:04d}", "customer_name": name,
        "trn": "100" + "".join(map(str, rng.integers(0, 10, 12))),
        "emirate": rng.choice(EMIRATES, p=[0.35, 0.3, 0.12, 0.1, 0.05, 0.05, 0.03]),
        "customer_type": ctype,
        "credit_limit_aed": int(rng.choice([50000, 100000, 250000, 500000, 1000000],
                                           p=[0.25, 0.3, 0.25, 0.15, 0.05])) if terms else 0,
        "payment_terms_days": terms,
        "salesman_id": sm["salesman_id"], "branch": branch,
        # hidden behaviour (not exported): how late this customer pays
        "_pay_delay_mean": float(rng.choice([5, 15, 35, 80], p=[0.35, 0.35, 0.2, 0.1])),
        "_size": float(rng.lognormal(0, 1)),
    })
customers = pd.DataFrame(cust)

# Planted: duplicate customer records (same company, second record with a variant name)
dup_src = customers.sample(12, random_state=SEED)
dups = dup_src.copy()
dups["customer_id"] = [f"C{N_CUSTOMERS + k + 1:04d}" for k in range(len(dups))]
dups["customer_name"] = (dups["customer_name"].str.upper()
                         .str.replace("CONTRACTING", "CONT.", regex=False)
                         .str.replace(" LLC", "", regex=False)
                         .str.replace("TRADING", "TRDG", regex=False))
customers = pd.concat([customers, dups], ignore_index=True)
log_issue("Duplicate customer records (variant names, same TRN)", "customers.csv / erp_sales.csv",
          len(dups), "Same TRN on two customer_ids; fuzzy name match")
customers.drop(columns=["_pay_delay_mean", "_size"]).to_csv(RAW / "customers.csv", index=False)

# ---------------------------------------------------------------------------
# 5. Budget (by month x branch x category)
# ---------------------------------------------------------------------------
months = cal["month"].unique()
season = {1: 1.10, 2: 1.0, 3: 0.85, 4: 1.0, 5: 1.0, 6: 0.95, 7: 0.75, 8: 0.75,
          9: 0.95, 10: 1.10, 11: 1.15, 12: 1.05}
branch_base = {BRANCHES[0]: 2_300_000, BRANCHES[1]: 1_750_000, BRANCHES[2]: 900_000}
cat_share = {"Cement & Aggregates": 0.22, "Steel & Rebar": 0.25, "Tiles & Ceramics": 0.16,
             "Paints & Coatings": 0.12, "Plumbing": 0.13, "Electrical": 0.12}
bud = []
for m in months:
    mn = int(m[-2:])
    growth = 1.08 if m >= "2026-01" else 1.0
    for b, base in branch_base.items():
        for c, s in cat_share.items():
            bud.append({"month": m, "branch": b, "category": c,
                        "budget_sales_aed": round(base * s * season[mn] * growth, -2)})
pd.DataFrame(bud).to_csv(RAW / "budget.csv", index=False)

# ---------------------------------------------------------------------------
# 6. ERP sales (invoice lines)
# ---------------------------------------------------------------------------
cust_w = customers["_size"].values / customers["_size"].sum()
inv_rows, inv_no = [], 10000
trading = cal[cal["is_trading_day"]].copy()
for _, d in trading.iterrows():
    factor = 1.0
    if d["is_ramadan"]:
        factor *= 0.7
    if d["is_summer_peak"]:
        factor *= 0.75
    if d["date"].month in (10, 11, 12, 1):
        factor *= 1.15
    if d["weekday"] == "Saturday":
        factor *= 0.5
    if d["date"] >= pd.Timestamp("2026-01-01"):
        factor *= 1.06  # growth year
    n_inv = rng.poisson(16 * factor)
    for _ in range(n_inv):
        inv_no += 1
        c = customers.iloc[rng.choice(len(customers), p=cust_w)]
        branch = c["branch"]
        delivery = d["date"]
        inv_date = delivery
        n_lines = int(rng.integers(1, 7))
        skus = rng.choice(N_PRODUCTS, n_lines, replace=False, p=products["_pop"].values)
        for s in skus:
            p = products.iloc[s]
            qty = int(max(1, rng.lognormal(2.5, 1.0)))
            disc = float(rng.choice([0, 0, 0, 2.5, 5, 7.5, 10]))
            unit_price = p["list_price_aed"]
            net = round(qty * unit_price * (1 - disc / 100), 2)
            vat = round(net * VAT_RATE, 2)
            inv_rows.append({
                "invoice_no": f"INV-{inv_no}", "invoice_date": inv_date, "delivery_date": delivery,
                "branch": branch, "customer_id": c["customer_id"], "customer_name": c["customer_name"],
                "trn": c["trn"], "sku": p["sku"], "item_name": p["item_name_en"], "qty": qty,
                "unit_price": unit_price, "discount_pct": disc, "net_aed": net, "vat_aed": vat,
                "total_aed": round(net + vat, 2), "salesman_id": c["salesman_id"],
                "due_date": inv_date + pd.Timedelta(days=int(c["payment_terms_days"])),
            })
erp = pd.DataFrame(inv_rows)

# --- Planted problems in ERP ---
n = len(erp)
# (a) missing buyer TRN
idx = erp.sample(frac=0.02, random_state=1).index
erp.loc[idx, "trn"] = ""
log_issue("Missing buyer TRN", "erp_sales.csv", len(idx), "trn blank")
# (b) wrong-length TRN
idx = erp.drop(idx).sample(frac=0.01, random_state=2).index
erp.loc[idx, "trn"] = erp.loc[idx, "trn"].str[:13]
log_issue("Wrong-length TRN (13 digits instead of 15)", "erp_sales.csv", len(idx), "len(trn) != 15")
# (c) VAT not equal to 5%
idx = erp.sample(frac=0.01, random_state=3).index
erp.loc[idx, "vat_aed"] = (erp.loc[idx, "net_aed"] * rng.choice([0.0, 0.04, 0.06], len(idx))).round(2)
erp.loc[idx, "total_aed"] = (erp.loc[idx, "net_aed"] + erp.loc[idx, "vat_aed"]).round(2)
log_issue("VAT not 5% of net", "erp_sales.csv", len(idx), "abs(vat - net*0.05) > 0.01")
# (d) invoice issued late (>14 business days after delivery)
inv_list = erp["invoice_no"].unique()
eligible = erp.loc[erp["delivery_date"] <= END - pd.Timedelta(days=45), "invoice_no"].unique()
late = rng.choice(eligible, int(len(inv_list) * 0.02), replace=False)
late_days = {k: int(rng.integers(26, 45)) for k in late}  # 26+ calendar days = 15+ business days
mask = erp["invoice_no"].isin(late)
erp.loc[mask, "invoice_date"] = erp.loc[mask].apply(
    lambda r: r["delivery_date"] + pd.Timedelta(days=late_days[r["invoice_no"]]), axis=1)
log_issue("Invoices issued >14 business days after delivery", "erp_sales.csv", len(late),
          "business days between delivery_date and invoice_date > 14")
# (e) negative / zero quantity
idx = erp.sample(frac=0.003, random_state=4).index
erp.loc[idx, "qty"] = rng.choice([0, -1, -5], len(idx))
erp.loc[idx, "net_aed"] = (erp.loc[idx, "qty"] * erp.loc[idx, "unit_price"]).round(2)
erp.loc[idx, "vat_aed"] = (erp.loc[idx, "net_aed"] * VAT_RATE).round(2)
erp.loc[idx, "total_aed"] = (erp.loc[idx, "net_aed"] + erp.loc[idx, "vat_aed"]).round(2)
log_issue("Zero or negative quantity", "erp_sales.csv", len(idx), "qty <= 0")
# (f) missing SKU
idx = erp.sample(frac=0.003, random_state=5).index
erp.loc[idx, "sku"] = ""
log_issue("Missing SKU", "erp_sales.csv", len(idx), "sku blank")
# (g) exact duplicate lines (export glitch)
dup_lines = erp.sample(frac=0.01, random_state=6)
erp = pd.concat([erp, dup_lines]).sort_values(["invoice_date", "invoice_no"]).reset_index(drop=True)
log_issue("Exact duplicate invoice lines", "erp_sales.csv", len(dup_lines), "df.duplicated()")

for col in ["invoice_date", "delivery_date", "due_date"]:
    erp[col] = pd.to_datetime(erp[col]).dt.strftime("%Y-%m-%d")
erp.to_csv(RAW / "erp_sales.csv", index=False)

# ---------------------------------------------------------------------------
# 7. Payments -> bank statement (+ PDCs)
# ---------------------------------------------------------------------------
valid = erp.drop_duplicates()
valid = valid[(valid["sku"] != "") & (valid["qty"] > 0)]
clean_inv = (valid
             .groupby("invoice_no")
             .agg(customer_id=("customer_id", "first"), customer_name=("customer_name", "first"),
                  invoice_date=("invoice_date", "first"), due_date=("due_date", "first"),
                  total_aed=("total_aed", "sum"))
             .reset_index())
clean_inv["due_date"] = pd.to_datetime(clean_inv["due_date"])
cmap = customers.set_index("customer_id")

bank, pdc_register = [], []
chq_no = 500000
pending_combine = {}
for _, inv in clean_inv.iterrows():
    c = cmap.loc[inv["customer_id"]]
    if rng.random() < 0.04:  # never paid (bad debt / still disputed)
        continue
    delay = int(max(0, rng.normal(c["_pay_delay_mean"], c["_pay_delay_mean"] * 0.4)))
    pay_date = inv["due_date"] + pd.Timedelta(days=delay)
    if pay_date > END:
        continue  # still open at month end
    amount = inv["total_aed"]
    partial = rng.random() < 0.06
    if partial:
        amount = round(amount * float(rng.uniform(0.3, 0.8)), 2)
    mode = rng.choice(["transfer", "pdc", "cash_deposit"], p=[0.6, 0.3, 0.1]) \
        if c["customer_type"] == "contractor" else rng.choice(["transfer", "cash_deposit"], p=[0.85, 0.15])
    # combined payments: some customers pay several invoices in one transfer
    if mode == "transfer" and rng.random() < 0.15 and not partial:
        key = (inv["customer_id"], pay_date.to_period("M"))
        pending_combine.setdefault(key, []).append((inv["invoice_no"], amount, pay_date))
        continue
    ref_has_inv = rng.random() < 0.55
    payer = c["customer_name"].upper()[:30]
    if mode == "pdc":
        chq_no += 1
        returned = rng.random() < 0.03
        received = pay_date - pd.Timedelta(days=int(rng.integers(30, 90)))
        pdc_register.append({"salesman_id": c["salesman_id"], "customer": c["customer_name"],
                             "invoice_no": inv["invoice_no"], "cheque_no": chq_no, "amount": amount,
                             "cheque_date": pay_date, "received_date": max(received, START)})
        bank.append({"value_date": pay_date, "description": f"CHQ DEP {chq_no} {payer}",
                     "amount_aed": amount, "reference": f"CHQ{chq_no}", "cheque_no": chq_no,
                     "cheque_status": "returned" if returned else "cleared"})
        if returned:
            bank.append({"value_date": pay_date + pd.Timedelta(days=2),
                         "description": f"RETURNED CHQ {chq_no} INSUFFICIENT FUNDS",
                         "amount_aed": -amount, "reference": f"RTN{chq_no}", "cheque_no": chq_no,
                         "cheque_status": "returned"})
    else:
        desc = (f"TRF FROM {payer} INV {inv['invoice_no'].split('-')[1]}" if ref_has_inv
                else f"TRF FROM {payer}") if mode == "transfer" else f"CASH DEP {payer[:15]}"
        bank.append({"value_date": pay_date, "description": desc, "amount_aed": amount,
                     "reference": f"FT{int(rng.integers(1e8, 1e9))}", "cheque_no": "",
                     "cheque_status": ""})

for (cid, _), items in pending_combine.items():
    c = cmap.loc[cid]
    total = round(sum(a for _, a, _ in items), 2)
    date = max(d for _, _, d in items)
    label = " MULTIPLE INV" if len(items) > 1 else ""
    bank.append({"value_date": date, "description": f"TRF FROM {c['customer_name'].upper()[:30]}{label}",
                 "amount_aed": total, "reference": f"FT{int(rng.integers(1e8, 1e9))}",
                 "cheque_no": "", "cheque_status": ""})
bank = pd.DataFrame(bank).sort_values("value_date").reset_index(drop=True)
bank["value_date"] = pd.to_datetime(bank["value_date"]).dt.strftime("%Y-%m-%d")

log_issue("Bank receipts with no invoice number in description", "bank_statement.csv",
          (~bank["description"].str.contains(r"INV \d", regex=True)).sum(),
          "Match on customer + amount + date window")
log_issue("Combined payments (one transfer for several invoices)", "bank_statement.csv",
          bank["description"].str.contains("MULTIPLE INV").sum(), "Amount equals sum of open invoices")
log_issue("Returned (bounced) PDCs", "bank_statement.csv",
          bank["description"].str.startswith("RETURNED CHQ").sum(), "Negative RETURNED CHQ row; reverse the receipt")
bank.to_csv(RAW / "bank_statement.csv", index=False)

# ---------------------------------------------------------------------------
# 8. Salesman CRM workbook (typed by hand -> messy)
# ---------------------------------------------------------------------------
DATE_FORMATS = ["%d/%m/%Y", "%m-%d-%y", "%d-%b-%Y", "%Y.%m.%d", "%d %B %Y"]
inv_head = clean_inv.merge(customers[["customer_id", "salesman_id"]], on="customer_id")
pdc_df = pd.DataFrame(pdc_register)
messy_dates = 0
bad_status = 0
with pd.ExcelWriter(RAW / "crm_salesman.xlsx", engine="openpyxl") as xw:
    for _, sm in salesmen.iterrows():
        won = inv_head[inv_head["salesman_id"] == sm["salesman_id"]].sample(frac=0.35, random_state=7)
        rows = []
        for _, r in won.iterrows():
            rows.append({"date": pd.Timestamp(r["invoice_date"]) - pd.Timedelta(days=int(rng.integers(2, 15))),
                         "customer": r["customer_name"], "quoted_amount": round(r["total_aed"] * 1.03, 0),
                         "status": "Won", "invoice_ref": r["invoice_no"]})
        for _ in range(int(len(won) * 0.6)):  # lost / pending quotations
            c = customers[customers["salesman_id"] == sm["salesman_id"]].sample(1).iloc[0]
            rows.append({"date": START + pd.Timedelta(days=int(rng.integers(0, (END - START).days))),
                         "customer": c["customer_name"], "quoted_amount": round(float(rng.lognormal(9, 1)), 0),
                         "status": rng.choice(["Lost", "Pending", "lost", "PENDING"]), "invoice_ref": ""})
        df = pd.DataFrame(rows).sort_values("date").reset_index(drop=True)
        bad_status += int(df["status"].isin(["lost", "PENDING"]).sum())
        df.insert(2, "quotation_no", [f"Q-{sm['salesman_id']}-{k:04d}" for k in range(1, len(df) + 1)])
        # salesmen type customer names their own way
        m = rng.random(len(df)) < 0.25
        df.loc[m, "customer"] = (df.loc[m, "customer"].str.replace(" LLC", "", regex=False)
                                 .str.replace("Contracting", "Cont.", regex=False).str.lower())
        # mixed date formats
        fmts = rng.choice(DATE_FORMATS, len(df), p=[0.5, 0.15, 0.15, 0.1, 0.1])
        messy_dates += int((fmts != "%d/%m/%Y").sum())
        df["date"] = [d.strftime(f) for d, f in zip(df["date"], fmts)]
        # PDCs received by this salesman
        if not pdc_df.empty:
            p = pdc_df[pdc_df["salesman_id"] == sm["salesman_id"]][
                ["received_date", "customer", "cheque_no", "amount", "cheque_date"]].copy()
            p["received_date"] = pd.to_datetime(p["received_date"]).dt.strftime("%d/%m/%Y")
            p["cheque_date"] = pd.to_datetime(p["cheque_date"]).dt.strftime("%d-%m-%Y")
            p.columns = ["PDC received", "PDC customer", "cheque_no", "cheque_amount", "cheque_date"]
        df.to_excel(xw, sheet_name=f"{sm['salesman_id']} {sm['salesman_name'].split()[0]}", index=False)
        if not pdc_df.empty:
            p.to_excel(xw, sheet_name=f"{sm['salesman_id']} PDCs", index=False)
log_issue("Mixed date formats in CRM sheets", "crm_salesman.xlsx", messy_dates, "Standardise to ISO dates")
log_issue("Inconsistent status spelling (Lost/lost, Pending/PENDING)", "crm_salesman.xlsx", bad_status,
          "Normalise case before counting")

# ---------------------------------------------------------------------------
# 9. Stock: purchase orders + movements
# ---------------------------------------------------------------------------
erp_ok = erp.drop_duplicates()
erp_ok = erp_ok[(erp_ok["sku"] != "") & (erp_ok["qty"] > 0)]
sales_daily = (erp_ok.groupby(["delivery_date", "branch", "sku"])["qty"].sum().reset_index())
monthly = (erp_ok.assign(month=erp_ok["delivery_date"].str[:7])
           .groupby(["month", "branch", "sku"])["qty"].sum().reset_index())

po_rows, mov_rows, po_no, n_over = [], [], 7000, 0
prod_idx = products.set_index("sku")
# opening stock (GRN on START) for every SKU in every branch: about 3 months of average sales,
# so stock does not run out while the first purchase orders are in transit
avg_month = monthly.groupby(["branch", "sku"])["qty"].sum() / len(months)
for b in BRANCHES:
    for sku, p in prod_idx.iterrows():
        base = float(avg_month.get((b, sku), 0))
        opening = int(base * 3.5) + int(rng.integers(20, 120)) if p["_pop"] > 0 else int(rng.integers(80, 300))
        mov_rows.append({"date": START.strftime("%Y-%m-%d"), "sku": sku, "branch": b,
                         "movement_type": "OPENING", "qty": opening, "reference": "OPENING-BAL"})
# monthly replenishment POs based on last month's sales (+ a few over-orders)
for m in months[:-1]:
    msales = monthly[monthly["month"] == m]
    for _, r in msales.iterrows():
        p = prod_idx.loc[r["sku"]]
        po_no += 1
        over = 2.5 if rng.random() < 0.03 else 1.0
        n_over += over > 1
        qty = int(r["qty"] * float(rng.uniform(1.0, 1.15)) * over)
        order = pd.Period(m).end_time.normalize()
        expected = order + pd.Timedelta(days=int(p["lead_time_days"]))
        received = expected + pd.Timedelta(days=int(max(0, rng.normal(3, 6))))
        po_rows.append({"po_no": f"PO-{po_no}", "supplier_id": p["supplier_id"], "sku": r["sku"],
                        "branch": r["branch"], "order_date": order.strftime("%Y-%m-%d"),
                        "expected_date": expected.strftime("%Y-%m-%d"),
                        "received_date": received.strftime("%Y-%m-%d") if received <= END else "",
                        "qty": qty, "unit_cost_aed": p["unit_cost_aed"]})
        if received <= END:
            mov_rows.append({"date": received.strftime("%Y-%m-%d"), "sku": r["sku"], "branch": r["branch"],
                             "movement_type": "GRN", "qty": qty, "reference": f"PO-{po_no}"})
for _, r in sales_daily.iterrows():
    mov_rows.append({"date": r["delivery_date"], "sku": r["sku"], "branch": r["branch"],
                     "movement_type": "SALE", "qty": -int(r["qty"]), "reference": "ERP"})
# occasional branch transfers and stock-count adjustments
for _ in range(150):
    sku = rng.choice(products["sku"])
    a, b = rng.choice(BRANCHES, 2, replace=False)
    d = (START + pd.Timedelta(days=int(rng.integers(30, (END - START).days)))).strftime("%Y-%m-%d")
    q = int(rng.integers(5, 60))
    mov_rows += [{"date": d, "sku": sku, "branch": a, "movement_type": "TRANSFER_OUT", "qty": -q, "reference": "TRF"},
                 {"date": d, "sku": sku, "branch": b, "movement_type": "TRANSFER_IN", "qty": q, "reference": "TRF"}]
for _ in range(80):
    d = (START + pd.Timedelta(days=int(rng.integers(30, (END - START).days)))).strftime("%Y-%m-%d")
    mov_rows.append({"date": d, "sku": rng.choice(products["sku"]), "branch": rng.choice(BRANCHES),
                     "movement_type": "ADJUSTMENT", "qty": int(rng.integers(-20, 10)), "reference": "STOCK COUNT"})
pd.DataFrame(po_rows).to_csv(RAW / "purchase_orders.csv", index=False)
movements = pd.DataFrame(mov_rows).sort_values(["date", "sku"]).reset_index(drop=True)
movements.to_csv(RAW / "stock_movements.csv", index=False)
log_issue("Dead-stock SKUs (opening stock, no sales)", "stock_movements.csv", len(dead_skus),
          "No SALE movement in last 180 days")
log_issue("Over-ordered POs (about 2.5x normal)", "purchase_orders.csv",
          n_over, "PO qty far above previous month's sales")

# ---------------------------------------------------------------------------
# 10. Answer key + summary
# ---------------------------------------------------------------------------
pd.DataFrame(issues).to_csv(RAW / "planted_issues_log.csv", index=False)

print(f"\n{COMPANY_NAME} - simulated data generated in {RAW}\n")
summary = {
    "customers.csv": len(customers), "products.csv": len(products), "suppliers.csv": len(suppliers),
    "salesmen.csv": len(salesmen), "budget.csv": len(bud), "calendar.csv": len(cal),
    "erp_sales.csv": len(erp), "invoices (unique)": erp["invoice_no"].nunique(),
    "bank_statement.csv": len(bank), "purchase_orders.csv": len(po_rows),
    "stock_movements.csv": len(movements),
}
for k, v in summary.items():
    print(f"  {k:<24}{v:>8,}")
print(f"\n  Total sales (net, AED):   {erp_ok['net_aed'].sum():,.0f}")
print("\nPlanted issues (answer key: planted_issues_log.csv):")
for it in issues:
    print(f"  - {it['issue']}: {it['rows_affected']:,}")
