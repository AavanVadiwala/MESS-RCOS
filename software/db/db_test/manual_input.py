import os
import psycopg
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "../../web/.env"))

temp_sensor_id = 9
temp_loc = "Room 101"

# sensor -> value columns, in the order the user types them; must match db/schema.sql
SENSORS = {
    "bme280": ["temperature", "humidity", "pressure"],
    "sgp30": ["eco2", "tvoc"],
    "bh1750": ["lux"],
}

def ask_sensor_type():
    sensor_type = input("Enter the sensor type (bme280, sgp30, bh1750): ").strip().lower()
    if sensor_type not in SENSORS:
        print("Invalid sensor type. Please enter 'bme280', 'sgp30', or 'bh1750'.")
        return None
    return sensor_type

def add_readings_to_db(cur, sensor_type, values, sensor_id, loc):
    cols = SENSORS[sensor_type]
    placeholders = ", ".join(["%s"] * (len(cols) + 2))
    cur.execute(
        f"INSERT INTO {sensor_type}_data ({', '.join(cols)}, sensor_id, loc) VALUES ({placeholders})",
        (*values, sensor_id, loc),
    )

def live_readings(cur):
    """Ask for one reading and insert it. Returns True if a row was inserted."""
    sensor_type = ask_sensor_type()
    if sensor_type is None:
        return False
    cols = SENSORS[sensor_type]
    try:
        values = [float(x) for x in input(f"Enter the data value ({', '.join(cols)}): ").split()]
    except ValueError:
        print("Invalid data value. Please enter valid numbers.")
        return False
    if len(values) != len(cols):
        print(f"Expected {len(cols)} value(s) ({', '.join(cols)}), got {len(values)}.")
        return False

    add_readings_to_db(cur, sensor_type, values, temp_sensor_id, temp_loc)
    return True

def output_readings(cur, sensor_type):
    cols = SENSORS[sensor_type]
    cur.execute(f"SELECT recorded_at, sensor_id, loc, {', '.join(cols)} FROM {sensor_type}_data ORDER BY recorded_at DESC LIMIT 10")
    rows = cur.fetchall()
    print(f"\nLast 10 readings for {sensor_type}:")
    print(f"{'Recorded at':19} " + " ".join(f"{c:>12}" for c in cols))
    print("-" * (20 + 13 * len(cols)))
    for row in rows:
        timestamp = row[0].strftime("%Y-%m-%d %H:%M:%S")
        values = " ".join(f"{v:12.2f}" for v in row[3:])
        print(f"{timestamp:19} {values}   (Sensor {row[1]}, Location: {row[2]})")


def main():
    with psycopg.connect(
            host=os.getenv("DB_HOST", "127.0.0.1"),
            port=5432,
            dbname=os.environ["POSTGRES_DB"],
            user=os.environ["POSTGRES_USER"],
            password=os.environ["POSTGRES_PASSWORD"],
            connect_timeout=5,
    ) as conn:
        with conn.cursor() as cur:
            try:
                while True:
                    choice = input("Enter 'live' to input live readings, 'output' to view last 10 readings, or 'exit' to quit: ").strip().lower()
                    if choice == 'live':
                        while True:
                            if live_readings(cur):
                                conn.commit()  # save right away so other clients (e.g. the dashboard) see it
                            if input("Press Enter to add another reading, or type 'back' to return to the main menu: ").strip().lower() == 'back':
                                break
                    elif choice == 'output':
                        sensor_type = ask_sensor_type()
                        if sensor_type is not None:
                            output_readings(cur, sensor_type)
                    elif choice == 'exit':
                        break
            except (KeyboardInterrupt, EOFError): # Handle Ctrl+C or Ctrl+D to stop the loop
                print("\nStopping the reading process.")

if __name__ == "__main__":
    main()
