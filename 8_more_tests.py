# STEP 8: More tests of the forecast, and ideas tried to improve it.
# Run:  python 8_more_tests.py
# Result: data/more_tests.json (shown on the website's "How it was done" tab)

import json
import sqlite3
import pandas as pd

connection = sqlite3.connect("data/dhaka_air.db")
monitors = pd.read_sql("SELECT monitor_id, monitor FROM monitors", connection)
hourly = pd.read_sql("SELECT monitor_id, day, year, month, hour, pm25 FROM hourly", connection)
connection.close()

LEVELS = ["Good", "Moderate", "Unhealthy for sensitive groups", "Unhealthy", "Very unhealthy", "Hazardous"]

def level(pm25):
    # Returns 0 (Good) to 5 (Hazardous), using the US EPA 2024 bands.
    for number, top in enumerate([9.0, 35.4, 55.4, 125.4, 225.4]):
        if pm25 <= top:
            return number
    return 5

def error_percent(predicted, happened):
    return 100 * abs(predicted - happened) / happened

results = {}

# =====================================================================
# TEST 1. Leave one year out.
#   Hide one year, forecast it from the other five, compare. Repeat for every year.
#   This gives many more tests than only forecasting 2022-2024.
#   We also score two "lazy" forecasts, to prove the model is better than guessing:
#     - flat:      the same number all year (the monitor's overall median)
#     - last year: just repeat what happened in the same month one year earlier
# =====================================================================
monthly = hourly.groupby(["monitor_id", "year", "month"])["pm25"].agg(["median", "count"]).reset_index()
monthly = monthly[monthly["count"] >= 360]          # only months with at least 15 days of data

rows = []
for _, test in monthly.iterrows():
    other_years = hourly[(hourly["monitor_id"] == test["monitor_id"]) & (hourly["year"] != test["year"])]
    same_month = other_years[other_years["month"] == test["month"]]
    if same_month["year"].nunique() < 2:
        continue
    model = same_month["pm25"].median()
    flat = other_years["pm25"].median()
    last_year = monthly[(monthly["monitor_id"] == test["monitor_id"]) & (monthly["year"] == test["year"] - 1) & (monthly["month"] == test["month"])]
    rows.append({
        "monitor_id": test["monitor_id"], "year": test["year"], "month": test["month"],
        "model_error": error_percent(model, test["median"]),
        "flat_error": error_percent(flat, test["median"]),
        "last_year_error": error_percent(last_year["median"].iloc[0], test["median"]) if len(last_year) else None,
        "right_level": level(model) == level(test["median"]),
        "flat_right_level": level(flat) == level(test["median"]),
        "within_one_level": abs(level(model) - level(test["median"])) <= 1,
    })
test1 = pd.DataFrame(rows).merge(monitors)
has_last_year = test1[test1["last_year_error"].notna()]
results["leave_one_year_out"] = {
    "tests": len(test1),
    "model_error": round(test1["model_error"].median()),
    "flat_error": round(test1["flat_error"].median()),
    "last_year_error": round(has_last_year["last_year_error"].median()),
    "model_error_same_tests": round(has_last_year["model_error"].median()),
    "right_level": round(100 * test1["right_level"].mean()),
    "flat_right_level": round(100 * test1["flat_right_level"].mean()),
    "within_one_level": round(100 * test1["within_one_level"].mean()),
    "error_by_month": [round(test1[test1["month"] == m]["model_error"].median()) for m in range(1, 13)],
}
print("TEST 1:", results["leave_one_year_out"])

# =====================================================================
# TEST 2. Hour by hour.  Forecast 2022, 2023, 2024 from earlier years, for every month AND hour.
# =====================================================================
parts = []
for test_year in [2022, 2023, 2024]:
    past = hourly[hourly["year"] < test_year].groupby(["monitor_id", "month", "hour"])["pm25"].agg(["median", "count"])
    real = hourly[hourly["year"] == test_year].groupby(["monitor_id", "month", "hour"])["pm25"].agg(["median", "count"])
    both = past.join(real, lsuffix="_past", rsuffix="_real").dropna()
    both = both[(both["count_past"] >= 30) & (both["count_real"] >= 15)]
    parts.append(both)
test2 = pd.concat(parts)
test2["error"] = error_percent(test2["median_past"], test2["median_real"])
test2["level_gap"] = (test2["median_past"].apply(level) - test2["median_real"].apply(level)).abs()
results["hour_by_hour"] = {
    "tests": len(test2),
    "model_error": round(test2["error"].median()),
    "right_level": round(100 * (test2["level_gap"] == 0).mean()),
    "within_one_level": round(100 * (test2["level_gap"] <= 1).mean()),
}
print("TEST 2:", results["hour_by_hour"])

# =====================================================================
# TEST 3. "Out of 10 days".  We forecast how many days in a month are unhealthy or worse.
#   How many days off were we?
# =====================================================================
daily = hourly.groupby(["monitor_id", "day", "year", "month"])["pm25"].mean().reset_index()
daily["level"] = daily["pm25"].apply(level)
rows = []
for test_year in [2022, 2023, 2024]:
    for (monitor_id, month), real in daily[daily["year"] == test_year].groupby(["monitor_id", "month"]):
        past = daily[(daily["year"] < test_year) & (daily["monitor_id"] == monitor_id) & (daily["month"] == month)]
        if len(real) < 20 or past["year"].nunique() < 2:
            continue
        predicted_days = 10 * (past["level"] >= 3).mean()      # level 3 = Unhealthy
        real_days = 10 * (real["level"] >= 3).mean()
        rows.append({"days_off": abs(predicted_days - real_days)})
test3 = pd.DataFrame(rows)
results["days_out_of_10"] = {
    "tests": len(test3),
    "typical_days_off": round(test3["days_off"].median(), 1),
    "within_1_day": round(100 * (test3["days_off"] <= 1).mean()),
    "within_2_days": round(100 * (test3["days_off"] <= 2).mean()),
}
print("TEST 3:", results["days_out_of_10"])

# =====================================================================
# IDEAS TRIED TO IMPROVE THE MODEL.  Each is tested the same way: forecast 2022-2024 from earlier years.
# =====================================================================
hourly["half"] = (pd.to_datetime(hourly["day"]).dt.day > 15).astype(int)    # 0 = days 1-15, 1 = days 16-31
rows = []
for test_year in [2022, 2023, 2024]:
    for monitor_id in monitors["monitor_id"]:
        past = hourly[(hourly["monitor_id"] == monitor_id) & (hourly["year"] < test_year)]
        real = hourly[(hourly["monitor_id"] == monitor_id) & (hourly["year"] == test_year)]
        for month in range(1, 13):
            past_m = past[past["month"] == month]
            real_m = real[real["month"] == month]
            if len(real_m) < 360 or past_m["year"].nunique() < 2:
                continue
            happened = real_m["pm25"].median()
            row = {"month": month, "all_years": error_percent(past_m["pm25"].median(), happened)}

            # Idea A: use only the 3 most recent years.
            recent = past_m[past_m["year"] >= test_year - 3]
            row["recent_3_years"] = error_percent(recent["pm25"].median(), happened)

            # Idea B: if last month was dirtier than usual, nudge this month up by half as much.
            previous_month = month - 1 if month > 1 else 12
            previous_year = test_year if month > 1 else test_year - 1
            last_real = hourly[(hourly["monitor_id"] == monitor_id) & (hourly["year"] == previous_year) & (hourly["month"] == previous_month)]
            last_usual = hourly[(hourly["monitor_id"] == monitor_id) & (hourly["year"] < previous_year) & (hourly["month"] == previous_month)]
            if len(last_real) >= 360 and len(last_usual) > 0:
                ratio = last_real["pm25"].median() / last_usual["pm25"].median()
                row["nudge"] = error_percent(past_m["pm25"].median() * ratio ** 0.5, happened)
                row["nudge_compare"] = row["all_years"]

            # Idea C: split each month into two halves.
            for half in [0, 1]:
                real_half = real_m[real_m["half"] == half]
                if len(real_half) >= 150:
                    row["month_model_" + str(half)] = error_percent(past_m["pm25"].median(), real_half["pm25"].median())
                    row["half_model_" + str(half)] = error_percent(past_m[past_m["half"] == half]["pm25"].median(), real_half["pm25"].median())

            # Idea D: how wide must the "likely range" be to hold 80% of real hours?
            by_hour = past_m.groupby("hour")["pm25"]
            for low, high, name in [(0.10, 0.90, "range_10_90"), (0.075, 0.925, "range_7_92"), (0.05, 0.95, "range_5_95")]:
                inside = (real_m["pm25"] >= real_m["hour"].map(by_hour.quantile(low))) & (real_m["pm25"] <= real_m["hour"].map(by_hour.quantile(high)))
                row[name] = 100 * inside.mean()
            rows.append(row)
ideas = pd.DataFrame(rows)
halves_month = pd.concat([ideas["month_model_0"], ideas["month_model_1"]]).dropna()
halves_half = pd.concat([ideas["half_model_0"], ideas["half_model_1"]]).dropna()
nudged = ideas.dropna(subset=["nudge"])
results["ideas"] = {
    "all_years": round(ideas["all_years"].median(), 1),
    "recent_3_years": round(ideas["recent_3_years"].median(), 1),
    "nudge_before": round(nudged["nudge_compare"].median(), 1),
    "nudge_after": round(nudged["nudge"].median(), 1),
    "half_month_before": round(halves_month.median(), 1),
    "half_month_after": round(halves_half.median(), 1),
    "range_10_90": round(ideas["range_10_90"].mean()),
    "range_7_92": round(ideas["range_7_92"].mean()),
    "range_5_95": round(ideas["range_5_95"].mean()),
}
print("IDEAS:", results["ideas"])

json.dump(results, open("data/more_tests.json", "w"))
print("Saved data/more_tests.json")
