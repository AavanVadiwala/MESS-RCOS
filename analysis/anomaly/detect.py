# Find anomalies in MESS sensor readings and save them to the Postgres anomalies table every minute.

import os
from time import sleep

import numpy as np
import pandas as pd
import psycopg

SENSORS = {
    "bme280": ["temperature", "humidity", "pressure"],
    "sgp30": ["eco2", "tvoc"],
    "bh1750": ["lux"],
}
WINDOW = "60min"
MIN_MINUTES = 30
THRESHOLD = 3.5
PERSIST = 2
FLOORS = {"temperature": 0.1, "humidity": 0.5, "pressure": 0.1, "eco2": 10, "tvoc": 5, "lux": 5}
EVENT_WINDOW = "5min"
BOARD_BUILDINGS = {}
LIMITS = {"temperature": (-40, 85), "humidity": (0, 100), "pressure": (300, 1100),
          "eco2": (400, 60000), "tvoc": (0, 60000), "lux": (0, 54613)}
ECO2_LIMIT = 1000
FROZEN_MINUTES = 30
SILENT = "5min"
CHECK_EVERY = 60


# Open a connection to the MESS database using the same settings as the web server.
def connect():
    return psycopg.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        port=os.environ.get("DB_PORT", "5432"),
        user=os.environ.get("POSTGRES_USER", "mess"),
        password=os.environ.get("POSTGRES_PASSWORD", "mess"),
        dbname=os.environ.get("POSTGRES_DB", "mess"),
    )


# Return the last few hours of readings from every sensor table as rows of time, board, channel and value.
def load_readings(connection, hours=2):
    rows = []
    for sensor, columns in SENSORS.items():
        query = (f"SELECT recorded_at, loc, {', '.join(columns)} FROM {sensor}_data "
                 "WHERE recorded_at >= now() - make_interval(hours => %s)")
        for time, board, *values in connection.execute(query, (hours,)):
            rows += [(time, board, channel, value) for channel, value in zip(columns, values)]
    readings = pd.DataFrame(rows, columns=["time", "board", "channel", "value"])
    readings["time"] = pd.to_datetime(readings["time"], utc=True)
    return readings


# Drop duplicate readings and reduce each board and channel to one median value per minute.
def minute_medians(readings):
    readings = readings.drop_duplicates()
    minute = readings["time"].dt.floor("min")
    return readings.groupby(["board", "channel", minute])["value"].median().reset_index()


# Score each minute against the median and MAD of the previous hour and flag scores past the threshold for two minutes.
def flag_anomalies(minutes):
    scored = []
    for (_, channel), group in minutes.groupby(["board", "channel"]):
        values = group.set_index("time")["value"]
        past = values.rolling(WINDOW, min_periods=MIN_MINUTES, closed="left")
        mad = past.apply(lambda w: np.median(np.abs(w - np.median(w))), raw=True)
        score = (values - past.median()) / np.maximum(1.4826 * mad, FLOORS[channel])
        outside = (score.abs() > THRESHOLD).astype(int)
        flag = outside.rolling(f"{PERSIST}min").sum() == PERSIST
        scored.append(group.assign(score=score.to_numpy(), flag=flag.to_numpy()))
    if not scored:
        return minutes.assign(score=np.nan, flag=False)
    return pd.concat(scored, ignore_index=True)


# Keep only the first of back-to-back 5-minute events with the same location and kind.
def merge_repeats(events):
    events = events.sort_values(["loc", "kind", "time"])
    repeat = events.groupby(["loc", "kind"])["time"].diff() == pd.Timedelta(EVENT_WINDOW)
    return events[~repeat].sort_values("time", ignore_index=True)


# Combine flags into open window, HVAC change, occupancy change and building-wide events.
def find_events(scored):
    flags = scored[scored["flag"]].assign(
        window=lambda f: f["time"].dt.floor(EVENT_WINDOW),
        building=lambda f: f["board"].map(BOARD_BUILDINGS),
    )
    events = []
    for (board, window), group in flags.groupby(["board", "window"]):
        flagged = set(group["channel"])
        low = set(group.loc[group["score"] < 0, "channel"])
        if {"temperature", "eco2"} <= low:
            kind = "open window"
        elif flagged & {"temperature", "humidity"} and "eco2" not in flagged:
            kind = "hvac change"
        elif flagged & {"eco2", "tvoc"}:
            kind = "occupancy change"
        else:
            continue
        events.append((window, board, kind, ", ".join(sorted(flagged))))
    for (building, window, channel), group in flags.groupby(["building", "window", "channel"]):
        size = list(BOARD_BUILDINGS.values()).count(building)
        if group["board"].nunique() >= max(2, size / 2):
            events.append((window, building, "building-wide", channel))
    return merge_repeats(pd.DataFrame(events, columns=["time", "loc", "kind", "channels"]))


# Report high eCO2, out-of-range values, frozen BME280 readings and silent boards as events.
def fixed_checks(minutes, now=None):
    now = pd.Timestamp.now(tz="UTC") if now is None else now
    low = minutes["channel"].map(lambda c: LIMITS[c][0])
    high = minutes["channel"].map(lambda c: LIMITS[c][1])
    bme = minutes[minutes["channel"].isin(SENSORS["bme280"])].set_index("time")
    window = bme.groupby(["board", "channel"])["value"].rolling(f"{FROZEN_MINUTES}min", min_periods=FROZEN_MINUTES)
    frozen = (window.max() == window.min()).rename("frozen").reset_index()
    last = minutes.groupby("board", as_index=False)["time"].max()
    rows = pd.concat([
        minutes[(minutes["channel"] == "eco2") & (minutes["value"] > ECO2_LIMIT)].assign(kind="poor air quality"),
        minutes[(minutes["value"] < low) | (minutes["value"] > high)].assign(kind="out of range"),
        frozen[frozen["frozen"]].assign(kind="frozen reading"),
        last[last["time"] < now - pd.Timedelta(SILENT)].assign(kind="board silent", channel="all"),
    ])
    rows["time"] = rows["time"].dt.floor(EVENT_WINDOW)
    events = rows.groupby(["time", "board", "kind"])["channel"].agg(lambda c: ", ".join(sorted(set(c))))
    return merge_repeats(events.reset_index().rename(columns={"board": "loc", "channel": "channels"}))


# Insert events into the anomalies table, skipping any that are already saved.
def save_events(connection, events):
    with connection.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO anomalies (started_at, loc, kind, channels) VALUES (%s, %s, %s, %s) "
            "ON CONFLICT DO NOTHING",
            list(events.itertuples(index=False, name=None)),
        )


if __name__ == "__main__":
    while True:
        with connect() as connection:
            minutes = minute_medians(load_readings(connection))
            events = pd.concat([find_events(flag_anomalies(minutes)), fixed_checks(minutes)], ignore_index=True)
            save_events(connection, events)
        print(f"{pd.Timestamp.now(tz='UTC'):%H:%M:%S} UTC: {len(events)} events in the last 2 hours")
        sleep(CHECK_EVERY)
