# Anomaly Detection

This is where the anomaly detection code for MESS will go. The goal is to catch things like an open window, the HVAC switching on or off, people filling a room, or a sensor breaking. It'll be a Python script that reads from the same Postgres database as the dashboard.

## How it works

We're using a rolling robust z-score (aka modified z-score). Each board's readings get compared to that same board's last hour, and anything way off gets flagged. Every board and each of its 6 values (temp, humidity, pressure, eCO2, TVOC, light) is handled separately.

1. Drop anything that isn't `ESP_OK` (SGP30 warm-up, missing sensors, read errors).
2. Take the median of each minute to cut down on noise.
3. For each minute, get the median and MAD (median absolute deviation) of the previous 60 minutes.
4. Score it:

   ```
   score = (value - median) / max(1.4826 * MAD, floor)
   ```

   The 1.4826 puts it on the same scale as a normal z-score, and the floor keeps a flat signal (like eCO2 sitting at 400) from blowing up over tiny changes.
5. Flag it if the score stays past ±3.5 for 2 minutes straight.

Starting numbers, to tune after field tests:

| Setting | Value |
|---|---|
| Baseline window | 60 min (no scoring for the first 30) |
| Threshold | 3.5 (standard cutoff, Iglewicz & Hoaglin) |
| Must last | 2 min |
| Floors | 0.1 °C, 0.5 %RH, 0.1 hPa, 10 ppm, 5 ppb, 5 lx |

Flags on the same board within 5 minutes then get combined:

- temp and eCO2 both drop = probably an open window
- temp or humidity changes but eCO2 doesn't = probably HVAC
- eCO2 or TVOC changes = people coming or going
- same thing on half the boards in a building = building-wide (HVAC schedule, or the weather for pressure)

Light alone doesn't count since sunlight changes it all day. We'll also run two fixed checks: eCO2 over 1000 ppm, and sensor health (out-of-range values, frozen readings, boards that stop sending).

## Why this method

- No training data needed. We'll only have a few days of unlabeled readings by December.
- Each room is compared to itself, so normal differences between old and new buildings (the thing we're actually measuring) don't get flagged.
- Median/MAD don't get dragged toward a spike like mean/std do, so a 10 minute open window doesn't hide itself.
- Easy to explain on the dashboard: "temp was 5 spreads below its last hour".
- It's a few lines of pandas and runs fine on a laptop or the Pi.

## What we didn't pick

- Fixed thresholds: would flag the older building constantly. Only used for air quality and sensor health.
- STL / Prophet: learn daily patterns, but need weeks of data. Good option for spring.
- Isolation Forest / LSTM: need training data and don't tell you which sensor caused the flag.

## Limitations

- Changes lasting over ~30 min stop being flagged once the baseline catches up. We mostly care about when they start anyway.
- Daily HVAC schedules will get flagged every day.
- The SGP30 takes ~12 hours after power-on to settle, so don't trust absolute eCO2 values right away.

## Testing

During field tests, log start and end times for things like opening a window, breathing on the SGP30, and flipping the lights, plus one overnight run to count false alarms. Tune the numbers above if needed and note any changes in [docs/decisions.md](../../docs/decisions.md).
