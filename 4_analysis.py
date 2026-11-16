# STEP 4: Run the SQL, analyse the results in Python, save the outputs.
# Run:  python 4_analysis.py
# Result: CSV files in data/ (for Power BI) and data/page_data.json (for the website).

import json
import math
import sqlite3
import pandas as pd

connection = sqlite3.connect("data/dhaka_air.db")

# ---------- A. Run the two SQL files ----------
connection.executescript(open("2_clean_data.sql").read())
connection.executescript(open("3_questions.sql").read())

# ---------- B. Read the result tables into pandas ----------
monitors = pd.read_sql("SELECT * FROM monitors", connection)
areas = pd.read_sql("SELECT * FROM areas", connection)
coverage = pd.read_sql("SELECT * FROM q1_coverage", connection)
calendar = pd.read_sql("SELECT * FROM q2_calendar", connection)
temperature = pd.read_sql("SELECT * FROM q3_temperature", connection)
afternoon = pd.read_sql("SELECT * FROM q4_afternoon_vs_morning", connection)
hour_by_year = pd.read_sql("SELECT * FROM q5_hour_by_year", connection)
hourly = pd.read_sql("SELECT monitor_id, month, hour, pm25 FROM hourly", connection)
connection.close()

print("QUESTION 1: percent of each year with valid data")
print(coverage.pivot(index="monitor", columns="year", values="percent_of_year"))

# ---------- C. Add the median ----------
# SQLite has no MEDIAN function, so we calculate it here.
# The median is the "typical" value: half the hours were cleaner, half were dirtier.
# It is not pulled up by a few extreme hours the way an average is.
median = hourly.groupby(["monitor_id", "month", "hour"])["pm25"].median().round(1).reset_index()
median = median.rename(columns={"pm25": "median_pm25"})
calendar = calendar.merge(median, on=["monitor_id", "month", "hour"])

# Rule: if a month-hour has fewer than 20 readings, we do not trust it.
calendar["enough_data"] = calendar["number_of_readings"] >= 20
print("\nMonth-hour cells with too few readings:", int((~calendar["enough_data"]).sum()), "of", len(calendar))

# ---------- D. Cleanest 3 hours in a row, for each monitor and month ----------
rows = []
for monitor_id in monitors["monitor_id"]:
    for month in range(1, 13):
        one_month = calendar[(calendar["monitor_id"] == monitor_id) & (calendar["month"] == month)]
        one_month = one_month.set_index("hour")["median_pm25"]
        best_start = None
        best_value = None
        worst_value = None
        for start in range(5, 20):                      # windows starting 5am ... 7pm
            window_value = (one_month[start] + one_month[start + 1] + one_month[start + 2]) / 3
            if best_value is None or window_value < best_value:
                best_value = window_value
                best_start = start
            if worst_value is None or window_value > worst_value:
                worst_value = window_value
        rows.append({
            "monitor_id": monitor_id,
            "month": month,
            "best_start_hour": best_start,
            "best_pm25": round(best_value, 1),
            "worst_pm25": round(worst_value, 1),
            "percent_lower": round(100 * (1 - best_value / worst_value)),
        })
best_windows = pd.DataFrame(rows).merge(monitors[["monitor_id", "monitor"]])
print("\nCleanest 3-hour window: start hour (24h clock) by month")
print(best_windows.pivot(index="monitor", columns="month", values="best_start_hour"))
print("\n...and its typical PM2.5")
print(best_windows.pivot(index="monitor", columns="month", values="best_pm25"))

print("\nQUESTION 4: percent of days the afternoon was cleaner than the morning")
print(afternoon.pivot(index="monitor", columns="month", values="percent_days_afternoon_cleaner"))

# ---------- E. Is the cleanest hour the same every year? ----------
# Only use monitor-years with at least half a year of data, and daytime hours 5am-9pm.
daytime = hour_by_year[(hour_by_year["hour"] >= 5) & (hour_by_year["hour"] <= 21)]
daytime = daytime[daytime["number_of_readings"] >= 182]
cleanest_rows = []
for (monitor, year), group in daytime.groupby(["monitor", "year"]):
    cleanest = group.loc[group["average_pm25"].idxmin()]
    cleanest_rows.append({"monitor": monitor, "year": year, "cleanest_hour": int(cleanest["hour"])})
cleanest_by_year = pd.DataFrame(cleanest_rows)
print("\nCleanest daytime hour in each year (24h clock)")
print(cleanest_by_year.pivot(index="monitor", columns="year", values="cleanest_hour"))

# ---------- F. Nearest monitor for each neighbourhood ----------
def distance_km(lat1, lon1, lat2, lon2):
    # Straight-line distance. Good enough inside one city.
    km_per_degree_lat = 111.0
    km_per_degree_lon = 111.0 * math.cos(math.radians(23.8))
    return math.sqrt(((lat1 - lat2) * km_per_degree_lat) ** 2 + ((lon1 - lon2) * km_per_degree_lon) ** 2)

area_rows = []
for _, area in areas.iterrows():
    nearest_id = None
    nearest_km = None
    for _, monitor in monitors.iterrows():
        km = distance_km(area["lat"], area["lon"], monitor["lat"], monitor["lon"])
        if nearest_km is None or km < nearest_km:
            nearest_km = km
            nearest_id = int(monitor["monitor_id"])
    area_rows.append({"area": area["area"], "monitor_id": nearest_id, "km": round(nearest_km, 1)})
area_monitor = pd.DataFrame(area_rows).merge(monitors[["monitor_id", "monitor"]])
print("\nNearest monitor for each area")
print(area_monitor.sort_values("area").to_string(index=False))

# ---------- G. Headline numbers (long-record monitors only, so Agargaon is left out) ----------
long_record = ["Baridhara", "Farmgate", "Darus Salam", "Savar (AERE)", "Gazipur", "Narayanganj"]
november = afternoon[(afternoon["month"] == 11) & afternoon["monitor"].isin(long_record)]
january = best_windows[(best_windows["month"] == 1) & best_windows["monitor"].isin(long_record)]
cleanest_long = cleanest_by_year[cleanest_by_year["monitor"].isin(long_record)]
findings = {
    "nov_low": int(november["percent_days_afternoon_cleaner"].min()),
    "nov_high": int(november["percent_days_afternoon_cleaner"].max()),
    "jan_low": int(round(january["best_pm25"].min())),
    "jan_high": int(round(january["best_pm25"].max())),
    "jan_cut_low": int(january["percent_lower"].min()),
    "jan_cut_high": int(january["percent_lower"].max()),
    "cleanest_first": int(cleanest_long["cleanest_hour"].min()),
    "cleanest_last": int(cleanest_long["cleanest_hour"].max()),
}
print("\nHeadline numbers:", findings)

# ---------- H. Save ----------
calendar.to_csv("data/calendar_by_monitor.csv", index=False)
best_windows.to_csv("data/best_windows.csv", index=False)
afternoon.to_csv("data/afternoon_vs_morning.csv", index=False)
coverage.to_csv("data/coverage.csv", index=False)
temperature.to_csv("data/temperature.csv", index=False)
area_monitor.to_csv("data/area_nearest_monitor.csv", index=False)

# The website needs the numbers as lists: one list of 24 hours for each of the 12 months.
def month_hour_lists(table, value_column):
    result = []
    for month in range(1, 13):
        hours = []
        for hour in range(24):
            row = table[(table["month"] == month) & (table["hour"] == hour)]
            if len(row) == 0 or ("enough_data" in row and not row["enough_data"].iloc[0]):
                hours.append(None)
            else:
                hours.append(float(row[value_column].iloc[0]))
        result.append(hours)
    return result

page_data = {"findings": findings, "temperature": month_hour_lists(temperature, "average_temp_c"), "monitors": [], "areas": []}
for _, monitor in monitors.iterrows():
    one = calendar[calendar["monitor_id"] == monitor["monitor_id"]]
    cov = coverage[coverage["monitor"] == monitor["monitor"]]
    page_data["monitors"].append({
        "id": int(monitor["monitor_id"]),
        "name": monitor["monitor"],
        "location": monitor["location"],
        "operator": monitor["operator"],
        "total_hours": int(cov["valid_hours"].sum()),
        "good_years": int((cov["percent_of_year"] >= 50).sum()),   # years with at least half the hours
        "median": month_hour_lists(one, "median_pm25"),
        "average": month_hour_lists(one, "average_pm25"),
        "acceptable": month_hour_lists(one, "percent_acceptable"),
        "readings": month_hour_lists(one, "number_of_readings"),
    })
for _, area in area_monitor.sort_values("area").iterrows():
    page_data["areas"].append({"name": area["area"], "monitor_id": int(area["monitor_id"]), "km": float(area["km"])})

json.dump(page_data, open("data/page_data.json", "w"))
print("\nSaved CSV files and page_data.json in data/")
