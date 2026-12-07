"""
03_reconcile.py
---------------
Receipt reconciliation for the SIMULATED trading company.
Matches every bank credit to open invoices, the way a credit-control team does it,
and lists everything that could not be matched.

Matching rules, tried in order for each bank receipt (oldest first):
  1. INVOICE_REF  : invoice number found in the bank description
  2. EXACT_AMOUNT : same customer, amount equals one open invoice balance
  3. COMBINED     : same customer, amount equals the sum of several open invoices
  4. FIFO         : same customer, amount allocated to oldest open invoices (partial / on-account)
  5. UNIDENTIFIED : customer not recognised -> exception
Returned cheques reverse the receipt they belonged to and put the customer on a PDC watch list.

Inputs : ../data/clean (customers, customer_id_map, invoices, bank_transactions)
Outputs: ../outputs/recon_allocations.csv     one row per receipt -> invoice allocation
         ../outputs/recon_invoice_status.csv  balance, status and aging for every invoice
         ../outputs/recon_summary.csv         match rate by method (count and AED)
         ../outputs/exceptions/recon_exceptions.csv
         ../outputs/exceptions/pdc_watchlist.csv

Run from the project folder:
  py python/03_reconcile.py
"""

from pathlib import Path
import pandas as pd
from rapidfuzz import process, fuzz

ROOT = Path(__file__).resolve().parents[1]
CLEAN = ROOT / "data" / "clean"
OUT = ROOT / "outputs"
EXC = OUT / "exceptions"
EXC.mkdir(parents=True, exist_ok=True)
AS_OF = pd.Timestamp("2026-11-30")
TOL = 0.01  # AED tolerance for "equal" amounts


def norm_name(s: pd.Series) -> pd.Series:
    s = s.fillna("").str.upper().str.replace(r"[^A-Z0-9 ]", " ", regex=True)
    s = s.str.replace(r"\bCONT\b", "CONTRACTING", regex=True)
    s = s.str.replace(r"\bTRDG\b", "TRADING", regex=True)
    s = s.str.replace(r"\b(L L C|LLC|CO)\b", " ", regex=True)
    return s.str.split().str.join(" ")


# ---------------------------------------------------------------------------
# Load
# ---------------------------------------------------------------------------
inv = pd.read_csv(CLEAN / "invoices.csv", parse_dates=["invoice_date", "due_date"])
bank = pd.read_csv(CLEAN / "bank_transactions.csv", parse_dates=["value_date"],
                   dtype={"cheque_no": str})
idmap = pd.read_csv(CLEAN / "customer_id_map.csv")
customers = pd.read_csv(CLEAN / "customers.csv", dtype={"trn": str})

inv["balance"] = inv["total_aed"].round(2)
inv = inv.set_index("invoice_no")

# ---------------------------------------------------------------------------
# Identify the customer behind each bank line (bank names are truncated to 30 chars)
# ---------------------------------------------------------------------------
idmap["key"] = norm_name(idmap["customer_name"])
choices = dict(zip(idmap.index, idmap["key"]))
cache = {}


def find_customer(payer: str):
    key = norm_name(pd.Series([payer])).iloc[0]
    if not key:
        return None, 0
    if key not in cache:
        # compare against the same length of each name, because the bank cuts names short
        trimmed = {i: k[:len(key)] for i, k in choices.items()}
        m = process.extractOne(key, trimmed, scorer=fuzz.ratio)
        cache[key] = (idmap.loc[m[2], "master_customer_id"], m[1]) if m and m[1] >= 90 else (None, m[1] if m else 0)
    return cache[key]


bank[["customer_id", "name_score"]] = bank["payer_text"].apply(lambda p: pd.Series(find_customer(p)))
# cheques: the returned-cheque line has no payer name, so take it from the deposit with the same cheque no
chq_cust = bank[bank["txn_type"] != "returned_cheque"].dropna(subset=["cheque_no"]).set_index("cheque_no")["customer_id"]
mask = bank["txn_type"] == "returned_cheque"
bank.loc[mask, "customer_id"] = bank.loc[mask, "cheque_no"].map(chq_cust)

# ---------------------------------------------------------------------------
# Matching (plain Python dicts for speed; amounts handled in cents to avoid rounding errors)
# ---------------------------------------------------------------------------
alloc, exceptions, watch = [], [], []
bal = {n: int(round(b * 100)) for n, b in inv["balance"].items()}       # open balance in cents
by_cust = {}                                                            # customer -> [(due, date, inv_no)]
for n, r in inv.sort_values("due_date").iterrows():
    by_cust.setdefault(r["customer_id"], []).append((r["due_date"], r["invoice_date"], n))
inv_cust = inv["customer_id"].to_dict()


def open_invoices(cid, upto):
    return [n for due, d, n in by_cust.get(cid, []) if bal[n] > 0 and d <= upto]


def allocate(txn, invoice_no, cents, method):
    bal[invoice_no] -= cents
    alloc.append({"txn_id": txn["txn_id"], "value_date": txn["value_date"], "invoice_no": invoice_no,
                  "customer_id": inv_cust[invoice_no], "amount_aed": cents / 100,
                  "method": method, "cheque_no": txn["cheque_no"]})


def subset_sum(items, target):
    """Meet-in-the-middle search: which 2+ invoices add up exactly to the receipt?"""
    half = len(items) // 2
    a, b = items[:half], items[half:]

    def sums(part):
        out = {}
        for mask in range(1 << len(part)):
            tot = sum(part[i][1] for i in range(len(part)) if mask >> i & 1)
            if tot <= target:
                out.setdefault(tot, mask)
        return out

    sa, sb = sums(a), sums(b)
    for tot, ma in sa.items():
        mb = sb.get(target - tot)
        if mb is not None:
            chosen = [a[i][0] for i in range(len(a)) if ma >> i & 1] + \
                     [b[i][0] for i in range(len(b)) if mb >> i & 1]
            if len(chosen) >= 2:
                return chosen
    return None


for t in bank.sort_values(["value_date", "txn_id"]).to_dict("records"):
    cents = int(round(t["amount_aed"] * 100))
    cid = t["customer_id"]

    # returned cheque: reverse whatever that cheque paid
    if t["txn_type"] == "returned_cheque":
        paid = [a for a in alloc if a["cheque_no"] == t["cheque_no"] and a["method"] != "REVERSAL"]
        for a in paid:
            bal[a["invoice_no"]] += int(round(a["amount_aed"] * 100))
            alloc.append({**a, "txn_id": t["txn_id"], "value_date": t["value_date"],
                          "amount_aed": -a["amount_aed"], "method": "REVERSAL"})
        watch.append({"customer_id": cid, "cheque_no": t["cheque_no"], "amount_aed": -cents / 100,
                      "returned_on": t["value_date"]})
        exceptions.append({"txn_id": t["txn_id"], "value_date": t["value_date"], "customer_id": cid,
                           "amount_aed": cents / 100, "type": "RETURNED_CHEQUE",
                           "detail": f"Cheque {t['cheque_no']} returned; receipt reversed"})
        continue

    # rule 5: unknown customer
    if pd.isna(cid):
        exceptions.append({"txn_id": t["txn_id"], "value_date": t["value_date"], "customer_id": None,
                           "amount_aed": cents / 100, "type": "UNIDENTIFIED",
                           "detail": f"Payer not recognised: {t['payer_text']}"})
        continue

    remaining = cents
    # rule 1: invoice number in the description
    ref = t["invoice_no_found"]
    if isinstance(ref, str) and ref in bal and bal[ref] > 0:
        take = min(remaining, bal[ref])
        allocate(t, ref, take, "INVOICE_REF")
        remaining -= take
        if remaining <= 0:
            continue

    cand = open_invoices(cid, t["value_date"])
    if not cand:
        exceptions.append({"txn_id": t["txn_id"], "value_date": t["value_date"], "customer_id": cid,
                           "amount_aed": remaining / 100, "type": "UNAPPLIED_CASH",
                           "detail": "Customer has no open invoices; held on account"})
        continue

    # rule 2: exact amount of one open invoice (oldest due first)
    exact = next((n for n in cand if bal[n] == remaining), None)
    if exact:
        allocate(t, exact, remaining, "EXACT_AMOUNT")
        continue

    # rule 3: combined payment = exact sum of several open invoices (search the 24 oldest)
    combo = subset_sum([(n, bal[n]) for n in cand[:24]], remaining)
    if combo:
        for n in combo:
            allocate(t, n, bal[n], "COMBINED")
        continue

    # rule 4: FIFO - oldest invoices first
    for n in cand:
        if remaining <= 0:
            break
        take = min(remaining, bal[n])
        allocate(t, n, take, "FIFO")
        remaining -= take
    if remaining > 0:
        exceptions.append({"txn_id": t["txn_id"], "value_date": t["value_date"], "customer_id": cid,
                           "amount_aed": remaining / 100, "type": "UNAPPLIED_CASH",
                           "detail": "Paid more than open invoices; held on account"})

inv["balance"] = pd.Series(bal) / 100

# ---------------------------------------------------------------------------
# Outputs
# ---------------------------------------------------------------------------
alloc_df = pd.DataFrame(alloc)
alloc_df.to_csv(OUT / "recon_allocations.csv", index=False)
exc_df = pd.DataFrame(exceptions)
exc_df.to_csv(EXC / "recon_exceptions.csv", index=False)
watch_df = pd.DataFrame(watch)
if not watch_df.empty:
    watch_df = watch_df.merge(customers[["customer_id", "customer_name", "salesman_id"]], on="customer_id", how="left")
watch_df.to_csv(EXC / "pdc_watchlist.csv", index=False)

# invoice status + aging as of month end
st = inv.reset_index()
st["paid_aed"] = (st["total_aed"] - st["balance"]).round(2)
st["status"] = "OPEN"
st.loc[st["balance"] <= TOL, "status"] = "PAID"
st.loc[(st["balance"] > TOL) & (st["paid_aed"] > TOL), "status"] = "PART_PAID"
st["days_overdue"] = (AS_OF - st["due_date"]).dt.days.clip(lower=0)
st.loc[st["status"] == "PAID", "days_overdue"] = 0
bins = [-1, 0, 30, 60, 90, 10_000]
labels = ["Current", "1-30", "31-60", "61-90", "90+"]
st["aging_bucket"] = pd.cut(st["days_overdue"], bins=bins, labels=labels).astype(str)
st.loc[st["status"] == "PAID", "aging_bucket"] = "Paid"
st.to_csv(OUT / "recon_invoice_status.csv", index=False)

# summary
receipts = bank[bank["amount_aed"] > 0]
pos = alloc_df[alloc_df["method"] != "REVERSAL"]
summary = (pos.groupby("method").agg(allocations=("txn_id", "count"),
                                     receipts=("txn_id", "nunique"),
                                     amount_aed=("amount_aed", "sum")).reset_index())
summary["share_of_receipts_aed_pct"] = (summary["amount_aed"] / receipts["amount_aed"].sum() * 100).round(1)
summary.to_csv(OUT / "recon_summary.csv", index=False)

auto_aed = pos["amount_aed"].sum()
print("\nReconciliation complete (as of", AS_OF.date(), ")\n")
print(summary.to_string(index=False))
print(f"\n  Bank receipts:            {len(receipts):,}  (AED {receipts['amount_aed'].sum():,.0f})")
print(f"  Auto-matched value:       AED {auto_aed:,.0f}  ({auto_aed / receipts['amount_aed'].sum() * 100:.1f}%)")
if not exc_df.empty:
    print("\nExceptions:")
    print(exc_df.groupby("type")["amount_aed"].agg(["count", "sum"]).round(0).to_string())
open_ar = st[st["status"] != "PAID"]
print(f"\n  Open AR: AED {open_ar['balance'].sum():,.0f} across {len(open_ar):,} invoices")
print(st[st["status"] != "PAID"].groupby("aging_bucket")["balance"].sum().round(0).to_string())
