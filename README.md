# Can a Random PSE Portfolio Beat Philippine Inflation?

A Python project that builds thousands of random-weighted portfolios from Philippine Stock Exchange (PSE) stocks, checks which ones beat inflation, and stress-tests the best performers with a Monte Carlo simulation, starting from ₱100,000.

> **Educational project. Not investment advice.** Past performance does not predict future returns.

## The question

> Using only information available before January 2026, could a rules-based portfolio of PSE stocks have beaten inflation in 2026, after costs?

Picking portfolios that beat inflation *after* seeing the results is easy, since some random baskets always win. This project separates **luck** from **repeatable skill** by:

1. Filtering and scoring stocks using **2021-2025 data only**.
2. Testing every portfolio on **January to November 2026**.
3. Running a **forward Monte Carlo** on the top performers, using only 2021-2025 returns, to see whether their 2026 results are likely to repeat.

## Key findings

- Only about **1 in 5** random baskets beat 7.4% year-on-year inflation in 2026, after assumed costs.
- Choosing baskets by past Sharpe ratio **did not** improve the odds of beating inflation.
- Among the ten best 2026 performers, the forward chance of beating inflation ranged from roughly **23% to 57%**. Last year's winners are not reliably next year's winners.

Exact figures depend on your data, settings and random seed.

## Features

- **Random portfolio generator:** 10-20 stocks per basket, with random weights from 2-15% per stock that sum to 100%.
- **Eligibility filters:** minimum price history and a liquidity screen, using data before 2026 only.
- **Backtest:** 2026 return after costs, with annualized volatility and Sharpe ratio from 2021-2025.
- **Monte Carlo:** 252-day bootstrap simulations for the top 10 portfolios, giving the probability of beating inflation and 5th to 95th percentile outcomes.
- **Outputs:** an Excel workbook (summary, constituents, weight matrix), a PNG chart, and two interactive Streamlit dashboards.

## Files

| File | What it does |
|---|---|
| `pse_montecarlo.py` | Full analysis from the command line. Writes `top10_portfolios.xlsx` and `top10_portfolios.png` |
| `pse_montecarlo_dashboard.py` | Interactive Monte Carlo dashboard for the top 10 portfolios |
| `pse_dashboard.py` | Interactive dashboard comparing equal and random weighting across all baskets |

## Data (not included)

The price data is **not** in this repository because market data providers usually restrict redistribution. Use your own source.

Create an Excel workbook with a sheet named **`Prices`**:

- Dates in column A, from 2021 to November 2026, one row per trading day.
- One ticker per column, with the ticker in row 1.
- **Dividend-adjusted** daily prices (adjusted for splits, spin-offs and cash dividends), in PHP.
- Leave missing prices blank. Don't use 0.
- No title rows, notes or other other columns on the `Prices` sheet.

## Setup

Requires Python 3.9 or newer.

```bash
pip install -r requirements.txt
```

## Usage

**Command-line analysis**

```bash
python pse_montecarlo.py "path/to/your_prices.xlsx"
```

**Dashboards** (upload the workbook in the sidebar)

```bash
python -m streamlit run pse_montecarlo_dashboard.py
python -m streamlit run pse_dashboard.py
```

Settings such as the inflation hurdle, starting capital, costs and number of baskets are at the top of `pse_montecarlo.py` and in the dashboard sidebars.

## How it works

1. **Split.** 2021-2025 is the selection period. Jan 1 to Nov 30, 2026 is the test period. Starting prices are the last close on or before Dec 31, 2025.
2. **Filter.** Keep stocks with at least 95% of selection-period prices that did not trade flat on more than half of 2025 days.
3. **Build baskets.** Draw 10-20 stocks, then draw weights from a Dirichlet distribution scaled between 2% and 15%.
4. **Score.** Compute each basket's annualized Sharpe ratio on 2021-2025 (risk-free rate set to 0) and its buy-and-hold 2026 return minus costs.
5. **Rank.** Take the baskets that beat the inflation hurdle and rank them by 2026 return.
6. **Monte Carlo.** For each top portfolio, resample its 2021-2025 daily returns with replacement into 252-day paths, compound them, and measure the share ending above `capital x (1 + inflation)`.

Random seeds are fixed, so results are reproducible.

## Assumptions

| Setting | Default | Notes |
|---|---|---|
| Starting capital | ₱100,000 | |
| Inflation hurdle | 7.4% | Year-on-year rate for November 2026, not the exact December-to-November change |
| Round-trip costs | 1.0% | Commission, VAT, fees and the 0.1% stock transaction tax come to roughly 0.7% for liquid stocks. Spreads and price impact are extra |
| Weights | 2-15% per stock | Long only, fully invested |

## Limitations

- **Hindsight ranking.** The top 10 are selected after seeing 2026, so their returns aren't what an investor could have earned in advance.
- **Multiple testing.** With tens of thousands of baskets, extreme winners appear by chance.
- **Independent daily draws.** The bootstrap ignores volatility clustering and joint crashes, so tail risk is likely understated.
- **Past as the future.** It assumes 2021-2025 returns resemble the coming year.
- **Rebalancing mismatch.** Sharpe uses constant weights while 2026 returns are buy-and-hold.
- **One test year and one seed.** Treat the result as a case study, not proof.
- **Data issues.** Survivorship bias is possible, and the liquidity filter is a crude proxy.
- **Costs and taxes.** The flat cost is a placeholder. Dividends are gross of the 10% dividend tax, and board lots and price impact are ignored.
- **Risk-free rate** is set to 0, which flatters Sharpe ratios.

## Possible extensions

- Walk-forward testing over several years instead of a single test year
- Covariance-based optimization (minimum variance, maximum Sharpe)
- Net-of-tax returns and a realistic transaction-cost model
- Block bootstrap or regime-aware simulation
- Adding bonds and cash for client risk profiles

## Disclaimer

This project is for educational purposes only. It is not investment advice, a recommendation to buy or sell any security, or a prediction of future returns. Simulated results have inherent limitations and do not reflect actual trading.

## Author

Rodje Martinez · [[LinkedIn profile link]](https://www.linkedin.com/in/rodjemartinez/)
