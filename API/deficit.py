"""Wind deficit indices: piecewise-linear interpolation and exact integration.

Units: wind speed v in m/s, time t in hours (h), power in kW, energy in kWh.

Model 1 (wind speed deficit, m/s*h) for a threshold b >= 0::

    D(b) = integral_a^c max{b - v(t), 0} dt

Model 2 (turbine power deficit, kWh)::

    D_P(b) = integral_a^c max{P(b) - P(v(t)), 0} dt

``v(t)`` is the piecewise-linear interpolation of the hourly samples. Every
hourly segment is split at the exact points where ``v(t)`` crosses ``b`` (and,
for Model 2, the turbine break speeds), so each integral is evaluated in closed
form on pieces where the integrand is a polynomial (no quadrature error).

Derivatives with respect to b (Leibniz rule), with ``T_{v<b}`` and ``T_{v<=b}``
the durations (h) of the sets ``{v(t) < b}`` and ``{v(t) <= b}``::

    Model 1:  D'(b-) = T_{v<b},          D'(b+) = T_{v<=b}
    Model 2:  D_P'(b-) = P'(b-) T_{v<b}, D_P'(b+) = P'(b+) T_{v<=b}

(plus a ``T_{v>cut-out}`` term in Model 2, since P = 0 above cut-out speed).

Run ``python API/deficit.py`` to verify the maths and write the CSV tables.
"""

from __future__ import annotations

import sys
import warnings
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

import numpy as np
import pandas as pd
from scipy.integrate import quad

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from API.prerpocessing import load_config, select_wind_data  # noqa: E402

TOL = 1e-12
SURVEY_THRESHOLDS_MODEL1 = (2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0)  # m/s
SURVEY_THRESHOLDS_MODEL2 = (3.0, 4.0, 5.0, 6.0, 7.0)  # m/s
SWEEP_THRESHOLDS = np.round(np.arange(0.0, 14.0 + 1e-9, 0.1), 10)  # m/s
SPEED_COLUMN_MODEL1 = "wind_speed_10m"
SPEED_COLUMN_MODEL2 = "wind_speed_80m"


# --------------------------------------------------------------------------
# Piecewise-linear wind speed v(t)
# --------------------------------------------------------------------------
class PiecewiseLinearWind:
    """Continuous piecewise-linear wind speed v(t) in m/s, t in hours."""

    def __init__(
        self,
        t_hours: Sequence[float],
        speeds_ms: Sequence[float],
        column: str = "synthetic",
        origin_timestamp: pd.Timestamp | None = None,
    ) -> None:
        t = np.asarray(t_hours, dtype=float)
        v = np.asarray(speeds_ms, dtype=float)
        if t.ndim != 1 or t.shape != v.shape or len(t) < 2:
            raise ValueError("t_hours and speeds_ms need the same length >= 2")
        if not (np.isfinite(t).all() and np.isfinite(v).all()):
            raise ValueError("times and speeds must be finite")
        if np.any(np.diff(t) <= 0):
            raise ValueError("t_hours must be strictly increasing")
        if np.any(v < 0):
            raise ValueError("wind speeds must be >= 0 m/s")
        self.t, self.v = t, v
        self.column = column
        self.origin_timestamp = origin_timestamp

    @classmethod
    def from_dataframe(
        cls, df: pd.DataFrame, column: str = SPEED_COLUMN_MODEL1
    ) -> "PiecewiseLinearWind":
        """Build v(t) from a cleaned frame with ``date`` and a speed column.

        t = hours elapsed since the first timestamp (t[0] = 0).
        """
        for name in ("date", column):
            if name not in df.columns:
                raise ValueError(f"column {name!r} not found in dataframe")
        dates = pd.to_datetime(df["date"])
        t = ((dates - dates.iloc[0]) / pd.Timedelta(hours=1)).to_numpy(float)
        return cls(t, df[column].to_numpy(float), column, dates.iloc[0])

    @classmethod
    def from_arrays(cls, t_hours, speeds_ms, column="synthetic", origin_timestamp=None):
        return cls(t_hours, speeds_ms, column, origin_timestamp)

    @property
    def a(self) -> float:
        return float(self.t[0])

    @property
    def c(self) -> float:
        return float(self.t[-1])

    @property
    def duration(self) -> float:
        """Observation window length c - a in hours."""
        return self.c - self.a

    def evaluate(self, t):
        """v(t) = v_i + (v_{i+1}-v_i)/(t_{i+1}-t_i) * (t - t_i), in m/s."""
        arr = np.asarray(t, dtype=float)
        if np.any(arr < self.a - 1e-9) or np.any(arr > self.c + 1e-9):
            raise ValueError("t outside the observation window [a, c]")
        out = np.interp(arr, self.t, self.v)
        return float(out) if np.ndim(t) == 0 else out

    def slice_window(self, t_start: float, t_end: float) -> "PiecewiseLinearWind":
        """Restrict v(t) to [t_start, t_end] subset of [a, c]."""
        if not (self.a - 1e-9 <= t_start < t_end <= self.c + 1e-9):
            raise ValueError("need a <= t_start < t_end <= c")
        inner = (self.t > t_start) & (self.t < t_end)
        t = np.concatenate(([t_start], self.t[inner], [t_end]))
        v = np.concatenate(
            ([self.evaluate(t_start)], self.v[inner], [self.evaluate(t_end)])
        )
        return PiecewiseLinearWind(t, v, self.column, self.origin_timestamp)

    def find_crossings(self, threshold: float) -> np.ndarray:
        """Exact times tau (h) where v crosses ``threshold`` inside a segment."""
        taus = []
        for i in range(len(self.t) - 1):
            v0, v1 = self.v[i] - threshold, self.v[i + 1] - threshold
            if v0 * v1 < 0:
                taus.append(self.t[i] + (-v0) / (v1 - v0) * (self.t[i + 1] - self.t[i]))
        return np.asarray(taus)

    def partition_segments(self, levels: Iterable[float]):
        """Split every segment at its crossings with each level.

        Returns arrays (s0, s1, u0, u1): sub-segment start/end times and speeds.
        On each sub-segment v is linear and does not cross any level.
        """
        levels = sorted(set(float(x) for x in levels))
        s0, s1, u0, u1 = [], [], [], []
        for i in range(len(self.t) - 1):
            ta, tb, va, vb = self.t[i], self.t[i + 1], self.v[i], self.v[i + 1]
            pts = [(ta, va), (tb, vb)]
            for level in levels:
                da, db = va - level, vb - level
                if da * db < 0:
                    pts.append((ta + (-da) / (db - da) * (tb - ta), level))
            pts.sort(key=lambda p: p[0])
            for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
                if x1 - x0 > 1e-15:
                    s0.append(x0), s1.append(x1), u0.append(y0), u1.append(y1)
        return np.array(s0), np.array(s1), np.array(u0), np.array(u1)


# --------------------------------------------------------------------------
# Durations, episodes, probability
# --------------------------------------------------------------------------
def compute_threshold_durations(
    wind: PiecewiseLinearWind, threshold: float, tol: float = TOL
) -> dict:
    """T_{v<b}, T_{v=b}, T_{v<=b} (h), episode count, probability (%)."""
    s0, s1, u0, u1 = wind.partition_segments([threshold])
    ds = s1 - s0
    const = (np.abs(u0 - threshold) <= tol) & (np.abs(u1 - threshold) <= tol)
    below = (~const) & (0.5 * (u0 + u1) < threshold)
    prev = np.concatenate(([False], below[:-1]))
    t_lt = float(ds[below].sum())
    t_eq = float(ds[const].sum())
    return {
        "duration_lt_h": t_lt,
        "duration_eq_h": t_eq,
        "duration_le_h": t_lt + t_eq,
        "discrete_nodes_lt": int((wind.v < threshold).sum()),
        "deficit_episodes": int((below & ~prev).sum()),
        "probability_pct": 100.0 * t_lt / wind.duration,
    }


# --------------------------------------------------------------------------
# Model 1: wind speed deficit
# --------------------------------------------------------------------------
def compute_speed_deficit(
    wind: PiecewiseLinearWind, threshold: float, tol: float = TOL
) -> dict:
    """D(b) in m/s*h with exact one-sided derivatives (h)."""
    if threshold < 0:
        raise ValueError("threshold must be >= 0 m/s")
    s0, s1, u0, u1 = wind.partition_segments([threshold])
    below = 0.5 * (u0 + u1) < threshold - tol
    area = 0.5 * ((threshold - u0) + (threshold - u1)) * (s1 - s0)
    dur = compute_threshold_durations(wind, threshold, tol)
    d_left = dur["duration_lt_h"]
    d_right = dur["duration_le_h"]
    return {
        "threshold_ms": float(threshold),
        "window_hours": wind.duration,
        "deficit_msh": float(area[below].sum()),
        **dur,
        "d_left_h": d_left,
        "d_right_h": d_right,
        "is_differentiable": bool(abs(d_right - d_left) <= tol),
    }


def sweep_speed_deficit(
    wind: PiecewiseLinearWind, thresholds: Sequence[float]
) -> pd.DataFrame:
    return pd.DataFrame([compute_speed_deficit(wind, b) for b in thresholds])


# --------------------------------------------------------------------------
# Model 2: turbine power deficit
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class TurbineSpec:
    """Three-region power curve (speeds in m/s, power in kW)."""

    name: str
    v_in: float
    v_rated: float
    v_cutout: float
    rated_power_kw: float
    rotor_diameter_m: float
    air_density_kg_m3: float = 1.225

    @property
    def scale(self) -> float:
        """a = P_r / (v_r^3 - v_in^3) in kW/(m/s)^3."""
        return self.rated_power_kw / (self.v_rated**3 - self.v_in**3)

    def power_kw(self, v):
        """P(v): 0 | a (v^3 - v_in^3) | P_r | 0 (cut-out)."""
        x = np.asarray(v, dtype=float)
        cubic = self.scale * (x**3 - self.v_in**3)
        out = np.where(
            (x < self.v_in) | (x > self.v_cutout),
            0.0,
            np.where(x < self.v_rated, cubic, self.rated_power_kw),
        )
        return float(out) if np.ndim(v) == 0 else out

    def power_derivative_left(self, b: float) -> float:
        """P'(b-) in kW/(m/s)."""
        return 3 * self.scale * b**2 if self.v_in < b <= self.v_rated else 0.0

    def power_derivative_right(self, b: float) -> float:
        """P'(b+) in kW/(m/s)."""
        return 3 * self.scale * b**2 if self.v_in <= b < self.v_rated else 0.0

    def kinetic_wind_power_kw(self, v):
        """Available wind power 0.5 rho A v^3 in kW."""
        area = np.pi * (self.rotor_diameter_m / 2) ** 2
        return 0.5 * self.air_density_kg_m3 * area * np.asarray(v, float) ** 3 / 1000.0


SIEMENS_SWT_3_2_113 = TurbineSpec(
    name="Siemens SWT-3.2-113",
    v_in=3.0,
    v_rated=12.0,
    v_cutout=32.0,
    rated_power_kw=3200.0,
    rotor_diameter_m=113.0,
)


def compute_power_deficit(
    wind: PiecewiseLinearWind,
    threshold: float,
    turbine: TurbineSpec = SIEMENS_SWT_3_2_113,
    tol: float = TOL,
) -> dict:
    """D_P(b) in kWh with exact one-sided derivatives (kWh per m/s)."""
    if not 0 <= threshold <= turbine.v_cutout:
        raise ValueError("threshold must satisfy 0 <= b <= cut-out speed")
    levels = [threshold, turbine.v_in, turbine.v_rated, turbine.v_cutout]
    s0, s1, u0, u1 = wind.partition_segments(levels)
    ds = s1 - s0
    mid = 0.5 * (u0 + u1)
    a_t = turbine.scale
    # Integral of P(v(t)) per sub-segment; region fixed by the midpoint speed
    # because the sub-segments never cross v_in, v_r or v_cutout.
    cubic = a_t * ds * ((u0**3 + u0**2 * u1 + u0 * u1**2 + u1**3) / 4.0 - turbine.v_in**3)
    p_int = np.where(
        (mid < turbine.v_in) | (mid > turbine.v_cutout),
        0.0,
        np.where(mid < turbine.v_rated, cubic, turbine.rated_power_kw * ds),
    )
    p_b = turbine.power_kw(threshold)
    deficit = np.maximum(p_b * ds - p_int, 0.0)
    dur = compute_threshold_durations(wind, threshold, tol)
    t_cut = float(ds[mid > turbine.v_cutout].sum())  # P = 0 above cut-out
    dp_left = turbine.power_derivative_left(threshold) * (dur["duration_lt_h"] + t_cut)
    dp_right = turbine.power_derivative_right(threshold) * (dur["duration_le_h"] + t_cut)
    return {
        "threshold_ms": float(threshold),
        "reference_power_kw": p_b,
        "window_hours": wind.duration,
        "energy_deficit_kwh": float(deficit.sum()),
        **dur,
        "dp_left_kwh_per_ms": dp_left,
        "dp_right_kwh_per_ms": dp_right,
        "is_differentiable": bool(abs(dp_right - dp_left) <= 1e-9),
    }


def sweep_power_deficit(
    wind: PiecewiseLinearWind,
    thresholds: Sequence[float],
    turbine: TurbineSpec = SIEMENS_SWT_3_2_113,
) -> pd.DataFrame:
    return pd.DataFrame([compute_power_deficit(wind, b, turbine) for b in thresholds])


# --------------------------------------------------------------------------
# Data loading, periods
# --------------------------------------------------------------------------
def load_winds(interval: str = "1h") -> tuple[PiecewiseLinearWind, PiecewiseLinearWind]:
    """Piecewise-linear v(t) for 10 m and 80 m from the latest raw version."""
    df = select_wind_data(interval)
    return (
        PiecewiseLinearWind.from_dataframe(df, SPEED_COLUMN_MODEL1),
        PiecewiseLinearWind.from_dataframe(df, SPEED_COLUMN_MODEL2),
    )


def split_semimonthly(wind: PiecewiseLinearWind):
    """Split [a, c] at its midpoint: period 1 (first half), period 2 (second half)."""
    m = 0.5 * (wind.a + wind.c)
    return wind.slice_window(wind.a, m), wind.slice_window(m, wind.c)


def periods(wind: PiecewiseLinearWind) -> dict[str, PiecewiseLinearWind]:
    p1, p2 = split_semimonthly(wind)
    return {"full": wind, "period_1": p1, "period_2": p2}


# --------------------------------------------------------------------------
# Verification
# --------------------------------------------------------------------------
def _fd(func, b: float, h: float = 1e-6) -> tuple[float, float]:
    """One-sided finite differences (left, right) of func at b."""
    f0 = func(b)
    left = (f0 - func(b - h)) / h
    right = (func(b + h) - f0) / h
    return left, right


def _check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name} {detail}")
    if not ok:
        raise AssertionError(f"verification failed: {name} {detail}")


def verify_mathematics(wind10: PiecewiseLinearWind, wind80: PiecewiseLinearWind) -> None:
    """Analytic, finite-difference, quadrature, monotonicity and additivity checks."""
    print("Verification")
    # 1. analytic example from the report: v = 2 + 2t on [0, 1], b = 3
    w = PiecewiseLinearWind.from_arrays([0.0, 1.0], [2.0, 4.0])
    r = compute_speed_deficit(w, 3.0)
    _check("v=2+2t crossing at 0.5 h", np.allclose(w.find_crossings(3.0), [0.5]))
    _check("D(3) = 0.25 m/s*h", abs(r["deficit_msh"] - 0.25) < 1e-12, f"({r['deficit_msh']})")
    _check("D'(3) = 0.5 h", abs(r["d_left_h"] - 0.5) < 1e-12 and abs(r["d_right_h"] - 0.5) < 1e-12)

    # 2. plateaus: one-sided derivatives vs finite differences
    w = PiecewiseLinearWind.from_arrays(
        [0, 1, 3, 4, 6, 7, 9], [2, 5, 5, 8, 12, 12, 15]
    )
    r5 = compute_speed_deficit(w, 5.0)
    _check(
        "Model 1 plateau b=5: D'(5-)=1, D'(5+)=3",
        abs(r5["d_left_h"] - 1) < 1e-12 and abs(r5["d_right_h"] - 3) < 1e-12,
    )
    for b in (3.0, 5.0, 12.0):
        r = compute_speed_deficit(w, b)
        fl, fr = _fd(lambda x: compute_speed_deficit(w, x)["deficit_msh"], b)
        _check(f"Model 1 one-sided FD b={b}", abs(fl - r["d_left_h"]) < 1e-5 and abs(fr - r["d_right_h"]) < 1e-5)
        r = compute_power_deficit(w, b)
        fl, fr = _fd(lambda x: compute_power_deficit(w, x)["energy_deficit_kwh"], b)
        _check(
            f"Model 2 one-sided FD b={b}",
            abs(fl - r["dp_left_kwh_per_ms"]) < 1e-3 and abs(fr - r["dp_right_kwh_per_ms"]) < 1e-3,
            f"(left {r['dp_left_kwh_per_ms']:.3f}, right {r['dp_right_kwh_per_ms']:.3f})",
        )

    # 3. quadrature cross-check on real data
    for wind, kind in ((wind10, "Model 1 (10 m)"), (wind80, "Model 2 (80 m)")):
        for b in (3.0, 5.0, 7.0):
            if kind.startswith("Model 1"):
                exact = compute_speed_deficit(wind, b)["deficit_msh"]
                f = lambda t: max(b - wind.evaluate(t), 0.0)  # noqa: E731
            else:
                exact = compute_power_deficit(wind, b)["energy_deficit_kwh"]
                pb = SIEMENS_SWT_3_2_113.power_kw(b)
                f = lambda t: max(pb - SIEMENS_SWT_3_2_113.power_kw(wind.evaluate(t)), 0.0)  # noqa: E731
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")  # roundoff notice at 1e-11 tolerance
                num, _ = quad(f, wind.a, wind.c, points=list(wind.t[1:-1]), limit=5000,
                              epsabs=1e-9, epsrel=1e-11)
            rel = abs(exact - num) / max(abs(num), 1e-12)
            _check(f"{kind} quad b={b}", rel < 1e-7, f"(rel err {rel:.1e})")

    # 4. monotonicity and convexity on a threshold grid
    grid = np.linspace(0, 14, 141)
    d1 = sweep_speed_deficit(wind10, grid)["deficit_msh"].to_numpy()
    d2 = sweep_power_deficit(wind80, grid)["energy_deficit_kwh"].to_numpy()
    _check("D(b) nondecreasing", np.all(np.diff(d1) >= -1e-9))
    _check("D(b) convex", np.all(np.diff(d1, 2) >= -1e-9))
    _check("D_P(b) nondecreasing", np.all(np.diff(d2) >= -1e-9))
    k = int(np.searchsorted(grid, 12.0)) + 1
    _check("D_P(b) convex on [0, v_rated=12]", np.all(np.diff(d2[:k], 2) >= -1e-9))
    print("  note: D_P(b) is not convex beyond b = v_rated (P is constant there).")

    # 5. semi-monthly additivity
    for b in SURVEY_THRESHOLDS_MODEL2:
        pa, pb_ = split_semimonthly(wind10)
        full = compute_speed_deficit(wind10, b)["deficit_msh"]
        parts = compute_speed_deficit(pa, b)["deficit_msh"] + compute_speed_deficit(pb_, b)["deficit_msh"]
        pa, pb_ = split_semimonthly(wind80)
        fullp = compute_power_deficit(wind80, b)["energy_deficit_kwh"]
        partsp = compute_power_deficit(pa, b)["energy_deficit_kwh"] + compute_power_deficit(pb_, b)["energy_deficit_kwh"]
        _check(f"semi-monthly additivity b={b}",
               abs(full - parts) < 1e-7 * max(1, full) and abs(fullp - partsp) < 1e-7 * max(1, fullp))


# --------------------------------------------------------------------------
# Tables
# --------------------------------------------------------------------------
def summary_table(wind: PiecewiseLinearWind, thresholds: Sequence[float], model: int) -> pd.DataFrame:
    frames = []
    for period, w in periods(wind).items():
        df = sweep_speed_deficit(w, thresholds) if model == 1 else sweep_power_deficit(w, thresholds)
        df.insert(0, "period", period)
        frames.append(df)
    return pd.concat(frames, ignore_index=True)


def dense_sweep(wind10: PiecewiseLinearWind, wind80: PiecewiseLinearWind) -> pd.DataFrame:
    m1 = sweep_speed_deficit(wind10, SWEEP_THRESHOLDS)
    out = pd.DataFrame({
        "threshold_ms": SWEEP_THRESHOLDS,
        "D_10m_msh": m1["deficit_msh"],
        "D_left_10m_h": m1["d_left_h"],
        "D_right_10m_h": m1["d_right_h"],
    })
    for tag, w in (("80m", wind80), ("10m", wind10)):
        m2 = sweep_power_deficit(w, SWEEP_THRESHOLDS)
        out[f"DP_{tag}_kwh"] = m2["energy_deficit_kwh"]
        out[f"DP_left_{tag}_kwh_per_ms"] = m2["dp_left_kwh_per_ms"]
        out[f"DP_right_{tag}_kwh_per_ms"] = m2["dp_right_kwh_per_ms"]
    return out


def main() -> None:
    config = load_config()
    out_dir = PROJECT_ROOT / config.get("processed_data_dir", "processed data")
    out_dir.mkdir(parents=True, exist_ok=True)
    wind10, wind80 = load_winds()
    print(f"Window: {wind10.origin_timestamp} + [0, {wind10.c:g}] h "
          f"({len(wind10.t)} hourly samples)\n")
    verify_mathematics(wind10, wind80)

    tables = {
        "model1_speed_deficit_summary_10m.csv": summary_table(wind10, SURVEY_THRESHOLDS_MODEL1, 1),
        "model2_power_deficit_summary_80m.csv": summary_table(wind80, SURVEY_THRESHOLDS_MODEL2, 2),
        "model2_power_deficit_summary_10m.csv": summary_table(wind10, SURVEY_THRESHOLDS_MODEL2, 2),
        "threshold_sweep_curves.csv": dense_sweep(wind10, wind80),
    }
    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", 30)
    for name, table in tables.items():
        table.to_csv(out_dir / name, index=False)
        print(f"\n{name}")
        if name.startswith("model1"):
            print(table[["period", "threshold_ms", "deficit_msh", "duration_lt_h",
                         "probability_pct", "deficit_episodes", "d_left_h", "d_right_h"]]
                  .round(3).to_string(index=False))
        elif name.startswith("model2"):
            print(table[["period", "threshold_ms", "reference_power_kw", "energy_deficit_kwh",
                         "duration_lt_h", "probability_pct", "deficit_episodes",
                         "dp_left_kwh_per_ms", "dp_right_kwh_per_ms"]]
                  .round(3).to_string(index=False))
        else:
            print(f"  {len(table)} rows")
    print(f"\nSaved {len(tables)} CSV files to {out_dir.relative_to(PROJECT_ROOT)}/")


if __name__ == "__main__":
    main()
