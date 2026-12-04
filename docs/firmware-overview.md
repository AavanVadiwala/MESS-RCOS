# Firmware Overview

This document describes the current ESP32 firmware used to collect environmental measurements and distribute them across an ESP-WIFI-MESH network.

## Quick start

1. Connect the sensors to the shared I2C bus.
2. Open an ESP-IDF terminal.
3. Run `cd firmware`.
4. Run `idf.py build flash monitor`.
5. Within five seconds of startup, enter `collector` or `node` in the serial monitor if the board role must be changed.
6. On the collector board, look for `MESS_READING` lines.

The default role is the role previously saved in NVS. Configure one board as the collector and the remaining boards as nodes.

## Purpose

The firmware is responsible for:

- Initializing and reading connected sensors.
- Publishing measurements once per second.
- Assigning sensor readings to their origin board.
- Relaying readings through the mesh network.
- Sending accepted readings to a serial collector.
- Persisting the board's collector or node role.

## Hardware platform

The firmware targets the ESP32 and uses ESP-IDF with FreeRTOS.

All supported sensors share I2C bus 0. The shared-bus drivers create the bus when the first sensor initializes it and reuse that handle for later sensors.

| Signal | GPIO |
|---|---|
| SDA | GPIO 21 |
| SCL | GPIO 22 |

Each sensor should receive 3.3 V and ground. Sensor I2C addresses are:

| Sensor | Address | Measurements |
|---|---|---|
| BME280 | `0x76` or `0x77` | Temperature, humidity, pressure |
| SGP30 | `0x58` | Equivalent CO2, TVOC |
| BH1750 | `0x23` | Ambient light |

The BME280 should be the first sensor in the physical I2C chain. The SGP30 and BH1750 may be swapped after it.

## Sensor IDs and output order

Sensor readings are identified consistently by the following IDs:

| Sensor | ID | Read order |
|---|---|---|
| BME280 | `0` | Temperature, humidity, pressure |
| SGP30 | `1` | eCO2, TVOC |
| BH1750 | `2` | Illuminance |

The sensor polling task requests all measurements once per second. BME280 data is currently reported as three values in temperature, humidity, pressure order.

## Firmware components

### Main application

[app_main.c](../firmware/main/app_main.c) owns the sensor polling task.

The task:

1. Initializes every sensor.
2. Waits a random 20--980 ms after startup to distribute transmissions.
3. Reads each sensor once per second.
4. Validates the sensor status and expected value count.
5. Formats the result as printable text.
6. Sends the result to the broadcast component.

The task also stamps each measurement with the ESP32 uptime returned by `esp_timer_get_time()`. Failed sensor reads are published as ESP-IDF error statuses instead of omitting the reading entirely.

## Component responsibilities

| Component | Responsibility |
|---|---|
| `main` | Creates the application task and polling loop. |
| `bme280` | Initializes and reads temperature, humidity, and pressure. |
| `sgp30` | Initializes and reads eCO2 and TVOC. |
| `bh1750` | Initializes and reads ambient light. |
| `sensor_types` | Defines the common sensor result structure. |
| `mess_broadcast` | Manages NVS role selection, Wi-Fi, mesh startup, and publishing. |
| `mess_mesh` | Encodes records, validates frames, deduplicates readings, and caches relays. |
| `mess_serial_conn` | Formats accepted readings for the serial console. |

### BME280 driver

The BME280 component:

- Shares the I2C bus with the other sensors.
- Automatically probes addresses `0x76` and `0x77`.
- Verifies the BME280 chip ID.
- Loads factory calibration data.
- Converts raw temperature, pressure, and humidity readings.
- Reports temperature in degrees Celsius, relative humidity in `%RH`, and pressure in hPa.

> **Output-format note:** the BME280 reading array is currently ordered as temperature, humidity, then pressure. The polling loop's text labels should be kept synchronized with that order when updating the sensor output format.

### SGP30 driver

The SGP30 component:

- Uses address `0x58`.
- Verifies its serial number and feature set.
- Starts the air-quality measurement algorithm.
- Requests eCO2 and TVOC readings once per second.
- Checks CRC-8 values for received data words.
- Uses a one-second-style baseline warm-up period; the first approximately 15 readings are fixed at 400 ppm eCO2 and 0 ppb TVOC.

### BH1750 driver

The BH1750 component:

- Uses address `0x23`.
- Starts a high-resolution measurement.
- Waits 180 ms for the conversion.
- Converts the raw reading to lux.

### Sensor types

The shared `sensor_reading_t` structure contains:

- An ESP-IDF status code.
- A value count.
- Up to three floating-point values.
- Optional stub text used by field testing.

### Broadcast component

The broadcast component initializes flash, Wi-Fi, ESP-WIFI-MESH, and the board role.

At startup, it waits five seconds for serial input:

- `collector`: configures the board as the mesh root and serial receiver.
- `node`: configures the board as a mesh sender.

The role is saved in NVS under the `mess_mesh` namespace.

The mesh uses channel 1 by default and a configurable mesh AP password. The password is defined by `CONFIG_MESS_MESH_AP_PASSWORD` and defaults to `MESS12345`.

The broadcast component uses ESP-WIFI-MESH with the configured channel, a fixed mesh ID of `02:4d:45:53:53:01`, and a maximum of six mesh AP connections. The Wi-Fi station and AP modes are configured for the ESP long-range protocol.

### Mesh component

The mesh component provides the binary record format and duplicate-prevention cache.

Each reading frame contains:

- A `MESS` protocol marker.
- Protocol and record types.
- Origin MAC address.
- Random board session ID.
- Per-board sequence number.
- Measurement timestamp.
- Reading age.
- Sensor ID.
- Hop count.
- Human-readable reading text.

The frame header is 40 bytes. A reading can contain up to 200 printable ASCII text bytes, for a maximum frame size of 240 bytes.

The cache:

- Tracks up to 32 origin boards.
- Tracks up to 96 reading slots.
- Ignores stale, duplicate, invalid, and out-of-session records.
- Replaces an older pending reading from the same origin and sensor.
- Prevents forwarding loops and old-session relay data.

Records expire after 10 seconds and forwarding stops after 8 hops.

### Session and sequence behavior

Each boot creates a random 64-bit session ID. This allows the mesh cache to distinguish readings from a rebooted board from readings belonging to the board's previous session.

Each successful or attempted sensor publication increases that sensor board's sequence number. The cache compares sequence values to recognize new readings and ignore duplicates or older readings.

The origin MAC address identifies the board that generated a reading. Hops are set to zero for a local reading and incremented only when another board relays it.

### Serial component

The serial component converts mesh records into single-line JSON output:

```text
MESS_READING {"mac":"aa:bb:cc:dd:ee:ff","sensor":0,"time_us":"123456","session":"123456789","sequence":1,"reading":"sensor=bme280 status=ESP_OK C=25.12 Pa=50.1234 %RH=1013.25","via":null,"hops":null,"rssi":null}
```

The line includes the generating board MAC address, sensor ID, measurement time, session ID, sequence number, and textual measurement.

### Serial field reference

| Field | Format | Description |
|---|---|---|
| `mac` | Colon-separated hex | MAC address of the board that originated the reading |
| `sensor` | Integer | Sensor ID: `0` BME280, `1` SGP30, or `2` BH1750 |
| `time_us` | Unsigned integer string | ESP32 uptime when the measurement was acquired |
| `session` | Unsigned integer string | Random session ID assigned at boot |
| `sequence` | Unsigned integer | Publication sequence number |
| `reading` | String | Sensor name, status, and measurement values |
| `via` | `null` or string | Reserved for a relay path in future formats |
| `hops` | `null` or integer | Reserved by the current serial format |
| `rssi` | `null` or integer | Reserved by the current serial format |

## Reading flow

```text
Sensor
  -> sensor driver
  -> app_main polling task
  -> broadcast publishing component
  -> ESP-WIFI-MESH
  -> collector board
  -> serial JSON output
```

Sensor IDs are:

| Sensor | ID |
|---|---|
| BME280 | `0` |
| SGP30 | `1` |
| BH1750 | `2` |

## Building and flashing

Run the firmware from an ESP-IDF terminal:

```bash
cd firmware
idf.py build
idf.py flash
idf.py monitor
```

The combined command is:

```bash
cd firmware
idf.py build flash monitor
```

To erase existing NVS role settings before testing role selection:

```bash
idf.py erase-flash
idf.py flash monitor
```

Use `idf.py menuconfig` under **MESS Wi-Fi mesh** to change the channel or mesh AP password.

## Configuration notes

- Run `idf.py menuconfig` to change the mesh channel or password.
- The channel must be the same for every board in the mesh.
- The mesh password must be between 8 and 63 characters.
- One board must be configured as the collector.
- The remaining boards should be configured as nodes.

## Error and recovery behavior

- Sensor initialization failures are retained for the sensor and reported during each read attempt.
- The SGP30 returns fixed warm-up values for approximately the first 15 readings after initialization.
- Mesh publication on a node fails if the board is not connected to a mesh parent.
- A reading is not retried after a failed broadcast submission.
- Frames older than 10 seconds are not forwarded.
- Newer pending readings replace older pending readings for the same origin and sensor.
- A reboot invalidates pending readings from the previous session for that origin.

## Troubleshooting

### A sensor is never detected

- Confirm 3.3 V, ground, SDA, and SCL wiring.
- Confirm the shared SDA and SCL lines are GPIO 21 and GPIO 22.
- Verify that no I2C address conflict exists.
- Confirm that the BME280 is set to `0x76` or `0x77`.
- Check the serial monitor for initialization error names.

### A reading is published but the values look invalid

- Confirm the sensor has completed startup and warm-up.
- Allow the SGP30 approximately 15 seconds of one-reading-per-second operation before evaluating its baseline.
- Check that the sensor label and number of values match the sensor's output.

### Nodes cannot reach the collector

- Verify that every board uses the same mesh channel.
- Verify that every board uses the same mesh AP password.
- Ensure at least one board is configured as `collector`.
- Check that boards are within mesh range and have parent connectivity.
- Check serial startup output for the selected mesh role.

### `MESS_READING` lines do not appear

- Confirm the serial monitor is attached to the board configured as `collector`.
- Ensure the board role was saved successfully in NVS.
- Watch for mesh parent connection and role startup messages.
- Test with only the collector and one node before expanding the network.
