# Database Test Scripts: User Guide

The scripts in [`software/db/db_test/`](../../software/db/db_test/) write test
sensor readings into the PostgreSQL database and read them back. Use them to
check that the database, the schema and your connection settings work, or to
put data on the dashboard, without any sensor hardware.

| Script | What it does |
| --- | --- |
| [`random_input.py`](../../software/db/db_test/random_input.py) | Fills every sensor table with 10 random readings in one run |
| [`manual_input.py`](../../software/db/db_test/manual_input.py) | Manual input that lets you type in readings one at a time and view the latest ones |

## 1. Setup

You only need to do this once.

1. **Install Python 3.**
2. **Install the Python packages:**

   ```powershell
   pip install "psycopg[binary]" python-dotenv
   ```

3. **Create the environment file.** The scripts read the database login from
   `software/web/.env`. If that file doesn't exist, copy
   `software/web/.env.example` to `software/web/.env`. The scripts use these
   variables:

   | Variable | Required | Meaning |
   | --- | --- | --- |
   | `POSTGRES_DB` | Yes | Database name |
   | `POSTGRES_USER` | Yes | Database user |
   | `POSTGRES_PASSWORD` | Yes | Database password |
   | `DB_HOST` | No | Database host. Defaults to `127.0.0.1` |

4. **Start the database.** From the `software` folder:

   ```powershell
   docker compose up -d db
   ```

   The database listens on port `5432`.

## 2. What gets written

Each sensor has its own table, defined in
[`software/db/schema.sql`](../../software/db/schema.sql):

| Sensor | Table | Values |
| --- | --- | --- |
| `bme280` | `bme280_data` | `temperature` (°C), `humidity` (%RH), `pressure` (hPa) |
| `sgp30` | `sgp30_data` | `eco2` (ppm), `tvoc` (ppb), whole numbers |
| `bh1750` | `bh1750_data` | `lux` (lx) |

Every row also stores:

- `recorded_at`: when the reading was taken
- `sensor_id`: always `9` for test data
- `loc`: always `Room 101` for test data

To use a different sensor ID or location, edit `temp_sensor_id` and `temp_loc`
at the top of either script.

## 3. Filling the database automatically (`random_input.py`)

Run this when you just need some data in the tables:

```powershell
cd software/db/db_test
python random_input.py
```

The script:

1. Inserts 10 readings for each sensor (30 rows in total).
2. Picks random values within realistic ranges:

   | Sensor | Ranges |
   | --- | --- |
   | `bme280` | temperature 20–25, humidity 40–50, pressure 1010–1015 |
   | `sgp30` | eco2 400–600, tvoc 0–60 |
   | `bh1750` | lux 300–350 |

3. Timestamps the readings 5 seconds apart, with the newest at the current
   time, so they plot as a short time series.
4. Prints the 10 most recent readings for each sensor.

Each run adds another 30 rows. Existing data is never deleted.

### Changing what it generates

All settings are at the top of `random_input.py`:

| Setting | Default | Meaning |
| --- | --- | --- |
| `NUM_READINGS` | `10` | Readings per sensor |
| `INTERVAL_S` | `5` | Seconds between readings |
| `SENSORS` | see above | Value range for each column, as `(min, max)` |

If you add or rename a column in `SENSORS`, it must match the column name in
`schema.sql`.

## 4. Entering readings by hand (`manual_input.py`)

Run this when you want to control the exact values, for example to test how
the dashboard shows a very high CO₂ reading:

```powershell
cd software/db/db_test
python manual_input.py
```

The script shows a menu with three commands.

### `live`: add a reading

1. Type the sensor name: `bme280`, `sgp30` or `bh1750`.
2. Type its values on one line, separated by spaces, in this order:

   | Sensor | Order | Example |
   | --- | --- | --- |
   | `bme280` | temperature humidity pressure | `22.5 45 1013.2` |
   | `sgp30` | eco2 tvoc | `450 20` |
   | `bh1750` | lux | `320` |

3. The reading is saved immediately and gets the current time as its
   timestamp.
4. Press **Enter** to add another reading, or type `back` to return to the
   menu.

If you type an unknown sensor, a non-number, or the wrong number of values,
the script prints what went wrong and saves nothing. You can then try again.

### `output`: view recent readings

Type a sensor name to see its 10 most recent readings, newest first. For
example:

```text
Last 10 readings for bme280:
Recorded at          temperature     humidity     pressure
-----------------------------------------------------------
2026-12-04 16:40:12        22.50        45.00      1013.20   (Sensor 9, Location: Room 101)
```

This shows all readings in the table, including ones from `random_input.py`
or real sensors.

### `exit`: quit

`exit`, **Ctrl+C** or **Ctrl+D** all close the script. Readings you've
already entered stay saved.

## 5. Troubleshooting

| Problem | Likely cause and fix |
| --- | --- |
| `KeyError: 'POSTGRES_DB'` | `software/web/.env` is missing or doesn't set that variable. See [Setup](#1-setup), step 3. |
| `connection refused` or a timeout | The database isn't running. Run `docker compose up -d db` from `software`. If the database runs on another machine, set `DB_HOST` in `.env`. |
| `password authentication failed` | The login in `.env` doesn't match the database. Check `POSTGRES_USER` and `POSTGRES_PASSWORD`. |
| `relation "bme280_data" does not exist` or `column ... does not exist` | The database was created with an older schema. `schema.sql` only runs the first time the database volume is created. To reset it, run `docker compose down -v` and then `docker compose up -d db` from `software`. **This deletes all stored data.** |
| `ModuleNotFoundError: No module named 'psycopg'` | Install the packages from [Setup](#1-setup), step 2. |
