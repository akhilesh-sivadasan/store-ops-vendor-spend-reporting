"""Weekly events calendar by region, and a comparison of event weeks against normal weeks.

The comparison uses each store-week's change against its own trailing 8-week median (from
03_store_performance.py), so it describes association with the calendar, not cause."""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CLEAN = ROOT / "data" / "clean"
OUT = ROOT / "output"

hol = pd.read_csv(CLEAN / "holidays_clean.csv", parse_dates=["date"])
stores = pd.read_csv(ROOT / "data" / "raw" / "stores.csv")
weekly = pd.read_csv(OUT / "store_week.csv", parse_dates=["week_start"])

hol["week_start"] = hol["date"] - pd.to_timedelta(hol["date"].dt.weekday, unit="D")
city_state = stores.drop_duplicates("city").set_index("city")["state"]

# Which region column each row belongs to in the calendar grid.
hol["region"] = "National"
hol.loc[hol["locale"] == "Regional", "region"] = hol["locale_name"]
hol.loc[hol["locale"] == "Local", "region"] = hol["locale_name"].map(city_state)


def short_label(row):
    label = row["description"]
    if row["locale"] == "Local":
        label = f"{row['locale_name']}: {label}"
    if row["type"] == "Work Day":
        label += " (work day)"
    elif row["type"] == "Event":
        label += " (event)"
    return label


# Holidays that were moved are shown on their Transfer date only.
shown = hol[hol["observed"]].copy()
shown["label"] = shown.apply(short_label, axis=1)

data_weeks = pd.date_range(weekly["week_start"].min(), weekly["week_start"].max(), freq="7D")
regions = ["National"] + sorted(stores["state"].unique())
calendar = (shown[shown["week_start"].isin(data_weeks)]
            .groupby(["week_start", "region"])["label"]
            .apply(lambda s: "; ".join(dict.fromkeys(s)))
            .unstack()
            .reindex(index=data_weeks, columns=regions)
            .fillna(""))
calendar.index.name = "week_start"
calendar.to_csv(OUT / "events_calendar.csv")
print(f"calendar: {len(calendar)} weeks x {len(regions)} regions, {int((calendar != '').sum().sum())} filled cells")

# Tag each store-week with the calendar items that apply to that store.
store_week_events = []
for store in stores.itertuples():
    applies = shown[(shown["locale"] == "National")
                    | ((shown["locale"] == "Regional") & (shown["locale_name"] == store.state))
                    | ((shown["locale"] == "Local") & (shown["locale_name"] == store.city))]
    for week, grp in applies.groupby("week_start"):
        store_week_events.append({
            "store_nbr": store.store_nbr,
            "week_start": week,
            "national_day_off": bool((grp["is_day_off"] & (grp["locale"] == "National")).any()),
            "local_day_off": bool((grp["is_day_off"] & (grp["locale"] != "National")).any()),
            "event": bool(((grp["type"] == "Event") & ~grp["description"].str.contains("Terremoto")).any()),
            "earthquake": bool(grp["description"].str.contains("Terremoto").any()),
            "carnaval": bool((grp["description"] == "Carnaval").any()),
            "labels": "; ".join(dict.fromkeys(grp["description"])),
        })
tags = pd.DataFrame(store_week_events)
weekly = weekly.merge(tags, on=["store_nbr", "week_start"], how="left")
for col in ["national_day_off", "local_day_off", "event", "earthquake", "carnaval"]:
    weekly[col] = weekly[col].fillna(False).astype(bool)
weekly["labels"] = weekly["labels"].fillna("")

# Weeks touching 21 Dec - 2 Jan get their own group; they dominate any holiday average otherwise.
week_end = weekly["week_start"] + pd.Timedelta(days=6)
weekly["christmas_new_year"] = (((weekly["week_start"].dt.month == 12) & (week_end.dt.day >= 21))
                                | ((week_end.dt.month == 1) & (weekly["week_start"].dt.day <= 2))
                                | ((weekly["week_start"].dt.month == 12) & (week_end.dt.month == 1)))


def week_group(row):
    # One group per store-week, in this order of precedence.
    if row["earthquake"]:
        return "Earthquake weeks (Apr-May 2016)"
    if row["christmas_new_year"]:
        return "Christmas and New Year weeks"
    if row["carnaval"]:
        return "Carnaval weeks"
    if row["national_day_off"]:
        return "Other national day off"
    if row["local_day_off"]:
        return "Local or regional day off"
    if row["event"]:
        return "Event, no day off"
    return "Normal week"


weekly["week_group"] = weekly.apply(week_group, axis=1)
weekly.to_csv(OUT / "store_week_tagged.csv", index=False)

usable = weekly[weekly["vs_baseline"].notna() & ~weekly["is_partial_week"] & (weekly["days_reported"] >= 5)]
order = ["Normal week", "Local or regional day off", "Other national day off", "Carnaval weeks",
         "Event, no day off", "Christmas and New Year weeks", "Earthquake weeks (Apr-May 2016)"]
comparison = (usable.groupby("week_group")
              .agg(store_weeks=("vs_baseline", "size"),
                   median_vs_baseline=("vs_baseline", "median"),
                   mean_vs_baseline=("vs_baseline", "mean"),
                   share_flagged=("flag", lambda s: s.isin(["HIGH", "LOW"]).mean()))
              .reindex(order))
comparison.to_csv(OUT / "event_week_comparison.csv")
print(comparison.round(3).to_string())

by_type = (usable.pivot_table(index="week_group", columns="type", values="vs_baseline", aggfunc="median")
           .reindex(order))
by_type.to_csv(OUT / "event_week_comparison_by_type.csv")
print(by_type.round(3).to_string())

# Problems or ambiguities in the holiday table, for the Data Quality and Events sheets.
issues = []
for (date, place), grp in hol.groupby(["date", "locale_name"]):
    if len(grp) > 1:
        issues.append({"date": date.date(), "place": place, "issue": "More than one row for the same date and place",
                       "detail": " | ".join(f"{t}: {d}" for t, d in zip(grp["type"], grp["description"]))})
for row in hol[(hol["type"] == "Transfer") & ~hol["description"].str.startswith("Traslado")].itertuples():
    issues.append({"date": row.date.date(), "place": row.locale_name, "issue": "Transfer row named like the original holiday",
                   "detail": f"{row.description}; linked to {row.transfer_of}"})
base = hol["description"].str.replace(r"^Traslado ", "", regex=True)
for (place, name), grp in hol[hol["type"].isin(["Holiday", "Additional"])].groupby([hol["locale_name"], base]):
    if grp["type"].nunique() > 1:
        issues.append({"date": "", "place": place, "issue": "Same holiday typed differently in different years",
                       "detail": f"{name}: " + ", ".join(f"{d.year} {t}" for d, t in zip(grp["date"], grp["type"]))})
issues = pd.DataFrame(issues)
issues.to_csv(OUT / "holiday_table_issues.csv", index=False)
print(f"\n{len(issues)} holiday table issues")
print(issues.to_string())
