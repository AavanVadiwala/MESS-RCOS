import os

import pandas as pd
import psycopg

SENSORS = {
    "bme280": ["temperature", "humidity", "pressure"],
    "sgp30": ["eco2", "tvoc"],
    "bh1750": ["lux"],
}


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


if __name__ == "__main__":
    with connect() as connection:
        print(minute_medians(load_readings(connection)))
