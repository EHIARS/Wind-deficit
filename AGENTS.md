# Wind-Deficit — Collaborator & Agent Guidelines

This repository is a group Calculus 1 assignment focused on computing **wind speed deficit** with respect to a threshold by fetching hourly wind data, cleaning outliers, building a piecewise-linear wind speed function $v(t)$, and integrating the deficit over time.

All team members and AI agents working in this repo must follow these conventions to keep code, data, and mathematical definitions consistent.

---

## Repository Structure

- `data.yml` — Single source of truth for API settings, coordinates, hourly variables, sampling interval, and CSV output path.
- `API/fetch.py` — Fetches hourly and 15-minute wind speed data from the Open-Meteo API using `data.yml` and saves versioned folders (`hourly_data.csv`, `minutely_15_data.csv`, `description.md`) into `raw data/<version>/`.
- `API/prerpocessing.py` — Data cleaning, optional outlier removal, and flexible-interval selection (`select_wind_data`) for hourly, 15-minute, or arbitrary intervals *(keep existing filename unless the group agrees to rename it across all branches)*.
- `raw data/` — Versioned raw datasets fetched by `API/fetch.py` (`raw_data_dir` in `data.yml`).
- `requirements.txt` — Shared Python dependencies for local environments and Google Colab (`pip install -r requirements.txt` or `colab install -r requirements.txt`).
- `.agents/` — Shared team skills (committed to Git).

---

## Data & Math Consistency Rules

1. **Configuration first**: Do not hardcode coordinates, date ranges, API URLs, or output paths in Python scripts. Always read them from `data.yml` relative to `PROJECT_ROOT`.
2. **Units**:
   - Wind speed must remain in **m/s** (`wind_speed_unit: ms` in `data.yml`).
   - State the unit of time (hours vs. seconds) explicitly whenever computing derivatives or integrals of wind deficit.
3. **Timestamps & CSV Schema**:
   - `fetched_at` is stored in UTC ISO-8601 format.
   - `date` preserves the local timezone returned by the API.
   - Do not rename or reorder columns produced by `API/fetch.py` (`fetched_at`, `date`, plus every variable listed in `data.yml` under `param.hourly` / `param.minutely_15`) without updating downstream scripts.
   - `API/fetch.py` writes each fetch to a new timestamped folder under `raw data/v<UTC_TIMESTAMP>/`; downstream preprocessing selects the latest version by default (or a specific `version`).
4. **Mathematical Clarity**:
   - Document every formula, threshold parameter, interpolation rule, and integration method in docstrings or comments, including units and assumptions.

---

## Python Coding Standards

- Target **Python 3.10+** with type hints on function signatures (matching `API/fetch.py`).
- Use `pathlib.Path` resolved from `Path(__file__).resolve().parents[1]` instead of relative string paths that depend on the current working directory.
- Use `snake_case` for functions, variables, and new module filenames.
- Validate configuration inputs early and raise descriptive `ValueError` messages.
- Never commit secrets, API keys, or local absolute paths.

---

## Git & Team Workflow

- Work on your personal branch (`tphat`, `nguyen`, `hieu`) and merge into `main` via pull request or after syncing with `main`.
- **Never commit** generated cache or bytecode artifacts (`.cache`, `.cache.sqlite`, `__pycache__/`, `.DS_Store`, or temporary test outputs).
- When changing shared conventions, CSV schemas, or workflows, update `AGENTS.md` or the relevant `SKILL.md` in the same PR.
