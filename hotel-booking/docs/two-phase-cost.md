# What two-phase commit costs

Measured on 5 December 2026 with `tools/commit_cost.py`: the same job - one row in each database - 200
times each way, after 20 to warm up. Both databases are PostgreSQL 18 in Docker Desktop on one Windows
laptop, reached through the loopback ports.

| Run | One after the other (median) | Two-phase commit (median) | Two-phase adds |
|-----|------------------------------|---------------------------|----------------|
| 1 | 15.3 ms | 24.8 ms | 9.5 ms |
| 2 | 15.6 ms | 26.5 ms | 10.8 ms |
| 3 | 14.3 ms | 25.4 ms | 11.1 ms |

95th percentile: 20.3-21.3 ms one after the other, 33.6-35.6 ms two-phase.

Why about one and a half to two times as long (1.6x to 1.8x here): one after the other writes to disk
twice (two commits). Two-phase commit writes five times - two PREPAREs, the decision row, two COMMIT
PREPAREDs - and each waits for its own disk. The ratio is smaller than five to two because each
statement also pays a fixed round trip to the container, which both ways spend.

What the number does not show: for the whole 25 ms the room and the guest's money are locked, not for a
moment at the end. With the two databases in different cities, every one of those writes would also wait
for the network.
