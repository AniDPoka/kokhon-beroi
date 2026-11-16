# STEP 6 (optional): Simple checks that the data makes sense.
# Run:  python 6_check_data.py

import sqlite3
import pandas as pd

connection = sqlite3.connect("data/dhaka_air.db")
readings = pd.read_sql(
    "SELECT monitors.monitor, readings.day, readings.pm25 "
    "FROM readings JOIN monitors ON monitors.monitor_id = readings.monitor_id",
    connection,
)
connection.close()

# CHECK 1. Basic numbers for each monitor. Look for anything strange.
print("CHECK 1: summary per monitor")
print(readings.groupby("monitor")["pm25"].describe().round(0))

# CHECK 2. Do the monitors agree with each other?
# The embassy monitor and the government monitors are run by different organisations.
# If both are real, polluted days at one should be polluted days at the others.
# 1.0 = perfect agreement, 0 = no relationship.
daily = readings.groupby(["day", "monitor"])["pm25"].mean().unstack()
print("\nCHECK 2: day-to-day agreement between monitors (correlation)")
print(daily.corr().round(2))

# CHECK 3. Does the yearly pattern look like Dhaka? (dirty winter, clean monsoon)
readings["month"] = pd.to_datetime(readings["day"]).dt.month
print("\nCHECK 3: average PM2.5 by month")
print(readings.groupby(["monitor", "month"])["pm25"].mean().round(0).unstack())
