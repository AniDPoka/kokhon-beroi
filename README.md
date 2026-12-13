# Kokhon Beroi? (কখন বেরোই?)

Dhaka Clean Air Hours: the cleanest time of day to go outside in each part of Dhaka, by month.

**Live site:** https://AniDPoka.github.io/kokhon-beroi/

Question: at what time of day is the air cleanest in Dhaka, in each month and area?

## How to run it (in this order)

You need Python with pandas:  `pip install -r requirements.txt`
SQLite comes with Python, so there is nothing else to install.

| Step | File | What it does |
|---|---|---|
| 1 | `python 1_load_data.py` | Puts the raw CSV files into a database (`data/dhaka_air.db`) |
| 2 | `2_clean_data.sql` | Removes bad readings (run for you by step 4) |
| 3 | `3_questions.sql` | Five questions, each answered by one SQL query (run for you by step 4) |
| 4 | `python 4_analysis.py` | Runs the SQL, adds medians, finds the cleanest hours, saves CSVs |
| 5 | `python 5_forecast.py` | Makes the seasonal forecast and tests it on past years (backtest) |
| 8 | `python 8_more_tests.py` | More accuracy tests, and ideas tried to improve the model |
| 9 | `python 9_update.py` | Downloads new sensor readings and scores the forecast against reality |
| 6 | `python 6_build_page.py` | Builds the website `page/index.html` (run it last) |
| 7 | `python 7_check_data.py` | Optional: sanity checks on the data |

For Power BI, load the CSV files in `data/`. Start with `calendar_by_monitor.csv`.

## SQL ideas used
SELECT, WHERE, GROUP BY, HAVING, JOIN, CASE WHEN, COUNT, AVG, ROUND, strftime (dates).

## Where the data comes from
- **Baridhara**: US Embassy monitor, published by AirNow (US State Department and EPA).
- **Farmgate, Darus Salam, Agargaon, Savar, Gazipur, Narayanganj**: Department of Environment
  monitors, from the CAMS-BD dataset (Ansari and Rafi, 2026, Mendeley Data,
  doi:10.17632/hwmzyh5w4w.1, CC BY 4.0). This project uses the quality-checked copy from
  github.com/Reshad-Real/when-dhaka-empties, cut down to these six monitors and 2019-2024.
- **Temperature**: ERA5 weather data via Open-Meteo, from the same repository.
- **Areas**: `raw_data/areas.csv` holds approximate centre points typed in by hand.

## The forecast, in one paragraph
For each monitor, month and hour, the forecast is the median of past readings for that
month and hour. It was tested by forecasting 2022, 2023 and 2024 using only earlier years:
typical error 16% across all months and 13% for November to January, and the right air
quality level 92% of the time for November to January. Against unseen 2025 readings from the same
monitor it was within 7% in all three months (see `data/scorecard.csv`). It is a seasonal outlook and cannot
predict a single day. Tested up to three years ahead, so treat it as valid to the end of 2027.

## Making it update itself
`9_update.py` downloads new hourly readings from nine live sensors in Dhaka through OpenAQ.
It needs a free key from https://explore.openaq.org, set as `OPENAQ_API_KEY`.
`.github/workflows/update.yml` runs every step once a day on GitHub and publishes the page with
GitHub Pages. The setup steps are written at the top of that file.
The download part has not been run yet (it needs your key). Everything after the download was
tested on real OpenAQ readings for the Uttara sensor, saved in `data/live_pm25.csv`.

## Known limits
- Only seven monitors have a public hourly history. Other areas use the nearest monitor.
- Baridhara is nearly complete. The other monitors have gaps. Agargaon has two years only,
  and Savar has three years with at least half their hours.
- The record ends in December 2024.
- The two sources may differ by up to one hour in how they label an hour.
- Farmgate read far lower in late 2023 than in any earlier year; its forecasts are the least reliable.
- The forecast is seasonal. It cannot predict one specific day.

## License
The code (Python, SQL, HTML and the workflow) is released under the [MIT License](LICENSE).

The data in `raw_data/` and the derived files in `data/` are **not** covered by the MIT License;
they keep the terms of their original sources listed above (for example, CAMS-BD is CC BY 4.0
and requires attribution).
