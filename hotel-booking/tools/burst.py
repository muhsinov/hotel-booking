"""Book 30 consecutive, non-overlapping nights and print the notification counters."""

import argparse
import json
from datetime import date, timedelta
from http.client import HTTPConnection
from time import perf_counter


def run(port: int, first_night: date, count: int) -> None:
    connection = HTTPConnection("localhost", port, timeout=10)
    accepted = 0
    times_ms = []
    try:
        for offset in range(count):
            night = first_night + timedelta(days=offset)
            body = json.dumps({"guestName": "Lab Guest", "guestEmail": "guest@example.com",
                               "room": "R7", "checkIn": night.isoformat(),
                               "checkOut": (night + timedelta(days=1)).isoformat()})
            start = perf_counter()
            connection.request("POST", "/reservations", body, {"Content-Type": "application/json"})
            response = connection.getresponse()
            response.read()
            times_ms.append((perf_counter() - start) * 1000)
            accepted += response.status == 201
        connection.request("GET", "/stats")
        response = connection.getresponse()
        print(f"Bookings accepted: {accepted}/{count}. Slowest: {max(times_ms):.1f} ms.")
        print(response.read().decode())
    finally:
        connection.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=5080)
    parser.add_argument("--first-night", type=date.fromisoformat, default=date(2027, 2, 1))
    parser.add_argument("--count", type=int, default=30)
    args = parser.parse_args()
    if args.count < 1:
        parser.error("--count must be positive")
    run(args.port, args.first_night, args.count)
