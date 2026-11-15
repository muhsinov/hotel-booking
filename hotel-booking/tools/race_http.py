"""Two POST /reservations for R7, 12-14 Nov, at the same moment; prints what each guest got back.

  python tools/race_http.py                          both bookings to http://localhost:5080
  python tools/race_http.py http://localhost:5081    Omar's booking to a second instance

Start the app with HOTEL_SLOW_STEP=1 first: it widens the gap between the check and the save, so
both bookings land in it on every run. The gap is there without it, only too narrow to aim at.

Maya goes first and Omar 0.5 s later, so they leave the gap in a known order and the output reads
the same on every run. One GET /stats is sent before them: the first request to a freshly started
app is the slowest one, and without the warm-up Omar could overtake Maya.
"""
from __future__ import annotations

import json
import sys
import threading
import time
import urllib.error
import urllib.request

MAYA = {"guestName": "Maya", "guestEmail": "maya@example.com", "room": "R7",
        "checkIn": "2026-11-12", "checkOut": "2026-11-14"}
OMAR = {**MAYA, "guestName": "Omar", "guestEmail": "omar@example.com"}
REASONS = {201: "201 Created", 400: "400 Bad Request", 409: "409 Conflict", 500: "500 Internal Server Error"}


def book(base: str, body: dict) -> tuple[int, str]:
    request = urllib.request.Request(f"{base}/reservations", data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, response.read().decode()
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode()


def main() -> None:
    maya_base = "http://localhost:5080"
    omar_base = sys.argv[1] if len(sys.argv) > 1 else maya_base
    for base in {maya_base, omar_base}:
        with urllib.request.urlopen(f"{base}/stats", timeout=10) as warm_up:
            warm_up.read()

    print("Two bookings for R7, 2026-11-12 to 2026-11-14, sent at the same moment.")
    if omar_base != maya_base:
        print(f"Maya -> {maya_base}   Omar -> {omar_base}")
    print()

    answers: dict[str, tuple[int, str]] = {}
    maya = threading.Thread(target=lambda: answers.__setitem__("Maya", book(maya_base, MAYA)))
    omar = threading.Thread(target=lambda: answers.__setitem__("Omar", book(omar_base, OMAR)))
    maya.start()
    time.sleep(0.5)  # Omar clicks a moment after Maya
    omar.start()
    maya.join()
    omar.join()

    for name in ("Maya", "Omar"):
        status, body = answers[name]
        print(f"{name} -> {REASONS.get(status, status)}   {body}")
    print()
    accepted = sum(1 for status, _ in answers.values() if status == 201)
    print(f"Confirmed reservations for R7 on 12-14 Nov: {accepted}")
    if accepted > 1:
        print("DOUBLE BOOKED: the room has two confirmed reservations for the same nights.")
    elif accepted == 1:
        print("CORRECT: one booking was accepted and one was refused.")
    else:
        print("NOTHING ACCEPTED: R7 was already booked for these nights before the race. Free it and run again.")


if __name__ == "__main__":
    main()
