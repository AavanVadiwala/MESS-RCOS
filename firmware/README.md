To run any individual sensor, connet pins as follows:
BH1750 --> `I2C0 SDA` GPIO 21, `I2C0 SCL` GPIO 22, `VIN` --> `3.3V`, `GND` --> `GND`
BME280 --> `I2C0 SDI` GPIO 21, `I2C0 SCA` GPIO 22, `VIN` --> `3.3V`, `GND` --> `GND`
SGP30 --> `I2C0 SDA` GPIO 21, `I2C0 SCL` GPIO 22, `VIN` --> `3.3V`, `GND` --> `GND`

Then in the ESP-IDF terminal, run the following commands to build and flash the firmware:

```bash
cd firmware
idf.py build
idf.py flash
idf.py monitor

Or 
cd firmware
idf.py build flash monitor
```
This will build the firmware, flash it to the ESP32 board, and start monitoring the output. Sensor readings will be printed in the terminal, including temperature, pressure, humidity, CO₂-equivalent, TVOC, and illuminance values, depending on which sensors are connected. Each reading will also include a timestamp, the MAC address of the ESP32 that generated it, and a status message indicating whether the reading was accepted or rejected by the mesh network.

When connecting all three sensors, ensure that their I2C addresses do not conflict. The BME280 can use either 0x76 or 0x77, while the SGP30 uses 0x58 and the BH1750 uses 0x23. If you encounter issues with sensor readings, double-check the wiring and I2C addresses.

Based on our testing, we recommend connecting the BME280 first on the breadboard, followed by either the SGP30 or the BH1750. The BME280 was the most finicky sensor during setup, while the other two sensors could be connected in either order. The SGP30 and BH1750 can therefore be swapped, but we recommend keeping the BME280 first for a more consistent setup.