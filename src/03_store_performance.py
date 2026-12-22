"""Weekly store performance: totals by store, city, type and cluster, week-over-week and
year-over-year changes, and store-weeks that move sharply against their own recent baseline."""
from pathlib import Path

import matplotlib
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
CLEAN = ROOT / "data" / "clean"
OUT = ROOT / "output"
CHARTS = OUT / "charts"
CHARTS.mkdir(parents=True, exist_ok=True)

SOURCE_NOTE = "Source: Corporación Favorita via Kaggle, Store Sales - Time Series Forecasting (transactions.csv)"
BASELINE_WEEKS = 8
FLAG_THRESHOLD = 0.30   # 30% above or below the trailing baseline
MIN_DAYS = 5            # weeks with fewer reporting days are too thin to judge

days = pd.read_csv(CLEAN / "store_days.csv", parse_dates=["date"])

# Weeks run Monday to Sunday and are labelled by the Monday.
days["week_start"] = days["date"] - pd.to_timedelta(days["date"].dt.weekday, unit="D")
open_days = days[~days["is_chain_closed"]]

weekly = (open_days.groupby(["store_nbr", "city", "state", "type", "cluster", "week_start"])
          .agg(transactions=("transactions", "sum"),
               days_reported=("transactions", "count"),
               missing_days=("is_missing_day", "sum"),
               low_days=("is_low_day", "sum"))
          .reset_index())

# Comparing average per reporting day keeps a missing day or a closure from looking like a drop.
weekly["avg_daily"] = weekly["transactions"] / weekly["days_reported"]
weekly = weekly.sort_values(["store_nbr", "week_start"])

# The last week in the file (Aug 14-15 2017) and the first (Jan 1-6 2013) are partial.
last_day = days["date"].max()
last_week_start = last_day - pd.Timedelta(days=last_day.weekday())
if last_day.weekday() == 6:
    last_full_week = last_week_start
else:
    last_full_week = last_week_start - pd.Timedelta(days=7)
first_day = days["date"].min()
first_full_week = first_day + pd.Timedelta(days=(7 - first_day.weekday()) % 7)
weekly["is_partial_week"] = (weekly["week_start"] > last_full_week) | (weekly["week_start"] < first_full_week)

g = weekly.groupby("store_nbr")["avg_daily"]
weekly["wow_change"] = g.pct_change()
weekly["yoy_change"] = g.pct_change(periods=52)

# Baseline is the median of the previous 8 weeks, not including the current week, so a single
# spike can't pull its own baseline up.
weekly["baseline"] = g.transform(lambda s: s.shift(1).rolling(BASELINE_WEEKS, min_periods=6).median())
weekly["vs_baseline"] = weekly["avg_daily"] / weekly["baseline"] - 1
usable = (weekly["days_reported"] >= MIN_DAYS) & ~weekly["is_partial_week"] & weekly["baseline"].notna()
weekly["flag"] = ""
weekly.loc[usable & (weekly["vs_baseline"] >= FLAG_THRESHOLD), "flag"] = "HIGH"
weekly.loc[usable & (weekly["vs_baseline"] <= -FLAG_THRESHOLD), "flag"] = "LOW"
weekly.loc[(weekly["days_reported"] < MIN_DAYS) & ~weekly["is_partial_week"], "flag"] = "THIN_WEEK"

weekly.to_csv(OUT / "store_week.csv", index=False)

# Roll-ups. Per-store averages are used so that stores opening part way through don't read as growth.
full = weekly[~weekly["is_partial_week"]]
by_type = (full.groupby(["type", "week_start"])
           .agg(stores=("store_nbr", "nunique"), transactions=("transactions", "sum"), avg_daily_per_store=("avg_daily", "mean"))
           .reset_index())
by_type["yoy_change"] = by_type.groupby("type")["avg_daily_per_store"].pct_change(periods=52)
by_type.to_csv(OUT / "type_week.csv", index=False)

for level in ["city", "state", "cluster"]:
    (full.groupby([level, "week_start"])
     .agg(stores=("store_nbr", "nunique"), transactions=("transactions", "sum"), avg_daily_per_store=("avg_daily", "mean"))
     .reset_index()
     .to_csv(OUT / f"{level}_week.csv", index=False))

flags = weekly[weekly["flag"].isin(["HIGH", "LOW"])].copy()
flags["abs_move"] = flags["vs_baseline"].abs()
flags.sort_values("abs_move", ascending=False).drop(columns="abs_move").to_csv(OUT / "flagged_store_weeks.csv", index=False)
print(f"{len(full):,} store-weeks, {len(flags)} flagged ({(flags['flag'] == 'HIGH').sum()} high, "
      f"{(flags['flag'] == 'LOW').sum()} low), {(weekly['flag'] == 'THIN_WEEK').sum()} thin weeks")
print("flags by month of year:\n", flags["week_start"].dt.month.value_counts().sort_index().to_string())
print(flags.sort_values("vs_baseline").head(10)[["store_nbr", "city", "week_start", "avg_daily", "baseline", "vs_baseline", "days_reported", "low_days"]].to_string())
print(flags.sort_values("vs_baseline", ascending=False).head(10)[["store_nbr", "city", "week_start", "avg_daily", "baseline", "vs_baseline"]].to_string())

# Earthquake check: 7.8 earthquake on Saturday 16 April 2016, centred in Manabí province.
quake = pd.Timestamp("2016-04-16")
window = days[(days["date"] >= quake - pd.Timedelta(days=28)) & (days["date"] <= quake + pd.Timedelta(days=42))].copy()
window["group"] = window["state"].where(window["state"] == "Manabi", "Rest of chain")
pre = window[window["date"] < quake].groupby("store_nbr")["transactions"].mean()
window["index_to_pre"] = window["transactions"] / window["store_nbr"].map(pre) * 100
quake_daily = window.groupby(["date", "group"])["index_to_pre"].mean().unstack()
quake_stores = window[window["state"] == "Manabi"].pivot(index="date", columns="store_nbr", values="transactions")
quake_daily.join(quake_stores.add_prefix("store_")).to_csv(OUT / "earthquake_window.csv")
print("\nearthquake window, index to 4 pre-quake weeks:")
print(quake_daily.loc["2016-04-14":"2016-05-10"].round(0).to_string())

# Year-over-year movers: last 52 full weeks against the 52 before, stores open for both periods.
end = full["week_start"].max()
recent = full[full["week_start"] > end - pd.Timedelta(weeks=52)]
prior = full[(full["week_start"] <= end - pd.Timedelta(weeks=52)) & (full["week_start"] > end - pd.Timedelta(weeks=104))]
movers = pd.DataFrame({
    "recent_avg_daily": recent.groupby("store_nbr")["avg_daily"].mean(),
    "prior_avg_daily": prior.groupby("store_nbr")["avg_daily"].mean(),
    "prior_weeks": prior.groupby("store_nbr").size(),
}).dropna()
movers = movers[movers["prior_weeks"] >= 50]
movers["change"] = movers["recent_avg_daily"] / movers["prior_avg_daily"] - 1
movers = movers.join(full.drop_duplicates("store_nbr").set_index("store_nbr")[["city", "type"]]).sort_values("change")
movers.to_csv(OUT / "store_yoy_movers.csv")
print(f"\nmovers period: weeks starting {recent['week_start'].min().date()} to {end.date()}")
print(movers.head(5).round(3).to_string())
print(movers.tail(5).round(3).to_string())


def footnote(fig, text=SOURCE_NOTE):
    fig.text(0.01, 0.01, text, fontsize=7, color="#555555")


# Chart 1: weekly average daily transactions per store, by store type.
fig, ax = plt.subplots(figsize=(10, 4.8))
for store_type, grp in by_type.groupby("type"):
    ax.plot(grp["week_start"], grp["avg_daily_per_store"], label=f"Type {store_type}", linewidth=1)
ax.set_title("Average daily transactions per store, by store type, weekly, 2013-2017")
ax.set_ylabel("Transactions per store per day")
ax.set_xlabel("Week starting")
ax.legend(ncol=5, fontsize=8, loc="upper left")
ax.grid(alpha=0.3)
footnote(fig)
fig.tight_layout(rect=(0, 0.03, 1, 1))
fig.savefig(CHARTS / "weekly_transactions_by_store_type.png", dpi=150)
plt.close(fig)

# Chart 2: the earthquake period.
fig, ax = plt.subplots(figsize=(10, 4.8))
for col, colour in [("Manabi", "#c0392b"), ("Rest of chain", "#7f8c8d")]:
    ax.plot(quake_daily.index, quake_daily[col], label=f"{col} stores" if col == "Manabi" else col, color=colour, linewidth=1.4)
ax.axvline(quake, color="black", linestyle="--", linewidth=0.8)
ax.text(quake, ax.get_ylim()[1] * 0.97, " 16 Apr 2016 earthquake", fontsize=8, va="top")
ax.axhline(100, color="#999999", linewidth=0.6)
ax.set_title("Daily transactions around the April 2016 earthquake, indexed to the four weeks before (=100)")
ax.set_ylabel("Index")
ax.set_xlabel("Date")
ax.legend(fontsize=8)
ax.grid(alpha=0.3)
footnote(fig, SOURCE_NOTE + ". Manabi stores: 53 (Manta) and 54 (El Carmen); store 52 opened in 2017.")
fig.tight_layout(rect=(0, 0.03, 1, 1))
fig.savefig(CHARTS / "earthquake_period.png", dpi=150)
plt.close(fig)

# Chart 3: biggest year-over-year movers.
top_bottom = pd.concat([movers.head(5), movers.tail(5)])
labels = [f"Store {s} ({row.city}, {row.type})" for s, row in top_bottom.iterrows()]
fig, ax = plt.subplots(figsize=(9, 4.8))
colours = ["#c0392b" if v < 0 else "#2e86c1" for v in top_bottom["change"]]
ax.barh(labels, top_bottom["change"] * 100, color=colours)
ax.axvline(0, color="black", linewidth=0.6)
ax.set_title("Change in average daily transactions, last 52 weeks vs the 52 before")
ax.set_xlabel(f"% change (weeks starting {recent['week_start'].min():%d %b %Y} to {end:%d %b %Y} vs prior year)")
ax.grid(axis="x", alpha=0.3)
footnote(fig)
fig.tight_layout(rect=(0, 0.03, 1, 1))
fig.savefig(CHARTS / "top_bottom_movers.png", dpi=150)
plt.close(fig)
