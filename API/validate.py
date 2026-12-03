"""Validation helpers for ``data.yml`` and fetched raw datasets.

Usage (from anywhere)::

    python API/validate.py              # validate config + latest raw data version
    python API/validate.py v2026...Z    # validate a specific version

Checks performed on a dataset version folder (``raw data/<version>/``):

* ``hourly_data.csv``, ``minutely_15_data.csv`` and ``description.md`` exist.
* Columns are exactly ``fetched_at``, ``date`` + the variables in ``data.yml``
  (same order).
* ``date`` is parseable, strictly increasing, without duplicates, and evenly
  spaced (15 min for 15-minute data, ``time_interval`` for hourly data).
* Wind speeds (m/s) are numeric, non-negative and below a plausibility limit.
* Reports the number of missing values per variable.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = PROJECT_ROOT / "data.yml"

REQUIRED_KEYS = ("api_name", "api_url", "param", "time_interval", "raw_data_dir")
REQUIRED_PARAMS = (
    "latitude",
    "longitude",
    "hourly",
    "minutely_15",
    "timezone",
    "wind_speed_unit",
    "start_date",
    "end_date",
)
# Plausibility limit for wind speed in m/s (above any recorded surface gust).
MAX_PLAUSIBLE_WIND_MS = 120.0


def validate_interval(value: str) -> str:
    """Return ``value`` if it is a whole-hour duration (e.g. ``1h``, ``6h``)."""
    try:
        interval = pd.Timedelta(value)
    except (TypeError, ValueError) as error:
        raise ValueError(
            "time_interval must be a valid duration, for example '1h' or '6h'"
        ) from error
    hour = pd.Timedelta(hours=1)
    if interval < hour or interval % hour != pd.Timedelta(0):
        raise ValueError("time_interval must be one hour or a whole-hour multiple")
    return value


def validate_config(config: dict) -> None:
    """Raise ``ValueError`` with a descriptive message if ``data.yml`` is invalid."""
    missing = [key for key in REQUIRED_KEYS if key not in config]
    if missing:
        raise ValueError(f"data.yml is missing required keys: {missing}")
    params = config["param"]
    if not isinstance(params, dict):
        raise ValueError("data.yml 'param' must be a mapping")
    missing = [key for key in REQUIRED_PARAMS if key not in params]
    if missing:
        raise ValueError(f"data.yml param is missing required keys: {missing}")

    if not -90 <= float(params["latitude"]) <= 90:
        raise ValueError("param.latitude must be within [-90, 90]")
    if not -180 <= float(params["longitude"]) <= 180:
        raise ValueError("param.longitude must be within [-180, 180]")
    if params["wind_speed_unit"] != "ms":
        raise ValueError("param.wind_speed_unit must be 'ms' (m/s) for this project")

    for name in ("hourly", "minutely_15"):
        variables = params[name]
        if not isinstance(variables, list) or not variables:
            raise ValueError(f"param.{name} must be a non-empty list")
        if len(set(variables)) != len(variables):
            raise ValueError(f"param.{name} contains duplicate variables")

    try:
        start = pd.Timestamp(params["start_date"])
        end = pd.Timestamp(params["end_date"])
    except (TypeError, ValueError) as error:
        raise ValueError("param.start_date/end_date must be YYYY-MM-DD") from error
    if start > end:
        raise ValueError("param.start_date must not be after param.end_date")

    validate_interval(config["time_interval"])


def latest_version_dir(raw_dir: Path) -> Path:
    versions = sorted(p for p in raw_dir.glob("v*") if p.is_dir())
    if not versions:
        raise ValueError(f"No dataset versions found in {raw_dir}")
    return versions[-1]


def _check_frame(
    path: Path, variables: list[str], expected_step: pd.Timedelta
) -> list[str]:
    """Return a list of problems (empty if OK) for one CSV file."""
    problems: list[str] = []
    if not path.exists():
        return [f"{path.name}: file not found"]
    frame = pd.read_csv(path)
    expected_cols = ["fetched_at", "date", *variables]
    if list(frame.columns) != expected_cols:
        return [f"{path.name}: columns {list(frame.columns)} != {expected_cols}"]
    if frame.empty:
        return [f"{path.name}: no rows"]

    dates = pd.to_datetime(frame["date"], errors="coerce", utc=True)
    if dates.isna().any():
        problems.append(f"{path.name}: unparseable 'date' values")
    else:
        if dates.duplicated().any():
            problems.append(f"{path.name}: duplicate timestamps")
        if not dates.is_monotonic_increasing:
            problems.append(f"{path.name}: timestamps not increasing")
        steps = dates.diff().dropna().unique()
        if len(steps) and any(step != expected_step for step in steps):
            problems.append(
                f"{path.name}: irregular spacing (expected {expected_step}, "
                f"found {sorted(set(map(str, steps)))})"
            )

    for variable in variables:
        values = pd.to_numeric(frame[variable], errors="coerce")
        missing = int(values.isna().sum())
        print(f"  {path.name}:{variable}: {len(frame)} rows, {missing} missing")
        valid = values.dropna()
        if (valid < 0).any():
            problems.append(f"{path.name}:{variable}: negative wind speed")
        if (valid > MAX_PLAUSIBLE_WIND_MS).any():
            problems.append(
                f"{path.name}:{variable}: value above {MAX_PLAUSIBLE_WIND_MS} m/s"
            )
    return problems


def validate_dataset(config: dict, version_dir: Path) -> list[str]:
    """Validate one ``raw data/<version>/`` folder; return list of problems."""
    params = config["param"]
    problems: list[str] = []
    if not (version_dir / "description.md").exists():
        problems.append("description.md: file not found")
    problems += _check_frame(
        version_dir / "hourly_data.csv",
        params["hourly"],
        pd.Timedelta(config["time_interval"]),
    )
    problems += _check_frame(
        version_dir / "minutely_15_data.csv",
        params["minutely_15"],
        pd.Timedelta(minutes=15),
    )
    return problems


def main(argv: list[str]) -> int:
    with CONFIG_PATH.open(encoding="utf-8") as config_file:
        config = yaml.safe_load(config_file)
    if not isinstance(config, dict):
        raise ValueError(f"Expected a YAML mapping in {CONFIG_PATH}")
    validate_config(config)
    print("data.yml: OK")

    raw_dir = PROJECT_ROOT / config["raw_data_dir"]
    version_dir = raw_dir / argv[1] if len(argv) > 1 else latest_version_dir(raw_dir)
    print(f"Validating {version_dir.name}")
    problems = validate_dataset(config, version_dir)
    if problems:
        print("PROBLEMS:")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    print("Dataset: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
