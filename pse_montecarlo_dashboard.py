"""PSE Monte Carlo dashboard.

Install: python -m pip install streamlit pandas numpy plotly openpyxl
Run:     python -m streamlit run pse_montecarlo_dashboard.py
Input:   Excel file, sheet "Prices": dates in column A, one ticker per column,
         dividend-adjusted daily prices, 2021 onward.
"""
import io

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="PSE Monte Carlo", layout="wide")
st.title("Top 10 PSE portfolios: 2026 winners, stress-tested forward")

with st.sidebar:
    file = st.file_uploader("Price workbook (.xlsx)", type="xlsx")
    inflation = st.number_input("Inflation hurdle (%)", value=7.4, step=0.1)
    capital = st.number_input("Starting capital (PHP)", value=100_000, step=10_000)
    cost = st.number_input("Round-trip costs (%)", value=1.0, min_value=0.0, step=0.1)
    n_baskets = st.slider("Random baskets to simulate", 5_000, 100_000, 20_000, 5_000)
    min_w, max_w = st.slider("Weight range per stock (%)", 1, 25, (2, 15))
    mc_sims = st.slider("Monte Carlo paths per portfolio", 1_000, 20_000, 5_000, 1_000)
    end_date = st.text_input("Last test date", "2026-11-30")

if file is None:
    st.info("Upload your price workbook in the sidebar to start.")
    st.stop()


@st.cache_data
def load(f):
    df = pd.read_excel(f, sheet_name="Prices", index_col=0)
    df.index = pd.to_datetime(df.index, format="mixed")
    return df.sort_index().apply(pd.to_numeric, errors="coerce")


@st.cache_data(show_spinner="Simulating baskets...")
def run_baskets(px_data, n, cost, lo, hi, end):
    full = px_data.ffill()
    train = px_data.loc["2021":"2025"]
    test = full.loc["2026-01-01":end]
    start = full.loc[:"2025-12-31"].iloc[-1]
    ok = train.columns[(train.notna().mean() >= 0.95) & start.notna()]
    flat = (train.loc["2025", ok].ffill().diff().iloc[1:] == 0).mean()
    ok = ok[flat.to_numpy() <= 0.5]  # drop thinly traded names
    rets = train[ok].ffill().pct_change(fill_method=None).fillna(0).to_numpy()
    final = (test[ok].iloc[-1] / start[ok]).to_numpy()
    rng = np.random.default_rng(42)
    rows = []
    for _ in range(n):
        k = int(rng.integers(10, 21))
        idx = rng.choice(len(ok), k, replace=False)
        while True:
            w = lo + (1 - k * lo) * rng.dirichlet(np.full(k, 3.0))
            if w.max() <= hi:
                break
        d = rets[:, idx] @ w
        rows.append((idx, w, d.mean() / d.std() * np.sqrt(252),
                     (final[idx] @ w - 1) * 100 - cost))
    return ok, rets, rows


px_data = load(file)
ok, rets, rows = run_baskets(px_data, n_baskets, cost, min_w / 100, max_w / 100, end_date)
if len(ok) < 20:
    st.error("Fewer than 20 stocks pass the history and liquidity filters.")
    st.stop()

hurdle = capital * (1 + inflation / 100)
ret26 = np.array([r[3] for r in rows])
beat = ret26 > inflation
order = [i for i in np.argsort(-ret26) if beat[i]][:10]
if not order:
    st.warning("No basket beat the inflation hurdle in this run.")
    st.stop()

top = []
for rank, i in enumerate(order, 1):
    idx, w, sharpe, r26 = rows[i]
    top.append({"name": f"P{rank}", "idx": idx, "w": w, "sharpe": sharpe, "ret": r26})

c1, c2, c3 = st.columns(3)
c1.metric("Eligible stocks", len(ok))
c2.metric("Baskets beating inflation", f"{beat.mean():.1%}")
c3.metric("Inflation hurdle", f"PHP {hurdle:,.0f}")


@st.cache_data
def monte_carlo(_rets, idx_t, w_t, sims, days, capital, cost):
    idx, w = np.array(idx_t), np.array(w_t)
    daily = _rets[:, idx] @ w
    rng = np.random.default_rng(7)
    draws = rng.choice(daily, size=(sims, days))
    return capital * (1 - cost / 100) * np.cumprod(1 + draws, axis=1)


DAYS = 252
paths = {p["name"]: monte_carlo(rets, tuple(p["idx"]), tuple(p["w"]), mc_sims, DAYS, capital, cost)
         for p in top}

summary = pd.DataFrame([{
    "Portfolio": p["name"], "Stocks": len(p["idx"]),
    "2026 return (%)": round(p["ret"], 1),
    "2026 value (PHP)": round(capital * (1 + p["ret"] / 100)),
    "Past Sharpe": round(p["sharpe"], 2),
    "Forward chance of beating inflation (%)": round((paths[p["name"]][:, -1] > hurdle).mean() * 100, 1),
    "Median ending value (PHP)": round(np.median(paths[p["name"]][:, -1])),
    "5th percentile (PHP)": round(np.percentile(paths[p["name"]][:, -1], 5)),
    "95th percentile (PHP)": round(np.percentile(paths[p["name"]][:, -1], 95)),
} for p in top])
st.subheader("Top 10 by 2026 return, with forward Monte Carlo odds")
st.dataframe(summary, use_container_width=True, hide_index=True)

alloc = pd.DataFrame([
    {"Portfolio": p["name"], "Ticker": t.replace("-PHS", ""),
     "Weight (%)": round(w * 100, 1), "Amount (PHP)": round(w * capital)}
    for p in top for t, w in sorted(zip(ok[p["idx"]], p["w"]), key=lambda x: -x[1])])
matrix = alloc.pivot(index="Ticker", columns="Portfolio", values="Weight (%)")[[p["name"] for p in top]]
matrix = matrix.loc[matrix.notna().sum(axis=1).sort_values(ascending=False).index]

left, right = st.columns([1.2, 1])
fig = px.imshow(matrix, aspect="auto", color_continuous_scale="Greens",
                labels=dict(color="Weight %"), title="Constituents and weights (%)")
fig.update_layout(height=max(450, 22 * len(matrix)))
left.plotly_chart(fig, use_container_width=True)

fig = go.Figure()
for k, p in enumerate(top):
    e = paths[p["name"]][:, -1]
    lo, med, hi = np.percentile(e, [5, 50, 95])
    fig.add_trace(go.Scatter(x=[lo, hi], y=[p["name"]] * 2, mode="lines",
                             line=dict(width=8, color="rgba(70,130,180,0.5)"), showlegend=False))
    fig.add_trace(go.Scatter(x=[med], y=[p["name"]], mode="markers",
                             marker=dict(color="navy", size=9), showlegend=False))
fig.add_vline(x=hurdle, line_dash="dash", line_color="crimson", annotation_text="Inflation hurdle")
fig.add_vline(x=capital, line_dash="dot", line_color="grey", annotation_text="Start")
fig.update_layout(title="One-year outcomes (5th to 95th percentile, dot = median)",
                  xaxis_title="Ending value (PHP)", yaxis=dict(autorange="reversed"),
                  height=max(450, 22 * len(matrix)))
right.plotly_chart(fig, use_container_width=True)

st.subheader("Look inside one portfolio")
pick = st.selectbox("Portfolio", [p["name"] for p in top])
sel = paths[pick]
bands = np.percentile(sel, [5, 25, 50, 75, 95], axis=0)
x = np.arange(1, DAYS + 1)
a, b = st.columns(2)

fig = go.Figure()
fig.add_trace(go.Scatter(x=x, y=bands[4], line=dict(width=0), showlegend=False))
fig.add_trace(go.Scatter(x=x, y=bands[0], fill="tonexty", line=dict(width=0),
                         fillcolor="rgba(70,130,180,0.2)", name="5th-95th"))
fig.add_trace(go.Scatter(x=x, y=bands[3], line=dict(width=0), showlegend=False))
fig.add_trace(go.Scatter(x=x, y=bands[1], fill="tonexty", line=dict(width=0),
                         fillcolor="rgba(70,130,180,0.4)", name="25th-75th"))
fig.add_trace(go.Scatter(x=x, y=bands[2], line=dict(color="navy"), name="Median"))
fig.add_hline(y=hurdle, line_dash="dash", line_color="crimson", annotation_text="Inflation hurdle")
fig.update_layout(title=f"{pick}: simulated value over 252 trading days",
                  xaxis_title="Trading day", yaxis_title="PHP")
a.plotly_chart(fig, use_container_width=True)

fig = px.histogram(x=sel[:, -1], nbins=60, title=f"{pick}: distribution of ending values",
                   labels={"x": "Ending value (PHP)"})
fig.add_vline(x=hurdle, line_dash="dash", line_color="crimson")
b.plotly_chart(fig, use_container_width=True)
st.dataframe(alloc[alloc.Portfolio == pick].drop(columns="Portfolio"),
             use_container_width=True, hide_index=True)

buf = io.BytesIO()
with pd.ExcelWriter(buf, engine="openpyxl") as xl:
    summary.to_excel(xl, sheet_name="Summary", index=False)
    alloc.to_excel(xl, sheet_name="Constituents", index=False)
    matrix.to_excel(xl, sheet_name="Weight matrix")
st.download_button("Download results (.xlsx)", buf.getvalue(), "top10_portfolios.xlsx",
                   "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
st.caption("The 2026 ranking uses hindsight. The Monte Carlo draws 2021-2025 daily returns only. "
           "Educational backtest, not investment advice.")
