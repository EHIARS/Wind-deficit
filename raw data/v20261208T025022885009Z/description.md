# Wind data v20261208T025022885009Z

## Source
- Fetched at (UTC): 2026-12-08T02:50:22.885009+00:00
- API: open_meteo (https://historical-forecast-api.open-meteo.com/v1/forecast), no API key required
- Data type: historical model analysis; values are model output, not station observations

## Location
- Requested: latitude 16.0544, longitude 108.2022
- Grid point returned: 16.0633, 108.2386; elevation 6.0 m asl
- Timezone: Asia/Ho_Chi_Minh (GMT+7), UTC offset 25200 s

## Variables and units
- Wind speed unit: m/s (`wind_speed_unit: ms`)
- `wind_speed_10m`: wind speed at 10 m above ground, instantaneous value at the timestamp
- `wind_speed_80m`: wind speed at 80 m above ground, instantaneous value at the timestamp

## Time coverage
- Requested range: 2024-04-01 to 2024-04-30
- `date` column: local time with UTC offset; `fetched_at` column: UTC ISO-8601

## Files
### `minutely_15_data.csv`
- Columns: `fetched_at`, `date`, wind_speed_80m, wind_speed_10m
- Interval: 15 minutes; records: 2880
- Actual span: 2024-04-01 00:00:00+07:00 to 2024-04-30 23:45:00+07:00
- Missing values:
  - `wind_speed_80m`: 0 missing
  - `wind_speed_10m`: 0 missing

### `hourly_data.csv`
- Columns: `fetched_at`, `date`, wind_speed_80m, wind_speed_10m
- Output interval: 1h; source hourly records: 720; records: 720
- Aggregation: mean of source hourly values in each 1h window (identity for 1h); `date` is the window start
- Actual span: 2024-04-01 00:00:00+07:00 to 2024-04-30 23:00:00+07:00
- Missing values:
  - `wind_speed_80m`: 0 missing
  - `wind_speed_10m`: 0 missing
