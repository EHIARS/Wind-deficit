---
name: wind-data-pipeline
description: >-
  Use this skill when updating data.yml parameters, fetching wind speed data
  from Open-Meteo via API/fetch.py, or building and verifying the data cleaning
  and interpolation pipeline in the Wind-deficit repository.
---

# Wind Data Pipeline

Follow these steps whenever fetching, updating, or validating wind speed data in this repository.

## 1. Check `data.yml` Before Running

Verify the settings in `data.yml`:
- `api_url`: Open-Meteo forecast endpoint (`https://api.open-meteo.com/v1/forecast`).
- `param.latitude` / `param.longitude`: Target location coordinates.
- `param.hourly` and `param.minutely_15`: Non-empty lists of wind variables (e.g., `wind_speed_80m`, `wind_speed_10m`).
- `param.wind_speed_unit`: Must stay `ms` (m/s) unless the whole group changes the unit convention.
- `time_interval`: Must be `1h` or a whole-hour multiple (e.g., `2h`, `6h`); enforced by `validate_interval()` in `API/fetch.py`.
- `raw_data_dir`: Base directory for versioned raw outputs relative to repo root (default `raw data`).

## 2. Fetch Raw Wind Data

Run from the repository root:

```bash
python3 API/fetch.py
```

Notes:
- Requests are cached in `.cache.sqlite` at the repo root for 1 hour (`expire_after=3600`).
- Each run writes a new version folder `raw data/v<YYYYMMDDTHHMMSSffffffZ>/` containing `hourly_data.csv`, `minutely_15_data.csv`, and `description.md`.

## 3. Preprocess & Select Interval Data

Use `select_wind_data()` in `API/prerpocessing.py` (or run `python3 API/prerpocessing.py` to preview):

```python
from API.prerpocessing import select_wind_data

df_1h = select_wind_data("hourly")
df_15m = select_wind_data("15min")
df_custom = select_wind_data("30min", method="interpolate", remove_outliers=True)
```

Key guarantees:
1. Reads `raw_data_dir` from `data.yml` and defaults to the latest version folder.
2. Automatically selects `hourly_data.csv` for whole-hour intervals (`>= 1h`) and `minutely_15_data.csv` for sub-hourly or non-whole-hour intervals (`15min`, `30min`, `5min`, `45min`, etc.).
3. Cleans negative speeds (`< 0 m/s`), optionally applies Tukey IQR outlier filtering (`remove_outliers=True`), and fills gaps via time-based linear interpolation.
4. Preserves monotonic timezone-aware `date` timestamps and wind speed units (`m/s`).

## 4. Verification Checklist

Before finishing or committing changes:
- Confirm selected datasets are non-empty, have uniform step equal to the requested interval, have `0` missing values, and keep wind speeds in `m/s`.
- Report version used, row count, date range, missing-value count, and any outliers removed.
- Ensure `.cache*` and `__pycache__/` are not staged in Git (`git status`).
