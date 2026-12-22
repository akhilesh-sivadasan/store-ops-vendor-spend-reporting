"""Vendor name standardization, amendment linking, the exceptions list and spend summaries.

Spend is summarized for fiscal years 2024-25 and 2025-26. Amendments are linked across the whole
export, because many contracts in scope started years earlier."""
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

import matplotlib
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
CLEAN = ROOT / "data" / "clean"
OUT = ROOT / "output"

LEGAL_SUFFIXES = {"INC", "INCORPORATED", "LTD", "LIMITED", "LTEE", "CORP", "CORPORATION", "CO", "COMPANY",
                  "LLP", "LLC", "LP", "ULC", "PLC", "GMBH", "SRL", "SENC", "SA", "BV"}
FUZZY_CUTOFF = 0.85
LARGE_AMENDMENT_DOLLARS = 25000
LARGE_AMENDMENT_SHARE = 0.50

con = pd.read_csv(CLEAN / "contracts_clean.csv", parse_dates=["contract_date", "start_date", "end_date"],
                  dtype={"procurement_id": str, "economic_object_code": str})


def vendor_key(name):
    """Upper case, no accents or punctuation, legal suffixes removed from the end."""
    text = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode()
    text = text.upper().replace("&", " AND ")
    text = "".join(ch if ch.isalnum() else " " for ch in text)
    words = text.split()
    if words and words[0] == "THE":
        words = words[1:]
    # Strip from the end only, so "CO OPERATORS" or "LIMITED BRANDS" in the middle of a name survive.
    while len(words) > 1 and words[-1] in LEGAL_SUFFIXES:
        words = words[:-1]
    return " ".join(words)


con["vendor_key"] = con["vendor_name_raw"].apply(vendor_key)

# Display name for each standardized vendor: the spelling used most often.
display = (con.groupby("vendor_key")["vendor_name_raw"]
           .agg(lambda s: s.value_counts().index[0]))
con["vendor"] = con["vendor_key"].map(display)

raw_names = con["vendor_name_raw"].nunique()
std_names = con["vendor_key"].nunique()
print(f"{raw_names} raw vendor names collapsed to {std_names} standardized vendors")
collapsed = (con.groupby("vendor_key")["vendor_name_raw"].unique())
collapsed = collapsed[collapsed.apply(len) > 1]
pd.DataFrame({"vendor_key": collapsed.index,
              "raw_names": [" | ".join(v) for v in collapsed.values],
              "raw_name_count": [len(v) for v in collapsed.values]}).to_csv(OUT / "vendor_name_merges.csv", index=False)

# Near matches are listed for a person to check, never merged automatically.
keys = sorted(con["vendor_key"].unique())
review = []
for i, a in enumerate(keys):
    for b in keys[i + 1:]:
        matcher = SequenceMatcher(None, a, b)
        if matcher.real_quick_ratio() < FUZZY_CUTOFF or matcher.quick_ratio() < FUZZY_CUTOFF:
            continue
        score = matcher.ratio()
        if score >= FUZZY_CUTOFF:
            review.append({"name_a": display[a], "name_b": display[b], "similarity": round(score, 3), "reason": "similar spelling"})

# The same procurement ID reported under different vendors is a strong hint that one vendor
# changed its name or that the record has a mistake.
pid_groups = con.groupby("procurement_id")["vendor_key"].unique()
for pid, vkeys in pid_groups[pid_groups.apply(len) > 1].items():
    for i, a in enumerate(vkeys):
        for b in vkeys[i + 1:]:
            review.append({"name_a": display[a], "name_b": display[b],
                           "similarity": round(SequenceMatcher(None, a, b).ratio(), 3),
                           "reason": f"same procurement ID {pid}"})
review = pd.DataFrame(review).drop_duplicates(["name_a", "name_b", "reason"])
review.to_csv(OUT / "vendor_match_review.csv", index=False)
review_names = set(review["name_a"]) | set(review["name_b"])
print(f"{len(review)} vendor pairs listed for manual review")

# Link amendments to the original contract by procurement ID, in date order.
con = con.sort_values(["procurement_id", "contract_date", "amendment_no", "reference_number"])
counted = con[~con["is_exact_repeat"]].copy()
counted["previous_total"] = counted.groupby("procurement_id")["total_value"].shift(1)
counted["expected_total"] = counted["previous_total"] + counted["amendment_value"]
counted["total_mismatch"] = (counted["is_amendment"] & counted["previous_total"].notna()
                             & ((counted["expected_total"] - counted["total_value"]).abs() > 1))

links = []
for pid, grp in counted.groupby("procurement_id"):
    if not grp["is_amendment"].any():
        continue
    first = grp.iloc[0]
    if not first["is_amendment"]:
        original = first["total_value"]
        original_source = "first row in export"
    elif first["original_value"] > 0:
        original = first["original_value"]
        original_source = "Original Contract Value field"
    else:
        original = float("nan")
        original_source = "not in export"
    latest = grp.iloc[-1]["total_value"]
    links.append({
        "procurement_id": pid,
        "vendor": grp.iloc[-1]["vendor"],
        "first_date": first["contract_date"].date(),
        "latest_date": grp.iloc[-1]["contract_date"].date(),
        "amendments": int(grp["is_amendment"].sum()),
        "original_value": original,
        "original_source": original_source,
        "latest_total_value": latest,
        "change": latest - original,
        "change_pct": (latest - original) / original if original and original > 0 else float("nan"),
        "rows_where_total_does_not_add_up": int(grp["total_mismatch"].sum()),
    })
links = pd.DataFrame(links).sort_values("change", ascending=False)
links.to_csv(OUT / "amendment_links.csv", index=False)
print(f"{len(links)} procurements with amendments; {links['rows_where_total_does_not_add_up'].gt(0).sum()} "
      f"where a reported total doesn't equal previous total + amendment")

con = con.merge(counted[["reference_number", "total_mismatch"]], on="reference_number", how="left")
con["total_mismatch"] = con["total_mismatch"].fillna(False).astype(bool)
original_by_pid = links.set_index("procurement_id")["original_value"]
con["original_for_pid"] = con["procurement_id"].map(original_by_pid)

# Exceptions, for rows in the two fiscal years in scope.
scope = con[con["in_scope"]].copy()
exceptions = []


def add_exception(rows, code, detail):
    for row in rows.itertuples():
        exceptions.append({"reference_number": row.reference_number, "procurement_id": row.procurement_id,
                           "vendor": row.vendor, "contract_date": row.contract_date.date(),
                           "fy_quarter": row.fy_quarter, "row_value": row.row_value,
                           "reason_code": code, "detail": detail(row)})


add_exception(scope[scope["is_exact_repeat"]], "POSSIBLE_DUPLICATE",
              lambda r: "Same procurement, amendment no., vendor, date and value as an earlier row")
# Looser duplicate test: same vendor and value within a week under a different procurement ID.
for _, grp in scope.groupby(["vendor_key", "total_value"]):
    if len(grp) < 2 or grp["procurement_id"].nunique() < 2:
        continue
    grp = grp.sort_values("contract_date")
    close = grp["contract_date"].diff().dt.days.le(7)
    if close.any():
        add_exception(grp[close | close.shift(-1, fill_value=False)], "POSSIBLE_DUPLICATE",
                      lambda r: "Same vendor and value within 7 days under another procurement ID")

large = scope[scope["is_amendment"] & (scope["amendment_value"] >= LARGE_AMENDMENT_DOLLARS)
              & (scope["amendment_value"] >= LARGE_AMENDMENT_SHARE * scope["original_for_pid"])]
add_exception(large, "LARGE_AMENDMENT",
              lambda r: f"Amendment of ${r.amendment_value:,.0f} against an original of ${r.original_for_pid:,.0f}")
add_exception(scope[(scope["total_value"] <= 0) | (scope["row_value"] < 0)], "ZERO_OR_NEGATIVE_VALUE",
              lambda r: f"Total ${r.total_value:,.2f}, value added ${r.row_value:,.2f}")
missing = scope[scope[["vendor_name_raw", "procurement_id", "economic_object_code", "description"]]
                .isin(["-", ""]).any(axis=1) | scope["economic_object_code"].isna()]
add_exception(missing, "MISSING_KEY_FIELD", lambda r: "Vendor, procurement ID, object code or description missing")
date_problem = scope[(scope["end_date"] < scope["start_date"])
                     | (~scope["is_amendment"] & (scope["contract_date"] > scope["end_date"]))]
add_exception(date_problem, "DATE_ISSUE",
              lambda r: f"Start {r.start_date.date()}, end {r.end_date.date()}, contract date {r.contract_date.date()}")
add_exception(scope[scope["vendor"].isin(review_names)], "NAME_MATCH_REVIEW",
              lambda r: "Vendor appears in vendor_match_review.csv")

exceptions = pd.DataFrame(exceptions).drop_duplicates(["reference_number", "reason_code"])
exceptions.to_csv(OUT / "contract_exceptions.csv", index=False)
print(f"\n{len(exceptions)} exception rows on {exceptions['reference_number'].nunique()} contracts in scope")
print(exceptions["reason_code"].value_counts().to_string())

# Summaries. Value added = new contract totals plus amendment changes reported in the quarter.
counted_scope = scope[~scope["is_exact_repeat"]]
quarters = sorted(counted_scope["fy_quarter"].unique())
vendor_q = (counted_scope.pivot_table(index="vendor", columns="fy_quarter", values="row_value", aggfunc="sum", fill_value=0)
            .reindex(columns=quarters, fill_value=0))
vendor_q["total"] = vendor_q.sum(axis=1)
vendor_q = vendor_q.sort_values("total", ascending=False)
vendor_q.to_csv(OUT / "vendor_quarter_spend.csv")

category_q = (counted_scope.pivot_table(index="description", columns="fy_quarter", values="row_value", aggfunc="sum", fill_value=0)
              .reindex(columns=quarters, fill_value=0))
category_q["total"] = category_q.sum(axis=1)
category_q.sort_values("total", ascending=False).to_csv(OUT / "category_quarter_spend.csv")

new_rows = counted_scope[~counted_scope["is_amendment"]]
amend_rows = counted_scope[counted_scope["is_amendment"]]
quarter_totals = pd.DataFrame({
    "rows": counted_scope.groupby("fy_quarter").size(),
    "new_contracts": new_rows.groupby("fy_quarter").size(),
    "amendments": amend_rows.groupby("fy_quarter").size(),
    "value_added": counted_scope.groupby("fy_quarter")["row_value"].sum(),
    "new_contract_value": new_rows.groupby("fy_quarter")["row_value"].sum(),
    "amendment_value": amend_rows.groupby("fy_quarter")["row_value"].sum(),
}).fillna(0)
quarter_totals.index.name = "fy_quarter"
quarter_totals.to_csv(OUT / "contract_quarter_totals.csv")
print("\n", quarter_totals.round(0).to_string())
print("\nTop vendors:\n", vendor_q.head(10)["total"].round(0).to_string())

con.to_csv(OUT / "contracts_standardized.csv", index=False)

fig, ax = plt.subplots(figsize=(9, 4.8))
ax.bar(quarter_totals.index, quarter_totals["new_contract_value"] / 1e6, label="New contracts", color="#2e86c1")
ax.bar(quarter_totals.index, quarter_totals["amendment_value"] / 1e6, bottom=quarter_totals["new_contract_value"] / 1e6,
       label="Amendments (net change)", color="#aed6f1")
ax.set_title("Contract value reported by quarter, Department of Finance Canada, FY2024-25 to FY2025-26")
ax.set_ylabel("$ millions")
ax.set_xlabel("Fiscal quarter (April-March year)")
ax.legend(fontsize=8)
ax.grid(axis="y", alpha=0.3)
fig.text(0.01, 0.01, "Source: open.canada.ca, Proactive Disclosure - Contracts over $10,000 (search export)", fontsize=7, color="#555555")
fig.tight_layout(rect=(0, 0.03, 1, 1))
fig.savefig(OUT / "charts" / "contract_value_by_quarter.png", dpi=150)
plt.close(fig)
