# Dashboard guide

The executive dashboard is a single self-contained HTML file:
[`dashboard/index.html`](../dashboard/index.html). It has inline CSS and no
external dependencies (no CDN, no JavaScript libraries), so it works
offline. Chart images are referenced from `../charts/` — keep the repo
folder structure intact or the images will not load.

## How to open it

- **From your computer:** unzip/clone the repo, then double-click
  `dashboard/index.html`, or open it from your browser with
  File → Open. It renders identically offline.
- **From GitHub:** GitHub shows HTML files as source code, not as a
  rendered page, so download the repo (Code → Download ZIP) and open the
  file locally. No GitHub Pages hosting is set up or claimed for this
  project.
- **Print/PDF:** the layout is print-friendly — use the browser's
  Print → Save as PDF to share a static copy.

## What each view shows

1. **Executive overview** — KPI tiles (99,441 orders, 96,470 delivered,
   R$13,220,248.93 delivered revenue, 8.1% late, 96,096 unique
   customers, 97.0% one-time buyers, model ROC-AUC 0.870), revenue shape
   (health_beauty top category at 9.3%; top five categories 39.8%) and
   the monthly revenue trend chart.
2. **Supply chain performance** — late rate by dispatch delay
   (4.7% same/next day vs 28.3% at 9+ days), geography (Rio de Janeiro
   13.5% late on 12,350 orders is the material problem; São Paulo 5.9%
   is the benchmark), worst large sellers (up to 30.1% late), freight
   burden by basket size, plus late-rate-by-state and
   review-by-delivery-band charts (4.32 early → 1.71 at 15+ days late).
3. **Customer intelligence** — adapted RFM segments (high-value one-time
   buyers 53.4% of revenue; repeat buyers 5.5%), the 30-day second-order
   window (50.4% of second orders), cohort repeat (1.76% cumulative by
   month 6) and first-order repeat predictors (late first delivery
   1.55% vs 1.95% on time), with segment, cohort and first-experience
   charts.
4. **Predictive analytics** — late-delivery model comparison
   (HistGradientBoosting ROC-AUC 0.870; riskiest-10% flag at 28.8%
   precision / 52.5% recall vs 5.5% test base rate), ROC and risk-decile
   charts, and the 30/60/90-day demand forecast (6,201 orders /
   R$853,885 per month, backtest MAPE 10.5%, Black Friday upside warning).
5. **Recommendations (Q10)** — six prioritised investment
   recommendations, each with its evidence, expected mechanism, action
   and how to measure it. Labelled as recommendations, not a costed
   business case: the dataset contains no intervention costs.

## Regenerating the charts

Charts come from Phases 2–4. From the repo root, with the nine Olist CSVs
in `data/raw/`:

```bash
pip install -r requirements.txt
python3 src/check_data.py
python3 src/build_warehouse.py
python3 src/run_sql_analysis.py        # Phase 2 charts
python3 src/run_customer_analytics.py  # Phase 3 charts
python3 src/late_delivery_model.py     # Phase 4 model charts
python3 src/demand_forecast.py         # Phase 4 forecast chart
```

Then reopen `dashboard/index.html`. Numbers behind every view are in
`docs/findings-phase2.md`, `docs/findings-phase3.md` and
`docs/findings-phase4.md`, with result tables in `outputs/`.

Tools actually used: Python (pandas, NumPy, scikit-learn, matplotlib),
SQLite and SQL. The dashboard is hand-built HTML — no BI tool is claimed
for this project.
