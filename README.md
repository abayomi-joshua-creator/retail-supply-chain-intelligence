# Retail & Supply Chain Intelligence Platform

**Status: work in progress — Phase 1 (data setup and validation).**
No findings are claimed yet; results will be added here only after each phase is built and checked.

End-to-end analytics on the real, anonymised Olist Brazilian e-commerce dataset
(~100,000 orders, 2016–2018): warehouse modelling, advanced SQL, customer
analytics (RFM and cohorts), late-delivery prediction and demand forecasting.

## Business questions

1. Which product categories generate the most sales?
2. Which sellers consistently underperform?
3. What factors contribute to late deliveries?
4. How does delivery performance affect customer satisfaction?
5. Which customers are most valuable to the business?
6. What will product demand look like over the next 30, 60 and 90 days?
7. Which orders are at risk of being delivered late?
8. Which geographical locations require operational improvements?
9. What is the relationship between shipping costs and order value?
10. Where should management prioritise investment?

## Planned phases

1. **Data + warehouse** — download, validate, clean; design fact/dimension tables
2. **SQL analysis** — the 10 questions above (CTEs, window functions, rolling averages)
3. **Customer analytics** — RFM segmentation, cohort retention
4. **Prediction** — late-delivery model, 30/60/90-day demand forecast
5. **Dashboards + write-up** — executive views, findings, recommendations

Tools will be listed here only once actually used in the build.

## Data

Brazilian E-Commerce Public Dataset by Olist, via Kaggle:
https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce
Licence: CC BY-NC-SA 4.0. Raw CSVs are not committed to this repo
(see `.gitignore`); download them into `data/raw/` and run
`python3 src/check_data.py` to validate the nine files.
