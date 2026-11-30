# P12 replica lag and outage experiments

Measured on 30 November 2026 with a PostgreSQL 18 primary and standby in a separate local Docker Compose project. The primary reported `streaming | async`. The standby returned true for `pg_is_in_recovery()` and refused an INSERT with SQLSTATE `25006`.

## Quiet and burst samples

On the primary, sample the last reported replay lag and the distance between the write and replay positions.

```sql
SELECT state, sync_state, replay_lag,
       pg_wal_lsn_diff(pg_current_wal_lsn(), replay_lsn) AS bytes_behind
FROM pg_stat_replication;
```

| Sample | Reported replay lag | Bytes behind |
|---|---:|---:|
| Quiet | NULL | 0 |
| Just after writing 200,000 rows into a disposable table | 1.746258 s | 21,444,872 |
| One second after the same burst | 1.746258 s | 21,444,872 |

`replay_lag` describes how long the last reported replay took. It can repeat between updates and become NULL while idle. The byte distance shows the outstanding WAL at the time of the sample. The five-second routing window is a lab policy rather than a bound on future lag.

## Replay paused

After `pg_wal_replay_pause()` reached the paused state, the API created R169. The writer immediately read it as `200 primary`. An uncookied client got `404 replica`. Sending the original cookie 5.52 seconds after receiving it gave `404 replica` while replay was still paused. After `pg_wal_replay_resume()` the same uncookied read returned `200 replica`. Cancelling R169 returned 204 and a fresh cookie, and the following read returned `200 primary` with status `Cancelled`.

With replay paused, a fresh availability search with a recent write cookie reached the primary. Its next request hit Redis and omitted `Hotel-Read-From`. An uncookied search for another interval reached the replica.

## Replica stopped

With the standby stopped, a reservation lookup fell back to `200 primary` and an asynchronous booking completed with 201 in 39.8 ms.

For the second run the standby stayed stopped. Setting `synchronous_standby_names = '*'` and `synchronous_commit = 'remote_apply'` caused a booking request to time out after 1.52 seconds. PostgreSQL showed one backend waiting on `SyncRep`. After restoring both defaults, a retry with the same idempotency key returned R171 and PostgreSQL showed exactly one reservation for that stay. The standby was restarted and the primary returned to asynchronous streaming.

## Rollout and recovery

Apply the additive P11 and P12 scripts to an existing primary before starting the standby. The commands are in the repository README. Port bindings are loopback-only. The Compose credentials are for the local lab.

Verified both setup paths. After restarting the upgraded standby, the primary reported `streaming | async` again. A second Compose project started from empty volumes, created the idempotency table and both room rows, and reached asynchronous streaming with both rooms visible on the standby.

To roll back read routing, stop the standby and use primary fallback while reverting the app configuration. If replication is retired, an administrator can drop the inactive slot to stop retaining WAL. If a long outage invalidates the slot, provision a fresh standby data volume and recreate the slot before taking a new base backup. Preserve the primary data volume in either case.
