# Firmware Overview

This document summarizes the firmware implemented for the MESS ESP32 nodes. The firmware collects environmental measurements and distributes them across an ESP-WIFI-MESH network.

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

All supported sensors share I2C bus 0:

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

## Firmware components

### Main application

[app_main.c](../main/app_main.c) owns the sensor polling task.

The task:

1. Initializes every sensor.
2. Waits a random 20--980 ms after startup to distribute transmissions.
3. Reads each sensor once per second.
4. Validates the sensor status and expected value count.
5. Formats the result as printable text.
6. Sends the result to the broadcast component.

### BME280 driver

The BME280 component:

- Shares the I2C bus with the other sensors.
- Automatically probes addresses `0x76` and `0x77`.
- Verifies the BME280 chip ID.
- Loads factory calibration data.
- Converts raw temperature, pressure, and humidity readings.
- Reports temperature in degrees Celsius, relative humidity in `%RH`, and pressure in hPa.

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

The cache:

- Tracks up to 32 origin boards.
- Tracks up to 96 reading slots.
- Ignores stale, duplicate, invalid, and out-of-session records.
- Replaces an older pending reading from the same origin and sensor.
- Prevents forwarding loops and old-session relay data.

Records expire after 10 seconds and forwarding stops after 8 hops.

### Serial component

The serial component converts mesh records into single-line JSON output:

```text
MESS_READING {"mac":"aa:bb:cc:dd:ee:ff","sensor":0,"time_us":"123456","session":"123456789","sequence":1,"reading":"sensor=bme280 status=ESP_OK C=25.12 %RH=50.1234 hPa=1013.25","via":null,"hops":null,"rssi":null}
```

The line includes the generating board MAC address, sensor ID, measurement time, session ID, sequence number, and textual measurement.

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

## Configuration notes

- Run `idf.py menuconfig` to change the mesh channel or password.
- The channel must be the same for every board in the mesh.
- The mesh password must be between 8 and 63 characters.
- One board must be configured as the collector.
- The remaining boards should be configured as nodes.
