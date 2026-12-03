from datetime import datetime, timezone
from pathlib import Path

import openmeteo_requests
import pandas as pd
import requests_cache
import yaml
from retry_requests import retry

from validate import validate_config, validate_dataset


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = PROJECT_ROOT / "data.yml"


def load_config() -> dict:
    """Load ``data.yml`` (single source of truth for all fetch settings)."""
    with CONFIG_PATH.open(encoding="utf-8") as config_file:
        config = yaml.safe_load(config_file)
    if not isinstance(config, dict):
        raise ValueError(f"Expected a YAML mapping in {CONFIG_PATH}")
    return config


def missing_report(dataframe: pd.DataFrame, variables: list[str]) -> str:
    """Markdown bullet list with the NaN count of each variable."""
    return "".join(
        f"  - `{variable}`: {int(dataframe[variable].isna().sum())} missing\n"
        for variable in variables
    )


def date_span(dataframe: pd.DataFrame) -> str:
    """Actual first and last timestamp (local time) of a dataframe."""
    return f"{dataframe['date'].iloc[0]} to {dataframe['date'].iloc[-1]}"


def extract_time_series(
    response: object, time_series: object, variables: list[str]
) -> pd.DataFrame:
    """Convert an Open-Meteo time series block into a DataFrame.

    ``date`` is converted to the local timezone returned by the API.
    Wind speeds are in m/s (``wind_speed_unit: ms``).
    """
    dataframe = {
        "date": pd.date_range(
            start=pd.to_datetime(time_series.Time(), unit="s", utc=True),
            end=pd.to_datetime(time_series.TimeEnd(), unit="s", utc=True),
            freq=pd.Timedelta(seconds=time_series.Interval()),
            inclusive="left",
        ).tz_convert(response.Timezone().decode())
    }
    for index, variable in enumerate(variables):
        dataframe[variable] = time_series.Variables(index).ValuesAsNumpy()
    return pd.DataFrame(data=dataframe)


def main() -> None:
    config = load_config()
    validate_config(config)
    params = config["param"]
    hourly_variables = params["hourly"]
    minutely_15_variables = params["minutely_15"]
    time_interval = config["time_interval"]
    cache_session = requests_cache.CachedSession(
        str(PROJECT_ROOT / ".cache"), expire_after=3600
    )
    retry_session = retry(cache_session, retries=5, backoff_factor=0.2)
    openmeteo = openmeteo_requests.Client(session=retry_session)
    responses = openmeteo.weather_api(config["api_url"], params=params)
    response = responses[0]

    print(
        f"Coordinates: {abs(response.Latitude())}°"
        f"{'S' if response.Latitude() < 0 else 'N'} "
        f"{abs(response.Longitude())}°"
        f"{'W' if response.Longitude() < 0 else 'E'}"
    )
    print(f"Elevation: {response.Elevation()} m asl")
    print(
        f"Timezone: {response.Timezone().decode()} "
        f"({response.TimezoneAbbreviation().decode()})"
    )
    print(f"Timezone difference to GMT+0: {response.UtcOffsetSeconds()}s")

    minutely_15 = response.Minutely15()
    minutely_15_dataframe = extract_time_series(
        response, minutely_15, minutely_15_variables
    )
    hourly = response.Hourly()
    hourly_dataframe = extract_time_series(response, hourly, hourly_variables)
    hourly_source_records = len(hourly_dataframe)
    hourly_dataframe = (
        hourly_dataframe.set_index("date")
        .resample(time_interval)
        .mean()
        .dropna(how="all")
        .reset_index()
    )

    fetched_time = datetime.now(timezone.utc)
    fetched_at = fetched_time.isoformat(timespec="microseconds")
    minutely_15_dataframe.insert(0, "fetched_at", fetched_at)
    hourly_dataframe.insert(0, "fetched_at", fetched_at)
    version = f"v{fetched_time.strftime('%Y%m%dT%H%M%S%fZ')}"
    version_dir = PROJECT_ROOT / config["raw_data_dir"] / version
    version_dir.mkdir(parents=True, exist_ok=False)

    minutely_15_path = version_dir / "minutely_15_data.csv"
    hourly_path = version_dir / "hourly_data.csv"
    minutely_15_dataframe.to_csv(minutely_15_path, index=False)
    hourly_dataframe.to_csv(hourly_path, index=False)
    minutely_15_interval = int(minutely_15.Interval() // 60)
    now_local = pd.Timestamp.now(tz=response.Timezone().decode()).normalize()
    end_date = pd.Timestamp(params["end_date"])
    data_kind = (
        "mixed (past days are model analysis, days after today are forecast)"
        if end_date >= now_local.tz_localize(None)
        else "historical model analysis"
    )
    description = (
        f"# Wind data {version}\n\n"
        f"## Source\n"
        f"- Fetched at (UTC): {fetched_at}\n"
        f"- API: {config['api_name']} ({config['api_url']}), no API key required\n"
        f"- Data type: {data_kind}; values are model output, not station "
        f"observations\n\n"
        f"## Location\n"
        f"- Requested: latitude {params['latitude']}, longitude "
        f"{params['longitude']}\n"
        f"- Grid point returned: {response.Latitude():.4f}, "
        f"{response.Longitude():.4f}; elevation {response.Elevation()} m asl\n"
        f"- Timezone: {response.Timezone().decode()} "
        f"({response.TimezoneAbbreviation().decode()}), UTC offset "
        f"{response.UtcOffsetSeconds()} s\n\n"
        f"## Variables and units\n"
        f"- Wind speed unit: m/s (`wind_speed_unit: {params['wind_speed_unit']}`)\n"
        f"- `wind_speed_10m`: wind speed at 10 m above ground, instantaneous "
        f"value at the timestamp\n"
        f"- `wind_speed_80m`: wind speed at 80 m above ground, instantaneous "
        f"value at the timestamp\n\n"
        f"## Time coverage\n"
        f"- Requested range: {params['start_date']} to {params['end_date']}\n"
        f"- `date` column: local time with UTC offset; `fetched_at` column: UTC "
        f"ISO-8601\n\n"
        f"## Files\n"
        f"### `minutely_15_data.csv`\n"
        f"- Columns: `fetched_at`, `date`, {', '.join(minutely_15_variables)}\n"
        f"- Interval: {minutely_15_interval} minutes; records: "
        f"{len(minutely_15_dataframe)}\n"
        f"- Actual span: {date_span(minutely_15_dataframe)}\n"
        f"- Missing values:\n{missing_report(minutely_15_dataframe, minutely_15_variables)}"
        f"\n### `hourly_data.csv`\n"
        f"- Columns: `fetched_at`, `date`, {', '.join(hourly_variables)}\n"
        f"- Output interval: {time_interval}; source hourly records: "
        f"{hourly_source_records}; records: {len(hourly_dataframe)}\n"
        f"- Aggregation: mean of source hourly values in each {time_interval} "
        f"window (identity for 1h); `date` is the window start\n"
        f"- Actual span: {date_span(hourly_dataframe)}\n"
        f"- Missing values:\n{missing_report(hourly_dataframe, hourly_variables)}"
    )
    (version_dir / "description.md").write_text(description, encoding="utf-8")

    print(f"Fetched at: {fetched_at}")
    print(f"Version: {version}")
    print(f"Saved {len(minutely_15_dataframe)} 15-minute rows to {minutely_15_path}")
    print(f"Saved {len(hourly_dataframe)} hourly rows to {hourly_path}")

    problems = validate_dataset(config, version_dir)
    if problems:
        print("Validation problems:")
        for problem in problems:
            print(f"  - {problem}")
    else:
        print("Validation: OK")


if __name__ == "__main__":
    main()