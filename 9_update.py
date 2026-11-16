# STEP 9: Keep the project up to date and check the forecast against reality.
# Run:  python 9_update.py
#
# What it does:
#   A. Downloads new hourly readings from live sensors in Dhaka (OpenAQ, free API key needed).
#      Without a key it skips this part and uses the readings already saved.
#   B. For every finished month, compares what the forecast said with what really happened.
#   C. Saves a scorecard for the website.
#
# To get a key: sign up at https://explore.openaq.org and copy the key from your account page.
# Then, before running:   set OPENAQ_API_KEY=your-key      (Windows)
#                         export OPENAQ_API_KEY=your-key   (Mac / Linux)

import json
import math
import os
import sqlite3
import time
from datetime import datetime, timedelta

import pandas as pd

API_KEY = os.environ.get("OPENAQ_API_KEY", "")
API = "https://api.openaq.org/v3"
LIVE_FILE = "data/live_pm25.csv"

sensors = pd.read_csv("raw_data/live_sensors.csv")
live = pd.read_csv(LIVE_FILE)


# =====================================================================
# PART A. Download new readings (only when a key is set)
# =====================================================================
def ask_openaq(path, params=None):
    import requests                      # only needed for this part:  pip install requests
    time.sleep(1.1)                      # the free plan allows 60 requests a minute
    answer = requests.get(API + path, params=params, headers={"X-API-Key": API_KEY}, timeout=60)
    answer.raise_for_status()
    return answer.json().get("results", [])

def download_sensor(location_id, start_time):
    # 1. A location has several sensors (PM2.5, temperature ...). Find the PM2.5 one.
    location = ask_openaq("/locations/" + str(location_id))
    pm25_sensor = None
    for sensor in location[0].get("sensors", []):
        if sensor.get("parameter", {}).get("name") == "pm25":
            pm25_sensor = sensor["id"]
    if pm25_sensor is None:
        return []
    # 2. Ask for hourly values, 1000 at a time, until there are no more.
    rows = []
    page = 1
    while True:
        results = ask_openaq("/sensors/" + str(pm25_sensor) + "/hours",
                             {"datetime_from": start_time + "+06:00", "limit": 1000, "page": page})
        for item in results:
            value = item.get("value")
            local_time = item["period"]["datetimeFrom"]["local"]          # like 2026-11-14T10:00:00+06:00
            if value is not None and 0 < value < 900:
                rows.append({"location_id": location_id, "time": local_time[:19].replace("T", " "), "pm25": value})
        if len(results) < 1000:
            break
        page += 1
    return rows

if API_KEY:
    new_rows = []
    for _, sensor in sensors.iterrows():
        saved = live[live["location_id"] == sensor["location_id"]]
        # Start one hour after the last saved reading, or from December 2025 for a new sensor.
        if len(saved) > 0:
            start = (pd.to_datetime(saved["time"].max()) + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S")
        else:
            start = "2025-12-01T00:00:00"
        try:
            rows = download_sensor(int(sensor["location_id"]), start)
            print(sensor["sensor"], "- new readings:", len(rows))
            new_rows = new_rows + rows
        except Exception as problem:
            print(sensor["sensor"], "- could not download:", problem)
    if len(new_rows) > 0:
        live = pd.concat([live, pd.DataFrame(new_rows)]).drop_duplicates(["location_id", "time"])
        live.to_csv(LIVE_FILE, index=False)
else:
    print("No OPENAQ_API_KEY set, so no download. Using the", len(live), "readings already saved.")


# =====================================================================
# PART B. Compare the forecast with what happened
# =====================================================================
connection = sqlite3.connect("data/dhaka_air.db")
monitors = pd.read_sql("SELECT * FROM monitors", connection)
hourly = pd.read_sql("SELECT monitor_id, month, hour, pm25 FROM hourly", connection)       # what the model learned from (2019-2024)
embassy_2025 = pd.read_sql(
    "SELECT time, pm25 FROM raw_pm25 WHERE monitor_id = 1 AND quality = 'Valid' AND pm25 > 0 AND pm25 < 900 AND time >= '2025-01-01'",
    connection,
)
connection.close()

LEVELS = ["Good", "Moderate", "Unhealthy for sensitive groups", "Unhealthy", "Very unhealthy", "Hazardous"]

def level(pm25):
    for number, top in enumerate([9.0, 35.4, 55.4, 125.4, 225.4]):
        if pm25 <= top:
            return number
    return 5

def distance_km(lat1, lon1, lat2, lon2):
    return math.sqrt(((lat1 - lat2) * 111.0) ** 2 + ((lon1 - lon2) * 111.0 * math.cos(math.radians(23.8))) ** 2)

def nearest_monitor(lat, lon):
    best_id, best_km = None, None
    for _, monitor in monitors.iterrows():
        km = distance_km(lat, lon, monitor["lat"], monitor["lon"])
        if best_km is None or km < best_km:
            best_id, best_km = int(monitor["monitor_id"]), km
    return best_id, best_km

def cleanest_start(by_hour):
    # Start hour (5am-7pm) of the cleanest 3 hours in a row.
    best = None
    for start in range(5, 20):
        if start in by_hour and start + 1 in by_hour and start + 2 in by_hour:
            value = by_hour[start] + by_hour[start + 1] + by_hour[start + 2]
            if best is None or value < best[1]:
                best = (start, value)
    return best[0] if best else None

# Put every "reality" source in one list: (name, kind, monitor to compare with, km away, readings)
sources = []
embassy_2025["time"] = pd.to_datetime(embassy_2025["time"])
sources.append(("Baridhara monitor", "same monitor", 1, 0.0, embassy_2025))
for _, sensor in sensors.iterrows():
    readings = live[live["location_id"] == sensor["location_id"]].copy()
    if len(readings) == 0:
        continue
    readings["time"] = pd.to_datetime(readings["time"])
    monitor_id, km = nearest_monitor(sensor["lat"], sensor["lon"])
    sources.append((sensor["sensor"] + " sensor", "different sensor", monitor_id, km, readings))

score_rows = []
for name, kind, monitor_id, km, readings in sources:
    readings["year_month"] = readings["time"].dt.strftime("%Y-%m")
    readings["hour"] = readings["time"].dt.hour
    for year_month, real in readings.groupby("year_month"):
        if len(real) < 360:                       # skip months with less than 15 days of data
            continue
        month = int(year_month[5:7])
        learned = hourly[(hourly["monitor_id"] == monitor_id) & (hourly["month"] == month)]
        forecast = learned["pm25"].median()
        happened = real["pm25"].median()
        forecast_hours = learned.groupby("hour")["pm25"].median()
        real_hours = real.groupby("hour")["pm25"].median()
        our_start = cleanest_start(forecast_hours)
        true_start = cleanest_start(real_hours)
        extra = None
        if our_start is not None and true_start is not None:
            at_ours = real_hours[our_start] + real_hours[our_start + 1] + real_hours[our_start + 2]
            at_best = real_hours[true_start] + real_hours[true_start + 1] + real_hours[true_start + 2]
            extra = round(100 * (at_ours / at_best - 1))
        score_rows.append({
            "source": name, "kind": kind, "km_from_monitor": round(km, 1),
            "compared_with": monitors[monitors["monitor_id"] == monitor_id]["monitor"].iloc[0],
            "month": year_month, "hours": len(real),
            "forecast": round(forecast), "happened": round(happened),
            "error_percent": round(100 * abs(forecast - happened) / happened),
            "forecast_level": LEVELS[level(forecast)], "happened_level": LEVELS[level(happened)],
            "levels_apart": abs(level(forecast) - level(happened)),
            "forecast_best_start": our_start, "real_best_start": true_start, "extra_pollution_percent": extra,
        })
scorecard = pd.DataFrame(score_rows).sort_values(["month", "source"])
print("\nSCORECARD: forecast (made from 2019-2024 data) against what happened")
print(scorecard[["source", "month", "forecast", "happened", "error_percent", "forecast_level", "happened_level", "extra_pollution_percent"]].to_string(index=False))

# =====================================================================
# PART C. Is the air right now cleaner or dirtier than usual? (only if readings are fresh)
# =====================================================================
recent = None
all_live = pd.concat([s[4] for s in sources if s[1] == "different sensor"]) if len(sources) > 1 else pd.DataFrame()
if len(all_live) > 0:
    newest = all_live["time"].max()
    if datetime.now() - newest.to_pydatetime() < timedelta(days=3):
        last_14_days = all_live[all_live["time"] > newest - timedelta(days=14)]
        usual = hourly[hourly["month"] == newest.month]["pm25"].median()
        recent = {"until": newest.strftime("%d %b %Y"), "level_now": round(last_14_days["pm25"].median()),
                  "usual": round(usual), "percent_vs_usual": round(100 * (last_14_days["pm25"].median() / usual - 1))}

summary = {
    "checks": len(scorecard),
    "right_level": int((scorecard["levels_apart"] == 0).sum()),
    "within_one_level": int((scorecard["levels_apart"] <= 1).sum()),
    "typical_error": round(scorecard["error_percent"].median()),
    "same_monitor_error": round(scorecard[scorecard["kind"] == "same monitor"]["error_percent"].median()),
    "newest_reading": max(s[4]["time"].max() for s in sources).strftime("%d %b %Y"),
    "updated": datetime.now().strftime("%d %b %Y"),
}
print("\nSummary:", summary)
scorecard.to_csv("data/scorecard.csv", index=False)
json.dump({"summary": summary, "rows": scorecard.to_dict("records"), "recent": recent}, open("data/scorecard.json", "w"))
print("Saved data/scorecard.csv and data/scorecard.json")
