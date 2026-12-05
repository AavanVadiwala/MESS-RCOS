# MESS

MESS is an environmental monitoring system that collects readings from ESP32
boards placed in different locations. The boards send measurements over an
ESP-WIFI-MESH network configured for Long Range. One ESP32 acts as the collector,
combining its own readings with those from the other boards and streaming them
over USB to a Windows computer or Raspberry Pi. Each record carries the source
board's MAC address so measurements can be traced to the device that took them.

## Anomaly detection (MVP, still needs testing)

This branch adds a first version of anomaly detection in [analysis/anomaly/](analysis/anomaly/).
Every minute, [detect.py](analysis/anomaly/detect.py) looks at the last two hours of readings,
picks out things like open windows, HVAC changes, occupancy changes, poor air quality and
sensor problems, and saves them to an `anomalies` table. The dashboard lists them on a new
Anomalies tab. The [anomaly README](analysis/anomaly/README.md) explains how it works.

This is a minimum viable product and it still needs testing. So far it's only been checked
with made-up data. It hasn't been run against the real database or live boards, and the
thresholds are starting guesses that need tuning with field tests (opening a window,
breathing on the SGP30, leaving it running overnight).

The detector starts automatically with the Docker stack (`docker compose up` in `software/`) as
the `detector` service, and `docker compose logs -f detector` shows what it's doing. To run it by
hand instead, stop that service and run:

```powershell
python -m pip install -r .\analysis\anomaly\requirements.txt
python .\analysis\anomaly\detect.py
```

To test without boards, install the requirements above and run `python .\analysis\anomaly\simulate.py`. It sends
two hours of fake readings for one board with an open window, high CO₂ and an HVAC change built in,
and those should show up on the Anomalies tab within a minute. Only run it once per database, since
running it again adds overlapping fake data.

If your database was created before this branch, add the new table first by running
`docker compose exec db psql -U mess -d mess -f /docker-entrypoint-initdb.d/schema.sql`
from `software/`.

## From sensors to dashboard

| Sensor | Measurements |
| --- | --- |
| BME280 | Temperature (°C), pressure (Pa), and relative humidity (%RH) |
| SGP30 | CO₂-equivalent (ppm) and total volatile organic compounds (ppb) |
| BH1750 | Illuminance (lux) |

Each ESP32 polls its sensors once per second. The [Python collector](server/README.md)
archives the serial records in SQLite, including missing-sensor, warm-up, and
error statuses. It uploads complete measurements to the API and retries pending
uploads when the API is available. [Docker Compose](software/docker-compose.yml)
runs the API, PostgreSQL, and the dashboards. React displays sensor tables on
port 3000, and R Shiny displays graphs on port 3838.

## Set up a deployment

1. Wire the sensors and [build and flash the firmware](#build-flash-and-monitor).
2. Connect the boards over USB and follow the [Windows setup](server/README.md)
   or [Raspberry Pi setup](server/raspberry%20pi/README.md) to assign collector
   and node roles and start the server.
3. Open port 3000 on the server for sensor tables or port 3838 for graphs.

## Repository layout

| Path | Contents |
| --- | --- |
| [firmware/](firmware/) | ESP-IDF application, sensor drivers, and mesh transport |
| [server/](server/) | USB serial collection, SQLite archive, and host setup |
| [software/](software/) | API, database schema, dashboards, and Compose configuration |
| [analysis/](analysis/) | Anomaly detection (MVP, still needs testing) |
| [Schematics/](Schematics/) | Hardware schematics |
| [docs/](docs/) | Project decisions, milestones, and references |

## Field testing and remaining work

The BME280, SGP30, and BH1750 drivers now publish real sensor values; the
SGP30's first 15 successful samples are reported as `status=warming_up value=null`
while it warms up.

| Sensor | Status and remaining work |
|---|---|
| BME280 | Reads temperature (C), pressure (Pa), and humidity (%RH) over I2C0 on SDA GPIO 21 / SCL GPIO 22. Supports addresses `0x76` and `0x77`; verify wiring on the target hardware. |
| SGP30 | Initializes the I2C bus, confirms the sensor's serial and feature set, starts the air-quality algorithm, and reads CO2-equivalent (ppm) and TVOC (ppb) once per second. Baseline and humidity compensation handling remain to be tuned on the target platform. |
| BH1750 | Reads single-shot high-resolution illuminance in lux using the shared I2C0 bus. The sensor supports addresses `0x23` and `0x5C` and uses a 180 ms conversion delay before reading its 16-bit result. |

The sensors share I2C port 0 by default, with SDI (SDA) on GPIO 21 and SCK (SCL)
on GPIO 22. To change the bus settings, open **MESS I2C** in `idf.py menuconfig`.
The BME280 publishes its readings as `C`, `Pa`, and `%RH`.

For a standalone scan, enable **Scan I2C once at boot and stop** under **MESS I2C**,
then build and flash. The serial monitor at 115200 baud prints the configured
GPIOs and responding addresses. Reset the board to repeat the scan. Disable the
setting and rebuild to resume measurements.

If a sensor gives no I2C response at startup, its record contains
`status=sensor_not_installed value=null`. A wrong chip ID or another I2C
failure carries the ESP-IDF error name. Other installed sensors continue to
produce their own records.

## Separate hotspot collection on the firmware branch

The [sensor hotspot project](https://github.com/AavanVadiwala/MESS-RCOS/tree/firmware/bme280_hotspot)
uses two ESP32 builds. Flash `bme280_hotspot/sensor` on the board wired to the
sensors and `bme280_hotspot/brain` on the gateway. The sensor probes and reads
each installed device separately, then sends the available values together in
an HTTP POST to the gateway. The gateway serves live graphs to devices on its
Wi-Fi hotspot. That project also uses BME280 humidity to compensate SGP30 gas
readings when both sensors are present.


## Build, flash and monitor

Flash the same build onto every board. Replace COM10 with your board's port.

```powershell
# Build only
./build_and_flash.ps1 -Build

# Build, flash and monitor
./build_and_flash.ps1 -Build -Port COM10 -Monitor

# Flash the existing build and monitor
./build_and_flash.ps1 -Port COM10 -Monitor

# Monitor without flashing
./build_and_flash.ps1 -Port COM10 -MonitorOnly
```

The firmware image is `firmware/builds/MESS.bin`.
