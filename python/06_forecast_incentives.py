"""
06_forecast_incentives.py
-------------------------
Day 5 for the SIMULATED trading company:

  A. 3-month sales forecast (Dec 2026 - Feb 2027) by branch.
     Three simple, explainable models are tested on a hold-out period (Sep-Nov 2026),
     and the most accurate one (lowest MAPE) is used for each branch:
       1. SEASONAL_NAIVE_GROWTH : same month last year x recent year-on-year growth
       2. MOVING_AVG_3M         : average of the last 3 months
       3. HOLT_TREND            : Holt's linear trend (statsmodels)
     The company total is the sum of the branch forecasts (bottom-up), so it always adds up.
     Only 18 months of history exist, so a full seasonal model (which needs
     24+ months) is not used. Say this in interviews: it shows judgement.

  B. Incentive cross-check: recalculates one salesman's commission in Python,
     independently of the SQL view vw_salesman_monthly, so the two can be compared.

Outputs: ../outputs/forecast_backtest.csv   accuracy of each model per branch
         ../outputs/mis/forecast.csv        actuals + forecast for Excel / Power BI
         ../outputs/incentive_check.csv     Python commission for every salesman-month

Run from the project folder:
  py python/06_forecast_incentives.py
"""

import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from statsmodels.tsa.holtwinters import Holt

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
CLEAN = ROOT / "data" / "clean"
OUT = ROOT / "outputs"
(OUT / "mis").mkdir(parents=True, exist_ok=True)

HOLDOUT = ["2026-09", "2026-10", "2026-11"]
FUTURE = ["2026-12", "2027-01", "2027-02"]

# ---------------------------------------------------------------------------
# A. Forecast
# ---------------------------------------------------------------------------
sales = pd.read_csv(CLEAN / "sales_lines.csv", parse_dates=["invoice_date"])
sales["month"] = sales["invoice_date"].dt.to_period("M").astype(str)
monthly = sales.groupby(["branch", "month"])["net_aed"].sum().unstack("branch").sort_index()
monthly.loc[:, "All branches"] = monthly.sum(axis=1)


def last_year(m: str) -> str:
    return str(pd.Period(m) - 12)


def seasonal_naive_growth(hist: pd.Series, months: list) -> list:
    # growth = last 3 months vs the same 3 months a year earlier
    recent = hist.index[-3:]
    ly = [last_year(m) for m in recent]
    growth = hist[recent].sum() / hist[ly].sum() if all(m in hist.index for m in ly) else 1.0
    return [hist.get(last_year(m), hist.iloc[-12:].mean()) * growth for m in months]


def moving_avg_3m(hist: pd.Series, months: list) -> list:
    return [hist.iloc[-3:].mean()] * len(months)


def holt_trend(hist: pd.Series, months: list) -> list:
    fit = Holt(hist.values, damped_trend=True, initialization_method="estimated").fit()
    return list(fit.forecast(len(months)))


MODELS = {"SEASONAL_NAIVE_GROWTH": seasonal_naive_growth,
          "MOVING_AVG_3M": moving_avg_3m,
          "HOLT_TREND": holt_trend}


def mape(actual, pred) -> float:
    actual, pred = np.array(actual), np.array(pred)
    return float(np.mean(np.abs(actual - pred) / actual) * 100)


backtest, rows = [], []
for branch in monthly.columns:
    series = monthly[branch]
    train = series[series.index < HOLDOUT[0]]
    actual = series[HOLDOUT]
    scores = {}
    for name, fn in MODELS.items():
        pred = fn(train, HOLDOUT)
        scores[name] = mape(actual, pred)
        backtest.append({"branch": branch, "model": name, "holdout": "Sep-Nov 2026",
                         "mape_pct": round(scores[name], 1),
                         **{f"pred_{m}": round(p) for m, p in zip(HOLDOUT, pred)},
                         **{f"actual_{m}": round(a) for m, a in zip(HOLDOUT, actual)}})
    best = min(scores, key=scores.get)
    future = MODELS[best](series, FUTURE)
    for m, v in series.items():
        rows.append({"month": m, "branch": branch, "type": "Actual", "sales_aed": round(v),
                     "model": "", "model_mape_pct": None})
    for m, v in zip(FUTURE, future):
        rows.append({"month": m, "branch": branch, "type": "Forecast", "sales_aed": round(v),
                     "model": best, "model_mape_pct": round(scores[best], 1)})

# "All branches" forecast = sum of the branch forecasts (bottom-up), so the numbers always add up
fc_tmp = pd.DataFrame(rows)
branch_fc = fc_tmp[(fc_tmp["type"] == "Forecast") & (fc_tmp["branch"] != "All branches")]
total = branch_fc.groupby("month")["sales_aed"].sum()
rows = [r for r in rows if not (r["branch"] == "All branches" and r["type"] == "Forecast")]
for m in FUTURE:
    rows.append({"month": m, "branch": "All branches", "type": "Forecast", "sales_aed": round(total[m]),
                 "model": "BOTTOM_UP (sum of branches)", "model_mape_pct": None})

bt = pd.DataFrame(backtest)
bt.to_csv(OUT / "forecast_backtest.csv", index=False)
fc = pd.DataFrame(rows)
fc.to_csv(OUT / "mis" / "forecast.csv", index=False)

print("\nA. FORECAST - model accuracy on hold-out Sep-Nov 2026 (MAPE, lower is better)\n")
print(bt.pivot(index="branch", columns="model", values="mape_pct").to_string())
print("\nForecast Dec 2026 - Feb 2027 (AED, best model per branch):\n")
print(fc[fc["type"] == "Forecast"].pivot(index="branch", columns="month", values="sales_aed")
      .map(lambda v: f"{v:,.0f}").to_string())
print("\nModel used:", fc[fc["type"] == "Forecast"].groupby("branch")["model"].first().to_dict())

# ---------------------------------------------------------------------------
# B. Incentive cross-check (independent of the SQL view)
# ---------------------------------------------------------------------------
alloc = pd.read_csv(OUT / "recon_allocations.csv", parse_dates=["value_date"])
cust = pd.read_csv(CLEAN / "customers.csv")
sm = pd.read_csv(CLEAN / "salesmen.csv")
alloc = alloc.merge(cust[["customer_id", "salesman_id"]], on="customer_id", how="left")
alloc["month"] = alloc["value_date"].dt.to_period("M").astype(str)
inc = (alloc.groupby(["salesman_id", "month"])["amount_aed"].sum() / 1.05).rename("collected_net_aed").reset_index()
inc = inc.merge(sm[["salesman_id", "salesman_name", "monthly_target_aed"]], on="salesman_id")
inc["achievement_pct"] = (inc["collected_net_aed"] / inc["monthly_target_aed"] * 100).round(1)
inc["commission_rate"] = np.select([inc["achievement_pct"] >= 100, inc["achievement_pct"] >= 80], [0.015, 0.010], 0.0)
inc["commission_aed"] = (inc["collected_net_aed"] * inc["commission_rate"]).round(2)
inc.to_csv(OUT / "incentive_check.csv", index=False)

nov = inc[inc["month"] == "2026-11"].sort_values("achievement_pct", ascending=False)
print("\nB. INCENTIVE CHECK - November 2026, calculated in Python")
print("   Compare with:  SELECT * FROM vw_salesman_monthly WHERE month='2026-11';\n")
print(nov[["salesman_id", "salesman_name", "collected_net_aed", "achievement_pct", "commission_aed"]]
      .to_string(index=False, formatters={"collected_net_aed": "{:,.0f}".format, "commission_aed": "{:,.2f}".format}))
print(f"\n   Total commission Nov 2026: AED {nov['commission_aed'].sum():,.2f}")
