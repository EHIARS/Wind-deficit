"""Simple preprocessing and flexible-interval selection for raw wind speed data.

Loads versioned CSVs from ``raw_data_dir`` (configured in ``data.yml``), cleans
invalid/missing values (with optional IQR outlier removal), and returns wind
speed data in m/s at hourly, 15-minute, or any custom interval.
"""

from pathlib import Path

import pandas as pd
import yaml


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = PROJECT_ROOT / "data.yml"

INTERVAL_ALIASES = {
    "hourly": "1h",
    "15minute": "15min",
    "15minutes": "15min",
    "15m": "15min",
    "minutely_15": "15min",
}


def load_config() -> dict:
    with CONFIG_PATH.open(encoding="utf-8") as config_file:
        config = yaml.safe_load(config_file)
    if not isinstance(config, dict):
        raise ValueError(f"Expected a YAML mapping in {CONFIG_PATH}")
    return config


def parse_interval(interval: str | pd.Timedelta) -> pd.Timedelta:
    """Convert an interval string or Timedelta into a positive pd.Timedelta."""
    if isinstance(interval, str):
        key = interval.strip().lower().replace(" ", "")
        interval = INTERVAL_ALIASES.get(key, interval.strip())

    try:
        delta = pd.Timedelta(interval)
    except (TypeError, ValueError) as error:
        raise ValueError(
            f"Invalid interval {interval!r}. Examples: '1h', 'hourly', '15min', '30min', '5min', '2h'."
        ) from error

    if pd.isna(delta) or delta <= pd.Timedelta(0):
        raise ValueError(f"interval must be positive, got {delta}")
    return delta


def get_raw_csv_path(filename: str, version: str | None = None) -> Path:
    """Find ``filename`` in the requested or latest version folder under ``raw_data_dir``."""
    raw_dir = PROJECT_ROOT / load_config()["raw_data_dir"]
    if not raw_dir.is_dir():
        raise ValueError(f"Raw data directory not found: {raw_dir}")

    if version is not None:
        path = raw_dir / version / filename
        if not path.is_file():
            raise ValueError(f"File not found: {path}")
        return path

    version_dirs = sorted(
        d for d in raw_dir.iterdir() if d.is_dir() and d.name.startswith("v")
    )
    for version_dir in reversed(version_dirs):
        path = version_dir / filename
        if path.is_file():
            return path

    raise ValueError(f"No version folder in {raw_dir} contains {filename}")


def clean_wind_data(
    df: pd.DataFrame,
    remove_outliers: bool = False,
    iqr_multiplier: float = 1.5,
) -> pd.DataFrame:
    """Remove negative speeds (< 0 m/s), optionally filter IQR outliers, and linearly interpolate gaps."""
    cleaned = df.copy()
    cleaned["date"] = pd.to_datetime(cleaned["date"])
    cleaned = cleaned.sort_values("date").drop_duplicates(subset=["date"], keep="last")

    wind_cols = [c for c in cleaned.columns if c not in {"fetched_at", "date"}]
    indexed = cleaned.set_index("date")

    for col in wind_cols:
        s = pd.to_numeric(indexed[col], errors="coerce").astype(float)
        s = s.mask(s < 0.0)

        if remove_outliers:
            q1, q3 = s.quantile(0.25), s.quantile(0.75)
            iqr = q3 - q1
            if pd.notna(iqr) and iqr > 0:
                s = s.mask((s < q1 - iqr_multiplier * iqr) | (s > q3 + iqr_multiplier * iqr))

        if s.isna().any():
            s = s.interpolate(method="time", limit_direction="both")
        indexed[col] = s

    return indexed.reset_index()


def select_wind_data(
    interval: str | pd.Timedelta = "1h",
    version: str | None = None,
    method: str = "mean",
    remove_outliers: bool = False,
) -> pd.DataFrame:
    """Return cleaned wind speed data (m/s) at hourly, 15-minute, or any custom interval.

    - Uses ``hourly_data.csv`` for whole-hour intervals >= 1h and
      ``minutely_15_data.csv`` for finer or non-whole-hour intervals.
    - ``method='mean'`` averages coarser divisible intervals (matching ``fetch.py``)
      and uses time-based linear interpolation for finer/non-divisible intervals.
    - ``method='interpolate'`` always evaluates piecewise-linear v(t) on the target grid.
    """
    if method not in {"mean", "interpolate"}:
        raise ValueError("method must be 'mean' or 'interpolate'")

    target = parse_interval(interval)
    hour = pd.Timedelta(hours=1)
    filename = (
        "hourly_data.csv"
        if target >= hour and target % hour == pd.Timedelta(0)
        else "minutely_15_data.csv"
    )

    df = pd.read_csv(get_raw_csv_path(filename, version=version))
    df = clean_wind_data(df, remove_outliers=remove_outliers)

    fetched_at = df["fetched_at"].iloc[-1] if "fetched_at" in df.columns else None
    wind_cols = [c for c in df.columns if c not in {"fetched_at", "date"}]
    indexed = df.set_index("date")[wind_cols]
    native_step = pd.Timedelta(indexed.index.to_series().diff().dropna().median())

    if target == native_step:
        result = indexed
    elif method == "mean" and target > native_step and target % native_step == pd.Timedelta(0):
        result = indexed.resample(target).mean().dropna(how="all")
    else:
        grid = pd.date_range(start=indexed.index[0], end=indexed.index[-1], freq=target)
        result = (
            indexed.reindex(indexed.index.union(grid))
            .interpolate(method="time", limit_direction="both")
            .reindex(grid)
        )

    output = result.reset_index().rename(columns={"index": "date"})
    if fetched_at is not None:
        output.insert(0, "fetched_at", fetched_at)
    return output


def save_wind_data(
    interval: str | pd.Timedelta = "1h",
    version: str | None = None,
    method: str = "mean",
    remove_outliers: bool = False,
) -> Path:
    """Select wind data for ``interval`` and save it to ``processed_data_dir`` from ``data.yml``."""
    df = select_wind_data(
        interval=interval,
        version=version,
        method=method,
        remove_outliers=remove_outliers,
    )
    out_dir = PROJECT_ROOT / load_config().get("processed_data_dir", "processed data")
    out_dir.mkdir(parents=True, exist_ok=True)
    label = str(interval).strip().lower().replace(" ", "")
    out_path = out_dir / f"wind_{label}.csv"
    df.to_csv(out_path, index=False)
    return out_path


if __name__ == "__main__":
    for label in ("1h", "15min", "30min", "2h"):
        path = save_wind_data(label)
        saved = pd.read_csv(path)
        print(
            f"{label:>6}: {len(saved):4d} rows -> {path.relative_to(PROJECT_ROOT)} "
            f"| {saved['date'].iloc[0]} -> {saved['date'].iloc[-1]}"
        )
