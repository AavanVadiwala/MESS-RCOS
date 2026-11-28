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
