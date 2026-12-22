"""Profile the raw files and record every data quality check with a count and an example.

Writes output/data_quality_checks.csv, which feeds the Data Quality sheet and notes/data_quality_log.md.
"""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "output"

checks = []


def add_check(dataset, check, count, example, action):
    checks.append({"dataset": dataset, "check": check, "count": int(count),
                   "example": str(example)[:200], "action": action})


def profile(name, df):
    print(f"\n{name}: {len(df):,} rows, {df.shape[1]} columns")
    for col in df.columns:
        print(f"  {col:<45} {str(df[col].dtype):<15} nulls={df[col].isna().sum()}")


# Favorita files
stores = pd.read_csv(RAW / "stores.csv")
trans = pd.read_csv(RAW / "transactions.csv", parse_dates=["date"])
hol = pd.read_csv(RAW / "holidays_events.csv", parse_dates=["date"])

for name, df in [("stores", stores), ("transactions", trans), ("holidays_events", hol)]:
    profile(name, df)
print("\ntransactions date range:", trans["date"].min().date(), "to", trans["date"].max().date())
print("holidays date range:", hol["date"].min().date(), "to", hol["date"].max().date())

dupe_keys = trans.duplicated(["date", "store_nbr"]).sum()
add_check("transactions", "Duplicate store-date rows", dupe_keys, "-", "None found")

unknown_stores = set(trans["store_nbr"]) - set(stores["store_nbr"])
add_check("transactions", "Store numbers not in stores.csv", len(unknown_stores), sorted(unknown_stores) or "-", "None found")

# Dates where no store reported at all are chain-wide closures or missing files, not store gaps.
all_days = pd.date_range(trans["date"].min(), trans["date"].max())
chain_missing = all_days.difference(pd.DatetimeIndex(trans["date"].unique()))
add_check("transactions", "Dates missing for the whole chain", len(chain_missing),
          ", ".join(d.strftime("%Y-%m-%d") for d in chain_missing),
          "Treated as closed days; excluded from daily averages")

# Stores that start reporting after the first date in the file opened late (or joined the data late).
first_day = trans.groupby("store_nbr")["date"].min()
late = first_day[first_day > trans["date"].min() + pd.Timedelta(days=1)]
add_check("transactions", "Stores whose first record is after 2013-01-02", len(late),
          "; ".join(f"store {s}: {d.date()}" for s, d in late.items()),
          "Weeks before a store's first record are not counted as gaps")

# Gaps: days inside a store's own active range with no row, ignoring chain-wide missing dates.
gap_rows = []
for store, grp in trans.groupby("store_nbr"):
    active = pd.date_range(grp["date"].min(), grp["date"].max())
    missing = active.difference(pd.DatetimeIndex(grp["date"])).difference(chain_missing)
    for d in missing:
        gap_rows.append((store, d))
gaps = pd.DataFrame(gap_rows, columns=["store_nbr", "date"])
worst = gaps["store_nbr"].value_counts().head(3)
add_check("transactions", "Store-days missing inside a store's active range", len(gaps),
          "; ".join(f"store {s}: {n} days" for s, n in worst.items()),
          "Flagged; weekly figures use average per reporting day")

# Very low days. 10% of a store's own median is a loose cut-off meant to catch partial-day loads.
store_median = trans.groupby("store_nbr")["transactions"].transform("median")
low = trans[trans["transactions"] < 0.10 * store_median]
add_check("transactions", "Days below 10% of the store's median", len(low),
          "; ".join(f"store {r.store_nbr} {r.date.date()}: {r.transactions}" for r in low.head(4).itertuples()),
          "Flagged and investigated; kept in totals")

high = trans[trans["transactions"] > 3 * store_median]
add_check("transactions", "Days above 3x the store's median", len(high),
          "; ".join(f"store {r.store_nbr} {r.date.date()}: {r.transactions}" for r in high.head(4).itertuples()),
          "Kept; 29 of the 39 are store 25 (Salinas), mostly Carnaval and Christmas")

add_check("transactions", "Zero or negative transaction counts", (trans["transactions"] <= 0).sum(), "-", "None found")

# Holiday table. 'transferred' rows are not observed on their listed date; the Transfer row is the real day off.
transferred = hol[hol["transferred"]]
add_check("holidays_events", "Holidays marked transferred=True", len(transferred),
          "; ".join(f"{r.date.date()} {r.description}" for r in transferred.head(3).itertuples()),
          "Not counted as a day off on the listed date")
transfer_rows = hol[hol["type"] == "Transfer"]
add_check("holidays_events", "Rows of type Transfer (the moved day off)", len(transfer_rows),
          "; ".join(f"{r.date.date()} {r.description}" for r in transfer_rows.head(3).itertuples()),
          "Counted as the observed holiday")
no_traslado = transfer_rows[~transfer_rows["description"].str.contains("Traslado")]
add_check("holidays_events", "Transfer rows whose description lacks 'Traslado'", len(no_traslado),
          "; ".join(f"{r.date.date()} {r.description}" for r in no_traslado.itertuples()),
          "Linked to the original by locale_name and year instead of description")

same_day = hol[hol.duplicated(["date", "locale_name"], keep=False)]
add_check("holidays_events", "Dates with more than one row for the same place", same_day.groupby(["date", "locale_name"]).ngroups,
          "; ".join(f"{d.date()} {loc}" for d, loc in same_day[["date", "locale_name"]].drop_duplicates().head(4).itertuples(index=False)),
          "Both kept; the calendar shows every row for that date")

# The same named holiday labelled with different types in different years.
hol["base_name"] = hol["description"].str.replace(r"^Traslado ", "", regex=True)
type_mix = hol[hol["type"].isin(["Holiday", "Additional"])].groupby(["locale_name", "base_name"])["type"].nunique()
type_mix = type_mix[type_mix > 1]
add_check("holidays_events", "Same holiday name typed differently across years", len(type_mix),
          "; ".join(f"{loc}: {name}" for loc, name in type_mix.index[:3]),
          "Logged for review; type taken as given")

store_places = set(stores["city"]) | set(stores["state"]) | {"Ecuador"}
orphan = sorted(set(hol["locale_name"]) - store_places)
add_check("holidays_events", "Holiday places with no store", len(orphan), ", ".join(orphan) or "-",
          "Kept in the calendar, no transaction comparison")

# Contracts files
con = pd.read_csv(RAW / "contracts_search_export.csv", dtype=str, encoding="utf-8-sig")
profile("contracts", con)

# pandas renames repeated headers with a .1 suffix; these copies are empty in this export.
repeated = [c for c in con.columns if c.endswith(".1")] + ["Amendment Value"]
all_dash = [c for c in repeated if (con[c].fillna("-") == "-").all()]
add_check("contracts", "Repeated or empty value columns in the export", len(all_dash), ", ".join(all_dash),
          "Dropped; the first set of value columns is used")

add_check("contracts", "Organizations in the export", con["Organization"].nunique(),
          ", ".join(con["Organization"].unique()), "Scope is this one department")

add_check("contracts", "Duplicate Reference Numbers", con["Reference Number"].duplicated().sum(), "-", "None found")

for col in ["Vendor Name", "Procurement Identification Number", "Contract Date", "Economic Object Code", "Description of Work English"]:
    missing = con[col].isna() | con[col].str.strip().isin(["", "-"])
    add_check("contracts", f"Missing {col}", missing.sum(),
              ", ".join(con.loc[missing, "Reference Number"].head(3)) or "-", "Flagged MISSING_KEY_FIELD")

total = pd.to_numeric(con["Total Contract Value"], errors="coerce")
original = pd.to_numeric(con["Original Contract Value"], errors="coerce")
amend = pd.to_numeric(con["Contract Amendment Value"], errors="coerce")
add_check("contracts", "Total Contract Value zero or negative", (total <= 0).sum(),
          ", ".join(con.loc[total <= 0, "Reference Number"].head(3)), "Flagged ZERO_OR_NEGATIVE_VALUE")
add_check("contracts", "Negative amendment values", (amend < 0).sum(),
          ", ".join(con.loc[amend < 0, "Reference Number"].head(3)), "Kept as decreases; flagged ZERO_OR_NEGATIVE_VALUE when in scope")
hist = con["Reference Number"].str.startswith("C-HIST")
add_check("contracts", "Historical (C-HIST) rows with Original Contract Value of 0", (hist & (original == 0)).sum(),
          "Older format only fills the total", "Total used as the value for these rows")

dates = {c: pd.to_datetime(con[c], errors="coerce", utc=True)
         for c in ["Contract Date", "Contract Period Start Date", "Contract Period End Date or Delivery Date"]}
bad_parse = sum(d.isna().sum() for d in dates.values())
add_check("contracts", "Unparseable dates", bad_parse, "-", "Flagged DATE_ISSUE")
end_before_start = dates["Contract Period End Date or Delivery Date"] < dates["Contract Period Start Date"]
add_check("contracts", "End date before start date", end_before_start.sum(),
          ", ".join(con.loc[end_before_start, "Reference Number"].head(3)) or "-", "Flagged DATE_ISSUE")

# Raw vendor names that differ only by case, punctuation or spacing.
simple = con["Vendor Name"].str.upper().str.replace(r"[^A-Z0-9]", "", regex=True)
variants = con.groupby(simple)["Vendor Name"].nunique()
add_check("contracts", "Vendors written more than one way (case/punctuation only)", (variants > 1).sum(),
          "; ".join(" | ".join(con.loc[simple == k, "Vendor Name"].unique()[:3]) for k in variants[variants > 1].index[:2]),
          "Standardized in 05_vendor_spend.py")

pid_vendors = con.groupby("Procurement Identification Number")["Vendor Name"].nunique()
add_check("contracts", "Procurement IDs with more than one vendor name", (pid_vendors > 1).sum(),
          ", ".join(pid_vendors[pid_vendors > 1].index[:3]), "Flagged NAME_MATCH_REVIEW, not merged")

amend_rows = (pd.to_numeric(con["Amendment No."], errors="coerce") > 0) | (con["Instrument Type"] == "Amendment")
add_check("contracts", "Amendment rows", amend_rows.sum(), "-", "Linked to the original by Procurement ID")

OUT.mkdir(exist_ok=True)
result = pd.DataFrame(checks)
result.to_csv(OUT / "data_quality_checks.csv", index=False)
print(f"\n{len(result)} checks written")
print(result[["dataset", "check", "count"]].to_string(index=False))
