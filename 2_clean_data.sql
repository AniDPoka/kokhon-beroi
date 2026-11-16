-- STEP 2: Clean the raw data.
-- Each block makes one new table. Read them top to bottom.


-- 2A. readings = only the rows we trust.
--     We remove: rows not marked Valid, error codes (-999, 985), and years outside 2019-2024.
--     strftime() pulls the year, month and hour out of the time text.
DROP TABLE IF EXISTS readings;

CREATE TABLE readings AS
SELECT
    monitor_id,
    time,
    date(time)                           AS day,
    CAST(strftime('%Y', time) AS INTEGER) AS year,
    CAST(strftime('%m', time) AS INTEGER) AS month,
    CAST(strftime('%H', time) AS INTEGER) AS hour,
    pm25
FROM raw_pm25
WHERE quality = 'Valid'
  AND pm25 > 0
  AND pm25 < 900
  AND time >= '2019-01-01'
  AND time <  '2025-01-01';


-- 2B. good_days = days that have at least 18 of their 24 hours.
--     A day with only a few hours would give a misleading picture.
DROP TABLE IF EXISTS good_days;

CREATE TABLE good_days AS
SELECT
    monitor_id,
    day,
    COUNT(*) AS hours_in_day
FROM readings
GROUP BY monitor_id, day
HAVING COUNT(*) >= 18;


-- 2C. hourly = readings that fall on a good day. This is the table we analyse.
--     is_acceptable is 1 when PM2.5 is 35.4 or lower (top of the US EPA "Moderate" band).
DROP TABLE IF EXISTS hourly;

CREATE TABLE hourly AS
SELECT
    readings.monitor_id,
    readings.time,
    readings.day,
    readings.year,
    readings.month,
    readings.hour,
    readings.pm25,
    CASE WHEN readings.pm25 <= 35.4 THEN 1 ELSE 0 END AS is_acceptable
FROM readings
JOIN good_days
  ON good_days.monitor_id = readings.monitor_id
 AND good_days.day        = readings.day;
