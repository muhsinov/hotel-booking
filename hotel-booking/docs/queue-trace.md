# P10 notification queue trace

Measured against the local FastAPI app, PostgreSQL 18 and Redis 8 on 30 November 2026. The simulated email takes one second. The burst sends sequential requests for 30 distinct nights in R7, so overlap does not affect the result.

| Setup | HTTP bookings accepted | Slowest response | Jobs accepted | Jobs rejected | Jobs completed | Jobs waiting |
|---|---:|---:|---:|---:|---:|---:|
| Synchronous sender, three bookings | 3/3 | 1,120.5 ms | — | — | — | — |
| Capacity 10,000, one worker | 30/30 | 40.3 ms | 30 | 0 | 0 | 29 |
| Capacity 10, one worker | 30/30 | 48.3 ms | 11 | 19 | 0 | 10 |
| Capacity 10, after graceful shutdown | 30/30 | — | 11 | 19 | 11 | 0 |

The synchronous responses were 1,120.5 ms, 1,038.0 ms and 1,031.5 ms. A capacity of 10,000 represents the initial effectively unbounded design for this burst. One email was in flight when the two snapshots were taken. With capacity 10, the API still returned 30 successful bookings and the queue refused 19 confirmation jobs. The graceful server shutdown drained both runs. The first finished 30 attempts, the second 11.

To repeat the queued runs, start the app with `HOTEL_EMAIL_SECONDS=1` and set `HOTEL_QUEUE_CAPACITY` to 10000 or 10. Run `python tools/burst.py --first-night 2027-02-01`, choosing unused nights for each run. Stop the app normally and check the final counters in the console. The replay here requested Uvicorn's graceful shutdown and observed the final drain output.

A process crash loses waiting and in-flight jobs. A failed background send is logged, and a full queue records the refused job in `/stats`. Use a transactional outbox if confirmations must survive a process failure.
