# Data quality log

What I checked in each file, what I found and what I did about it. Counts come from `src/01_load_and_validate.py` (written to `output/data_quality_checks.csv`) and the later stages. The same list is on the Data Quality sheet of the workbook.

## Files as received

| File | Rows | Columns | Dates |
|---|---|---|---|
| stores.csv | 54 | store_nbr, city, state, type, cluster | n/a |
| transactions.csv | 83,488 | date, store_nbr, transactions | 2013-01-01 to 2017-08-15 |
| holidays_events.csv | 350 | date, type, locale, locale_name, description, transferred | 2012-03-02 to 2017-12-26 |
| contracts export (Dept. of Finance) | 4,440 | 48 (45 distinct) | contract dates 2004-04-01 to 2026-09-25 |

No nulls in the three Favorita files. All 54 stores in transactions.csv are in stores.csv, and there are no duplicate store-date rows.

## Transactions

- **Whole-chain missing dates: 6.** 25 Dec 2013, 2014, 2015 and 2016, 1 Jan 2016, 3 Jan 2016. Treated as closed days. 3 Jan 2016 is a Sunday and not a holiday, so that one may be a missing file; it makes no difference to the weekly averages either way.
- **Late starters: 8 stores.** Store 36 from May 2013, 53 from May 2014, 20, 21, 22, 29 and 42 during 2015, and 52 (Manta) from 20 Apr 2017. Days before a store's first record aren't gaps.
- **Gaps inside a store's own range: 613 store-days.** Concentrated in a few stores: 18 (115 days), 24 (104), 25 (67). Flagged, not filled. Weekly comparisons use average per reporting day, and weeks with fewer than 5 reporting days are marked THIN_WEEK (85 of them).
- **Very low days: 6** below 10% of the store's median.
  - Store 53 on 17 and 18 Apr 2016 (33 and 54): the earthquake. Real.
  - Store 2 on 2 Jan 2016 (6), store 1 on 4 Jan 2016 (10), store 43 on 7 Sep 2016 (5), store 45 on 3 Apr 2017 (292): single days with normal days either side. Likely partial loads. Kept and flagged.
- **Very high days: 39** above 3 times the store's median. 29 are store 25 in Salinas, mostly Carnaval and Christmas. Kept.
- No zero or negative counts.

## Holidays and events

- **Transfers:** 12 holidays are marked `transferred=True`, and there are 12 Transfer rows. All 12 link back by place and year. Two Transfer rows (Cuenca 13 Apr 2017, Ibarra 29 Sep 2017) are named like the original holiday instead of "Traslado ...", so linking on description would have missed them.
- **Two rows on the same date and place: 7 dates.** Christmas bridge days that are also "Additional" days, three earthquake follow-up days that clash with Dia del Trabajo and Mother's Day, and Guayaquil on 24 Jul 2016. All rows kept.
- **Inconsistent types:** Fundacion de Guayaquil is "Holiday" from 2013 to 2016 and "Additional" in 2017; "Fundacion de Guayaquil-1" is "Additional" every year except 2015. Left as given and listed for review. Under my rules both types count as a day off, so the analysis isn't affected.
- Every holiday place has at least one store.

## Contracts

- **One organization:** the export is Department of Finance Canada only.
- **Repeated columns:** "Total Contract Value" and "Original Contract Value" appear twice, plus an "Amendment Value" column. The second copies are "-" on all 4,440 rows. Dropped.
- **Placeholder values:** the export uses "-" for blank. 2,845 rows have no Reporting Period and 2,898 have no Instrument Type, mostly older records. Fiscal year is therefore taken from Contract Date.
- **No duplicate reference numbers.** 3 rows are exact repeats of an earlier row under a different reference number (2008-2009). Excluded from totals and saved separately.
- **Values:** 7 rows with a total of zero or less; 33 negative amendments (decreases, kept). 1,763 C-HIST rows have Original Contract Value of 0 because the older format didn't fill it.
- **Dates:** all parse. 67 rows have an end date before the start date, mostly older records; 1 new contract in the two fiscal years in scope is dated after its own end date.
- **Missing fields:** 1 row with no economic object code (2005). Nothing else missing among vendor, procurement ID, contract date and description.
- **Vendor names:** 1,562 raw names. 206 vendors are written more than one way using only case, punctuation or spacing. After standardizing, 1,228 vendors. 126 pairs are close enough, or share a procurement ID, to need a person's review.
- **Same procurement ID, different vendor names: 106 IDs.** Some are name changes or translations (IBFD North America and Stichting Internationaal Belasting), some are typos (S&P Gobal Canada Corp.). Not merged.
- **Amendment arithmetic:** in 9 procurements at least one amendment doesn't add up (previous total + amendment value differs from the new total by more than $1). The reported totals are kept.
