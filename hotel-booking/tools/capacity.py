"""L04's capacity estimate for the hotel app, printed line by line. Run:  python tools/capacity.py"""

# Assumptions: our guesses, written down so anyone can check them and change them.
VISITORS_PER_DAY = 1440      # people who open the hotel's booking page
SEARCHES_PER_VISITOR = 20    # each one tries several dates
BOOKINGS_PER_DAY = 20        # 40 rooms, most stays are two nights
PEAK_FACTOR = 10             # the busiest minutes compared with the average
ROOMS = 40                   # one availability query per room per search
ROW_BYTES = 600              # one reservation row plus its index
ANSWER_KB = 2                # one search answer as JSON
PHOTOS_KB = 2000             # ten room photos of 200 KB on the booking page
SECONDS_PER_DAY = 86_400


def capacity_estimate() -> None:
    searches_per_day = VISITORS_PER_DAY * SEARCHES_PER_VISITOR
    average = searches_per_day / SECONDS_PER_DAY
    peak = average * PEAK_FACTOR
    peak_per_minute = searches_per_day * PEAK_FACTOR // 1440
    bookings_at_peak = BOOKINGS_PER_DAY / SECONDS_PER_DAY * PEAK_FACTOR
    visitors_at_peak = VISITORS_PER_DAY / SECONDS_PER_DAY * PEAK_FACTOR
    storage_mb = BOOKINGS_PER_DAY * 365 * ROW_BYTES / 1_000_000
    print(f"Searches per day: {VISITORS_PER_DAY} visitors x {SEARCHES_PER_VISITOR} = {searches_per_day}")
    print(f"Searches per second: average {average:.2f}, peak {peak:.2f} ({peak_per_minute} per minute)")
    print(f"Bookings: {BOOKINGS_PER_DAY} per day, {bookings_at_peak:.4f} per second at peak, "
          f"{searches_per_day // BOOKINGS_PER_DAY} searches per booking")
    print(f"Database queries at peak: {peak:.2f} searches/s x {ROOMS} rooms = {peak * ROOMS:.2f} per second")
    print(f"Reservation storage: {BOOKINGS_PER_DAY} x 365 x {ROW_BYTES} bytes = {storage_mb:.2f} MB per year")
    print(f"Bandwidth at peak: search answers {peak * ANSWER_KB:.2f} KB/s, "
          f"room photos {visitors_at_peak * PHOTOS_KB:.2f} KB/s")


if __name__ == "__main__":
    capacity_estimate()
