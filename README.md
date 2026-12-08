# Wind-deficit

Calculus 1 assignment (Group 21): measuring how much the wind falls **below a threshold** `b` in Da Nang (April 2024), using a piecewise-linear wind speed function `v(t)`, exact integration, and derivatives with respect to the threshold.

## Setup

```bash
pip install -r requirements.txt
# or on Google Colab: colab install -r requirements.txt
```

## Pipeline

| Step | Command | Output |
| --- | --- | --- |
| Fetch (Open-Meteo, no key) | `python API/fetch.py` | `raw data/v<UTC_TIMESTAMP>/` (`hourly_data.csv`, `minutely_15_data.csv`, `description.md`) |
| Validate | `python API/validate.py` | schema/spacing/missing-value report |
| Preprocess | `python API/prerpocessing.py` | `processed data/wind_{1h,15min,30min,2h}.csv` |
| Deficit indices + verification | `python API/deficit.py` | `processed data/model*_summary_*.csv`, `threshold_sweep_curves.csv` |
| Diagrams | `python API/plot_deficit.py` | `plot/01..05_*.png` |

All settings (coordinates, dates, API URL, folders) live in [`data.yml`](data.yml). Details of each script: [`API/description.md`](API/description.md).

```python
from API.prerpocessing import select_wind_data
df_hourly = select_wind_data("hourly")   # also "15min", "30min", "5min", ...
```

## Models

`v(t)` (m/s) is the linear interpolation of the hourly samples, `t` in **hours** since 2024-04-01 00:00 (UTC+7). Each hourly segment is split at the exact points where `v(t) = b`, so every integral is computed in closed form.

**Model 1 – wind speed deficit** (m/s·h):

$$D(b)=\int_a^c \max\{b-v(t),0\}\,dt$$

**Model 2 – turbine energy deficit** (kWh), Siemens SWT-3.2-113 (cut-in 3, rated 12, cut-out 32 m/s, rated power 3200 kW, `P(v)=a(v³−v_in³)` between cut-in and rated, `a = P_r/(v_r³−v_in³)`):

$$D_P(b)=\int_a^c \max\{P(b)-P(v(t)),0\}\,dt$$

**One-sided derivatives** (`T` = duration in hours):

$$D'(b^-)=T_{v<b},\quad D'(b^+)=T_{v\le b},\qquad D_P'(b^\pm)=P'(b^\pm)\,T$$

They differ exactly when the wind stays at `v = b` on an interval, and the jump equals that interval's length.

### Verification (all pass in `python API/deficit.py`)
- Analytic example `v(t)=2+2t`, `b=3`: crossing at 0.5 h, `D(3)=0.25` m/s·h, `D'(3)=0.5` h.
- Constant-speed plateau: left/right derivatives match one-sided finite differences, with a jump equal to the plateau length (also at `b = 3` and `b = 12` for Model 2).
- Exact integrals vs `scipy.integrate.quad` on the real data: relative error < 5·10⁻⁸.
- `D(b)` and `D_P(b)` are non-decreasing; `D(b)` is convex; `D_P(b)` is convex only on `[0, 12]` m/s (it is flat above rated speed, so the "convex for all b" claim holds only up to 12 m/s).
- Semi-monthly additivity: Period 1 + Period 2 = full month.

## Experimental results

**Data:** Da Nang (16.0544 °N, 108.2022 °E; grid point 16.0633, 108.2386, 6 m asl), Open-Meteo Historical Forecast API, 2024-04-01 00:00 → 2024-04-30 23:00 (`Asia/Ho_Chi_Minh`), **720 hourly values, 0 missing**, observation window fixed at `[0, 719] h`. Values are model output, not station measurements. Model 1 uses `wind_speed_10m`; Model 2 uses `wind_speed_80m` (hub height), with 10 m also reported.

### Model 1 – full month, `wind_speed_10m` ([CSV](processed%20data/model1_speed_deficit_summary_10m.csv))

| b (m/s) | D(b) (m/s·h) | T(v<b) (h) | Time below b | Episodes | D′(b⁻) = D′(b⁺) (h) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | 60.22 | 148.56 | 20.66 % | 35 | 148.56 |
| 3 | 323.68 | 367.03 | 51.05 % | 51 | 367.03 |
| 4 | 775.26 | 513.87 | 71.47 % | 36 | 513.87 |
| 5 | 1341.57 | 617.60 | 85.90 % | 30 | 617.60 |
| 6 | 2001.85 | 697.52 | 97.01 % | 9 | 697.52 |
| 7 | 2713.23 | 719.00 | 100 % | 1 | 719.00 |
| 8 | 3432.23 | 719.00 | 100 % | 1 | 719.00 |

Left and right derivatives coincide at every threshold, because the data has no flat stretch at exactly `v = b`. At `b = 7` and `8` the wind is always below the threshold, so `D′(b) = 719 h` (the whole window) and `D` grows linearly.

### Model 1 – first vs second half of April (each half is 359.5 h long)

| b (m/s) | D, Apr 1–15 | D, Apr 16–30 | Time below b, Apr 1–15 | Time below b, Apr 16–30 |
| ---: | ---: | ---: | ---: | ---: |
| 3 | 149.26 | 174.42 | 48.13 % | 53.97 % |
| 4 | 362.62 | 412.64 | 68.74 % | 74.20 % |
| 5 | 638.96 | 702.61 | 83.75 % | 88.04 % |
| 6 | 963.24 | 1038.61 | 96.32 % | 97.71 % |
| 7 | 1316.57 | 1396.67 | 100 % | 100 % |

The second half has the larger deficit at every threshold.

> **Note on the presentation numbers.** The script quotes `D(3)=323.83`, `D(5)=1341.87` and a `[0,360] h` / `[360,719] h` split (48.06 % vs 54.03 %, D = 149.36 vs 174.47). Those come from wind speeds rounded to 2 decimals. Our pipeline keeps the unrounded API values, which gives `323.68` and `1341.57` (about 0.02 % apart), and splits at the exact midpoint `359.5 h` so both halves have equal length. Rounding our data to 2 decimals reproduces the script's numbers exactly.

### Model 2 – turbine energy deficit, 80 m hub height ([CSV](processed%20data/model2_power_deficit_summary_80m.csv))

| b (m/s) | P(b) (kW) | D_P(b) full (kWh) | Apr 1–15 (kWh) | Apr 16–30 (kWh) | T(v<b) (h) | Time below b | D_P′(b⁺) (kWh per m/s) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 3 | 0.00 | 0 | 0 | 0 | 86.67 | 12.05 % | 4402.1 |
| 4 | 69.61 | 12 256.15 | 5 692.89 | 6 563.26 | 274.69 | 38.20 % | 24 804.3 |
| 5 | 184.36 | 55 060.69 | 25 740.15 | 29 320.54 | 445.30 | 61.93 % | 62 829.1 |
| 6 | 355.56 | 141 432.50 | 67 926.71 | 73 505.79 | 544.99 | 75.80 % | 110 727.8 |
| 7 | 594.47 | 282 716.45 | 137 522.00 | 145 194.46 | 632.62 | 87.99 % | 174 947.4 |

**Why `D_P(3) = 0`:** `3 m/s` is the cut-in speed, so `P(3) = 0` and there is no power gap, even though the wind is below 3 m/s for 86.67 h. The curve still has a corner there: the left derivative is 0, but the right derivative is `4402 kWh per m/s`, so `D_P` is not differentiable at `b = 3` (nor at `b = 12`).

For comparison, at 10 m the full-month `D_P` is 31 901.82 (b=4), 97 333.29 (b=5), 210 780.42 (b=6) and 380 875.92 kWh (b=7) ([CSV](processed%20data/model2_power_deficit_summary_10m.csv)). It is higher because 10 m wind is weaker than 80 m wind. Only the 80 m series is physically meaningful for a hub-height turbine.

> **Relation to the presentation demo.** Scenes 5–7 of the video script (118 h below 3 m/s; 50 834.52 and 127 840.53 kWh at b = 5 and 6; 24 191.59 vs 26 642.92 kWh) come from the Colab prototype that uses a **synthetic** wind series (`random.seed(42)`) and sums discrete hours. The table above uses the **real** April 2024 data with exact integration. The conclusions agree: `D_P(3)=0`, a steep increase from 5 to 6 m/s, and a larger deficit in the second half.

Full threshold sweeps `b ∈ [0, 14]` (step 0.1) are in [`threshold_sweep_curves.csv`](processed%20data/threshold_sweep_curves.csv).

### Diagrams

![Interpolation and crossings](plot/01_interpolation_and_crossings.png)
*Top: April wind at 10 m with the `b = 4` m/s deficit shaded and the half-month split. Bottom: 72 h zoom with hourly samples, interpolation and exact crossing points.*

![Model 1 deficit and derivative](plot/02_model1_deficit_and_derivative.png)
*`D(b)` is increasing and convex; its slope equals the time below `b`, and matches finite differences.*

![Model 2 turbine deficit](plot/03_model2_turbine_power_deficit.png)
*Power curve, energy deficit `D_P(b)` (flat for `b ≤ 3` and `b ≥ 12`) and its derivative with the corners at 3 and 12 m/s.*

![Analytic and one-sided derivatives](plot/04_analytic_and_onesided_derivatives.png)
*Check on `v = 2 + 2t` (`D(3) = 0.25`) and on a constant-speed plateau where `D′(b⁻) ≠ D′(b⁺)`.*

![Semi-monthly comparison](plot/05_semimonthly_comparison.png)
*Apr 1–15 vs Apr 16–30: deficit, duration, probability and number of episodes.*

### Key takeaways

- Raising the threshold deepens the existing gaps and adds more hours: at 10 m, `D` goes from 323.68 (b=3) to 1341.57 m/s·h (b=5), about 4× larger, while the time below only rises from 51 % to 86 %.
- **Deficit, duration, frequency and probability are different metrics.** The second half of April has more deficit and a longer time below `b`, and at `b = 4` it also has more separate low-wind episodes (35 vs 23 at 80 m), but at `b = 7` both halves are always below the threshold (probability 100 %, 1 episode) and only the deficit magnitude tells them apart.
- Energy deficit grows much faster than the speed deficit because power scales with `v³` between 3 and 12 m/s.

### Limitations
- Gridded model data (6 m asl grid point), not station or turbine measurements; `D_P` is a modeled energy shortfall for a reference turbine, not an actual yield.
- Hourly values joined by straight lines can miss short fluctuations; one month is not enough for long-term risk assessment.
- 720 hourly samples span 719 h, so the window is `[0, 719] h`.

## Team workflow

See [`AGENTS.md`](AGENTS.md) for conventions (config in `data.yml`, units m/s and hours, no committed caches).
