"""Build output/Store_Ops_Vendor_Spend_Report.xlsx.

Summary sheets use formulas (SUMIFS, COUNTIFS, MAXIFS, XLOOKUP) that point at the data_ sheets, so the
numbers can be traced and re-filtered in Excel. Data sheets hold aggregated tables, not raw rows."""
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.drawing.image import Image
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
CLEAN = ROOT / "data" / "clean"
OUT = ROOT / "output"
CHARTS = OUT / "charts"
REPORT = OUT / "Store_Ops_Vendor_Spend_Report.xlsx"

REPORT_MONTH = "2017-07"      # last complete month in transactions.csv
REPORT_QUARTER = "2025-26 Q4"  # last complete fiscal quarter in the contracts export

BOLD = Font(bold=True)
TITLE = Font(bold=True, size=14)
SMALL = Font(size=8, color="666666")
HEADER_FILL = PatternFill("solid", fgColor="D9E1F2")
INPUT_FILL = PatternFill("solid", fgColor="FFF2CC")
NOTE_FILL = PatternFill("solid", fgColor="F2F2F2")
FLAG_HIGH = PatternFill("solid", fgColor="F8CBAD")
FLAG_LOW = PatternFill("solid", fgColor="BDD7EE")
THIN = Side(style="thin", color="BFBFBF")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def write_table(ws, df, start_row=1, start_col=1, number_formats=None):
    """Write a DataFrame with a shaded header row. Returns the row after the last data row."""
    number_formats = number_formats or {}
    for j, col in enumerate(df.columns):
        cell = ws.cell(row=start_row, column=start_col + j, value=str(col))
        cell.font = BOLD
        cell.fill = HEADER_FILL
    for i, row in enumerate(df.itertuples(index=False), start=1):
        for j, value in enumerate(row):
            if pd.isna(value):
                value = None
            elif hasattr(value, "item"):
                value = value.item()
            cell = ws.cell(row=start_row + i, column=start_col + j, value=value)
            fmt = number_formats.get(df.columns[j])
            if fmt:
                cell.number_format = fmt
    return start_row + len(df) + 1


def set_widths(ws, widths):
    for col, width in widths.items():
        ws.column_dimensions[col].width = width


def col_range(sheet, header, df, start_row=1):
    """Absolute range like data_store_month!$D$2:$D$3000 for one column of a data sheet."""
    letter = get_column_letter(list(df.columns).index(header) + 1)
    return f"{sheet}!${letter}${start_row + 1}:${letter}${start_row + len(df)}"


# Data that the summary sheets reference.
days = pd.read_csv(CLEAN / "store_days.csv", parse_dates=["date"])
days["month"] = days["date"].dt.strftime("%Y-%m")
store_month = (days[~days["is_chain_closed"]]
               .groupby(["month", "store_nbr", "city", "state", "type", "cluster"])
               .agg(transactions=("transactions", "sum"), days_reported=("transactions", "count"),
                    missing_days=("is_missing_day", "sum"))
               .reset_index())

store_week = pd.read_csv(OUT / "store_week_tagged.csv", parse_dates=["week_start"])
store_week["week_start"] = store_week["week_start"].dt.date
store_week["month"] = pd.to_datetime(store_week["week_start"]).dt.strftime("%Y-%m")
store_week_cols = ["store_nbr", "city", "state", "type", "cluster", "week_start", "month", "transactions",
                   "days_reported", "avg_daily", "baseline", "vs_baseline", "flag", "week_group"]
store_week = store_week[store_week_cols]

contracts = pd.read_csv(OUT / "contracts_standardized.csv", parse_dates=["contract_date"])
in_scope = contracts[contracts["in_scope"]].copy()
in_scope["counted"] = ~in_scope["is_exact_repeat"]
in_scope["contract_date"] = in_scope["contract_date"].dt.date
data_contracts = in_scope[["reference_number", "procurement_id", "vendor", "vendor_name_raw", "contract_date",
                           "fiscal_year", "fy_quarter", "is_amendment", "total_value", "amendment_value",
                           "row_value", "counted", "description"]].sort_values("contract_date")

quarters = sorted(in_scope["fy_quarter"].unique())
quarter_list = pd.DataFrame({"fy_quarter": quarters, "previous_quarter": [None] + quarters[:-1]})

exceptions = pd.read_csv(OUT / "contract_exceptions.csv")
vendor_q = pd.read_csv(OUT / "vendor_quarter_spend.csv", index_col="vendor")
vendor_long = (data_contracts[data_contracts["counted"]].groupby(["fy_quarter", "vendor"])["row_value"].sum()
               .reset_index().rename(columns={"row_value": "value_added"}))

wb = Workbook()
ws_sum = wb.active
ws_sum.title = "Monthly Summary"
ws_store = wb.create_sheet("Store Performance")
ws_cal = wb.create_sheet("Events Calendar")
ws_vendor = wb.create_sheet("Vendor Spend")
ws_dq = wb.create_sheet("Data Quality")

data_sheets = {
    "data_store_month": store_month,
    "data_store_week": store_week,
    "data_contracts": data_contracts,
    "data_vendor_quarter": vendor_long,
    "data_quarters": quarter_list,
    "data_exceptions": exceptions,
}
for name, df in data_sheets.items():
    ws = wb.create_sheet(name)
    write_table(ws, df, number_formats={"vs_baseline": "0.0%", "avg_daily": "0.0", "baseline": "0.0",
                                        "row_value": "#,##0.00", "total_value": "#,##0.00",
                                        "amendment_value": "#,##0.00", "value_added": "#,##0.00"})
    ws.freeze_panes = "A2"
    for j in range(1, df.shape[1] + 1):
        ws.column_dimensions[get_column_letter(j)].width = 14

# Helper column: marks the largest vendor in each quarter so XLOOKUP can return its name.
ws_vq = wb["data_vendor_quarter"]
n = len(vendor_long)
ws_vq.cell(row=1, column=4, value="largest_in_quarter").font = BOLD
ws_vq.cell(row=1, column=4).fill = HEADER_FILL
for r in range(2, n + 2):
    ws_vq.cell(row=r, column=4, value=f'=IF(C{r}=_xlfn.MAXIFS($C$2:$C${n + 1},$A$2:$A${n + 1},A{r}),A{r},"")')

SM = "data_store_month"
SW = "data_store_week"
DC = "data_contracts"
sm_trans = col_range(SM, "transactions", store_month)
sm_days = col_range(SM, "days_reported", store_month)
sm_month = col_range(SM, "month", store_month)
sm_type = col_range(SM, "type", store_month)
sm_store = col_range(SM, "store_nbr", store_month)
sw_month = col_range(SW, "month", store_week)
sw_flag = col_range(SW, "flag", store_week)
dc_quarter = col_range(DC, "fy_quarter", data_contracts)
dc_value = col_range(DC, "row_value", data_contracts)
dc_amend = col_range(DC, "is_amendment", data_contracts)
dc_counted = col_range(DC, "counted", data_contracts)
ex_quarter = col_range("data_exceptions", "fy_quarter", exceptions)
ex_code = col_range("data_exceptions", "reason_code", exceptions)

# Monthly Summary
ws = ws_sum
ws["A1"] = "Monthly summary: Favorita stores and Department of Finance contracts"
ws["A1"].font = TITLE
ws["A2"] = "Yellow cells can be changed. Every number below is a formula on the data_ sheets."
ws["A2"].font = SMALL

ws["A4"], ws["B4"] = "Month (stores)", REPORT_MONTH
ws["A5"], ws["B5"] = "Previous month", '=TEXT(EDATE(DATEVALUE(B4&"-01"),-1),"yyyy-mm")'
ws["A6"], ws["B6"] = "Same month last year", '=TEXT(EDATE(DATEVALUE(B4&"-01"),-12),"yyyy-mm")'
ws["B4"].fill = INPUT_FILL

ws["A8"], ws["B8"], ws["C8"], ws["D8"], ws["E8"], ws["F8"] = "Store measure", "Month", "Previous month", "Change", "Last year", "Change vs last year"
for c in "ABCDEF":
    ws[f"{c}8"].font = BOLD
    ws[f"{c}8"].fill = HEADER_FILL

rows = [
    ("Total transactions", "SUMIFS({t},{m},{x})", "#,##0"),
    ("Stores reporting", "SUMPRODUCT(({m}={x})*({t}>0))", "0"),
    ("Store-days reported", "SUMIFS({d},{m},{x})", "#,##0"),
    ("Avg daily transactions per store", "SUMIFS({t},{m},{x})/SUMIFS({d},{m},{x})", "#,##0.0"),
]
r = 9
for label, template, fmt in rows:
    ws.cell(row=r, column=1, value=label)
    for col, ref in [(2, "$B$4"), (3, "$B$5"), (5, "$B$6")]:
        cell = ws.cell(row=r, column=col, value="=" + template.format(t=sm_trans, m=sm_month, d=sm_days, x=ref))
        cell.number_format = fmt
    ws.cell(row=r, column=4, value=f"=IFERROR(B{r}/C{r}-1,\"\")").number_format = "0.0%"
    ws.cell(row=r, column=6, value=f"=IFERROR(B{r}/E{r}-1,\"\")").number_format = "0.0%"
    r += 1

ws.cell(row=r, column=1, value="Flagged store-weeks starting in month (high / low)")
ws.cell(row=r, column=2, value=f'=COUNTIFS({sw_month},$B$4,{sw_flag},"HIGH")&" / "&COUNTIFS({sw_month},$B$4,{sw_flag},"LOW")')
ws.cell(row=r, column=3, value=f'=COUNTIFS({sw_month},$B$5,{sw_flag},"HIGH")&" / "&COUNTIFS({sw_month},$B$5,{sw_flag},"LOW")')
ws.cell(row=r, column=5, value=f'=COUNTIFS({sw_month},$B$6,{sw_flag},"HIGH")&" / "&COUNTIFS({sw_month},$B$6,{sw_flag},"LOW")')

r += 2
ws.cell(row=r, column=1, value="Avg daily transactions per store, by store type").font = BOLD
r += 1
for c, label in enumerate(["Store type", "Month", "Previous month", "Change", "Last year", "Change vs last year"], start=1):
    ws.cell(row=r, column=c, value=label).font = BOLD
    ws.cell(row=r, column=c).fill = HEADER_FILL
type_rows_start = r + 1
for store_type in sorted(store_month["type"].unique()):
    r += 1
    ws.cell(row=r, column=1, value=store_type)
    for col, ref in [(2, "$B$4"), (3, "$B$5"), (5, "$B$6")]:
        f = f"=IFERROR(SUMIFS({sm_trans},{sm_month},{ref},{sm_type},$A{r})/SUMIFS({sm_days},{sm_month},{ref},{sm_type},$A{r}),\"\")"
        ws.cell(row=r, column=col, value=f).number_format = "#,##0.0"
    ws.cell(row=r, column=4, value=f"=IFERROR(B{r}/C{r}-1,\"\")").number_format = "0.0%"
    ws.cell(row=r, column=6, value=f"=IFERROR(B{r}/E{r}-1,\"\")").number_format = "0.0%"
type_rows_end = r

r += 2
ws.cell(row=r, column=1, value="Quarter (contracts)")
ws.cell(row=r, column=2, value=REPORT_QUARTER).fill = INPUT_FILL
quarter_cell = f"$B${r}"
r += 1
ws.cell(row=r, column=1, value="Previous quarter")
ws.cell(row=r, column=2, value=f"=_xlfn.XLOOKUP({quarter_cell},data_quarters!$A$2:$A${len(quarter_list) + 1},data_quarters!$B$2:$B${len(quarter_list) + 1},\"\")")
prev_quarter_cell = f"$B${r}"

r += 2
for c, label in enumerate(["Contract measure", "Quarter", "Previous quarter", "Change"], start=1):
    ws.cell(row=r, column=c, value=label).font = BOLD
    ws.cell(row=r, column=c).fill = HEADER_FILL
contract_rows = [
    ("Value added (new contracts + amendments)", "SUMIFS({v},{q},{x},{c},TRUE)", "$#,##0"),
    ("New contracts", "COUNTIFS({q},{x},{a},FALSE,{c},TRUE)", "0"),
    ("Amendments", "COUNTIFS({q},{x},{a},TRUE,{c},TRUE)", "0"),
    ("Value from amendments", "SUMIFS({v},{q},{x},{a},TRUE,{c},TRUE)", "$#,##0"),
    ("Exception rows", "COUNTIFS({eq},{x})", "0"),
    ("Exception rows excluding name review", "COUNTIFS({eq},{x},{ec},\"<>NAME_MATCH_REVIEW\")", "0"),
]
contract_rows_start = r + 1
for label, template, fmt in contract_rows:
    r += 1
    ws.cell(row=r, column=1, value=label)
    for col, ref in [(2, quarter_cell), (3, prev_quarter_cell)]:
        f = "=" + template.format(v=dc_value, q=dc_quarter, a=dc_amend, c=dc_counted, eq=ex_quarter, ec=ex_code, x=ref)
        ws.cell(row=r, column=col, value=f).number_format = fmt
    ws.cell(row=r, column=4, value=f"=IFERROR(B{r}/C{r}-1,\"\")").number_format = "0.0%"
r += 1
nvq = len(vendor_long) + 1
ws.cell(row=r, column=1, value="Largest vendor by value added")
ws.cell(row=r, column=2, value=f"=_xlfn.XLOOKUP({quarter_cell},data_vendor_quarter!$D$2:$D${nvq},data_vendor_quarter!$B$2:$B${nvq},\"\")")
ws.cell(row=r, column=3, value=f"=_xlfn.XLOOKUP({prev_quarter_cell},data_vendor_quarter!$D$2:$D${nvq},data_vendor_quarter!$B$2:$B${nvq},\"\")")
largest_vendor_row = r
r += 1
ws.cell(row=r, column=1, value="Its value added")
ws.cell(row=r, column=2, value=f"=_xlfn.MAXIFS(data_vendor_quarter!$C$2:$C${nvq},data_vendor_quarter!$A$2:$A${nvq},{quarter_cell})").number_format = "$#,##0"
ws.cell(row=r, column=3, value=f"=_xlfn.MAXIFS(data_vendor_quarter!$C$2:$C${nvq},data_vendor_quarter!$A$2:$A${nvq},{prev_quarter_cell})").number_format = "$#,##0"

# Draft notes, written from the numbers this script reads. They describe; they don't explain causes.
jul = store_month[store_month["month"] == "2017-07"]
jun = store_month[store_month["month"] == "2017-06"]
jul_ly = store_month[store_month["month"] == "2016-07"]


def avg(df):
    """Average daily transactions per store: total transactions over store-days reported."""
    return df["transactions"].sum() / df["days_reported"].sum()


qt = pd.read_csv(OUT / "contract_quarter_totals.csv", index_col="fy_quarter")
this_q, prev_q = qt.loc[REPORT_QUARTER], qt.loc[quarters[quarters.index(REPORT_QUARTER) - 1]]
july_flags = store_week[(store_week["month"] == "2017-07") & store_week["flag"].isin(["HIGH", "LOW"])]
july_ly_flags = store_week[(store_week["month"] == "2016-07") & store_week["flag"].isin(["HIGH", "LOW"])]
notes = [
    f"Average daily transactions per store were {avg(jul):,.0f} in July 2017, up {avg(jul) / avg(jun) - 1:.1%} on June "
    f"and {avg(jul) / avg(jul_ly) - 1:.1%} on July 2016. Store 52 (Manta) only opened in April 2017, so this is "
    "measured per store-day rather than as a chain total.",
    f"{len(july_flags)} store-weeks starting in July 2017 moved more than 30% against their 8-week baseline "
    f"(July 2016 had {len(july_ly_flags)}). Most flags in this data fall in December, in Salinas around holidays, "
    "and in Manta after the April 2016 earthquake. See Store Performance.",
    f"Contracts: {int(this_q['rows'])} rows reported in {REPORT_QUARTER} adding ${this_q['value_added']:,.0f}, against "
    f"${prev_q['value_added']:,.0f} the quarter before. Q4 (January-March) was the busiest quarter in both fiscal years "
    "here, which fits year-end buying, but the export doesn't say why.",
    "Name review items are not errors. They are vendor pairs that look alike (or share a procurement ID) and "
    "need a person to confirm before they are combined.",
]
r += 2
ws.cell(row=r, column=1, value="What changed and why (draft notes)").font = BOLD
for note in notes:
    r += 1
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
    cell = ws.cell(row=r, column=1, value="- " + note)
    cell.alignment = Alignment(wrap_text=True, vertical="top")
    ws.row_dimensions[r].height = 48

limits = [
    "Transactions count receipts, not sales value. train.csv (sales by product family) wasn't loaded, so there is no sales mix here.",
    "Favorita data ends 15 Aug 2017 and covers one Ecuadorian chain; it says nothing about why a store moved.",
    "The contracts export covers one department and only contracts over $10,000. Value added is what was reported in "
    "the quarter, not what was paid.",
    "Flags compare a store-week to its own previous 8 weeks. December always flags, and a slow drift never will.",
]
r += 2
ws.cell(row=r, column=1, value="Data limitations").font = BOLD
for line in limits:
    r += 1
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
    cell = ws.cell(row=r, column=1, value=line)
    cell.fill = NOTE_FILL
    cell.alignment = Alignment(wrap_text=True, vertical="top")
    ws.row_dimensions[r].height = 30
r += 2
ws.cell(row=r, column=1, value="Sources: Corporación Favorita via Kaggle (Store Sales - Time Series Forecasting); "
                               "open.canada.ca Proactive Disclosure - Contracts over $10,000.").font = SMALL
set_widths(ws, {"A": 46, "B": 30, "C": 30, "D": 12, "E": 14, "F": 18})

# Store Performance: last 52 full weeks by store type and state, flagged cells shaded.
ws = ws_store
ws["A1"] = "Store performance: avg daily transactions per store, last 52 full weeks"
ws["A1"].font = TITLE
ws["A2"] = ("Each cell is SUMIFS(transactions)/SUMIFS(days reported) from data_store_week. Shaded cells contain at "
            "least one store-week flagged HIGH (red) or LOW (blue) against its own 8-week median (threshold 30%).")
ws["A2"].font = SMALL
# 7 Aug 2017 is the last full week; the file ends on Tuesday 15 Aug.
all_weeks = sorted(store_week["week_start"].unique())
last_week = pd.Timestamp("2017-08-07").date()
weeks = [w for w in all_weeks if w > (pd.Timestamp(last_week) - pd.Timedelta(weeks=52)).date() and w <= last_week]
group_cols = [("type", t) for t in sorted(store_week["type"].unique())] + [("state", s) for s in sorted(store_week["state"].unique())]

sw_week = col_range(SW, "week_start", store_week)
sw_trans = col_range(SW, "transactions", store_week)
sw_days = col_range(SW, "days_reported", store_week)
sw_type = col_range(SW, "type", store_week)
sw_state = col_range(SW, "state", store_week)
header_row = 4
ws.cell(row=header_row - 1, column=2, value="Store type").font = BOLD
ws.cell(row=header_row - 1, column=2 + len([g for g in group_cols if g[0] == "type"]), value="State").font = BOLD
ws.cell(row=header_row, column=1, value="Week starting").font = BOLD
for j, (kind, value) in enumerate(group_cols, start=2):
    cell = ws.cell(row=header_row, column=j, value=value)
    cell.font = BOLD
    cell.fill = HEADER_FILL
    cell.alignment = Alignment(wrap_text=True)
for i, week in enumerate(weeks, start=header_row + 1):
    ws.cell(row=i, column=1, value=week).number_format = "yyyy-mm-dd"
    for j, (kind, value) in enumerate(group_cols, start=2):
        rng = sw_type if kind == "type" else sw_state
        hdr = f"{get_column_letter(j)}${header_row}"
        ws.cell(row=i, column=j, value=f'=IFERROR(SUMIFS({sw_trans},{sw_week},$A{i},{rng},{hdr})/SUMIFS({sw_days},{sw_week},$A{i},{rng},{hdr}),"")').number_format = "#,##0"
last_row = header_row + len(weeks)
last_col = get_column_letter(1 + len(group_cols))
n_types = len([g for g in group_cols if g[0] == "type"])
for first, last, rng in [("B", get_column_letter(1 + n_types), sw_type), (get_column_letter(2 + n_types), last_col, sw_state)]:
    area = f"{first}{header_row + 1}:{last}{last_row}"
    ws.conditional_formatting.add(area, FormulaRule(
        formula=[f'COUNTIFS({sw_week},$A{header_row + 1},{rng},{first}${header_row},{sw_flag},"HIGH")>0'], fill=FLAG_HIGH))
    ws.conditional_formatting.add(area, FormulaRule(
        formula=[f'COUNTIFS({sw_week},$A{header_row + 1},{rng},{first}${header_row},{sw_flag},"LOW")>0'], fill=FLAG_LOW))
ws.freeze_panes = ws.cell(row=header_row + 1, column=2)
ws.column_dimensions["A"].width = 13
for j in range(2, 2 + len(group_cols)):
    ws.column_dimensions[get_column_letter(j)].width = 11
ws.row_dimensions[header_row].height = 45

# Investigation notes and the largest flags, to the right of the table.
note_col = 3 + len(group_cols)
nc = get_column_letter(note_col)
ws.cell(row=3, column=note_col, value="Largest flags and what the data can confirm").font = BOLD
investigations = pd.DataFrame([
    ["53 Manta", "17-18 Apr 2016", "Fell to 33 and 54 transactions (usual ~850)", "Real event: earthquake on the evening of 16 Apr, centred in Manabí. Neighbouring store 54 dipped less; chain-wide no drop.", "Confirmed by timing, location and the holiday table's 'Terremoto Manabi' rows"],
    ["53 Manta", "Weeks of 18 Apr - 16 May 2016", "34%-105% above its 8-week median, five weeks in a row", "Possibly relief and restocking purchases after the earthquake. The data can't say whether other shops in Manta were closed.", "Timing confirmed; cause not confirmed"],
    ["25 Salinas", "Christmas-New Year, Carnaval, and early August and October in most years", "Up to 218% above baseline", "Salinas is a beach resort town, and the same weeks rise every year from 2013 to 2017. Looks seasonal.", "Pattern confirmed; cause not in the data"],
    ["30 Guayaquil", "Week of 3 Apr 2017", "38.5% below baseline, from 2 Apr for about 10 days", "Other Guayaquil stores were normal, so it's store-specific. Could be works, a closure of part of the store, or a feed problem.", "Not explained by this data"],
    ["1 Quito", "Week of 31 Oct 2016", "37.1% below baseline", "2, 3 and 4 Nov were national days off (Difuntos, Independencia de Cuenca, bridge day). Store 1's weekend days are also low, so it looks like a weekday-traffic store.", "Association with the holiday table; consistent with its weekly pattern"],
    ["1, 2 Quito; 43 Esmeraldas", "2 and 4 Jan 2016, 7 Sep 2016", "5-10 transactions in a day", "Single days, next days normal. Most likely partial loads.", "Data problem, likely; kept and flagged as low days"],
], columns=["Store", "When", "What the data shows", "Reading", "Confidence"])
write_table(ws, investigations, start_row=4, start_col=note_col)
for j, width in enumerate([18, 22, 30, 60, 34]):
    ws.column_dimensions[get_column_letter(note_col + j)].width = width
for row in ws.iter_rows(min_row=5, max_row=10, min_col=note_col, max_col=note_col + 4):
    for cell in row:
        cell.alignment = Alignment(wrap_text=True, vertical="top")

flags = pd.read_csv(OUT / "flagged_store_weeks.csv")
top_flags = flags.head(25)[["store_nbr", "city", "type", "week_start", "avg_daily", "baseline", "vs_baseline", "flag"]]
ws.cell(row=13, column=note_col, value="25 largest flagged store-weeks (all 317 are in data_store_week)").font = BOLD
end = write_table(ws, top_flags, start_row=14, start_col=note_col,
                  number_formats={"avg_daily": "#,##0", "baseline": "#,##0", "vs_baseline": "0.0%"})
flag_letter = get_column_letter(note_col + 7)
ws.conditional_formatting.add(f"{flag_letter}15:{flag_letter}{end - 1}", FormulaRule(formula=[f'{flag_letter}15="HIGH"'], fill=FLAG_HIGH))
ws.conditional_formatting.add(f"{flag_letter}15:{flag_letter}{end - 1}", FormulaRule(formula=[f'{flag_letter}15="LOW"'], fill=FLAG_LOW))

chart_row = end + 2
for png in ["weekly_transactions_by_store_type.png", "earthquake_period.png", "top_bottom_movers.png"]:
    img = Image(CHARTS / png)
    img.width, img.height = img.width * 0.45, img.height * 0.45
    ws.add_image(img, f"{nc}{chart_row}")
    chart_row += 24

# Events Calendar
ws = ws_cal
ws["A1"] = "Events calendar: holidays and events by week and region"
ws["A1"].font = TITLE
ws["A2"] = ("Transferred holidays appear on the day they were actually observed. Local holidays sit under the "
            "store's province, with the city named. Events (event) and extra work days (work day) are marked.")
ws["A2"].font = SMALL
calendar = pd.read_csv(OUT / "events_calendar.csv")
end = write_table(ws, calendar, start_row=4)
ws.freeze_panes = "B5"
ws.column_dimensions["A"].width = 12
for j in range(2, calendar.shape[1] + 1):
    ws.column_dimensions[get_column_letter(j)].width = 22
for row in ws.iter_rows(min_row=5, max_row=end - 1, min_col=2, max_col=calendar.shape[1]):
    for cell in row:
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        if cell.value:
            cell.fill = INPUT_FILL

side = calendar.shape[1] + 2
ws.cell(row=4, column=side, value="Event weeks against normal weeks (median change vs each store's 8-week baseline)").font = BOLD
comparison = pd.read_csv(OUT / "event_week_comparison.csv")
end2 = write_table(ws, comparison, start_row=5, start_col=side,
                   number_formats={"median_vs_baseline": "0.0%", "mean_vs_baseline": "0.0%", "share_flagged": "0.0%"})
ws.cell(row=end2, column=side, value="Associations only. Holiday weeks also differ in season, pay dates and weather.").font = SMALL
issues = pd.read_csv(OUT / "holiday_table_issues.csv")
ws.cell(row=end2 + 2, column=side, value="Conflicts and ambiguities in holidays_events.csv").font = BOLD
write_table(ws, issues, start_row=end2 + 3, start_col=side)
ws.column_dimensions[get_column_letter(side)].width = 34
for j in range(1, 5):
    ws.column_dimensions[get_column_letter(side + j)].width = 20
ws.column_dimensions[get_column_letter(side + 3)].width = 70

# Vendor Spend: top vendors by quarter with variance formulas, then the exceptions table.
ws = ws_vendor
ws["A1"] = "Vendor spend: Department of Finance Canada, FY2024-25 and FY2025-26"
ws["A1"].font = TITLE
ws["A2"] = ("Value added = new contract totals plus amendment changes reported in each quarter (Apr-Mar fiscal year). "
            "Quarter cells are SUMIFS on data_contracts. Vendor names are standardized; near matches are not merged.")
ws["A2"].font = SMALL
dc_vendor = col_range(DC, "vendor", data_contracts)
header = ["Vendor"] + quarters + ["FY2024-25", "FY2025-26", "Change", "Change %"]
for j, label in enumerate(header, start=1):
    cell = ws.cell(row=4, column=j, value=label)
    cell.font = BOLD
    cell.fill = HEADER_FILL
top_vendors = list(vendor_q.index[:20])
q_cols = {q: get_column_letter(2 + i) for i, q in enumerate(quarters)}
fy1 = [q_cols[q] for q in quarters if q.startswith("2024-25")]
fy2 = [q_cols[q] for q in quarters if q.startswith("2025-26")]
c_fy1, c_fy2 = get_column_letter(2 + len(quarters)), get_column_letter(3 + len(quarters))
c_chg, c_pct = get_column_letter(4 + len(quarters)), get_column_letter(5 + len(quarters))
row = 4
for vendor in top_vendors + ["All other vendors", "Total"]:
    row += 1
    ws.cell(row=row, column=1, value=vendor)
    for q, letter in q_cols.items():
        if vendor == "Total":
            f = f"=SUMIFS({dc_value},{dc_quarter},{letter}$4,{dc_counted},TRUE)"
        elif vendor == "All other vendors":
            f = f"={letter}{row + 1}-SUM({letter}5:{letter}{row - 1})"
        else:
            f = f"=SUMIFS({dc_value},{dc_vendor},$A{row},{dc_quarter},{letter}$4,{dc_counted},TRUE)"
        ws[f"{letter}{row}"] = f
        ws[f"{letter}{row}"].number_format = "#,##0"
    ws[f"{c_fy1}{row}"] = f"=SUM({fy1[0]}{row}:{fy1[-1]}{row})"
    ws[f"{c_fy2}{row}"] = f"=SUM({fy2[0]}{row}:{fy2[-1]}{row})"
    ws[f"{c_chg}{row}"] = f"={c_fy2}{row}-{c_fy1}{row}"
    ws[f"{c_pct}{row}"] = f'=IF({c_fy1}{row}=0,"new",{c_fy2}{row}/{c_fy1}{row}-1)'
    for c in [c_fy1, c_fy2, c_chg]:
        ws[f"{c}{row}"].number_format = "#,##0"
    ws[f"{c_pct}{row}"].number_format = "0.0%"
    if vendor == "Total":
        for j in range(1, len(header) + 1):
            ws.cell(row=row, column=j).font = BOLD
total_row = row
ws.column_dimensions["A"].width = 44
for j in range(2, len(header) + 1):
    ws.column_dimensions[get_column_letter(j)].width = 12

row += 2
ws.cell(row=row, column=1, value="Exceptions in scope (reason codes)").font = BOLD
row += 1
counts_start = row
for code in ["POSSIBLE_DUPLICATE", "LARGE_AMENDMENT", "ZERO_OR_NEGATIVE_VALUE", "MISSING_KEY_FIELD", "DATE_ISSUE", "NAME_MATCH_REVIEW"]:
    ws.cell(row=row, column=1, value=code)
    ws.cell(row=row, column=2, value=f'=COUNTIFS({ex_code},$A{row})')
    row += 1
row += 1
end = write_table(ws, exceptions.sort_values(["reason_code", "contract_date"]), start_row=row,
                  number_formats={"row_value": "#,##0.00"})

amend = pd.read_csv(OUT / "amendment_links.csv")
amend_scope = amend[amend["procurement_id"].isin(in_scope["procurement_id"])].head(15)
ws.cell(row=end + 1, column=1, value="Largest amended contracts touching the two fiscal years (original vs latest total)").font = BOLD
end = write_table(ws, amend_scope[["procurement_id", "vendor", "first_date", "latest_date", "amendments", "original_value",
                                   "latest_total_value", "change", "change_pct"]],
                  start_row=end + 2, number_formats={"original_value": "#,##0", "latest_total_value": "#,##0",
                                                     "change": "#,##0", "change_pct": "0%"})
img = Image(CHARTS / "contract_value_by_quarter.png")
img.width, img.height = img.width * 0.5, img.height * 0.5
ws.add_image(img, f"{get_column_letter(len(header) + 2)}4")

# Data Quality
ws = ws_dq
ws["A1"] = "Data quality checks"
ws["A1"].font = TITLE
dq = pd.read_csv(OUT / "data_quality_checks.csv")
merges = pd.read_csv(OUT / "vendor_name_merges.csv")
review = pd.read_csv(OUT / "vendor_match_review.csv")
extra = pd.DataFrame([
    ["contracts", "Raw vendor names merged by standardization", int(merges["raw_name_count"].sum()),
     f"{contracts['vendor_name_raw'].nunique()} raw names became {contracts['vendor_key'].nunique()} vendors", "Merged (case, punctuation, legal suffix only)"],
    ["contracts", "Vendor pairs listed for manual review", len(review), "e.g. BELL CANADA / DELL CANADA INC.", "Not merged; NAME_MATCH_REVIEW"],
    ["contracts", "Procurements where a total doesn't equal previous total + amendment", int((amend["rows_where_total_does_not_add_up"] > 0).sum()),
     ", ".join(amend.loc[amend["rows_where_total_does_not_add_up"] > 0, "procurement_id"].head(3)), "Listed in amendment_links.csv; reported totals kept"],
    ["contracts", "Exact repeat rows", int(contracts["is_exact_repeat"].sum()), ", ".join(contracts.loc[contracts["is_exact_repeat"], "reference_number"]),
     "Excluded from totals; saved to contracts_excluded.csv"],
], columns=dq.columns)
dq = pd.concat([dq, extra], ignore_index=True)
end = write_table(ws, dq, start_row=3)
set_widths(ws, {"A": 16, "B": 58, "C": 9, "D": 70, "E": 52})
for r_ in ws.iter_rows(min_row=4, max_row=end - 1):
    for cell in r_:
        cell.alignment = Alignment(wrap_text=True, vertical="top")

wb.save(REPORT)
print(f"saved {REPORT.name}, {REPORT.stat().st_size / 1e6:.1f} MB")

# Expected values from pandas. src/check_report.py compares them with the recalculated workbook.
expected = {
    ("Monthly Summary", "B9"): jul["transactions"].sum(),
    ("Monthly Summary", "C9"): jun["transactions"].sum(),
    ("Monthly Summary", "E9"): jul_ly["transactions"].sum(),
    ("Monthly Summary", "B10"): jul.loc[jul["transactions"] > 0, "store_nbr"].nunique(),
    ("Monthly Summary", "B12"): avg(jul),
    ("Monthly Summary", f"B{contract_rows_start}"): this_q["value_added"],
    ("Monthly Summary", f"C{contract_rows_start}"): prev_q["value_added"],
    ("Monthly Summary", f"B{contract_rows_start + 1}"): this_q["new_contracts"],
    ("Monthly Summary", f"B{contract_rows_start + 2}"): this_q["amendments"],
    ("Monthly Summary", f"B{contract_rows_start + 4}"): (exceptions["fy_quarter"] == REPORT_QUARTER).sum(),
    ("Vendor Spend", f"{c_fy1}{total_row}"): in_scope.loc[in_scope["counted"] & (in_scope["fiscal_year"] == "2024-25"), "row_value"].sum(),
    ("Vendor Spend", f"{c_fy2}{total_row}"): in_scope.loc[in_scope["counted"] & (in_scope["fiscal_year"] == "2025-26"), "row_value"].sum(),
    ("Vendor Spend", "B5"): vendor_q.iloc[0][quarters[0]],
}
for t in sorted(store_month["type"].unique()):
    rr = type_rows_start + sorted(store_month["type"].unique()).index(t)
    expected[("Monthly Summary", f"B{rr}")] = avg(jul[jul["type"] == t])
pd.Series({f"{s}!{c}": v for (s, c), v in expected.items()}).to_csv(OUT / "expected_formula_values.csv", header=["expected"])
print("XLOOKUP cells (need Excel 365 / Excel for the web to calculate):",
      f"Monthly Summary!B{contract_rows_start - 3}", f"Monthly Summary!B{largest_vendor_row}", f"Monthly Summary!C{largest_vendor_row}")
