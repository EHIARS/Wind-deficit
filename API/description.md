# API Module Documentation

This folder contains the data ingestion, validation, and preprocessing scripts for the **Wind-deficit** project. All paths, coordinates, variables, and intervals are read from [`../data.yml`](../data.yml).

```text
data.yml ──▶ API/fetch.py ──▶ raw data/v<UTC_TIMESTAMP>/ ──▶ API/prerpocessing.py
                │                    ├── hourly_data.csv
                ▼                    ├── minutely_15_data.csv
         API/validate.py             └── description.md
```

---

## 1. `fetch.py`

Fetches hourly and 15-minute wind speed data (`m/s`) from the Open-Meteo API, saves each run as a new immutable version under `raw data/`, and validates the output.

### How It Works
1. **Load & validate config**: Reads `data.yml` via `load_config()` and validates required keys, units (`ms`), and `time_interval` using `validate.validate_config()`.
2. **Fetch from Open-Meteo**: Uses `openmeteo_requests` with a 1-hour local request cache (`.cache` at repo root) and automatic retries (5 attempts, backoff factor `0.2`).
3. **Extract & resample**:
   - `extract_time_series()` converts API responses into DataFrames with timezone-aware `date` timestamps (local timezone returned by Open-Meteo) and wind speed columns in `m/s`.
   - `minutely_15_data.csv` is saved at its native 15-minute resolution.
   - `hourly_data.csv` is resampled using `time_interval` from `data.yml` (window mean; identity when `time_interval: 1h`).
4. **Save versioned folder**: Inserts UTC ISO-8601 `fetched_at` as the first column and writes to `raw data/v<YYYYMMDDTHHMMSSffffffZ>/`:
   - `hourly_data.csv`
   - `minutely_15_data.csv`
   - `description.md` (metadata, coordinates, date span via `date_span()`, and NaN counts via `missing_report()`)
5. **Post-fetch check**: Calls `validate.validate_dataset()` to verify files, schema, timestamp spacing, and plausibility bounds.

### Run
```bash
python API/fetch.py
```

---

## 2. `prerpocessing.py`

Loads versioned raw CSVs from `raw data/`, cleans wind speed values (`m/s`), and returns a DataFrame at **hourly**, **15-minute**, or **any custom sampling interval** needed for experiments.

*(Note: the filename is currently spelled `prerpocessing.py` across branches.)*

### Key Functions

- **`load_config()`** — Reads `data.yml` relative to the repository root.
- **`parse_interval(interval)`** — Parses a `pd.Timedelta` or string (including aliases like `"hourly"`, `"15min"`, `"15minute"`, `"15m"`, `"minutely_15"`, `"5min"`, `"30min"`, `"2h"`) and validates that it is strictly positive.
- **`get_raw_csv_path(filename, version=None)`** — Locates `hourly_data.csv` or `minutely_15_data.csv` inside the specified `version` folder, or automatically picks the latest `v*` folder under `raw_data_dir`.
- **`clean_wind_data(df, remove_outliers=False, iqr_multiplier=1.5)`**:
  1. Parses timezone-aware `date`, sorts ascending, and drops duplicate timestamps (keeping the latest).
  2. Replaces physically invalid wind speeds (`< 0 m/s`) with `NaN`.
  3. If `remove_outliers=True`, applies Tukey's IQR rule per wind column, replacing values outside $[Q_1 - k \cdot \text{IQR},\; Q_3 + k \cdot \text{IQR}]$ ($k = \text{iqr\_multiplier}$) with `NaN`.
  4. Fills any `NaN` gaps using time-based linear interpolation (`interpolate(method="time")`).
- **`select_wind_data(interval="1h", version=None, method="mean", remove_outliers=False)`**:
  - **Automatic source selection**: Reads `hourly_data.csv` for whole-hour intervals $\ge 1\text{ h}$ (`1h`, `2h`, `6h`, `1D`) and `minutely_15_data.csv` for sub-hourly or non-whole-hour intervals (`15min`, `5min`, `20min`, `30min`, `45min`, `90min`).
  - **Interval conversion (`method`)**:
    - `"mean"` *(default)*: Averages coarser whole multiples of the native step (matching `fetch.py`), and uses time-based linear interpolation for finer (`5min`) or non-divisible (`20min`) intervals.
    - `"interpolate"`: Always evaluates the piecewise-linear function $v(t)$ directly on the regular target grid.
  - Preserves `fetched_at` (UTC), timezone-aware `date`, and wind speed columns in `m/s`.

### Usage
```python
from API.prerpocessing import select_wind_data

df_hourly = select_wind_data("hourly")
df_15min = select_wind_data("15min")
df_30min = select_wind_data("30min", method="interpolate")
df_clean = select_wind_data("15min", remove_outliers=True)
```

Or preview standard intervals from the terminal:
```bash
python API/prerpocessing.py
```

---

## 3. `validate.py`

Helper module used by `fetch.py` (and runnable standalone via `python API/validate.py [version]`) to check `data.yml` and verify that fetched datasets have matching columns, evenly spaced timestamps, and plausible non-negative wind speeds.
