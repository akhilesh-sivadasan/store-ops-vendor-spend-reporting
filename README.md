# Store operations and vendor spend reporting

Weekly store reporting and a vendor spend review, built from two public datasets: daily transactions for 54 Favorita supermarkets in Ecuador (2013-2017) and Department of Finance Canada contracts over $10,000. Python does the cleaning and checks; the output is an Excel report with live formulas.

I wanted to practise the parts of reporting work that take the most time in practice: checking the data before trusting it, separating real events from data problems, keeping a calendar of events, reconciling vendor records and writing down every rule I applied.

## Questions

1. How are stores trending week to week and year to year, by store type, city and cluster?
2. Which store-weeks moved sharply against their own recent level, and which of those are real events rather than data problems?
3. How do holiday and event weeks compare with normal weeks?
4. How much contract value did the department report each quarter, with which vendors, and which records need a second look?

## Data

| Source | Files | Licence / terms |
|---|---|---|
| [Kaggle: Store Sales - Time Series Forecasting](https://www.kaggle.com/competitions/store-sales-time-series-forecasting/data) (Corporación Favorita) | stores.csv, transactions.csv, holidays_events.csv | Competition data, used here for non-commercial portfolio purposes only. Not redistributed. |
| [Open Government: Proactive Disclosure - Contracts over $10,000](https://open.canada.ca/data/en/dataset/d8f85d91-7dec-4fd1-8055-483b77225d8b) | CSV export from the [contract search](https://search.open.canada.ca/contracts/), filtered to Department of Finance Canada | Open Government Licence - Canada |

Raw files are not in this repo. To run it:

1. Download the Kaggle files (you need a free Kaggle account and have to accept the competition rules) and put `stores.csv`, `transactions.csv` and `holidays_events.csv` in `data/raw/`.
2. On the contract search page, filter Organization to Department of Finance Canada, download the results as CSV, and save it as `data/raw/contracts_search_export.csv`.

I didn't use `train.csv` (sales by product family). It is about 3 million rows, and the analysis only needs transaction counts.

## How to run

```
pip install -r requirements.txt
python src/01_load_and_validate.py
python src/02_clean.py
python src/03_store_performance.py
python src/04_events_calendar.py
python src/05_vendor_spend.py
python src/06_build_excel_report.py
python src/check_report.py   # optional, needs LibreOffice
```

The workbook is `output/Store_Ops_Vendor_Spend_Report.xlsx`. `check_report.py` recalculates it in LibreOffice and compares 18 formula cells with the pandas results. All 18 match.

## Data model

- **stores** (54 rows): store_nbr, city, state, type (A-E), cluster (1-17).
- **transactions** (83,488 rows): one row per store per day it reported. I expand this to a full store-by-day grid (`store_days`, 84,408 rows) so missing days are visible.
- **holidays_events** (350 rows): date, type (Holiday, Transfer, Additional, Bridge, Work Day, Event), locale (National, Regional, Local), locale_name, description, transferred. Regional rows join to stores on state, local rows on city.
- **contracts** (4,440 rows, 45 distinct columns): one row per contract or amendment. Amendments link to the original contract through Procurement Identification Number. Total Contract Value is cumulative.

The workbook has five report sheets (Monthly Summary, Store Performance, Events Calendar, Vendor Spend, Data Quality) and six `data_` sheets that the formulas read. The data sheets hold weekly and monthly aggregates, not raw rows.

## Data quality

The full list is in [notes/data_quality_log.md](notes/data_quality_log.md). The ones that changed how I built things:

- 6 dates have no rows for any store (Christmas Day each year, and 1 and 3 Jan 2016). I treat them as closed.
- 613 store-days are missing inside stores' own date ranges, mostly stores 18, 24 and 25. I compare weeks on average transactions per reporting day so a gap doesn't look like a drop.
- 12 holidays were moved to another day. They are only counted on the day they were actually observed. Two of the Transfer rows aren't named "Traslado ...", so I linked them on place and date instead.
- The contracts export repeats two value columns (empty) and uses "-" for blanks. Total Contract Value is cumulative, so summing it would double count every amendment.
- 1,562 vendor spellings collapse to 1,228 vendors after cleaning case, punctuation and legal suffixes. Another 126 pairs look alike or share a procurement ID; I listed those for review instead of merging them, because the list includes real matches (S&P Global and "S&P Gobal") next to obvious non-matches (Bell Canada and Dell Canada).

## Findings

**The April 2016 earthquake shows clearly in the data.** Store 53 in Manta had 33 transactions on 17 Apr 2016, the day after the earthquake, against about 870 a day in the previous four weeks. By 20 Apr it was above its usual level and it stayed 34% to 105% above its 8-week median for the five weeks to mid-May. The rest of the chain had no drop. The timing and location confirm the event, but the data can't tell me why trade rose afterwards.

![Earthquake period](output/charts/earthquake_period.png)

**Christmas and New Year are the only holiday weeks with a large, consistent lift.** At the median, store-weeks touching 21 Dec to 2 Jan ran 30.5% above their own trailing 8-week baseline. Other national day-off weeks were +0.7%, Carnaval weeks +1.1%, and normal weeks -0.6%. These are associations; holiday weeks also differ by season and pay dates.

![Weekly transactions by store type](output/charts/weekly_transactions_by_store_type.png)

**Year on year, July 2017 was up 5.3% per store-day** (1,663 average daily transactions per store, against 1,579 in July 2016). Type E stores were up 10.3% and type C 1.6%. I report per store-day because store 52 opened in April 2017. The per-store average for type B fell from about 1,890 in mid-2013 to 1,650 in mid-2017, but most of that is two smaller type B stores opening in 2015. The six type B stores open throughout fell by about 4% (May-July 2013 against May-July 2017).

**Contract value reported fell 30% between the two fiscal years**: $7.99M in FY2024-25 (131 rows) and $5.57M in FY2025-26 (123 rows). Q4 (January to March) was the largest quarter in both years. One Microsoft licensing contract (procurement 700433063F) went from $190,485 in 2019 to $2.78M after 20 amendments, and two of its amendments don't add up to the reported totals.

**Vendor names matter for the top-vendor list.** Microsoft Canada is the largest vendor in scope at $1.14M. Language Research and Development Group appears under three spellings; together they would be second at $1.01M, but they only merge after someone confirms the match.

![Contract value by quarter](output/charts/contract_value_by_quarter.png)

## Business rules

The full reasoning is in [notes/decisions_log.md](notes/decisions_log.md). In short:

- Weeks run Monday to Sunday. Partial first and last weeks are excluded from comparisons.
- A store-week is flagged HIGH or LOW when its average daily transactions are 30% above or below the median of the store's previous 8 weeks. Weeks with fewer than 5 reporting days are THIN_WEEK, not flagged.
- Holidays count as days off when they are Holiday, Transfer, Additional or Bridge and not marked transferred.
- Fiscal years run April to March and come from Contract Date. Scope is FY2024-25 and FY2025-26.
- Value added = a new contract's total, or an amendment's change. It is reported value, not payments.
- Exception codes: POSSIBLE_DUPLICATE, LARGE_AMENDMENT (at least $25,000 and at least 50% of the original), ZERO_OR_NEGATIVE_VALUE, MISSING_KEY_FIELD, DATE_ISSUE, NAME_MATCH_REVIEW. 56 exception rows across 53 contracts; 38 of them are name review.

## Limitations

- Transactions are receipt counts, not sales value, and there is no product breakdown.
- The Favorita data ends on 15 Aug 2017 and has no store notes, so a flag can be described but rarely explained. Store 30's 38% drop in early April 2017 is an example I couldn't explain.
- The trailing-median flag will always flag December and will never flag a slow decline.
- The contracts data covers one department and only contracts over $10,000. Vendor matching beyond simple cleanup needs a person.
- The workbook uses XLOOKUP and MAXIFS, so it needs Excel 2021, Microsoft 365 or Excel for the web.

## Repo layout

```
src/        numbered scripts, run in order; check_report.py is optional
notes/      decisions_log.md, data_quality_log.md
output/     the Excel report, charts, and the CSV tables behind them
data/raw/   source files (not committed)
data/clean/ cleaned files (not committed; rebuilt by 02_clean.py)
```
