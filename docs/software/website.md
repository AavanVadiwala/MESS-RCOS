# MESS Website: User Guide

The MESS website shows the readings collected by the sensors. You can view the
latest data for each sensor, filter it by time or location, and open the R
analysis page.

The code is in [`software/web/`](../../software/web/). The React frontend is in
[`frontend/my-react-app-js/`](../../software/web/frontend/my-react-app-js/).

## 1. Starting the website

You need [Docker](https://www.docker.com/) installed.

1. Create `software/web/.env` by copying `software/web/.env.example`. The
   defaults work for local use.
2. From the `software` folder, run:

   ```powershell
   docker compose up --build
   ```

   This starts three services:

   | Service | Address | What it is |
   | --- | --- | --- |
   | `web` | <http://localhost:3000> | The website and its API |
   | `db` | `localhost:5432` | PostgreSQL database |
   | `shiny` | <http://localhost:3838> | R analysis page |

3. Open <http://localhost:3000> in a browser. Other devices on the same network
   can use `http://<this computer's IP>:3000`.

To stop it, press **Ctrl+C**, or run `docker compose down` from `software`.

The tables are empty until data arrives. To add test data without sensors, run
one of the scripts described in [db_test.md](db_test.md).

## 2. Pages

Use the buttons at the top of the page to switch between pages:

| Button | Shows |
| --- | --- |
| **BME280** | Temperature (°C), humidity (%) and pressure (hPa) |
| **SGP30** | eCO₂ (ppm) and TVOC (ppb) |
| **BH1750** | Light level (lux) |
| **Info** | What MESS is and what each sensor measures. This page opens first. |
| **Analysis** | The R analysis page, embedded from port 3838 |

## 3. Viewing sensor data

Each sensor page shows a table with the time, the sensor's values and the
location of each reading. The table **refreshes every 2 seconds**, so new
readings appear on their own.

### How many readings to show

Type a number in **Load latest** and press **Go**.

- The default is `10`.
- You can enter any whole number from `1` to `1000`.
- Enter `-1` to show every reading.

If you enter anything else, the page shows an error in red. Enter a valid
number to clear it.

### Sorting

Click a column header to sort by that column, highest or newest first. Click
it again to reverse the order. The arrow next to the header shows the
current order.

### Filtering by time

1. Tick **Time filter**.
2. Set the **From** and **to** date and time. Both default to today, from
   00:00 to 23:59, in your own time zone.

Only readings taken in that range are shown. **Load latest** still applies,
so you see the newest readings within the range. Untick the box to turn the
filter off.

### Filtering by location

1. Tick **Location filter**.
2. Type the location, for example `Room 101`.

Only readings from that location are shown. The name must match exactly,
including capital letters. Untick the box to turn the filter off.

Your filter settings stay the same when you switch between sensor pages.

## 4. Analysis page

The **Analysis** page shows the R Shiny app from the `shiny` service inside
the website. If it's blank, check that the `shiny` service is running and
that <http://localhost:3838> opens in your browser.

## 5. Troubleshooting

| Problem | Fix |
| --- | --- |
| The page doesn't load | Check that `docker compose up` is still running and shows `running on port 3000`. |
| "No readings yet" | The database has no data for that sensor, or nothing matches your filters. Turn the filters off, or add test data with [db_test.md](db_test.md). |
| "Error: Error retrieving data" | The website can't reach the database. Check that the `db` service is running. |
| "Error: Expected limit to be ..." | The number in **Load latest** isn't valid. See [How many readings to show](#how-many-readings-to-show). |
| The Analysis page is blank | The `shiny` service isn't running, or port 3838 is blocked. |
