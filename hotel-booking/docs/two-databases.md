# Two databases, one booking

Run on 5 December 2026 in a throwaway Compose project (`hotel-p12b-lab`, fresh volumes), with `psql` fed
through `docker compose exec -T`: each command block below was one `psql` session, so "the app dies"
means the session ended without COMMIT.

## One after the other (Step 2)

Omar books R8 for the night of 24 December: booking R901 and a deposit of 120 EUR.

| Moment | Hotel database | Payments database |
|--------|----------------|-------------------|
| Both pieces of work done | R901 written, not committed | 120 taken from Omar, payment written, not committed |
| The hotel database commits | R901 committed: everybody can see it | still not committed |
| The app dies before the second COMMIT | R901 Confirmed | the transaction is rolled back: no payment (`payments_for_r901` = 0), Omar still has 500.00 |

A booking with no payment. Nothing anywhere records that the two belonged together, so nothing will
ever finish the second half. The only repair is by hand - `DELETE FROM reservations WHERE id = 'R901'` -
and only if somebody notices.

## Promises first (Step 2)

The same booking, R902, with `PREPARE TRANSACTION` instead of `COMMIT`.

| Moment | Hotel database | Payments database |
|--------|----------------|-------------------|
| Both prepared | `booking-R902` in `pg_prepared_xacts`; `r902_visible` = 0 | `payment-R902` in `pg_prepared_xacts`; Omar still shows 500.00 |
| Both psql sessions closed | still prepared | still prepared |
| Decision written | `decisions`: R902 commit | - |
| COMMIT PREPARED on both | R902 Confirmed | 120.00 taken, Omar has 380.00 |

After the two `COMMIT PREPARED` statements `pg_prepared_xacts` was empty on both servers. The promises
outlived the sessions that made them: whoever comes back - you, or a restarted coordinator - can finish
the job, because each side is still holding its half.

## Kill the coordinator between the phases (Step 5)

The app was started with `HOTEL_CRASH_BETWEEN_PHASES=1`. Maya booked R7 for 12-14 November
(`docs/requests/maya-r7.json`). The app wrote its decision and stopped at once with `os._exit`: curl
got no answer, and the app's last line was

    HOTEL_CRASH_BETWEEN_PHASES: booking-R108 and payment-R108 are prepared and the decision is written; stopping before either database is told.

(R108 here because earlier bookings in this lab used the sequence; the number is whatever the sequence gave.)

**What was left.** One promise on each server: `booking-R108` in the hotel database and `payment-R108`
in payments. Maya's balance still showed 260.00, and `decisions` held `R108 | commit`.

**Who waited, and on what.** With the app restarted normally, Omar booked R7 for 13-15 November
(`docs/requests/omar-r7.json`). The 13th is one of Maya's nights, so his INSERT waited for her promise: no
answer, no error, no timeout. In the hotel database `pg_stat_activity` showed his backend with
`wait_event_type = Lock`, `wait_event = transactionid` and `pg_blocking_pids` = `{0}`: blocked by no
session at all.

**The locks nobody holds.** `pg_locks WHERE pid IS NULL` listed six locks in the hotel database
(`RowExclusiveLock` on `reservations` and `reservation_ids`, `AccessShareLock` on `reservations`,
`reservations_pkey` and `reservations_no_overlap`, and the promise's `ExclusiveLock` on its transaction id)
and four in payments (`RowExclusiveLock` on `accounts`, `accounts_pkey` and `payments`, and the same
transaction-id lock). A promise holds them, not a connection, so closing sessions or restarting the app does
not release them.

**How it was finished.** The decisions table says what to do:

| The decisions table says | On both databases | Why |
|---|---|---|
| `commit` | `COMMIT PREPARED` | The app decided before it died. A database may already have been told; finishing the other way would split the job. |
| nothing for that reservation | `ROLLBACK PREPARED` | The decision is always written first, so nobody can have been told to commit. |
| `abort` | `ROLLBACK PREPARED` | The app decided to undo it. |

R108 said `commit`, so `COMMIT PREPARED 'booking-R108'` in the hotel database and
`COMMIT PREPARED 'payment-R108'` in payments, never the other way round. Omar's request then answered
`409 Unavailable`: R7 is Maya's for 12-14 November. Maya has 20.00 left, Omar still 380.00, and
`pg_prepared_xacts` was empty on both servers.
