# Send two hours of fake readings with known anomalies to the API so detect.py can be tested without boards.

import json
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd

from detect import SENSORS

API = "http://localhost:3000/data"
BOARD = "00:00:00:00:00:01"


# Build two hours of steady fake readings ending at now, with an open window, high CO2 and an HVAC change mixed in.
def make_readings(now):
    rng = np.random.default_rng()
    ago = np.arange(119, -1, -1)
    data = pd.DataFrame({
        "time": [(now - pd.Timedelta(minutes=int(m))).isoformat() for m in ago],
        "temperature": 21 + rng.normal(0, 0.05, 120),
        "humidity": 40 + rng.normal(0, 0.3, 120),
        "pressure": 1013 + rng.normal(0, 0.05, 120),
        "eco2": 650 + rng.normal(0, 5, 120),
        "tvoc": 50 + rng.normal(0, 2, 120),
        "lux": 300 + rng.normal(0, 3, 120),
    })
    window = (ago <= 45) & (ago > 35)
    data.loc[window, "temperature"] -= 3
    data.loc[window, "eco2"] -= 200
    data.loc[(ago <= 28) & (ago > 22), "eco2"] = 1200
    data.loc[ago <= 12, "temperature"] += 2
    data[["eco2", "tvoc"]] = data[["eco2", "tvoc"]].round().astype(int)
    return data


# Send one sensor's readings to the API's POST /data endpoint.
def post(sensor, readings):
    body = json.dumps({"sensor": sensor, "sensor_id": 0, "loc": BOARD, "readings": readings}).encode()
    request = Request(API, data=body, headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=10) as response:
        response.read()


if __name__ == "__main__":
    data = make_readings(pd.Timestamp.now(tz="UTC").floor("min"))
    for sensor, columns in SENSORS.items():
        post(sensor, data[["time", *columns]].to_dict("records"))
    print(f"Sent 2 hours of fake readings for board {BOARD}")
