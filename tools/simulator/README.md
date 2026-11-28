# MESS node simulator

`sim.py` pretends to be the collector ESP32. It prints the same `MESS_READING` lines the
firmware prints over USB serial, for as many fake nodes as you want, so the whole server
side (`server/windows/collector.py` → API → Postgres → dashboard) can be developed and
stress-tested with no hardware.

It does **not** simulate the radio or the mesh. Range, relaying, battery life and
firmware stability still need real boards.

## Requirements

- Python 3, standard library only.
- `collector.py` lives on `feature/read_sensor_data`. Merge that branch first.
- On Windows, either use WSL (recommended) or install pyserial and com0com (see below).

## Options

| Option | Default | What it does |
|---|---|---|
| `--nodes N` | 3 | Number of fake boards |
| `--rate R` | 1 | Readings per second, per sensor, per node (the firmware does 1) |
| `--duration S` | forever | Stop after S seconds |
| `--seed N` | random | Repeatable runs |
| `--pty` | off | Create a virtual serial port (Mac/Linux/WSL) |
| `--serial PORT` | off | Write to a real or virtual serial port, e.g. `COM20` |
| `--drop-node N` | none | Node N goes silent at `--drop-at` (repeatable) |
| `--drop-at S` | 60 | When dropped nodes stop |
| `--reboot-node N` | none | Node N reboots every `--reboot-every` seconds (repeatable) |
| `--reboot-every S` | 300 | Reboot interval |
| `--missing SENSOR` | none | Report `bme280`, `sgp30` or `bh1750` as not installed on every node |
| `--garbage F` | 0 | Corrupt this fraction of lines, e.g. `0.05`: cut off, one character changed, or pure noise |

Load per second = nodes × 3 sensors × rate. For example, 6 nodes at the normal rate = 18 lines/s.

## Test recipes

Give each test its own database (`--database`) so results don't mix, and keep heavy tests
on the Linux drive (`~/`): writing to `/mnt/c` from WSL is about 2.5× slower.

| Test | Simulator | Check |
|---|---|---|
| Long run | `--nodes 6` (leave overnight) | No pauses, no sequence gaps |
| Heavy load | `--nodes 30 --rate 10 --duration 300` | Collector's saved rate vs. 900/s offered |
| Bad data | `--nodes 6 --garbage 0.05 --duration 300` | No crash; what got saved and uploaded |
| Node drop | `--nodes 6 --drop-node 2 --drop-at 60` | Does the dashboard show node 2 went silent? |
| Reboots | `--nodes 6 --reboot-node 1 --reboot-every 120` | Readings still accepted after a new session |
| Missing sensor | `--nodes 6 --missing sgp30` | Not-installed readings stay out of the API |
| Server outage | `--nodes 6`, then `docker compose stop web` for a while | Backlog uploads after `docker compose start web` |

Results so far are in [`docs/testing.md`](../../docs/testing.md).
