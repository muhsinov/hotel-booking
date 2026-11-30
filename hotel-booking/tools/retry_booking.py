"""Send a local booking request with the same key on every attempt."""

import argparse
import math
import sys
from http.client import HTTPConnection, IncompleteRead
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hotel_booking.retry import TemporaryUnavailable, retry


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", type=Path)
    parser.add_argument("--key", default=str(uuid4()))
    parser.add_argument("--port", type=int, default=5080)
    parser.add_argument("--deadline", type=float, default=3)
    parser.add_argument("--attempt-timeout", type=float, default=1)
    args = parser.parse_args()
    if not math.isfinite(args.attempt_timeout) or args.attempt_timeout <= 0:
        parser.error("--attempt-timeout must be finite and positive")
    body = args.request.read_bytes()
    headers = {"Content-Type": "application/json", "Idempotency-Key": args.key}

    def book(remaining: float) -> tuple[int, bytes]:
        connection = HTTPConnection("localhost", args.port, timeout=min(remaining, args.attempt_timeout))
        try:
            connection.request("POST", "/reservations", body, headers)
            response = connection.getresponse()
            payload = response.read()
            if response.status == 503:
                raise TemporaryUnavailable
            return response.status, payload
        except IncompleteRead as error:
            raise ConnectionError("The booking reply ended early.") from error
        finally:
            connection.close()

    print(f"Idempotency-Key: {args.key}", flush=True)
    status, payload = retry(book, args.deadline)
    print(status, payload.decode())


if __name__ == "__main__":
    main()
