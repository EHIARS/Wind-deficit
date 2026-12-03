# Wind-deficit

This repo is created for a Calculus 1 Assignment. The project focuses on calculating wind speed deficiency with respect to a threshold.

## Setup

Install shared dependencies (locally or on Google Colab):

```bash
pip install -r requirements.txt
# or with Google Colab CLI:
colab install -r requirements.txt
```

## Fetching Data

The data is fetched from the [Open-Meteo API](https://open-meteo.com/) (no API key needed). Settings live in `data.yml`; run `python API/fetch.py` to fetch and `python API/validate.py` to validate the latest version in `raw data/`.

Each fetch saves a versioned folder under `raw data/v<UTC_TIMESTAMP>/` containing:
- `hourly_data.csv` — hourly wind speed data (`m/s`)
- `minutely_15_data.csv` — 15-minute wind speed data (`m/s`)
- `description.md` — fetch metadata and record counts

## Preprocessing & Interval Selection

See [`API/description.md`](API/description.md) for full documentation of `API/fetch.py`, `API/prerpocessing.py`, and `API/validate.py`.

`API/prerpocessing.py` loads the latest (or a chosen) version from `raw data/`, cleans invalid values (`< 0 m/s`) and optional IQR outliers, and returns wind speed data (`m/s`) at **hourly**, **15-minute**, or **any custom experimental interval**:

```python
from API.prerpocessing import select_wind_data

df_hourly = select_wind_data("hourly")          # 1h from hourly_data.csv
df_15min = select_wind_data("15min")            # 15min from minutely_15_data.csv
df_30min = select_wind_data("30min")            # resampled mean from 15min data
df_5min = select_wind_data("5min")              # linear interpolation from 15min data
df_clean = select_wind_data("15min", remove_outliers=True)
```

Or run directly to preview standard intervals:

```bash
python API/prerpocessing.py
```

### Main Features
- Fetching wind speed data (`m/s`) from Open-Meteo API (`hourly` and `15-minute`).
- Selecting and resampling data at hourly, 15-minute, or arbitrary experiment intervals.
- Cleaning invalid/missing values and optional Tukey IQR outlier removal.
- Applying time-based linear interpolation to define the wind speed function $v(t)$ with respect to time.
