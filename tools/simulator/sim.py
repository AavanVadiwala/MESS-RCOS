import argparse
import json
import math
import os
import random
import sys
import time

PREFIX = "MESS_READING "

# Sensor index -> (name, unit keys in the order the firmware writes them).
# Must match firmware/main/app_main.c and SENSORS in server/windows/collector.py.
SENSORS = {
    0: ("bme280", ("C", "Pa", "%RH")),       # pressure is in Pa (~101325), not hPa
    1: ("sgp30", ("ppm_CO2eq", "ppb_TVOC")),  # whole numbers
    2: ("bh1750", ("lux",)),
}
SENSOR_INDEX = {name: index for index, (name, _) in SENSORS.items()}

SGP30_WARMUP_SECONDS = 15
DAY = 86400.0
MEAN_LIGHT_BLOCK_SECONDS = 600  # lights stay on/off for ~10 minutes on average


class Node:
    """One fake ESP32 board with its own slightly different room."""

    def __init__(self, number):
        self.number = number
        self.mac = make_mac(number)
        self.temp_offset = random.uniform(-1.5, 1.5)
        self.humidity_offset = random.uniform(-5, 5)
        self.pressure_offset = random.uniform(-40, 40)  # small altitude differences
        self.lux_on = random.uniform(250, 500)
        self.lights_on = random.random() < 0.5
        self.eco2 = 420.0
        self.dropped = False
        self.reboot()

    def reboot(self):
        """Start a new boot session: new session ID, uptime and sequence reset."""
        self.session = random.getrandbits(64) or 1
        self.boot_time = time.monotonic()
        self.sequence = 0

    def uptime_us(self):
        return int((time.monotonic() - self.boot_time) * 1_000_000)


def make_mac(number):
    """Stable fake MAC for node `number`: 24:6f:28:00:XX:XX (24:6f:28 is an Espressif prefix)."""
    return "24:6f:28:00:{:02x}:{:02x}".format((number >> 8) & 0xFF, number & 0xFF)


def update_room(node, dt):
    """Advance the slowly changing room state by dt seconds."""
    if random.random() < dt / MEAN_LIGHT_BLOCK_SECONDS:
        node.lights_on = not node.lights_on
    # Lights on is a proxy for people in the room: CO2 builds up, otherwise it airs out.
    if node.lights_on:
        node.eco2 += 0.4 * dt
    else:
        node.eco2 += (420 - node.eco2) * min(1.0, dt / 900)
    node.eco2 = min(node.eco2, 2000)


def sensor_values(node, sensor, now):
    """Return the value list for one sensor, in SENSORS unit order, or None while warming up."""
    day = 2 * math.pi * now / DAY
    if sensor == 0:
        temp = 21 + node.temp_offset + 2 * math.sin(day) + random.gauss(0, 0.1)
        humidity = 42 + node.humidity_offset - 4 * math.sin(day) + random.gauss(0, 0.3)
        pressure = (101325 + node.pressure_offset + 150 * math.sin(day / 3)
                    + random.gauss(0, 5))
        return [temp, pressure, max(0.0, min(100.0, humidity))]
    if sensor == 1:
        if node.uptime_us() < SGP30_WARMUP_SECONDS * 1_000_000:
            return None
        eco2 = max(400, round(node.eco2 + random.gauss(0, 8)))
        tvoc = max(0, round((eco2 - 400) * 0.3 + random.gauss(0, 5)))
        return [eco2, tvoc]
    lux = node.lux_on + random.gauss(0, 10) if node.lights_on else 3 + random.gauss(0, 1)
    return [max(0.0, lux)]


def reading_text(sensor, values, status="ESP_OK"):
    """Build the firmware's reading string.

    OK:          "sensor=bme280 status=ESP_OK C=22.4 Pa=101325 %RH=41.2"
    Otherwise:   "sensor=sgp30 status=warming_up value=null"
    """
    name, units = SENSORS[sensor]
    if status != "ESP_OK" or values is None:
        return f"sensor={name} status={status} value=null"
    parts = [f"sensor={name} status=ESP_OK"]
    parts += [f"{unit}={value:.6g}" for unit, value in zip(units, values)]
    return " ".join(parts)


def make_record(node, sensor, text):
    """Build the JSON object for one MESS_READING line, in the firmware's key order."""
    node.sequence += 1
    return {
        "mac": node.mac,
        "sensor": sensor,
        "time_us": str(node.uptime_us()),
        "session": str(node.session),
        "sequence": node.sequence,
        "reading": text,
        "via": None,
        "hops": None,
        "rssi": None,
    }


def corrupt(line):
    """Damage a line the way a noisy serial link might."""
    choice = random.randrange(3)
    if choice == 0:
        return line[: random.randrange(len(PREFIX), len(line))]  # cut off mid-line
    if choice == 1:
        i = random.randrange(len(line))
        return line[:i] + chr(random.randrange(33, 127)) + line[i + 1:]  # flipped character
    return "".join(chr(random.randrange(33, 127)) for _ in range(40))  # pure noise


class Output:
    """Where lines go: stdout, a virtual serial port (--pty) or a real port (--serial)."""

    def __init__(self, args):
        self.lost = 0  # lines lost because nothing was reading the port
        self.fd = None
        self.port = None
        if args.pty:
            if os.name != "posix":
                sys.exit("--pty needs Mac or Linux. On Windows use com0com and --serial.")
            import tty
            self.fd, slave = os.openpty()
            tty.setraw(slave)  # no echo or newline translation, like a real UART
            os.set_blocking(self.fd, False)  # never wait for a reader, like a real UART
            self._slave = slave  # keep open so the port stays alive between readers
            print(f"Virtual serial port: {os.ttyname(slave)}", file=sys.stderr)
            print(f"Run: python server/windows/collector.py --collector {os.ttyname(slave)}",
                  file=sys.stderr)
        elif args.serial:
            try:
                from serial import Serial
            except ImportError:
                sys.exit("Install pyserial with: python -m pip install pyserial")
            self.port = Serial(args.serial, 115200, write_timeout=5)
            print(f"Writing to {args.serial}", file=sys.stderr)

    def write(self, line):
        data = (line + "\n").encode()
        if self.fd is not None:
            try:
                written = os.write(self.fd, data)
            except BlockingIOError:
                written = 0
            if written < len(data):
                # Port buffer is full because nothing is reading. A real board's
                # output is lost the same way; end with a newline so the next line is clean.
                self.lost += 1
                if written:
                    try:
                        os.write(self.fd, b"\n")
                    except BlockingIOError:
                        pass
        elif self.port is not None:
            self.port.write(data)
        else:
            sys.stdout.write(line + "\n")
            sys.stdout.flush()


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--nodes", type=int, default=3, help="number of fake boards (default 3)")
    parser.add_argument("--rate", type=float, default=1.0,
                        help="readings per second per sensor per node (firmware: 1)")
    parser.add_argument("--duration", type=float, help="stop after this many seconds")
    parser.add_argument("--seed", type=int, help="random seed, for repeatable runs")
    out = parser.add_mutually_exclusive_group()
    out.add_argument("--pty", action="store_true",
                     help="create a virtual serial port for collector.py (Mac/Linux)")
    out.add_argument("--serial", metavar="PORT", help="write to a serial port, e.g. COM20")
    parser.add_argument("--drop-node", type=int, action="append", default=[], metavar="N",
                        help="node N stops sending at --drop-at (repeatable)")
    parser.add_argument("--drop-at", type=float, default=60, help="seconds (default 60)")
    parser.add_argument("--reboot-node", type=int, action="append", default=[], metavar="N",
                        help="node N reboots every --reboot-every seconds (repeatable)")
    parser.add_argument("--reboot-every", type=float, default=300, help="seconds (default 300)")
    parser.add_argument("--missing", action="append", default=[], choices=list(SENSOR_INDEX),
                        help="report this sensor as not installed on every node (repeatable)")
    parser.add_argument("--garbage", type=float, default=0.0, metavar="FRACTION",
                        help="fraction of lines to corrupt, e.g. 0.01")
    args = parser.parse_args()
    if args.nodes < 1 or args.nodes > 65535:
        parser.error("--nodes must be 1 to 65535")
    if args.rate <= 0:
        parser.error("--rate must be positive")
    for n in args.drop_node + args.reboot_node:
        if not 1 <= n <= args.nodes:
            parser.error(f"node {n} does not exist (nodes are 1 to {args.nodes})")
    return args


def main():
    args = parse_args()
    if args.seed is not None:
        random.seed(args.seed)
    output = Output(args)
    nodes = [Node(n) for n in range(1, args.nodes + 1)]
    missing = {SENSOR_INDEX[name] for name in args.missing}
    interval = 1.0 / args.rate
    start = time.monotonic()
    next_tick = start
    last_reboot = {n: start for n in args.reboot_node}
    sent = 0

    if not args.pty and not args.serial:
        print(f"Simulating {args.nodes} node(s). Ctrl+C to stop.", file=sys.stderr)

    while args.duration is None or time.monotonic() - start < args.duration:
        now_mono = time.monotonic()
        elapsed = now_mono - start
        for node in nodes:
            if node.number in args.drop_node and elapsed >= args.drop_at and not node.dropped:
                node.dropped = True
                print(f"[{elapsed:.0f}s] node {node.number} ({node.mac}) dropped", file=sys.stderr)
            if node.number in last_reboot and now_mono - last_reboot[node.number] >= args.reboot_every:
                last_reboot[node.number] = now_mono
                node.reboot()
                print(f"[{elapsed:.0f}s] node {node.number} ({node.mac}) rebooted", file=sys.stderr)
            if node.dropped:
                continue
            update_room(node, interval)
            for sensor in SENSORS:
                if sensor in missing:
                    text = reading_text(sensor, None, "sensor_not_installed")
                else:
                    values = sensor_values(node, sensor, time.time())
                    text = reading_text(sensor, values, "ESP_OK" if values else "warming_up")
                line = PREFIX + json.dumps(make_record(node, sensor, text), separators=(",", ":"))
                if args.garbage and random.random() < args.garbage:
                    line = corrupt(line)
                output.write(line)
                sent += 1
        next_tick += interval
        delay = next_tick - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        else:
            next_tick = time.monotonic()  # fell behind; don't try to catch up in a burst

    lost = f", {output.lost} lost because nothing was reading" if output.lost else ""
    print(f"Done: {sent} lines in {time.monotonic() - start:.0f} s{lost}.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)