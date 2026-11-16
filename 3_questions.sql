-- STEP 3: Ask the questions. Each question fills one result table.


-- QUESTION 1. How much data does each monitor have in each year?
--             (8,760 hours = a full year.)
DROP TABLE IF EXISTS q1_coverage;

CREATE TABLE q1_coverage AS
SELECT
    monitors.monitor,
    hourly.year,
    COUNT(*)                         AS valid_hours,
    ROUND(100.0 * COUNT(*) / 8760, 0) AS percent_of_year
FROM hourly
JOIN monitors ON monitors.monitor_id = hourly.monitor_id
GROUP BY monitors.monitor, hourly.year
ORDER BY monitors.monitor, hourly.year;


-- QUESTION 2. THE MAIN ONE. For each monitor, month and hour of the day:
--             what is the average PM2.5, and how often was the air acceptable?
--             AVG(is_acceptable) works because the column holds 1s and 0s.
DROP TABLE IF EXISTS q2_calendar;

CREATE TABLE q2_calendar AS
SELECT
    hourly.monitor_id,
    monitors.monitor,
    hourly.month,
    hourly.hour,
    COUNT(*)                               AS number_of_readings,
    ROUND(AVG(hourly.pm25), 1)             AS average_pm25,
    ROUND(100.0 * AVG(hourly.is_acceptable), 0) AS percent_acceptable
FROM hourly
JOIN monitors ON monitors.monitor_id = hourly.monitor_id
GROUP BY hourly.monitor_id, hourly.month, hourly.hour
ORDER BY hourly.monitor_id, hourly.month, hourly.hour;


-- QUESTION 3. What is the usual temperature for each month and hour?
DROP TABLE IF EXISTS q3_temperature;

CREATE TABLE q3_temperature AS
SELECT
    CAST(strftime('%m', time) AS INTEGER) AS month,
    CAST(strftime('%H', time) AS INTEGER) AS hour,
    ROUND(AVG(temp_c), 1)                 AS average_temp_c
FROM weather
GROUP BY month, hour
ORDER BY month, hour;


-- QUESTION 4. On each day, was the afternoon (2pm-5pm) cleaner than the morning (6am-9am)?
--   Step 1: one row per monitor per day, with the morning and afternoon averages side by side.
DROP TABLE IF EXISTS q4_daily_parts;

CREATE TABLE q4_daily_parts AS
SELECT
    monitor_id,
    day,
    month,
    AVG(CASE WHEN hour IN (6, 7, 8)    THEN pm25 END) AS morning_pm25,
    AVG(CASE WHEN hour IN (14, 15, 16) THEN pm25 END) AS afternoon_pm25
FROM hourly
GROUP BY monitor_id, day;

--   Step 2: count the share of days when the afternoon won.
DROP TABLE IF EXISTS q4_afternoon_vs_morning;

CREATE TABLE q4_afternoon_vs_morning AS
SELECT
    monitors.monitor,
    q4_daily_parts.month,
    COUNT(*)                         AS days_compared,
    ROUND(AVG(morning_pm25), 0)      AS morning_average,
    ROUND(AVG(afternoon_pm25), 0)    AS afternoon_average,
    ROUND(100.0 * AVG(CASE WHEN afternoon_pm25 < morning_pm25 THEN 1 ELSE 0 END), 0) AS percent_days_afternoon_cleaner
FROM q4_daily_parts
JOIN monitors ON monitors.monitor_id = q4_daily_parts.monitor_id
WHERE morning_pm25 IS NOT NULL
  AND afternoon_pm25 IS NOT NULL
GROUP BY monitors.monitor, q4_daily_parts.month
ORDER BY monitors.monitor, q4_daily_parts.month;


-- QUESTION 5. For each monitor and year: average PM2.5 for each hour of the day.
--             (Python uses this to check that the cleanest hour is the same every year.)
DROP TABLE IF EXISTS q5_hour_by_year;

CREATE TABLE q5_hour_by_year AS
SELECT
    monitors.monitor,
    hourly.year,
    hourly.hour,
    COUNT(*)                   AS number_of_readings,
    ROUND(AVG(hourly.pm25), 1) AS average_pm25
FROM hourly
JOIN monitors ON monitors.monitor_id = hourly.monitor_id
GROUP BY monitors.monitor, hourly.year, hourly.hour
ORDER BY monitors.monitor, hourly.year, hourly.hour;
