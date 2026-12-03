# Wind data v20261203T121554146608Z

## Source
- Fetched at (UTC): 2026-12-03T12:15:54.146608+00:00
- API: open_meteo (https://api.open-meteo.com/v1/forecast), no API key required
- Data type: mixed (past days are model analysis, days after today are forecast); values are model output, not station observations

## Location
- Requested: latitude 16.0544, longitude 108.2022
- Grid point returned: 16.0633, 108.2386; elevation 6.0 m asl
- Timezone: Asia/Ho_Chi_Minh (GMT+7), UTC offset 25200 s

## Variables and units
- Wind speed unit: m/s (`wind_speed_unit: ms`)
- `wind_speed_10m`: wind speed at 10 m above ground, instantaneous value at the timestamp
- `wind_speed_80m`: wind speed at 80 m above ground, instantaneous value at the timestamp

## Time coverage
- Requested range: 2026-11-26 to 2026-12-10
- `date` column: local time with UTC offset; `fetched_at` column: UTC ISO-8601

## Files
### `minutely_15_data.csv`
- Columns: `fetched_at`, `date`, wind_speed_80m, wind_speed_10m
- Interval: 15 minutes; records: 1440
- Actual span: 2026-11-26 00:00:00+07:00 to 2026-12-10 23:45:00+07:00
- Missing values:
  - `wind_speed_80m`: 0 missing
  - `wind_speed_10m`: 0 missing

### `hourly_data.csv`
- Columns: `fetched_at`, `date`, wind_speed_80m, wind_speed_10m
- Output interval: 1h; source hourly records: 360; records: 360
- Aggregation: mean of source hourly values in each 1h window (identity for 1h); `date` is the window start
- Actual span: 2026-11-26 00:00:00+07:00 to 2026-12-10 23:00:00+07:00
- Missing values:
  - `wind_speed_80m`: 0 missing
  - `wind_speed_10m`: 0 missing
