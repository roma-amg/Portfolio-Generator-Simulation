"""PSE portfolio backtest dashboard.

Install: pip install streamlit pandas numpy plotly openpyxl
Run:     streamlit run pse_dashboard.py 
Input:   Excel file, sheet "Prices": dates in column A, one ticker per column,
         dividend-adjusted daily prices, 2021 onward.
"""
import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

MIN_W, MAX_W = 0.02, 0.15

st.set_page_config(page_title="PSE portfolios vs inflation", layout="wide")
st.title("Can a PSE basket picked on 2021–2025 beat 2026 inflation?")

with st.sidebar:
    file = st.file_uploader("Price workbook (.xlsx)", type="xlsx")
    inflation = st.number_input("CPI change, Dec 2025 to Nov 2026 (%)", value=None) 
    cost = st.number_input("Round-trip costs (%)", value=1.0, min_value=0.0, step=0.1)
    n_sims = st.slider("Baskets per weighting method", 1000, 20000, 5000, 1000)

if file is None or inflation is None:
    st.info("Upload your price workbook and enter the CPI change to start.")
    st.stop()


@st.cache_data
def load(f):
    df = pd.read_excel(f, sheet_name="Prices", index_col=0, parse_dates=True)
    return df.sort_index().apply(pd.to_numeric, errors="coerce")


def random_weights(n, rng):
    """Random weights summing to 100%, each between MIN_W and MAX_W."""
    while True:
        w = MIN_W + (1 - n * MIN_W) * rng.dirichlet(np.full(n, 3.0))
        if w.max() <= MAX_W:
            return w


@st.cache_data
def simulate(px_data, n_sims, cost):
    train = px_data.loc["2021":"2025"]
    full = px_data.ffill()
    test = full.loc["2026-01-01":"2026-11-30"]
    start = full.loc[:"2025-12-31"].iloc[-1]
    ok = train.columns[(train.notna().mean() >= 0.95) & start.notna()]
    flat = (train.loc["2025", ok].ffill().diff().iloc[1:] == 0).mean()
    ok = ok[flat.to_numpy() <= 0.5]  # drop thinly traded names
    if len(ok) < 20:
        return None, None, None
    rets = train[ok].ffill().pct_change(fill_method=None).fillna(0).to_numpy()
    growth = test[ok] / start[ok]
    final = growth.iloc[-1].to_numpy()
    rng = np.random.default_rng(42)
    rows, weights = [], []
    for _ in range(n_sims):
        idx = rng.choice(len(ok), rng.integers(10, 21), replace=False)
        # Same stocks, two weightings, so the comparison is like for like
        for method, w in (("Equal", np.full(len(idx), 1 / len(idx))),
                          ("Random", random_weights(len(idx), rng))):
            daily = rets[:, idx] @ w
            rows.append((method, daily.mean() / daily.std() * np.sqrt(252),
                         daily.std() * np.sqrt(252) * 100,
                         (final[idx] @ w - 1) * 100 - cost))
            weights.append(pd.Series(w, index=ok[idx]))
    res = pd.DataFrame(rows, columns=["Weighting", "Sharpe 2021-25",
                                      "Volatility 2021-25 (%)", "Return 2026 (%)"])
    return res, weights, growth


res, weights, growth = simulate(load(file), n_sims, cost)
if res is None:
    st.error("Fewer than 20 stocks have at least 95% price history. Check the Prices sheet.")
    st.stop()

res["Beat inflation"] = res["Return 2026 (%)"] > inflation
top = res.sort_values("Sharpe 2021-25", ascending=False).groupby("Weighting").head(100)
summary = pd.DataFrame({
    "All baskets beating inflation (%)": res.groupby("Weighting")["Beat inflation"].mean() * 100,
    "Top 100 by past Sharpe beating inflation (%)": top.groupby("Weighting")["Beat inflation"].mean() * 100,
    "Median 2026 return (%)": res.groupby("Weighting")["Return 2026 (%)"].median(),
})
st.dataframe(summary.round(1), use_container_width=True)

left, right = st.columns(2)
fig = px.histogram(res, x="Return 2026 (%)", color="Weighting", barmode="overlay",
                   title="2026 returns after costs")
fig.add_vline(x=inflation, line_dash="dash", annotation_text="Inflation")
left.plotly_chart(fig, use_container_width=True)
fig = px.scatter(res, x="Sharpe 2021-25", y="Return 2026 (%)", color="Weighting",
                 opacity=0.35, title="Did past performance carry over?")
fig.add_hline(y=inflation, line_dash="dash", annotation_text="Inflation")
right.plotly_chart(fig, use_container_width=True)

st.subheader("Basket with the best 2021–2025 Sharpe")
method = st.radio("Weighting", ["Equal", "Random"], horizontal=True)
best = res[res["Weighting"] == method]["Sharpe 2021-25"].idxmax()
w = weights[best]
line = (growth[w.index] @ w - 1) * 100
fig = px.line(x=line.index, y=line, labels={"x": "", "y": "Cumulative return before costs (%)"})
fig.add_hline(y=inflation, line_dash="dash", annotation_text="Inflation, Dec to Nov")
a, b = st.columns([2, 1])
a.plotly_chart(fig, use_container_width=True)
b.dataframe((w.sort_values(ascending=False) * 100).round(1).rename("Weight (%)"),
            use_container_width=True)
st.caption("Educational backtest, not investment advice. Past performance does not predict returns.")
