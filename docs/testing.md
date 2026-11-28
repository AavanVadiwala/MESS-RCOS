# Testing (Milestone 3)

Milestone 3 asks us to push the system until it breaks, then make it more resilient. This
page records what was tested, how, and what we found.

**So far:** the server side (collector → API → database → dashboard) has been tested with
simulated nodes. Hardware tests (radio, mesh, battery) are still to do and are listed at
the bottom.

## Setup

| | |
|---|---|
| Nodes | Simulated with [`tools/simulator/sim.py`](../tools/simulator/README.md): same serial format as the collector ESP32 |
| Collector | `server/windows/collector.py` (from `feature/read_sensor_data`), reading the simulator over a virtual serial port |
| Server | `software/docker-compose.yml`: Express API, Postgres 16, Shiny |
| Machine | Windows laptop: simulator and collector in WSL 2 (Ubuntu), Docker Desktop |
| Normal load | 6 nodes × 3 sensors × 1 reading/s = **18 readings/s** |

All times are Pacific.

## Summary

| Test | Date | Result | Main finding |
|---|---|---|---|
| [Short run](#short-run) | Nov 25 | Pass | No readings lost |
| [Long run](#long-run) | Nov 25 | Pass | 6.55 h with nothing lost; archive grows ~740 MB/day |
| [Heavy load](#heavy-load) | Nov 27 | Found the limit | Collector tops out at ~240 readings/s (~80 nodes) |
| [Bad data](#bad-data) | Nov 27 | Pass, 2 weaknesses | Phantom nodes and undetectable digit changes; needs a checksum |
| [Backlog recovery](#backlog-recovery) | Nov 27 | Pass | ~487k readings took ~2 h to upload; live view lags meanwhile |

## Short run

**Nov 25, 00:03–00:07.** 6 nodes, API not running.

- 4,788 readings saved in 265 s (18.1/s), 6 boards registered.
- No gaps in sequence numbers after the collector connected.

**Pass.**

## Long run

**Nov 25, 00:48–07:21 (6.55 h, overnight).** 6 nodes, API not running, so everything was
held in the collector's local archive.

- 424,386 readings saved at a steady **18.0/s**.
- **0** pauses over 5 s, **0** sequence gaps.
- Archive (`server/data/readings.sqlite3`) reached 202 MB: **~470 bytes per reading**.

For 6 nodes, that's about **30 MB/hour, 740 MB/day, 5 GB/week**. A Raspberry Pi collector
left for a week needs a 16 GB+ SD card. The archive stores every reading twice (the raw
line plus the API payload), so it could be made smaller.

**Pass.** *Not covered: real ESP32s staying up overnight. Needs hardware.*

## Heavy load

**Nov 27.** 30 nodes at 10 readings/s per sensor = **900 readings/s offered** (50× normal).

| Where the collector's database was | Saved | Rate |
|---|---|---|
| Windows drive (`/mnt/c/...`), 10 min | 58,469 | **96/s** |
| WSL Linux drive (`~/`), 5 min (collector connected for 144 s) | 34,508 | **240/s** |

Everything above that rate was lost at the serial buffer (the simulator reported 233,660
of 270,000 lost in the second run, including ~2.5 min before the collector connected).

**Finding: two bottlenecks.**
1. Writing to the Windows drive from WSL is ~2.5× slower. A Pi or native setup avoids this.
2. The collector commits each reading separately with `synchronous = FULL`, which caps it
   even on Linux.

At ~240/s the collector handles **~80 nodes** at the normal rate. Our 6 nodes use ~8% of
that, so this isn't a problem today.

**Suggested fix:** commit readings in batches (e.g. every 0.5 s). **To do:** measure the
rate on the Raspberry Pi, whose SD card is slower than a laptop SSD.

## Bad data

**Nov 27, 5 min.** 6 nodes, **5% of lines corrupted**: cut off mid-line, one character
changed, or pure noise. This is what a loose cable or electrical noise could do.

- 5,400 lines sent (544 lost before the collector connected).
- Collector **did not crash**.
- ~285 damaged lines discarded outright.
- 15 saved with broken text (e.g. `sensor=sgp(0`, `status=ES{_OK`, `lux=317~2`). **None
  uploaded**: `api_payload()` rejects anything without an exact sensor name, `ESP_OK` and
  valid numbers.

**Weaknesses found:**
1. **Phantom node.** One changed character turned MAC `24:6f:28:00:00:06` into
   `24:6f:2e:00:00:06`. The line was otherwise valid, so the collector registered a 7th
   board that doesn't exist, and its reading would show on the dashboard.
2. **Wrong values can't be detected.** If one digit changes (e.g. `C=22.4` → `C=29.4`), the
   line is still valid and the wrong value uploads.

**Pass, with two weaknesses.** **Suggested fix:** add a checksum (e.g. CRC32) to each
`MESS_READING` line in `mess_serial_conn.c` and have the collector drop lines that fail it.
That catches both. How often this happens for real depends on the cable, so it should be
checked with real boards.

## Backlog recovery

**Nov 27, from ~20:13.** About **487,000** readings had built up in the collector's
archive while the API was down (overnight run plus tests). Then the API was started with
6 live nodes still sending.

- Upload rate **~85 readings/s** (~67/s net, since 18/s new readings kept arriving).
- Backlog cleared at **[fill in exact time]**, between 22:08 and 22:46: **~2–2.5 h** in total.
- After that, the collector kept up with live data, with at most ~1 s of readings waiting.

**Pass.** **Finding:** while catching up, the dashboard showed old data. The collector
uploads oldest first, one reading per request, so after an all-night outage the "live" view
would be ~2 h behind. **Suggested fix:** send several readings per request (the API already
accepts up to 1,000), and/or upload the newest readings first.

**To check:** the collector's README warns that a retry after a lost response can create a
duplicate row. Count duplicates in Postgres after an outage.

## Issues found

| Issue | Where | Suggested fix |
|---|---|---|
| Collector caps at ~240 readings/s | `collector.py` | Commit to SQLite in batches |
| Slow when the archive is on the Windows drive from WSL | Setup | Keep the archive on the Linux drive, or run natively |
| Damaged serial lines can create phantom nodes or wrong values | Firmware + collector | CRC32 checksum on each `MESS_READING` line |
| Live view ~2 h behind after a long outage | `collector.py` | Batch uploads; newest first |
| Archive ~740 MB/day for 6 nodes | `collector.py` | Don't store each reading twice; rotate old data |
