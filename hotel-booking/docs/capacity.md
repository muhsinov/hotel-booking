# Capacity estimate: hotel booking app

These are estimates from assumptions, not measurements. P08 measures the real app.

## Assumptions

| Assumption | Value | Reason |
|---|---|---|
| Visitors per day | 1,440 | the booking page today: about one visitor a minute |
| Searches per visitor | 20 | guests try several dates |
| Bookings per day | 20 | 40 rooms, most stays are two nights |
| Peak factor | 10 | Friday evenings and holiday sales |
| Queries per search | 40 | find_free_rooms asks the store once per room |

## Results

| Number | Calculation | Result |
|---|---|---|
| Searches, average | 1,440 × 20 = 28,800 a day; 28,800 ÷ 86,400 s | 0.33 per second |
| Searches, peak | 0.33 × 10 | 3.33 per second = 200 a minute (S1) |
| Database queries, peak | 3.33 × 40 rooms | 133 per second |
| Storage | 20 bookings × 365 days × 600 bytes | 4.38 MB a year |
| Bandwidth, peak | 3.33 × 2 KB search answers; 0.17 visitors/s × 2 MB photos | search 6.67 KB/s, photos 333 KB/s |

Checked by running `python tools/capacity.py` on my laptop:

```text
Searches per day: 1440 visitors x 20 = 28800
Searches per second: average 0.33, peak 3.33 (200 per minute)
Bookings: 20 per day, 0.0023 per second at peak, 1440 searches per booking
Database queries at peak: 3.33 searches/s x 40 rooms = 133.33 per second
Reservation storage: 20 x 365 x 600 bytes = 4.38 MB per year
Bandwidth at peak: search answers 6.67 KB/s, room photos 333.33 KB/s
```

The peak (3.33 a second, 200 a minute) is the load in scenario S1 (docs/quality-scenarios.md).

## To measure later

- p95 of 1,000 searches for 12–14 Nov, target ≤ 1 s (S1): P08.
- Database queries per search (GET /stats): P08.
