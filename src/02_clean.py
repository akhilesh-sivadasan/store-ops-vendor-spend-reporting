"""Apply the cleaning rules from notes/decisions_log.md. Nothing is dropped silently: rows get flag
columns, and anything left out of totals is written to data/clean/*_excluded.csv."""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
CLEAN = ROOT / "data" / "clean"
CLEAN.mkdir(parents=True, exist_ok=True)


def clean_store_days():
    stores = pd.read_csv(RAW / "stores.csv")
    trans = pd.read_csv(RAW / "transactions.csv", parse_dates=["date"])

    all_days = pd.date_range(trans["date"].min(), trans["date"].max())
    chain_closed = all_days.difference(pd.DatetimeIndex(trans["date"].unique()))

    # One row per store per day from the store's first record onward, so gaps show up as empty rows.
    frames = []
    for store, grp in trans.groupby("store_nbr"):
        days = pd.DataFrame({"date": pd.date_range(grp["date"].min(), trans["date"].max())})
        days["store_nbr"] = store
        frames.append(days)
    grid = pd.concat(frames, ignore_index=True)
    grid = grid.merge(trans, on=["date", "store_nbr"], how="left").merge(stores, on="store_nbr", how="left")

    grid["is_chain_closed"] = grid["date"].isin(chain_closed)
    grid["is_missing_day"] = grid["transactions"].isna() & ~grid["is_chain_closed"]
    median = grid.groupby("store_nbr")["transactions"].transform("median")
    grid["is_low_day"] = grid["transactions"] < 0.10 * median

    grid.to_csv(CLEAN / "store_days.csv", index=False)
    print(f"store_days: {len(grid):,} rows, {grid['is_missing_day'].sum()} missing days, "
          f"{grid['is_low_day'].sum()} low days")


def clean_holidays():
    hol = pd.read_csv(RAW / "holidays_events.csv", parse_dates=["date"])

    # A holiday with transferred=True was not a day off on its listed date; its Transfer row was.
    hol["observed"] = ~hol["transferred"]
    hol["is_day_off"] = hol["type"].isin(["Holiday", "Transfer", "Additional", "Bridge"]) & hol["observed"]
    hol["is_work_day"] = hol["type"] == "Work Day"

    # Link each Transfer row back to the holiday it replaces: same place, same year, the
    # transferred holiday dated closest before or after it.
    hol["transfer_of"] = ""
    moved = hol[hol["transferred"]]
    for idx, row in hol[hol["type"] == "Transfer"].iterrows():
        candidates = moved[(moved["locale_name"] == row["locale_name"]) & (moved["date"].dt.year == row["date"].year)]
        if len(candidates) == 0:
            continue
        nearest = (candidates["date"] - row["date"]).abs().idxmin()
        hol.loc[idx, "transfer_of"] = f"{candidates.loc[nearest, 'date'].date()} {candidates.loc[nearest, 'description']}"

    hol.to_csv(CLEAN / "holidays_clean.csv", index=False)
    unlinked = ((hol["type"] == "Transfer") & (hol["transfer_of"] == "")).sum()
    print(f"holidays: {len(hol)} rows, {hol['is_day_off'].sum()} observed days off, {unlinked} unlinked transfers")


def fiscal_year(d):
    """Government of Canada fiscal year runs April to March, labelled like 2024-25."""
    start = d.year if d.month >= 4 else d.year - 1
    return f"{start}-{str(start + 1)[-2:]}"


def fiscal_quarter(d):
    return f"Q{((d.month - 4) % 12) // 3 + 1}"


def clean_contracts():
    raw = pd.read_csv(RAW / "contracts_search_export.csv", dtype=str, encoding="utf-8-sig")

    keep = {
        "Reference Number": "reference_number",
        "Procurement Identification Number": "procurement_id",
        "Vendor Name": "vendor_name_raw",
        "Contract Date": "contract_date",
        "Economic Object Code": "economic_object_code",
        "Description of Work English": "description",
        "Contract Period Start Date": "start_date",
        "Contract Period End Date or Delivery Date": "end_date",
        "Total Contract Value": "total_value",
        "Original Contract Value": "original_value",
        "Contract Amendment Value": "amendment_value",
        "Instrument Type": "instrument_type",
        "Amendment No.": "amendment_no",
        "Solicitation Procedure": "solicitation_procedure",
        "Commodity": "commodity",
        "Reporting Period": "reporting_period",
        "Organization": "organization",
    }
    con = raw[list(keep)].rename(columns=keep)

    for col in ["contract_date", "start_date", "end_date"]:
        con[col] = pd.to_datetime(con[col], errors="coerce", utc=True).dt.tz_localize(None).dt.normalize()
    for col in ["total_value", "original_value", "amendment_value"]:
        con[col] = pd.to_numeric(con[col], errors="coerce")
    con["amendment_no"] = pd.to_numeric(con["amendment_no"], errors="coerce").fillna(0).astype(int)
    for col in ["vendor_name_raw", "description", "economic_object_code"]:
        con[col] = con[col].str.strip()

    con["is_historical_format"] = con["reference_number"].str.startswith("C-HIST")
    con["is_amendment"] = (con["amendment_no"] > 0) | (con["instrument_type"] == "Amendment")

    # Value added by this row: a new contract adds its total, an amendment adds only the change.
    con["row_value"] = con["total_value"].where(~con["is_amendment"], con["amendment_value"])

    con["fiscal_year"] = con["contract_date"].apply(fiscal_year)
    con["fiscal_quarter"] = con["contract_date"].apply(fiscal_quarter)
    con["fy_quarter"] = con["fiscal_year"] + " " + con["fiscal_quarter"]
    con["in_scope"] = con["fiscal_year"].isin(["2024-25", "2025-26"])

    # Exact repeats: same procurement, amendment number, vendor, date and value under a different
    # reference number. The first one counts; later copies are excluded from totals and saved.
    dup_cols = ["procurement_id", "amendment_no", "vendor_name_raw", "contract_date", "total_value"]
    con["is_exact_repeat"] = con.duplicated(dup_cols, keep="first")
    con[con["is_exact_repeat"]].to_csv(CLEAN / "contracts_excluded.csv", index=False)

    con.to_csv(CLEAN / "contracts_clean.csv", index=False)
    print(f"contracts: {len(con):,} rows, {con['in_scope'].sum()} in FY2024-25 and FY2025-26, "
          f"{con['is_exact_repeat'].sum()} exact repeats excluded")


clean_store_days()
clean_holidays()
clean_contracts()
