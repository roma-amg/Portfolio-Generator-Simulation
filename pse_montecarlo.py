"""PSE random-weight portfolio backtest: pick on 2021-2025, test on 2026.

Install: pip install pandas numpy matplotlib openpyxl
Run:     python pse_backtest.py ph_stocks vs inflation.xlsx
"""
import sys
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

FILE = sys.argv[1] if len(sys.argv) > 1 else "ph stocks vs inflation.xlsx"
INFLATION = 7.4      # Nov 2026 year-on-year, %
COST = 1.0           # round-trip costs, % (placeholder)
N_BASKETS = 100000
CAPITAL = 100_000      # PHP
MIN_W, MAX_W = 0.02, 0.15
END = "2026-11-30"

# 1. Load prices
px = pd.read_excel(FILE, sheet_name="Prices", index_col=0)
px.index = pd.to_datetime(px.index, format="mixed")
px = px.sort_index().apply(pd.to_numeric, errors="coerce")

# 2. Filter using information up to Dec 2025 only
full = px.ffill()
train = px.loc["2021":"2025"]
test = full.loc["2026-01-01":END]
start = full.loc[:"2025-12-31"].iloc[-1]
ok = train.columns[(train.notna().mean() >= 0.95) & start.notna()]
flat = (train.loc["2025", ok].ffill().diff().iloc[1:] == 0).mean()
ok = ok[flat.to_numpy() <= 0.5]  # drop thinly traded names

rets = train[ok].ffill().pct_change(fill_method=None).fillna(0).to_numpy()
growth = test[ok] / start[ok]
final = growth.iloc[-1].to_numpy()

# 3. Simulate random baskets with random weights
rng = np.random.default_rng(42)


def random_weights(n):
    while True:
        w = MIN_W + (1 - n * MIN_W) * rng.dirichlet(np.full(n, 3.0))
        if w.max() <= MAX_W:
            return w


rows = []
for i in range(N_BASKETS):
    idx = rng.choice(len(ok), rng.integers(10, 21), replace=False)
    w = random_weights(len(idx))
    daily = rets[:, idx] @ w
    rows.append({"basket": i + 1, "n_stocks": len(idx),
                 "sharpe": daily.mean() / daily.std() * np.sqrt(252),  # risk-free = 0
                 "volatility": daily.std() * np.sqrt(252) * 100,
                 "ret_2026": (final[idx] @ w - 1) * 100 - COST,
                 "idx": idx, "w": w})
res = pd.DataFrame(rows)
res["beat"] = res.ret_2026 > INFLATION
res["end_value_php"] = CAPITAL * (1 + res.ret_2026 / 100)
top = res.nlargest(100, "sharpe")
best = res.loc[res.sharpe.idxmax()]
holdings = pd.Series(best.w, index=ok[best.idx]).sort_values()

# 4. Results
print(f"Eligible stocks: {len(ok)}")
for name, group in (("All baskets", res), ("Top 100 by past Sharpe", top)):
    print(f"{name}: {group.beat.mean():.1%} beat inflation, "
          f"median return {group.ret_2026.median():.1f}%")
print(f"Best past-Sharpe basket: {best.ret_2026:.1f}% in 2026")
print((holdings[::-1] * 100).round(1).to_string())

# 5. Top 10 by 2026 return (chosen with hindsight)
top10 = res[res.beat].nlargest(10, "ret_2026").reset_index(drop=True)
top10["portfolio"] = [f"P{i+1}" for i in range(10)]

# 6. Monte Carlo: 10,000 one-year paths per portfolio, bootstrapping 2021-2025
#    daily returns only, so 2026's winning run is not baked into the forecast.
SIMS, DAYS = 10_000, 252
mc_out, rows = {}, []
for r in top10.itertuples():
    daily = rets[:, r.idx] @ r.w
    end = CAPITAL * np.prod(1 + rng.choice(daily, size=(SIMS, DAYS)), axis=1) * (1 - COST / 100)
    mc_out[r.portfolio] = end
    rows.append({"portfolio": r.portfolio, "n_stocks": r.n_stocks,
                 "2026_return_%": round(r.ret_2026, 1),
                 "2026_value_php": round(r.end_value_php),
                 "past_sharpe": round(r.sharpe, 2),
                 "MC_prob_beat_inflation_%": round((end > CAPITAL * (1 + INFLATION / 100)).mean() * 100, 1),
                 "MC_median_php": round(np.median(end)),
                 "MC_5th_php": round(np.percentile(end, 5)),
                 "MC_95th_php": round(np.percentile(end, 95))})
summary = pd.DataFrame(rows)

alloc = pd.DataFrame([{"portfolio": r.portfolio, "ticker": t.replace("-PHS", ""),
                       "weight_%": round(w * 100, 1), "amount_php": round(w * CAPITAL)}
                      for r in top10.itertuples()
                      for t, w in sorted(zip(ok[r.idx], r.w), key=lambda x: -x[1])])
with pd.ExcelWriter("top10_portfolios.xlsx") as xl:
    summary.to_excel(xl, sheet_name="Summary", index=False)
    alloc.to_excel(xl, sheet_name="Constituents", index=False)
    alloc.pivot(index="ticker", columns="portfolio", values="weight_%")[list(top10.portfolio)] \
        .to_excel(xl, sheet_name="Weight matrix")
print(f"Needs PHP {CAPITAL*(1+INFLATION/100):,.0f} to match inflation")
print(summary.to_string(index=False))

# 7. Visual
mat = alloc.pivot(index="ticker", columns="portfolio", values="weight_%")[list(top10.portfolio)]
mat = mat.loc[mat.notna().sum(axis=1).sort_values(ascending=False).index]
fig, ax = plt.subplots(1, 2, figsize=(16, max(7, 0.28 * len(mat))),
                       gridspec_kw={"width_ratios": [1.4, 1]})
im = ax[0].imshow(mat.fillna(0).values, cmap="Greens", aspect="auto")
ax[0].set_xticks(range(10), mat.columns)
ax[0].set_yticks(range(len(mat)), mat.index, fontsize=8)
for i in range(mat.shape[0]):
    for j in range(10):
        if pd.notna(mat.iat[i, j]):
            ax[0].text(j, i, f"{mat.iat[i, j]:.0f}", ha="center", va="center", fontsize=7)
ax[0].set_title("Constituents and weights (%) of the top 10 portfolios")
for k, p in enumerate(top10.portfolio):
    e = mc_out[p]
    lo, med, hi = np.percentile(e, [5, 50, 95])
    ax[1].plot([lo, hi], [k, k], color="steelblue", lw=5, alpha=0.5)
    ax[1].plot(med, k, "o", color="navy")
ax[1].axvline(CAPITAL * (1 + INFLATION / 100), color="crimson", ls="--", label="Inflation hurdle")
ax[1].axvline(CAPITAL, color="grey", ls=":", label="Starting capital")
ax[1].set_yticks(range(10), top10.portfolio)
ax[1].invert_yaxis()
ax[1].set(title="Monte Carlo: 1-year outcome from PHP 100,000\n(5th-95th percentile, dot = median)",
          xlabel="Ending value (PHP)")
ax[1].legend()
fig.suptitle("Top 10 portfolios by 2026 return, stress-tested forward. Educational, not advice.")
fig.tight_layout()
fig.savefig("top10_portfolios.png", dpi=150)
