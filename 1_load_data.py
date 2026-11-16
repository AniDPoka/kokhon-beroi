# STEP 1: Put the raw CSV files into one SQLite database.
# Run:  python 1_load_data.py
# Result: data/dhaka_air.db with 4 raw tables.

import glob
import sqlite3
import pandas as pd

connection = sqlite3.connect("data/dhaka_air.db")

# ---- Table 1: monitors (7 rows) ----
monitors = pd.read_csv("raw_data/monitors.csv")
monitors.to_sql("monitors", connection, if_exists="replace", index=False)

# ---- Table 2: raw_pm25 (one row per monitor per hour) ----
# 2a. US Embassy files. One file per year. We keep 4 columns.
embassy_files = sorted(glob.glob("raw_data/embassy/*.csv"))
embassy_parts = []
for file in embassy_files:
    embassy_parts.append(pd.read_csv(file))
embassy = pd.concat(embassy_parts)

embassy_clean = pd.DataFrame()
embassy_clean["monitor_id"] = [1] * len(embassy)
# The file writes time like "2024-01-01 01:00 AM". Convert it to "2024-01-01 01:00:00".
embassy_time = pd.to_datetime(embassy["Date (LT)"], format="%Y-%m-%d %I:%M %p")
embassy_clean["time"] = embassy_time.dt.strftime("%Y-%m-%d %H:%M:%S").values
embassy_clean["pm25"] = embassy["Raw Conc."].values
embassy_clean["quality"] = embassy["QC Name"].values      # Valid, Missing, Invalid, Suspect

# 2b. Department of Environment (DoE) monitors. Already quality-checked by the source.
doe = pd.read_csv("raw_data/doe_stations_pm25.csv")
# Replace the file's station name with our monitor_id.
name_to_id = dict(zip(monitors["file_name"], monitors["monitor_id"]))
doe_clean = pd.DataFrame()
doe_clean["monitor_id"] = doe["station"].map(name_to_id)
doe_clean["time"] = doe["time"]
doe_clean["pm25"] = doe["pm25"]
doe_clean["quality"] = "Valid"

raw_pm25 = pd.concat([embassy_clean, doe_clean])
raw_pm25.to_sql("raw_pm25", connection, if_exists="replace", index=False)

# ---- Table 3: weather (one row per hour, whole city) ----
weather = pd.read_csv("raw_data/weather_dhaka.csv")
weather.to_sql("weather", connection, if_exists="replace", index=False)

# ---- Table 4: areas (neighbourhoods people can pick on the website) ----
areas = pd.read_csv("raw_data/areas.csv")
areas.to_sql("areas", connection, if_exists="replace", index=False)

connection.close()
print("Loaded:", len(monitors), "monitors,", len(raw_pm25), "PM2.5 rows,", len(weather), "weather rows,", len(areas), "areas")
