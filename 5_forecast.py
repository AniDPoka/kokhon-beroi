# STEP 5: Make a seasonal forecast and test how accurate it is.
# Run:  python 5_forecast.py
#
# THE MODEL (simple on purpose):
#   "The air in a given month and hour will be like it was in that month and hour in past years."
#   Forecast value = the median of past readings.
#   Likely range = from the 7.5th to the 92.5th percentile of past readings. Tests showed this
#   slightly wider band is what it takes to hold 80% of real hours (see 8_more_tests.py).
#
# THE TEST (called a backtest):
#   Pretend we are in the past. Use only the years before a test year to make the forecast,
#   then compare it with what really happened in the test year.

import json
import sqlite3
import pandas as pd

connection = sqlite3.connect("data/dhaka_air.db")
monitors = pd.read_sql("SELECT monitor_id, monitor FROM monitors", connection)
hourly = pd.read_sql("SELECT monitor_id, day, year, month, hour, pm25 FROM hourly", connection)
# Baridhara has a longer record (2016-2024). We use it to test forecasts several years ahead.
long_record = pd.read_sql(
    "SELECT CAST(strftime('%Y', time) AS INTEGER) AS year, CAST(strftime('%m', time) AS INTEGER) AS month, pm25 "
    "FROM raw_pm25 WHERE monitor_id = 1 AND quality = 'Valid' AND pm25 > 0 AND pm25 < 900 AND time < '2025-01-01'",
    connection,
)
connection.close()


def category(pm25):
    # US EPA 2024 bands for PM2.5
    if pm25 <= 9.0:
        return "Good"
    if pm25 <= 35.4:
        return "Moderate"
    if pm25 <= 55.4:
        return "Unhealthy for sensitive groups"
    if pm25 <= 125.4:
        return "Unhealthy"
    if pm25 <= 225.4:
        return "Very unhealthy"
    return "Hazardous"


# =====================================================================
# PART A. The forecast (uses all years 2019-2024)
# =====================================================================
grouped = hourly.groupby(["monitor_id", "month", "hour"])["pm25"]
forecast = grouped.median().round(1).reset_index().rename(columns={"pm25": "typical"})
forecast["low"] = grouped.quantile(0.075).round(1).values     # bottom of the likely range
forecast["high"] = grouped.quantile(0.925).round(1).values    # top of the likely range
forecast["readings"] = grouped.count().values

# What kind of days to expect: share of days in each category, by monitor and month.
daily = hourly.groupby(["monitor_id", "day", "year", "month"])["pm25"].mean().reset_index()
daily["category"] = daily["pm25"].apply(category)
day_counts = daily.groupby(["monitor_id", "month", "category"]).size().reset_index(name="days")
day_totals = daily.groupby(["monitor_id", "month"]).size().reset_index(name="total_days")
day_mix = day_counts.merge(day_totals, on=["monitor_id", "month"])
day_mix["percent_of_days"] = (100 * day_mix["days"] / day_mix["total_days"]).round(0)
month_typical = daily.groupby(["monitor_id", "month"])["pm25"].median().round(0).reset_index().rename(columns={"pm25": "typical_day"})

print("FORECAST: typical daily PM2.5 by month")
print(month_typical.merge(monitors).pivot(index="monitor", columns="month", values="typical_day"))

# =====================================================================
# PART B. Backtest on all monitors: forecast 2022, 2023, 2024 from the years before
# =====================================================================
test_rows = []
for test_year in [2022, 2023, 2024]:
    past = hourly[hourly["year"] < test_year]
    actual = hourly[hourly["year"] == test_year]
    for monitor_id in monitors["monitor_id"]:
        for month in range(1, 13):
            past_m = past[(past["monitor_id"] == monitor_id) & (past["month"] == month)]
            actual_m = actual[(actual["monitor_id"] == monitor_id) & (actual["month"] == month)]
            # Need enough data on both sides to make a fair comparison.
            if past_m["year"].nunique() < 2 or len(actual_m) < 360:
                continue
            predicted = past_m["pm25"].median()
            happened = actual_m["pm25"].median()
            # How many of the real hours fell inside our "likely range" for that hour?
            low = past_m.groupby("hour")["pm25"].quantile(0.075)
            high = past_m.groupby("hour")["pm25"].quantile(0.925)
            inside = (actual_m["pm25"] >= actual_m["hour"].map(low)) & (actual_m["pm25"] <= actual_m["hour"].map(high))
            # Best 3 hours in a row (start 5am-7pm): did we pick the right time?
            past_hours = past_m.groupby("hour")["pm25"].median()
            real_hours = actual_m.groupby("hour")["pm25"].median()
            best_past = min(range(5, 20), key=lambda h: past_hours[h] + past_hours[h + 1] + past_hours[h + 2])
            best_real = min(range(5, 20), key=lambda h: real_hours[h] + real_hours[h + 1] + real_hours[h + 2])
            real_at_our_pick = (real_hours[best_past] + real_hours[best_past + 1] + real_hours[best_past + 2]) / 3
            real_at_true_best = (real_hours[best_real] + real_hours[best_real + 1] + real_hours[best_real + 2]) / 3
            test_rows.append({
                "monitor_id": monitor_id, "test_year": test_year, "month": month,
                "predicted": round(predicted, 1), "happened": round(happened, 1),
                "error_percent": round(100 * abs(predicted - happened) / happened, 1),
                "same_category": category(predicted) == category(happened),
                "percent_inside_range": round(100 * inside.mean(), 1),
                "best_time_hours_off": abs(best_past - best_real),
                "extra_pollution_percent": round(100 * (real_at_our_pick / real_at_true_best - 1), 1),
            })
backtest = pd.DataFrame(test_rows).merge(monitors)
winter = backtest[backtest["month"].isin([11, 12, 1])]

print("\nBACKTEST, all months:", len(backtest), "monitor-months tested")
def summarise(table):
    return {
        "tests": int(len(table)),
        "typical_error_percent": float(round(table["error_percent"].median(), 0)),
        "same_category_percent": float(round(100 * table["same_category"].mean(), 0)),
        "inside_range_percent": float(round(table["percent_inside_range"].mean(), 0)),
        "best_time_within_1h_percent": float(round(100 * (table["best_time_hours_off"] <= 1).mean(), 0)),
        "extra_pollution_percent": float(round(table["extra_pollution_percent"].median(), 0)),
    }
all_summary = summarise(backtest)
winter_summary = summarise(winter)
print("all months:", all_summary)
print("Nov-Dec-Jan:", winter_summary)
by_monitor = []
for monitor, group in backtest.groupby("monitor"):
    row = summarise(group); row["monitor"] = monitor; by_monitor.append(row)
print(pd.DataFrame(by_monitor).set_index("monitor"))
print("\nNov-Dec-Jan detail:")
print(winter.pivot_table(index="monitor", columns=["test_year", "month"], values="error_percent"))

# =====================================================================
# PART C. How far ahead does it work? (Baridhara, 2016-2024)
#   Train on years up to a "last known year", forecast 1, 2, 3 ... years after it.
# =====================================================================
monthly = long_record.groupby(["year", "month"])["pm25"].agg(["median", "count"]).reset_index()
monthly = monthly[monthly["count"] >= 360]
ahead_rows = []
for last_known_year in range(2018, 2024):
    past = long_record[long_record["year"] <= last_known_year]
    predicted_by_month = past.groupby("month")["pm25"].median()
    last_year_by_month = long_record[long_record["year"] == last_known_year].groupby("month")["pm25"].median()
    for _, row in monthly[monthly["year"] > last_known_year].iterrows():
        month = int(row["month"])
        ahead_rows.append({
            "years_ahead": int(row["year"] - last_known_year), "month": month,
            "error_percent": 100 * abs(predicted_by_month[month] - row["median"]) / row["median"],
            "error_last_year_only": 100 * abs(last_year_by_month[month] - row["median"]) / row["median"] if month in last_year_by_month else None,
            "same_category": category(predicted_by_month[month]) == category(row["median"]),
        })
ahead = pd.DataFrame(ahead_rows)
horizon = ahead.groupby("years_ahead").agg(tests=("error_percent", "size"), typical_error_percent=("error_percent", "median"),
                                           last_year_only_error=("error_last_year_only", "median"), same_category_percent=("same_category", "mean")).reset_index()
horizon["same_category_percent"] = (100 * horizon["same_category_percent"]).round(0)
horizon = horizon.round(0)
print("\nHOW FAR AHEAD (Baridhara): error by years ahead, all months")
print(horizon)
ahead_winter = ahead[ahead["month"].isin([11, 12, 1])]
print("Nov-Dec-Jan only:")
print(ahead_winter.groupby("years_ahead")["error_percent"].agg(["size", "median"]).round(0))

# Year-to-year swing of winter months at Baridhara (shows why exact numbers cannot be promised)
print("\nBaridhara monthly median by year, Nov/Dec/Jan")
print(monthly[monthly["month"].isin([11, 12, 1])].pivot(index="year", columns="month", values="median").round(0))

# =====================================================================
# PART D. Save for the website and Power BI
# =====================================================================
forecast.to_csv("data/forecast_by_hour.csv", index=False)
day_mix.to_csv("data/forecast_day_mix.csv", index=False)
backtest.to_csv("data/backtest_results.csv", index=False)
horizon.to_csv("data/backtest_years_ahead.csv", index=False)

order = ["Good", "Moderate", "Unhealthy for sensitive groups", "Unhealthy", "Very unhealthy", "Hazardous"]
web = {"all": all_summary, "winter": winter_summary, "by_monitor": by_monitor, "horizon": horizon.to_dict("records"), "monitors": {}}
for monitor_id in monitors["monitor_id"]:
    f = forecast[forecast["monitor_id"] == monitor_id]
    low, high, mix, typical_day = [], [], [], []
    for month in range(1, 13):
        fm = f[f["month"] == month].set_index("hour")
        low.append([float(fm["low"][h]) if h in fm.index and fm["readings"][h] >= 20 else None for h in range(24)])
        high.append([float(fm["high"][h]) if h in fm.index and fm["readings"][h] >= 20 else None for h in range(24)])
        dm = day_mix[(day_mix["monitor_id"] == monitor_id) & (day_mix["month"] == month)].set_index("category")
        mix.append([float(dm["percent_of_days"][c]) if c in dm.index else 0.0 for c in order])
        t = month_typical[(month_typical["monitor_id"] == monitor_id) & (month_typical["month"] == month)]
        typical_day.append(float(t["typical_day"].iloc[0]) if len(t) else None)
    web["monitors"][str(int(monitor_id))] = {"low": low, "high": high, "day_mix": mix, "typical_day": typical_day}
json.dump(web, open("data/forecast_data.json", "w"))
print("\nSaved forecast and backtest files in data/")
