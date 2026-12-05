import os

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


def connect():
    return psycopg.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        port=os.environ.get("DB_PORT", "5432"),
        user=os.environ.get("POSTGRES_USER", "mess"),
        password=os.environ.get("POSTGRES_PASSWORD", "mess"),
        dbname=os.environ.get("POSTGRES_DB", "mess"),
    )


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


def minute_medians(readings):
    readings = readings.drop_duplicates()
    minute = readings["time"].dt.floor("min")
    return readings.groupby(["board", "channel", minute])["value"].median().reset_index()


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


if __name__ == "__main__":
    with connect() as connection:
        scored = flag_anomalies(minute_medians(load_readings(connection)))
    print(scored[scored["flag"]])
