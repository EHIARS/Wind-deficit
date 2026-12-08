"""Diagrams for the wind deficit report (saved as PNG into ``plot_dir``).

Run ``python API/plot_deficit.py``. Units: m/s, h, kW, kWh.
"""

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", tempfile.gettempdir())
import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from API.deficit import (  # noqa: E402
    SIEMENS_SWT_3_2_113 as TURBINE,
    SURVEY_THRESHOLDS_MODEL2,
    PiecewiseLinearWind,
    compute_power_deficit,
    compute_speed_deficit,
    dense_sweep,
    load_winds,
    periods,
    sweep_power_deficit,
    sweep_speed_deficit,
)
from API.prerpocessing import load_config  # noqa: E402

DPI = 300
B_DEMO = 4.0  # m/s threshold used in the time-series figure
COLORS = {"p1": "#1f77b4", "p2": "#d62728", "line": "#2c3e50", "fill": "#f39c12"}
plt.rcParams.update({"font.size": 9, "axes.grid": True, "grid.alpha": 0.3})


def _save(fig, plot_dir: Path, name: str) -> None:
    fig.tight_layout()
    fig.savefig(plot_dir / name, dpi=DPI)
    plt.close(fig)
    print(f"saved plot/{name}")


def _fine_grid(wind: PiecewiseLinearWind, lo: float, hi: float, per_hour: int = 200):
    n = max(int((hi - lo) * per_hour), 2)
    t = np.union1d(np.linspace(lo, hi, n), wind.t[(wind.t >= lo) & (wind.t <= hi)])
    return t, wind.evaluate(t)


def _shade_deficit(ax, wind, lo, hi, b):
    """Shade max(b - v, 0) exactly: fine grid plus crossing points."""
    t, v = _fine_grid(wind, lo, hi)
    cross = wind.find_crossings(b)
    t = np.union1d(t, cross[(cross >= lo) & (cross <= hi)])
    v = wind.evaluate(t)
    ax.fill_between(t, v, b, where=v < b, interpolate=True, color=COLORS["fill"], alpha=0.5,
                    label=f"deficit max(b - v, 0), b = {b:g} m/s")
    return cross


def fig_interpolation(wind10, plot_dir):
    mid = 0.5 * (wind10.a + wind10.c)
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11, 7.5))
    t, v = _fine_grid(wind10, wind10.a, wind10.c, 20)
    ax1.plot(t, v, color=COLORS["line"], lw=0.8, label="v(t), piecewise linear")
    _shade_deficit(ax1, wind10, wind10.a, wind10.c, B_DEMO)
    ax1.axhline(B_DEMO, color="k", ls="--", lw=1)
    ax1.axvline(mid, color="gray", ls=":", lw=1.5)
    top = ax1.get_ylim()[1]
    ax1.text(mid / 2, top * 0.93, "Period 1 (Apr 1-15)", ha="center")
    ax1.text(mid * 1.5, top * 0.93, "Period 2 (Apr 16-30)", ha="center")
    total = compute_speed_deficit(wind10, B_DEMO)["deficit_msh"]
    ax1.set(title=f"Da Nang, April 2024: wind speed at 10 m, D({B_DEMO:g}) = {total:.1f} m/s·h",
            xlabel="t (hours since 2024-04-01 00:00, UTC+7)", ylabel="v (m/s)")
    ax1.legend(loc="lower right")

    # 72 h window with the most crossings
    cross = wind10.find_crossings(B_DEMO)
    best = max(range(0, int(wind10.c) - 72, 6),
               key=lambda s: ((cross >= s) & (cross <= s + 72)).sum())
    lo, hi = float(best), float(best + 72)
    t, v = _fine_grid(wind10, lo, hi)
    ax2.plot(t, v, color=COLORS["line"], lw=1.2, label="linear interpolation")
    mask = (wind10.t >= lo) & (wind10.t <= hi)
    ax2.plot(wind10.t[mask], wind10.v[mask], "o", ms=4, color=COLORS["p1"], label="hourly samples $v_i$")
    cr = _shade_deficit(ax2, wind10, lo, hi, B_DEMO)
    cr = cr[(cr >= lo) & (cr <= hi)]
    ax2.plot(cr, np.full_like(cr, B_DEMO), "D", color=COLORS["p2"], ms=5, label=r"crossings $\tau_k$: $v(\tau_k)=b$")
    ax2.axhline(B_DEMO, color="k", ls="--", lw=1)
    sub = wind10.slice_window(lo, hi)
    dw = compute_speed_deficit(sub, B_DEMO)
    ax2.set(title=f"Zoom [{lo:g}, {hi:g}] h: D_window({B_DEMO:g}) = {dw['deficit_msh']:.2f} m/s·h, "
                  f"T(v<b) = {dw['duration_lt_h']:.2f} h",
            xlabel="t (h)", ylabel="v (m/s)")
    ax2.legend(loc="upper right", fontsize=8)
    _save(fig, plot_dir, "01_interpolation_and_crossings.png")


def fig_model1(wind10, plot_dir):
    bs = np.linspace(0, 10, 201)
    sw = sweep_speed_deficit(wind10, bs)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.5))
    ax1.plot(bs, sw["deficit_msh"], color=COLORS["p1"], lw=2, label="D(b)")
    marks = [3, 4, 5, 6, 7]
    md = sweep_speed_deficit(wind10, marks)
    ax1.plot(marks, md["deficit_msh"], "o", color=COLORS["p2"], label="survey thresholds")
    r = compute_speed_deficit(wind10, B_DEMO)
    bb = np.linspace(B_DEMO - 1.5, B_DEMO + 1.5, 20)
    ax1.plot(bb, r["deficit_msh"] + r["d_left_h"] * (bb - B_DEMO), "k--", lw=1,
             label=f"tangent at b = {B_DEMO:g}, slope = T(v<b) = {r['d_left_h']:.1f} h")
    ax1.set(title="Model 1: wind speed deficit (non-decreasing, convex)",
            xlabel="threshold b (m/s)", ylabel="D(b) (m/s·h)")
    ax1.legend(fontsize=8)

    h = 0.05
    fd = np.array([(compute_speed_deficit(wind10, b + h)["deficit_msh"]
                    - compute_speed_deficit(wind10, max(b - h, 0))["deficit_msh"]) / (b + h - max(b - h, 0))
                   for b in bs])
    nodes = np.array([(wind10.v < b).sum() for b in bs])
    ax2.plot(bs, sw["d_left_h"], color=COLORS["p1"], lw=2, label="exact D'(b) = T(v<b)")
    ax2.plot(bs, fd, color=COLORS["p2"], ls="--", lw=1.2, label="central finite difference")
    ax2.step(bs, nodes, where="post", color="gray", lw=1, label="# hourly samples below b")
    ax2.set(title="Derivative with respect to the threshold", xlabel="threshold b (m/s)",
            ylabel="D'(b) (h)")
    ax2.legend(fontsize=8)
    _save(fig, plot_dir, "02_model1_deficit_and_derivative.png")


def fig_model2(wind10, wind80, plot_dir):
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.5))
    ax = axes[0]
    v = np.linspace(0, 34, 1000)
    ax.plot(v, TURBINE.power_kw(v), color=COLORS["line"], lw=2)
    for x, lab in ((TURBINE.v_in, "cut-in 3"), (TURBINE.v_rated, "rated 12"), (TURBINE.v_cutout, "cut-out 32")):
        ax.axvline(x, color="gray", ls=":", lw=1)
        ax.text(x + 0.3, 150, lab, rotation=90, fontsize=8)
    bm = np.array(SURVEY_THRESHOLDS_MODEL2)
    ax.plot(bm, TURBINE.power_kw(bm), "o", color=COLORS["p2"], label="survey thresholds b")
    ax.set(title=f"{TURBINE.name} power curve", xlabel="v (m/s)", ylabel="P(v) (kW)")
    ax.legend(loc="center right")

    bs = np.linspace(0, 14, 281)
    s80 = sweep_power_deficit(wind80, bs)
    s10 = sweep_power_deficit(wind10, bs)
    axes[1].plot(bs, s80["energy_deficit_kwh"], color=COLORS["p1"], lw=2, label="80 m (hub height)")
    axes[1].plot(bs, s10["energy_deficit_kwh"], color=COLORS["p2"], lw=2, label="10 m")
    axes[1].axvline(TURBINE.v_in, color="gray", ls=":")
    axes[1].axvline(TURBINE.v_rated, color="gray", ls=":")
    axes[1].set(title="Model 2: energy deficit D_P(b)", xlabel="threshold b (m/s)", ylabel="D_P(b) (kWh)")
    axes[1].legend()

    ax = axes[2]
    ax.plot(bs, s80["dp_left_kwh_per_ms"], color=COLORS["p1"], lw=2, label="left derivative")
    ax.plot(bs, s80["dp_right_kwh_per_ms"], color=COLORS["p2"], lw=1.2, ls="--", label="right derivative")
    h = 0.02
    fd = [(compute_power_deficit(wind80, min(b + h, 32))["energy_deficit_kwh"]
           - compute_power_deficit(wind80, max(b - h, 0))["energy_deficit_kwh"]) / (min(b + h, 32) - max(b - h, 0))
          for b in bs]
    ax.plot(bs, fd, color="k", lw=0.8, ls=":", label="central finite difference")
    ax.axvline(TURBINE.v_in, color="gray", ls=":")
    ax.axvline(TURBINE.v_rated, color="gray", ls=":")
    ax.set(title="D_P'(b) = P'(b)·T(v<b), 80 m (corners at b = 3 and 12)",
           xlabel="threshold b (m/s)", ylabel="D_P'(b) (kWh per m/s)")
    ax.legend(fontsize=8)
    _save(fig, plot_dir, "03_model2_turbine_power_deficit.png")


def fig_analytic(plot_dir):
    fig = plt.figure(figsize=(12, 7))
    gs = fig.add_gridspec(2, 2)
    ax = fig.add_subplot(gs[:, 0])
    w = PiecewiseLinearWind.from_arrays([0, 1], [2, 4])
    t = np.linspace(0, 1, 100)
    ax.plot(t, 2 + 2 * t, color=COLORS["line"], lw=2, label="v(t) = 2 + 2t")
    ax.axhline(3, color="k", ls="--", label="b = 3")
    ax.fill_between(t, 2 + 2 * t, 3, where=(2 + 2 * t) < 3, color=COLORS["fill"], alpha=0.6)
    ax.plot([0.5], [3], "D", color=COLORS["p2"], label=r"$\tau = 0.5$ h")
    r = compute_speed_deficit(w, 3.0)
    ax.set(title=f"Analytic check: D(3) = {r['deficit_msh']:.2f} m/s·h, D'(3) = {r['d_left_h']:.1f} h",
           xlabel="t (h)", ylabel="v (m/s)")
    ax.legend()

    plateau = PiecewiseLinearWind.from_arrays([0, 1, 3, 4], [2, 5, 5, 8])
    ax = fig.add_subplot(gs[0, 1])
    bs = np.linspace(3, 7, 400)
    d = [compute_speed_deficit(plateau, b) for b in bs]
    ax.plot(bs, [x["deficit_msh"] for x in d], color=COLORS["p1"], lw=2, label="D(b)")
    r5 = compute_speed_deficit(plateau, 5.0)
    xb = np.linspace(4, 5, 10)
    ax.plot(xb, r5["deficit_msh"] + r5["d_left_h"] * (xb - 5), "--", color=COLORS["p2"], label="left tangent")
    xb = np.linspace(5, 6, 10)
    ax.plot(xb, r5["deficit_msh"] + r5["d_right_h"] * (xb - 5), "--", color="green", label="right tangent")
    ax.set(title="Plateau v ≡ 5 on [1, 3] h: corner of D(b) at b = 5", ylabel="D(b) (m/s·h)")
    ax.legend(fontsize=8)
    ax = fig.add_subplot(gs[1, 1])
    ax.plot(bs, [x["d_left_h"] for x in d], color=COLORS["p2"], lw=2, label="D'(b-) = T(v<b)")
    ax.plot(bs, [x["d_right_h"] for x in d], color="green", lw=1.2, ls="--", label="D'(b+) = T(v≤b)")
    ax.set(title="Jump of the one-sided derivatives = plateau length (2 h)", xlabel="threshold b (m/s)",
           ylabel="derivative (h)")
    ax.legend(fontsize=8)
    _save(fig, plot_dir, "04_analytic_and_onesided_derivatives.png")


def fig_semimonthly(wind10, wind80, plot_dir):
    bs = list(SURVEY_THRESHOLDS_MODEL2)
    p10, p80 = periods(wind10), periods(wind80)
    m1 = {k: sweep_speed_deficit(p10[k], bs) for k in ("period_1", "period_2")}
    m2 = {k: sweep_power_deficit(p80[k], bs) for k in ("period_1", "period_2")}
    x = np.arange(len(bs))
    wdt = 0.38
    fig, axes = plt.subplots(2, 2, figsize=(12, 8))

    def bars(ax, getter, ylabel, title):
        ax.bar(x - wdt / 2, getter("period_1"), wdt, color=COLORS["p1"], label="Period 1 (Apr 1-15)")
        ax.bar(x + wdt / 2, getter("period_2"), wdt, color=COLORS["p2"], label="Period 2 (Apr 16-30)")
        ax.set_xticks(x, [f"{b:g}" for b in bs])
        ax.set(xlabel="threshold b (m/s)", ylabel=ylabel, title=title)
        ax.legend(fontsize=8)

    bars(axes[0, 0], lambda k: m1[k]["deficit_msh"], "D(b) (m/s·h)", "(a) Model 1 speed deficit, 10 m")
    bars(axes[0, 1], lambda k: m2[k]["energy_deficit_kwh"], "D_P(b) (kWh)", "(b) Model 2 energy deficit, 80 m")
    bars(axes[1, 0], lambda k: m2[k]["duration_lt_h"], "T(v<b) (h)", "(c) Deficit duration (80 m)")
    ax2 = axes[1, 0].twinx()
    ax2.grid(False)
    for k, c, off in (("period_1", COLORS["p1"], -wdt / 2), ("period_2", COLORS["p2"], wdt / 2)):
        ax2.plot(x + off, m2[k]["probability_pct"], "o", color="k", mfc=c, ms=6)
    ax2.set_ylabel("probability of deficit (%), markers")
    ax2.set_ylim(0, 100)
    bars(axes[1, 1], lambda k: m2[k]["deficit_episodes"], "number of episodes",
         "(d) Deficit frequency: low-wind episodes (80 m)")
    fig.suptitle("Semi-monthly comparison: deficit, duration, probability and frequency are different metrics")
    _save(fig, plot_dir, "05_semimonthly_comparison.png")


def main() -> None:
    config = load_config()
    plot_dir = PROJECT_ROOT / config.get("plot_dir", "plot")
    plot_dir.mkdir(parents=True, exist_ok=True)
    wind10, wind80 = load_winds()
    fig_interpolation(wind10, plot_dir)
    fig_model1(wind10, plot_dir)
    fig_model2(wind10, wind80, plot_dir)
    fig_analytic(plot_dir)
    fig_semimonthly(wind10, wind80, plot_dir)


if __name__ == "__main__":
    main()
