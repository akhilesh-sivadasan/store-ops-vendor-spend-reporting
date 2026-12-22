# Decisions log

Each entry: the issue, what I considered, what I chose and why. Numbers come from the scripts in `src/`.

## Data and scope

**1. train.csv not used**
- Issue: train.csv (daily sales by product family, about 3 million rows) was too large to bring into this setup. test.csv has the same keys but no sales column; it only covers 16-31 Aug 2017 promotions.
- Options: work from test.csv promotions; download train.csv another way; drop the product family section.
- Choice: dropped the sales-mix-by-family section. test.csv is not used.
- Why: test.csv can't show a sales mix, and promotion counts for two weeks would be a stretch. The rest of the store analysis only needs transactions.

**2. Contracts scope: one department, two fiscal years**
- Issue: the export from the open.canada.ca contract search is Department of Finance Canada only, 4,440 rows from 2004 to 2026.
- Options: use all years; one fiscal year; the two most recent complete fiscal years.
- Choice: summaries and exceptions cover FY2024-25 and FY2025-26 (1 Apr 2024 to 31 Mar 2026), 254 rows. Amendment linking uses the whole file.
- Why: two full years allow a year-on-year comparison and are small enough to review by hand. Many contracts amended in those years started earlier, so linking has to look back further. Fiscal year comes from Contract Date, not Reporting Period, because Reporting Period is blank ("-") on 2,845 older rows.

**3. Spend by department replaced by spend by work category**
- Issue: the brief asked for spend by department, but the file only has one.
- Choice: summarized by vendor, by quarter and by Description of Work (the economic object description).
- Why: it is the closest grouping the file supports.

**4. Clean files not committed**
- Issue: the brief allowed small cleaned files in the repo. `store_days.csv` is about 5 MB and is close to a copy of the Kaggle data.
- Choice: `data/clean/` is git-ignored along with `data/raw/`. The workbook holds only weekly and monthly aggregates.
- Why: keeps clear of redistributing competition data. Anyone can rebuild the clean files from the scripts.

## Favorita transactions

**5. Chain-wide missing dates treated as closures**
- Issue: 6 dates have no rows for any store: 25 Dec in 2013-2016, plus 1 Jan and 3 Jan 2016.
- Options: treat as zero; treat as closed; fill from neighbours.
- Choice: closed days. They are left out of daily averages and not counted as gaps.
- Why: Christmas Day closure is normal for a supermarket. 3 Jan 2016 (a Sunday) is less obvious. It could be a missing file, but the effect is the same either way, so I flagged it rather than guess.

**6. Late-opening stores and gaps**
- Issue: 8 stores start after 2 Jan 2013 (store 52 in Manta only on 20 Apr 2017). Inside each store's own date range there are 613 store-days with no row; store 18 alone has 115.
- Options: fill gaps with zero or the average; drop affected weeks; compare averages per reporting day.
- Choice: built a full store-by-day grid from each store's first record, flagged missing days, and used average transactions per reporting day for weekly comparisons. Weeks with fewer than 5 reporting days are marked THIN_WEEK and not flagged high or low.
- Why: a missing day shouldn't look like a 14% drop. Zero-filling would invent a drop; averaging per day doesn't.

**7. Very low single days kept**
- Issue: 6 store-days are below 10% of the store's median, e.g. store 2 on 2 Jan 2016 (6 transactions), store 43 on 7 Sep 2016 (5).
- Choice: kept, flagged `is_low_day`, and listed in the investigation notes.
- Why: two of them are the earthquake (store 53 on 17-18 Apr 2016). The others look like partial loads, but I can't prove it, and they barely move a weekly average.

**8. Weekly definition**
- Monday to Sunday, labelled by the Monday. The first week (1-6 Jan 2013) and the last (14-15 Aug 2017) are partial and excluded from flags and year-on-year comparisons.

**9. Flag method: 30% against a trailing 8-week median**
- Issue: needed a rule for weeks that move sharply.
- Options: z-score against the store's whole history; same week last year; rolling median of recent weeks.
- Choice: each store-week's average daily transactions against the median of the store's previous 8 weeks (not including the current week, at least 6 weeks needed). Flag HIGH at +30% or more, LOW at -30% or less.
- Why: a median of recent weeks follows each store's own level and isn't pulled by one spike. Same-week-last-year fails for stores that opened recently and for moving holidays like Carnaval. At 30% the flags are 317 out of about 12,000 store-weeks, which is a list a person can read; 276 of them are December weeks, which is expected and is said plainly in the report. A slow decline never flags under this rule; that is a known blind spot.

**10. Earthquake: separating the event from data problems**
- Evidence used: timing (the earthquake was on the evening of Saturday 16 Apr 2016), location (store 53 is in Manta, Manabí, the worst-hit province), the holiday table's own "Terremoto Manabi" rows, and whether neighbouring stores and the rest of the chain moved the same way.
- Conclusion: the 17-18 Apr collapse at store 53 and the weeks above baseline afterwards line up with the event. The data cannot say why sales rose afterwards (relief buying, other shops closed, donations), so the report says "consistent with" rather than "caused by".

## Holidays

**11. Transferred holidays**
- Issue: 12 holidays have `transferred=True`. They were not days off on the listed date; a matching row of type Transfer is the real day off.
- Choice: a holiday counts as observed only when `transferred=False`. Transfer rows count as the day off and are linked back to the original by place and year (all 12 linked). Two Transfer rows (Cuenca 2017, Ibarra 2017) don't start with "Traslado", which is why I matched on place and date rather than on the description.
- Day-off types: Holiday, Transfer, Additional and Bridge. Work Day (a Saturday worked to make up a bridge day) and Event are not days off.

**12. Holiday table conflicts left as they are**
- 7 dates have two rows for the same place, for example 1 May 2016 is both Dia del Trabajo and day 15 after the earthquake. Fundacion de Guayaquil is typed Holiday in 2013-2016 and Additional in 2017. I didn't change any types; the calendar shows every row, and the conflicts are listed on the Events Calendar sheet for someone to confirm with the source.

**13. Event weeks compared with normal weeks**
- Each store-week gets one group, in this order: earthquake weeks, Christmas/New Year (weeks touching 21 Dec to 2 Jan), Carnaval, other national day off, local or regional day off for that store, event with no day off, normal.
- Measure: median change against the store's 8-week baseline. Medians, because December and Salinas would dominate a mean.
- These are associations. Holiday weeks also differ by season, pay dates and weather, and the baseline itself includes some holiday weeks.

## Contracts

**14. Repeated columns dropped**
- The export repeats "Total Contract Value" and "Original Contract Value", and has an "Amendment Value" column. All three copies are "-" on every row, so I used the first set.

**15. Value added per row**
- Issue: Total Contract Value is cumulative, so adding it across an amendment chain counts the same money several times.
- Choice: a new contract adds its Total Contract Value; an amendment (Amendment No. above 0 or Instrument Type "Amendment") adds only its Contract Amendment Value.
- Why: this gives the value reported in each quarter without double counting. It is reported value, not money paid.

**16. Exact repeats excluded**
- 3 rows repeat the same procurement ID, amendment number, vendor, date and value as an earlier row under a different reference number (all from 2008-2009). The first copy counts; the others are in `data/clean/contracts_excluded.csv`. None fall in the two fiscal years in scope.

**17. Historical-format rows**
- 1,763 rows with "C-HIST" reference numbers have Original Contract Value of 0 because the older format didn't fill it. I treated the total as the value and did not flag them as zero values.

**18. Vendor name standardization**
- Rule: upper case, accents and punctuation removed, "&" read as AND, a leading "THE" removed, and legal suffixes (INC, LTD, LIMITED, CORP, LLP, LTEE and similar) removed from the end only.
- Result: 1,562 raw names became 1,228 vendors. EBSCO Canada alone was written six ways.
- Near matches are not merged. Pairs at 85% similarity or more (Python's difflib) and pairs that share a procurement ID go to `vendor_match_review.csv`, 126 pairs in all. Some are real (S&P Global vs "S&P Gobal"; IBFD North America vs Stichting Internationaal Belasting, which is the IBFD's Dutch name), and some are clearly different companies (Bell Canada vs Dell Canada). That mix is why a person should decide.
- I used difflib rather than a fuzzy-matching library to keep the requirements to pandas, openpyxl and matplotlib.

**19. Linking amendments**
- Rows are grouped by Procurement Identification Number and ordered by contract date and amendment number. The original value is the first row's total when that row is a new contract, otherwise the Original Contract Value field when it is filled, otherwise "not in export".
- Check: for each amendment, previous total + amendment value should equal the new total. It doesn't (by more than $1) in 9 procurements. I kept the reported totals and listed them in `amendment_links.csv`.

**20. Exception rules (two fiscal years in scope)**
- POSSIBLE_DUPLICATE: an exact repeat, or the same vendor and same total within 7 days under a different procurement ID.
- LARGE_AMENDMENT: an amendment of at least $25,000 that is also at least 50% of the contract's original value. Both conditions, so a $30,000 change to a $5 million contract doesn't show up, and nor does a $3,000 change to a $4,000 one.
- ZERO_OR_NEGATIVE_VALUE: total of zero or less, or a negative value added (a decrease).
- MISSING_KEY_FIELD: vendor, procurement ID, economic object code or description missing.
- DATE_ISSUE: end date before start date, or a new contract dated after its own end date.
- NAME_MATCH_REVIEW: the vendor appears in the review list.
- A row can have more than one code.

## Report

**21. Month and quarter shown**
- July 2017 for stores (the last full month; the file ends 15 Aug 2017) and FY2025-26 Q4 for contracts (the last complete quarter). Both are input cells and can be changed.

**22. XLOOKUP and checking the workbook**
- The workbook uses SUMIFS, COUNTIFS, MAXIFS and XLOOKUP. I checked it by recalculating in LibreOffice and comparing 18 cells with the pandas results (all match). LibreOffice 24.2 has no XLOOKUP, so `src/check_report.py` swaps the 3 XLOOKUP cells for INDEX/MATCH in a temporary copy for the check only.
